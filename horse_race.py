"""
horse_race.py — Đua Ngựa cá độ (extension mới)

Lệnh:
  !duangua   (alias: !horse, !dua)  — Mở một cuộc đua 6 ngựa, cả kênh vào cược bằng menu.
                                       Ngựa thắng: người cược trúng nhận tiền cược x tỉ lệ ăn. Cược trượt mất tiền cược.
  Sảnh cược mở 1 GIỜ (chủ bấm "Chạy ngay" để chạy sớm). Không chiếm kênh: game khác vẫn chơi song song.
  Chủ trường đua (người mở) hưởng 5% tổng tiền cược thua của cuộc đó (lấy từ tiền nhà cái, không in thêm vàng).
  Người thường mở được 1 cuộc / 2 giờ. Admin mở liên tục, không giới hạn.
  !huy huỷ cuộc đua khi đang cược (hoàn tiền toàn bộ).

Mỗi cuộc đua 6 ngựa ngẫu nhiên từ 8 con, mỗi con một đặc điểm (nước rút, xuất phát nhanh, bền bỉ, thất thường...).
Tỉ lệ ăn tính từ xác suất thắng THẬT (mô phỏng 1500 cuộc) trừ 20% lợi nhà cái → ngựa mạnh ăn ít, ngựa yếu ăn nhiều.
Sự kiện bất ngờ giữa cuộc đua (thời tiết cực đoan, chơi đá bị loại, mua chuộc trọng tài, bom nguyên tử...): xem EVENTS.
Nhà cái không bao giờ lỗ: kết quả tự nhiên mà trả thưởng > quỹ cược thì bị ép xảy ra sự kiện (tắt bằng HOUSE_NEVER_LOSES).
"""
import asyncio
import random
import time

import discord
from discord.ext import commands
from discord.ui import Button, Modal, Select, TextInput, View

import extra_images as ei
from game_hub import wait_or_cancel
from game_images import HAS_PIL, to_file
from xidach_game import parse_bet

BET_SECONDS = 3600               # sảnh cược tồn tại 1 giờ
CREATE_COOLDOWN = 2 * 3600       # người thường: 1 cuộc / 2 giờ
MIN_BET, MAX_TOTAL = 10_000, 100_000_000  # mỗi người cược tối đa 100M / cuộc
HOUSE_EDGE = 0.65                # tỉ lệ ăn = 0.65 / xác suất thắng (nhà cái lấy 35% → chống lạm phát)
ODDS_MIN, ODDS_MAX = 1.1, 4.0
HOST_CUT = 0.05                  # chủ trường đua (nhà cái) hưởng 5% tổng tiền cược THUA
FINISH = 100.0
SIM_COUNT = 1500
RACE_FRAMES = 8                  # số ảnh chiếu diễn biến cuộc đua
EVENT_CHANCE = 0.25              # xác suất có sự kiện bất ngờ (chưa tính các lần bị ép để nhà cái khỏi lỗ)
HOUSE_NEVER_LOSES = True         # True: kết quả làm nhà cái lỗ → ép sự kiện; False: chỉ còn sự kiện ngẫu nhiên

POOL = [
    ("Sấm Chớp", (231, 76, 60)), ("Bão Tuyết", (52, 152, 219)), ("Lục Phong", (46, 204, 113)),
    ("Hoàng Kim", (241, 196, 15)), ("Tím Than", (155, 89, 182)), ("Hỏa Long", (230, 126, 34)),
    ("Bạch Mã", (210, 218, 226)), ("Hắc Ảnh", (96, 110, 130)),
]
# trait: (mô tả, thưởng tốc độ nửa đầu, nửa sau, độ nhiễu)
TRAITS = {
    "Nước rút": ("Bứt tốc ở chặng cuối", 0.92, 1.08, 0.25),
    "Xuất phát nhanh": ("Phi nước đại từ đầu, hay hụt hơi", 1.08, 0.92, 0.25),
    "Bền bỉ": ("Ổn định, ít bất ngờ", 1.0, 1.0, 0.15),
    "Thất thường": ("Lúc bay lúc lết", 1.0, 1.0, 0.50),
    "Cân bằng": ("Không điểm yếu", 1.0, 1.0, 0.25),
}
# (tiêu đề, mô tả có {ten}, kiểu, số ngựa dính, trọng số, hiệu ứng hình trong extra_images._fx)
# "out": ngựa bị loại / bỏ đua / chết giữa đường (6 = cả đàn chết, không ai thắng) • "boost": ngựa được tăng tốc → hầu như về nhất
EVENTS = (
    ("💉 CHƠI ĐÁ", "{ten} bị phát hiện chơi đá giữa đường đua → bị loại!", "out", 1, 3, "doping"),
    ("⛈️ BÃO SÉT", "Thời tiết cực đoan! Sét đánh ầm ầm, {ten} hoảng loạn bỏ đua.", "out", 2, 3, "storm"),
    ("🌪️ LỐC XOÁY", "Lốc xoáy quét qua đường đua, cuốn bay {ten}.", "out", 3, 2, "tornado"),
    ("🔥 NẮNG NÓNG 45°C", "{ten} say nắng, gục ngay giữa đường.", "out", 2, 3, "heat"),
    ("🌫️ SƯƠNG MÙ DÀY ĐẶC", "{ten} lạc hướng, chạy tuốt ra khỏi đường đua.", "out", 1, 3, "fog"),
    ("🕵️ TRỌNG TÀI BỊ MUA CHUỘC", "{ten} được tiêm 'thuốc bổ' bí ẩn, vọt lên như tên lửa!", "boost", 1, 4, "bribe"),
    ("☢️ BOM NGUYÊN TỬ", "Một quả bom nguyên tử rơi xuống đường đua! Cả đàn ({ten}) bốc hơi, không ai về đích.", "out", 6, 1, "nuke"),
)


def make_horses(rng):
    horses = []
    for name, color in rng.sample(POOL, 6):
        t = rng.choice(list(TRAITS))
        desc, a, b, sigma = TRAITS[t]
        horses.append(dict(name=name, color=color, trait=t, desc=desc, base=rng.uniform(3.3, 3.45),
                           a=a, b=b, sigma=sigma))
    return horses


def simulate(horses, rng, out=None, boost=None):
    """Chạy 1 cuộc đua → danh sách vị trí theo từng nhịp. Dừng khi có ngựa chạm đích (hoặc khi mọi ngựa đã dừng).
    out {ngựa: điểm dừng}: ngựa dừng hẳn khi chạy tới điểm đó • boost {ngựa: hệ số}: nhân tốc độ."""
    out, boost = out or {}, boost or {}
    pos = [0.0] * len(horses)
    frames = [list(pos)]
    while max(pos) < FINISH and any(i not in out or pos[i] < out[i] for i in range(len(pos))):
        for i, h in enumerate(horses):
            if i in out and pos[i] >= out[i]:
                continue
            bonus = h["a"] if pos[i] < FINISH / 2 else h["b"]
            pos[i] += max(0.3, h["base"] * bonus * boost.get(i, 1) * (1 + rng.gauss(0, h["sigma"])))
        frames.append(list(pos))
    return frames


def estimate_odds(horses):
    rng = random.Random()
    wins = [0] * len(horses)
    for _ in range(SIM_COUNT):
        last = simulate(horses, rng)[-1]
        wins[last.index(max(last))] += 1
    odds = []
    for w in wins:
        p = max(w, 1) / SIM_COUNT
        odds.append(round(max(ODDS_MIN, min(ODDS_MAX, HOUSE_EDGE / p)), 1))
    return odds


def winner(frames, out):
    """Ngựa thắng = ngựa còn chạy dẫn đầu; None nếu chết/bị loại hết."""
    last = frames[-1]
    alive = [i for i in range(len(last)) if i not in out]
    return max(alive, key=last.__getitem__) if alive else None


def house_ok(race, win):
    """Nhà cái không lỗ: tiền trả thưởng + phần chủ trường đua ≤ quỹ cược."""
    if win is None:
        return True
    pools = race.pools()
    total = sum(pools)
    return pools[win] * race.odds[win] + HOST_CUT * (total - pools[win]) <= total


def _play(race, ev, rng):
    """Chạy lại cuộc đua với sự kiện ev → (frames, out, (tiêu đề, mô tả, hiệu ứng, [ngựa dính]))."""
    title, text, kind, k, _w, fx = ev
    ids = rng.sample(range(len(race.horses)), min(k, len(race.horses)))
    lo, hi = (28, 34) if k >= len(race.horses) else (30, 60)  # bom nổ: cả đàn chết gần như cùng lúc
    out = {} if kind == "boost" else {i: rng.uniform(lo, hi) for i in ids}
    boost = {i: 1.7 for i in ids} if kind == "boost" else {}
    names = ", ".join(f"**{race.horses[i]['name']}**" for i in ids)
    return simulate(race.horses, rng, out, boost), out, (title, text.format(ten=names), fx, ids)


def plan_race(race, rng=random):
    """→ (frames, out, sự kiện | None). Có sự kiện ngẫu nhiên, hoặc bị ép khi kết quả tự nhiên làm nhà cái lỗ."""
    frames = simulate(race.horses, rng)
    if rng.random() >= EVENT_CHANCE and (not HOUSE_NEVER_LOSES or house_ok(race, winner(frames, {}))):
        return frames, {}, None
    tries = rng.choices(EVENTS, [e[4] for e in EVENTS], k=30) + [EVENTS[-1]]  # chốt hạ: bom nguyên tử, nhà luôn ăn
    for ev in tries:
        frames, out, text = _play(race, ev, rng)
        if not HOUSE_NEVER_LOSES or house_ok(race, winner(frames, out)):
            break
    return frames, out, text


class Race:
    """Trạng thái 1 cuộc đua (một kênh)."""

    def __init__(self, bot, channel, host, horses, odds):
        self.bot, self.channel, self.host = bot, channel, host
        self.horses, self.odds = horses, odds
        self.bets = {}          # uid -> {chỉ_số_ngựa: tiền}
        self.names = {}
        self.phase = "bet"      # bet | run | done
        self.dirty = False
        self.refunded = False
        self.start_event = asyncio.Event()
        self.end_ts = int(time.time()) + BET_SECONDS
        self.message = None

    def pools(self):
        p = [0] * len(self.horses)
        for b in self.bets.values():
            for i, v in b.items():
                p[i] += v
        return p

    def total(self, uid):
        return sum(self.bets.get(uid, {}).values())

    async def refund_all(self):
        if self.refunded:
            return
        self.refunded = True
        for uid, b in self.bets.items():
            self.bot.get_profile(uid)["money"] += sum(b.values())
        self.bot.save_local()

    def lobby_embed(self):
        lines = [f"`{i + 1}` **{h['name']}** — **x{self.odds[i]:g}** • {h['trait']}: *{h['desc']}*"
                 for i, h in enumerate(self.horses)]
        e = discord.Embed(title="🏇 ĐUA NGỰA — MỞ CỬA CÁ ĐỘ", color=0xe67e22, description=(
            f"👑 Chủ trường đua: {self.host.mention}\n"
            f"⏳ Khoá cược <t:{self.end_ts}:R> (hoặc khi chủ bấm Chạy ngay)\n"
            f"💵 Cược **{MIN_BET:,}–{MAX_TOTAL:,}** Vàng/người • Chủ trường đua hưởng **{HOST_CUT:.0%}** tiền thua\n\n" + "\n".join(lines)))
        e.add_field(name="💰 Quỹ cược", inline=True,
                    value=f"**{sum(self.pools()):,}** Vàng • **{len(self.bets)}** người")
        e.set_footer(text="Chọn ngựa ở menu → nhập số tiền. Ngựa thắng: tiền x tỉ lệ ăn. Ngựa thua: mất cược. Coi chừng sự kiện bất ngờ!")
        return e

    def lobby_image(self):
        return ei.race_image(self.horses, [0] * len(self.horses), odds=self.odds, pools=self.pools(),
                             sub="%d người • quỹ %s" % (len(self.bets), format(sum(self.pools()), ",")),
                             footer="Chọn ngựa ở menu bên dưới để cược")


async def _is_banned(bot, uid):
    cog = bot.get_cog("AdminTools")
    return bool(cog and cog.is_banned(uid))


class BetModal(Modal):
    def __init__(self, race, idx):
        super().__init__(title=f"Cược ngựa {idx + 1}: {race.horses[idx]['name']}"[:45])
        self.race, self.idx = race, idx
        self.amount = TextInput(label=f"Số Vàng (vd 50k, 2m, all) • tỉ lệ x{race.odds[idx]:g}",
                                placeholder="50k", max_length=15)
        self.add_item(self.amount)

    async def on_submit(self, it: discord.Interaction):
        r = self.race
        if r.phase != "bet":
            return await it.response.send_message("⛔ Đã khoá cược!", ephemeral=True)
        if await _is_banned(r.bot, it.user.id):
            return await it.response.send_message("🚫 Bạn đang bị cấm dùng bot.", ephemeral=True)
        u = r.bot.get_profile(it.user.id)
        u["name"] = it.user.name
        amt = parse_bet(str(self.amount.value).strip(), u["money"])
        if amt is None or amt <= 0:
            return await it.response.send_message("❌ Số tiền không hợp lệ. Ví dụ: `50k`, `2m`, `all`.", ephemeral=True)
        amt = min(amt, MAX_TOTAL - r.total(it.user.id))
        if amt < MIN_BET:
            return await it.response.send_message(
                f"❌ Cược tối thiểu **{MIN_BET:,}**, mỗi người tối đa **{MAX_TOTAL:,}**/cuộc.", ephemeral=True)
        if amt > u["money"]:
            return await it.response.send_message(f"❌ Bạn chỉ có **{u['money']:,} Vàng**.", ephemeral=True)
        u["money"] -= amt
        b = r.bets.setdefault(it.user.id, {})
        b[self.idx] = b.get(self.idx, 0) + amt
        r.names[it.user.id] = it.user.name
        r.dirty = True
        r.bot.save_local()
        h = r.horses[self.idx]
        await it.response.send_message(
            f"✅ Đã cược **{amt:,}** vào **{self.idx + 1}. {h['name']}** (x{r.odds[self.idx]:g}). "
            f"Thắng sẽ nhận **{int(b[self.idx] * r.odds[self.idx]):,}** Vàng.", ephemeral=True)


class HorseSelect(Select):
    def __init__(self, race):
        self.race = race
        super().__init__(placeholder="🏇 Chọn ngựa để cược...", options=[
            discord.SelectOption(label=f"{i + 1}. {h['name']} — x{race.odds[i]:g}", value=str(i),
                                 description=f"{h['trait']}: {h['desc']}"[:95]) for i, h in enumerate(race.horses)])

    async def callback(self, it: discord.Interaction):
        if self.race.phase != "bet":
            return await it.response.send_message("⛔ Đã khoá cược!", ephemeral=True)
        await it.response.send_modal(BetModal(self.race, int(self.values[0])))


class RaceView(View):
    def __init__(self, race):
        super().__init__(timeout=None)
        self.race = race
        self.add_item(HorseSelect(race))

    @discord.ui.button(label="Cược của tôi", style=discord.ButtonStyle.secondary, emoji="🎫")
    async def mine(self, it: discord.Interaction, _b: Button):
        b = self.race.bets.get(it.user.id)
        if not b:
            return await it.response.send_message("Bạn chưa cược con nào.", ephemeral=True)
        lines = [f"• **{i + 1}. {self.race.horses[i]['name']}** — {v:,} → thắng nhận {int(v * self.race.odds[i]):,}"
                 for i, v in b.items()]
        await it.response.send_message("🎫 **Phiếu cược của bạn:**\n" + "\n".join(lines), ephemeral=True)

    @discord.ui.button(label="Chạy ngay", style=discord.ButtonStyle.danger, emoji="🏁")
    async def go(self, it: discord.Interaction, _b: Button):
        r = self.race
        if it.user.id != r.host.id and it.user.id not in r.bot.admin_ids:
            return await it.response.send_message("⛔ Chỉ chủ trường đua hoặc Admin mới được chạy sớm.", ephemeral=True)
        if not r.bets:
            return await it.response.send_message("⚠️ Chưa có ai cược!", ephemeral=True)
        r.start_event.set()
        await it.response.send_message("🏁 Chạy ngay!", ephemeral=True)


async def _show(race, embed, img, fname, view=None):
    kw = {"embed": embed, "view": view}
    if img is not None:
        embed.set_image(url=f"attachment://{fname}")
        kw["attachments"] = [to_file(img, fname)]
    await race.message.edit(**kw)


async def _draw(fn, *a, **k):
    if not HAS_PIL:
        return None
    try:
        return await asyncio.to_thread(fn, *a, **k)
    except Exception as e:
        print(f"⚠️ Lỗi vẽ ảnh đua ngựa: {e}")
        return None


class HorseRaceCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.command(name="duangua", aliases=["horse", "dua", "duanngua"])
    async def duangua(self, ctx):
        bot = self.bot
        is_admin = ctx.author.id in bot.admin_ids
        u = bot.get_profile(ctx.author.id)
        u["name"] = ctx.author.name
        key = f"horse{ctx.channel.id}"  # khoá riêng → không đụng game khác
        if bot.hub.get(key):
            return await ctx.send("⚠️ Kênh này đang có một cuộc đua ngựa rồi — vào cược đi!")
        left = u.get("horse_next", 0) - time.time()
        if not is_admin and left > 0:
            return await ctx.send(f"⏳ Bạn vừa mở đua ngựa rồi. Mở lại được sau <t:{int(time.time() + left)}:R> "
                                  f"(người thường: 1 cuộc / 2 giờ). Vào cược cuộc của người khác thì không giới hạn!")
        if not is_admin:
            u["horse_next"] = time.time() + CREATE_COOLDOWN
            bot.save_local()

        race = None
        try:
            horses = make_horses(random)
            odds = await asyncio.to_thread(estimate_odds, horses)
            race = Race(bot, ctx.channel, ctx.author, horses, odds)

            async def cancel_cb(reason):
                if race.phase != "done":
                    await race.refund_all()
                    await ctx.send("🛑 **Cuộc đua đã bị huỷ** — hoàn lại toàn bộ tiền cược.")

            session = bot.hub.register(key, "Đua Ngựa", ctx.channel.id, ctx.author.id, cancel_cb)
            view = RaceView(race)
            e, img = race.lobby_embed(), await _draw(race.lobby_image)
            if img is not None:
                e.set_image(url="attachment://dua_ngua.png")
                race.message = await ctx.send(embed=e, file=to_file(img, "dua_ngua.png"), view=view)
            else:
                race.message = await ctx.send(embed=e, view=view)

            while time.time() < race.end_ts and not race.start_event.is_set():
                res = await wait_or_cancel(session, race.start_event, min(15, max(0.5, race.end_ts - time.time())))
                if res == "cancel":
                    return
                if race.dirty:
                    race.dirty = False
                    await _show(race, race.lobby_embed(), await _draw(race.lobby_image), "dua_ngua.png", view)

            if not race.bets:
                race.phase = "done"
                if not is_admin:  # không ai cược → trả lại lượt mở
                    u["horse_next"] = 0
                    bot.save_local()
                await race.message.edit(content="😴 Không ai đặt cược nên cuộc đua bị huỷ.", embed=None, view=None,
                                        attachments=[])
                return

            race.phase = "run"
            await _run_race(race, session)
        finally:
            bot.hub.unregister(key)
            if race and race.phase == "run":
                race.phase = "done"


async def _run_race(race, session):
    bot = race.bot
    frames, out, ev = plan_race(race)
    last = frames[-1]
    win = winner(frames, out)
    wodds = race.odds[win] if win is not None else 0
    order = sorted(range(len(last)), key=lambda i: (i in out, -last[i]))  # ngựa bị loại / chết xếp cuối
    pools = race.pools()
    ev_text = f"**{ev[0]}**\n{ev[1]}" if ev else ""

    idxs = sorted({round(k * (len(frames) - 1) / RACE_FRAMES) for k in range(1, RACE_FRAMES + 1)})
    fell = lambda fi: {i for i, s in out.items() if frames[fi][i] >= s or fi == len(frames) - 1}  # ngựa đã gục ở ảnh fi
    start = next((n for n, fi in enumerate(idxs) if fell(fi)), (len(idxs) + 1) // 2)  # sự kiện nổ ra khi ngựa đầu tiên gục
    for n, fi in enumerate(idxs):
        if session.cancelled:
            return
        final = fi == len(frames) - 1
        img = await _draw(ei.race_image, race.horses, frames[fi], ranks=order if final else None, frame=n * 1.3,
                          sub=f"quỹ {sum(pools):,}",
                          footer=("VỀ ĐÍCH!" if win is not None else "KHÔNG AI VỀ ĐÍCH!") if final else "Đang đua...",
                          event=(ev[2], n - start, ev[3]) if ev and n >= start else None, out=fell(fi))
        e = discord.Embed(title="🏇 ĐUA NGỰA — ĐANG DIỄN RA" if not final else "🏆 KẾT QUẢ ĐUA NGỰA", color=0xe67e22,
                          description=ev_text if ev and n >= start else None)
        await _show(race, e, img, "dua_ngua.png")
        if not final:
            await asyncio.sleep(3.0)

    # ---- trả thưởng ----
    if session.cancelled or race.refunded:
        return
    race.phase = "done"
    w = race.horses[win] if win is not None else None
    winners, losers, lines = 0, 0, []
    for uid, b in race.bets.items():
        u = bot.get_profile(uid)
        stake = sum(b.values())
        pay = int(b.get(win, 0) * wodds)
        u["money"] += pay
        u["horse_games"] = u.get("horse_games", 0) + 1
        u["horse_profit"] = u.get("horse_profit", 0) + pay - stake
        if pay:
            winners += 1
            u["horse_wins"] = u.get("horse_wins", 0) + 1
            bot.money_src[uid] = (f"Đua ngựa · thắng cược ngựa {w['name']} x{wodds:g}", time.time())
            lines.append((pay - stake, f"💰 **{race.names[uid]}** cược {stake:,} → nhận **{pay:,}** (lãi {pay - stake:+,})"))
        else:
            losers += 1
    lost = sum(v for b in race.bets.values() for i, v in b.items() if i != win)
    cut = int(lost * HOST_CUT)
    if cut:
        hu = bot.get_profile(race.host.id)
        hu["money"] += cut
        hu["horse_host_income"] = hu.get("horse_host_income", 0) + cut
        bot.money_src[race.host.id] = (f"Đua ngựa · {HOST_CUT:.0%} tiền thua (chủ trường đua)", time.time())
    bot.save_local()

    lines.sort(key=lambda x: -x[0])
    podium = "\n".join(f"{['🥇', '🥈', '🥉'][k]} **{race.horses[i]['name']}** (ngựa {i + 1})"
                       for k, i in enumerate(order[:3]) if i not in out)
    title = (f"🏆 NGỰA SỐ {win + 1} — {w['name'].upper()} CHIẾN THẮNG!" if w
             else "☢️ KHÔNG AI VỀ ĐÍCH — NHÀ CÁI ĂN HẾT!")
    e = discord.Embed(title=title, color=0x2ecc71 if w else 0xe74c3c, description=(
        (f"{ev_text}\n\n" if ev else "")
        + (f"{podium}\n\n" if podium else "")
        + "🎯 " + (f"Tỉ lệ ăn **x{wodds:g}** • " if w else "") + f"Quỹ cược **{sum(pools):,}** Vàng\n"
        f"✅ **{winners}** người trúng • ❌ **{losers}** người mất cược\n"
        + (f"👑 Chủ trường đua {race.host.mention} hưởng **{HOST_CUT:.0%}** tiền thua: **+{cut:,}**\n" if cut else "")
        + "\n"
        + ("\n".join(t for _, t in lines[:10]) if lines else "😭 *Không ai chọn trúng — nhà cái ăn hết!*")))
    e.set_footer(text="!duangua để mở cuộc mới • !hoso xem ví")
    final_img = await _draw(ei.race_image, race.horses, last, ranks=order, sub=f"quỹ {sum(pools):,}", out=out,
                            footer=f"Ngựa số {win + 1} - {w['name']} thắng! x{wodds:g}" if w else "Không ai về đích!")
    await _show(race, e, final_img, "dua_ngua.png")


async def setup(bot):
    if not hasattr(bot, "money_src"):
        bot.money_src = {}
    await bot.add_cog(HorseRaceCog(bot))
