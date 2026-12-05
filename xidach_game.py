"""
xidach_game.py — Xì Dách đấu Nhà Cái (extension mới)

Lệnh:  !xidach <cược>   (alias: !xd, !bj, !blackjack)
       Cược nhận: 50000 | 50k | 1m | all
Luật rút gọn:
  • Xì Bàng (2 con Át)      → thắng x3
  • Xì Dách (Át + 10/J/Q/K) → thắng x2
  • Ngũ Linh (5 lá ≤ 21)    → thắng x2
  • Còn lại so điểm, > 21 là Quắc. Nhà cái rút đến khi ≥ 17.
  • Nút [Gấp đôi] chỉ dùng được ở lượt đầu: x2 tiền cược, rút đúng 1 lá.
Tiền được trừ ngay khi chia bài và hoàn trả khi kết thúc (chống chơi nhiều bàn cùng lúc).
"""
import asyncio
import random
import re

from game_hub import in_room
import discord
from discord.ext import commands
from discord.ui import View

from game_images import HAS_PIL, ImageDraw, get_font, T, gradient, rounded, to_file

MIN_BET = 10_000
MAX_BET = 15_000_000

SUITS = ["S", "H", "D", "C"]
RANKS = ["A", "2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K"]
SUIT_TXT = {"S": "♠", "H": "♥", "D": "♦", "C": "♣"}
MULT = {4: 3, 3: 2, 2: 2, 1: 1, 0: 1}
CAT_NAME = {4: "Xì Bàng", 3: "Xì Dách", 2: "Ngũ Linh", 1: "", 0: "Quắc"}


# ==========================================
# LOGIC BÀI
# ==========================================
def new_deck():
    deck = [(r, s) for s in SUITS for r in RANKS]
    random.shuffle(deck)
    return deck


def card_val(rank):
    if rank == "A":
        return 11
    if rank in ("J", "Q", "K"):
        return 10
    return int(rank)


def hand_total(cards):
    total = sum(card_val(r) for r, _ in cards)
    aces = sum(1 for r, _ in cards if r == "A")
    while total > 21 and aces:
        total -= 10
        aces -= 1
    return total


def hand_cat(cards):
    """(hạng, điểm): 4=Xì Bàng 3=Xì Dách 2=Ngũ Linh 1=thường 0=Quắc"""
    total = hand_total(cards)
    n = len(cards)
    if n == 2 and all(r == "A" for r, _ in cards):
        return 4, total
    if n == 2 and total == 21:
        return 3, total
    if n == 5 and total <= 21:
        return 2, total
    if total <= 21:
        return 1, total
    return 0, total


def settle(pc, pt, dc, dt):
    """Trả (kết_quả, hệ_số): kết_quả ∈ win / lose / push"""
    if pc == 0 and dc == 0:
        return "lose", 1
    if pc == 0:
        return "lose", MULT[dc]
    if dc == 0:
        return "win", MULT[pc]
    if pc > dc:
        return "win", MULT[pc]
    if pc < dc:
        return "lose", MULT[dc]
    if pc == 1:  # cùng hạng thường → so điểm
        if pt > dt:
            return "win", 1
        if pt < dt:
            return "lose", 1
    return "push", 0


def parse_bet(text, money):
    """Nhận: 50000 | 50.000 | 50k | 1.5m | 2tr | all"""
    t = str(text).lower().replace(",", "").replace("_", "").strip()
    if t in ("all", "allin", "tatca", "het"):
        return money
    if re.fullmatch(r"\d{1,3}(\.\d{3})+", t):   # 50.000 kiểu Việt Nam
        t = t.replace(".", "")
    mult = 1
    if t.endswith("tr"):
        mult, t = 1_000_000, t[:-2]
    elif t.endswith("m"):
        mult, t = 1_000_000, t[:-1]
    elif t.endswith("k"):
        mult, t = 1_000, t[:-1]
    try:
        return int(float(t) * mult)
    except ValueError:
        return None


def hand_text(cards):
    return " ".join(f"{r}{SUIT_TXT[s]}" for r, s in cards)


# ==========================================
# VẼ BÀN BÀI
# ==========================================
def _suit(d, cx, cy, size, suit, col):
    r = size * 0.27
    if suit == "H":
        d.ellipse([cx - 2 * r, cy - 1.5 * r, cx, cy + 0.5 * r], fill=col)
        d.ellipse([cx, cy - 1.5 * r, cx + 2 * r, cy + 0.5 * r], fill=col)
        d.polygon([(cx - 1.95 * r, cy - 0.35 * r), (cx + 1.95 * r, cy - 0.35 * r), (cx, cy + size * 0.55)], fill=col)
    elif suit == "D":
        d.polygon([(cx, cy - size * 0.55), (cx + size * 0.4, cy), (cx, cy + size * 0.55), (cx - size * 0.4, cy)], fill=col)
    elif suit == "S":
        d.ellipse([cx - 2 * r, cy - 0.5 * r, cx, cy + 1.5 * r], fill=col)
        d.ellipse([cx, cy - 0.5 * r, cx + 2 * r, cy + 1.5 * r], fill=col)
        d.polygon([(cx - 1.95 * r, cy + 0.35 * r), (cx + 1.95 * r, cy + 0.35 * r), (cx, cy - size * 0.55)], fill=col)
        d.polygon([(cx, cy + r), (cx - size * 0.16, cy + size * 0.55), (cx + size * 0.16, cy + size * 0.55)], fill=col)
    else:  # C
        rr = size * 0.24
        for ox, oy in ((0, -0.95 * rr), (-1.0 * rr, 0.45 * rr), (1.0 * rr, 0.45 * rr)):
            d.ellipse([cx + ox - rr, cy + oy - rr, cx + ox + rr, cy + oy + rr], fill=col)
        d.polygon([(cx, cy + rr * 0.4), (cx - size * 0.16, cy + size * 0.55), (cx + size * 0.16, cy + size * 0.55)], fill=col)


def _card(d, x, y, card, hidden=False, w=92, h=132):
    if hidden:
        rounded(d, [x, y, x + w, y + h], r=10, fill=(26, 58, 120), outline=(240, 240, 240), width=3)
        rounded(d, [x + 8, y + 8, x + w - 8, y + h - 8], r=6, outline=(120, 150, 220), width=2)
        for i in range(-h, w, 14):
            d.line([(x + 8 + max(0, i), y + 8 + max(0, -i)), (x + min(w - 8, i + h), y + min(h - 8, h - i))], fill=(60, 95, 170), width=1)
        return
    rank, suit = card
    col = (200, 30, 40) if suit in ("H", "D") else (25, 25, 30)
    rounded(d, [x + 2, y + 3, x + w + 2, y + h + 3], r=10, fill=(0, 0, 0))
    rounded(d, [x, y, x + w, y + h], r=10, fill=(252, 252, 248), outline=(150, 150, 150), width=2)
    d.text((x + 10, y + 7), rank, font=get_font(24), fill=col)
    _suit(d, x + 18, y + 44, 15, suit, col)
    _suit(d, x + w / 2 + 6, y + h / 2 + 12, 40, suit, col)


def draw_table(player, dealer, reveal, banner="", banner_color=(241, 196, 15), bet=0):
    if not HAS_PIL:
        return None
    W, H = 760, 460
    img = gradient(W, H, (16, 104, 64), (8, 56, 36)).convert("RGB")
    d = ImageDraw.Draw(img)
    rounded(d, [6, 6, W - 6, H - 6], r=22, outline=(110, 72, 36), width=8)
    rounded(d, [18, 18, W - 18, H - 18], r=16, outline=(30, 130, 84), width=2)

    pc, pt = hand_cat(player)
    dc, dt = hand_cat(dealer)

    # Nhà cái
    d.text((40, 30), T("NHÀ CÁI"), font=get_font(16), fill=(210, 240, 220))
    if reveal:
        tag = CAT_NAME[dc]
        d.text((130, 30), T(f"{dt} điểm" + (f"  —  {tag}" if tag else "")), font=get_font(16),
               fill=(253, 227, 120) if dc >= 2 else (255, 255, 255))
    else:
        d.text((130, 30), "?", font=get_font(16), fill=(255, 255, 255))
    for i, c in enumerate(dealer):
        _card(d, 40 + i * 66, 62, c, hidden=(not reveal and i == 1))

    # Người chơi
    d.text((40, 222), T("BẠN"), font=get_font(16), fill=(210, 240, 220))
    tag = CAT_NAME[pc]
    d.text((90, 222), T(f"{pt} điểm" + (f"  —  {tag}" if tag else "")), font=get_font(16),
           fill=(253, 227, 120) if pc >= 2 else ((255, 120, 110) if pc == 0 else (255, 255, 255)))
    for i, c in enumerate(player):
        _card(d, 40 + i * 66, 254, c)

    # Tiền cược (chip) bên phải
    d.text((W - 44, 40), T("TIỀN CƯỢC"), font=get_font(13), fill=(210, 240, 220), anchor="ra")
    d.text((W - 44, 62), f"{bet:,}", font=get_font(26), fill=(253, 227, 120), anchor="ra")
    for k in range(3):
        cy = 130 - k * 8
        d.ellipse([W - 110, cy - 18, W - 62, cy + 6], fill=(185, 40, 40), outline=(255, 255, 255), width=2)

    if banner:
        rounded(d, [150, 404, W - 150, 444], r=20, fill=(10, 24, 18), outline=banner_color, width=3)
        d.text((W // 2, 424), T(banner), font=get_font(20), fill=banner_color, anchor="mm")
    return img


# ==========================================
# GIAO DIỆN VÁN BÀI
# ==========================================
class XiDachView(View):
    def __init__(self, cog, ctx, profile, bet):
        super().__init__(timeout=90)
        self.cog = cog
        self.bot = cog.bot
        self.user = ctx.author
        self.profile = profile
        self.bet = bet            # tiền đã đặt (tăng gấp đôi nếu double)
        self.deck = new_deck()
        self.player = [self.deck.pop(), self.deck.pop()]
        self.dealer = [self.deck.pop(), self.deck.pop()]
        self.message = None
        self.done = False

    # ---------- hiển thị ----------
    async def _file(self, reveal, banner="", color=(241, 196, 15)):
        if not HAS_PIL:
            return None
        try:
            img = await asyncio.to_thread(draw_table, self.player, self.dealer, reveal, banner, color, self.bet)
            return to_file(img, "xidach.png")
        except Exception as e:
            print(f"⚠️ Lỗi vẽ bàn Xì Dách: {e}")
            return None

    def _embed(self, file, reveal, color, note=""):
        pt = hand_total(self.player)
        e = discord.Embed(title=f"🃏 XÌ DÁCH — Cược {self.bet:,} Vàng", color=color)
        if file:
            e.set_image(url="attachment://xidach.png")
        else:  # không có Pillow → hiển thị chữ
            e.add_field(name=f"🧑 Bạn ({pt} điểm)", value=f"`{hand_text(self.player)}`", inline=False)
            dtxt = hand_text(self.dealer) if reveal else f"{self.dealer[0][0]}{SUIT_TXT[self.dealer[0][1]]} ??"
            dval = hand_total(self.dealer) if reveal else "?"
            e.add_field(name=f"🎩 Nhà cái ({dval} điểm)", value=f"`{dtxt}`", inline=False)
        if note:
            e.description = note
        e.set_footer(text=f"{self.user.display_name} • Rút bài / Dằn / Gấp đôi (lượt đầu)")
        return e

    async def _push(self, interaction, embed, file, view):
        kwargs = {"embed": embed, "view": view}
        if file:
            kwargs["attachments"] = [file]
        try:
            if interaction is not None:
                if not interaction.response.is_done():
                    await interaction.response.defer()
                await interaction.edit_original_response(**kwargs)
            elif self.message:
                await self.message.edit(**kwargs)
        except discord.HTTPException as e:
            print(f"⚠️ Lỗi cập nhật bàn Xì Dách: {e}")

    async def start(self, ctx):
        """Gửi bàn bài đầu tiên; tự xử lý trường hợp có Xì Dách/Xì Bàng ngay khi chia."""
        pc, _ = hand_cat(self.player)
        dc, _ = hand_cat(self.dealer)
        if pc >= 3 or dc >= 3:
            file = await self._file(False)
            self.message = await ctx.send(embed=self._embed(file, False, 0xf1c40f, "🎴 Chia bài xong — có bài đặc biệt!"),
                                          file=file) if file else await ctx.send(embed=self._embed(None, False, 0xf1c40f))
            await self.finish(None)
            return
        file = await self._file(False)
        embed = self._embed(file, False, 0x2ecc71, "Bạn muốn làm gì?")
        self.message = await ctx.send(embed=embed, file=file, view=self) if file else await ctx.send(embed=embed, view=self)

    async def interaction_check(self, interaction):
        if interaction.user.id != self.user.id:
            await interaction.response.send_message("❌ Đây không phải bàn bài của bạn! Gõ `!xidach <cược>` để mở bàn riêng.", ephemeral=True)
            return False
        return True

    # ---------- nút bấm ----------
    @discord.ui.button(label="Rút bài", style=discord.ButtonStyle.primary, emoji="🃏")
    async def hit_btn(self, interaction: discord.Interaction, button):
        await interaction.response.defer()
        if self.done:
            return
        self.player.append(self.deck.pop())
        self.double_btn.disabled = True
        pc, pt = hand_cat(self.player)
        if pc == 0 or pt == 21 or len(self.player) >= 5:
            return await self.finish(interaction)
        file = await self._file(False)
        await self._push(interaction, self._embed(file, False, 0x2ecc71, "Rút thêm hay dằn?"), file, self)

    @discord.ui.button(label="Dằn", style=discord.ButtonStyle.success, emoji="✋")
    async def stand_btn(self, interaction: discord.Interaction, button):
        await interaction.response.defer()
        if not self.done:
            await self.finish(interaction)

    @discord.ui.button(label="Gấp đôi", style=discord.ButtonStyle.danger, emoji="💰")
    async def double_btn(self, interaction: discord.Interaction, button):
        await interaction.response.defer()
        if self.done:
            return
        if len(self.player) != 2:
            return await interaction.followup.send("⚠️ Chỉ được gấp đôi ở lượt đầu tiên!", ephemeral=True)
        if self.profile["money"] < self.bet:
            return await interaction.followup.send(f"❌ Cần thêm **{self.bet:,} Vàng** để gấp đôi!", ephemeral=True)
        self.profile["money"] -= self.bet
        self.bet *= 2
        self.bot.save_local()
        self.player.append(self.deck.pop())
        await self.finish(interaction)

    # ---------- kết thúc ván ----------
    async def finish(self, interaction):
        if getattr(self, "_finishing", False):
            return
        self._finishing = True
        self.done = True
        self.stop()
        self.cog.busy.discard(self.user.id)

        pc, pt = hand_cat(self.player)
        dc, dt = hand_cat(self.dealer)
        natural = (pc >= 3 and len(self.player) == 2) or (dc >= 3 and len(self.dealer) == 2)
        if pc != 0 and not natural:  # nhà cái rút bài
            while hand_total(self.dealer) < 17 and len(self.dealer) < 5:
                self.dealer.append(self.deck.pop())
            dc, dt = hand_cat(self.dealer)

        outcome, mult = settle(pc, pt, dc, dt)
        bet = self.bet
        p = self.profile
        p["xidach_games"] = p.get("xidach_games", 0) + 1
        if outcome == "win":
            payout = bet + bet * mult
            p["money"] += payout
            p["xidach_wins"] = p.get("xidach_wins", 0) + 1
            net = bet * mult
            banner, color, ecolor = f"THẮNG  +{net:,} VÀNG", (46, 204, 113), 0x2ecc71
        elif outcome == "push":
            p["money"] += bet
            net = 0
            banner, color, ecolor = "HÒA — HOÀN TIỀN CƯỢC", (189, 195, 199), 0x95a5a6
        else:
            extra = bet * (mult - 1)
            p["money"] = max(0, p["money"] - extra)
            net = -(bet + extra)
            banner, color, ecolor = f"THUA  {net:,} VÀNG", (231, 76, 60), 0xe74c3c
        p["xidach_profit"] = p.get("xidach_profit", 0) + net
        self.bot.save_local()

        why = []
        if CAT_NAME[pc] and pc != 1:
            why.append(f"Bạn: **{CAT_NAME[pc]}**")
        if CAT_NAME[dc] and dc != 1:
            why.append(f"Nhà cái: **{CAT_NAME[dc]}**")
        note = " • ".join(why) + (f"\n" if why else "") + f"💰 Số dư hiện tại: **{p['money']:,} Vàng**"
        file = await self._file(True, banner, color)
        await self._push(interaction, self._embed(file, True, ecolor, note), file, None)

    async def on_timeout(self):
        if not self.done:  # hết giờ → tự động dằn
            await self.finish(None)


# ==========================================
# COG
# ==========================================
class XiDachCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.busy = set()

    @commands.command(name="xidach", aliases=["xd", "bj", "blackjack"])
    @commands.cooldown(1, 4, commands.BucketType.user)
    @in_room
    async def xidach(self, ctx, bet: str = None):
        u = self.bot.get_profile(ctx.author.id)
        u["name"] = ctx.author.name

        if bet is None or bet.lower() in ("luat", "help", "huongdan"):
            e = discord.Embed(title="🃏 XÌ DÁCH ĐẤU NHÀ CÁI", color=0x1e8449, description=(
                f"Gõ `!xidach <số tiền>` — ví dụ `!xidach 50k`, `!xd 1m`, `!xd all`\n"
                f"Cược từ **{MIN_BET:,}** đến **{MAX_BET:,}** Vàng. Số dư của bạn: **{u['money']:,}**\n\n"
                "**Bài đặc biệt:**\n"
                "• **Xì Bàng** (2 Át): thắng **x3**\n"
                "• **Xì Dách** (Át + 10/J/Q/K): thắng **x2**\n"
                "• **Ngũ Linh** (5 lá, tổng ≤ 21): thắng **x2**\n"
                "• Còn lại so điểm gần 21 nhất. Trên 21 là **Quắc** (thua).\n"
                "• Nhà cái rút đến khi đủ **17** điểm. Điểm bằng nhau → hòa.\n"
                "• **Gấp đôi**: chỉ ở lượt đầu, x2 tiền cược, rút đúng 1 lá."))
            return await ctx.send(embed=e)

        if ctx.author.id in self.busy:
            return await ctx.send("⚠️ Bạn đang có một ván Xì Dách chưa kết thúc!")
        amount = parse_bet(bet, u["money"])
        if amount is None or amount <= 0:
            return await ctx.send("❌ Số tiền cược không hợp lệ. Ví dụ: `!xidach 50k`")
        if amount < MIN_BET:
            return await ctx.send(f"❌ Cược tối thiểu là **{MIN_BET:,} Vàng**.")
        amount = min(amount, MAX_BET) if bet.lower() in ("all", "allin", "tatca", "het") else amount
        if amount > MAX_BET:
            return await ctx.send(f"❌ Cược tối đa là **{MAX_BET:,} Vàng**.")
        if amount > u["money"]:
            return await ctx.send(f"❌ Bạn chỉ có **{u['money']:,} Vàng**. Thử `!diemdanh` để nhận vàng mỗi ngày!")

        u["money"] -= amount
        self.bot.save_local()
        self.busy.add(ctx.author.id)
        view = XiDachView(self, ctx, u, amount)
        try:
            await view.start(ctx)
        except Exception as e:
            # lỗi bất ngờ → hoàn tiền để người chơi không mất oan
            self.busy.discard(ctx.author.id)
            if not view.done:
                u["money"] += view.bet
                self.bot.save_local()
            print(f"⚠️ Lỗi Xì Dách: {e}")
            await ctx.send("⚠️ Có lỗi khi chia bài, đã hoàn lại tiền cược.")


async def setup(bot):
    await bot.add_cog(XiDachCog(bot))
