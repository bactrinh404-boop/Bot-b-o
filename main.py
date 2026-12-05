import sys
sys.stdout.reconfigure(line_buffering=True)  # Render giữ print lại → log không hiện dòng nạp module
import discord
from discord.ext import commands, tasks
from discord.ui import View, Select, Button
import random, json, os, asyncio, time, io
import threading, hashlib, atexit
from threading import Thread, Condition
from flask import Flask
from collections import defaultdict

from ww1_data import (
    WWI_NATIONS, ROLES_INFO, BATTLE_EVENTS, OPENING_STORIES,
    GAME_RULES_TEXT, LORE_INTRO_TEXT, TECH_TREE, TITLES, get_chapter_info
)
from ww1_graphics import (
    generate_battlefield_image, generate_role_card, generate_victory_image, build_ascii_status
)
from game_images import text_file
from game_hub import GameHub, IDLE_TIMEOUT, wait_or_cancel

# ==========================================
# [1] CẤU HÌNH SERVER & FLASK (KEEP ALIVE)
# ==========================================
app = Flask('')

@app.route('/')
def home():
    return "Bot Đại Chiến Thế Giới I & Cướp Ngân Hàng đang hoạt động!"

def run_flask():
    port = int(os.environ.get("PORT", 8080))
    app.run(host='0.0.0.0', port=port)

def keep_alive():
    t = Thread(target=run_flask, daemon=True)
    t.start()
    url = os.environ.get("RENDER_EXTERNAL_URL")
    if url:  # Render miễn phí ngủ sau 15 phút không có truy cập từ ngoài → tự ping để bot không ngủ
        def _ping():
            import urllib.request
            while True:
                time.sleep(240)
                try:
                    urllib.request.urlopen(url, timeout=15).read(1)
                except Exception as e:
                    print(f"⚠️ self-ping lỗi: {e}")
        Thread(target=_ping, daemon=True).start()

ping_tracker = defaultdict(lambda: [0, 0])

# ==========================================
# [2] CẤU HÌNH BOT & DANH SÁCH ADMIN
# ==========================================
TOKEN = os.getenv('DISCORD_TOKEN')

ADMIN_IDS = [
    1199996452999532565,  # Admin 1 (Bạn)
    1038070479279362058,
    1456228687371567179,
    907957927694979142
]

ID_KENH_THONG_BAO = 1359853999976615978
ID_KENH_BACKUP = 1468827017393737901
# Kênh đăng Bảng Vàng chiến thắng (trước đây bị thiếu → NameError). Đổi thành ID kênh riêng nếu muốn.
ID_KENH_BANG_VANG = ID_KENH_THONG_BAO
ID_KENH_CA_HIEM = ID_KENH_BANG_VANG  # giữ tên cũ cho tương thích

# ==========================================
# [3] HỆ THỐNG LƯU TRỮ DỮ LIỆU & AUTO BACKUP
# ==========================================
DB_FILE = "fishing_v6_data.json"
data = {}
ACTIVE_GAMES = set()

# ------------------------------------------
# MongoDB (lưu bền vững; file JSON + backup Discord vẫn giữ làm dự phòng)
# Cần biến môi trường MONGODB_URI (vd mongodb+srv://user:pass@cluster.mongodb.net)
# Tuỳ chọn: MONGO_DB_NAME (mặc định "gamebot")
# ------------------------------------------
MONGO_URI = os.getenv("MONGODB_URI") or os.getenv("MONGO_URI")
MONGO_DB_NAME = os.getenv("MONGO_DB_NAME", "gamebot")
MONGO_COLLECTION = "users"
mongo_col = None
MONGO_LOADED = False          # True nếu dữ liệu đã nạp từ Mongo lúc khởi động
_mongo_cond = Condition()
_mongo_pending = None         # chuỗi JSON mới nhất đang chờ ghi (ghi đè bản cũ, chỉ giữ bản mới nhất)
_mongo_hashes = {}            # uid -> hash bản đã ghi lên Mongo (để chỉ ghi người chơi có thay đổi)
_mongo_write_lock = threading.Lock()

def _h(v):
    return hashlib.md5(json.dumps(v, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()

def init_mongo():
    """Kết nối Mongo. Trả về True nếu dùng được."""
    global mongo_col
    if not MONGO_URI:
        print("ℹ️ Chưa có MONGODB_URI → dùng file JSON + backup Discord.")
        return False
    try:
        from pymongo import MongoClient
        client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=8000)
        client.admin.command("ping")
        mongo_col = client[MONGO_DB_NAME][MONGO_COLLECTION]
        print(f"🍃 Đã kết nối MongoDB (db: {MONGO_DB_NAME}).")
        return True
    except Exception as e:
        mongo_col = None
        print(f"⚠️ Không kết nối được MongoDB: {e} → dùng file JSON + backup Discord.")
        return False

def _mongo_sync(payload):
    """Ghi bản chụp dữ liệu lên Mongo: chỉ upsert người thay đổi, xoá người đã bị xoá."""
    if mongo_col is None:
        return
    from pymongo import ReplaceOne, DeleteMany
    with _mongo_write_lock:
        snap = json.loads(payload)
        ops, new_hashes = [], {}
        for uid, v in snap.items():
            hv = _h(v)
            if _mongo_hashes.get(uid) != hv:
                ops.append(ReplaceOne({"_id": uid}, {"_id": uid, "d": v}, upsert=True))
                new_hashes[uid] = hv
        removed = [uid for uid in _mongo_hashes if uid not in snap]
        if removed:
            ops.append(DeleteMany({"_id": {"$in": removed}}))
        if ops:
            mongo_col.bulk_write(ops, ordered=False)
        _mongo_hashes.update(new_hashes)
        for uid in removed:
            _mongo_hashes.pop(uid, None)

def _mongo_worker():
    global _mongo_pending
    while True:
        with _mongo_cond:
            while _mongo_pending is None:
                _mongo_cond.wait()
            payload, _mongo_pending = _mongo_pending, None
        try:
            _mongo_sync(payload)
            time.sleep(2)  # gom nhiều lần lưu liên tiếp thành 1 lần ghi
        except Exception as e:
            print(f"⚠️ Lỗi ghi MongoDB: {e} (sẽ thử lại)")
            with _mongo_cond:
                if _mongo_pending is None:
                    _mongo_pending = payload
            time.sleep(5)

def mongo_queue(payload):
    global _mongo_pending
    if mongo_col is None:
        return
    with _mongo_cond:
        _mongo_pending = payload
        _mongo_cond.notify()

def _mongo_flush_on_exit():
    global _mongo_pending
    with _mongo_cond:
        payload, _mongo_pending = _mongo_pending, None
    if payload is not None:
        try:
            _mongo_sync(payload)
        except Exception as e:
            print(f"⚠️ Không flush được Mongo lúc thoát: {e}")

def _start_mongo_worker():
    Thread(target=_mongo_worker, daemon=True).start()
    atexit.register(_mongo_flush_on_exit)

def load_local_db():
    global data, mongo_col, MONGO_LOADED
    # 1) Ưu tiên MongoDB
    if init_mongo():
        try:
            loaded = {}
            for doc in mongo_col.find({}):
                loaded[doc["_id"]] = doc.get("d", {})
                _mongo_hashes[doc["_id"]] = _h(doc.get("d", {}))
            _start_mongo_worker()
            if loaded:
                data.clear()
                data.update(loaded)
                MONGO_LOADED = True
                print(f"🍃 Đã load dữ liệu từ MongoDB ({len(data)} người chơi).")
                return
            print("🍃 MongoDB đang trống → sẽ chuyển dữ liệu hiện có lên.")
        except Exception as e:
            print(f"⚠️ Lỗi đọc MongoDB: {e} → tắt Mongo phiên này để tránh ghi đè nhầm.")
            mongo_col = None

    # 2) Dự phòng: file JSON local
    if not os.path.exists(DB_FILE):
        with open(DB_FILE, "w", encoding="utf-8") as f:
            json.dump({}, f)
    try:
        with open(DB_FILE, "r", encoding="utf-8") as f:
            loaded = json.load(f)
            data.clear()
            data.update(loaded)
    except Exception as e:
        print(f"⚠️ Lỗi đọc file Local DB: {e}")
    print(f"📂 Đã load dữ liệu Local ({len(data)} người chơi).")

    # 3) Mongo trống mà local có dữ liệu → chuyển lên Mongo (di cư 1 lần)
    if mongo_col is not None and data:
        mongo_queue(json.dumps(data, ensure_ascii=False))
        print(f"📤 Đã đưa {len(data)} người chơi từ Local lên MongoDB.")

async def load_data_from_discord(bot_instance):
    if MONGO_LOADED:
        print("🍃 Dữ liệu đã lấy từ MongoDB → bỏ qua khôi phục từ Discord.")
        return
    channel = bot_instance.get_channel(ID_KENH_BACKUP)
    if not channel:
        print("⚠️ Không tìm thấy kênh Backup! Dùng dữ liệu Local.")
        return

    print("☁️ Đang tìm bản backup trên Discord...")
    try:
        async for message in channel.history(limit=10):
            if message.attachments:
                for att in message.attachments:
                    if att.filename == "fishing_v6_data.json":
                        content = await att.read()
                        loaded = json.loads(content.decode('utf-8'))
                        data.clear()
                        data.update(loaded)
                        with open(DB_FILE, "w", encoding="utf-8") as f:
                            json.dump(data, f, indent=4, ensure_ascii=False)
                        mongo_queue(json.dumps(data, ensure_ascii=False))  # đồng bộ bản khôi phục lên Mongo
                        print(f"✅ Đã khôi phục dữ liệu từ Discord! (Users: {len(data)})")
                        return
    except Exception as e:
        print(f"⚠️ Lỗi load data Discord: {e}. Sử dụng dữ liệu Local.")

def save_local():
    """Ghi file DB cục bộ (ghi file tạm rồi đổi tên) + xếp hàng ghi lên MongoDB (chạy nền, không chặn bot)."""
    try:
        payload = json.dumps(data, indent=4, ensure_ascii=False)
    except Exception as e:
        print(f"Lỗi save local: {e}")
        return
    try:
        tmp = DB_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(payload)
        os.replace(tmp, DB_FILE)
    except Exception as e:
        print(f"Lỗi save local: {e}")
    mongo_queue(payload)

async def save_system():
    """Ghi local + Mongo + gửi bản backup lên Discord. Dùng cho sự kiện lớn (hết trận, nâng cấp)."""
    save_local()
    channel = bot.get_channel(ID_KENH_BACKUP)
    if channel:
        try:
            json_data = json.dumps(data, indent=4, ensure_ascii=False)
            file_bytes = io.BytesIO(json_data.encode('utf-8'))
            file_discord = discord.File(file_bytes, filename="fishing_v6_data.json")
            await channel.send(f"🔄 **Auto Backup:** {time.ctime()} | Users: {len(data)}", file=file_discord)
        except Exception as e:
            print(f"Lỗi backup Discord: {e}")

def get_user(uid):
    uid = str(uid)
    if uid not in data:
        data[uid] = {
            "name": "Người Chơi Mới",
            "money": 200000,
            "ww1_wins": 0,
            "ww1_games": 0,
            "heist_wins": 0,
            "heist_games": 0,
            "heist_loot": 0,
            "tech": {"phaobinh": 0, "thietgiap": 0, "quany": 0, "haucan": 0}
        }
    u = data[uid]
    u.setdefault("name", "Người Chơi")
    u.setdefault("money", 200000)
    u.setdefault("ww1_wins", 0)
    u.setdefault("ww1_games", 0)
    u.setdefault("heist_wins", 0)
    u.setdefault("heist_games", 0)
    u.setdefault("heist_loot", 0)
    for k in ("xidach_games", "xidach_wins", "xidach_profit", "mine_games", "mine_wins", "mine_best",
              "mine_profit", "daily_streak", "daily_best"):
        u.setdefault(k, 0)
    if "tech" not in u or not isinstance(u["tech"], dict):
        u["tech"] = {"phaobinh": 0, "thietgiap": 0, "quany": 0, "haucan": 0}
    for k in ["phaobinh", "thietgiap", "quany", "haucan"]:
        u["tech"].setdefault(k, 0)
    return u

def get_rank_title(wins):
    title = "🪖 Tân Binh Chiến Hào"
    for w, t in TITLES:
        if wins >= w:
            title = t
    return title

class GameBot(commands.Bot):
    def __init__(self):
        intents = discord.Intents.default()
        intents.message_content = True
        super().__init__(command_prefix='!', intents=intents, help_command=None)
        self._initialized = False
        # Chia sẻ trạng thái dùng chung cho mọi extension (không gây lỗi import trùng)
        self.db = data
        self.active_games = ACTIVE_GAMES
        # ⚠️ Không đặt tên là get_user: sẽ ghi đè Bot.get_user của discord.py và làm hỏng converter.
        self.get_profile = get_user
        self.save_system = save_system
        self.save_local = save_local
        self.admin_ids = ADMIN_IDS
        self.channel_rare = ID_KENH_CA_HIEM
        self.money_src = {}  # {uid: (nhãn nguồn tiền, timestamp)} — game gắn nhãn để !lognguoichoi biết tiền từ đâu
        self.hub = GameHub()  # quản lý ván đang mở: lệnh !huy, tự huỷ khi không ai chơi

    async def setup_hook(self):
        load_local_db()
        for ext, optional in (("game_hub", False), ("heist_game", False), ("xidach_game", False), ("mine_game", False),
                              ("casino_games", False), ("horse_race", False), ("jjk", False), ("chungkhoan", False), ("profile_cog", False), ("an_bxh", False), ("admin_tools", False), ("shop", False), ("fun_commands", True)):
            try:
                await self.load_extension(ext)
                print(f"✅ Đã kích hoạt module: {ext}.py")
            except commands.ExtensionNotFound:
                if not optional:
                    print(f"⚠️ Không tìm thấy file {ext}.py!")
            except Exception as e:
                print(f"⚠️ Lỗi khi load {ext}: {e}")

bot = GameBot()

@tasks.loop(minutes=10)
async def auto_backup():
    await save_system()

# ==========================================
# [4] SẢNH CHỜ MA SÓI (LOBBY CÓ ĐẦY ĐỦ UI HƯỚNG DẪN)
# ==========================================
class NationSelect(Select):
    def __init__(self, lobby_view):
        self.lobby_view = lobby_view
        options = [
            discord.SelectOption(
                label="Ngẫu nhiên (Hệ thống tự chia đều 2 phe)",
                value="random",
                emoji="🎲",
                description="Tự động phân bổ quốc gia cân bằng"
            )
        ]
        for code, info in WWI_NATIONS.items():
            side = "Phe Hiệp Ước 🔵" if info["team"] == "Entente" else "Phe Liên Minh 🔴"
            options.append(
                discord.SelectOption(
                    label=f"{info['name']} ({side})",
                    value=code,
                    emoji=info["flag"],
                    description=info["skill_name"][:95]
                )
            )
        super().__init__(placeholder="🏳️ Chọn quốc gia bạn muốn lãnh đạo (hoặc Ngẫu nhiên)...", min_values=1, max_values=1, options=options, row=0)

    async def callback(self, interaction: discord.Interaction):
        if self.lobby_view.started:
            return await interaction.response.send_message("⚠️ Trận đấu đã bắt đầu rồi!", ephemeral=True)
        uid = interaction.user.id
        if uid not in self.lobby_view.players:
            return await interaction.response.send_message("⚠️ Hãy bấm nút **🪖 Tham gia** trước khi chọn quốc gia!", ephemeral=True)

        choice = self.values[0]
        if choice == "random":
            self.lobby_view.players[uid]["preferred"] = None
            await interaction.response.send_message("🎲 Bạn đã chọn chế độ **Phân bổ quốc gia ngẫu nhiên**.", ephemeral=True)
        else:
            for pid, pdata in self.lobby_view.players.items():
                if pid != uid and pdata.get("preferred") == choice:
                    return await interaction.response.send_message(f"❌ **{WWI_NATIONS[choice]['name']}** đã có người khác chọn rồi!", ephemeral=True)
            self.lobby_view.players[uid]["preferred"] = choice
            n = WWI_NATIONS[choice]
            await interaction.response.send_message(
                f"✅ Bạn đã đăng ký cầm quân **{n['flag']} {n['name']}**!\n"
                f"⚡ **Tuyệt chiêu nước:** {n['skill_name']} — *{n['skill_desc']}*",
                ephemeral=True
            )
        await self.lobby_view.refresh_lobby(interaction)

class WW1LobbyView(View):
    def __init__(self, host, channel_id):
        super().__init__(timeout=IDLE_TIMEOUT)  # 5 phút không ai bấm → tự đóng (tự tính lại sau mỗi lượt bấm)
        self.host = host
        self.channel_id = channel_id
        self.players = {}
        self.ai_counter = 0
        self.started = False
        self.message = None
        self.add_item(NationSelect(self))

    async def refresh_lobby(self, interaction):
        lines = []
        for pid, p in self.players.items():
            pref = p.get("preferred")
            name_tag = f"🤖 **Bot AI #{abs(pid)}**" if p["is_ai"] else p["user"].mention
            if pref:
                n = WWI_NATIONS[pref]
                side = "🔵" if n["team"] == "Entente" else "🔴"
                lines.append(f"• {name_tag} — {side} **{n['flag']} {n['name']}**")
            else:
                lines.append(f"• {name_tag} — 🎲 *Ngẫu nhiên*")

        mode_hint = (
            "🎭 **Chế độ Đầy Đủ 6 Chức Vụ Ma Sói:** Đã sẵn sàng! Khi khai chiến, mỗi người sẽ nhận 1 chức vụ riêng (*Gián Điệp, Tình Báo, Công Binh, Quân Y, Bắn Tỉa, Thống Chế*)!"
            if len(self.players) >= 3
            else "💡 *Mời từ **3–9 người chơi** (hoặc thêm Bot AI) để bốc thăm đủ bộ **6 Chức Vụ Ma Sói** & **Bỏ phiếu Hội nghị**!*"
        )

        desc = (
            f"{random.choice(OPENING_STORIES)}\n\n"
            f"👑 **Chủ phòng:** {self.host.mention}\n"
            f"{mode_hint}\n\n"
            f"👥 **Danh sách người chơi đã vào phòng ({len(self.players)}/9):**\n"
            + ("\n".join(lines) if lines else "*Chưa có ai tham gia... Hãy bấm nút **Tham gia** bên dưới!*")
        )
        embed = discord.Embed(title="⚔️ SẢNH CHỜ: ĐẠI CHIẾN THẾ GIỚI I (1914 - 1918)", description=desc, color=0xf1c40f)
        embed.set_footer(text="Bấm [Luật & 6 Chức vụ] hoặc [9 Quốc gia] để xem hướng dẫn trước khi Khai chiến!")
        try:
            await interaction.message.edit(embed=embed, view=self)
        except:
            pass

    @discord.ui.button(label="Tham gia", style=discord.ButtonStyle.success, emoji="🪖", row=1)
    async def join_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.started:
            return await interaction.response.send_message("⚠️ Trận đấu đã bắt đầu!", ephemeral=True)
        user = interaction.user
        if user.id in self.players:
            return await interaction.response.send_message("⚠️ Bạn đã có tên trong danh sách phòng rồi!", ephemeral=True)
        if len(self.players) >= 9:
            return await interaction.response.send_message("❌ Phòng đã đầy (tối đa 9 quốc gia)!", ephemeral=True)

        self.players[user.id] = {
            "user": user, "name": user.name, "is_ai": False,
            "preferred": None, "nation_code": None,
            "cover_team": None, "true_team": None,
            "secret_role": "THONG_CHE",
            "action": None, "target_id": None, "night_locked": False,
            "buff": False, "skill_cd": 0, "imprisoned": False,
            "heal_used": False, "poison_used": False, "sniper_used": False, "score": 0
        }
        await interaction.response.send_message(
            f"🫡 Chào mừng **{user.name}** vào phòng! Bạn có thể chọn quốc gia ở menu trên hoặc bấm **📖 Luật & 6 Chức vụ** để tìm hiểu.",
            ephemeral=True
        )
        await self.refresh_lobby(interaction)

    @discord.ui.button(label="+ Bot AI", style=discord.ButtonStyle.secondary, emoji="🤖", row=1)
    async def add_ai_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.started:
            return await interaction.response.send_message("⚠️ Trận đấu đã bắt đầu!", ephemeral=True)
        if interaction.user.id != self.host.id:
            return await interaction.response.send_message("⛔ Chỉ chủ phòng mới được thêm Bot AI!", ephemeral=True)
        if len(self.players) >= 9:
            return await interaction.response.send_message("❌ Phòng đã đầy 9 người!", ephemeral=True)

        self.ai_counter += 1
        ai_id = -self.ai_counter
        self.players[ai_id] = {
            "user": None, "name": f"Chỉ huy AI #{self.ai_counter}", "is_ai": True,
            "preferred": None, "nation_code": None,
            "cover_team": None, "true_team": None,
            "secret_role": "THONG_CHE",
            "action": None, "target_id": None, "night_locked": False,
            "buff": False, "skill_cd": 0, "imprisoned": False,
            "heal_used": False, "poison_used": False, "sniper_used": False, "score": 0
        }
        await interaction.response.send_message(f"🤖 Đã thêm **Chỉ huy AI #{self.ai_counter}** vào phòng!", ephemeral=True)
        await self.refresh_lobby(interaction)

    @discord.ui.button(label="Rời phòng", style=discord.ButtonStyle.secondary, emoji="🚪", row=1)
    async def leave_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.started:
            return await interaction.response.send_message("⚠️ Trận đấu đã bắt đầu!", ephemeral=True)
        uid = interaction.user.id
        if uid not in self.players:
            return await interaction.response.send_message("Bạn chưa tham gia phòng này.", ephemeral=True)
        del self.players[uid]
        await interaction.response.send_message("🚪 Bạn đã rời khỏi sảnh chờ.", ephemeral=True)
        await self.refresh_lobby(interaction)

    @discord.ui.button(label="Khai chiến!", style=discord.ButtonStyle.danger, emoji="🔥", row=1)
    async def start_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.started:
            return await interaction.response.send_message("⚠️ Trận đấu đang khởi động!", ephemeral=True)
        if interaction.user.id != self.host.id:
            return await interaction.response.send_message("⛔ Chỉ chủ phòng mới được phát lệnh bắt đầu!", ephemeral=True)
        if len(self.players) < 2:
            return await interaction.response.send_message("⚠️ Cần ít nhất **2 người** (hoặc bấm **+ Bot AI**) để khai chiến!", ephemeral=True)

        self.started = True
        self.stop()

        used_codes = set()
        entente_count, central_count = 0, 0

        for p in self.players.values():
            pref = p.get("preferred")
            if pref and pref not in used_codes:
                p["nation_code"] = pref
                p["cover_team"] = WWI_NATIONS[pref]["team"]
                p["true_team"] = WWI_NATIONS[pref]["team"]
                used_codes.add(pref)
                if p["cover_team"] == "Entente": entente_count += 1
                else: central_count += 1

        unassigned = [p for p in self.players.values() if not p["nation_code"]]
        random.shuffle(unassigned)

        avail_ent = [k for k, v in WWI_NATIONS.items() if v["team"] == "Entente" and k not in used_codes]
        avail_cen = [k for k, v in WWI_NATIONS.items() if v["team"] == "Central" and k not in used_codes]
        random.shuffle(avail_ent)
        random.shuffle(avail_cen)

        for p in unassigned:
            if entente_count <= central_count and avail_ent:
                code = avail_ent.pop(0)
                entente_count += 1
            elif avail_cen:
                code = avail_cen.pop(0)
                central_count += 1
            else:
                code = avail_ent.pop(0)
                entente_count += 1
            p["nation_code"] = code
            p["cover_team"] = WWI_NATIONS[code]["team"]
            p["true_team"] = WWI_NATIONS[code]["team"]

        all_p = list(self.players.values())
        humans = [p for p in all_p if not p["is_ai"]]
        has_spy_mode = False

        if len(all_p) >= 3 and len(humans) >= 1:
            has_spy_mode = True
            # Nếu chỉ có 1 người thật chơi với AI, cho phép cả AI làm Gián điệp để giữ sự bí ẩn!
            spy_pool = humans if len(humans) >= 2 else all_p
            spy = random.choice(spy_pool)
            spy["secret_role"] = "GIAN_DIEP"
            spy["true_team"] = "Central" if spy["cover_team"] == "Entente" else "Entente"

            remaining = [p for p in all_p if p != spy]
            random.shuffle(remaining)

            same_cover = [p for p in remaining if p["cover_team"] == spy["cover_team"] and not p["is_ai"]]
            if not same_cover:
                same_cover = [p for p in remaining if p["cover_team"] == spy["cover_team"]]

            if same_cover:
                det = same_cover[0]
                det["secret_role"] = "TINH_BAO"
                remaining.remove(det)

            other_roles = ["CONG_BINH", "QUAN_Y", "BAN_TIA", "THONG_CHE", "THONG_CHE", "THONG_CHE"]
            for idx, p in enumerate(remaining):
                p["secret_role"] = other_roles[idx % len(other_roles)]
        else:
            random.shuffle(all_p)
            all_p[0]["secret_role"] = "THONG_CHE"
            if len(all_p) > 1:
                all_p[1]["secret_role"] = "CONG_BINH"

        await interaction.response.edit_message(content="🎺 **CÒI BÁO ĐỘNG VANG LÊN! ĐANG PHÁT HỒ SƠ CHỨC VỤ VÀ TRIỂN KHAI QUÂN ĐỘI...**", embed=None, view=None)
        await run_ww1_battle(interaction.channel, self.players, has_spy_mode)

    @discord.ui.button(label="Luật & 6 Chức vụ", style=discord.ButtonStyle.primary, emoji="📖", row=2)
    async def rules_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        embed = discord.Embed(title="📖 LUẬT CHƠI & 6 CHỨC VỤ MA SÓI", description=GAME_RULES_TEXT, color=0x3498db)
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @discord.ui.button(label="9 Quốc gia & Chiêu", style=discord.ButtonStyle.primary, emoji="🏳️", row=2)
    async def nations_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        embed = discord.Embed(title="🏳️ DANH SÁCH 9 CƯỜNG QUỐC & TUYỆT CHIÊU", color=0xe67e22)
        ent = "\n".join([f"{v['flag']} **{v['name']}**: *{v['skill_name']}* — {v['skill_desc']}" for v in WWI_NATIONS.values() if v["team"] == "Entente"])
        cen = "\n".join([f"{v['flag']} **{v['name']}**: *{v['skill_name']}* — {v['skill_desc']}" for v in WWI_NATIONS.values() if v["team"] == "Central"])
        embed.add_field(name="🔵 Phe Hiệp Ước (Entente)", value=ent, inline=False)
        embed.add_field(name="🔴 Phe Liên Minh Trung Tâm (Central)", value=cen, inline=False)
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @discord.ui.button(label="Cốt truyện 1914", style=discord.ButtonStyle.primary, emoji="📜", row=2)
    async def lore_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        embed = discord.Embed(title="📜 BỐI CẢNH LỊCH SỬ & GIÁN ĐIỆP 1914", description=LORE_INTRO_TEXT, color=0x9b59b6)
        await interaction.response.send_message(embed=embed, ephemeral=True)

    async def cancel_cb(self, reason):
        """Hub gọi khi !huy lúc còn ở sảnh chờ."""
        if self.started:
            return  # đã khai chiến → vòng lặp trận tự nhận tín hiệu huỷ
        self.started = True
        self.stop()
        ACTIVE_GAMES.discard(self.channel_id)
        bot.hub.unregister(f"ch{self.channel_id}")
        if self.message:
            try:
                await self.message.edit(content="🛑 **Sảnh chờ Đại Chiến Thế Giới I đã bị huỷ.**", embed=None, view=None)
            except Exception:
                pass

    async def on_timeout(self):
        if not self.started:
            self.started = True
            if self.channel_id in ACTIVE_GAMES:
                ACTIVE_GAMES.remove(self.channel_id)
            bot.hub.unregister(f"ch{self.channel_id}")
            if self.message:
                try:
                    await self.message.edit(content="⌛ **Sảnh chờ Đại Chiến Thế Giới I đã tự đóng: 5 phút không ai thao tác.**", view=None)
                except:
                    pass

# ==========================================
# [5] HÀM HIỂN THỊ HỒ SƠ VAI TRÒ & CÁC MENU KỸ NĂNG
# ==========================================
def build_role_embed(p):
    n = WWI_NATIONS[p["nation_code"]]
    r = ROLES_INFO[p["secret_role"]]
    cover_vn = "🔵 Phe Hiệp Ước" if p["cover_team"] == "Entente" else "🔴 Phe Liên Minh Trung Tâm"
    true_vn = "🔵 Phe Hiệp Ước" if p["true_team"] == "Entente" else "🔴 Phe Liên Minh Trung Tâm"

    embed = discord.Embed(title=f"🪪 CHỨC VỤ CỦA BẠN: {r['name']}", color=0x9b59b6)
    embed.add_field(name="🏳️ Quốc Gia Lãnh Đạo", value=f"{n['flag']} **{n['name']}** ({cover_vn})", inline=True)
    embed.add_field(name="🎯 Phe Phục Vụ Thực Sự", value=f"**{true_vn}**", inline=True)
    embed.add_field(name=f"🌟 Kỹ Năng Chức Vụ: {r['skill_title']}", value=r["desc"], inline=False)
    embed.add_field(name=f"⚡ Tuyệt Chiêu Quốc Gia: {n['skill_name']}", value=n["skill_desc"], inline=False)
    return embed

async def send_role_card(interaction, p):
    """Gửi thẻ chức vụ dạng ảnh (chỉ người bấm thấy). Lỗi ảnh → dùng embed chữ."""
    await interaction.response.defer(ephemeral=True)
    n = WWI_NATIONS[p["nation_code"]]
    r = ROLES_INFO[p["secret_role"]]
    try:
        card = await asyncio.to_thread(
            generate_role_card, p["nation_code"], n["name"], p["cover_team"], p["true_team"],
            r["name"], r["short"], r["skill_title"], r["desc"], n["skill_name"], n["skill_desc"]
        )
    except Exception as e:
        print(f"⚠️ Lỗi vẽ thẻ chức vụ: {e}")
        card = None
    if card:
        embed = discord.Embed(title="🪪 HỒ SƠ MẬT — CHỈ MÌNH BẠN XEM ĐƯỢC", color=0x9b59b6)
        embed.set_image(url="attachment://the_chuc_vu.png")
        await interaction.followup.send(embed=embed, file=card, ephemeral=True)
    else:
        await interaction.followup.send(embed=build_role_embed(p), ephemeral=True)

class SecretDossierView(View):
    def __init__(self, players):
        super().__init__(timeout=600)
        self.players = players

    @discord.ui.button(label="📩 Mở Hồ Sơ Chức Vụ Của Tôi", style=discord.ButtonStyle.primary, emoji="🪪")
    async def check_role_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        uid = interaction.user.id
        if uid not in self.players:
            return await interaction.response.send_message("❌ Bạn không có tên trong danh sách trận này!", ephemeral=True)
        await send_role_card(interaction, self.players[uid])

def build_target_options(players, actor_id, mode):
    options = []
    for pid, p in players.items():
        if not p["imprisoned"]:
            if mode in ["INVESTIGATE", "MEDIC_POISON"] and pid == actor_id:
                continue
            n = WWI_NATIONS[p["nation_code"]]
            side = "🔵 Hiệp Ước" if p["cover_team"] == "Entente" else "🔴 Liên Minh"
            options.append(discord.SelectOption(label=f"{p['name']} ({n['name']})", value=str(pid), emoji=n["flag"], description=side))
    return options

class TargetPlayerSelect(Select):
    def __init__(self, players, actor_id, mode, all_ready_event, options):
        self.players = players
        self.actor_id = actor_id
        self.mode = mode
        self.all_ready_event = all_ready_event

        placeholders = {
            "INVESTIGATE": "🔍 Chọn 1 người để soi hồ sơ mật...",
            "PROTECT": "🛡️ Chọn 1 Tư lệnh để tuần tra bảo vệ đêm nay...",
            "MEDIC_POISON": "☠️ Chọn 1 nghi phạm để hạ độc trong đêm..."
        }
        super().__init__(placeholder=placeholders.get(mode, "Chọn mục tiêu..."), min_values=1, max_values=1, options=options)

    async def callback(self, interaction: discord.Interaction):
        if interaction.user.id != self.actor_id:
            return await interaction.response.send_message("❌ Không phải bảng điều khiển của bạn!", ephemeral=True)

        actor = self.players[self.actor_id]
        if actor.get("night_locked"):
            return await interaction.response.edit_message(content="🔒 Bạn đã chốt kỹ năng chức vụ cho đêm nay rồi!", view=None)

        target_id = int(self.values[0])
        target = self.players[target_id]
        tn = WWI_NATIONS[target["nation_code"]]

        actor["action"] = self.mode
        actor["target_id"] = target_id
        actor["night_locked"] = True

        if self.mode == "INVESTIGATE":
            is_spy = (target["secret_role"] == "GIAN_DIEP")
            res = (
                f"🚨 **PHÁT HIỆN ĐỘNG TRỜI!** **{target['name']} ({tn['flag']} {tn['name']})** chính là **🕵️ GIÁN ĐIỆP HAI MANG**!"
                if is_spy else
                f"✅ **KẾT QUẢ ĐIỀU TRA:** **{target['name']} ({tn['flag']} {tn['name']})** là **🎖️ Người Trung Thành** ({ROLES_INFO[target['secret_role']]['short']})!"
            )
            await interaction.response.edit_message(content=f"📨 **Đã chốt hành động đêm nay: Soi Tình Báo!**\n{res}", view=None)

        elif self.mode == "PROTECT":
            await interaction.response.edit_message(
                content=f"🛡️ **Đã chốt hành động đêm nay:** Bạn sẽ dẫn đội Công Binh tuần tra bảo vệ **{target['name']} ({tn['flag']} {tn['name']})**!",
                view=None
            )

        elif self.mode == "MEDIC_POISON":
            actor["poison_used"] = True
            await interaction.response.edit_message(
                content=f"☠️ **Đã chốt hành động đêm nay:** Bạn đã bí mật bỏ **Độc Dược** vào khẩu phần của **{target['name']} ({tn['flag']} {tn['name']})**!",
                view=None
            )

        if all(pl["action"] is not None for pl in self.players.values() if not pl["is_ai"] and not pl["imprisoned"]):
            self.all_ready_event.set()

class MedicChoiceView(View):
    def __init__(self, players, medic_id, all_ready_event):
        super().__init__(timeout=20)
        self.players = players
        self.medic_id = medic_id
        self.all_ready_event = all_ready_event
        medic = players[medic_id]

        heal_btn = Button(
            label="💉 Thuốc Cứu Viện (+25 HP & +15 Sĩ khí)",
            style=discord.ButtonStyle.success,
            disabled=medic["heal_used"]
        )
        poison_btn = Button(
            label="☠️ Độc Dược Ám Sát (Loại 1 người)",
            style=discord.ButtonStyle.danger,
            disabled=medic["poison_used"]
        )
        heal_btn.callback = self.use_heal
        poison_btn.callback = self.use_poison
        self.add_item(heal_btn)
        self.add_item(poison_btn)

    async def use_heal(self, interaction: discord.Interaction):
        if interaction.user.id != self.medic_id: return
        medic = self.players[self.medic_id]
        if medic.get("night_locked") or medic["heal_used"]:
            return await interaction.response.edit_message(content="🔒 Hành động đã được chốt!", view=None)
        medic["heal_used"] = True
        medic["action"] = "MEDIC_HEAL"
        medic["night_locked"] = True
        await interaction.response.edit_message(content="💉 **Đã chốt hành động:** Đêm nay bạn sẽ mở kho **Thuốc Cứu Viện** hồi phục lớn cho phe nhà!", view=None)
        if all(pl["action"] is not None for pl in self.players.values() if not pl["is_ai"] and not pl["imprisoned"]):
            self.all_ready_event.set()

    async def use_poison(self, interaction: discord.Interaction):
        if interaction.user.id != self.medic_id: return
        medic = self.players[self.medic_id]
        if medic.get("night_locked") or medic["poison_used"]:
            return await interaction.response.edit_message(content="🔒 Hành động đã được chốt!", view=None)
        opts = build_target_options(self.players, self.medic_id, "MEDIC_POISON")
        if not opts:
            return await interaction.response.edit_message(content="⚠️ Không còn mục tiêu hợp lệ để hạ độc!", view=None)
        v = View(timeout=20)
        v.add_item(TargetPlayerSelect(self.players, self.medic_id, "MEDIC_POISON", self.all_ready_event, opts))
        await interaction.response.edit_message(content="☠️ **Chọn mục tiêu muốn hạ độc đêm nay:**", view=v)

class NightActionView(View):
    def __init__(self, players, all_ready_event):
        super().__init__(timeout=25)
        self.players = players
        self.all_ready_event = all_ready_event

    async def lock_action(self, interaction: discord.Interaction, act_code: str, label: str):
        uid = interaction.user.id
        if uid not in self.players or self.players[uid]["imprisoned"]:
            return await interaction.response.send_message("❌ Bạn đang bị tống giam/loại khỏi vòng chiến hoặc là khán giả!", ephemeral=True)

        p = self.players[uid]
        if p.get("night_locked"):
            return await interaction.response.send_message("🔒 Bạn đã khóa kỹ năng chức vụ đặc biệt cho đêm nay rồi, không thể đổi lệnh!", ephemeral=True)

        if act_code == "SKILL" and p["skill_cd"] > 0:
            return await interaction.response.send_message(f"⏳ Tuyệt chiêu quốc gia đang hồi! Chờ **{p['skill_cd']} lượt** nữa.", ephemeral=True)

        p["action"] = act_code
        n = WWI_NATIONS[p["nation_code"]]
        await interaction.response.send_message(
            f"📨 **Đã gửi mật lệnh đêm nay!** ({n['flag']} {n['name']})\n👉 Hành động: **{label}**",
            ephemeral=True
        )

        if all(pl["action"] is not None for pl in self.players.values() if not pl["is_ai"] and not pl["imprisoned"]):
            self.all_ready_event.set()

    @discord.ui.button(label="Xung phong", style=discord.ButtonStyle.danger, emoji="⚔️", row=0)
    async def btn_attack(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.lock_action(interaction, "ATTACK", "⚔️ Bộ binh Xung phong")

    @discord.ui.button(label="Đào chiến hào", style=discord.ButtonStyle.primary, emoji="🛡️", row=0)
    async def btn_defend(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.lock_action(interaction, "DEFEND", "🛡️ Đào chiến hào phòng thủ")

    @discord.ui.button(label="Pháo kích", style=discord.ButtonStyle.danger, emoji="💣", row=0)
    async def btn_artillery(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.lock_action(interaction, "ARTILLERY", "💣 Pháo kích tầm xa")

    @discord.ui.button(label="Tiếp tế (x2)", style=discord.ButtonStyle.secondary, emoji="💰", row=1)
    async def btn_supply(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.lock_action(interaction, "SUPPLY", "💰 Tiếp tế đạn dược & Cổ vũ sĩ khí")

    @discord.ui.button(label="Tuyệt chiêu Nước", style=discord.ButtonStyle.success, emoji="⚡", row=1)
    async def btn_skill(self, interaction: discord.Interaction, button: discord.ui.Button):
        uid = interaction.user.id
        if uid in self.players:
            n = WWI_NATIONS[self.players[uid]["nation_code"]]
            await self.lock_action(interaction, "SKILL", f"⚡ {n['skill_name']}")
        else:
            await self.lock_action(interaction, "SKILL", "⚡ Tuyệt chiêu Quốc gia")

    @discord.ui.button(label="Kỹ năng Chức vụ", style=discord.ButtonStyle.primary, emoji="🌟", row=2)
    async def btn_role_skill(self, interaction: discord.Interaction, button: discord.ui.Button):
        uid = interaction.user.id
        if uid not in self.players or self.players[uid]["imprisoned"]:
            return await interaction.response.send_message("❌ Bạn không thể dùng kỹ năng lúc này!", ephemeral=True)

        p = self.players[uid]
        if p.get("night_locked"):
            return await interaction.response.send_message("🔒 Bạn đã sử dụng kỹ năng chức vụ cho đêm nay rồi!", ephemeral=True)

        role = p["secret_role"]

        if role == "GIAN_DIEP":
            await self.lock_action(interaction, "SABOTAGE", "🕵️ Đặt bom phá hoại kho đạn phe vỏ bọc!")
        elif role == "TINH_BAO":
            opts = build_target_options(self.players, uid, "INVESTIGATE")
            if not opts:
                return await interaction.response.send_message("⚠️ Không còn người chơi nào khác để điều tra!", ephemeral=True)
            v = View(timeout=20)
            v.add_item(TargetPlayerSelect(self.players, uid, "INVESTIGATE", self.all_ready_event, opts))
            await interaction.response.send_message("🔍 **Chọn đối tượng tình nghi muốn soi hồ sơ đêm nay:**", view=v, ephemeral=True)
        elif role == "CONG_BINH":
            opts = build_target_options(self.players, uid, "PROTECT")
            if not opts:
                return await interaction.response.send_message("⚠️ Không còn mục tiêu để bảo vệ!", ephemeral=True)
            v = View(timeout=20)
            v.add_item(TargetPlayerSelect(self.players, uid, "PROTECT", self.all_ready_event, opts))
            await interaction.response.send_message("🛡️ **Chọn 1 Tư lệnh để đội Công Binh tuần tra bảo vệ đêm nay:**", view=v, ephemeral=True)
        elif role == "QUAN_Y":
            if p["heal_used"] and p["poison_used"]:
                return await interaction.response.send_message("🧪 Bạn đã dùng hết cả 2 bình thuốc đặc biệt trong trận này rồi! Hãy chọn các hành động chiến đấu khác.", ephemeral=True)
            await interaction.response.send_message("🏥 **Chọn loại thuốc muốn sử dụng đêm nay:**", view=MedicChoiceView(self.players, uid, self.all_ready_event), ephemeral=True)
        elif role == "BAN_TIA":
            await interaction.response.send_message(
                "🔫 **Kỹ năng Bị động (Phát súng cuối cùng):** Bạn giữ 1 Viên Đạn Bạc. Nếu bị Hội nghị Ban Ngày bỏ phiếu tống giam, bạn sẽ được bắn kéo theo 1 người! Đêm nay hãy chọn các nút hành động chiến đấu ở hàng trên.",
                ephemeral=True
            )
        else:
            await interaction.response.send_message(
                "🎖️ **Kỹ năng Bị động (Thống Chế Xung Kích):** Mọi đòn **⚔️ Xung phong** và **💣 Pháo kích** của bạn tự động được tăng **+50% sát thương**! Hãy bấm chọn đòn tấn công ở hàng trên.",
                ephemeral=True
            )

    @discord.ui.button(label="Xem Vai Trò", style=discord.ButtonStyle.secondary, emoji="🪪", row=2)
    async def btn_view_role(self, interaction: discord.Interaction, button: discord.ui.Button):
        uid = interaction.user.id
        if uid not in self.players:
            return await interaction.response.send_message("❌ Bạn không tham gia trận này!", ephemeral=True)
        await send_role_card(interaction, self.players[uid])

# ==========================================
# [6] HỘI NGHỊ BỎ PHIẾU BAN NGÀY & BẮN TỈA PHẢN ĐÒN
# ==========================================
class SniperRevengeSelect(Select):
    def __init__(self, players, sniper_id, shot_event):
        self.players = players
        self.sniper_id = sniper_id
        self.shot_event = shot_event
        self.chosen_target = None

        options = [discord.SelectOption(label="Cất súng (Không bắn ai)", value="NONE", emoji="🕊️")]
        for pid, p in players.items():
            if pid != sniper_id and not p["imprisoned"]:
                n = WWI_NATIONS[p["nation_code"]]
                options.append(discord.SelectOption(label=f"Bắn hạ: {p['name']} ({n['name']})", value=str(pid), emoji="🎯"))
        super().__init__(placeholder="🔫 SĨ QUAN BẮN TỈA: Chọn 1 mục tiêu kéo theo!", min_values=1, max_values=1, options=options)

    async def callback(self, interaction: discord.Interaction):
        if interaction.user.id != self.sniper_id:
            return await interaction.response.send_message("❌ Chỉ Sĩ Quan Bắn Tỉa mới được bóp cò!", ephemeral=True)
        self.chosen_target = self.values[0]
        await interaction.response.edit_message(content="🔫 **ĐOÀNG!** Viên đạn bạc đã rời nòng!", view=None)
        self.shot_event.set()

class SniperRevengeView(View):
    def __init__(self, players, sniper_id, shot_event):
        super().__init__(timeout=15)
        self.sel = SniperRevengeSelect(players, sniper_id, shot_event)
        self.add_item(self.sel)

class DayVoteSelect(Select):
    def __init__(self, players, votes_dict, all_voted_event):
        self.players = players
        self.votes_dict = votes_dict
        self.all_voted_event = all_voted_event

        options = [
            discord.SelectOption(label="Bỏ qua (Không tống giam ai hôm nay)", value="SKIP", emoji="🕊️", description="Giữ nguyên đội hình hiện tại")
        ]
        for pid, p in players.items():
            if not p["imprisoned"]:
                n = WWI_NATIONS[p["nation_code"]]
                side = "🔵 Hiệp Ước" if p["cover_team"] == "Entente" else "🔴 Liên Minh"
                options.append(
                    discord.SelectOption(
                        label=f"Tống giam: {p['name']} ({n['name']})",
                        value=str(pid),
                        emoji=n["flag"],
                        description=f"Phe công khai: {side}"
                    )
                )
        super().__init__(placeholder="⚖️ Bỏ phiếu tống giam kẻ nghi là Gián Điệp...", min_values=1, max_values=1, options=options)

    async def callback(self, interaction: discord.Interaction):
        uid = interaction.user.id
        if uid not in self.players or self.players[uid]["imprisoned"]:
            return await interaction.response.send_message("❌ Bạn không có quyền bỏ phiếu!", ephemeral=True)

        choice = self.values[0]
        self.votes_dict[uid] = choice

        if choice == "SKIP":
            await interaction.response.send_message("🕊️ Bạn đã bỏ phiếu **Bỏ qua (Không tống giam ai)**.", ephemeral=True)
        else:
            target = self.players[int(choice)]
            await interaction.response.send_message(f"⚖️ Bạn đã bỏ phiếu đề nghị tống giam **{target['name']}**!", ephemeral=True)

        alive_humans = [pid for pid, pl in self.players.items() if not pl["is_ai"] and not pl["imprisoned"]]
        if all(pid in self.votes_dict for pid in alive_humans):
            self.all_voted_event.set()

class DayVoteView(View):
    def __init__(self, players, votes_dict, all_voted_event):
        super().__init__(timeout=30)
        self.add_item(DayVoteSelect(players, votes_dict, all_voted_event))

# ==========================================
# [7] VÒNG LẶP TRẬN ĐẤU CHÍNH (ĐÊM & NGÀY)
# ==========================================
async def abort_ww1(channel, players, reason):
    """Huỷ trận giữa chừng: trả lại lượt chơi, không tính thắng/thua."""
    for p in players.values():
        if not p["is_ai"]:
            u = get_user(p["user"].id)
            u["ww1_games"] = max(0, u["ww1_games"] - 1)
    save_local()
    why = {
        "idle": "⌛ **Trận đấu bị huỷ vì 5 phút không ai ra lệnh. Không tính thắng/thua.**",
        "host": "🛑 **Trận đấu đã bị huỷ theo lệnh `!huy`. Không tính thắng/thua.**",
    }.get(reason, "🛑 **Trận đấu đã bị huỷ.**")
    await channel.send(why)


async def run_ww1_battle(channel, players, has_spy_mode):
    session = bot.hub.get(f"ch{channel.id}")
    last_active = time.time()  # lần cuối có người thật ra lệnh / bỏ phiếu
    try:
        hp_entente, hp_central = 100, 100
        mor_entente, mor_central = 100, 100
        turn = 1
        last_chapter = ""
        fx_list = []

        ent_lines, cen_lines, speeches = [], [], []
        match_log = ["NHẬT KÝ ĐẠI CHIẾN THẾ GIỚI I"]
        for p in players.values():
            if not p["is_ai"]:
                u_db = get_user(p["user"].id)
                u_db["name"] = p["user"].name
                u_db["ww1_games"] += 1

            n = WWI_NATIONS[p["nation_code"]]
            tag = f"🤖 {p['name']}" if p["is_ai"] else p["user"].mention
            line = f"{n['flag']} **{n['name']}** ({tag})\n└ *{n['skill_name']}*"
            speeches.append(f"{n['flag']} **{n['name']}:** {n['quote']}")
            if p["cover_team"] == "Entente": ent_lines.append(line)
            else: cen_lines.append(line)

        intro_embed = discord.Embed(
            title="📜 TUYÊN BỐ CHIẾN TRANH — MẶT TRẬN CHÂU ÂU 1914",
            description="\n".join(speeches),
            color=0xe67e22
        )
        intro_embed.add_field(name="🔵 PHE HIỆP ƯỚC (ENTENTE)", value="\n".join(ent_lines) or "Không có", inline=True)
        intro_embed.add_field(name="🔴 PHE LIÊN MINH (CENTRAL)", value="\n".join(cen_lines) or "Không có", inline=True)
        intro_embed.add_field(
            name="🎭 PHÂN CÔNG CHỨC VỤ BỘ TỔNG THAM MƯU",
            value="Mỗi người chơi đã được cấp **1 Chức Vụ riêng biệt** (*Gián Điệp, Tình Báo, Công Binh, Quân Y, Bắn Tỉa, Thống Chế*). Hãy bấm nút bên dưới để xem ngay!",
            inline=False
        )

        await channel.send(embed=intro_embed, view=SecretDossierView(players))
        await asyncio.sleep(6)

        while hp_entente > 0 and hp_central > 0 and mor_entente > 0 and mor_central > 0 and turn <= 15:
            if session and session.cancelled:
                await abort_ww1(channel, players, session.reason)
                return
            event = random.choice(BATTLE_EVENTS)
            chap_title, chap_quote = get_chapter_info(turn)

            if chap_title != last_chapter:
                last_chapter = chap_title
                await channel.send(embed=discord.Embed(title=chap_title, description=f"*{chap_quote}*", color=0x9b59b6))
                await asyncio.sleep(2)

            for p in players.values():
                p["action"] = None
                p["target_id"] = None
                p["night_locked"] = False
                if p["skill_cd"] > 0:
                    p["skill_cd"] -= 1

            ent_codes = [q["nation_code"] for q in players.values() if q["cover_team"] == "Entente" and not q["imprisoned"]]
            cen_codes = [q["nation_code"] for q in players.values() if q["cover_team"] == "Central" and not q["imprisoned"]]
            night_img = await asyncio.to_thread(
                generate_battlefield_image, turn, "NIGHT", hp_entente, hp_central, mor_entente, mor_central,
                event["code"], fx_list, ent_codes, cen_codes)
            status_text = build_ascii_status(hp_entente, hp_central, mor_entente, mor_central)

            force_lines = []
            for p in players.values():
                n = WWI_NATIONS[p["nation_code"]]
                if p["imprisoned"]:
                    force_lines.append(f"⛓️ ~~{n['flag']} {p['name']}~~ *(Đã bị loại khỏi vòng chiến)*")
                else:
                    buff_s = "🔥[x2]" if p["buff"] else ""
                    cd_s = f"⏳[{p['skill_cd']}L]" if p["skill_cd"] > 0 else "⚡[Sẵn sàng]"
                    force_lines.append(f"{n['flag']} **{p['name']}**: {buff_s} {cd_s}")

            all_ready = asyncio.Event()
            night_view = NightActionView(players, all_ready)

            night_embed = discord.Embed(
                title=f"🌙 BAN ĐÊM (LƯỢT {turn}) — MÀN ĐÊM BUÔNG XUỐNG CHIẾN HÀO (25s)",
                description=(
                    f"{status_text}\n\n"
                    f"🌦️ **Thời tiết:** **{event['name']}** — *{event['desc']}*\n\n"
                    f"**📋 Tình trạng lực lượng:**\n" + "\n".join(force_lines)
                ),
                color=0x2c3e50
            )
            night_embed.set_footer(text="Bấm chọn hành động chiến đấu hoặc [🌟 Kỹ năng Chức vụ] / [🪪 Xem Vai Trò]!")

            if night_img:
                night_embed.set_image(url="attachment://ban_do_chien_truong.png")
                msg = await channel.send(embed=night_embed, file=night_img, view=night_view)
            else:
                msg = await channel.send(embed=night_embed, view=night_view)

            wres = await wait_or_cancel(session, all_ready, 25.0)

            try:
                await msg.edit(view=None)
            except:
                pass

            if wres == "cancel":
                await abort_ww1(channel, players, session.reason)
                return
            if any(p["action"] is not None for p in players.values() if not p["is_ai"] and not p["imprisoned"]):
                last_active = time.time()
            elif time.time() - last_active >= IDLE_TIMEOUT:
                await abort_ww1(channel, players, "idle")
                return

            logs = []
            fx_list = []
            dmg_hp_cen, dmg_hp_ent = 0, 0
            dmg_mor_cen, dmg_mor_ent = 0, 0
            heal_hp_ent, heal_hp_cen = 0, 0
            heal_mor_ent, heal_mor_cen = 0, 0

            if event["code"] == "ARTILLERY":
                dmg_hp_ent += 4; dmg_hp_cen += 4
                dmg_mor_ent += 4; dmg_mor_cen += 4
                logs.append("💣 **Mưa pháo kích:** Cả 2 phe chịu **-4 HP** và **-4 Sĩ khí**!")
            elif event["code"] == "ANTHEM":
                heal_mor_ent += 6; heal_mor_cen += 6
                logs.append("📯 **Khúc quân hành:** Tinh thần lên cao, cả 2 phe nhận **+6 Sĩ khí**!")
            elif event["code"] == "SNOW":
                dmg_mor_ent += 3; dmg_mor_cen += 3
                logs.append("❄️ **Bão tuyết:** Giá rét thấu xương, cả 2 phe chịu **-3 Sĩ khí**!")
            elif event["code"] == "SUPPLY_DROP":
                heal_hp_ent += 5; heal_hp_cen += 5
                logs.append("🪂 **Thả dù tiếp tế:** Hàng cứu trợ rơi xuống, cả 2 phe hồi **+5 HP**!")

            alive_ids = [pid for pid, pl in players.items() if not pl["imprisoned"]]
            for p in players.values():
                if p["imprisoned"]:
                    continue
                if not p["action"]:
                    if p["is_ai"]:
                        role = p["secret_role"]
                        if role == "GIAN_DIEP" and random.random() < 0.65:
                            p["action"] = "SABOTAGE"
                        elif role == "CONG_BINH" and len(alive_ids) > 1:
                            p["action"] = "PROTECT"
                            p["target_id"] = random.choice(alive_ids)
                        else:
                            choices = ["ATTACK", "DEFEND", "ARTILLERY", "SUPPLY"]
                            if p["skill_cd"] == 0:
                                choices.extend(["SKILL", "SKILL"])
                            p["action"] = random.choice(choices)
                    else:
                        p["action"] = random.choice(["DEFEND", "ARTILLERY"])

            active_players = [p for p in players.values() if not p["imprisoned"]]

            # Chụp lại trạng thái buff đầu lượt để tránh lỗi lệch thứ tự khi dùng US_LEND_LEASE / ALPINI_RAID
            turn_buffs = {pid: p["buff"] for pid, p in players.items()}
            for p in active_players:
                p["buff"] = False

            protected_ids = set()
            for p in active_players:
                if p["action"] == "PROTECT" and p["target_id"] is not None:
                    protected_ids.add(p["target_id"])

            ent_def = sum(1 for p in active_players if p["cover_team"] == "Entente" and p["action"] == "DEFEND")
            cen_def = sum(1 for p in active_players if p["cover_team"] == "Central" and p["action"] == "DEFEND")

            ent_gallipoli = any(p["cover_team"] == "Entente" and p["action"] == "SKILL" and WWI_NATIONS[p["nation_code"]]["skill_code"] == "GALLIPOLI_HOLD" for p in active_players)
            cen_gallipoli = any(p["cover_team"] == "Central" and p["action"] == "SKILL" and WWI_NATIONS[p["nation_code"]]["skill_code"] == "GALLIPOLI_HOLD" for p in active_players)

            ent_skoda = any(p["cover_team"] == "Entente" and p["action"] == "SKILL" and WWI_NATIONS[p["nation_code"]]["skill_code"] == "SKODA_SIEGE" for p in active_players)
            cen_skoda = any(p["cover_team"] == "Central" and p["action"] == "SKILL" and WWI_NATIONS[p["nation_code"]]["skill_code"] == "SKODA_SIEGE" for p in active_players)

            ent_gas = any(p["cover_team"] == "Entente" and p["action"] == "SKILL" and WWI_NATIONS[p["nation_code"]]["skill_code"] == "GAS_STORM" for p in active_players)
            cen_gas = any(p["cover_team"] == "Central" and p["action"] == "SKILL" and WWI_NATIONS[p["nation_code"]]["skill_code"] == "GAS_STORM" for p in active_players)

            if ent_skoda: cen_def = 0
            if cen_skoda: ent_def = 0
            reflect_dmg = 5 if event["code"] == "FOG" else 12

            for pid, p in list(players.items()):
                if p["imprisoned"]:
                    continue
                act = p["action"]
                team = p["cover_team"]
                n = WWI_NATIONS[p["nation_code"]]
                mult = 2 if turn_buffs.get(pid, False) else 1
                enemy_before = dmg_hp_cen if team == "Entente" else dmg_hp_ent
                is_striker = (p["secret_role"] == "THONG_CHE")

                tech = {"phaobinh": 0, "thietgiap": 0, "quany": 0, "haucan": 0}
                if not p["is_ai"]:
                    tech = get_user(p["user"].id)["tech"]

                if act == "INVESTIGATE":
                    logs.append("🔍 **Cục Trưởng Tình Báo** đã âm thầm đối chiếu hồ sơ mật trong đêm.")

                elif act == "PROTECT":
                    logs.append("🛡️ **Tư Lệnh Công Binh** đã triển khai đội tuần tra canh gác ban đêm.")

                elif act == "MEDIC_HEAL":
                    fx_list.append("HEAL")
                    if team == "Entente":
                        heal_hp_ent += 25; heal_mor_ent += 15
                        logs.append("🏥 **Trưởng Quân Y** mở kho **Thuốc Cứu Viện**: **Phe Hiệp Ước** hồi **+25 HP** & **+15 Sĩ khí**!")
                    else:
                        heal_hp_cen += 25; heal_mor_cen += 15
                        logs.append("🏥 **Trưởng Quân Y** mở kho **Thuốc Cứu Viện**: **Phe Liên Minh** hồi **+25 HP** & **+15 Sĩ khí**!")

                elif act == "MEDIC_POISON":
                    tid = p["target_id"]
                    if tid in players and not players[tid]["imprisoned"]:
                        victim = players[tid]
                        vn = WWI_NATIONS[victim["nation_code"]]
                        if tid in protected_ids:
                            logs.append(f"🛡️ **ÁM SÁT THẤT BẠI!** Độc dược của Quân Y nhắm vào **{vn['flag']} {victim['name']}** đã bị Công Binh phát hiện và ngăn chặn!")
                        else:
                            victim["imprisoned"] = True
                            logs.append(f"☠️ **BIẾN CỐ BAN ĐÊM!** **{vn['flag']} {victim['name']}** đã gục ngã vì **Độc Dược** của Trưởng Quân Y và bị loại khỏi vòng chiến!")

                elif act == "SABOTAGE":
                    if pid in protected_ids:
                        logs.append("🛡️ **PHÁ HOẠI BẤT THÀNH!** Đội Công Binh tuần tra đêm đã kịp thời tháo gỡ quả bom hẹn giờ trong kho đạn!")
                    else:
                        fx_list.append("SABOTAGE")
                        p["score"] = p.get("score", 0) + 14
                        if team == "Entente":
                            dmg_hp_ent += 14; dmg_mor_ent += 12
                            logs.append("💥 **BÁO ĐỘNG ĐỎ!** Kho thuốc súng của **Phe Hiệp Ước** bất ngờ phát nổ từ bên trong (**-14 HP**, **-12 Sĩ khí**)! Có Gián Điệp!")
                        else:
                            dmg_hp_cen += 14; dmg_mor_cen += 12
                            logs.append("💥 **BÁO ĐỘNG ĐỎ!** Tuyến tiếp tế của **Phe Liên Minh** bị đặt bom phá hoại từ bên trong (**-14 HP**, **-12 Sĩ khí**)! Có Gián Điệp!")

                elif act == "DEFEND":
                    logs.append(f"🛡️ **{n['flag']} {n['name']}** đào sâu chiến hào, sẵn sàng đánh chặn.")

                elif act == "SUPPLY":
                    p["buff"] = True
                    h_hp = 6 + tech["quany"] * 2
                    h_mor = 10 + tech["haucan"] * 3
                    if team == "Entente":
                        heal_hp_ent += h_hp; heal_mor_ent += h_mor
                    else:
                        heal_hp_cen += h_hp; heal_mor_cen += h_mor
                    logs.append(f"💰 **{n['flag']} {n['name']}** tiếp tế hậu cần (**+{h_hp} HP**, **+{h_mor} Sĩ khí** & **x2 sát thương** lượt sau).")

                elif act == "ARTILLERY":
                    fx_list.append("ARTILLERY")
                    base_art = 10 + tech["phaobinh"] * 2
                    if event["code"] == "AIR_SUPPORT": base_art += 5
                    if is_striker: base_art = int(base_art * 1.5)
                    dmg_hp = base_art * mult
                    dmg_mor = 8 * mult
                    bonus_tag = " *(+50% Thống Chế)*" if is_striker else ""
                    if team == "Entente":
                        dmg_hp_cen += dmg_hp; dmg_mor_cen += dmg_mor
                    else:
                        dmg_hp_ent += dmg_hp; dmg_mor_ent += dmg_mor
                    logs.append(f"💣 **{n['flag']} {n['name']}** nã pháo tầm xa{bonus_tag}: **-{dmg_hp} HP** & **-{dmg_mor} Sĩ khí** địch!")

                elif act == "ATTACK":
                    fx_list.append("ATTACK")
                    base_atk = 15 + tech["thietgiap"] * 2
                    if event["code"] == "MUD": base_atk -= 5
                    if event["code"] == "SNOW": base_atk -= 3
                    if event["code"] == "AIR_SUPPORT": base_atk += 5
                    if is_striker: base_atk = int(base_atk * 1.5)
                    dmg = base_atk * mult
                    bonus_tag = " *(+50% Thống Chế)*" if is_striker else ""

                    if team == "Entente":
                        if cen_gas: dmg = int(dmg * 0.5)
                        if cen_gallipoli:
                            logs.append(f"🛡️ **{n['flag']} {n['name']}** xung phong nhưng bị phòng tuyến Gallipoli chặn đứng!")
                        elif cen_def > 0:
                            dmg_hp_ent += reflect_dmg; dmg_mor_ent += 6
                            logs.append(f"💥 **{n['flag']} {n['name']}** vướng chiến hào phe Liên Minh, bị phản **-{reflect_dmg} HP** & **-6 Sĩ khí**!")
                        else:
                            dmg_hp_cen += dmg; dmg_mor_cen += 8
                            logs.append(f"⚔️ **{n['flag']} {n['name']}** dẫn bộ binh xung phong{bonus_tag} gây **-{dmg} HP** & **-8 Sĩ khí**!")
                    else:
                        if ent_gas: dmg = int(dmg * 0.5)
                        if ent_gallipoli:
                            logs.append(f"🛡️ **{n['flag']} {n['name']}** xung phong nhưng bị phòng tuyến chặn đứng!")
                        elif ent_def > 0:
                            dmg_hp_cen += reflect_dmg; dmg_mor_cen += 6
                            logs.append(f"💥 **{n['flag']} {n['name']}** vướng chiến hào phe Hiệp Ước, bị phản **-{reflect_dmg} HP** & **-6 Sĩ khí**!")
                        else:
                            dmg_hp_ent += dmg; dmg_mor_ent += 8
                            logs.append(f"⚔️ **{n['flag']} {n['name']}** dẫn bộ binh xung phong{bonus_tag} gây **-{dmg} HP** & **-8 Sĩ khí**!")

                elif act == "SKILL":
                    fx_list.append("SKILL")
                    p["skill_cd"] = 2
                    scode = n["skill_code"]

                    if scode == "TANK_MARK1":
                        dmg = 24 * mult
                        dmg_hp_cen += dmg; dmg_mor_cen += 10
                        logs.append(f"🚜 **{n['flag']} {n['name']}** tung **Xe tăng Mark I** nghiền nát chiến hào: **-{dmg} HP** & **-10 Sĩ khí**!")

                    elif scode == "VERDUN_WALL":
                        heal_hp_ent += 18; heal_mor_ent += 12; dmg_hp_cen += 12
                        logs.append(f"🏰 **{n['flag']} {n['name']}** kích hoạt **Pháo đài Verdun**: Hồi **+18 HP**, **+12 Sĩ khí** & phản **12 HP**!")

                    elif scode == "BRUSILOV_RUSH":
                        dmg = 34 * mult
                        dmg_hp_cen += dmg; dmg_mor_cen += 12; dmg_hp_ent += 10
                        logs.append(f"🌊 **{n['flag']} {n['name']}** mở **Chiến dịch Brusilov**: Gây **-{dmg} HP** địch nhưng tự hao **10 HP**!")

                    elif scode == "ALPINI_RAID":
                        dmg = 18 * mult
                        dmg_hp_cen += dmg; dmg_mor_cen += 8
                        stolen = False
                        for eid, enemy in players.items():
                            if not enemy["imprisoned"] and enemy["cover_team"] == "Central" and (turn_buffs.get(eid) or enemy["buff"]):
                                turn_buffs[eid] = False
                                enemy["buff"] = False
                                p["buff"] = True
                                stolen = True
                                break
                        extra = " và cướp thành công kho đạn x2 của địch!" if stolen else "!"
                        logs.append(f"🏔️ **{n['flag']} {n['name']}** tung **Đột kích Alpini** gây **-{dmg} HP**{extra}")

                    elif scode == "US_LEND_LEASE":
                        heal_mor_ent += 15
                        for ally in active_players:
                            if ally["cover_team"] == "Entente":
                                ally["buff"] = True
                        logs.append(f"🚢 **{n['flag']} {n['name']}** tung **Viện trợ Đại Tây Dương**: **+15 Sĩ khí** và **x2 sát thương** lượt sau cho toàn phe!")

                    elif scode == "GAS_STORM":
                        fx_list.append("GAS")
                        dmg = 22 * mult
                        dmg_hp_ent += dmg; dmg_mor_ent += 18
                        logs.append(f"☣️ **{n['flag']} {n['name']}** thả **Bão thép & Khí độc**: Gây **-{dmg} HP**, **-18 Sĩ khí** và làm suy yếu đòn xung phong địch!")

                    elif scode == "SKODA_SIEGE":
                        dmg = 20 * mult
                        dmg_hp_ent += dmg; dmg_mor_ent += 10
                        logs.append(f"💣 **{n['flag']} {n['name']}** khai hỏa **Siêu pháo Skoda 305mm**: Thổi bay chiến hào địch + gây **-{dmg} HP**!")

                    elif scode == "GALLIPOLI_HOLD":
                        heal_mor_cen += 10; dmg_hp_ent += 14
                        logs.append(f"🛡️ **{n['flag']} {n['name']}** dựng phòng tuyến **Tử thủ Gallipoli**: Vô hiệu hóa đòn địch, **+10 Sĩ khí** & phản **14 HP**!")

                    elif scode == "BALKAN_AMBUSH":
                        enemy_spec = any(
                            e["cover_team"] == "Entente" and (e["action"] in ["SUPPLY", "SKILL"] or turn_buffs.get(eid) or e["buff"])
                            for eid, e in players.items() if not e["imprisoned"]
                        )
                        dmg = (34 if enemy_spec else 18) * mult
                        dmg_hp_ent += dmg; dmg_mor_ent += 12
                        logs.append(f"🗡️ **{n['flag']} {n['name']}** tung **Phục kích Balkan** cắt đường tiếp tế: **-{dmg} HP** & **-12 Sĩ khí**!")

                enemy_after = dmg_hp_cen if team == "Entente" else dmg_hp_ent
                p["score"] = p.get("score", 0) + max(0, enemy_after - enemy_before)

            if cen_gallipoli: dmg_hp_cen = 0
            if ent_gallipoli: dmg_hp_ent = 0

            hp_entente = max(0, min(100, hp_entente + heal_hp_ent - dmg_hp_ent))
            hp_central = max(0, min(100, hp_central + heal_hp_cen - dmg_hp_cen))
            mor_entente = max(0, min(100, mor_entente + heal_mor_ent - dmg_mor_ent))
            mor_central = max(0, min(100, mor_central + heal_mor_cen - dmg_mor_cen))

            match_log.append(f"\n=== LƯỢT {turn} — {event['name']} ===")
            match_log.extend(logs)
            match_log.append(f"-> Hiệp Ước {hp_entente} HP / {mor_entente} SK  |  Liên Minh {hp_central} HP / {mor_central} SK")
            day_img = await asyncio.to_thread(
                generate_battlefield_image, turn, "DAY", hp_entente, hp_central, mor_entente, mor_central,
                event["code"], fx_list, ent_codes, cen_codes)
            day_embed = discord.Embed(
                title=f"☀️ BAN NGÀY (LƯỢT {turn}) — NHẬT BÁO MẶT TRẬN SÁNG SỚM",
                description="\n".join(logs),
                color=0xf39c12
            )
            day_embed.add_field(name="📊 Cục diện chiến tuyến", value=build_ascii_status(hp_entente, hp_central, mor_entente, mor_central), inline=False)

            if hp_entente <= 0 or hp_central <= 0 or mor_entente <= 0 or mor_central <= 0:
                if day_img:
                    day_embed.set_image(url="attachment://ban_do_chien_truong.png")
                    await channel.send(embed=day_embed, file=day_img)
                else:
                    await channel.send(embed=day_embed)
                break

            still_alive = [p for p in players.values() if not p["imprisoned"]]
            if has_spy_mode and len(still_alive) >= 3:
                votes = {}
                all_voted = asyncio.Event()
                day_embed.add_field(
                    name="⚖️ HỘI NGHỊ QUÂN SỰ — TRUY TÌM GIÁN ĐIỆP (30 GIÂY)",
                    value="Hãy thảo luận trên kênh chat và chọn 1 nghi phạm ở thanh menu bên dưới để **Tống giam** (hoặc chọn **Bỏ qua**)!",
                    inline=False
                )
                vote_view = DayVoteView(players, votes, all_voted)
                if day_img:
                    day_embed.set_image(url="attachment://ban_do_chien_truong.png")
                    vote_msg = await channel.send(embed=day_embed, file=day_img, view=vote_view)
                else:
                    vote_msg = await channel.send(embed=day_embed, view=vote_view)

                vres = await wait_or_cancel(session, all_voted, 30.0)

                try:
                    await vote_msg.edit(view=None)
                except:
                    pass

                if vres == "cancel":
                    await abort_ww1(channel, players, session.reason)
                    return
                if any(pid in votes for pid, pl in players.items() if not pl["is_ai"]):
                    last_active = time.time()

                # Bot AI cũng tham gia bỏ phiếu nếu có người bị nghi ngờ
                alive_ids_vote = [pid for pid, pl in players.items() if not pl["imprisoned"]]
                for pid, pl in players.items():
                    if pl["is_ai"] and not pl["imprisoned"]:
                        if random.random() < 0.45:
                            votes[pid] = "SKIP"
                        else:
                            cands = [x for x in alive_ids_vote if x != pid]
                            votes[pid] = str(random.choice(cands)) if cands else "SKIP"

                tally = defaultdict(int)
                for v in votes.values():
                    if v != "SKIP":
                        tally[int(v)] += 1

                if tally:
                    max_votes = max(tally.values())
                    top_candidates = [pid for pid, cnt in tally.items() if cnt == max_votes]
                    if len(top_candidates) == 1:
                        accused_id = top_candidates[0]
                        accused = players[accused_id]
                        accused["imprisoned"] = True
                        an = WWI_NATIONS[accused["nation_code"]]
                        arole = ROLES_INFO[accused["secret_role"]]

                        if accused["secret_role"] == "GIAN_DIEP":
                            if accused["cover_team"] == "Entente":
                                mor_entente = min(100, mor_entente + 15)
                            else:
                                mor_central = min(100, mor_central + 15)
                            await channel.send(embed=discord.Embed(
                                title="🚨 VẠCH MẶT THÀNH CÔNG GIÁN ĐIỆP HAI MANG!",
                                description=(
                                    f"Hội nghị đã bỏ phiếu tống giam **{an['flag']} {accused['name']}** ({max_votes} phiếu)!\n"
                                    f"Khám xét tư trang phát hiện mật mã của phe địch — hắn chính là **{arole['name']}**!\n"
                                    f"🎉 Toàn quân phấn chấn: **+15 Sĩ khí**!"
                                ),
                                color=0x2ecc71
                            ))
                        else:
                            if accused["cover_team"] == "Entente":
                                mor_entente = max(0, mor_entente - 12)
                            else:
                                mor_central = max(0, mor_central - 12)
                            await channel.send(embed=discord.Embed(
                                title="😱 ÁN OAN TRONG BỘ THAM MƯU!",
                                description=(
                                    f"Hội nghị đã bỏ phiếu tống giam **{an['flag']} {accused['name']}** ({max_votes} phiếu)!\n"
                                    f"Nhưng hồ sơ cho thấy ngài ấy là **{arole['name']}** hoàn toàn trung thành!\n"
                                    f"💔 Sự nghi kỵ bao trùm chiến hào: **-12 Sĩ khí**!"
                                ),
                                color=0xe74c3c
                            ))

                            if accused["secret_role"] == "BAN_TIA" and not accused["sniper_used"]:
                                accused["sniper_used"] = True
                                alive_targets = [pid for pid, pl in players.items() if not pl["imprisoned"] and pid != accused_id]
                                if alive_targets:
                                    if accused["is_ai"]:
                                        shot_id = random.choice(alive_targets)
                                        victim = players[shot_id]
                                        victim["imprisoned"] = True
                                        vn = WWI_NATIONS[victim["nation_code"]]
                                        await channel.send(f"🔫 **PHÁT SÚNG CUỐI CÙNG!** Trước khi bị áp giải vào ngục, **Sĩ Quan Bắn Tỉa {accused['name']}** đã rút súng bắn gục **{vn['flag']} {victim['name']}** ({ROLES_INFO[victim['secret_role']]['name']})!")
                                    else:
                                        shot_ev = asyncio.Event()
                                        s_view = SniperRevengeView(players, accused_id, shot_ev)
                                        s_msg = await channel.send(
                                            f"🔫 **KỸ NĂNG SĨ QUAN BẮN TỈA KÍCH HOẠT!** {accused['user'].mention}, bạn có **15 giây** để bóp cò kéo theo 1 kẻ tình nghi!",
                                            view=s_view
                                        )
                                        try:
                                            await asyncio.wait_for(shot_ev.wait(), timeout=15.0)
                                        except asyncio.TimeoutError:
                                            pass
                                        try:
                                            await s_msg.edit(view=None)
                                        except:
                                            pass

                                        if s_view.sel.chosen_target and s_view.sel.chosen_target != "NONE":
                                            shot_id = int(s_view.sel.chosen_target)
                                            victim = players[shot_id]
                                            victim["imprisoned"] = True
                                            vn = WWI_NATIONS[victim["nation_code"]]
                                            await channel.send(f"💥 **ĐOÀNG!** Viên đạn bạc của **{accused['name']}** đã hạ gục **{vn['flag']} {victim['name']}** — Chức vụ: **{ROLES_INFO[victim['secret_role']]['name']}**!")
                    else:
                        await channel.send("⚖️ **Phiếu bầu hòa nhau!** Hội nghị không thể đi đến thống nhất, không ai bị tống giam hôm nay.")
                else:
                    await channel.send("🕊️ **Hội nghị kết thúc êm đẹp:** Không có nghi phạm nào bị tống giam.")
            else:
                if day_img:
                    day_embed.set_image(url="attachment://ban_do_chien_truong.png")
                    await channel.send(embed=day_embed, file=day_img)
                else:
                    await channel.send(embed=day_embed)

            turn += 1
            await asyncio.sleep(3)

        ent_alive = (hp_entente > 0 and mor_entente > 0)
        cen_alive = (hp_central > 0 and mor_central > 0)

        if ent_alive and cen_alive:  # hết 15 lượt mà chưa phân thắng bại → so tổng lực lượng
            ent_pts, cen_pts = hp_entente + mor_entente, hp_central + mor_central
            if ent_pts > cen_pts:
                win_team = "Entente"
                reason = f"Hết 15 lượt giao tranh, Hiệp Ước chiếm ưu thế lực lượng ({ent_pts} so với {cen_pts} điểm)!"
            elif cen_pts > ent_pts:
                win_team = "Central"
                reason = f"Hết 15 lượt giao tranh, Liên Minh chiếm ưu thế lực lượng ({cen_pts} so với {ent_pts} điểm)!"
            else:
                win_team = "DRAW"
                reason = "Hết 15 lượt giao tranh, lực lượng hai bên cân bằng tuyệt đối."
        elif ent_alive and not cen_alive:
            win_team = "Entente"
            reason = "Quân đội Liên Minh Trung Tâm đã sụp đổ hoàn toàn!" if hp_central <= 0 else "Sĩ khí quân Liên Minh tan rã, binh sĩ đồng loạt buông súng đầu hàng!"
        elif cen_alive and not ent_alive:
            win_team = "Central"
            reason = "Phòng tuyến phe Hiệp Ước bị nghiền nát hoàn toàn!" if hp_entente <= 0 else "Binh biến nổ ra khắp Paris và London vì sĩ khí chạm đáy!"
        else:
            win_team = "DRAW"
            reason = "Cả hai phòng tuyến cùng sụp đổ trong cùng một đêm."

        if win_team == "Entente":
            banner = "🔵 PHE HIỆP ƯỚC (ENTENTE) ĐẠI THẮNG!"
            epilogue = f"🕊️ **Hiệp định Đình chiến Compiègne được ký kết!**\n*{reason} Khải Hoàn Môn rợp bóng cờ hoa đón đoàn quân chiến thắng trở về!*"
            color = 0x3498db
        elif win_team == "Central":
            banner = "🔴 PHE LIÊN MINH TRUNG TÂM (CENTRAL) ĐẠI THẮNG!"
            epilogue = f"🦅 **Khúc khải hoàn vang vọng tại Berlin và Vienna!**\n*{reason} Trật tự thế giới mới chính thức được thiết lập!*"
            color = 0xe74c3c
        else:
            banner = "🏳️ HÒA NHAU — HÒA BÌNH TRONG DANH DỰ!"
            epilogue = f"*{reason} Cả hai khối liên minh đều kiệt quệ sau những năm tháng chiến hào đẫm máu và buộc phải ký hòa ước ngừng bắn.*"
            color = 0x95a5a6

        reward_lines = []
        winners_list = []
        for p in players.values():
            n = WWI_NATIONS[p["nation_code"]]
            role_tag = ROLES_INFO[p["secret_role"]]["name"]

            if p["is_ai"]:
                reward_lines.append(f"🤖 {n['flag']} **{p['name']}** *({role_tag})*")
                continue

            u_db = get_user(p["user"].id)
            if win_team == "DRAW":
                u_db["money"] += 150000
                reward_lines.append(f"🤝 {n['flag']} **{p['user'].name}** [{role_tag}]: +150,000 Vàng (hòa)")
            elif p["true_team"] == win_team:
                bonus = 500000 if p["secret_role"] == "GIAN_DIEP" else 300000
                u_db["money"] += bonus
                u_db["ww1_wins"] += 1
                winners_list.append(f"{n['flag']} {p['user'].name}")
                reward_lines.append(f"🏆 {n['flag']} **{p['user'].name}** [{role_tag}]: +{bonus:,} Vàng | +1 Chiến công")
            else:
                u_db["money"] += 80000
                reward_lines.append(f"🎖️ {n['flag']} **{p['user'].name}** [{role_tag}]: +80,000 Vàng")

        await save_system()

        top = max(players.values(), key=lambda q: q.get("score", 0))
        mvp_text = f"{top['name']} ({WWI_NATIONS[top['nation_code']]['name']}) — {top.get('score', 0)} sát thương" if top.get("score", 0) > 0 else ""
        if win_team == "DRAW":
            flag_codes = [q["nation_code"] for q in players.values()]
        else:
            flag_codes = [q["nation_code"] for q in players.values() if q["cover_team"] == win_team]
        final_img = await asyncio.to_thread(
            generate_victory_image, win_team, reason, turn - 1, hp_entente, hp_central, mor_entente, mor_central, flag_codes, mvp_text)
        end_embed = discord.Embed(
            title=f"🏆 {banner}",
            description=f"{epilogue}\n\n**🎁 BẢNG CÔNG BỐ CHỨC VỤ & PHONG THƯỞNG:**\n" + "\n".join(reward_lines),
            color=color
        )
        end_embed.set_footer(text="Dùng lệnh !nangcap để nâng cấp công nghệ quân sự cho trận tiếp theo!")

        if final_img:
            end_embed.set_image(url="attachment://ket_qua_chien_dich.png")
            await channel.send(embed=end_embed, file=final_img)
        else:
            await channel.send(embed=end_embed)

        match_log.append(f"\nKẾT QUẢ: {banner} — {reason}")
        for p in players.values():
            match_log.append(f"{p['name']} | {WWI_NATIONS[p['nation_code']]['name']} | {ROLES_INFO[p['secret_role']]['short']} | phe thật: {p['true_team']}")
        await channel.send("📎 **Nhật ký trận đấu** (file .txt):", file=text_file(match_log, "nhat_ky_dai_chien.txt"))

        hall = bot.get_channel(ID_KENH_CA_HIEM)
        if hall and winners_list:
            await hall.send(embed=discord.Embed(
                title="🎖️ BẢNG VÀNG CHIẾN THẮNG ĐẠI CHIẾN THẾ GIỚI I",
                description=f"**Phe thắng:** {banner}\n**Các tư lệnh chiến thắng:** {', '.join(winners_list)}",
                color=0xf1c40f
            ))

    finally:
        if channel.id in ACTIVE_GAMES:
            ACTIVE_GAMES.remove(channel.id)
        bot.hub.unregister(f"ch{channel.id}")

# ==========================================
# [8] GIAO DIỆN NÂNG CẤP CÔNG NGHỆ & HƯỚNG DẪN
# ==========================================
class UpgradeSelect(Select):
    def __init__(self, user_id):
        self.user_id = user_id
        u = get_user(user_id)
        options = []
        for key, info in TECH_TREE.items():
            lvl = u["tech"][key]
            cost = info["base_cost"] * (lvl + 1)
            status = "MAX CẤP" if lvl >= info["max_lvl"] else f"Giá: {cost:,} Vàng"
            options.append(
                discord.SelectOption(
                    label=f"{info['name']} (Cấp {lvl}/{info['max_lvl']})",
                    value=key,
                    description=f"{status} • {info['desc'][:55]}"
                )
            )
        super().__init__(placeholder="🔧 Chọn nhánh công nghệ quân sự muốn nâng cấp...", min_values=1, max_values=1, options=options)

    async def callback(self, interaction: discord.Interaction):
        if interaction.user.id != self.user_id:
            return await interaction.response.send_message("⚠️ Hãy gõ `!nangcap` của riêng bạn!", ephemeral=True)

        u = get_user(self.user_id)
        key = self.values[0]
        info = TECH_TREE[key]
        lvl = u["tech"][key]

        if lvl >= info["max_lvl"]:
            return await interaction.response.send_message(f"✨ **{info['name']}** đã đạt cấp tối đa!", ephemeral=True)

        cost = info["base_cost"] * (lvl + 1)
        if u["money"] < cost:
            return await interaction.response.send_message(f"❌ Không đủ ngân sách! Cần **{cost:,} Vàng** (Bạn có {u['money']:,} Vàng).", ephemeral=True)

        u["money"] -= cost
        u["tech"][key] += 1
        await save_system()

        await interaction.response.send_message(
            f"🆙 Nâng cấp thành công **{info['name']}** lên **Cấp {u['tech'][key]}**!\n"
            f"💰 Ngân sách còn lại: **{u['money']:,} Vàng**.",
            ephemeral=True
        )

class UpgradeView(View):
    def __init__(self, user_id):
        super().__init__(timeout=120)
        self.add_item(UpgradeSelect(user_id))

class HelpSelect(Select):
    def __init__(self):
        options = [
            discord.SelectOption(label="🏦 Luật Chơi Cướp Ngân Hàng (Nâng Cấp)", description="5 Địa điểm, 8 Nhân vật, Trang bị & Twist Phản Bội", emoji="💰", value="cuop"),
            discord.SelectOption(label="⚔️ Luật Chơi Đại Chiến Thế Giới I", description="Cơ chế Ma Sói, Bỏ phiếu và 6 vai trò riêng", emoji="🪖", value="luat"),
            discord.SelectOption(label="🏳️ 9 Quốc Gia & Tuyệt Chiêu", description="Kỹ năng riêng của từng đế quốc", emoji="🌍", value="quocgia"),
            discord.SelectOption(label="🔧 Nâng Cấp Công Nghệ", description="Cách dùng vàng nâng cấp sức mạnh", emoji="🚜", value="congnghe"),
            discord.SelectOption(label="🃏 Luật Xì Dách", description="Đấu Nhà Cái, Xì Bàng, Ngũ Linh, Gấp đôi", emoji="🃏", value="xidach"),
            discord.SelectOption(label="⛏️ Luật Đào Vàng", description="Dò mìn trên lưới 4x5, rút tiền lúc nào cũng được", emoji="⛏️", value="daovang"),
            discord.SelectOption(label="🐾 Nuôi Thú Cưng & Thám Hiểm", description="Trứng, cho ăn, săn thú, thám hiểm, phụ kiện, nâng sao, chợ thú", emoji="🐾", value="thucung"),
            discord.SelectOption(label="🏇 Đua Ngựa", description="6 ngựa mỗi cuộc, sảnh cược 1 giờ, cược tối đa 100M", emoji="🏇", value="duangua"),
            discord.SelectOption(label="🕵️ Phá Án", description="Điều tra 5 manh mối, thảo luận rồi bỏ phiếu chọn thủ phạm", emoji="🕵️", value="phaan"),
            discord.SelectOption(label="🎰 Tài Xỉu • Quay Hũ • Đoán Số", description="Ba game cược nhanh chơi một mình", emoji="🎰", value="casino"),
            discord.SelectOption(label="🌌 Chú Thuật Hồi Chiến (JJK)", description="Đấu theo lượt, lãnh địa, boss co-op", emoji="🌌", value="jjk"),
            discord.SelectOption(label="📈 Chứng Khoán Hư Cấu", description="6 cổ phiếu, tin thật/giả, mật báo, bán khống, phòng riêng", emoji="📈", value="chungkhoan"),
            discord.SelectOption(label="📜 Danh Sách Lệnh Tiếng Việt", description="Tất cả lệnh điều khiển bot", emoji="💻", value="lenh"),
        ]
        super().__init__(placeholder="🔻 Chọn mục bạn muốn xem hướng dẫn...", min_values=1, max_values=1, options=options)

    async def callback(self, interaction: discord.Interaction):
        val = self.values[0]
        embed = discord.Embed(color=0x2f3136)

        if val == "cuop":
            embed.title = "🏦 HƯỚNG DẪN PHI VỤ CƯỚP NGÂN HÀNG (PHIÊN BẢN NÂNG CẤP)"
            embed.description = (
                "• Gõ **`!cuopnganhang`** (hoặc `!heist`, `!cuop`) để lập băng cướp từ **1–8 người** (có thể thêm **+ Bot AI**).\n"
                "• **7 Địa Điểm Đột Nhập:** *Ngân Hàng Trung Ương, Bảo Tàng Kim Cương, Siêu Sòng Bạc Macau, Tàu Chở Vàng, Kho Dự Trữ Fort Knox, Hầm Đen Thụy Sĩ, Hầm Thiên Hà* (quỹ lên đến **11 triệu Vàng**).\n"
                "• **Chặng 6:** Hầm Đen (từ độ khó Địa Ngục) và Hầm Thiên Hà (từ Cực Khó) có thêm chặng phụ → đủ 6 chặng, **chặng 6 nhận thưởng thêm Vàng** (+4M / +7M).\n"
                "• **8 Nhân Vật Chuyên Biệt:** *Hacker, Chất Nổ, Tay Súng, Quái Xế, Siêu Trộm, Ngụy Trang, Bác Sĩ, Ông Trùm* — mỗi người có kỹ năng bị động + **1 Tuyệt chiêu kích hoạt** trong trận!\n"
                "• **4 Trang Bị Hỗ Trợ:** Mua thêm *Thiết bị phá sóng, Áo giáp Kevlar, Máy khoan kim cương, Trực thăng nóc nhà* trước giờ G.\n"
                "• **Cú Twist Cuối Trận:** Khi tẩu thoát thành công, cả nhóm bí mật chọn **🤝 Chia Đều** (+20% thưởng đồng đội) hay **🗡️ Ôm Tiền Bỏ Trốn**!"
            )
        elif val == "luat":
            embed.title = "⚔️ LUẬT CHƠI & 6 CHỨC VỤ MA SÓI"
            embed.description = GAME_RULES_TEXT
        elif val == "quocgia":
            embed.title = "🏳️ 9 CƯỜNG QUỐC THAM CHIẾN"
            ent = "\n".join([f"{v['flag']} **{v['name']}** — *{v['skill_name']}*: {v['skill_desc']}" for v in WWI_NATIONS.values() if v["team"] == "Entente"])
            cen = "\n".join([f"{v['flag']} **{v['name']}** — *{v['skill_name']}*: {v['skill_desc']}" for v in WWI_NATIONS.values() if v["team"] == "Central"])
            embed.add_field(name="🔵 Phe Hiệp Ước", value=ent, inline=False)
            embed.add_field(name="🔴 Phe Liên Minh Trung Tâm", value=cen, inline=False)
        elif val == "congnghe":
            embed.title = "🔧 HỆ THỐNG NGHIÊN CỨU CÔNG NGHỆ"
            embed.description = "Dùng Vàng thưởng sau mỗi trận thắng để nâng cấp vĩnh viễn 4 nhánh công nghệ qua lệnh `!nangcap`:\n\n" + "\n".join(
                [f"• **{v['name']}** (Tối đa Lv{v['max_lvl']}): {v['desc']}" for v in TECH_TREE.values()]
            )
        elif val == "xidach":
            embed.title = "🃏 XÌ DÁCH ĐẤU NHÀ CÁI"
            embed.description = (
                "Gõ **`!xidach <cược>`** (alias `!xd`, `!bj`) — ví dụ `!xd 50k`, `!xd 1m`, `!xd all`.\n"
                "• **Xì Bàng** (2 Át) thắng x3 • **Xì Dách** (Át + 10/J/Q/K) và **Ngũ Linh** (5 lá ≤ 21) thắng x2.\n"
                "• Còn lại so điểm gần 21, trên 21 là **Quắc**. Nhà cái rút đến khi ≥ 17.\n"
                "• Nút **Gấp đôi** chỉ ở lượt đầu: x2 cược, rút đúng 1 lá."
            )
        elif val == "daovang":
            embed.title = "⛏️ ĐÀO VÀNG — DÒ MÌN"
            embed.description = (
                "Gõ **`!daovang <cược> [số_mìn]`** (alias `!mine`) — ví dụ `!daovang 50k 5`.\n"
                "• Lưới 4x5 = 20 ô, giấu 2–10 quả mìn. Mỗi 💎 an toàn làm hệ số thưởng tăng.\n"
                "• Bấm **💰 Rút tiền** bất cứ lúc nào để chốt lời; trúng 💣 là mất cược.\n"
                "• Đào sạch ô an toàn = thắng lớn tự động."
            )
        elif val == "thucung":
            embed.title = "🐾 NUÔI THÚ CƯNG & THÁM HIỂM"
            embed.description = (
                "Mua trứng → ấp (3 phút – 2 giờ) → nở ra thú (Thường → Thần Thoại, thêm 2 hạng **Giới Hạn** không rơi từ trứng) → cho ăn lên cấp (tối đa **50**) → "
                "cử đi **thám hiểm 1 phút – 12 giờ** lấy vàng, hoặc **săn thú** nhanh mỗi phút. Thú hiếm + cấp cao + đồ nâng cấp = nhiều vàng hơn. "
                "Thú có **hệ** (Mèo, Chó, Chim, Thỏ, Rùa, Rồng): đi vùng hợp hệ được +10% vàng.\n"
                "🎁 Mỗi ngày có **1 trứng miễn phí**. Nhận liên tiếp mỗi ngày để tăng **chuỗi 🔥** (thưởng vàng tăng dần tới ngày 7, ngày thứ 7 ra **Trứng Bạc**); bỏ một ngày thì chuỗi về 1. "
                "Tiến độ ấp/thám hiểm lưu theo thời gian thật, bot khởi động lại không mất.\n"
                "🏅 **Danh hiệu & thức tỉnh:** Lv 10 / 20 / 30 thú đổi danh hiệu và được **thức tỉnh** (viền thẻ đổi màu, +5% vàng thám hiểm mỗi mốc).\n\n"
                "**📜 Các lệnh:**\n"
                "• **`!thucung`** (`!pet`, `!tc`) — Mở chuồng: mua trứng, cho ăn, thám hiểm, nâng cấp, chợ\n"
                "• **`!santhu [số #]`** (`!hunt`) — Đi săn nhanh, hồi **60 giây**: nhận vàng + XP, có thể nhặt Bánh Quy, phụ kiện hoặc Trứng Bạc. Bỏ trống số # thì dùng thú cấp cao nhất đang rảnh (thú đang thám hiểm không săn được; thú max cấp vẫn nhận vàng)\n"
                "• **`!chothu`** — Mở thẳng Chợ Thú, xem & mua thú người khác rao bán\n"
                "• **`!banthu <số #> <giá>`** — Đăng bán nhanh, ví dụ `!banthu 3 50m` (thuế chợ 5%, tối đa 5 tin)\n"
                "• **`!xem <số #> [@người]`** — Xem thẻ thú để khoe (có danh hiệu và thanh XP)\n"
                "• **`!mac <số #> <mã phụ kiện>`** — Mặc phụ kiện (mã xem ở `!phukien`)\n"
                "• **`!thao <số #> <hat|back|aura>`** — Tháo phụ kiện\n"
                "• **`!nangsao <số #>`** — Hiến thú trùng loài để thêm ★ (+10% vàng mỗi sao, tối đa ★5)\n"
                "• **`!bosuutap`** (`!zoo`, `!bst`) — Bộ sưu tập, nhận thưởng khi đủ toàn bộ loài của một hạng\n"
                "• **`!toppet`** — Bảng xếp hạng thú cưng\n"
                "• **`!phukien`** — Cửa hàng phụ kiện cho thú (82 món, 20 bộ)\n"
                "• **`!ghep [mã phụ kiện]`** (`!merge`) — Ghép **3 món trùng** thành bản ✦ mạnh hơn 30% (mất phí 50% giá món); bỏ trống mã để xem món đang ghép được\n"
                "• **`!nhiemvu`** (`!quest`, `!nv`) — Nhiệm vụ ngày/tuần, xong là được trả vàng ngay\n\n"
                "**🌦️ Thời tiết & thú hiếm** *(xem ở màn `!thucung`)*\n"
                "• Thời tiết **chung cả server**, đổi mỗi **3 giờ** (nắng, mưa, sương mù, tuyết, bão, mưa sao băng, cầu vồng, nguyệt thực). Mỗi loại **+vàng** một vùng và **−15%** một vùng khác.\n"
                "• 🐾 **Thú hoang:** thám hiểm thành công đôi khi gặp thú hoang và nhận luôn; chuyến càng dài càng dễ gặp.\n"
                "• ✨ **Thú Giới Hạn:** chỉ gặp ở **đúng vùng + đúng thời tiết**, số lượng có hạn mỗi mùa (30 ngày) toàn server. Cầu vồng / nguyệt thực mới có hạng **Giới Hạn VIP**. Điểm sự kiện (⛈️ 🌠 🌈 🌘) chỉ mở khi đúng thời tiết và thu vé 20%.\n"
                "• 🔮 **Linh hồn:** thám hiểm và đi săn rơi **mảnh linh hồn**; đủ mảnh + trả phí là **triệu hồi chắc chắn**, không cần may (nút 🔮).\n"
                "• 🧬 **Lai tạo:** ghép 2 thú cùng hạng (Thường/Hiếm/Sử Thi) ra 1 thú mới, có thể lên hạng; hai con trùng loài dễ lên hạng hơn (nút 🧬).\n"
                "• 👑 **Trang bị:** 3 ô (mũ, lưng, hào quang), thêm chỉ số giảm rủi ro, tăng gặp thú hoang, tăng rơi đồ; mặc đủ **bộ 3 món** có thêm chỉ số.\n"
                "• 🎞️ Nở trứng, săn thú, triệu hồi, lai tạo, nâng sao và thú hiếm có **hoạt ảnh GIF**.\n\n"
                "**🔧 Đồ nâng cấp:** 🎒 Balo (+vàng) • 🧭 La Bàn (đi nhanh hơn) • 🍀 Bùa May Mắn (giảm rủi ro) • 🏠 Mở Rộng Chuồng (+2 chỗ nuôi)"
            )
        elif val == "duangua":
            embed.title = "🏇 LUẬT ĐUA NGỰA"
            embed.description = (
                "• Gõ **`!duangua`** để mở một cuộc đua: mỗi cuộc có **6 ngựa**, mỗi con một tỉ lệ ăn riêng.\n"
                "• **Sảnh cược mở 1 giờ**, cược tối đa **100M/người**, trong lúc chờ bạn vẫn chơi game khác song song.\n"
                "• Ngựa của bạn về nhất thì ăn theo tỉ lệ, cược trượt thì mất tiền cược.\n"
                "• Admin mở không giới hạn; người thường mở **1 cuộc mỗi 2 giờ**.\n"
                "• Gõ **`!huy`** để huỷ sảnh đang mở (người mở, Admin hoặc người có quyền Quản lý tin nhắn)."
            )
        elif val == "phaan":
            embed.title = "🕵️ LUẬT PHÁ ÁN"
            embed.description = (
                "• Gõ **`!phaan`** để mở sảnh cho **1–8 người** (phe thiện cùng điều tra).\n"
                "• Có **5 manh mối**; mỗi vai chỉ đọc chính xác **một loại** manh mối, nên phải chia sẻ và ghép lại.\n"
                "• Thảo luận xong cả đội **bỏ phiếu chọn thủ phạm**.\n"
                "• Càng nhiều người đoán trúng, thưởng càng cao.\n"
                "• Không ai thao tác **5 phút** thì ván tự đóng; gõ **`!huy`** để huỷ giữa chừng."
            )
        elif val == "casino":
            embed.title = "🎰 TÀI XỈU • QUAY HŨ • ĐOÁN SỐ"
            embed.description = (
                "**🎲 `!taixiu <cược> <tai|xiu>`** — Lắc 3 xúc xắc: tổng **11–17 là Tài**, **4–10 là Xỉu**. Ra bộ ba (bão) thì nhà cái ăn hết.\n\n"
                "**🎰 `!quayhu <cược>`** — Quay 3 cuộn biểu tượng. Ba 7️⃣ trúng **Jackpot x100**!\n\n"
                "**🔢 `!doanso <cược>`** — Bot nghĩ một số từ **1–100**, bạn có **6 lượt** đoán. Đoán càng nhanh thưởng càng lớn."
            )
        elif val == "jjk":
            try:
                from jjk.cog import help_embed
                return await interaction.response.send_message(embed=help_embed(), ephemeral=True)
            except Exception as e:
                embed.title = "🌌 CHÚ THUẬT HỒI CHIẾN"
                embed.description = "Gõ **`!jjk`** để mở menu, `!jjk huongdan` để xem cẩm nang."
        elif val == "chungkhoan":
            try:
                from chungkhoan.stock_game import rules_embed
                return await interaction.response.send_message(embed=rules_embed(), ephemeral=True)
            except Exception:
                embed.title = "📈 CHỨNG KHOÁN HƯ CẤU"
                embed.description = "Gõ **`!chungkhoan`** (hoặc `!ck`) để mở sảnh chờ, `!chungkhoan luat` để xem luật."
        elif val == "lenh":
            embed.title = "📜 DANH SÁCH LỆNH TIẾNG VIỆT"
            embed.description = (
                "`!cuopnganhang` (hoặc `!heist`) — Mở sảnh chờ Cướp Ngân Hàng (8 nhân vật)\n"
                "`!nhanvatcuop` — Xem chi tiết 8 nhân vật, 5 địa điểm & trang bị cướp\n"
                "`!daichien` (hoặc `!ww1`) — Mở sảnh chờ trận chiến Thế chiến 1\n"
                "`!quocgia` — Xem chi tiết 9 quốc gia & lời tuyên chiến\n"
                "`!xidach <cược>` — Xì Dách đấu Nhà Cái (có ảnh bàn bài)\n"
                "`!daovang <cược> [mìn]` — Đào Vàng / dò mìn\n"
                "`!chungkhoan` (hoặc `!ck`) — Chứng Khoán Hư Cấu: sảnh chờ, phòng riêng, 10 vòng; `!bxhck` xem cao thủ\n"
                "`!duangua` — Đua Ngựa: sảnh cược 1 giờ, 6 ngựa mỗi cuộc\n"
                "`!phaan` — Phá Án: cả đội điều tra 5 manh mối, bỏ phiếu chọn thủ phạm\n"
                "`!taixiu <cược> <tai|xiu>` • `!quayhu <cược>` • `!doanso <cược>` — Tài Xỉu, Quay Hũ, Đoán Số\n"
                "`!thucung` (hoặc `!pet`, `!tc`) — Nuôi thú cưng & thám hiểm lấy vàng\n"
                "`!santhu [số #]` (hoặc `!hunt`) — Đi săn nhanh bằng thú (hồi 60 giây, có hoạt ảnh)\n"
                "`!chothu` • `!banthu <số #> <giá>` — Chợ thú: xem / đăng bán thú\n"
                "`!xem <số #>` • `!mac` • `!thao` • `!phukien` — Thẻ thú & phụ kiện\n"
                "`!nangsao <số #>` • `!bosuutap` • `!toppet` — Nâng sao, bộ sưu tập, xếp hạng thú\n"
                "`!ghep [mã]` • `!nhiemvu` — Ghép phụ kiện ✦, nhiệm vụ ngày/tuần của thú cưng\n"
                "`!diemdanh` — Nhận vàng mỗi ngày (chuỗi 7 ngày)\n"
                "`!jjk` — Chú Thuật Hồi Chiến (đấu theo lượt, lãnh địa, boss)\n"
                "`!chuyentien @người <số>` — Chuyển vàng cho người chơi khác (vd `50k`)\n"
                "`!hoso [@người]` — Thẻ hồ sơ dạng ảnh: quân hàm, ví vàng, thống kê\n"
                "`!nangcap` — Nâng cấp công nghệ quân sự (Pháo binh, Thiết giáp...)\n"
                "`!bangxephang` — Bảng xếp hạng dạng ảnh (đổi mục bằng menu)\n"
                "`!tonghoplenh` — Tổng hợp toàn bộ lệnh (kèm file .txt)\n"
                "`!trochoi` — Danh sách toàn bộ trò chơi (bấm chọn để xem cách chơi)\n"
                "`!huy` — Huỷ ván/sảnh chờ đang mở trong kênh\n"
                "`!huongdan` — Mở cẩm nang hướng dẫn này"
            )
        await interaction.response.edit_message(embed=embed, view=self.view)

class HelpView(View):
    def __init__(self):
        super().__init__(timeout=120)
        self.add_item(HelpSelect())

# ==========================================
# [9] CÁC LỆNH NGƯỜI CHƠI (100% TIẾNG VIỆT)
# ==========================================
@bot.command(aliases=["ww1", "chientranh", "choi"])
async def daichien(ctx):
    if ctx.channel.id in ACTIVE_GAMES:
        return await ctx.send("⚠️ Kênh này đang có một trò chơi khác diễn ra!")

    ACTIVE_GAMES.add(ctx.channel.id)
    lobby = WW1LobbyView(ctx.author, ctx.channel.id)
    bot.hub.register(f"ch{ctx.channel.id}", "Đại Chiến Thế Giới I", ctx.channel.id, ctx.author.id, lobby.cancel_cb)
    embed = discord.Embed(
        title="⚔️ SẢNH CHỜ: ĐẠI CHIẾN THẾ GIỚI I (1914 - 1918)",
        description=(
            f"{random.choice(OPENING_STORIES)}\n\n"
            f"👑 **Chủ phòng:** {ctx.author.mention}\n"
            f"💡 *Mời từ **3–9 người chơi** (hoặc thêm Bot AI) để bốc thăm đủ bộ **6 Chức Vụ Ma Sói** & **Bỏ phiếu Hội nghị**!*\n\n"
            f"👥 **Danh sách người chơi đã vào phòng (0/9):**\n*Bấm nút **Tham gia** bên dưới để ghi danh!*"
        ),
        color=0xf1c40f
    )
    embed.set_footer(text="Bấm [Luật & 6 Chức vụ] hoặc [9 Quốc gia] để xem hướng dẫn trước khi Khai chiến!")
    lobby.message = await ctx.send(embed=embed, view=lobby)

@bot.command(aliases=["nuoc", "phe"])
async def quocgia(ctx):
    embed = discord.Embed(title="🏳️ DANH SÁCH 9 CƯỜNG QUỐC THẾ CHIẾN I (1914)", color=0x3498db)
    for k, v in WWI_NATIONS.items():
        side = "🔵 Phe Hiệp Ước" if v["team"] == "Entente" else "🔴 Phe Liên Minh"
        embed.add_field(
            name=f"{v['flag']} {v['name']} ({side})",
            value=f"**{v['skill_name']}**: {v['skill_desc']}\n*{v['quote']}*",
            inline=False
        )
    await ctx.send(embed=embed)

@bot.command(aliases=["congnghe", "khoa"])
async def nangcap(ctx):
    u = get_user(ctx.author.id)
    lines = []
    for key, info in TECH_TREE.items():
        lvl = u["tech"][key]
        cost = info["base_cost"] * (lvl + 1)
        cost_str = "Đã tối đa" if lvl >= info["max_lvl"] else f"{cost:,} Vàng"
        lines.append(f"**{info['name']}** — Cấp `{lvl}/{info['max_lvl']}` ({cost_str})\n└ *{info['desc']}*")

    embed = discord.Embed(
        title="🔧 XƯỞNG NGHIÊN CỨU QUÂN SỰ",
        description=f"💰 Ngân sách hiện có: **{u['money']:,} Vàng**\n\n" + "\n\n".join(lines),
        color=0xf39c12
    )
    await ctx.send(embed=embed, view=UpgradeView(ctx.author.id))

@bot.command(aliases=["help", "luat"])
async def huongdan(ctx):
    embed = discord.Embed(
        title="📖 CẨM NANG HƯỚNG DẪN BOT MINIGAME",
        description="Gõ `!cuopnganhang`, `!daichien`, `!xidach`, `!daovang`, `!thucung`, `!duangua`, `!phaan`... Chọn mục bên dưới để xem chi tiết:",
        color=0x00a8ff
    )
    await ctx.send(embed=embed, view=HelpView())

# ==========================================
# [10] LỆNH QUẢN TRỊ ADMIN (TIẾNG VIỆT)
# ==========================================
@bot.command()
async def thongbao(ctx, *, noidung: str):
    if int(ctx.author.id) not in ADMIN_IDS: return
    channel = bot.get_channel(ID_KENH_THONG_BAO)
    if channel:
        embed = discord.Embed(title="📢 THÔNG BÁO TỪ BỘ TỔNG THAM MƯU", description=noidung, color=0xe74c3c)
        embed.set_footer(text=f"Admin: {ctx.author.name}")
        await channel.send(embed=embed, allowed_mentions=discord.AllowedMentions.none())
        await ctx.send("✅ Đã gửi thông báo.")
    else:
        await ctx.send("❌ Không tìm thấy kênh thông báo.")

@bot.command()
async def congvang(ctx, member: discord.Member, amount: int):
    if int(ctx.author.id) not in ADMIN_IDS: return
    u = get_user(member.id)
    u["money"] += amount
    await save_system()
    await ctx.send(f"✅ Đã cấp **{amount:,} Vàng** ngân sách cho {member.name}.")

@bot.command()
async def kiemtra(ctx, member: discord.Member):
    if int(ctx.author.id) not in ADMIN_IDS: return
    u = get_user(member.id)
    await ctx.send(f"👤 **{member.name}** | 💰 Vàng: `{u['money']:,}` | 🏦 Cướp: `{u.get('heist_wins', 0)}` | 🎖️ WWI: `{u['ww1_wins']}/{u['ww1_games']}`")

@bot.command(aliases=["saoluu", "xuatdata"])
async def xuatfile(ctx):
    """Admin: gửi file dữ liệu JSON hiện tại vào tin nhắn riêng."""
    if int(ctx.author.id) not in ADMIN_IDS: return
    save_local()
    try:
        await ctx.author.send("📦 Bản sao dữ liệu hiện tại:", file=discord.File(DB_FILE))
        await ctx.send("✅ Đã gửi file dữ liệu vào tin nhắn riêng của bạn.")
    except discord.Forbidden:
        await ctx.send("❌ Bạn đang chặn tin nhắn riêng từ bot.")

@bot.command()
async def datlai(ctx, member: discord.Member):
    if int(ctx.author.id) not in ADMIN_IDS: return
    if str(member.id) in data:
        del data[str(member.id)]
        await save_system()
        await ctx.send(f"✅ Đã đặt lại hồ sơ của {member.name}.")

# ==========================================
# [11] SỰ KIỆN BOT & KHỞI ĐỘNG
# ==========================================
@bot.event
async def on_message(message):
    if message.author == bot.user:
        return

    # TÍNH NĂNG CHAT ADMIN: "/ID_KENH nội dung" → bot gửi hộ vào kênh đó rồi xóa tin gốc
    if message.content.startswith('/') and message.author.id in ADMIN_IDS:
        args = message.content.split(' ', 1)
        raw_id = args[0][1:]
        if raw_id.isdigit() and len(args) >= 2:
            try:
                target_channel = bot.get_channel(int(raw_id)) or await bot.fetch_channel(int(raw_id))
                await target_channel.send(args[1].strip())
                tools = bot.get_cog("AdminTools")
                if tools:
                    tools.add_log(message.author, "relay", f"/{raw_id} → {args[1].strip()[:200]}", message.channel.id)
                try:
                    await message.delete()
                except discord.Forbidden:
                    print("Lỗi: Bot thiếu quyền 'Manage Messages' để xóa tin nhắn.")
            except Exception:
                await message.channel.send(f"❌ Không gửi được tới kênh có ID: {raw_id}", delete_after=5)
            return

    if bot.user in message.mentions:
        uid = message.author.id
        now = time.time()
        if now - ping_tracker[uid][1] > 300:
            ping_tracker[uid] = [0, now]
        ping_tracker[uid][0] += 1
        ping_tracker[uid][1] = now
        await message.reply("<:e_duathoima:1521480680167444620>")

    await bot.process_commands(message)

@bot.event
async def on_command_error(ctx, error):
    if isinstance(error, commands.CommandOnCooldown):
        seconds = round(error.retry_after, 1)
        await ctx.send(f"⏳ Bình tĩnh nào! Hãy thử lại sau **{seconds} giây** nữa.", delete_after=5)
        return
    if isinstance(error, commands.CommandNotFound):
        return
    print(f"Lỗi lệnh: {error}")

@bot.event
async def on_ready():
    print(f'✅ Bot đã đăng nhập: {bot.user}')
    if not bot._initialized:
        bot._initialized = True
        await load_data_from_discord(bot)
        if not auto_backup.is_running():
            auto_backup.start()
            print("✅ Đã bật Auto Backup")

    try:
        await bot.change_presence(activity=discord.Game(name="!daichien | !cuopnganhang | !xidach | !ck | !jjk"))
    except:
        pass

if __name__ == "__main__":
    if not TOKEN:
        print("❌ Lỗi: Chưa có DISCORD_TOKEN trong Environment Variable!")
    else:
        keep_alive()
        try:
            bot.run(TOKEN)
        except Exception as e:
            print(f"Lỗi khởi động: {e}")
