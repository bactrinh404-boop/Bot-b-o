"""
admin_tools.py — Công cụ quản trị: !log, !ban, !unban, !tonghoplenh

  !log [@admin|ID] [số dòng]   — Xem nhật ký hoạt động của admin (chỉ admin). Từ 21 dòng trở lên sẽ gửi dạng file .txt
  !ban @người|ID [lý do]       — Ban thành viên khỏi server (chỉ admin)
  !unban ID [lý do]            — Gỡ ban (chỉ admin)
  !tonghoplenh                 — Tổng hợp toàn bộ lệnh + gửi kèm file tong_hop_lenh.txt (alias: !lenh, !allcmd)
"""
import io
import json
import os
import re
from datetime import datetime, timedelta, timezone
from typing import Optional

import discord
from discord.ext import commands

VN_TZ = timezone(timedelta(hours=7))
LOG_FILE = "admin_log.jsonl"
MAX_LOG = 3000

# Các lệnh admin có sẵn trong main.py -> tự động ghi log khi admin dùng
AUTO_LOG = {"thongbao", "congvang", "kiemtra", "xuatfile", "datlai", "log"}
# Toàn bộ lệnh dành cho admin (để ẩn khỏi !tonghoplenh với người thường)
ADMIN_COMMANDS = AUTO_LOG | {"ban", "unban"}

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
    "log": "Xem nhật ký hoạt động admin",
    "ban": "Ban thành viên khỏi server",
    "unban": "Gỡ ban thành viên",
    "tonghoplenh": "Tổng hợp tất cả lệnh (kèm file .txt)",
}

COG_TITLES = {
    "ProfileCog": "👤 Hồ sơ & Điểm danh",
    "ChessMeme": "🐧 Chat Bot Béo",
    "AdminTools": "🛠️ Tiện ích",
}
GENERAL = "🎮 Lệnh chung & Minigame"
ADMIN_GROUP = "🔒 Quản trị (Admin)"


def admin_only():
    async def predicate(ctx):
        return ctx.author.id in ctx.bot.admin_ids
    return commands.check(predicate)


class AdminTools(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.logs: list[dict] = []
        self._load()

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
    @commands.command(name="ban", help="Ban thành viên khỏi server")
    @commands.guild_only()
    @admin_only()
    async def ban_cmd(self, ctx, target: discord.User, *, reason: str = "Không có lý do"):
        async def fail(msg):
            self.add_log(ctx.author, "ban (THẤT BẠI)", f"{target} ({target.id}): {msg}", ctx.channel.id)
            await ctx.send(f"❌ {msg}")

        if target.id == ctx.author.id:
            return await fail("Bạn không thể tự ban chính mình.")
        if target.id == self.bot.user.id:
            return await fail("Không thể ban bot.")
        if target.id in self.bot.admin_ids:
            return await fail("Không thể ban một admin của bot.")

        try:
            member = ctx.guild.get_member(target.id) or await ctx.guild.fetch_member(target.id)
        except discord.NotFound:
            member = None
        except discord.HTTPException:
            member = None
        if member and member.top_role >= ctx.guild.me.top_role:
            return await fail("Vai trò của người đó cao hơn hoặc bằng bot, bot không ban được.")

        try:
            await ctx.guild.ban(target, reason=f"[{ctx.author}] {reason}"[:500], delete_message_seconds=0)
        except discord.Forbidden:
            return await fail("Bot thiếu quyền **Ban Members** hoặc vai trò thấp hơn mục tiêu.")
        except discord.HTTPException as e:
            return await fail(f"Discord báo lỗi: {e}")

        self.add_log(ctx.author, "ban", f"{target} ({target.id}) • Lý do: {reason}", ctx.channel.id)
        embed = discord.Embed(title="🔨 ĐÃ BAN THÀNH VIÊN", color=0xe74c3c)
        embed.add_field(name="Người bị ban", value=f"{target} (`{target.id}`)", inline=False)
        embed.add_field(name="Lý do", value=reason[:1000], inline=False)
        embed.set_footer(text=f"Thực hiện bởi {ctx.author.name}")
        await ctx.send(embed=embed)

    # ---------- !unban ----------
    @commands.command(name="unban", help="Gỡ ban thành viên (dùng ID)")
    @commands.guild_only()
    @admin_only()
    async def unban_cmd(self, ctx, target: discord.User, *, reason: str = "Không có lý do"):
        try:
            await ctx.guild.unban(target, reason=f"[{ctx.author}] {reason}"[:500])
        except discord.NotFound:
            self.add_log(ctx.author, "unban (THẤT BẠI)", f"{target} ({target.id}): không nằm trong danh sách ban", ctx.channel.id)
            return await ctx.send("❌ Người này không nằm trong danh sách ban.")
        except discord.Forbidden:
            return await ctx.send("❌ Bot thiếu quyền **Ban Members**.")
        except discord.HTTPException as e:
            return await ctx.send(f"❌ Discord báo lỗi: {e}")
        self.add_log(ctx.author, "unban", f"{target} ({target.id}) • Lý do: {reason}", ctx.channel.id)
        await ctx.send(f"✅ Đã gỡ ban **{target}** (`{target.id}`).")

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
