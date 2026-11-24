import discord
from discord.ext import commands, tasks
from discord.ui import View, Select, Button
import random, json, os, asyncio, time, io
from threading import Thread
from flask import Flask
from collections import defaultdict

from ww1_data import (
    WWI_NATIONS, BATTLE_EVENTS, OPENING_STORIES,
    GAME_RULES_TEXT, LORE_INTRO_TEXT, TECH_TREE, TITLES, get_chapter_info
)
from ww1_graphics import generate_battlefield_image, build_ascii_status

# ==========================================
# [1] CẤU HÌNH SERVER & FLASK (KEEP ALIVE)
# ==========================================
app = Flask('')

@app.route('/')
def home():
    return "Bot Đại Chiến Thế Giới I (Werewolf Edition) đang hoạt động!"

def run_flask():
    port = int(os.environ.get("PORT", 8080))
    app.run(host='0.0.0.0', port=port)

def keep_alive():
    t = Thread(target=run_flask)
    t.start()

ping_tracker = defaultdict(lambda: [0, 0])

# ==========================================
# [2] CẤU HÌNH BOT & DANH SÁCH ADMIN
# ==========================================
TOKEN = os.getenv('DISCORD_TOKEN')

ADMIN_IDS = [
    1199996452999532565,  # Admin 1 (Bạn)
    1038070479279362058
]

ID_KENH_THONG_BAO = 1359853999976615978
ID_KENH_CA_HIEM = 1391406922674208820
ID_KENH_BACKUP = 1468827017393737901

intents = discord.Intents.default()
intents.message_content = True
bot = commands.Bot(command_prefix='!', intents=intents, help_command=None)

# ==========================================
# [3] HỆ THỐNG LƯU TRỮ DỮ LIỆU & AUTO BACKUP
# ==========================================
DB_FILE = "fishing_v6_data.json"
data = {}
ACTIVE_GAMES = set()

def load_local_db():
    global data
    if not os.path.exists(DB_FILE):
        with open(DB_FILE, "w", encoding="utf-8") as f:
            json.dump({}, f)
    try:
        with open(DB_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
    except:
        data = {}
    print("📂 Đã load dữ liệu Local.")

async def load_data_from_discord():
    global data
    await bot.wait_until_ready()
    channel = bot.get_channel(ID_KENH_BACKUP)
    if not channel:
        print("❌ Không tìm thấy kênh Backup! Dùng dữ liệu Local.")
        return

    print("☁️ Đang tìm bản backup trên Discord...")
    try:
        async for message in channel.history(limit=10):
            if message.attachments:
                for att in message.attachments:
                    if att.filename == "fishing_v6_data.json":
                        content = await att.read()
                        data = json.loads(content.decode('utf-8'))
                        print(f"✅ Đã khôi phục dữ liệu thành công từ Discord! (Users: {len(data)})")
                        return
    except Exception as e:
        print(f"⚠️ Lỗi load data Discord: {e}. Sử dụng dữ liệu hiện tại.")

async def save_system():
    channel = bot.get_channel(ID_KENH_BACKUP)
    try:
        with open(DB_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=4, ensure_ascii=False)
    except Exception as e:
        print(f"Lỗi save local: {e}")

    if channel:
        try:
            json_data = json.dumps(data, indent=4, ensure_ascii=False)
            file_bytes = io.BytesIO(json_data.encode('utf-8'))
            file_discord = discord.File(file_bytes, filename="fishing_v6_data.json")
            await channel.send(f"🔄 **Auto Backup:** {time.ctime()} | Users: {len(data)}", file=file_discord)
        except Exception as e:
            print(f"Lỗi backup Discord: {e}")

@tasks.loop(minutes=10)
async def auto_backup():
    await save_system()

def get_user(uid):
    uid = str(uid)
    if uid not in data:
        data[uid] = {
            "name": "Tư Lệnh Mới",
            "money": 200000,
            "ww1_wins": 0,
            "ww1_games": 0,
            "tech": {"phaobinh": 0, "thietgiap": 0, "quany": 0, "haucan": 0}
        }
    u = data[uid]
    u.setdefault("name", "Tư Lệnh")
    u.setdefault("money", 200000)
    u.setdefault("ww1_wins", 0)
    u.setdefault("ww1_games", 0)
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
                    description=info["skill_name"]
                )
            )
        super().__init__(placeholder="🏳️ Chọn quốc gia bạn muốn lãnh đạo (hoặc Ngẫu nhiên)...", min_values=1, max_values=1, options=options, row=0)

    async def callback(self, interaction: discord.Interaction):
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
                f"⚡ **Tuyệt chiêu:** {n['skill_name']} — *{n['skill_desc']}*",
                ephemeral=True
            )
        await self.lobby_view.refresh_lobby(interaction)

class WW1LobbyView(View):
    def __init__(self, host, channel_id):
        super().__init__(timeout=240)
        self.host = host
        self.channel_id = channel_id
        self.players = {}
        self.ai_counter = 0
        self.started = False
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
            "🕵️ **Chế độ Điệp Viên Ngầm (Giống Ma Sói):** Đã kích hoạt! Sẽ có **1 Gián Điệp** & **1 Cục Trưởng Tình Báo** ẩn danh!"
            if len(self.players) >= 4
            else "💡 *Mời đủ **4 người chơi** để kích hoạt vai trò ẩn **Gián Điệp Hai Mang** & **Bỏ phiếu Hội nghị**!*"
        )

        desc = (
            f"{random.choice(OPENING_STORIES)}\n\n"
            f"👑 **Chủ phòng:** {self.host.mention}\n"
            f"{mode_hint}\n\n"
            f"👥 **Danh sách Sĩ quan đã vào phòng ({len(self.players)}/9):**\n"
            + ("\n".join(lines) if lines else "*Chưa có ai tham gia... Hãy bấm nút **Tham gia** bên dưới!*")
        )
        embed = discord.Embed(title="⚔️ SẢNH CHỜ: ĐẠI CHIẾN THẾ GIỚI I (1914 - 1918)", description=desc, color=0xf1c40f)
        embed.set_footer(text="Bấm [Luật chơi] hoặc [9 Quốc gia] để xem hướng dẫn trước khi Khai chiến!")
        try:
            await interaction.message.edit(embed=embed, view=self)
        except:
            pass

    # --- HÀNG NÚT 1: THAM GIA / RỜI / BOT AI / BẮT ĐẦU ---
    @discord.ui.button(label="Tham gia", style=discord.ButtonStyle.success, emoji="🪖", row=1)
    async def join_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        user = interaction.user
        if user.id in self.players:
            return await interaction.response.send_message("⚠️ Bạn đã có tên trong danh sách phòng rồi!", ephemeral=True)
        if len(self.players) >= 9:
            return await interaction.response.send_message("❌ Phòng đã đầy (tối đa 9 quốc gia)!", ephemeral=True)

        self.players[user.id] = {
            "user": user, "name": user.name, "is_ai": False,
            "preferred": None, "nation_code": None,
            "cover_team": None, "true_team": None, "secret_role": "TRUNG_THANH",
            "action": None, "target_id": None, "buff": False, "skill_cd": 0, "imprisoned": False
        }
        await interaction.response.send_message(
            f"🫡 Chào mừng **Tư lệnh {user.name}** vào phòng! Bạn có thể chọn quốc gia ở menu trên hoặc bấm **📖 Luật chơi** để tìm hiểu.",
            ephemeral=True
        )
        await self.refresh_lobby(interaction)

    @discord.ui.button(label="+ Bot AI", style=discord.ButtonStyle.secondary, emoji="🤖", row=1)
    async def add_ai_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.host.id:
            return await interaction.response.send_message("⛔ Chỉ chủ phòng mới được thêm Bot AI!", ephemeral=True)
        if len(self.players) >= 9:
            return await interaction.response.send_message("❌ Phòng đã đầy 9 người!", ephemeral=True)

        self.ai_counter += 1
        ai_id = -self.ai_counter
        self.players[ai_id] = {
            "user": None, "name": f"Chỉ huy AI #{self.ai_counter}", "is_ai": True,
            "preferred": None, "nation_code": None,
            "cover_team": None, "true_team": None, "secret_role": "TRUNG_THANH",
            "action": None, "target_id": None, "buff": False, "skill_cd": 0, "imprisoned": False
        }
        await interaction.response.send_message(f"🤖 Đã thêm **Chỉ huy AI #{self.ai_counter}** vào phòng!", ephemeral=True)
        await self.refresh_lobby(interaction)

    @discord.ui.button(label="Rời phòng", style=discord.ButtonStyle.secondary, emoji="🚪", row=1)
    async def leave_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        uid = interaction.user.id
        if uid not in self.players:
            return await interaction.response.send_message("Bạn chưa tham gia phòng này.", ephemeral=True)
        del self.players[uid]
        await interaction.response.send_message("🚪 Bạn đã rời khỏi sảnh chờ.", ephemeral=True)
        await self.refresh_lobby(interaction)

    @discord.ui.button(label="Khai chiến!", style=discord.ButtonStyle.danger, emoji="🔥", row=1)
    async def start_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.host.id:
            return await interaction.response.send_message("⛔ Chỉ chủ phòng mới được phát lệnh bắt đầu!", ephemeral=True)
        if len(self.players) < 2:
            return await interaction.response.send_message("⚠️ Cần ít nhất **2 người** (hoặc bấm **+ Bot AI**) để khai chiến!", ephemeral=True)

        self.started = True
        self.stop()

        # 1. Phân bổ quốc gia & cân bằng 2 phe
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

        # 2. Phân vai trò bí mật giống Ma Sói (nếu có >= 4 người chơi)
        human_players = [p for p in self.players.values() if not p["is_ai"]]
        has_spy_mode = False
        if len(self.players) >= 4 and len(human_players) >= 2:
            has_spy_mode = True
            spy = random.choice(human_players)
            spy["secret_role"] = "GIAN_DIEP"
            spy["true_team"] = "Central" if spy["cover_team"] == "Entente" else "Entente"

            # Chọn 1 Cục Trưởng Tình Báo ở phe vỏ bọc của Gián điệp để điều tra
            same_cover_humans = [p for p in human_players if p != spy and p["cover_team"] == spy["cover_team"]]
            if same_cover_humans:
                detective = random.choice(same_cover_humans)
                detective["secret_role"] = "TINH_BAO"

        await interaction.response.edit_message(content="🎺 **CÒI BÁO ĐỘNG VANG LÊN! ĐANG PHÁT HỒ SƠ MẬT VÀ TRIỂN KHAI QUÂN ĐỘI...**", embed=None, view=None)
        await run_ww1_battle(interaction.channel, self.players, has_spy_mode)

    # --- HÀNG NÚT 2: HƯỚNG DẪN / CỐT TRUYỆN / XEM QUỐC GIA ---
    @discord.ui.button(label="Luật chơi", style=discord.ButtonStyle.primary, emoji="📖", row=2)
    async def rules_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        embed = discord.Embed(title="📖 LUẬT CHƠI: ĐẠI CHIẾN THẾ GIỚI I", description=GAME_RULES_TEXT, color=0x3498db)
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

    async def on_timeout(self):
        if not self.started and self.channel_id in ACTIVE_GAMES:
            ACTIVE_GAMES.remove(self.channel_id)

# ==========================================
# [5] GIAO DIỆN XEM THÂN PHẬN BÍ MẬT & HÀNH ĐỘNG ĐÊM/NGÀY
# ==========================================
class SecretDossierView(View):
    """Nút bấm ngay đầu trận để từng người xem thân phận ẩn của mình (không bao giờ lỗi khóa DM)"""
    def __init__(self, players):
        super().__init__(timeout=600)
        self.players = players

    @discord.ui.button(label="📩 Mở Hồ Sơ Mật Của Tôi", style=discord.ButtonStyle.primary, emoji="🕵️")
    async def check_role_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        uid = interaction.user.id
        if uid not in self.players:
            return await interaction.response.send_message("❌ Bạn không có tên trong danh sách tham chiến trận này!", ephemeral=True)

        p = self.players[uid]
        n = WWI_NATIONS[p["nation_code"]]
        cover_vn = "🔵 Phe Hiệp Ước" if p["cover_team"] == "Entente" else "🔴 Phe Liên Minh Trung Tâm"
        true_vn = "🔵 Phe Hiệp Ước" if p["true_team"] == "Entente" else "🔴 Phe Liên Minh Trung Tâm"

        if p["secret_role"] == "GIAN_DIEP":
            role_title = "🕵️ GIÁN ĐIỆP HAI MANG (KẺ PHẢN BỘI)"
            role_desc = (
                f"• **Vỏ bọc công khai:** {n['flag']} {n['name']} ({cover_vn})\n"
                f"• **Phe phục vụ thực sự:** **{true_vn}**\n"
                f"• **Nhiệm vụ tối mật:** Ban đêm hãy bấm nút **🕵️ Phá hoại ngầm** để cho nổ kho đạn của chính phe vỏ bọc, đồng thời đánh lạc hướng mọi người vào Ban Ngày để không bị bỏ phiếu tống giam!\n"
                f"• **Điều kiện thắng:** Bạn thắng khi **{true_vn}** giành chiến thắng!"
            )
        elif p["secret_role"] == "TINH_BAO":
            role_title = "🔍 CỤC TRƯỞNG TÌNH BÁO QUÂN ĐỘI"
            role_desc = (
                f"• **Quốc gia:** {n['flag']} {n['name']} ({cover_vn})\n"
                f"• **Nhiệm vụ tối mật:** Trong phe ta đang có Gián điệp! Ban đêm bạn có thể bấm nút **🔍 Điều tra nghi phạm** để kiểm tra xem ai là kẻ phản bội.\n"
                f"• **Điều kiện thắng:** Bạn thắng khi **{true_vn}** giành chiến thắng!"
            )
        else:
            role_title = "🎖️ TỔNG TƯ LỆNH TRUNG THÀNH"
            role_desc = (
                f"• **Quốc gia:** {n['flag']} {n['name']} ({cover_vn})\n"
                f"• **Nhiệm vụ:** Phối hợp cùng đồng đội đánh bại phe địch và vạch mặt kẻ phản bội (nếu có) trong Hội nghị Ban Ngày!\n"
                f"• **Điều kiện thắng:** Bạn thắng khi **{true_vn}** giành chiến thắng!"
            )

        embed = discord.Embed(title=f"📁 HỒ SƠ TUYỆT MẬT: {role_title}", description=role_desc, color=0x9b59b6)
        embed.add_field(name=f"⚡ Tuyệt chiêu: {n['skill_name']}", value=n["skill_desc"], inline=False)
        await interaction.response.send_message(embed=embed, ephemeral=True)

class NightTargetSelect(Select):
    """Menu chọn mục tiêu điều tra cho Cục Trưởng Tình Báo"""
    def __init__(self, players, detective_id, all_ready_event):
        self.players = players
        self.detective_id = detective_id
        self.all_ready_event = all_ready_event
        options = []
        for pid, p in players.items():
            if pid != detective_id and not p["imprisoned"]:
                n = WWI_NATIONS[p["nation_code"]]
                options.append(discord.SelectOption(label=f"{p['name']} ({n['name']})", value=str(pid), emoji=n["flag"]))
        super().__init__(placeholder="🔍 Chọn 1 Tư lệnh để điều tra hồ sơ đêm nay...", min_values=1, max_values=1, options=options)

    async def callback(self, interaction: discord.Interaction):
        if interaction.user.id != self.detective_id:
            return await interaction.response.send_message("❌ Chỉ Cục Trưởng Tình Báo mới dùng được chức năng này!", ephemeral=True)

        target_id = int(self.values[0])
        target = self.players[target_id]
        n = WWI_NATIONS[target["nation_code"]]
        is_spy = (target["secret_role"] == "GIAN_DIEP")

        self.players[self.detective_id]["action"] = "INVESTIGATE"
        self.players[self.detective_id]["target_id"] = target_id

        result_msg = (
            f"🚨 **PHÁT HIỆN ĐỘNG TRỜI!** **{target['name']} ({n['flag']} {n['name']})** chính là **🕵️ GIÁN ĐIỆP HAI MANG**!"
            if is_spy else
            f"✅ **KẾT QUẢ ĐIỀU TRA:** **{target['name']} ({n['flag']} {n['name']})** là **🎖️ Sĩ quan Trung Thành**!"
        )
        await interaction.response.send_message(f"📨 **Đã chốt hành động đêm nay: Điều tra tình báo!**\n{result_msg}", ephemeral=True)

        if all(pl["action"] is not None for pl in self.players.values() if not pl["is_ai"] and not pl["imprisoned"]):
            self.all_ready_event.set()

class NightActionView(View):
    def __init__(self, players, all_ready_event, has_spy_mode):
        super().__init__(timeout=25)
        self.players = players
        self.all_ready_event = all_ready_event
        self.has_spy_mode = has_spy_mode

    async def lock_action(self, interaction: discord.Interaction, act_code: str, label: str):
        uid = interaction.user.id
        if uid not in self.players or self.players[uid]["imprisoned"]:
            return await interaction.response.send_message("❌ Bạn đang bị tống giam hoặc là khán giả, không thể ra lệnh!", ephemeral=True)

        p = self.players[uid]
        if act_code == "SKILL" and p["skill_cd"] > 0:
            return await interaction.response.send_message(f"⏳ Tuyệt chiêu đang hồi! Chờ **{p['skill_cd']} lượt** nữa.", ephemeral=True)

        if act_code == "SABOTAGE" and p["secret_role"] != "GIAN_DIEP":
            return await interaction.response.send_message("⛔ Chỉ **Gián Điệp Hai Mang** mới có thể thực hiện phá hoại ngầm!", ephemeral=True)

        if act_code == "INVESTIGATE_OPEN":
            if p["secret_role"] != "TINH_BAO":
                return await interaction.response.send_message("⛔ Chỉ **Cục Trưởng Tình Báo** mới có quyền điều tra hồ sơ!", ephemeral=True)
            v = View(timeout=20)
            v.add_item(NightTargetSelect(self.players, uid, self.all_ready_event))
            return await interaction.response.send_message("🔍 **Chọn đối tượng tình nghi muốn điều tra đêm nay:**", view=v, ephemeral=True)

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

    @discord.ui.button(label="Tuyệt chiêu", style=discord.ButtonStyle.success, emoji="⚡", row=1)
    async def btn_skill(self, interaction: discord.Interaction, button: discord.ui.Button):
        uid = interaction.user.id
        if uid in self.players:
            n = WWI_NATIONS[self.players[uid]["nation_code"]]
            await self.lock_action(interaction, "SKILL", f"⚡ {n['skill_name']}")
        else:
            await self.lock_action(interaction, "SKILL", "⚡ Tuyệt chiêu Quốc gia")

    @discord.ui.button(label="🕵️ Phá hoại (Gián điệp)", style=discord.ButtonStyle.secondary, row=2)
    async def btn_sabotage(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.lock_action(interaction, "SABOTAGE", "🕵️ Lén đặt thuốc nổ phá hoại kho đạn phe mình!")

    @discord.ui.button(label="🔍 Điều tra (Tình báo)", style=discord.ButtonStyle.secondary, row=2)
    async def btn_investigate(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.lock_action(interaction, "INVESTIGATE_OPEN", "🔍 Điều tra tình báo")

class DayVoteSelect(Select):
    """Hội nghị Ban Ngày: Bỏ phiếu tống giam người nghi là Gián điệp (giống treo cổ trong Ma Sói)"""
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
            await interaction.response.send_message(f"⚖️ Bạn đã bỏ phiếu nghi ngờ và đề nghị tống giam **{target['name']}**!", ephemeral=True)

        alive_humans = [pid for pid, pl in self.players.items() if not pl["is_ai"] and not pl["imprisoned"]]
        if all(pid in self.votes_dict for pid in alive_humans):
            self.all_voted_event.set()

class DayVoteView(View):
    def __init__(self, players, votes_dict, all_voted_event):
        super().__init__(timeout=30)
        self.add_item(DayVoteSelect(players, votes_dict, all_voted_event))

# ==========================================
# [6] VÒNG LẶP TRẬN ĐẤU CHÍNH (ĐÊM & NGÀY)
# ==========================================
async def run_ww1_battle(channel, players, has_spy_mode):
    try:
        hp_entente, hp_central = 100, 100
        mor_entente, mor_central = 100, 100
        turn = 1
        last_chapter = ""
        fx_list = []

        # 1. KHAI CHIẾN & PHÁT HỒ SƠ MẬT
        ent_lines, cen_lines, speeches = [], [], []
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

        if has_spy_mode:
            intro_embed.add_field(
                name="🕵️ CẢNH BÁO TÌNH BÁO (CHẾ ĐỘ MA SÓI)",
                value="Trong hàng ngũ 2 phe đã xuất hiện **1 Gián Điệp Hai Mang** và **1 Cục Trưởng Tình Báo**! Hãy bấm nút bên dưới để xem thân phận bí mật của bạn!",
                inline=False
            )

        await channel.send(embed=intro_embed, view=SecretDossierView(players))
        await asyncio.sleep(6)

        # 2. VÒNG LẶP ĐÊM & NGÀY
        while hp_entente > 0 and hp_central > 0 and mor_entente > 0 and mor_central > 0 and turn <= 15:
            event = random.choice(BATTLE_EVENTS)
            chap_title, chap_quote = get_chapter_info(turn)

            if chap_title != last_chapter:
                last_chapter = chap_title
                await channel.send(embed=discord.Embed(title=chap_title, description=f"*{chap_quote}*", color=0x9b59b6))
                await asyncio.sleep(2)

            for p in players.values():
                p["action"] = None
                p["target_id"] = None
                if p["skill_cd"] > 0:
                    p["skill_cd"] -= 1

            # --- GIAI ĐOẠN 1: BAN ĐÊM (RA MẬT LỆNH) ---
            night_img = generate_battlefield_image(turn, "NIGHT", hp_entente, hp_central, mor_entente, mor_central, event["code"], fx_list)
            status_text = build_ascii_status(hp_entente, hp_central, mor_entente, mor_central)

            force_lines = []
            for p in players.values():
                n = WWI_NATIONS[p["nation_code"]]
                if p["imprisoned"]:
                    force_lines.append(f"⛓️ ~~{n['flag']} {p['name']}~~ *(Đã bị tống giam)*")
                else:
                    buff_s = "🔥[x2]" if p["buff"] else ""
                    cd_s = f"⏳[{p['skill_cd']}L]" if p["skill_cd"] > 0 else "⚡[Sẵn sàng]"
                    force_lines.append(f"{n['flag']} **{p['name']}**: {buff_s} {cd_s}")

            all_ready = asyncio.Event()
            night_view = NightActionView(players, all_ready, has_spy_mode)

            night_embed = discord.Embed(
                title=f"🌙 BAN ĐÊM (LƯỢT {turn}) — MÀN ĐÊM BUÔNG XUỐNG CHIẾN HÀO (25s)",
                description=(
                    f"{status_text}\n\n"
                    f"🌦️ **Thời tiết:** **{event['name']}** — *{event['desc']}*\n\n"
                    f"**📋 Tình trạng các Tư lệnh:**\n" + "\n".join(force_lines)
                ),
                color=0x2c3e50
            )
            night_embed.set_footer(text="Hãy bấm nút bên dưới để gửi mật lệnh bí mật trong đêm!")

            if night_img:
                night_embed.set_image(url="attachment://ban_do_chien_truong.png")
                msg = await channel.send(embed=night_embed, file=night_img, view=night_view)
            else:
                msg = await channel.send(embed=night_embed, view=night_view)

            try:
                await asyncio.wait_for(all_ready.wait(), timeout=25.0)
            except asyncio.TimeoutError:
                pass

            try:
                await msg.edit(view=None)
            except:
                pass

            # --- XỬ LÝ KẾT QUẢ BAN ĐÊM ---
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

            for p in players.values():
                if p["imprisoned"]:
                    continue
                if not p["action"]:
                    if p["is_ai"]:
                        choices = ["ATTACK", "DEFEND", "ARTILLERY", "SUPPLY"]
                        if p["skill_cd"] == 0:
                            choices.extend(["SKILL", "SKILL"])
                        p["action"] = random.choice(choices)
                    else:
                        p["action"] = random.choice(["DEFEND", "ARTILLERY"])

            active_players = [p for p in players.values() if not p["imprisoned"]]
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

            for p in active_players:
                act = p["action"]
                team = p["cover_team"]
                n = WWI_NATIONS[p["nation_code"]]
                mult = 2 if p["buff"] else 1
                p["buff"] = False

                tech = {"phaobinh": 0, "thietgiap": 0, "quany": 0, "haucan": 0}
                if not p["is_ai"]:
                    tech = get_user(p["user"].id)["tech"]

                if act == "INVESTIGATE":
                    logs.append(f"🌫️ Một bóng người lặng lẽ lướt qua sở chỉ huy trong đêm...")

                elif act == "SABOTAGE":
                    fx_list.append("SABOTAGE")
                    if team == "Entente":
                        dmg_hp_ent += 14; dmg_mor_ent += 12
                        logs.append("💥 **BÁO ĐỘNG ĐỎ!** Kho thuốc súng của **Phe Hiệp Ước** bất ngờ phát nổ từ bên trong (**-14 HP**, **-12 Sĩ khí**)! Có kẻ phản bội!")
                    else:
                        dmg_hp_cen += 14; dmg_mor_cen += 12
                        logs.append("💥 **BÁO ĐỘNG ĐỎ!** Tuyến tiếp tế của **Phe Liên Minh** bị phá hoại bí ẩn từ bên trong (**-14 HP**, **-12 Sĩ khí**)! Có kẻ phản bội!")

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
                    dmg_hp = base_art * mult
                    dmg_mor = 8 * mult
                    if team == "Entente":
                        dmg_hp_cen += dmg_hp; dmg_mor_cen += dmg_mor
                    else:
                        dmg_hp_ent += dmg_hp; dmg_mor_ent += dmg_mor
                    logs.append(f"💣 **{n['flag']} {n['name']}** nã pháo tầm xa xuyên chiến hào: **-{dmg_hp} HP** & **-{dmg_mor} Sĩ khí** địch!")

                elif act == "ATTACK":
                    fx_list.append("ATTACK")
                    base_atk = 15 + tech["thietgiap"] * 2
                    if event["code"] == "MUD": base_atk -= 5
                    if event["code"] == "AIR_SUPPORT": base_atk += 5
                    dmg = base_atk * mult

                    if team == "Entente":
                        if cen_gas: dmg = int(dmg * 0.5)
                        if cen_gallipoli:
                            logs.append(f"🛡️ **{n['flag']} {n['name']}** xung phong nhưng bị phòng tuyến Gallipoli chặn đứng!")
                        elif cen_def > 0:
                            dmg_hp_ent += reflect_dmg; dmg_mor_ent += 6
                            logs.append(f"💥 **{n['flag']} {n['name']}** vướng chiến hào phe Liên Minh, bị phản **-{reflect_dmg} HP** & **-6 Sĩ khí**!")
                        else:
                            dmg_hp_cen += dmg; dmg_mor_cen += 8
                            logs.append(f"⚔️ **{n['flag']} {n['name']}** dẫn bộ binh xung phong gây **-{dmg} HP** & **-8 Sĩ khí**!")
                    else:
                        if ent_gas: dmg = int(dmg * 0.5)
                        if ent_gallipoli:
                            logs.append(f"🛡️ **{n['flag']} {n['name']}** xung phong nhưng bị phòng tuyến chặn đứng!")
                        elif ent_def > 0:
                            dmg_hp_cen += reflect_dmg; dmg_mor_cen += 6
                            logs.append(f"💥 **{n['flag']} {n['name']}** vướng chiến hào phe Hiệp Ước, bị phản **-{reflect_dmg} HP** & **-6 Sĩ khí**!")
                        else:
                            dmg_hp_ent += dmg; dmg_mor_ent += 8
                            logs.append(f"⚔️ **{n['flag']} {n['name']}** dẫn bộ binh xung phong gây **-{dmg} HP** & **-8 Sĩ khí**!")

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
                        for enemy in active_players:
                            if enemy["cover_team"] == "Central" and enemy["buff"]:
                                enemy["buff"] = False; p["buff"] = True; stolen = True; break
                        extra = " và cướp thành công kho đạn x2 của địch!" if stolen else "!"
                        logs.append(f"🏔️ **{n['flag']} {n['name']}** tung **Đột kích Alpini** gây **-{dmg} HP**{extra}")

                    elif scode == "US_LEND_LEASE":
                        heal_mor_ent += 15
                        for ally in active_players:
                            if ally["cover_team"] == "Entente": ally["buff"] = True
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
                        enemy_spec = any(e["cover_team"] == "Entente" and (e["action"] in ["SUPPLY", "SKILL"] or e["buff"]) for e in active_players)
                        dmg = (34 if enemy_spec else 18) * mult
                        dmg_hp_ent += dmg; dmg_mor_ent += 12
                        logs.append(f"🗡️ **{n['flag']} {n['name']}** tung **Phục kích Balkan** cắt đường tiếp tế: **-{dmg} HP** & **-12 Sĩ khí**!")

            if cen_gallipoli: dmg_hp_cen = 0
            if ent_gallipoli: dmg_hp_ent = 0

            hp_entente = max(0, min(100, hp_entente + heal_hp_ent - dmg_hp_ent))
            hp_central = max(0, min(100, hp_central + heal_hp_cen - dmg_hp_cen))
            mor_entente = max(0, min(100, mor_entente + heal_mor_ent - dmg_mor_ent))
            mor_central = max(0, min(100, mor_central + heal_mor_cen - dmg_mor_cen))

            # --- GIAI ĐOẠN 2: BAN NGÀY (NHẬT BÁO & HỘI NGHỊ BỎ PHIẾU) ---
            day_img = generate_battlefield_image(turn, "DAY", hp_entente, hp_central, mor_entente, mor_central, event["code"], fx_list)
            day_embed = discord.Embed(
                title=f"☀️ BAN NGÀY (LƯỢT {turn}) — NHẬT BÁO MẶT TRẬN SÁNG SỚM",
                description="\n".join(logs),
                color=0xf39c12
            )
            day_embed.add_field(name="📊 Cục diện chiến tuyến", value=build_ascii_status(hp_entente, hp_central, mor_entente, mor_central), inline=False)

            # Kiểm tra nếu 1 bên đã gục ngay sau Ban Đêm thì kết thúc luôn
            if hp_entente <= 0 or hp_central <= 0 or mor_entente <= 0 or mor_central <= 0:
                if day_img:
                    day_embed.set_image(url="attachment://ban_do_chien_truong.png")
                    await channel.send(embed=day_embed, file=day_img)
                else:
                    await channel.send(embed=day_embed)
                break

            # Nếu bật chế độ Ma Sói (>= 4 người) -> Mở Hội nghị Bỏ phiếu
            if has_spy_mode and len(active_players) >= 3:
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

                try:
                    await asyncio.wait_for(all_voted.wait(), timeout=30.0)
                except asyncio.TimeoutError:
                    pass

                try:
                    await vote_msg.edit(view=None)
                except:
                    pass

                # Tổng hợp phiếu bầu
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

                        if accused["secret_role"] == "GIAN_DIEP":
                            # Bắt đúng Gián Điệp!
                            if accused["cover_team"] == "Entente":
                                mor_entente = min(100, mor_entente + 15)
                            else:
                                mor_central = min(100, mor_central + 15)
                            await channel.send(embed=discord.Embed(
                                title="🚨 VẠCH MẶT THÀNH CÔNG GIÁN ĐIỆP HAI MANG!",
                                description=(
                                    f"Hội nghị đã bỏ phiếu tống giam **{an['flag']} {accused['name']}** ({max_votes} phiếu)!\n"
                                    f"Khám xét tư trang phát hiện mật mã của phe địch — hắn chính là **🕵️ GIÁN ĐIỆP HAI MANG**!\n"
                                    f"🎉 Toàn quân phấn chấn: **+15 Sĩ khí**!"
                                ),
                                color=0x2ecc71
                            ))
                        else:
                            # Tống giam nhầm người trung thành!
                            if accused["cover_team"] == "Entente":
                                mor_entente = max(0, mor_entente - 12)
                            else:
                                mor_central = max(0, mor_central - 12)
                            await channel.send(embed=discord.Embed(
                                title="😱 ÁN OAN TRONG BỘ THAM MƯU!",
                                description=(
                                    f"Hội nghị đã bỏ phiếu tống giam **{an['flag']} {accused['name']}** ({max_votes} phiếu)!\n"
                                    f"Nhưng hồ sơ cho thấy ngài ấy hoàn toàn **🎖️ TRUNG THÀNH**!\n"
                                    f"💔 Sự nghi kỵ bao trùm chiến hào: **-12 Sĩ khí**!"
                                ),
                                color=0xe74c3c
                            ))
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

        # 3. KẾT THÚC TRẬN CHIẾN & PHONG THƯỞNG
        ent_alive = (hp_entente > 0 and mor_entente > 0)
        cen_alive = (hp_central > 0 and mor_central > 0)

        if ent_alive and not cen_alive:
            win_team = "Entente"
            reason = "Quân đội Liên Minh Trung Tâm đã sụp đổ hoàn toàn!" if hp_central <= 0 else "Sĩ khí quân Liên Minh tan rã, binh sĩ đồng loạt buông súng đầu hàng!"
            banner = "🔵 PHE HIỆP ƯỚC (ENTENTE) ĐẠI THẮNG!"
            epilogue = f"🕊️ **Hiệp định Đình chiến Compiègne được ký kết!**\n*{reason} Khải Hoàn Môn rợp bóng cờ hoa đón đoàn quân chiến thắng trở về!*"
            color = 0x3498db
        elif cen_alive and not ent_alive:
            win_team = "Central"
            reason = "Phòng tuyến phe Hiệp Ước bị nghiền nát hoàn toàn!" if hp_entente <= 0 else "Binh biến nổ ra khắp Paris và London vì sĩ khí chạm đáy!"
            banner = "🔴 PHE LIÊN MINH TRUNG TÂM (CENTRAL) ĐẠI THẮNG!"
            epilogue = f"🦅 **Khúc khải hoàn vang vọng tại Berlin và Vienna!**\n*{reason} Trật tự thế giới mới chính thức được thiết lập!*"
            color = 0xe74c3c
        else:
            win_team = "DRAW"
            banner = "🏳️ HÒA NHAU — HÒA BÌNH TRONG DANH DỰ!"
            epilogue = "*Cả hai khối liên minh đều kiệt quệ sau những năm tháng chiến hào đẫm máu và buộc phải ký hòa ước ngừng bắn.*"
            color = 0x95a5a6

        reward_lines = []
        winners_list = []
        for p in players.values():
            n = WWI_NATIONS[p["nation_code"]]
            role_tag = "🕵️ Gián Điệp" if p["secret_role"] == "GIAN_DIEP" else ("🔍 Tình Báo" if p["secret_role"] == "TINH_BAO" else "🎖️ Trung Thành")

            if p["is_ai"]:
                reward_lines.append(f"🤖 {n['flag']} **{p['name']}** *({role_tag})*")
                continue

            u_db = get_user(p["user"].id)
            # Người chơi thắng dựa theo phe thực sự (true_team)
            if win_team == "DRAW" or p["true_team"] == win_team:
                bonus = 500000 if p["secret_role"] == "GIAN_DIEP" else 300000
                u_db["money"] += bonus
                u_db["ww1_wins"] += 1
                winners_list.append(f"{n['flag']} {p['user'].name}")
                reward_lines.append(f"🏆 {n['flag']} **{p['user'].name}** [{role_tag}]: +{bonus:,} Vàng | +1 Chiến công")
            else:
                u_db["money"] += 80000
                reward_lines.append(f"🎖️ {n['flag']} **{p['user'].name}** [{role_tag}]: +80,000 Vàng")

        await save_system()

        final_img = generate_battlefield_image(turn - 1, "DAY", hp_entente, hp_central, mor_entente, mor_central, "DINH_CHIEN", [])
        end_embed = discord.Embed(
            title=f"🏆 {banner}",
            description=f"{epilogue}\n\n**🎁 BẢNG CÔNG BỐ THÂN PHẬN & PHONG THƯỞNG:**\n" + "\n".join(reward_lines),
            color=color
        )
        end_embed.set_footer(text="Dùng lệnh !nangcap để nâng cấp công nghệ quân sự cho trận tiếp theo!")

        if final_img:
            end_embed.set_image(url="attachment://ban_do_chien_truong.png")
            await channel.send(embed=end_embed, file=final_img)
        else:
            await channel.send(embed=end_embed)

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

# ==========================================
# [7] GIAO DIỆN NÂNG CẤP CÔNG NGHỆ & HƯỚNG DẪN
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
            discord.SelectOption(label="⚔️ Luật Chơi Đêm & Ngày", description="Cơ chế Ma Sói, Bỏ phiếu và 5 hành động", emoji="🪖", value="luat"),
            discord.SelectOption(label="🏳️ 9 Quốc Gia & Tuyệt Chiêu", description="Kỹ năng riêng của từng đế quốc", emoji="🌍", value="quocgia"),
            discord.SelectOption(label="🔧 Nâng Cấp Công Nghệ", description="Cách dùng vàng nâng cấp sức mạnh", emoji="🚜", value="congnghe"),
            discord.SelectOption(label="📜 Danh Sách Lệnh Tiếng Việt", description="Tất cả lệnh điều khiển bot", emoji="💻", value="lenh"),
        ]
        super().__init__(placeholder="🔻 Chọn mục bạn muốn xem hướng dẫn...", min_values=1, max_values=1, options=options)

    async def callback(self, interaction: discord.Interaction):
        val = self.values[0]
        embed = discord.Embed(color=0x2f3136)

        if val == "luat":
            embed.title = "⚔️ LUẬT CHƠI ĐẠI CHIẾN THẾ GIỚI I"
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
        elif val == "lenh":
            embed.title = "📜 DANH SÁCH LỆNH TIẾNG VIỆT"
            embed.description = (
                "`!daichien` (hoặc `!ww1`) — Mở sảnh chờ trận chiến Thế chiến 1\n"
                "`!quocgia` — Xem chi tiết 9 quốc gia & lời tuyên chiến\n"
                "`!hoso` — Xem hồ sơ Tư lệnh, quân hàm & ngân sách\n"
                "`!nangcap` — Nâng cấp công nghệ quân sự (Pháo binh, Thiết giáp...)\n"
                "`!bangxephang` — Xem Top Thống chế server\n"
                "`!huongdan` — Mở cẩm nang hướng dẫn này"
            )
        await interaction.response.edit_message(embed=embed, view=self.view)

class HelpView(View):
    def __init__(self):
        super().__init__(timeout=120)
        self.add_item(HelpSelect())

# ==========================================
# [8] CÁC LỆNH NGƯỜI CHƠI (100% TIẾNG VIỆT)
# ==========================================
@bot.command(aliases=["ww1", "chientranh", "choi"])
async def daichien(ctx):
    if ctx.channel.id in ACTIVE_GAMES:
        return await ctx.send("⚠️ Kênh này đang có một trận **Đại Chiến Thế Giới I** diễn ra!")

    ACTIVE_GAMES.add(ctx.channel.id)
    lobby = WW1LobbyView(ctx.author, ctx.channel.id)
    embed = discord.Embed(
        title="⚔️ SẢNH CHỜ: ĐẠI CHIẾN THẾ GIỚI I (1914 - 1918)",
        description=(
            f"{random.choice(OPENING_STORIES)}\n\n"
            f"👑 **Chủ phòng:** {ctx.author.mention}\n"
            f"💡 *Mời đủ **4 người chơi** để kích hoạt vai trò ẩn **Gián Điệp Hai Mang** & **Bỏ phiếu Hội nghị**!*\n\n"
            f"👥 **Danh sách Sĩ quan đã vào phòng (0/9):**\n*Bấm nút **Tham gia** bên dưới để ghi danh!*"
        ),
        color=0xf1c40f
    )
    embed.set_footer(text="Bấm [Luật chơi] hoặc [9 Quốc gia] để xem hướng dẫn trước khi Khai chiến!")
    await ctx.send(embed=embed, view=lobby)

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

@bot.command(aliases=["menu", "thongtin", "canhan"])
async def hoso(ctx):
    u = get_user(ctx.author.id)
    u["name"] = ctx.author.name
    wins = u["ww1_wins"]
    games = u["ww1_games"]
    rate = int((wins / games) * 100) if games > 0 else 0
    t = u["tech"]

    embed = discord.Embed(title="🎖️ HỒ SƠ TỔNG TƯ LỆNH", description=f"Chỉ huy: **{ctx.author.name}**", color=0x2ecc71)
    if ctx.author.display_avatar:
        embed.set_thumbnail(url=ctx.author.display_avatar.url)

    embed.add_field(name="👑 Quân Hàm", value=f"**{get_rank_title(wins)}**", inline=True)
    embed.add_field(name="💰 Ngân Sách", value=f"**{u['money']:,} Vàng**", inline=True)
    embed.add_field(name="⚔️ Chiến Tích", value=f"Thắng: **{wins}/{games}** trận ({rate}%)", inline=True)

    tech_txt = (
        f"💣 Pháo binh: `Lv.{t['phaobinh']}`  |  🚜 Thiết giáp: `Lv.{t['thietgiap']}`\n"
        f"🏥 Quân y: `Lv.{t['quany']}`  |  🎖️ Tham mưu: `Lv.{t['haucan']}`"
    )
    embed.add_field(name="🔧 Công Nghệ Quân Sự", value=tech_txt, inline=False)
    embed.set_footer(text="Gõ !daichien để mở phòng chơi hoặc !nangcap để phát triển quân đội!")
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

@bot.command(aliases=["top", "bxh"])
async def bangxephang(ctx):
    sorted_users = sorted(data.items(), key=lambda x: (x[1].get("ww1_wins", 0), x[1].get("money", 0)), reverse=True)[:10]
    desc = ""
    for i, (uid, info) in enumerate(sorted_users, 1):
        icon = "🥇" if i == 1 else "🥈" if i == 2 else "🥉" if i == 3 else f"#{i}"
        wins = info.get("ww1_wins", 0)
        desc += f"{icon} **{info['name']}** — {get_rank_title(wins)} | 🎖️ `{wins} Thắng` | 💰 `{info['money']:,}`\n"
    embed = discord.Embed(title="🏆 BẢNG VÀNG THỐNG CHẾ ĐẠI CHIẾN", description=desc or "Chưa có dữ liệu.", color=0xffd700)
    await ctx.send(embed=embed)

@bot.command(aliases=["help", "luat"])
async def huongdan(ctx):
    embed = discord.Embed(
        title="📖 CẨM NANG CHỈ HUY ĐẠI CHIẾN THẾ GIỚI I",
        description="Gõ `!daichien` để tạo phòng chơi, hoặc chọn chủ đề bên dưới để xem chi tiết:",
        color=0x00a8ff
    )
    await ctx.send(embed=embed, view=HelpView())

# ==========================================
# [9] LỆNH QUẢN TRỊ ADMIN (TIẾNG VIỆT)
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
    await ctx.send(f"👤 **{member.name}** | 💰 Vàng: `{u['money']:,}` | 🎖️ Thắng: `{u['ww1_wins']}/{u['ww1_games']}` | 🔧 Tech: `{u['tech']}`")

@bot.command()
async def datlai(ctx, member: discord.Member):
    if int(ctx.author.id) not in ADMIN_IDS: return
    if str(member.id) in data:
        del data[str(member.id)]
        await save_system()
        await ctx.send(f"✅ Đã đặt lại hồ sơ của {member.name}.")

# ==========================================
# [10] SỰ KIỆN BOT & KHỞI ĐỘNG
# ==========================================
@bot.event
async def on_message(message):
    if message.author == bot.user:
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
    print(f"Lỗi lệnh: {error}")

@bot.event
async def on_ready():
    print(f'✅ Bot đã đăng nhập: {bot.user}')
    try:
        await bot.load_extension("fun_commands")
        print("✅ Đã kích hoạt module: fun_commands.py")
    except Exception as e:
        print(f"⚠️ Lỗi khi load fun_commands: {e}")

    load_local_db()
    await load_data_from_discord()

    if not auto_backup.is_running():
        auto_backup.start()
        print("✅ Đã bật Auto Backup")

    try:
        await bot.change_presence(activity=discord.Game(name="!daichien hoặc !huongdan | WWI"))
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
