"""
pet_game.py — 🐾 Nuôi Thú Cưng & Thám Hiểm

Lệnh:  !thucung (pet, tc)          — mở chuồng: mua trứng, cho ăn, thám hiểm, nâng cấp, chợ
       !chothu                      — mở thẳng Chợ Thú
       !banthu <số #> <giá>         — đăng bán nhanh (vd !banthu 3 50m)

Vòng chơi: mua trứng → ấp (10 phút – 3 giờ) → nở ra thú có độ hiếm → cho ăn lên cấp
→ cử đi thám hiểm 1–12 giờ → về nhận vàng. Thú hiếm + cấp cao + đồ nâng cấp = nhiều vàng hơn.
Mỗi ngày có 1 trứng thường miễn phí. Thú bán được cho nhau (thuế chợ 5% — vàng biến mất khỏi game).

Dữ liệu nằm trong hồ sơ người chơi (pets, pet_eggs, pet_up, pet_listings...) nên tự được backup cùng DB.
Thời gian lưu bằng mốc timestamp → bot restart không mất tiến độ ấp trứng / thám hiểm.
"""
import asyncio
import random
import string
import time

import discord
from discord.ext import commands
from discord.ui import View, Select, Button, Modal, TextInput

from game_hub import IDLE_TIMEOUT
from game_images import HAS_PIL, to_file
import pet_images as PI

SP = PI.SPECIES
BASE_SLOTS, EGG_SLOTS, MAX_LV = 5, 3, 30
MARKET_TAX = 0.05                        # thuế khi bán — nơi tiêu vàng của chợ
PRICE_MIN, PRICE_MAX, MAX_LISTINGS = 10_000, 5_000_000_000, 5

# (tên, giá, XP)
FOODS = {"quy": ("🍪 Bánh Quy", 20_000, 50), "thit": ("🍖 Thịt Nướng", 100_000, 300),
         "trai": ("🍎 Trái Thần", 500_000, 2000)}
# (tên, giây đi, vàng gốc, rủi ro về tay trắng)
DESTS = {"rung": ("🌲 Rừng Rậm", 3600, 25_000, 0.05), "hang": ("🕳️ Hang Động Pha Lê", 3 * 3600, 100_000, 0.10),
         "samac": ("🏜️ Sa Mạc Cổ Đại", 6 * 3600, 260_000, 0.15), "dao": ("🏝️ Đảo Thần Bí", 12 * 3600, 650_000, 0.22)}
# (tên, mô tả mỗi cấp, giá cơ bản, cấp tối đa) — giá cấp k = giá * (k+1)^2
UPGRADES = {"balo": ("🎒 Balo Thám Hiểm", "+8% vàng", 2_000_000, 5),
            "laban": ("🧭 La Bàn Cổ", "-6% thời gian đi", 3_000_000, 5),
            "bua": ("🍀 Bùa May Mắn", "-2% rủi ro, +3% kho báu x2", 2_500_000, 5),
            "chuong": ("🏠 Mở Rộng Chuồng", "+2 chỗ nuôi", 5_000_000, 5)}


# ==========================================
# LOGIC THUẦN (không đụng Discord → dễ test)
# ==========================================
def xp_need(lv):
    return int(80 * lv ** 1.5)


def upgrade_cost(code, lv):
    return UPGRADES[code][2] * (lv + 1) ** 2


def today():
    return int((time.time() + 7 * 3600) // 86400)   # đổi ngày theo giờ Việt Nam


def fmt_dur(sec):
    sec = max(0, int(sec))
    h, m = sec // 3600, (sec % 3600) // 60
    return f"{h}g {m:02d}p" if h else f"{m}p {sec % 60:02d}s" if m < 5 else f"{m}p"


def parse_gold(text):
    """'50k' '1.5m' '2b' '3tỷ' '120000' → int | None."""
    t = str(text).lower().replace(",", "").replace(" ", "")
    mult = 1
    for suf, m in (("tỷ", 10**9), ("ty", 10**9), ("tr", 10**6), ("k", 10**3), ("m", 10**6), ("b", 10**9)):
        if t.endswith(suf):
            t, mult = t[:-len(suf)], m
            break
    try:
        v = float(t) * mult
    except ValueError:
        return None
    return int(v) if v == v and 0 < v < 10**13 else None


def pstate(u):
    for k, v in (("pets", []), ("pet_eggs", []), ("pet_up", {}), ("pet_seq", 0), ("pet_free", 0),
                 ("pet_listings", []), ("pet_msgs", [])):
        u.setdefault(k, v)
    return u


def slots(u):
    return BASE_SLOTS + 2 * u["pet_up"].get("chuong", 0)


def find_pet(u, pid):
    return next((p for p in u["pets"] if p["id"] == pid), None)


def is_away(p):
    return bool(p.get("away"))


def hatch(u, egg_code):
    odds = PI.EGGS[egg_code]["odds"]
    r = random.choices(list(odds), list(odds.values()))[0]
    sp = random.choice([c for c, s in SP.items() if s["r"] == r])
    u["pet_seq"] += 1
    pet = {"id": u["pet_seq"], "sp": sp, "lv": 1, "xp": 0, "away": None}
    u["pets"].append(pet)
    return pet


def add_xp(pet, n):
    """Cộng XP, trả số cấp đã lên."""
    gained = 0
    if pet["lv"] >= MAX_LV:
        return 0
    pet["xp"] += n
    while pet["lv"] < MAX_LV and pet["xp"] >= xp_need(pet["lv"]):
        pet["xp"] -= xp_need(pet["lv"])
        pet["lv"] += 1
        gained += 1
    if pet["lv"] >= MAX_LV:
        pet["xp"] = 0
    return gained


def roll_trip(pet, dest, up, rng=random):
    """→ (vàng, 'ok' | 'treasure' | 'fail')."""
    _, _, base, risk = DESTS[dest]
    if rng.random() < max(0.0, risk - 0.02 * up.get("bua", 0)):
        return 0, "fail"
    mult = PI.RARITY[SP[pet["sp"]]["r"]][2]
    gold = base * mult * (1 + 0.04 * (pet["lv"] - 1)) * (1 + 0.08 * up.get("balo", 0)) * rng.uniform(0.85, 1.25)
    if rng.random() < 0.08 + 0.03 * up.get("bua", 0):
        return int(gold * 2), "treasure"
    return int(gold), "ok"


def trip_seconds(dest, up):
    return int(DESTS[dest][1] * (1 - 0.06 * up.get("laban", 0)))


def pet_status(p, now):
    a = p.get("away")
    if not a:
        return "Sẵn sàng", True
    if a["end"] <= now:
        return "Đã về — thu hoạch", True
    return f"Đi {fmt_dur(a['end'] - now)}", False


def all_listings(db):
    return [(uid, L) for uid, pu in db.items() if isinstance(pu, dict) for L in pu.get("pet_listings", [])]


# ==========================================
# COG
# ==========================================
class PetCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    def prof(self, uid):
        return pstate(self.bot.get_profile(uid))

    # ---------- thao tác có đụng dữ liệu (đồng bộ: không await giữa kiểm tra và ghi) ----------
    def do_buy_egg(self, uid, code):
        u, e = self.prof(uid), PI.EGGS[code]
        if len(u["pet_eggs"]) >= EGG_SLOTS:
            return f"❌ Lò ấp đầy ({EGG_SLOTS} trứng). Nở trứng xong rồi mua tiếp."
        if u["money"] < e["cost"]:
            return f"❌ Cần **{e['cost']:,} Vàng** (bạn có {u['money']:,})."
        u["money"] -= e["cost"]
        u["pet_eggs"].append({"t": code, "ready": time.time() + e["secs"]})
        self.bot.save_local()
        return f"🥚 Đã đặt **{e['name']}** vào lò ấp — nở sau **{fmt_dur(e['secs'])}**. Còn {u['money']:,} Vàng."

    def do_free_egg(self, uid):
        u = self.prof(uid)
        if u["pet_free"] == today():
            return "⏳ Hôm nay bạn nhận trứng miễn phí rồi — mai quay lại nhé!"
        if len(u["pet_eggs"]) >= EGG_SLOTS:
            return "❌ Lò ấp đầy, nở trứng trước đã."
        u["pet_free"] = today()
        u["pet_eggs"].append({"t": "thuong", "ready": time.time() + PI.EGGS["thuong"]["secs"]})
        self.bot.save_local()
        return "🎁 Nhận **Trứng Thường miễn phí** hôm nay! Nở sau 10 phút."

    def do_hatch_ready(self, uid):
        """→ (list[pet mới], thông báo lỗi hoặc None)."""
        u, now, born, err = self.prof(uid), time.time(), [], None
        for egg in list(u["pet_eggs"]):
            if egg["ready"] > now:
                continue
            if len(u["pets"]) >= slots(u):
                err = f"🏠 Chuồng đầy ({slots(u)} chỗ) — bán bớt thú hoặc nâng cấp chuồng."
                break
            u["pet_eggs"].remove(egg)
            born.append(hatch(u, egg["t"]))
        if born:
            self.bot.save_local()
        return born, err

    def do_feed(self, uid, pid, food):
        u = self.prof(uid)
        p = find_pet(u, pid)
        name, cost, xp = FOODS[food]
        if p is None:
            return "❌ Không tìm thấy thú này."
        if p["lv"] >= MAX_LV:
            return "✨ Thú đã đạt cấp tối đa!"
        if u["money"] < cost:
            return f"❌ Cần **{cost:,} Vàng** (bạn có {u['money']:,})."
        u["money"] -= cost
        up = add_xp(p, xp)
        self.bot.save_local()
        nm = SP[p["sp"]]["name"]
        extra = f" 🆙 **Lên cấp {p['lv']}!**" if up else ""
        return f"{name} → **{nm}** +{xp} XP.{extra} (Cấp {p['lv']}, còn {u['money']:,} Vàng)"

    def do_dispatch(self, uid, pids, dest):
        u, up, now = self.prof(uid), self.prof(uid)["pet_up"], time.time()
        pets = [find_pet(u, i) for i in pids]
        if not pets or any(p is None or is_away(p) for p in pets):
            return "❌ Có thú đang đi thám hiểm hoặc không tồn tại."
        secs = trip_seconds(dest, up)
        for p in pets:
            p["away"] = {"d": dest, "end": now + secs}
        self.bot.save_local()
        return f"🧭 **{len(pets)} thú** lên đường tới **{DESTS[dest][0]}** — về sau **{fmt_dur(secs)}**."

    def do_collect(self, uid):
        """→ (rows, total). rows: (code, lv, vàng, kết_quả)."""
        u, now, rows, total, last = self.prof(uid), time.time(), [], 0, None
        for p in u["pets"]:
            a = p.get("away")
            if not a or a["end"] > now:
                continue
            gold, res = roll_trip(p, a["d"], u["pet_up"])
            hours = DESTS[a["d"]][1] // 3600
            add_xp(p, hours * (15 if res == "fail" else 30))
            p["away"] = None
            total += gold
            last = a["d"]
            rows.append((p["sp"], p["lv"], gold, res))
        if rows:
            u["money"] += total
            u["pet_trips"] = u.get("pet_trips", 0) + len(rows)
            u["pet_gold"] = u.get("pet_gold", 0) + total
            self.bot.money_src[int(uid)] = (f"Thú Cưng · thám hiểm {DESTS[last][0]}", time.time())
            self.bot.save_local()
        return rows, total, last

    def do_upgrade(self, uid, code):
        u = self.prof(uid)
        name, desc, _, mx = UPGRADES[code]
        lv = u["pet_up"].get(code, 0)
        if lv >= mx:
            return f"✨ **{name}** đã tối đa."
        cost = upgrade_cost(code, lv)
        if u["money"] < cost:
            return f"❌ Cần **{cost:,} Vàng** (bạn có {u['money']:,})."
        u["money"] -= cost
        u["pet_up"][code] = lv + 1
        self.bot.save_local()
        return f"🆙 **{name}** lên **cấp {lv + 1}/{mx}** ({desc} mỗi cấp). Còn {u['money']:,} Vàng."

    def do_list(self, uid, pid, price):
        u = self.prof(uid)
        p = find_pet(u, pid)
        if p is None:
            return "❌ Không có thú mang số # đó."
        if is_away(p):
            return "❌ Thú đang thám hiểm — chờ nó về đã."
        if not PRICE_MIN <= price <= PRICE_MAX:
            return f"❌ Giá phải từ **{PRICE_MIN:,}** đến **{PRICE_MAX:,}** Vàng."
        if len(u["pet_listings"]) >= MAX_LISTINGS:
            return f"❌ Tối đa {MAX_LISTINGS} thú đang rao bán."
        used = {L["lid"] for _, L in all_listings(self.bot.db)}
        lid = next(x for x in ("".join(random.choices(string.ascii_lowercase + string.digits, k=4)) for _ in iter(int, 1))
                   if x not in used)
        u["pets"].remove(p)
        u["pet_listings"].append({"lid": lid, "pet": p, "price": price})
        self.bot.save_local()
        return (f"🏪 Đã rao bán **{SP[p['sp']]['name']}** Cấp {p['lv']} giá **{price:,}** "
                f"(người bán nhận {int(price * (1 - MARKET_TAX)):,} sau thuế {MARKET_TAX:.0%}). Mã `{lid}`.")

    def do_unlist(self, uid, lid):
        u = self.prof(uid)
        L = next((x for x in u["pet_listings"] if x["lid"] == lid), None)
        if L is None:
            return "❌ Tin rao này không còn (có thể đã bán)."
        if len(u["pets"]) >= slots(u):
            return "🏠 Chuồng đầy, không có chỗ nhận thú về."
        u["pet_listings"].remove(L)
        u["pet_seq"] += 1
        L["pet"]["id"] = u["pet_seq"]
        u["pets"].append(L["pet"])
        self.bot.save_local()
        return f"↩️ Đã gỡ **{SP[L['pet']['sp']]['name']}** về chuồng."

    def do_buy(self, uid, lid):
        u = self.prof(uid)
        hit = next(((sid, L) for sid, L in all_listings(self.bot.db) if L["lid"] == lid), None)
        if hit is None:
            return "❌ Thú này vừa được bán hoặc gỡ."
        sid, L = hit
        if sid == str(uid):
            return "❌ Không tự mua thú của mình."
        if u["money"] < L["price"]:
            return f"❌ Cần **{L['price']:,} Vàng** (bạn có {u['money']:,})."
        if len(u["pets"]) >= slots(u):
            return f"🏠 Chuồng đầy ({slots(u)} chỗ)."
        seller = self.prof(sid)
        net = int(L["price"] * (1 - MARKET_TAX))
        u["money"] -= L["price"]
        seller["money"] += net
        seller["pet_listings"].remove(L)
        u["pet_seq"] += 1
        L["pet"]["id"] = u["pet_seq"]
        u["pets"].append(L["pet"])
        nm = SP[L["pet"]["sp"]]["name"]
        seller["pet_msgs"].append(f"💰 **{nm}** Cấp {L['pet']['lv']} đã bán — nhận **{net:,} Vàng** (sau thuế).")
        self.bot.money_src[int(sid)] = (f"Thú Cưng · bán {nm}", time.time())
        self.bot.save_local()
        return f"🛒 Đã mua **{nm}** Cấp {L['pet']['lv']} giá **{L['price']:,}**. Còn {u['money']:,} Vàng."

    # ---------- hiển thị ----------
    async def main_view(self, user):
        """→ (embed, file|None) cho màn hình chuồng chính."""
        u, now = self.prof(user.id), time.time()
        pets = []
        for p in u["pets"]:
            st, ready = pet_status(p, now)
            xr = 1.0 if p["lv"] >= MAX_LV else p["xp"] / xp_need(p["lv"])
            pets.append((p["sp"], p["lv"], xr, st, ready, p["id"]))
        eggs = [(e["t"], 1 - max(0, e["ready"] - now) / PI.EGGS[e["t"]]["secs"], e["ready"] <= now) for e in u["pet_eggs"]]
        e = discord.Embed(title="🐾 NUÔI THÚ CƯNG & THÁM HIỂM", color=0xffc45a)
        ups = " • ".join(f"{UPGRADES[c][0].split(' ', 1)[0]} {u['pet_up'].get(c, 0)}" for c in UPGRADES)
        free = "🎁 **Trứng miễn phí hôm nay đang chờ bạn!**" if u["pet_free"] != today() else "Trứng miễn phí: đã nhận hôm nay."
        e.description = (f"💰 **{u['money']:,} Vàng** • 🏠 {len(u['pets'])}/{slots(u)} thú • 🥚 {len(u['pet_eggs'])}/{EGG_SLOTS} trứng\n"
                         f"{free}\nNâng cấp: {ups}")
        if u["pet_msgs"]:
            e.add_field(name="Tin mới", value="\n".join(u["pet_msgs"][-5:])[:1000], inline=False)
            u["pet_msgs"].clear()
            self.bot.save_local()
        if u["pet_listings"]:
            e.add_field(name="Đang rao bán", value="\n".join(
                f"`{L['lid']}` {SP[L['pet']['sp']]['name']} Cấp {L['pet']['lv']} — {L['price']:,}" for L in u["pet_listings"]), inline=False)
        e.set_footer(text=f"{user.display_name} • bảng tự đóng sau 5 phút không bấm")
        if HAS_PIL:
            try:
                img = await asyncio.to_thread(PI.pet_roster, pets, eggs, slots(u), u["money"])
                e.set_image(url="attachment://chuong.png")
                return e, to_file(img, "chuong.png")
            except Exception as ex:
                print(f"⚠️ Lỗi vẽ chuồng thú: {ex}")
        e.add_field(name="Thú của bạn", value="\n".join(
            f"`#{p[5]}` {SP[p[0]]['name']} Cấp {p[1]} — {p[3]}" for p in pets) or "Chưa có thú.", inline=False)
        return e, None

    async def open_hub(self, ctx):
        e, f = await self.main_view(ctx.author)
        view = PetHub(self, ctx.author)
        kw = {"file": f} if f else {}
        view.message = await ctx.send(embed=e, view=view, **kw)

    # ---------- lệnh ----------
    @commands.command(name="thucung", aliases=["pet", "pets", "tc"])
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def thucung(self, ctx):
        self.bot.get_profile(ctx.author.id)["name"] = ctx.author.name
        await self.open_hub(ctx)

    @commands.command(name="chothu", aliases=["petmarket", "chopet"])
    async def chothu(self, ctx):
        view = MarketView(self, ctx.author)
        await ctx.send(embed=view.embed(), view=view)

    @commands.command(name="banthu", aliases=["sellpet"])
    async def banthu(self, ctx, pid: int = None, price: str = None):
        v = parse_gold(price) if price else None
        if pid is None or v is None:
            return await ctx.send("Cách dùng: `!banthu <số #> <giá>` — ví dụ `!banthu 3 50m`.")
        await ctx.send(self.do_list(ctx.author.id, pid, v))


# ==========================================
# GIAO DIỆN
# ==========================================
class OwnedView(View):
    """View chỉ chủ nhân bấm được, tự đóng sau 5 phút không thao tác."""
    def __init__(self, cog, user):
        super().__init__(timeout=IDLE_TIMEOUT)
        self.cog, self.user, self.message = cog, user, None

    async def interaction_check(self, interaction):
        if interaction.user.id != self.user.id:
            await interaction.response.send_message("❌ Đây không phải chuồng của bạn! Gõ `!thucung` để mở chuồng riêng.", ephemeral=True)
            return False
        return True

    async def on_timeout(self):
        if self.message:
            try:
                await self.message.edit(view=None)
            except discord.HTTPException:
                pass


class PetHub(OwnedView):
    @discord.ui.button(label="Trứng", style=discord.ButtonStyle.success, emoji="🥚", row=0)
    async def b_egg(self, interaction, button):
        v = EggView(self.cog, self.user)
        await interaction.response.send_message(embed=v.embed(), view=v, ephemeral=True)

    @discord.ui.button(label="Cho ăn", style=discord.ButtonStyle.primary, emoji="🍖", row=0)
    async def b_feed(self, interaction, button):
        v = FeedView(self.cog, self.user)
        if not v.has_pets:
            return await interaction.response.send_message("Bạn chưa có thú nào cần cho ăn.", ephemeral=True)
        await interaction.response.send_message(embed=v.embed(), view=v, ephemeral=True)

    @discord.ui.button(label="Thám hiểm", style=discord.ButtonStyle.primary, emoji="🧭", row=0)
    async def b_explore(self, interaction, button):
        v = ExploreView(self.cog, self.user)
        await interaction.response.send_message(embed=v.embed(), view=v, ephemeral=True)

    @discord.ui.button(label="Nâng cấp", style=discord.ButtonStyle.secondary, emoji="🛒", row=1)
    async def b_up(self, interaction, button):
        v = UpgradeView(self.cog, self.user)
        await interaction.response.send_message(embed=v.embed(), view=v, ephemeral=True)

    @discord.ui.button(label="Chợ thú", style=discord.ButtonStyle.secondary, emoji="🏪", row=1)
    async def b_market(self, interaction, button):
        v = MarketView(self.cog, self.user)
        await interaction.response.send_message(embed=v.embed(), view=v, ephemeral=True)

    @discord.ui.button(label="Làm mới", style=discord.ButtonStyle.secondary, emoji="🔄", row=1)
    async def b_refresh(self, interaction, button):
        await interaction.response.defer()
        e, f = await self.cog.main_view(self.user)
        await interaction.edit_original_response(embed=e, attachments=[f] if f else [], view=self)


class EggView(OwnedView):
    def __init__(self, cog, user):
        super().__init__(cog, user)
        sel = Select(placeholder="Mua trứng để ấp...", options=[
            discord.SelectOption(label=f"{e['name']} • {e['cost']:,} Vàng", value=c, description=f"Ấp {fmt_dur(e['secs'])}")
            for c, e in PI.EGGS.items()])
        sel.callback = self.buy
        self.add_item(sel)

    def embed(self):
        lines = []
        for c, e in PI.EGGS.items():
            odds = " • ".join(f"{PI.RARITY[r][0]} {w}%" for r, w in e["odds"].items())
            lines.append(f"**{e['name']}** — {e['cost']:,} Vàng, ấp {fmt_dur(e['secs'])}\n└ {odds}")
        return discord.Embed(title="🥚 CỬA HÀNG TRỨNG", color=0x7fd1ae, description="\n\n".join(lines))

    async def buy(self, interaction):
        await interaction.response.send_message(self.cog.do_buy_egg(self.user.id, interaction.data["values"][0]), ephemeral=True)

    @discord.ui.button(label="Nhận trứng miễn phí hôm nay", style=discord.ButtonStyle.success, emoji="🎁", row=1)
    async def free(self, interaction, button):
        await interaction.response.send_message(self.cog.do_free_egg(self.user.id), ephemeral=True)

    @discord.ui.button(label="Nở trứng đã sẵn sàng", style=discord.ButtonStyle.primary, emoji="🐣", row=1)
    async def hatch_btn(self, interaction, button):
        born, err = self.cog.do_hatch_ready(self.user.id)
        if not born:
            return await interaction.response.send_message(err or "⏳ Chưa có trứng nào nở — xem % ấp ở màn chuồng (🔄 Làm mới).", ephemeral=True)
        await interaction.response.defer(ephemeral=True)
        for p in born:
            sp, rar = SP[p["sp"]], PI.RARITY[SP[p["sp"]]["r"]][0]
            e = discord.Embed(title=f"🐣 Nở ra {sp['name']} ({rar})!", color=0xffc45a)
            kw = {}
            if HAS_PIL:
                try:
                    e.set_image(url="attachment://tho.png")
                    kw["file"] = to_file(await asyncio.to_thread(PI.pet_card, p["sp"]), "tho.png")
                except Exception as ex:
                    print(f"⚠️ Lỗi vẽ thẻ thú: {ex}")
            await interaction.followup.send(embed=e, ephemeral=True, **kw)
            if sp["r"] in ("L", "M"):  # khoe cả kênh
                try:
                    await interaction.channel.send(f"🎉 {self.user.mention} vừa ấp ra **{sp['name']}** — độ hiếm **{rar}**!")
                except discord.HTTPException:
                    pass
        if err:
            await interaction.followup.send(err, ephemeral=True)


class FeedView(OwnedView):
    def __init__(self, cog, user):
        super().__init__(cog, user)
        self.pid = None
        u = cog.prof(user.id)
        opts = [discord.SelectOption(label=f"#{p['id']} {SP[p['sp']]['name']} • Cấp {p['lv']}"[:100], value=str(p["id"]))
                for p in u["pets"] if p["lv"] < MAX_LV][:25]
        self.has_pets = bool(opts)
        if opts:
            sel = Select(placeholder="Chọn thú muốn cho ăn", options=opts)
            sel.callback = self.pick
            self.add_item(sel)
            for code, (name, cost, xp) in FOODS.items():
                b = Button(label=f"{name} {cost:,} (+{xp} XP)"[:80], style=discord.ButtonStyle.primary, row=1)
                b.callback = self.make_feed(code)
                self.add_item(b)

    def embed(self):
        return discord.Embed(title="🍖 CHO ĂN", color=0xe98a4f, description=(
            "Chọn thú rồi bấm món ăn. Cấp tối đa **30**; mỗi cấp cần nhiều XP hơn cấp trước.\n"
            + "\n".join(f"{n} — {c:,} Vàng → +{x} XP" for n, c, x in FOODS.values())))

    async def pick(self, interaction):
        self.pid = int(interaction.data["values"][0])
        p = find_pet(self.cog.prof(self.user.id), self.pid)
        need = "" if p is None else f" — cần {xp_need(p['lv']) - p['xp']:,} XP để lên cấp {p['lv'] + 1}"
        await interaction.response.send_message(f"Đã chọn **#{self.pid}**{need}.", ephemeral=True)

    def make_feed(self, food):
        async def cb(interaction):
            if self.pid is None:
                return await interaction.response.send_message("Chọn thú trước đã.", ephemeral=True)
            await interaction.response.send_message(self.cog.do_feed(self.user.id, self.pid, food), ephemeral=True)
        return cb


class ExploreView(OwnedView):
    def __init__(self, cog, user):
        super().__init__(cog, user)
        self.dest, self.pids = "rung", []
        u = cog.prof(user.id)
        d = Select(placeholder="Chọn điểm đến (mặc định: Rừng Rậm)", options=[
            discord.SelectOption(label=f"{n} • {fmt_dur(trip_seconds(c, u['pet_up']))} • ~{base:,}", value=c,
                                 description=f"Rủi ro về tay trắng {max(0, risk - 0.02 * u['pet_up'].get('bua', 0)):.0%}")
            for c, (n, _, base, risk) in DESTS.items()])
        d.callback = self.pick_dest
        self.add_item(d)
        idle = [p for p in u["pets"] if not is_away(p)][:25]
        if idle:
            s = Select(placeholder="Chọn thú đi (nhiều con cũng được)", min_values=1, max_values=len(idle), options=[
                discord.SelectOption(label=f"#{p['id']} {SP[p['sp']]['name']} • Cấp {p['lv']}"[:100], value=str(p["id"]))
                for p in idle])
            s.callback = self.pick_pets
            self.add_item(s)

    def embed(self):
        return discord.Embed(title="🧭 THÁM HIỂM", color=0x4fa3e9, description=(
            "Chọn điểm đến + thú rồi bấm **Xuất phát**. Về đúng giờ thì bấm **Thu hoạch**.\n"
            "Thú hiếm, cấp cao, Balo và Bùa may mắn cho nhiều vàng hơn. Đi hụt chỉ mất công, không mất thú.\n\n"
            + "\n".join(f"**{n}** — {fmt_dur(s)}, ~{b:,} Vàng cho thú Thường cấp 1" for n, s, b, _ in DESTS.values())))

    async def pick_dest(self, interaction):
        self.dest = interaction.data["values"][0]
        await interaction.response.send_message(f"Điểm đến: **{DESTS[self.dest][0]}**.", ephemeral=True)

    async def pick_pets(self, interaction):
        self.pids = [int(x) for x in interaction.data["values"]]
        await interaction.response.send_message(f"Đã chọn **{len(self.pids)}** thú.", ephemeral=True)

    @discord.ui.button(label="Xuất phát", style=discord.ButtonStyle.success, emoji="🚀", row=2)
    async def go(self, interaction, button):
        if not self.pids:
            return await interaction.response.send_message("Chọn thú trước đã.", ephemeral=True)
        await interaction.response.send_message(self.cog.do_dispatch(self.user.id, self.pids, self.dest), ephemeral=True)
        self.pids = []

    @discord.ui.button(label="Thu hoạch", style=discord.ButtonStyle.primary, emoji="💰", row=2)
    async def collect(self, interaction, button):
        await interaction.response.defer(ephemeral=True)
        rows, total, last = self.cog.do_collect(self.user.id)
        if not rows:
            return await interaction.followup.send("Chưa có thú nào về tới nơi.", ephemeral=True)
        u = self.cog.prof(self.user.id)
        e = discord.Embed(title="💰 THÁM HIỂM VỀ", color=0xffc45a,
                          description=f"Nhận **+{total:,} Vàng** — số dư **{u['money']:,}**.")
        kw = {}
        if HAS_PIL:
            try:
                e.set_image(url="attachment://ketqua.png")
                kw["file"] = to_file(await asyncio.to_thread(PI.expedition_result, DESTS[last][0], rows, total), "ketqua.png")
            except Exception as ex:
                print(f"⚠️ Lỗi vẽ kết quả thám hiểm: {ex}")
        if not kw:
            e.add_field(name="Chi tiết", value="\n".join(f"{SP[c]['name']} Cấp {l}: +{g:,}" for c, l, g, _ in rows)[:1000])
        await interaction.followup.send(embed=e, ephemeral=True, **kw)


class UpgradeView(OwnedView):
    def __init__(self, cog, user):
        super().__init__(cog, user)
        u = cog.prof(user.id)
        sel = Select(placeholder="Chọn món muốn nâng cấp", options=[
            discord.SelectOption(
                label=f"{n} • cấp {u['pet_up'].get(c, 0)}/{mx}"[:100], value=c,
                description=(f"{desc} • giá {upgrade_cost(c, u['pet_up'].get(c, 0)):,}" if u["pet_up"].get(c, 0) < mx else "Đã tối đa")[:100])
            for c, (n, desc, _, mx) in UPGRADES.items()])
        sel.callback = self.buy
        self.add_item(sel)

    def embed(self):
        return discord.Embed(title="🛒 ĐỒ NÂNG CẤP", color=0xb08cff, description="\n".join(
            f"**{n}** — {d} mỗi cấp • tối đa {mx} cấp • giá cấp k: {b:,} × (k+1)²" for n, d, b, mx in UPGRADES.values()))

    async def buy(self, interaction):
        await interaction.response.send_message(self.cog.do_upgrade(self.user.id, interaction.data["values"][0]), ephemeral=True)


class SellModal(Modal, title="Đăng bán thú"):
    pid = TextInput(label="Số # của thú (xem ở màn chuồng)", max_length=6)
    price = TextInput(label="Giá bán (vd 500k, 5m, 1.5b)", max_length=14)

    def __init__(self, cog):
        super().__init__()
        self.cog = cog

    async def on_submit(self, interaction):
        v = parse_gold(self.price.value)
        if not self.pid.value.strip().isdigit() or v is None:
            return await interaction.response.send_message("❌ Số # hoặc giá không hợp lệ.", ephemeral=True)
        await interaction.response.send_message(self.cog.do_list(interaction.user.id, int(self.pid.value), v), ephemeral=True)


class MarketView(OwnedView):
    def __init__(self, cog, user):
        super().__init__(cog, user)
        self.lid = None
        mine = str(user.id)
        self.rows = sorted(all_listings(cog.bot.db), key=lambda x: x[1]["price"])[:25]
        if self.rows:
            sel = Select(placeholder="Chọn thú muốn mua", options=[
                discord.SelectOption(
                    label=f"{SP[L['pet']['sp']]['name']} Cấp {L['pet']['lv']} • {L['price']:,}"[:100], value=L["lid"],
                    description=f"{PI.RARITY[SP[L['pet']['sp']]['r']][0]} • người bán {cog.bot.db[sid].get('name', '?')}"[:100])
                for sid, L in self.rows if sid != mine] or [discord.SelectOption(label="(chỉ có tin của bạn)", value="-")])
            sel.callback = self.pick
            self.add_item(sel)
        own = cog.prof(user.id)["pet_listings"]
        if own:
            sel2 = Select(placeholder="Gỡ thú đang rao bán của bạn", row=1, options=[
                discord.SelectOption(label=f"`{L['lid']}` {SP[L['pet']['sp']]['name']} • {L['price']:,}"[:100], value=L["lid"])
                for L in own])
            sel2.callback = self.unlist
            self.add_item(sel2)

    def embed(self):
        e = discord.Embed(title="🏪 CHỢ THÚ", color=0xe9c44f)
        e.description = (f"Thuế bán **{MARKET_TAX:.0%}**. Rao tối đa {MAX_LISTINGS} thú, giá {PRICE_MIN:,} – {PRICE_MAX:,}.\n\n"
                         + ("\n".join(f"`{L['lid']}` **{SP[L['pet']['sp']]['name']}** Cấp {L['pet']['lv']} "
                                      f"({PI.RARITY[SP[L['pet']['sp']]['r']][0]}) — **{L['price']:,}**" for _, L in self.rows[:15])
                            or "Chưa có ai rao bán. Hãy là người đầu tiên!"))
        return e

    async def pick(self, interaction):
        self.lid = interaction.data["values"][0]
        await interaction.response.send_message("Đã chọn — bấm **Mua** để chốt." if self.lid != "-" else "Chưa có tin của người khác.", ephemeral=True)

    async def unlist(self, interaction):
        await interaction.response.send_message(self.cog.do_unlist(self.user.id, interaction.data["values"][0]), ephemeral=True)

    @discord.ui.button(label="Mua", style=discord.ButtonStyle.success, emoji="🛒", row=2)
    async def buy(self, interaction, button):
        if not self.lid or self.lid == "-":
            return await interaction.response.send_message("Chọn thú trước đã.", ephemeral=True)
        await interaction.response.send_message(self.cog.do_buy(self.user.id, self.lid), ephemeral=True)
        self.lid = None

    @discord.ui.button(label="Đăng bán thú của tôi", style=discord.ButtonStyle.primary, emoji="🏷️", row=2)
    async def sell(self, interaction, button):
        await interaction.response.send_modal(SellModal(self.cog))


async def setup(bot):
    await bot.add_cog(PetCog(bot))
