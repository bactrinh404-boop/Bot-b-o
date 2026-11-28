"""
profile_cog.py — Hồ sơ, Bảng xếp hạng, Điểm danh (extension mới, thay cho !hoso và !bangxephang cũ trong main.py)

Lệnh:
  !hoso [@người]     — Thẻ hồ sơ dạng ảnh (avatar, quân hàm, vàng, thống kê 3 game, công nghệ)
  !bangxephang       — Bảng xếp hạng dạng ảnh, đổi mục xếp hạng bằng menu (alias: !top, !bxh)
  !diemdanh          — Nhận vàng mỗi ngày, chuỗi 7 ngày càng cao (alias: !daily, !dd)
  !chuyentien @người <số vàng> — Chuyển vàng cho người chơi khác (alias: !give, !chuyenvang). Hỗ trợ 50k, 1.5m, 2tr...
"""
import asyncio
import re
from datetime import datetime, timedelta, timezone, date

import discord
from discord.ext import commands
from discord.ui import View, Select

from game_images import HAS_PIL, profile_card, leaderboard_image, to_file
from ww1_data import TITLES

VN_TZ = timezone(timedelta(hours=7))
DAILY_BASE = 50_000
DAILY_STEP = 15_000
DAILY_WEEK_BONUS = 200_000


def rank_title(wins):
    title = TITLES[0][1]
    for w, t in TITLES:
        if wins >= w:
            title = t
    return title


# ==========================================
# BẢNG XẾP HẠNG
# ==========================================
LB_MODES = {
    "money": ("BẢNG XẾP HẠNG TÀI SẢN", "Top 10 người giàu nhất server"),
    "ww1": ("CHIẾN CÔNG ĐẠI CHIẾN THẾ GIỚI I", "Xếp theo số trận thắng"),
    "heist": ("SIÊU TRỘM NGÂN HÀNG", "Xếp theo tổng vàng đã cướp"),
    "xidach": ("CAO THỦ XÌ DÁCH", "Xếp theo lợi nhuận tích lũy"),
    "mine": ("THỢ MỎ HUYỀN THOẠI", "Xếp theo lợi nhuận Đào Vàng"),
    "casino": ("CON BẠC MAY MẮN", "Lợi nhuận Tài Xỉu + Quay Hũ + Đoán Số"),
    "jjk": ("CHÚ THUẬT HỒI CHIẾN", "Xếp theo điểm xếp hạng"),
}


def build_rows(data, mode):
    def val(u):
        if mode == "money":
            return u.get("money", 0)
        if mode == "ww1":
            return u.get("ww1_wins", 0)
        if mode == "heist":
            return u.get("heist_loot", 0)
        if mode == "xidach":
            return u.get("xidach_profit", 0)
        if mode == "casino":
            return u.get("casino_profit", 0)
        if mode == "jjk":
            return (u.get("jjk") or {}).get("points", 0)
        return u.get("mine_profit", 0)

    ranked = sorted(data.values(), key=lambda u: (val(u), u.get("money", 0)), reverse=True)
    ranked = [u for u in ranked if val(u) > 0][:10]
    top = max([val(u) for u in ranked] or [1])
    rows = []
    for u in ranked:
        v = val(u)
        if mode == "money":
            sub = f"WWI {u.get('ww1_wins', 0)} thắng | Cướp {u.get('heist_wins', 0)} vụ"
            vs = f"{v:,}"
        elif mode == "ww1":
            g = u.get("ww1_games", 0)
            sub = f"{g} trận • tỉ lệ thắng {int(v / g * 100) if g else 0}%"
            vs = f"{v} thắng"
        elif mode == "heist":
            sub = f"{u.get('heist_wins', 0)}/{u.get('heist_games', 0)} vụ thành công"
            vs = f"{v:,}"
        elif mode == "xidach":
            sub = f"{u.get('xidach_wins', 0)}/{u.get('xidach_games', 0)} ván thắng"
            vs = f"+{v:,}"
        elif mode == "jjk":
            j = u.get("jjk") or {}
            sub = f"{j.get('wins', 0)}/{j.get('games', 0)} trận thắng • Boss {j.get('boss_wins', 0)}"
            vs = f"{v} điểm"
        elif mode == "casino":
            g = sum(u.get(f"{k}_games", 0) for k in ("taixiu", "slot", "doanso"))
            w = sum(u.get(f"{k}_wins", 0) for k in ("taixiu", "slot", "doanso"))
            sub = f"{w}/{g} ván thắng • Tài Xỉu • Quay Hũ • Đoán Số"
            vs = f"+{v:,}"
        else:
            sub = f"{u.get('mine_wins', 0)}/{u.get('mine_games', 0)} ván • lời lớn nhất {u.get('mine_best', 0):,}"
            vs = f"+{v:,}"
        rows.append((u.get("name", "Người chơi"), vs, v / top if top else 0, sub))
    return rows


class LeaderboardSelect(Select):
    def __init__(self, cog):
        self.cog = cog
        opts = [
            discord.SelectOption(label="Tài sản (Vàng)", value="money", emoji="💰"),
            discord.SelectOption(label="Chiến công Thế chiến I", value="ww1", emoji="🎖️"),
            discord.SelectOption(label="Siêu trộm Ngân hàng", value="heist", emoji="🏦"),
            discord.SelectOption(label="Cao thủ Xì Dách", value="xidach", emoji="🃏"),
            discord.SelectOption(label="Thợ mỏ Đào Vàng", value="mine", emoji="⛏️"),
            discord.SelectOption(label="Con bạc Tài Xỉu/Quay Hũ/Đoán Số", value="casino", emoji="🎰"),
            discord.SelectOption(label="Chú Thuật Hồi Chiến", value="jjk", emoji="🌌"),
        ]
        super().__init__(placeholder="📊 Chọn mục xếp hạng...", options=opts)

    async def callback(self, interaction: discord.Interaction):
        await interaction.response.defer()
        embed, file = await self.cog.leaderboard_payload(self.values[0])
        kwargs = {"embed": embed, "view": self.view}
        if file:
            kwargs["attachments"] = [file]
        await interaction.edit_original_response(**kwargs)


class LeaderboardView(View):
    def __init__(self, cog):
        super().__init__(timeout=90)
        self.message = None
        self.add_item(LeaderboardSelect(cog))

    async def on_timeout(self):
        if self.message:
            try:
                await self.message.edit(view=None)
            except discord.HTTPException:
                pass


# ==========================================
# CHUYỂN VÀNG
# ==========================================
_AMOUNT_RE = re.compile(r"^(\d+(?:[.,]\d+)?)(k|m|tr|b|ty|tỷ)?$")
_AMOUNT_MULT = {"k": 1_000, "m": 1_000_000, "tr": 1_000_000, "b": 1_000_000_000, "ty": 1_000_000_000, "tỷ": 1_000_000_000}


def parse_amount(text):
    """'50k' -> 50000, '1.5m' -> 1500000, '2tr' -> 2000000, '100,000' -> 100000. Sai định dạng -> None."""
    t = str(text).strip().lower().replace(" ", "").replace("_", "")
    m = _AMOUNT_RE.match(t)
    if m:
        num, suf = m.groups()
        if suf:
            return int(round(float(num.replace(",", ".")) * _AMOUNT_MULT[suf]))
    # không có hậu tố: dấu . , chỉ là dấu phân cách hàng nghìn
    plain = t.replace(",", "").replace(".", "")
    return int(plain) if plain.isdigit() else None


class ProfileCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    async def leaderboard_payload(self, mode):
        title, sub = LB_MODES[mode]
        rows = build_rows(self.bot.db, mode)
        embed = discord.Embed(title=f"🏆 {title}", color=0xffd700)
        file = None
        if HAS_PIL:
            try:
                img = await asyncio.to_thread(leaderboard_image, title, sub, rows)
                file = to_file(img, "bang_xep_hang.png")
                embed.set_image(url="attachment://bang_xep_hang.png")
            except Exception as e:
                print(f"⚠️ Lỗi vẽ BXH: {e}")
        if file is None:
            medals = ["🥇", "🥈", "🥉"]
            embed.description = "\n".join(
                f"{medals[i] if i < 3 else f'#{i + 1}'} **{n}** — `{v}` • {s}" for i, (n, v, _, s) in enumerate(rows)
            ) or "Chưa có dữ liệu."
        return embed, file

    # ---------- !hoso ----------
    @commands.command(name="hoso", aliases=["menu", "thongtin", "canhan", "profile"])
    async def hoso(self, ctx, member: discord.Member = None):
        target = member or ctx.author
        u = self.bot.get_profile(target.id)
        u["name"] = target.name
        t = u["tech"]
        wins, games = u["ww1_wins"], u["ww1_games"]

        if HAS_PIL:
            try:
                try:
                    avatar = await target.display_avatar.replace(size=128, static_format="png").read()
                except Exception:
                    avatar = None
                img = await asyncio.to_thread(
                    profile_card, target.display_name, avatar, rank_title(wins), u["money"],
                    wins, games, u.get("heist_wins", 0), u.get("heist_games", 0), u.get("heist_loot", 0),
                    t, u.get("daily_streak", 0), u.get("xidach_wins", 0), u.get("xidach_games", 0),
                )
                embed = discord.Embed(color=0x2ecc71)
                embed.set_image(url="attachment://ho_so.png")
                embed.set_footer(text="!daovang • !xidach • !cuopnganhang • !daichien • !diemdanh")
                return await ctx.send(embed=embed, file=to_file(img, "ho_so.png"))
            except Exception as e:
                print(f"⚠️ Lỗi vẽ hồ sơ: {e}")

        rate = int(wins / games * 100) if games else 0
        embed = discord.Embed(title="🎖️ HỒ SƠ NGƯỜI CHƠI", description=f"Thành viên: **{target.name}**", color=0x2ecc71)
        embed.set_thumbnail(url=target.display_avatar.url)
        embed.add_field(name="👑 Quân hàm", value=rank_title(wins))
        embed.add_field(name="💰 Ví vàng", value=f"{u['money']:,}")
        embed.add_field(name="⚔️ WWI", value=f"{wins}/{games} ({rate}%)")
        embed.add_field(name="🏦 Cướp NH", value=f"{u.get('heist_wins', 0)}/{u.get('heist_games', 0)}")
        embed.add_field(name="🃏 Xì Dách", value=f"{u.get('xidach_wins', 0)}/{u.get('xidach_games', 0)}")
        embed.add_field(name="🔧 Công nghệ", value=(f"💣 {t['phaobinh']} | 🚜 {t['thietgiap']} | 🏥 {t['quany']} | 🎖️ {t['haucan']}"), inline=False)
        await ctx.send(embed=embed)

    # ---------- !bangxephang ----------
    @commands.command(name="bangxephang", aliases=["top", "bxh"])
    async def bangxephang(self, ctx):
        embed, file = await self.leaderboard_payload("money")
        view = LeaderboardView(self)
        view.message = await ctx.send(embed=embed, file=file, view=view) if file else await ctx.send(embed=embed, view=view)

    # ---------- !diemdanh ----------
    @commands.command(name="diemdanh", aliases=["daily", "dd"])
    async def diemdanh(self, ctx):
        u = self.bot.get_profile(ctx.author.id)
        u["name"] = ctx.author.name
        today = datetime.now(VN_TZ).date()
        last = u.get("last_daily")

        if last == today.isoformat():
            midnight = datetime.combine(today + timedelta(days=1), datetime.min.time(), tzinfo=VN_TZ)
            left = midnight - datetime.now(VN_TZ)
            h, m = left.seconds // 3600, left.seconds % 3600 // 60
            return await ctx.send(f"⏳ Bạn đã điểm danh hôm nay rồi! Quay lại sau **{h}h{m:02d}p** (0h giờ Việt Nam).")

        try:
            gap = (today - date.fromisoformat(last)).days if last else None
        except ValueError:
            gap = None
        streak = u.get("daily_streak", 0) + 1 if gap == 1 else 1
        cycle_day = (streak - 1) % 7 + 1
        reward = DAILY_BASE + (cycle_day - 1) * DAILY_STEP + (DAILY_WEEK_BONUS if cycle_day == 7 else 0)

        u["money"] += reward
        u["daily_streak"] = streak
        u["last_daily"] = today.isoformat()
        u["daily_best"] = max(u.get("daily_best", 0), streak)
        self.bot.save_local()

        track = "".join("🟩" if i < cycle_day else "⬜" for i in range(7))
        nxt = DAILY_BASE + cycle_day * DAILY_STEP + (DAILY_WEEK_BONUS if cycle_day + 1 == 7 else 0)
        embed = discord.Embed(title="📅 ĐIỂM DANH THÀNH CÔNG", color=0x2ecc71, description=(
            f"{track}\n"
            f"🔥 Chuỗi: **{streak} ngày** (kỷ lục {u['daily_best']}) • Ngày **{cycle_day}/7**\n"
            f"🎁 Nhận: **+{reward:,} Vàng**" + ("  🎉 *Thưởng trọn tuần!*" if cycle_day == 7 else "") + "\n"
            f"💰 Số dư: **{u['money']:,} Vàng**\n"
            + ("" if cycle_day == 7 else f"➡️ Ngày mai: **+{nxt:,} Vàng**")))
        embed.set_footer(text="Bỏ lỡ 1 ngày là chuỗi quay về 1!")
        await ctx.send(embed=embed)

    # ---------- !chuyentien ----------
    @commands.command(name="chuyentien", aliases=["chuyenvang", "give", "tang"])
    @commands.guild_only()
    async def chuyentien(self, ctx, member: discord.Member = None, amount: str = None):
        """!chuyentien @người 50k — chuyển vàng cho người chơi khác."""
        if member is None or amount is None:
            return await ctx.send("💸 Dùng: `!chuyentien @người <số vàng>` — ví dụ `!chuyentien @An 50k` (hỗ trợ `k`, `m`, `tr`).")
        if member.bot:
            return await ctx.send("🤖 Không thể chuyển vàng cho bot.")
        if member.id == ctx.author.id:
            return await ctx.send("🙃 Bạn không thể tự chuyển vàng cho chính mình.")
        value = parse_amount(amount)
        if value is None or value <= 0:
            return await ctx.send("⚠️ Số vàng không hợp lệ. Ví dụ: `50000`, `50k`, `1.5m`.")

        # khoá theo người gửi để không bị gửi 2 lệnh cùng lúc làm âm/nhân đôi vàng
        locks = self.__dict__.setdefault("_give_locks", {})
        lock = locks.setdefault(ctx.author.id, asyncio.Lock())
        async with lock:
            sender = self.bot.get_profile(ctx.author.id)
            if value > sender["money"]:
                return await ctx.send(f"❌ Bạn chỉ có **{sender['money']:,} Vàng**, không đủ để chuyển **{value:,}**.")
            receiver = self.bot.get_profile(member.id)
            sender["name"] = ctx.author.name
            receiver["name"] = member.name
            sender["money"] -= value
            receiver["money"] += value
            await self.bot.save_system()

        embed = discord.Embed(title="💸 CHUYỂN VÀNG THÀNH CÔNG", color=0xf1c40f, description=(
            f"{ctx.author.mention} ➜ {member.mention}\n"
            f"🪙 Số vàng: **{value:,}**\n"
            f"💰 Số dư của bạn: **{sender['money']:,} Vàng**"))
        await ctx.send(embed=embed, allowed_mentions=discord.AllowedMentions(users=[member]))

    @chuyentien.error
    async def chuyentien_error(self, ctx, error):
        if isinstance(error, (commands.MemberNotFound, commands.BadArgument)):
            return await ctx.send("⚠️ Không tìm thấy người nhận. Hãy @tag đúng người: `!chuyentien @người 50k`.")
        if isinstance(error, commands.NoPrivateMessage):
            return await ctx.send("⚠️ Lệnh này chỉ dùng trong server.")
        raise error


async def setup(bot):
    await bot.add_cog(ProfileCog(bot))
