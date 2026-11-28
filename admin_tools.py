"""
admin_tools.py — Công cụ quản trị: !log, !ban, !unban, !banlist, !tonghoplenh

  !log [@admin|ID] [số dòng]            — Nhật ký hoạt động admin: có ẢNH đại diện + LẬT TRANG bằng nút bấm (chỉ admin)
  !ban @người|ID [thời gian] [lý do]    — Cấm người đó dùng bot (KHÔNG ban khỏi server). Thời gian: 30m, 2h, 7d, 1d12h, vv (vĩnh viễn)
  !unban @người|ID [lý do]              — Gỡ cấm dùng bot (chỉ admin)
  !banlist                              — Danh sách người đang bị cấm dùng bot, có lật trang (chỉ admin)
  !tonghoplenh                          — Tổng hợp toàn bộ lệnh + gửi kèm file tong_hop_lenh.txt (alias: !lenh, !allcmd)

Ví dụ:
  !ban @An 30m spam lệnh
  !ban 123456789012345678 7d gian lận vàng
  !ban @An vv phá game          (vĩnh viễn)
  !ban @An spam                 (không ghi thời gian -> vĩnh viễn)
  !log                          (30 dòng gần nhất của mọi admin)
  !log @Binh 100                (100 dòng gần nhất của admin Binh)

Cho các tính năng KHÔNG đi qua lệnh (vd: "hey bot béo", nút bấm, menu), trong main.py / cog khác hãy gọi:
    cog = bot.get_cog("AdminTools")
    if cog and cog.is_banned(user.id): return
(fun_commands.py bản mới đã tự làm việc này.)
"""
import io
import json
import math
import os
import re
from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import Awaitable, Callable, Optional

import discord
from discord.ext import commands

VN_TZ = timezone(timedelta(hours=7))
LOG_FILE = "admin_log.jsonl"
BAN_FILE = "banned_users.json"
MAX_LOG = 3000
LOG_DEFAULT = 30      # số dòng mặc định của !log
LOG_MAX_VIEW = 500    # tối đa cho 1 lần !log
LOG_PER_PAGE = 6      # số dòng mỗi trang của !log
BAN_PER_PAGE = 5      # số người mỗi trang của !banlist

# Các lệnh admin có sẵn trong main.py -> tự động ghi log khi admin dùng
AUTO_LOG = {"thongbao", "congvang", "kiemtra", "xuatfile", "datlai", "log", "banlist"}
# Toàn bộ lệnh dành cho admin (để ẩn khỏi !tonghoplenh với người thường)
ADMIN_COMMANDS = AUTO_LOG | {"ban", "unban"}

# Icon + màu theo loại hành động (hiển thị trong !log)
ACTION_ICONS = {
    "ban": "🔨", "unban": "🕊️", "congvang": "💰", "thongbao": "📢",
    "kiemtra": "🔍", "xuatfile": "📤", "datlai": "♻️", "log": "📜", "banlist": "🚫",
}
ACTION_COLORS = {
    "ban": 0xE74C3C, "unban": 0x2ECC71, "congvang": 0xF1C40F, "thongbao": 0x3498DB,
    "kiemtra": 0x1ABC9C, "xuatfile": 0x9B59B6, "datlai": 0xE67E22,
}

DESCRIPTIONS = {
    "daichien": "Mở sảnh chờ Đại Chiến Thế Giới I (Ma Sói thời chiến)",
    "quocgia": "Xem 9 quốc gia & lời tuyên chiến",
    "nangcap": "Nâng cấp công nghệ quân sự",
    "huongdan": "Cẩm nang hướng dẫn game",
    "hoso": "Thẻ hồ sơ người chơi",
    "bangxephang": "Bảng xếp hạng (đổi mục bằng menu)",
    "diemdanh": "Điểm danh nhận vàng mỗi ngày",
    "botbeo": "Chat với Bot Béo (AI)",
    "cuopnganhang": "Sảnh chờ Cướp Ngân Hàng",
    "nhanvatcuop": "Xem 8 nhân vật & địa điểm cướp",
    "xidach": "Xì Dách đấu Nhà Cái",
    "daovang": "Đào Vàng / dò mìn",
    "huy": "Huỷ ván đang mở trong kênh",
    "thongbao": "Gửi thông báo vào kênh thông báo",
    "congvang": "Cộng vàng cho thành viên",
    "kiemtra": "Xem nhanh thông tin 1 thành viên",
    "xuatfile": "Gửi file dữ liệu JSON vào tin nhắn riêng",
    "datlai": "Xoá/đặt lại hồ sơ 1 thành viên",
    "log": "Xem nhật ký hoạt động admin (có ảnh + lật trang)",
    "ban": "Cấm thành viên dùng bot (có thể đặt thời gian)",
    "unban": "Gỡ cấm dùng bot",
    "banlist": "Xem danh sách người bị cấm dùng bot",
    "tonghoplenh": "Tổng hợp tất cả lệnh (kèm file .txt)",
}

COG_TITLES = {
    "ProfileCog": "👤 Hồ sơ & Điểm danh",
    "ChessMeme": "🐧 Chat Bot Béo",
    "AdminTools": "🛠️ Tiện ích",
}
GENERAL = "🎮 Lệnh chung & Minigame"
ADMIN_GROUP = "🔒 Quản trị (Admin)"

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


# =====================================================================
#  VIEW LẬT TRANG DÙNG CHUNG (cho !log và !banlist)
# =====================================================================
class PagedView(discord.ui.View):
    """Embed nhiều trang với nút ⏮ ◀ [x/y] ▶ ⏭ + (tuỳ chọn) xuất file .txt + đóng.
    Chỉ người gọi lệnh mới bấm được."""

    def __init__(
        self,
        author_id: int,
        total_pages: int,
        render: Callable[[int], Awaitable[discord.Embed]],
        export: Optional[tuple[str, Callable[[], str]]] = None,
        timeout: float = 180,
    ):
        super().__init__(timeout=timeout)
        self.author_id = author_id
        self.total = max(1, total_pages)
        self.render = render
        self.export = export
        self.page = 0
        self.message: Optional[discord.Message] = None

        S = discord.ButtonStyle
        self.btn_first = discord.ui.Button(emoji="⏮️", style=S.secondary)
        self.btn_prev = discord.ui.Button(emoji="◀️", style=S.primary)
        self.btn_page = discord.ui.Button(label="1/1", style=S.secondary, disabled=True)
        self.btn_next = discord.ui.Button(emoji="▶️", style=S.primary)
        self.btn_last = discord.ui.Button(emoji="⏭️", style=S.secondary)
        self.btn_first.callback = self._first
        self.btn_prev.callback = self._prev
        self.btn_next.callback = self._next
        self.btn_last.callback = self._last
        for b in (self.btn_first, self.btn_prev, self.btn_page, self.btn_next, self.btn_last):
            self.add_item(b)

        if export:
            btn_file = discord.ui.Button(label="Xuất file .txt", emoji="📄", style=S.success, row=1)
            btn_file.callback = self._export
            self.add_item(btn_file)
        btn_close = discord.ui.Button(label="Đóng", emoji="✖️", style=S.danger, row=1)
        btn_close.callback = self._close
        self.add_item(btn_close)
        self._sync()

    def _sync(self):
        at_first = self.page <= 0
        at_last = self.page >= self.total - 1
        self.btn_first.disabled = self.btn_prev.disabled = at_first
        self.btn_next.disabled = self.btn_last.disabled = at_last
        self.btn_page.label = f"{self.page + 1}/{self.total}"

    async def start(self, ctx):
        embed = await self.render(0)
        self.message = await ctx.send(embed=embed, view=self, allowed_mentions=discord.AllowedMentions.none())

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.author_id:
            await interaction.response.send_message("🔒 Chỉ người gọi lệnh mới bấm được nút này nhé.", ephemeral=True)
            return False
        return True

    async def _go(self, interaction: discord.Interaction, page: int):
        self.page = max(0, min(page, self.total - 1))
        self._sync()
        embed = await self.render(self.page)
        await interaction.response.edit_message(embed=embed, view=self)

    async def _first(self, interaction):
        await self._go(interaction, 0)

    async def _prev(self, interaction):
        await self._go(interaction, self.page - 1)

    async def _next(self, interaction):
        await self._go(interaction, self.page + 1)

    async def _last(self, interaction):
        await self._go(interaction, self.total - 1)

    async def _export(self, interaction: discord.Interaction):
        name, build = self.export
        data = io.BytesIO(build().encode("utf-8"))
        await interaction.response.send_message("📄 File đầy đủ đây:", file=discord.File(data, filename=name), ephemeral=True)

    async def _close(self, interaction: discord.Interaction):
        await interaction.response.edit_message(view=None)
        self.stop()

    async def on_timeout(self):
        for child in self.children:
            child.disabled = True
        if self.message:
            try:
                await self.message.edit(view=self)
            except discord.HTTPException:
                pass


# =====================================================================
#  COG
# =====================================================================
class AdminTools(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.logs: list[dict] = []
        self.bans: dict[str, dict] = {}   # {user_id(str): {"until": iso|None, "reason", "by", "at"}}
        self._user_cache: dict[int, Optional[discord.User]] = {}
        self._load()
        self._load_bans()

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

    # ---------- TIỆN ÍCH HIỂN THỊ ----------
    @staticmethod
    def _fmt(e: dict) -> str:
        """1 dòng nhật ký dạng text (dùng cho file .txt)."""
        try:
            t = datetime.fromisoformat(e["t"]).astimezone(VN_TZ).strftime("%d/%m/%Y %H:%M")
        except Exception:
            t = "??/??/???? ??:??"
        ch = f" (kênh {e['ch']})" if e.get("ch") else ""
        return f"[{t}] {e['name']} ({e['id']}) • {e['action']}: {e['detail']}{ch}"

    @staticmethod
    def _short_time(e: dict) -> str:
        try:
            return datetime.fromisoformat(e["t"]).astimezone(VN_TZ).strftime("%d/%m %H:%M")
        except Exception:
            return "??/?? ??:??"

    @staticmethod
    def _base(action: str) -> str:
        return (action or "").split(" ")[0].lower()

    @staticmethod
    def _failed(action: str) -> bool:
        return "THẤT BẠI" in (action or "")

    async def _get_user(self, uid: int) -> Optional[discord.User]:
        """Lấy user (để lấy ảnh đại diện). Có cache để không gọi API lặp lại."""
        u = self.bot.get_user(uid)
        if u:
            return u
        if uid in self._user_cache:
            return self._user_cache[uid]
        try:
            u = await self.bot.fetch_user(uid)
        except discord.HTTPException:
            u = None
        self._user_cache[uid] = u
        return u

    def _stats_text(self, rows: list[dict]) -> str:
        cnt = Counter(self._base(e["action"]) for e in rows if not self._failed(e["action"]))
        fails = sum(1 for e in rows if self._failed(e["action"]))
        parts = [f"{ACTION_ICONS.get(a, '🔹')} `{a}` ×{n}" for a, n in cnt.most_common(6)]
        if fails:
            parts.append(f"❌ thất bại ×{fails}")
        return " • ".join(parts) or "—"

    # ---------- BAN: LƯU / ĐỌC ----------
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
        """Dùng cho các tính năng không đi qua lệnh (hey bot béo, nút bấm...). Admin không bao giờ bị cấm."""
        if user_id in getattr(self.bot, "admin_ids", ()):
            return False
        return self.get_ban(user_id) is not None

    @staticmethod
    def _until_text(entry: dict) -> str:
        if not entry.get("until"):
            return "**vĩnh viễn**"
        dt = datetime.fromisoformat(entry["until"])
        return f"đến {discord.utils.format_dt(dt, 'f')} ({discord.utils.format_dt(dt, 'R')})"

    def _ban_msg(self, entry: dict) -> str:
        return (f"🚫 Bạn đang bị cấm dùng bot ({self._until_text(entry)}).\n"
                f"📝 Lý do: {entry.get('reason', 'Không có lý do')}")

    def ban_text(self, user_id: int) -> Optional[str]:
        """Câu thông báo bị cấm (None nếu không bị cấm). Cho cog khác dùng."""
        entry = self.get_ban(user_id)
        return self._ban_msg(entry) if entry else None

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
            await ctx.send(f"{ctx.author.mention} {self._ban_msg(error.entry)}",
                           allowed_mentions=discord.AllowedMentions(users=[ctx.author]))

    # ---------- !log ----------
    async def _log_embed(self, rows: list[dict], page: int, per_page: int, who_id: Optional[int], stats: str) -> discord.Embed:
        """Dựng 1 trang nhật ký. rows: mới nhất -> cũ nhất."""
        total_pages = max(1, math.ceil(len(rows) / per_page))
        chunk = rows[page * per_page:(page + 1) * per_page]

        lines = []
        for e in chunk:
            failed = self._failed(e["action"])
            icon = "❌" if failed else ACTION_ICONS.get(self._base(e["action"]), "🔹")
            action = discord.utils.escape_markdown(e["action"])
            detail = discord.utils.escape_markdown(e.get("detail") or "")[:140] or "—"
            ch = f" • <#{e['ch']}>" if e.get("ch") else ""
            lines.append(f"{icon} `{self._short_time(e)}` <@{e['id']}> • **{action}**{ch}\n╰ {detail}")

        top = chunk[0]
        color = 0x992D22 if self._failed(top["action"]) else ACTION_COLORS.get(self._base(top["action"]), 0x95A5A6)
        embed = discord.Embed(
            title="📜 NHẬT KÝ HOẠT ĐỘNG ADMIN",
            description="\n\n".join(lines)[:4000],
            color=color,
            timestamp=datetime.now(timezone.utc),
        )

        # Ảnh: avatar bot ở tiêu đề nhỏ + avatar của admin thực hiện hoạt động mới nhất trên trang làm ảnh to bên phải
        bot_icon = self.bot.user.display_avatar.url if self.bot.user else None
        if who_id:
            u = await self._get_user(who_id)
            who = f"Admin: {u.display_name if u else top['name']}"
        else:
            who = "Tất cả admin"
        embed.set_author(name=f"{who} • {len(rows)} hoạt động", icon_url=bot_icon)

        actor = await self._get_user(top["id"])
        if actor:
            embed.set_thumbnail(url=actor.display_avatar.url)

        oldest, newest = self._short_time(rows[-1]), self._short_time(rows[0])
        embed.add_field(name=f"📊 Thống kê ({oldest} → {newest})", value=stats[:1024], inline=False)
        embed.set_footer(text=f"Trang {page + 1}/{total_pages} • dùng nút bên dưới để lật trang")
        return embed

    @commands.command(name="log", help="Xem nhật ký hoạt động của admin (có ảnh + lật trang)")
    @admin_only()
    async def log_cmd(self, ctx, *args: str):
        target_id = None
        limit = LOG_DEFAULT
        for a in args:
            if a.isdigit() and len(a) <= 3:
                limit = int(a)
            else:
                m = re.search(r"\d{15,20}", a)
                if m:
                    target_id = int(m.group())
        limit = max(1, min(limit, LOG_MAX_VIEW))

        rows = [e for e in self.logs if target_id is None or e["id"] == target_id]
        rows = rows[-limit:]
        rows.reverse()   # mới nhất lên đầu
        if not rows:
            return await ctx.send("📭 Chưa có hoạt động nào được ghi lại.")

        stats = self._stats_text(rows)
        total_pages = math.ceil(len(rows) / LOG_PER_PAGE)

        async def render(page: int) -> discord.Embed:
            return await self._log_embed(rows, page, LOG_PER_PAGE, target_id, stats)

        export_text = lambda: "\n".join(self._fmt(e) for e in rows)
        view = PagedView(ctx.author.id, total_pages, render, export=("admin_log.txt", export_text))
        await view.start(ctx)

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

        embed = discord.Embed(title="🔨 ĐÃ CẤM DÙNG BOT", color=0xE74C3C, timestamp=now)
        embed.set_thumbnail(url=target.display_avatar.url)
        embed.add_field(name="Người bị cấm", value=f"{target.mention} (`{target.id}`)", inline=False)
        embed.add_field(name="Thời gian", value=dur_text if not until else f"{dur_text} — hết hạn {discord.utils.format_dt(until, 'R')}", inline=False)
        embed.add_field(name="Lý do", value=reason[:1000], inline=False)
        embed.set_footer(text=f"Thực hiện bởi {ctx.author.name} • Người này vẫn ở trong server, chỉ không dùng được bot",
                         icon_url=ctx.author.display_avatar.url)
        await ctx.send(embed=embed, allowed_mentions=discord.AllowedMentions.none())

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

        embed = discord.Embed(title="🕊️ ĐÃ GỠ CẤM", color=0x2ECC71, timestamp=datetime.now(timezone.utc))
        embed.set_thumbnail(url=target.display_avatar.url)
        embed.description = f"{target.mention} (`{target.id}`) đã dùng bot lại được rồi."
        embed.add_field(name="Lý do", value=reason[:1000], inline=False)
        embed.set_footer(text=f"Thực hiện bởi {ctx.author.name}", icon_url=ctx.author.display_avatar.url)
        await ctx.send(embed=embed, allowed_mentions=discord.AllowedMentions.none())

    # ---------- !banlist ----------
    @commands.command(name="banlist", aliases=["dsban"], help="Xem danh sách người bị cấm dùng bot")
    @admin_only()
    async def banlist_cmd(self, ctx):
        active = [(uid, e) for uid, e in list(self.bans.items()) if self.get_ban(int(uid))]
        if not active:
            return await ctx.send("📭 Hiện không có ai bị cấm dùng bot.")
        active.sort(key=lambda x: x[1].get("at", ""), reverse=True)   # mới ban lên đầu
        total_pages = math.ceil(len(active) / BAN_PER_PAGE)

        async def render(page: int) -> discord.Embed:
            chunk = active[page * BAN_PER_PAGE:(page + 1) * BAN_PER_PAGE]
            lines = []
            for uid, e in chunk:
                reason = discord.utils.escape_markdown(e.get("reason", "—"))[:100]
                by = f" • 👮 <@{e['by']}>" if e.get("by") else ""
                lines.append(f"🚫 <@{uid}> (`{uid}`)\n╰ ⏳ {self._until_text(e)}{by}\n╰ 📝 {reason}")
            embed = discord.Embed(title=f"🚫 DANH SÁCH CẤM DÙNG BOT ({len(active)})",
                                  description="\n\n".join(lines)[:4000], color=0xE67E22,
                                  timestamp=datetime.now(timezone.utc))
            u = await self._get_user(int(chunk[0][0]))
            if u:
                embed.set_thumbnail(url=u.display_avatar.url)
            embed.set_footer(text=f"Trang {page + 1}/{total_pages} • !unban @người|ID để gỡ cấm")
            return embed

        export_text = lambda: "\n".join(
            f"{uid} ({e.get('name', '?')}) • {'vĩnh viễn' if not e.get('until') else 'đến ' + e['until']} • {e.get('reason', '')}"
            for uid, e in active)
        view = PagedView(ctx.author.id, total_pages, render, export=("banlist.txt", export_text))
        await view.start(ctx)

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

        embed = discord.Embed(title="📚 TỔNG HỢP LỆNH", color=0x3498DB,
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
