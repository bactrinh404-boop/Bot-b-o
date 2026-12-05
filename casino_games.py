"""
casino_games.py — 3 trò chơi mới (extension)

Lệnh:
  !taixiu <cược> <tai|xiu>   (alias: !tx)   — Lắc 3 xúc xắc. Tỉ lệ hoàn trả ~97%.
  !quayhu <cược>             (alias: !slot) — Quay hũ 3 cuộn. Tỉ lệ hoàn trả ~97%, Jackpot x100.
  !doanso <cược>             (alias: !guess)— Đoán số 1–100 trong 6 lượt, càng nhanh thưởng càng lớn.
  !mayman [@người|ID] [huy]  (alias: !lucky)— ADMIN: lần quay hũ tiếp theo của người đó chắc chắn ra Jackpot 777.

Có ảnh minh họa (Pillow) với hiệu ứng lắc/quay; thiếu Pillow thì tự dùng embed chữ.
Tiền cược trừ ngay lúc bắt đầu. Đoán Số có thể !huy; không ai trả lời trong 5 phút thì ván tự đóng.
"""
import asyncio
import random
import time

import discord
from discord.ext import commands
from typing import Optional

import casino_images as ci
from game_hub import IDLE_TIMEOUT, in_room, wait_message_or_cancel
from game_images import HAS_PIL, to_file
from xidach_game import parse_bet

MIN_BET, MAX_BET = 10_000, 10_000_000

# ---------- Tài Xỉu ----------
DICE = ["", "⚀", "⚁", "⚂", "⚃", "⚄", "⚅"]
TX_PAYOUT = 2  # thắng nhận lại x2 (đã gồm tiền cược). Bộ ba (bão) nhà cái ăn hết.

# ---------- Quay Hũ ----------
# Ra thưởng thường hơn, thưởng hũ nhỏ thấp hơn một chút (gốc: 30/25/20/14/8/3, 🍒x10 🍋x14 🍇x20
# → thắng 5,39%, RTP 94,84%). Hiện tại (đã tăng nhẹ tỉ lệ): thắng 7,65%, hoàn cược 22,89%, RTP ~97,08%,
# Jackpot 777 ≈ 1/15.600 lần quay (trước 1/37.000) — nhà cái vẫn lời ~2,9% mỗi lần quay nên không lạm phát.
REEL_WEIGHTS = {"🍒": 34, "🍋": 32, "🍇": 15, "🔔": 9, "💎": 6, "7️⃣": 4}
SLOT_TRIPLE = {"🍒": 8, "🍋": 10, "🍇": 18, "🔔": 30, "💎": 50, "7️⃣": 100}
SLOT_PAIR_CHERRY = 1.0  # đúng 2 quả 🍒 → hoàn cược


def slot_payout(reels):
    """Hệ số thưởng (nhân với cược) của một lần quay."""
    if reels[0] == reels[1] == reels[2]:
        return SLOT_TRIPLE[reels[0]]
    if reels.count("🍒") == 2:
        return SLOT_PAIR_CHERRY
    return 0


# ---------- Đoán Số ----------
GUESS_MAX = 6
GUESS_MULT = {1: 10, 2: 6, 3: 3.5, 4: 2, 5: 1.2, 6: 0.8}  # đoán đúng ở lượt thứ k


async def draw(fn, *args, **kwargs):
    """Vẽ ảnh ở luồng riêng. Lỗi/không có Pillow → None (game tự dùng embed chữ)."""
    if not HAS_PIL:
        return None
    try:
        return await asyncio.to_thread(fn, *args, **kwargs)
    except Exception as e:
        print(f"⚠️ Lỗi vẽ ảnh casino: {e}")
        return None


async def post(ctx, msg, img, fname, color, fallback, footer=None):
    """Gửi (msg=None) hoặc sửa tin nhắn: có ảnh → embed ảnh; không có → embed chữ `fallback`."""
    if img is not None:
        e = discord.Embed(color=color)
        e.set_image(url=f"attachment://{fname}")
        if footer:
            e.set_footer(text=footer)
        f = to_file(img, fname)
        if msg is None:
            return await ctx.send(embed=e, file=f)
        await msg.edit(embed=e, attachments=[f])
        return msg
    if msg is None:
        return await ctx.send(embed=fallback)
    await msg.edit(embed=fallback, attachments=[])
    return msg


def _stat(u, game, net):
    u[f"{game}_games"] = u.get(f"{game}_games", 0) + 1
    if net > 0:
        u[f"{game}_wins"] = u.get(f"{game}_wins", 0) + 1
    u["casino_profit"] = u.get("casino_profit", 0) + net


class CasinoCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.busy = set()
        self.lucky = {}  # user_id -> (admin_id, admin_name): lần quay hũ tới chắc chắn Jackpot (mất khi bot khởi động lại)

    # ---------- kiểm tra cược dùng chung ----------
    async def _take_bet(self, ctx, bet_text, usage):
        u = self.bot.get_profile(ctx.author.id)
        u["name"] = ctx.author.name
        if ctx.author.id in self.busy:
            await ctx.send("⚠️ Bạn đang có một ván chưa xong!")
            return None, None
        amount = parse_bet(bet_text, u["money"]) if bet_text else None
        if amount is None or amount <= 0:
            await ctx.send(f"❌ Số cược không hợp lệ. Ví dụ: `{usage}`")
            return None, None
        if bet_text.lower() in ("all", "allin", "tatca", "het"):
            amount = min(amount, MAX_BET)
        if amount < MIN_BET:
            await ctx.send(f"❌ Cược tối thiểu là **{MIN_BET:,} Vàng**.")
            return None, None
        if amount > MAX_BET:
            await ctx.send(f"❌ Cược tối đa là **{MAX_BET:,} Vàng**.")
            return None, None
        if amount > u["money"]:
            await ctx.send(f"❌ Bạn chỉ có **{u['money']:,} Vàng**. Thử `!diemdanh` để nhận vàng mỗi ngày!")
            return None, None
        return u, amount

    # ==========================================
    # TÀI XỈU
    # ==========================================
    @commands.command(name="taixiu", aliases=["tx"])
    @commands.cooldown(1, 4, commands.BucketType.user)
    @in_room
    async def taixiu(self, ctx, bet: str = None, side: str = None):
        usage = "!taixiu 50k tai"
        if bet is None or side is None:
            return await ctx.send(
                f"🎲 **TÀI XỈU** — gõ `{usage}` hoặc `!taixiu 50k xiu`\n"
                f"Tổng 3 xúc xắc **11–17 = Tài**, **4–10 = Xỉu**. Thắng nhận **x{TX_PAYOUT}**. "
                f"Ra **bộ ba** (3 mặt giống nhau, bão) thì nhà cái ăn cả Tài lẫn Xỉu.\n"
                f"Cược **{MIN_BET:,} – {MAX_BET:,}** Vàng.")
        s = side.lower()
        if s in ("tai", "tài", "t"):
            pick = "TAI"
        elif s in ("xiu", "xỉu", "x"):
            pick = "XIU"
        else:
            return await ctx.send("❌ Chọn `tai` hoặc `xiu`. Ví dụ: `!taixiu 50k tai`")

        u, amount = await self._take_bet(ctx, bet, usage)
        if u is None:
            return
        u["money"] -= amount
        self.busy.add(ctx.author.id)
        self.bot.save_local()
        try:
            side_txt = "TÀI" if pick == "TAI" else "XỈU"
            who = ctx.author.display_name
            bal = u["money"]  # đã trừ cược
            roll_fb = discord.Embed(title="🎲 ĐANG LẮC XÚC XẮC...", color=0xf1c40f,
                                    description=f"Bạn cược **{amount:,}** vào **{side_txt}**\n🎲 🎲 🎲")
            msg = await post(ctx, None, await draw(ci.dice_image, [None] * 3, "roll", pick, amount, bal),
                             "tx1.png", 0xf1c40f, roll_fb, who)
            await asyncio.sleep(1.4)

            d = [random.randint(1, 6) for _ in range(3)]
            total = sum(d)
            triple = d[0] == d[1] == d[2]
            result = "TAI" if total >= 11 else "XIU"
            won = (not triple) and result == pick
            payout = amount * TX_PAYOUT if won else 0
            u["money"] += payout
            if payout:
                self.bot.money_src[ctx.author.id] = (f"Tài Xỉu · cược {amount:,} thắng", time.time())
            _stat(u, "taixiu", payout - amount)
            self.bot.save_local()

            if HAS_PIL:  # 2 viên đã dừng, viên thứ 3 còn lăn
                await post(ctx, msg, await draw(ci.dice_image, [d[0], d[1], None], "partial", pick, amount, bal),
                           "tx2.png", 0xf1c40f, roll_fb, who)
                await asyncio.sleep(1.0)

            faces = " ".join(DICE[x] for x in d)
            kq = "BỘ BA — NHÀ CÁI ĂN" if triple else ("TÀI" if result == "TAI" else "XỈU")
            fb = discord.Embed(
                title=("🏆 BẠN THẮNG!" if won else "💸 BẠN THUA"),
                color=0x2ecc71 if won else (0x9b59b6 if triple else 0xe74c3c),
                description=(f"{faces}  → **{total}** điểm • **{kq}**\n"
                             f"{'Nhận **+' + format(payout - amount, ',') + ' Vàng**' if won else 'Mất **' + format(amount, ',') + ' Vàng**'}\n"
                             f"💰 Số dư: **{u['money']:,} Vàng**"))
            img = await draw(ci.dice_image, d, "result", pick, amount, u["money"], payout)
            await post(ctx, msg, img, "tx3.png", 0x2ecc71 if won else (0x9b59b6 if triple else 0xe74c3c), fb, who)
        finally:
            self.busy.discard(ctx.author.id)

    # ==========================================
    # QUAY HŨ
    # ==========================================
    @commands.command(name="quayhu", aliases=["slot", "slots", "hu"])
    @commands.cooldown(1, 4, commands.BucketType.user)
    @in_room
    async def quayhu(self, ctx, bet: str = None):
        usage = "!quayhu 50k"
        if bet is None or bet.lower() in ("luat", "help", "huongdan"):
            rows = " • ".join(f"{s}{s}{s} x{m}" for s, m in SLOT_TRIPLE.items())
            return await ctx.send(
                f"🎰 **QUAY HŨ** — gõ `{usage}`\n{rows}\n🍒🍒 (đúng 2 quả) hoàn cược.\n"
                f"Cược **{MIN_BET:,} – {MAX_BET:,}** Vàng.")
        u, amount = await self._take_bet(ctx, bet, usage)
        if u is None:
            return
        u["money"] -= amount
        self.busy.add(ctx.author.id)
        self.bot.save_local()
        try:
            rigged = self.lucky.pop(ctx.author.id, None)  # chỉ dùng khi đã đặt cược thành công
            if rigged:
                reels = ["7️⃣"] * 3
            else:
                symbols, weights = list(REEL_WEIGHTS), list(REEL_WEIGHTS.values())
                reels = random.choices(symbols, weights=weights, k=3)
            who = ctx.author.display_name
            bal = u["money"]  # đã trừ cược

            def fb_spin(txt):
                return discord.Embed(title="🎰 QUAY HŨ", color=0xf1c40f, description=txt)

            msg = await post(ctx, None, await draw(ci.slot_image, reels, 0, amount, bal, 0, "spin"),
                             "sl0.png", 0xf1c40f, fb_spin("❓ ❓ ❓"), who)
            await asyncio.sleep(1.0)
            await post(ctx, msg, await draw(ci.slot_image, reels, 1, amount, bal, 0, "spin"),
                       "sl1.png", 0xf1c40f, fb_spin(f"{reels[0]} ❓ ❓"), who)
            await asyncio.sleep(0.9)
            await post(ctx, msg, await draw(ci.slot_image, reels, 2, amount, bal, 0, "spin"),
                       "sl2.png", 0xf1c40f, fb_spin(f"{reels[0]} {reels[1]} ❓"), who)
            await asyncio.sleep(0.9)

            mult = slot_payout(reels)
            payout = int(amount * mult)
            u["money"] += payout
            if rigged:
                self.bot.money_src[ctx.author.id] = (
                    f"Quay Hũ · JACKPOT do admin {rigged[1]} cài (!mayman) · cược {amount:,} x{mult:g}", time.time())
                self._admin_log(rigged[0], "mayman (đã nổ)",
                                f"{ctx.author} ({ctx.author.id}) trúng Jackpot, cược {amount:,}, nhận {payout:,}", ctx.channel.id)
            elif payout:
                self.bot.money_src[ctx.author.id] = (f"Quay Hũ · cược {amount:,} trúng x{mult:g}", time.time())
            _stat(u, "slot", payout - amount)
            self.bot.save_local()

            net = payout - amount
            if mult >= 100:
                title, color = "👑 JACKPOT!!! 777", 0xf1c40f
            elif net > 0:
                title, color = "🏆 TRÚNG THƯỞNG!", 0x2ecc71
            elif net == 0:
                title, color = "↩️ HOÀN CƯỢC", 0x95a5a6
            else:
                title, color = "💸 TRƯỢT RỒI", 0xe74c3c
            line = (f"Nhận **{payout:,} Vàng** (x{mult:g}, lời **+{net:,}**)" if net > 0
                    else "Bạn được hoàn lại tiền cược." if net == 0 else f"Mất **{amount:,} Vàng**.")
            fb = discord.Embed(title=title, color=color,
                               description=f"{' '.join(reels)}\n{line}\n💰 Số dư: **{u['money']:,} Vàng**")
            img = await draw(ci.slot_image, reels, 3, amount, u["money"], mult, "result")
            await post(ctx, msg, img, "sl3.png", color, fb, who)
        finally:
            self.busy.discard(ctx.author.id)

    # ==========================================
    # MAY MẮN (ADMIN) — lần quay hũ tới chắc chắn Jackpot
    # ==========================================
    def _admin_log(self, admin_id, action, detail, channel_id):
        cog = self.bot.get_cog("AdminTools")
        if cog:
            admin = self.bot.get_user(admin_id) or discord.Object(id=admin_id)
            cog.add_log(admin, action, detail, channel_id)

    @commands.command(name="mayman", aliases=["lucky"])
    async def mayman(self, ctx, target: Optional[discord.User] = None, action: str = None):
        if ctx.author.id not in self.bot.admin_ids:
            return await ctx.send("❌ Lệnh này chỉ dành cho admin.")
        target = target or ctx.author
        try:  # xoá tin nhắn lệnh cho kín (cần quyền Manage Messages)
            await ctx.message.delete()
        except discord.HTTPException:
            pass

        async def reply(text):
            try:
                await ctx.author.send(text)
            except discord.HTTPException:
                await ctx.send(text, delete_after=6, allowed_mentions=discord.AllowedMentions.none())

        if action and action.lower() in ("huy", "huỷ", "hủy", "off", "cancel"):
            if self.lucky.pop(target.id, None):
                self._admin_log(ctx.author.id, "mayman (huỷ)", f"{target} ({target.id})", ctx.channel.id)
                return await reply(f"🛑 Đã huỷ may mắn của **{target}**.")
            return await reply(f"ℹ️ **{target}** đang không có may mắn nào.")

        self.lucky[target.id] = (ctx.author.id, ctx.author.name)
        self._admin_log(ctx.author.id, "mayman", f"{target} ({target.id}) — lần !quayhu tới ra Jackpot", ctx.channel.id)
        await reply(f"🍀 Đã cài may mắn cho **{target}**: lần `!quayhu` tiếp theo chắc chắn ra **7️⃣7️⃣7️⃣ (x{SLOT_TRIPLE['7️⃣']})**.\n"
                    f"Huỷ bằng `!mayman {target.id} huy`. (Mất hiệu lực nếu bot khởi động lại.)")

    # ==========================================
    # ĐOÁN SỐ
    # ==========================================
    @commands.command(name="doanso", aliases=["guess", "ds"])
    @commands.cooldown(1, 4, commands.BucketType.user)
    @in_room
    async def doanso(self, ctx, bet: str = None):
        usage = "!doanso 50k"
        if bet is None or bet.lower() in ("luat", "help", "huongdan"):
            rows = " • ".join(f"lượt {k}: x{m:g}" for k, m in GUESS_MULT.items())
            return await ctx.send(
                f"🔢 **ĐOÁN SỐ** — gõ `{usage}`\nBot nghĩ một số **1–100**, bạn có **{GUESS_MAX} lượt**, gõ số vào kênh để đoán.\n"
                f"Đoán đúng ở: {rows}\n"
                f"`!huy` hoặc im lặng **5 phút**: chưa đoán lượt nào thì hoàn cược, đã đoán rồi thì mất cược.")
        u, amount = await self._take_bet(ctx, bet, usage)
        if u is None:
            return

        key = f"u{ctx.channel.id}:{ctx.author.id}"
        session = self.bot.hub.register(key, f"Đoán Số của {ctx.author.display_name}", ctx.channel.id, ctx.author.id)
        u["money"] -= amount
        self.busy.add(ctx.author.id)
        self.bot.save_local()

        secret = random.randint(1, 100)
        used = 0
        outcome = None  # "win" | "lose" | "cancel" | "idle"
        low, high = 1, 100
        try:
            history = []  # [(số đoán, "high"|"low"|"hit")]
            who = ctx.author.display_name

            async def board(state="play", payout=0):
                """Vẽ/cập nhật bảng đoán số (1 tin nhắn duy nhất, sửa sau mỗi lượt)."""
                nonlocal board_msg, board_n
                board_n += 1
                img = await draw(ci.guess_image, history, low, high, used, GUESS_MAX, GUESS_MULT, amount,
                                 u["money"], state, secret if state != "play" else None, payout)
                color = {"play": 0x3498db, "win": 0x2ecc71, "lose": 0xe74c3c, "quit": 0x95a5a6}[state]
                fb = discord.Embed(title="🔢 ĐOÁN SỐ", color=color, description=(
                    f"{ctx.author.mention} cược **{amount:,}** — tôi đang nghĩ một số từ **1 đến 100**.\n"
                    f"Gõ một số để đoán. Bạn có **{GUESS_MAX} lượt**. (`!huy` để bỏ cuộc)"))
                board_msg = await post(ctx, board_msg, img, f"ds{board_n}.png", color, fb, who)

            board_msg, board_n = None, 0
            await board()

            def check(m):
                return (m.author.id == ctx.author.id and m.channel.id == ctx.channel.id
                        and m.content.strip().isdigit())

            while used < GUESS_MAX:
                m, status = await wait_message_or_cancel(self.bot, session, check, IDLE_TIMEOUT)
                if status != "ok":
                    outcome = status
                    break
                n = int(m.content.strip())
                if not 1 <= n <= 100:
                    await ctx.send("❌ Chỉ nhận số từ **1 đến 100** (không tốn lượt).")
                    continue
                used += 1
                if n == secret:
                    history.append((n, "hit"))
                    outcome = "win"
                    break
                if n < secret:
                    low = max(low, n + 1)
                    history.append((n, "high"))
                    hint = "⬆️ **CAO HƠN**"
                else:
                    high = min(high, n - 1)
                    history.append((n, "low"))
                    hint = "⬇️ **THẤP HƠN**"
                left = GUESS_MAX - used
                if left:
                    await board()
                    await ctx.send(f"{hint} — còn **{left}** lượt • số nằm trong khoảng **{low}–{high}**")
            else:
                outcome = "lose"
            if outcome is None:
                outcome = "lose"

            if outcome == "win":
                mult = GUESS_MULT[used]
                payout = int(amount * mult)
                u["money"] += payout
                self.bot.money_src[ctx.author.id] = (f"Đoán Số · cược {amount:,} đúng ở lượt {used} x{mult:g}", time.time())
                _stat(u, "doanso", payout - amount)
                net = payout - amount
                if HAS_PIL:
                    await board("win", payout)
                    await ctx.send(f"🎯 {ctx.author.mention} đoán trúng ở lượt **{used}** (x{mult:g}) — nhận **{payout:,} Vàng** "
                                   f"({'+' if net >= 0 else ''}{net:,}).")
                else:
                    await ctx.send(embed=discord.Embed(
                        title=f"🎯 ĐÚNG RỒI! Số bí mật là {secret}", color=0x2ecc71 if net > 0 else 0x95a5a6,
                        description=(f"Đoán trúng ở lượt **{used}** → hệ số **x{mult:g}**\n"
                                     f"Nhận **{payout:,} Vàng** ({'+' if net >= 0 else ''}{net:,})\n"
                                     f"💰 Số dư: **{u['money']:,} Vàng**")))
            elif outcome in ("cancel", "idle") and used == 0:
                u["money"] += amount  # chưa đoán lượt nào → hoàn cược
                why = "bị huỷ" if outcome == "cancel" else "tự đóng vì 5 phút không ai trả lời"
                await board("quit")
                await ctx.send(f"🛑 Ván Đoán Số {why}. Đã hoàn **{amount:,} Vàng** cho {ctx.author.mention}.")
            else:
                _stat(u, "doanso", -amount)
                state = "lose" if outcome == "lose" else "quit"
                extra = "" if outcome == "lose" else "\n(Đã đoán rồi nên không được hoàn cược.)"
                if HAS_PIL:
                    await board(state)
                    head = "💸 Hết lượt" if outcome == "lose" else "🛑 Bỏ cuộc"
                    await ctx.send(f"{head}! Số bí mật là **{secret}** — {ctx.author.mention} mất **{amount:,} Vàng**.{extra}")
                else:
                    title = f"💸 HẾT LƯỢT! Số bí mật là {secret}" if outcome == "lose" else f"🛑 BỎ CUỘC! Số bí mật là {secret}"
                    await ctx.send(embed=discord.Embed(title=title, color=0xe74c3c, description=(
                        f"Mất **{amount:,} Vàng**.{extra}\n💰 Số dư: **{u['money']:,} Vàng**")))
            self.bot.save_local()
        finally:
            self.busy.discard(ctx.author.id)
            self.bot.hub.unregister(key)


async def setup(bot):
    await bot.add_cog(CasinoCog(bot))
