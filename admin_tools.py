"""
admin_tools.py — Công cụ quản trị: !log, !ban, !unban, !banlist, !tonghoplenh

  !log [@admin|ID] [số dòng]            — Xem nhật ký hoạt động của admin (chỉ admin). Từ 21 dòng trở lên sẽ gửi dạng file .txt
  !ban @người|ID [thời gian] [lý do]    — Cấm người đó dùng bot (KHÔNG ban khỏi server). Thời gian: 30m, 2h, 7d, 1d12h, vv (vĩnh viễn)
  !unban @người|ID [lý do]              — Gỡ cấm dùng bot (chỉ admin)
  !banlist                              — Xem danh sách người đang bị cấm dùng bot (chỉ admin)
  !capnhat [#kênh]                      — (Admin) Gửi thông báo cập nhật vào kênh chọn, bỏ trống = kênh đang gõ (sửa UPDATE_NOTES)
  !tonghoplenh                          — Tổng hợp toàn bộ lệnh + gửi kèm file tong_hop_lenh.txt (alias: !lenh, !allcmd)

Ví dụ:
  !ban @An 30m spam lệnh
  !ban 123456789012345678 7d gian lận vàng
  !ban @An vv phá game          (vĩnh viễn)
  !ban @An spam                 (không ghi thời gian -> vĩnh viễn)

Cho các tính năng KHÔNG đi qua lệnh (vd: "hey bot béo", nút bấm, menu), trong main.py hãy gọi:
    cog = bot.get_cog("AdminTools")
    if cog and cog.is_banned(user.id): return
"""
import asyncio
import io
import json
import os
import re
import time
from datetime import datetime, timedelta, timezone
from typing import Optional

import discord
from discord.ext import commands, tasks

from extra_images import ledger_image
from game_images import HAS_PIL, to_file

VN_TZ = timezone(timedelta(hours=7))
LOG_FILE = "admin_log.jsonl"
BAN_FILE = "banned_users.json"
MAX_LOG = 3000
MONEY_LOG_FILE = "player_money_log.jsonl"
BIG_GAIN = 5_000_000       # chỉ ghi khi 1 người nhận thêm từ mức này trở lên
MONEY_POLL = 5             # giây — quét ví người chơi
SRC_FRESH = 600            # nhãn nguồn tiền do game gắn có hiệu lực 10 phút
CMD_FRESH = 1800           # không có nhãn → đoán theo lệnh gần nhất trong 30 phút

# Các lệnh admin có sẵn trong main.py -> tự động ghi log khi admin dùng
AUTO_LOG = {"thongbao", "congvang", "kiemtra", "xuatfile", "datlai", "log", "banlist", "lognguoichoi", "soimo", "logshop", "anbxh", "capnhat", "laypet", "skpet"}
# Toàn bộ lệnh dành cho admin (để ẩn khỏi !tonghoplenh với người thường)
ADMIN_COMMANDS = AUTO_LOG | {"ban", "unban", "mayman"}

DESCRIPTIONS = {
    "daichien": "Mở sảnh chờ Đại Chiến Thế Giới I (Ma Sói thời chiến)",
    "quocgia": "Xem 9 quốc gia & lời tuyên chiến",
    "nangcap": "Nâng cấp công nghệ quân sự",
    "huongdan": "Cẩm nang hướng dẫn game",
    "hoso": "Thẻ hồ sơ người chơi",
    "bangxephang": "Bảng xếp hạng (đổi mục bằng menu)",
    "diemdanh": "Điểm danh nhận vàng mỗi ngày",
    "botbeo": "Chat với Bot Béo (AI)",
    "cuopnganhang": "Sảnh chờ Cướp Ngân Hàng (7 mục tiêu, chặng 6 có thưởng thêm ở hầm lớn)",
    "nhanvatcuop": "Xem 8 nhân vật & địa điểm cướp",
    "xidach": "Xì Dách đấu Nhà Cái",
    "daovang": "Đào Vàng / dò mìn",
    "huy": "Huỷ ván đang mở trong kênh",
    "thongbao": "Gửi thông báo vào kênh thông báo",
    "congvang": "Cộng vàng cho thành viên",
    "kiemtra": "Xem nhanh thông tin 1 thành viên",
    "xuatfile": "Gửi file dữ liệu JSON vào tin nhắn riêng",
    "datlai": "Xoá/đặt lại hồ sơ 1 thành viên",
    "log": "Xem nhật ký hoạt động admin",
    "ban": "Cấm thành viên dùng bot (có thể đặt thời gian)",
    "unban": "Gỡ cấm dùng bot",
    "banlist": "Xem danh sách người bị cấm dùng bot",
    "duangua": "Đua ngựa cá độ, sảnh mở 1 giờ, cược tối đa 100M (người thường 1 cuộc / 2 giờ)",
    "lognguoichoi": "Xem ai vừa nhận từ 5 triệu Vàng trở lên và nhận từ hành động nào",
    "soimo": "Admin soi mìn (được ghi vào nhật ký admin)",
    "tonghoplenh": "Tổng hợp tất cả lệnh (kèm file .txt)",
    "anbxh": "Kiểm tra việc ẩn người chơi khỏi bảng xếp hạng",
    "cuahang": "Cửa hàng: Gradient, Custom Name/Role, cấm bot, mute (mỗi đơn có mã)",
    "check": "Xem các đơn đã mua + mã đơn (admin: gõ thêm \"xong\" để đánh dấu đã giao)",
    "logshop": "Nhật ký mua hàng của cửa hàng (thêm \"cho\" để xem đơn chờ xử lý)",
    "capnhat": "Gửi thông báo cập nhật (UPDATE_NOTES) vào kênh chọn: !capnhat [#kênh]",
    "mayman": "Cài cho 1 người: lần quay hũ tới chắc chắn Jackpot 777 (thêm \"huy\" để huỷ)",
    "thucung": "Nuôi thú cưng: mua trứng, cho ăn, cử đi thám hiểm lấy vàng, nâng cấp, chợ",
    "chothu": "Chợ thú: xem & mua thú người chơi khác đang rao bán",
    "banthu": "Đăng bán thú: !banthu <số #> <giá> (vd !banthu 3 50m)",
    "phaan": "Phá Án (cả nhóm): điều tra 5 manh mối, thảo luận, bỏ phiếu chọn thủ phạm",
    "xem": "Xem thẻ thú để khoe: !xem <số #> [@người]",
    "mac": "Mặc phụ kiện cho thú: !mac <số #> <mã phụ kiện> (mã xem ở !phukien)",
    "thao": "Tháo phụ kiện khỏi thú: !thao <số #> <hat|back|aura>",
    "nangsao": "Nâng sao thú bằng cách hiến thú trùng loài: !nangsao <số #> (+10% vàng/sao)",
    "bosuutap": "Bộ sưu tập thú, nhận thưởng khi đủ bộ",
    "toppet": "Bảng xếp hạng thú cưng (có Lực chiến đội và Thắng PvP)",
    "daupet": "Đấu Pet: chọn đội 3 thú, đánh ải, đánh Boss ngày",
    "doihinh": "Chọn đội chiến đấu: !doihinh <số #> [số #] [số #]",
    "thachdau": "Thách đấu giao hữu với đội của người khác: !thachdau @người (không cược vàng)",
    "thanhtuu": "Thành tựu thú cưng: đạt mốc nhận vàng + phụ kiện",
    "skpet": "Admin: !skpet xem sự kiện • !skpet <mã> bật • !skpet tat tắt • !skpet auto theo lịch",
    "phukien": "Cửa hàng phụ kiện cho thú",
    "laypet": "Admin: !laypet <tên/mã loài>[, loài khác] — nhận đúng con đó, ★ và cấp tối đa (đỡ phải xóa)",
    "tui": "Túi chứa thú (chuồng đầy thì thú mới tự vào đây, có ảnh)",
    "cattui": "Cất thú vào túi: !cattui <số #> [số #...]",
    "laytui": "Đưa thú từ túi ra chuồng: !laytui <số #> [số #...]",
    "kiempet": "Hướng dẫn kiếm thú xịn (có ảnh): trứng, mảnh, Giới Hạn, sự kiện",
    "thoitiet": "Thời tiết Thú Cưng: chỉ số, tác động lên vùng, dự báo 12 giờ (có ảnh)",
    "dokhocuop": "Xem các độ khó của Cướp Ngân Hàng",
}

COG_TITLES = {
    "ProfileCog": "👤 Hồ sơ & Điểm danh",
    "ChessMeme": "🐧 Chat Bot Béo",
    "AdminTools": "🛠️ Tiện ích",
}
GENERAL = "🎮 Lệnh chung & Minigame"
ADMIN_GROUP = "🔒 Quản trị (Admin)"

# Nội dung !capnhat gửi đi — mỗi lần có bản cập nhật mới chỉ cần sửa đoạn này.
UPDATE_NOTES = """⚔️ **Thú Cưng — Chiến Đấu & Sự Kiện** — gõ `!thucung`
• ⚔️ **Đấu Pet** (`!daupet`): chọn đội **3 thú** ở menu hoặc `!doihinh 1 2 3`. Thú có ❤️ máu • ⚔️ công • 💨 tốc độ, tính từ cấp, độ hiếm, ★, Shiny và phụ kiện (Mũ → công, Lưng → máu, Hào quang → tốc độ)
• 🔗 **Cộng hưởng**: 3 thú cùng hệ **+15%** công/máu, 3 hệ khác nhau **+10%**
• 🏰 **Đánh ải** (tối đa 10 lượt/ngày): thắng nhận vàng + XP cho cả đội • 👹 **Boss ngày**: mỗi ngày 1 lượt, hạ được càng nhiều máu thưởng càng lớn, hạ gục thưởng lớn
• 🥊 `!thachdau @người`: giao hữu với đội của người khác, **không cược vàng** — thắng nhận XP, tối đa 10 trận thắng có thưởng mỗi ngày
• 🏆 `!toppet` có thêm bảng **Lực chiến đội** và **Thắng PvP** • 🏅 `!thanhtuu`: đạt mốc nhận vàng + phụ kiện

🎪 **Sự kiện Thú Cưng** — Tết 🧧 • Trung Thu 🥮 • Halloween 🎃 • Giáng Sinh 🎄 • Nhật Thực 🌑 (Nhật Thực do Admin bật)
• Khi có sự kiện, thám hiểm thành công và `!santhu` rơi **🎟️ Token**; chuồng hiện banner và nút **🎪 Sự Kiện**
• 🥚 **Trứng Sự Kiện** (15 Token): **15%** ra thú **Giới Hạn riêng của sự kiện** (Kỳ Lân Lửa Tết, Hồ Ly Chín Đuôi, Ma Mèo Bí Ngô, Rồng Băng Tuyết, Phượng Hoàng Nhật Thực), còn lại Sử Thi / Huyền Thoại / Thần Thoại
• 🎯 Mốc Token **20 / 50 / 100 / 200** nhận vàng + phụ kiện + trứng (mỗi mốc một lần mỗi mùa)
• 👹 **Boss cộng đồng**: cả server cùng đánh (3 lượt/ngày/người), sát thương cộng dồn; boss gục thì ai đã đánh đều nhận 🧰 rương — nhớ mở trước khi sự kiện hết!

📖 Gõ `!trochoi` để xem toàn bộ trò chơi, `!huongdan` để xem hướng dẫn, `!huy` để huỷ ván đang mở."""

PERMA_WORDS = {"vv", "vinhvien", "vĩnhviễn", "perm", "permanent", "forever"}
_DUR_RE = re.compile(r"^(?:(\d+)d)?(?:(\d+)h)?(?:(\d+)m)?$", re.IGNORECASE)


def parse_duration(token: str) -> Optional[timedelta]:
    """'30m' / '2h' / '7d' / '1d12h30m' -> timedelta. Trả None nếu không phải thời gian."""
    token = token.strip().lower()
    if not token:
        return None
    m = _DUR_RE.match(token)
    if not m or not any(m.groups()):
        return None
    d, h, mi = (int(x) if x else 0 for x in m.groups())
    td = timedelta(days=d, hours=h, minutes=mi)
    return td if td.total_seconds() > 0 else None


def fmt_duration(td: timedelta) -> str:
    secs = int(td.total_seconds())
    d, rem = divmod(secs, 86400)
    h, rem = divmod(rem, 3600)
    m = rem // 60
    parts = []
    if d:
        parts.append(f"{d} ngày")
    if h:
        parts.append(f"{h} giờ")
    if m:
        parts.append(f"{m} phút")
    return " ".join(parts) or "dưới 1 phút"


def admin_only():
    async def predicate(ctx):
        return ctx.author.id in ctx.bot.admin_ids
    return commands.check(predicate)


class BotBanned(commands.CheckFailure):
    """Người dùng đang bị cấm dùng bot."""
    def __init__(self, entry: dict):
        self.entry = entry
        super().__init__("Bạn đang bị cấm dùng bot.")


class AdminTools(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.logs: list[dict] = []
        self.bans: dict[str, dict] = {}   # {user_id(str): {"until": iso|None, "reason", "by", "at"}}
        self._load()
        self._load_bans()
        self.mlogs: list[dict] = []
        self._snap: dict[str, int] = {}
        self._last_cmd: dict[int, tuple] = {}
        self._load_money_log()
        if not hasattr(bot, "money_src"):
            bot.money_src = {}

    async def cog_load(self):
        self._snap = {uid: u.get("money", 0) for uid, u in self.bot.db.items() if isinstance(u, dict)}
        self.watch_money.start()

    async def cog_unload(self):
        self.watch_money.cancel()

    # ---------- NHẬT KÝ TIỀN NGƯỜI CHƠI (chỉ ghi khoản nhận >= BIG_GAIN) ----------
    def _load_money_log(self):
        if not os.path.exists(MONEY_LOG_FILE):
            return
        try:
            with open(MONEY_LOG_FILE, "r", encoding="utf-8") as f:
                self.mlogs = [json.loads(l) for l in f if l.strip()][-MAX_LOG:]
        except Exception as e:
            print(f"⚠️ Lỗi đọc {MONEY_LOG_FILE}: {e}")

    def _money_source(self, uid: int) -> str:
        src = self.bot.money_src.pop(uid, None)
        if src and time.time() - src[1] < SRC_FRESH:
            return src[0]
        cmd = self._last_cmd.get(uid)
        if cmd and time.time() - cmd[1] < CMD_FRESH:
            return f"Lệnh !{cmd[0]} (game chưa gắn nhãn nguồn)"
        return "Không rõ nguồn (cộng trực tiếp / game chưa gắn nhãn)"

    @tasks.loop(seconds=MONEY_POLL)
    async def watch_money(self):
        gains = []
        for uid, u in list(self.bot.db.items()):
            if not isinstance(u, dict):
                continue
            m = u.get("money", 0)
            prev = self._snap.get(uid)
            self._snap[uid] = m
            if prev is not None and m - prev >= BIG_GAIN:
                gains.append((uid, u, m - prev, m))
        if len(gains) > 5:  # nhiều người nhảy tiền cùng lúc = nạp lại dữ liệu backup, không phải gian lận
            return
        for uid, u, delta, m in gains:
            entry = {"t": datetime.now(VN_TZ).isoformat(timespec="seconds"), "id": int(uid), "name": u.get("name", "?"),
                     "amount": delta, "src": self._money_source(int(uid)), "bal": m}
            self.mlogs = (self.mlogs + [entry])[-MAX_LOG:]
            try:
                with open(MONEY_LOG_FILE, "a", encoding="utf-8") as f:
                    f.write(json.dumps(entry, ensure_ascii=False) + "\n")
            except Exception as e:
                print(f"⚠️ Lỗi ghi {MONEY_LOG_FILE}: {e}")

    @watch_money.before_loop
    async def _wait_ready(self):
        await self.bot.wait_until_ready()

    @commands.Cog.listener()
    async def on_command(self, ctx):
        if ctx.command is None:
            return
        self._last_cmd[ctx.author.id] = (ctx.command.qualified_name, time.time())
        if ctx.command.qualified_name == "congvang" and ctx.author.id in self.bot.admin_ids:
            ids = {m.id for m in ctx.message.mentions} | {int(x) for x in re.findall(r"\d{15,20}", ctx.message.content)}
            for i in ids:
                self.bot.money_src[i] = (f"Admin {ctx.author.name} cộng vàng (!congvang)", time.time())

    @commands.command(name="lognguoichoi", aliases=["logtien", "lognc"], help="Xem nhật ký nhận tiền lớn của người chơi")
    @admin_only()
    async def lognguoichoi(self, ctx, *args: str):
        target_id, limit = None, 10
        for a in args:
            if a.isdigit() and len(a) <= 3:
                limit = int(a)
            elif (m := re.search(r"\d{15,20}", a)):
                target_id = int(m.group())
        limit = max(1, min(limit, 200))
        rows = [e for e in self.mlogs if target_id is None or e["id"] == target_id][-limit:][::-1]
        who = f"<@{target_id}>" if target_id else "tất cả người chơi"
        if not rows:
            return await ctx.send(f"📭 Chưa ai nhận từ **{BIG_GAIN:,} Vàng** trở lên ({who}).",
                                  allowed_mentions=discord.AllowedMentions.none())

        def fmt(e):
            return (datetime.fromisoformat(e["t"]).strftime("%d/%m %H:%M"), e["name"], e["amount"], e["src"], e["bal"])
        kw = {"allowed_mentions": discord.AllowedMentions.none()}
        if len(rows) > 10:
            text = "\n".join(f"[{t}] {n} ({e['id']}) +{a:,} • {s} • số dư {b:,}" for e, (t, n, a, s, b) in ((e, fmt(e)) for e in rows))
            kw["file"] = discord.File(io.BytesIO(text.encode("utf-8")), filename="log_nguoi_choi.txt")
        embed = discord.Embed(title="💰 NHẬT KÝ NHẬN TIỀN LỚN", color=0x2ecc71,
                              description=f"Chỉ ghi khoản nhận từ **{BIG_GAIN:,} Vàng** • {who} • {len(rows)} dòng gần nhất")
        img = await asyncio.to_thread(ledger_image, [fmt(e) for e in rows[:10]], "NHẬT KÝ TIỀN NGƯỜI CHƠI",
                                      f"từ {BIG_GAIN // 1_000_000}M Vàng") if HAS_PIL else None
        if img is not None:
            embed.set_image(url="attachment://log_tien.png")
            kw["files"] = [to_file(img, "log_tien.png")] + ([kw.pop("file")] if "file" in kw else [])
        else:
            embed.description += "\n\n" + "\n".join(f"`{fmt(e)[0]}` **{e['name']}** +{e['amount']:,} • {discord.utils.escape_markdown(e['src'])}" for e in rows[:15])
        await ctx.send(embed=embed, **kw)

    # ---------- LƯU / ĐỌC NHẬT KÝ ----------
    def _load(self):
        if not os.path.exists(LOG_FILE):
            return
        try:
            with open(LOG_FILE, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if line:
                        self.logs.append(json.loads(line))
            self.logs = self.logs[-MAX_LOG:]
        except Exception as e:
            print(f"⚠️ Lỗi đọc {LOG_FILE}: {e}")

    def add_log(self, admin, action: str, detail: str = "", channel_id: Optional[int] = None):
        """Ghi 1 dòng nhật ký. main.py cũng gọi hàm này (tính năng /ID_KENH)."""
        entry = {
            "t": datetime.now(VN_TZ).isoformat(timespec="seconds"),
            "id": admin.id,
            "name": getattr(admin, "name", str(admin.id)),
            "action": action,
            "detail": detail[:300],
            "ch": channel_id,
        }
        self.logs.append(entry)
        try:
            if len(self.logs) > MAX_LOG:
                self.logs = self.logs[-MAX_LOG:]
                with open(LOG_FILE, "w", encoding="utf-8") as f:
                    f.write("".join(json.dumps(e, ensure_ascii=False) + "\n" for e in self.logs))
            else:
                with open(LOG_FILE, "a", encoding="utf-8") as f:
                    f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        except Exception as e:
            print(f"⚠️ Lỗi ghi {LOG_FILE}: {e}")

    @commands.Cog.listener()
    async def on_command_completion(self, ctx):
        if ctx.command is None or ctx.author.id not in self.bot.admin_ids:
            return
        name = ctx.command.qualified_name
        if name in AUTO_LOG:
            self.add_log(ctx.author, name, ctx.message.content[:300], ctx.channel.id)

    @staticmethod
    def _fmt(e: dict) -> str:
        try:
            t = datetime.fromisoformat(e["t"]).strftime("%d/%m %H:%M")
        except Exception:
            t = "??/?? ??:??"
        ch = f" (kênh {e['ch']})" if e.get("ch") else ""
        return f"[{t}] {e['name']} ({e['id']}) • {e['action']}: {e['detail']}{ch}"

    # ---------- LƯU / ĐỌC DANH SÁCH BAN ----------
    def _load_bans(self):
        if not os.path.exists(BAN_FILE):
            return
        try:
            with open(BAN_FILE, "r", encoding="utf-8") as f:
                self.bans = json.load(f)
        except Exception as e:
            print(f"⚠️ Lỗi đọc {BAN_FILE}: {e}")
            self.bans = {}

    def _save_bans(self):
        try:
            with open(BAN_FILE, "w", encoding="utf-8") as f:
                json.dump(self.bans, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"⚠️ Lỗi ghi {BAN_FILE}: {e}")

    def get_ban(self, user_id: int) -> Optional[dict]:
        """Trả về thông tin ban nếu còn hiệu lực; tự xoá nếu đã hết hạn."""
        entry = self.bans.get(str(user_id))
        if not entry:
            return None
        until = entry.get("until")
        if until:
            try:
                if datetime.fromisoformat(until) <= datetime.now(timezone.utc):
                    del self.bans[str(user_id)]
                    self._save_bans()
                    return None
            except Exception:
                pass
        return entry

    def is_banned(self, user_id: int) -> bool:
        """Dùng trong main.py cho các tính năng không đi qua lệnh (hey bot béo, nút bấm...)."""
        if user_id in getattr(self.bot, "admin_ids", ()):
            return False
        return self.get_ban(user_id) is not None

    @staticmethod
    def _until_text(entry: dict) -> str:
        if not entry.get("until"):
            return "**vĩnh viễn**"
        dt = datetime.fromisoformat(entry["until"])
        return f"đến {discord.utils.format_dt(dt, 'f')} ({discord.utils.format_dt(dt, 'R')})"

    # ---------- CHẶN LỆNH CỦA NGƯỜI BỊ BAN (áp dụng cho MỌI lệnh) ----------
    async def bot_check(self, ctx):
        if ctx.author.id in self.bot.admin_ids:
            return True
        entry = self.get_ban(ctx.author.id)
        if entry:
            raise BotBanned(entry)
        return True

    @commands.Cog.listener()
    async def on_command_error(self, ctx, error):
        if isinstance(error, BotBanned):
            e = error.entry
            await ctx.send(
                f"🚫 {ctx.author.mention} bạn đang bị cấm dùng bot ({self._until_text(e)}).\n"
                f"📝 Lý do: {e.get('reason', 'Không có lý do')}",
                allowed_mentions=discord.AllowedMentions.none(),
            )

    # ---------- !log ----------
    @commands.command(name="log", help="Xem nhật ký hoạt động của admin")
    @admin_only()
    async def log_cmd(self, ctx, *args: str):
        target_id = None
        limit = 15
        for a in args:
            if a.isdigit() and len(a) <= 3:
                limit = int(a)
            else:
                m = re.search(r"\d{15,20}", a)
                if m:
                    target_id = int(m.group())
        limit = max(1, min(limit, 200))

        rows = [e for e in self.logs if target_id is None or e["id"] == target_id]
        rows = rows[-limit:]
        if not rows:
            return await ctx.send("📭 Chưa có hoạt động nào được ghi lại.")

        who = f"<@{target_id}>" if target_id else "tất cả admin"
        if limit > 20 or len(rows) > 20:
            text = "\n".join(self._fmt(e) for e in reversed(rows))
            file = discord.File(io.BytesIO(text.encode("utf-8")), filename="admin_log.txt")
            return await ctx.send(f"📜 Nhật ký của {who} ({len(rows)} dòng gần nhất):", file=file,
                                  allowed_mentions=discord.AllowedMentions.none())

        lines = []
        for e in reversed(rows):
            try:
                t = datetime.fromisoformat(e["t"]).strftime("%d/%m %H:%M")
            except Exception:
                t = "??"
            detail = discord.utils.escape_markdown(e["detail"])[:120]
            lines.append(f"`{t}` **{e['name']}** • `{e['action']}` {detail}")
        embed = discord.Embed(title="📜 NHẬT KÝ HOẠT ĐỘNG ADMIN", description="\n".join(lines)[:4000], color=0x95a5a6)
        embed.set_footer(text="!log [@admin|ID] [số dòng] — từ 21 dòng sẽ gửi dạng file")
        await ctx.send(embed=embed, allowed_mentions=discord.AllowedMentions.none())

    # ---------- !ban ----------
    @commands.command(name="ban", help="Cấm thành viên dùng bot: !ban @người|ID [30m|2h|7d|vv] [lý do]")
    @admin_only()
    async def ban_cmd(self, ctx, target: discord.User, *, rest: str = ""):
        async def fail(msg):
            self.add_log(ctx.author, "ban (THẤT BẠI)", f"{target} ({target.id}): {msg}", ctx.channel.id)
            await ctx.send(f"❌ {msg}")

        if target.id == ctx.author.id:
            return await fail("Bạn không thể tự ban chính mình.")
        if target.id == self.bot.user.id:
            return await fail("Không thể ban bot.")
        if target.id in self.bot.admin_ids:
            return await fail("Không thể ban một admin của bot.")

        # Tách [thời gian] [lý do]
        rest = rest.strip()
        first, _, remainder = rest.partition(" ")
        duration: Optional[timedelta] = None
        if first.lower() in PERMA_WORDS:
            reason = remainder.strip()
        else:
            duration = parse_duration(first)
            reason = remainder.strip() if duration else rest
        reason = reason or "Không có lý do"

        now = datetime.now(timezone.utc)
        until = (now + duration) if duration else None
        self.bans[str(target.id)] = {
            "until": until.isoformat() if until else None,
            "reason": reason[:500],
            "by": ctx.author.id,
            "at": now.isoformat(),
            "name": str(target),
        }
        self._save_bans()

        dur_text = fmt_duration(duration) if duration else "Vĩnh viễn"
        self.add_log(ctx.author, "ban", f"{target} ({target.id}) • {dur_text} • Lý do: {reason}", ctx.channel.id)

        embed = discord.Embed(title="🔨 ĐÃ CẤM DÙNG BOT", color=0xe74c3c)
        embed.add_field(name="Người bị cấm", value=f"{target} (`{target.id}`)", inline=False)
        embed.add_field(name="Thời gian", value=dur_text if not until else f"{dur_text} — hết hạn {discord.utils.format_dt(until, 'R')}", inline=False)
        embed.add_field(name="Lý do", value=reason[:1000], inline=False)
        embed.set_footer(text=f"Thực hiện bởi {ctx.author.name} • Người này vẫn ở trong server, chỉ không dùng được bot")
        await ctx.send(embed=embed)

    # ---------- !unban ----------
    @commands.command(name="unban", help="Gỡ cấm dùng bot (dùng @ hoặc ID)")
    @admin_only()
    async def unban_cmd(self, ctx, target: discord.User, *, reason: str = "Không có lý do"):
        if self.get_ban(target.id) is None:
            self.add_log(ctx.author, "unban (THẤT BẠI)", f"{target} ({target.id}): không bị cấm", ctx.channel.id)
            return await ctx.send("❌ Người này hiện không bị cấm dùng bot.")
        self.bans.pop(str(target.id), None)
        self._save_bans()
        self.add_log(ctx.author, "unban", f"{target} ({target.id}) • Lý do: {reason}", ctx.channel.id)
        await ctx.send(f"✅ Đã gỡ cấm **{target}** (`{target.id}`), người này dùng bot lại được rồi.")

    # ---------- !banlist ----------
    @commands.command(name="banlist", aliases=["dsban"], help="Xem danh sách người bị cấm dùng bot")
    @admin_only()
    async def banlist_cmd(self, ctx):
        active = [(uid, e) for uid, e in list(self.bans.items()) if self.get_ban(int(uid))]
        if not active:
            return await ctx.send("📭 Hiện không có ai bị cấm dùng bot.")
        lines = []
        for uid, e in active[:25]:
            lines.append(f"• <@{uid}> (`{uid}`) — {self._until_text(e)}\n   📝 {discord.utils.escape_markdown(e.get('reason', '—'))[:100]}")
        embed = discord.Embed(title=f"🚫 DANH SÁCH CẤM DÙNG BOT ({len(active)})",
                              description="\n".join(lines)[:4000], color=0xe67e22)
        await ctx.send(embed=embed, allowed_mentions=discord.AllowedMentions.none())

    # ---------- !capnhat ----------
    @commands.command(name="capnhat", help="Admin: gửi thông báo cập nhật: !capnhat [#kênh] (bỏ trống = kênh đang gõ)")
    @admin_only()
    async def capnhat_cmd(self, ctx, channel: Optional[discord.TextChannel] = None):
        target = channel or ctx.channel
        embed = discord.Embed(title="🆕 CẬP NHẬT MỚI", description=UPDATE_NOTES, color=0x2ecc71)
        embed.set_footer(text=f"Admin: {ctx.author.name}")
        try:
            await target.send(embed=embed, allowed_mentions=discord.AllowedMentions.none())
        except discord.Forbidden:
            return await ctx.send(f"❌ Bot không có quyền gửi tin vào {target.mention}.")
        if target != ctx.channel:
            await ctx.send(f"✅ Đã gửi thông báo cập nhật vào {target.mention}.")

    # ---------- !tonghoplenh ----------
    def _collect(self, is_admin: bool):
        groups: dict[str, list] = {}
        for cmd in sorted(self.bot.commands, key=lambda c: c.name):
            if cmd.hidden:
                continue
            if cmd.name in ADMIN_COMMANDS:
                if not is_admin:
                    continue
                group = ADMIN_GROUP
            else:
                group = COG_TITLES.get(cmd.cog_name, GENERAL if not cmd.cog_name else f"📦 {cmd.cog_name}")
            desc = DESCRIPTIONS.get(cmd.name) or cmd.brief or (cmd.help or "").split("\n")[0] or "—"
            usage = f"!{cmd.name}" + (f" {cmd.signature}" if cmd.signature else "")
            alias = ", ".join(f"!{a}" for a in cmd.aliases)
            groups.setdefault(group, []).append((usage, alias, desc))
        order = [GENERAL, "👤 Hồ sơ & Điểm danh", "🐧 Chat Bot Béo", "🛠️ Tiện ích", ADMIN_GROUP]
        keys = sorted(groups, key=lambda k: order.index(k) if k in order else 50)
        return {k: groups[k] for k in keys}

    @commands.command(name="tonghoplenh", aliases=["lenh", "allcmd", "danhsachlenh"], help="Tổng hợp tất cả lệnh")
    async def tonghoplenh(self, ctx):
        is_admin = ctx.author.id in self.bot.admin_ids
        groups = self._collect(is_admin)

        lines = ["===== TỔNG HỢP LỆNH BOT =====", f"Tạo lúc: {datetime.now(VN_TZ):%d/%m/%Y %H:%M} (giờ VN)", ""]
        for g, items in groups.items():
            lines.append(f"## {g}")
            for usage, alias, desc in items:
                lines.append(f"  {usage}" + (f"   (alias: {alias})" if alias else ""))
                lines.append(f"      → {desc}")
            lines.append("")
        lines += ["## 🐧 Gọi AI không cần prefix", "  hey bot béo <câu hỏi>", "      → Hỏi Bot Béo trực tiếp", "  hi / hello / chào", "      → Bot Béo chào lại", ""]
        text = "\n".join(lines)

        embed = discord.Embed(title="📚 TỔNG HỢP LỆNH", color=0x3498db,
                              description="Chi tiết đầy đủ (cú pháp, alias, mô tả) nằm trong file đính kèm bên dưới 👇")
        for g, items in groups.items():
            val = " ".join(f"`!{u.split()[0][1:]}`" for u, _, _ in items)
            embed.add_field(name=g, value=val[:1024], inline=False)
        embed.add_field(name="🐧 Không cần prefix", value="`hey bot béo <câu hỏi>` • `hi` • `hello` • `chào`", inline=False)
        embed.set_footer(text=f"Tổng {sum(len(v) for v in groups.values())} lệnh")
        file = discord.File(io.BytesIO(text.encode("utf-8")), filename="tong_hop_lenh.txt")
        await ctx.send(embed=embed, file=file)


async def setup(bot):
    await bot.add_cog(AdminTools(bot))
