"""
mine_game.py — Đào Vàng / Dò Mìn (extension mới)

Lệnh:  !daovang <cược> [số_mìn]   (alias: !mine, !mines, !daomo)
       !soimo [@người_chơi]       (Admin: gửi sơ đồ mỏ vào DM)
Luật:  Lưới 4x5 = 20 ô, ẩn sẵn vài quả mìn. Mỗi ô an toàn đào được làm hệ số thưởng
       tăng lên (công bằng theo xác suất, nhà cái giữ 5%). Có thể bấm [Rút tiền] bất cứ lúc nào.
       Trúng mìn là mất cược. Đào hết ô an toàn = Thắng lớn tự động.
Tiền được trừ ngay lúc bắt đầu và hoàn trả khi kết thúc.
"""
import random

import discord
from discord.ext import commands
from discord.ui import View, Button

ROWS, COLS = 4, 5
TILES = ROWS * COLS
MIN_BET, MAX_BET = 10_000, 1_000_000
MIN_MINES, MAX_MINES, DEFAULT_MINES = 2, 10, 4
HOUSE_EDGE = 0.95
MAX_MULT = 100.0


def multiplier(safe_opened, mines):
    """Hệ số thưởng sau khi đã đào `safe_opened` ô an toàn."""
    m = HOUSE_EDGE
    for i in range(safe_opened):
        m *= (TILES - i) / (TILES - mines - i)
    return min(m, MAX_MULT)


def parse_bet(text, money):
    from xidach_game import parse_bet as _p  # dùng chung bộ đọc "50k / 1m / all"
    return _p(text, money)


class Tile(Button):
    def __init__(self, idx):
        super().__init__(style=discord.ButtonStyle.secondary, label="?", row=idx // COLS)
        self.idx = idx

    async def callback(self, interaction: discord.Interaction):
        await self.view.reveal(interaction, self)


class MineView(View):
    def __init__(self, cog, ctx, profile, bet, mines):
        super().__init__(timeout=120)
        self.cog = cog
        self.bot = cog.bot
        self.user = ctx.author
        self.profile = profile
        self.bet = bet
        self.mines = mines
        self.mine_set = set(random.sample(range(TILES), mines))
        self.revealed = set()
        self.done = False
        self.message = None

        self.tiles = []
        for i in range(TILES):
            t = Tile(i)
            self.tiles.append(t)
            self.add_item(t)
        self.cash = Button(label="Rút tiền", style=discord.ButtonStyle.success, emoji="💰", row=4, disabled=True)
        self.cash.callback = self.cash_out
        self.add_item(self.cash)

    # ---------- hiển thị ----------
    def render_cheat_map(self) -> str:
        """Dựng sơ đồ 4x5 cho Admin: 💣 = mìn, 💎 = đã đào, · = ô an toàn chưa đào."""
        rows = []
        for r in range(ROWS):
            line = []
            for c in range(COLS):
                idx = r * COLS + c
                if idx in self.mine_set:
                    line.append("💣")
                elif idx in self.revealed:
                    line.append("💎")
                else:
                    line.append("·")
            rows.append(" ".join(line))
        return "\n".join(rows)

    def embed(self, state="play", payout=0, boom=False):
        k = len(self.revealed)
        cur = multiplier(k, self.mines) if k else 1.0
        head = (f"💰 Cược: **{self.bet:,}** • 💣 Mìn: **{self.mines}/{TILES}** • 💎 Đã đào: **{k}/{TILES - self.mines}**\n")
        if state == "play":
            safe_left = TILES - self.mines - k
            p_safe = safe_left / (TILES - k) * 100
            body = (f"📈 Hệ số hiện tại: **x{cur:.2f}** → rút ngay được **{int(self.bet * cur):,} Vàng**\n"
                    f"🎯 Ô tiếp theo an toàn: **{p_safe:.0f}%** • nếu trúng: **x{multiplier(k + 1, self.mines):.2f}**")
            return discord.Embed(title="⛏️ ĐÀO VÀNG", description=head + body, color=0xf1c40f)
        if boom:
            return discord.Embed(title="💥 TRÚNG MÌN!", color=0xe74c3c,
                                 description=head + f"Bạn mất **{self.bet:,} Vàng**.\n💰 Số dư: **{self.profile['money']:,} Vàng**")
        label = {"CASH": "🏆 RÚT TIỀN THÀNH CÔNG!", "CLEAR": "👑 ĐÀO SẠCH MỎ VÀNG!", "TIMEOUT": "⌛ HẾT GIỜ — TỰ ĐỘNG RÚT"}[state]
        net = payout - self.bet
        sign = "+" if net >= 0 else ""
        return discord.Embed(title=label, color=0x2ecc71,
                             description=head + f"Nhận về **{payout:,} Vàng** (lời {sign}{net:,}) — hệ số **x{(payout / self.bet):.2f}**\n"
                                                f"💰 Số dư: **{self.profile['money']:,} Vàng**")

    async def interaction_check(self, interaction):
        if interaction.user.id != self.user.id:
            await interaction.response.send_message("❌ Đây không phải mỏ của bạn! Gõ `!daovang <cược>` để mở mỏ riêng.", ephemeral=True)
            return False
        return True

    # ---------- hành động ----------
    async def reveal(self, interaction, tile):
        if self.done:
            return await interaction.response.defer()
        idx = tile.idx
        if idx in self.mine_set:
            return await self.end(interaction, "BOOM", boom_idx=idx)
        self.revealed.add(idx)
        tile.style = discord.ButtonStyle.success
        tile.label = None
        tile.emoji = "💎"
        tile.disabled = True
        if len(self.revealed) >= TILES - self.mines:
            return await self.end(interaction, "CLEAR")
        k = len(self.revealed)
        self.cash.disabled = False
        self.cash.label = f"Rút tiền  x{multiplier(k, self.mines):.2f}  ({int(self.bet * multiplier(k, self.mines)):,})"
        await interaction.response.edit_message(embed=self.embed(), view=self)

    async def cash_out(self, interaction: discord.Interaction):
        if self.done:
            return await interaction.response.defer()
        await self.end(interaction, "CASH")

    async def end(self, interaction, reason, boom_idx=None):
        self.done = True
        self.stop()
        self.cog.busy.discard(self.user.id)
        self.cog.active_views.pop(self.user.id, None)

        k = len(self.revealed)
        if reason == "BOOM":
            payout = 0
        elif k > 0:
            payout = int(self.bet * multiplier(k, self.mines))
        else:
            payout = self.bet  # chưa đào ô nào mà hết giờ → hoàn cược

        p = self.profile
        p["money"] += payout
        p["mine_games"] = p.get("mine_games", 0) + 1
        net = payout - self.bet
        if net > 0:
            p["mine_wins"] = p.get("mine_wins", 0) + 1
            p["mine_best"] = max(p.get("mine_best", 0), net)
        p["mine_profit"] = p.get("mine_profit", 0) + net
        self.bot.save_local()

        # lật toàn bộ bản đồ
        for t in self.tiles:
            t.disabled = True
            if t.idx in self.mine_set:
                t.label = None
                if t.idx == boom_idx:
                    t.emoji, t.style = "💥", discord.ButtonStyle.danger
                else:
                    t.emoji, t.style = "💣", discord.ButtonStyle.secondary
            elif t.idx not in self.revealed:
                t.label, t.emoji = "·", None
        self.cash.disabled = True
        self.cash.label = "Kết thúc"

        embed = self.embed("BOOM" if reason == "BOOM" else reason, payout, boom=(reason == "BOOM"))
        try:
            if interaction is not None:
                await interaction.response.edit_message(embed=embed, view=self)
            elif self.message:
                await self.message.edit(embed=embed, view=self)
        except discord.HTTPException as e:
            print(f"⚠️ Lỗi cập nhật Đào Vàng: {e}")

    async def on_timeout(self):
        if not self.done:
            await self.end(None, "TIMEOUT")


class MineCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.busy = set()
        self.active_views = {}

    @commands.command(name="daovang", aliases=["mine", "mines", "daomo"])
    @commands.cooldown(1, 4, commands.BucketType.user)
    async def daovang(self, ctx, bet: str = None, mines: int = DEFAULT_MINES):
        u = self.bot.get_profile(ctx.author.id)
        u["name"] = ctx.author.name

        if bet is None or bet.lower() in ("luat", "help", "huongdan"):
            demo = " • ".join(f"{m} mìn: x{multiplier(1, m):.2f}" for m in (2, 4, 7, 10))
            e = discord.Embed(title="⛏️ ĐÀO VÀNG — DÒ MÌN", color=0xf1c40f, description=(
                f"Gõ `!daovang <cược> [số_mìn]` — ví dụ `!daovang 50k 5`\n"
                f"Cược **{MIN_BET:,} – {MAX_BET:,}** Vàng • Số mìn **{MIN_MINES}–{MAX_MINES}** (mặc định {DEFAULT_MINES}) • Số dư: **{u['money']:,}**\n\n"
                f"• Lưới **{ROWS}x{COLS}** = {TILES} ô. Mỗi ô 💎 an toàn làm hệ số thưởng tăng.\n"
                "• Bấm **💰 Rút tiền** bất cứ lúc nào để chốt lời. Trúng 💣 là mất cược.\n"
                "• Càng nhiều mìn, hệ số tăng càng nhanh nhưng càng dễ nổ.\n"
                f"• Hệ số sau ô đầu tiên: {demo}\n"
                f"• Thống kê của bạn: **{u.get('mine_wins', 0)}/{u.get('mine_games', 0)}** ván thắng • lời lớn nhất **{u.get('mine_best', 0):,}**"))
            return await ctx.send(embed=e)

        if ctx.author.id in self.busy:
            return await ctx.send("⚠️ Bạn đang có một mỏ chưa đào xong!")
        amount = parse_bet(bet, u["money"])
        if amount is None or amount <= 0:
            return await ctx.send("❌ Số tiền cược không hợp lệ. Ví dụ: `!daovang 50k 5`")
        if bet.lower() in ("all", "allin", "tatca", "het"):
            amount = min(amount, MAX_BET)
        if amount < MIN_BET:
            return await ctx.send(f"❌ Cược tối thiểu là **{MIN_BET:,} Vàng**.")
        if amount > MAX_BET:
            return await ctx.send(f"❌ Cược tối đa là **{MAX_BET:,} Vàng**.")
        if not (MIN_MINES <= mines <= MAX_MINES):
            return await ctx.send(f"❌ Số mìn phải từ **{MIN_MINES}** đến **{MAX_MINES}**.")
        if amount > u["money"]:
            return await ctx.send(f"❌ Bạn chỉ có **{u['money']:,} Vàng**. Thử `!diemdanh` để nhận vàng mỗi ngày!")

        u["money"] -= amount
        self.bot.save_local()
        self.busy.add(ctx.author.id)
        view = MineView(self, ctx, u, amount, mines)
        self.active_views[ctx.author.id] = view
        try:
            view.message = await ctx.send(embed=view.embed(), view=view)
        except Exception as e:
            self.busy.discard(ctx.author.id)
            self.active_views.pop(ctx.author.id, None)
            u["money"] += amount
            self.bot.save_local()
            print(f"⚠️ Lỗi Đào Vàng: {e}")
            await ctx.send("⚠️ Có lỗi khi mở mỏ, đã hoàn lại tiền cược.")

    @commands.command(name="soimo", aliases=["cheatmine", "peekmine"])
    async def soimo(self, ctx, member: discord.Member = None):
        """Admin: gửi sơ đồ mỏ đang mở của bản thân hoặc người chơi khác vào DM."""
        if int(ctx.author.id) not in self.bot.admin_ids:
            return

        target = member or ctx.author
        active_view = self.active_views.get(target.id)
        if not active_view or active_view.done:
            return await ctx.send(f"⚠️ **{target.display_name}** hiện không có ván Đào Vàng nào đang mở.", delete_after=5)

        try:
            embed = discord.Embed(
                title=f"🕵️ SƠ ĐỒ MỎ — {target.display_name}",
                description=(
                    f"💰 Cược: **{active_view.bet:,} Vàng** • 💣 Mìn: **{active_view.mines}/{TILES}**\n"
                    f"💎 Đã mở: **{len(active_view.revealed)}/{TILES - active_view.mines}** ô an toàn\n\n"
                    f"{active_view.render_cheat_map()}"
                ),
                color=0x9b59b6
            )
            embed.set_footer(text="💣 = Mìn | 💎 = Đã đào | · = An toàn chưa mở")
            await ctx.author.send(embed=embed)
            await ctx.send("✅ Đã gửi sơ đồ mỏ vào tin nhắn riêng của bạn.", delete_after=4)
        except discord.Forbidden:
            await ctx.send("❌ Không gửi được DM — hãy bật nhận tin nhắn từ thành viên cùng server.", delete_after=5)


async def setup(bot):
    await bot.add_cog(MineCog(bot))
```[cite: 1, 2]

Lưu ý khi dùng: để không ai phát hiện trên kênh chung, sau khi gõ `!soimo` bạn có thể xóa thủ công tin nhắn lệnh `!soimo` của mình (hoặc nếu muốn bot tự xóa luôn lệnh `!soimo` khi gọi, mình có thể thêm `await ctx.message.delete()`).
