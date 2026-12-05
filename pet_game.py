"""
pet_game.py — 🐾 Nuôi Thú Cưng & Thám Hiểm

Lệnh:  !thucung (pet, tc)          — mở chuồng: mua trứng, cho ăn, thám hiểm, nâng cấp, chợ, trang bị, nâng sao
       !chothu                      — mở thẳng Chợ Thú
       !banthu <số #> <giá>         — đăng bán nhanh (vd !banthu 3 50m)

Vòng chơi: mua trứng → ấp (3 phút – 2 giờ) → nở ra thú có độ hiếm → cho ăn lên cấp
→ cử đi thám hiểm 10 phút – 4 giờ → về nhận vàng. Thú hiếm + cấp cao + đồ nâng cấp = nhiều vàng hơn.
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
BASE_SLOTS, EGG_SLOTS, MAX_LV = 5, 3, 50
SHINY_RATE, MAX_STAR, DROP_RATE = 0.02, 5, 0.015   # shiny 2%/lần nở • sao tối đa • tỉ lệ rơi phụ kiện/chuyến (chuyến ngắn ~6 lần nên chia 6)
MARKET_TAX = 0.05                        # thuế khi bán — nơi tiêu vàng của chợ
PRICE_MIN, PRICE_MAX, MAX_LISTINGS = 10_000, 5_000_000_000, 5

# (tên, giá, XP)
FOODS = {"carot": ("🥕 Cà Rốt", 8_000, 18), "quy": ("🍪 Bánh Quy", 20_000, 50), "ca": ("🐟 Cá Tươi", 50_000, 140),
         "thit": ("🍖 Thịt Nướng", 100_000, 300), "banh": ("🍰 Bánh Kem", 250_000, 800),
         "trai": ("🍎 Trái Thần", 500_000, 2000), "mat": ("🍯 Mật Ong Vàng", 1_000_000, 4500),
         "keo": ("💎 Kẹo Pha Lê", 3_000_000, 15_000), "rong": ("🐉 Thịt Rồng", 10_000_000, 55_000)}
# (tên, giây đi, vàng gốc, rủi ro về tay trắng)
DESTS = {"rung": ("🌲 Rừng Rậm", 10 * 60, 4_200, 0.05), "sanho": ("🌊 Bãi San Hô", 20 * 60, 9_300, 0.07),
         "hang": ("🕳️ Hang Động Pha Lê", 30 * 60, 16_700, 0.10), "nuituyet": ("⛰️ Núi Tuyết", 45 * 60, 28_500, 0.12),
         "samac": ("🏜️ Sa Mạc Cổ Đại", 3600, 43_300, 0.15), "nuilua": ("🌋 Núi Lửa", 5400, 72_000, 0.18),
         "dao": ("🏝️ Đảo Thần Bí", 2 * 3600, 108_000, 0.22), "may": ("☁️ Thành Phố Mây", 3 * 3600, 180_000, 0.25),
         "tinhvan": ("🌌 Cổng Tinh Vân", 4 * 3600, 280_000, 0.30)}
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
                 ("pet_listings", []), ("pet_msgs", []), ("pet_gear", {}), ("pet_dex", []),
                 ("pet_zoo_claimed", []), ("pet_hatched", 0), ("pet_streak", 0), ("pet_hunt_at", 0)):
        u.setdefault(k, v)
    now = time.time()
    for e in u["pet_eggs"]:
        e["ready"] = min(e["ready"], now + PI.EGGS[e["t"]]["secs"])
    for p in u["pets"]:
        if p.get("away"):
            p["away"]["end"] = min(p["away"]["end"], now + DESTS[p["away"]["d"]][1])
    return u


def slots(u):
    return BASE_SLOTS + 2 * u["pet_up"].get("chuong", 0)


def find_pet(u, pid):
    return next((p for p in u["pets"] if p["id"] == pid), None)


def is_away(p):
    return bool(p.get("away"))


def sync_dex(u):
    """Ghi các loài đang có (kể cả đang rao bán) vào sổ Zoo."""
    for sp in [p["sp"] for p in u["pets"]] + [L["pet"]["sp"] for L in u["pet_listings"]]:
        if sp not in u["pet_dex"]:
            u["pet_dex"].append(sp)


def hatch(u, egg_code, rng=random):
    odds = PI.EGGS[egg_code]["odds"]
    r = rng.choices(list(odds), list(odds.values()))[0]
    sp = rng.choice([c for c, s in SP.items() if s["r"] == r])
    u["pet_seq"] += 1
    pet = {"id": u["pet_seq"], "sp": sp, "lv": 1, "xp": 0, "away": None,
           "shiny": rng.random() < SHINY_RATE, "star": 1, "acc": {"hat": None, "back": None, "aura": None}}
    if egg_code == "bi_an":  # quà Bí Ẩn: 50% một phụ kiện, 50% +5 cấp
        if rng.random() < 0.5:
            gift = rng.choice(list(PI.ACCESSORIES))
            u["pet_gear"][gift] = u["pet_gear"].get(gift, 0) + 1
            u["pet_msgs"].append(f"🎁 Trứng Bí Ẩn tặng kèm **{PI.ACCESSORIES[gift]['name']}**!")
        else:
            pet["lv"] = min(MAX_LV, pet["lv"] + 5)
    u["pets"].append(pet)
    u["pet_hatched"] += 1
    sync_dex(u)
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


ZOO_REWARDS = {"C": 2_000_000, "R": 10_000_000, "E": 50_000_000}   # thưởng một lần khi đủ toàn bộ loài của hạng


def zoo_progress(u):
    """{hạng: (đã có, tổng)} theo sổ pet_dex."""
    dex = set(u["pet_dex"])
    return {r: (sum(1 for c, s in SP.items() if s["r"] == r and c in dex), sum(1 for s in SP.values() if s["r"] == r))
            for r in PI.RARITY_ORDER}


def claim_zoo(u):
    """Nhận thưởng các hạng vừa đủ bộ (mỗi hạng một lần) → số vàng nhận được."""
    got = 0
    for r, gold in ZOO_REWARDS.items():
        have, total = zoo_progress(u)[r]
        if have == total and r not in u["pet_zoo_claimed"]:
            u["pet_zoo_claimed"].append(r)
            u["money"] += gold
            got += gold
    return got


def top_rows(db, key):
    """Bảng xếp hạng (uid, tên, giá trị) giảm dần, tối đa 10; key: lv | zoo | gold. Chỉ đọc, không ghi hồ sơ."""
    rows = []
    for uid, u in db.items():
        if not isinstance(u, dict):
            continue
        pets = u.get("pets", [])
        if key == "lv":
            val = max((p["lv"] for p in pets), default=0)
        elif key == "zoo":
            val = len({p["sp"] for p in pets} | set(u.get("pet_dex", [])))
        else:
            val = u.get("pet_gold", 0)
        if val > 0:
            rows.append((str(uid), u.get("name") or str(uid), val))
    return sorted(rows, key=lambda r: -r[2])[:10]


SLOT_NAME = {"hat": "Mũ", "back": "Lưng", "aura": "Hào quang"}
STAT_TEXT = {"gold": "vàng thám hiểm", "xp": "XP nhận thêm", "time": "thời gian đi", "treasure": "tỉ lệ kho báu x2"}


def acc_desc(a):
    return f"{'-' if a['stat'] == 'time' else '+'}{round(a['val'] * 100)}% {STAT_TEXT[a['stat']]}"


def pet_title(p):
    """Tên hiển thị kèm ✨ (Shiny) và ★n (sao)."""
    return ("✨ " if p.get("shiny") else "") + SP[p["sp"]]["name"] + (f" ★{p['star']}" if p.get("star", 1) > 1 else "")


def bonus_lines(p):
    """Tối đa 2 dòng chỉ số cộng thêm; thú không có gì → []."""
    b, a, c = pet_bonus(p), [], []
    if b["gold"] > 1:
        a.append(f"Vàng +{round((b['gold'] - 1) * 100)}%")
    if b["xp"]:
        a.append(f"XP +{round(b['xp'] * 100)}%")
    if b["time"]:
        c.append(f"Thời gian đi -{round(b['time'] * 100)}%")
    if b["treasure"]:
        c.append(f"Kho báu x2 +{round(b['treasure'] * 100)}%")
    return [" • ".join(x) for x in (a, c) if x]


def card_kwargs(p):
    """Tham số hình thú cho PI.pet_card ở !xem: shiny/sao/phụ kiện + thanh XP (cần = 0 nếu đã max cấp)."""
    shiny, star, acc = look_of(p)
    return {"shiny": shiny, "star": star, "acc": acc, "xp": (p.get("xp", 0), xp_need(p["lv"]) if p["lv"] < MAX_LV else 0)}


def look_of(pet):
    """(shiny, sao, phụ kiện) để vẽ ảnh; pet cũ trả (False, 1, {})."""
    return (bool(pet.get("shiny")), pet.get("star", 1), dict(pet.get("acc") or {}))


def pet_bonus(pet):
    """Chỉ số cộng thêm của một thú: gold = hệ số nhân; xp/time/treasure = phần trăm cộng dồn (0.1 = 10%)."""
    b = {"gold": 1.0, "xp": 0.0, "time": 0.0, "treasure": 0.0}
    gold_acc = 0.0
    for aid in (pet.get("acc") or {}).values():
        a = PI.ACCESSORIES.get(aid)
        if a is None:
            continue
        if a["stat"] == "gold":
            gold_acc += a["val"]
        else:
            b[a["stat"]] += a["val"]
    b["gold"] = ((1.5 if pet.get("shiny") else 1.0) * (1 + 0.1 * (pet.get("star", 1) - 1)) * (1 + gold_acc)
                 * (1 + 0.05 * PI.awaken_tier(pet.get("lv", 1))))
    return b


def feed_xp(pet, xp):
    return int(xp * (1 + pet_bonus(pet)["xp"]))


def _gear_add(u, aid, n=1):
    u["pet_gear"][aid] = u["pet_gear"].get(aid, 0) + n


def strip_acc(u, pet):
    """Tháo hết phụ kiện của thú về kho của chủ."""
    acc = pet.get("acc") or {}
    for slot in ("hat", "back", "aura"):
        if acc.get(slot):
            _gear_add(u, acc[slot])
            acc[slot] = None


def equip(u, pid, acc_id):
    p, a = find_pet(u, pid), PI.ACCESSORIES.get(acc_id)
    if p is None:
        return "❌ Không có thú mang số # đó."
    if a is None:
        return "❌ Không có phụ kiện này."
    if u["pet_gear"].get(acc_id, 0) < 1:
        return f"❌ Kho không có **{a['name']}** — mua ở Shop Phụ Kiện."
    acc = p.setdefault("acc", {"hat": None, "back": None, "aura": None})
    if acc.get(a["slot"]):
        _gear_add(u, acc[a["slot"]])
    u["pet_gear"][acc_id] -= 1
    if u["pet_gear"][acc_id] == 0:
        del u["pet_gear"][acc_id]
    acc[a["slot"]] = acc_id
    return f"✅ **{SP[p['sp']]['name']}** đã mặc **{a['name']}**."


def unequip(u, pid, slot):
    p = find_pet(u, pid)
    if p is None:
        return "❌ Không có thú mang số # đó."
    if slot not in ("hat", "back", "aura"):
        return "❌ Slot phải là hat, back hoặc aura."
    aid = (p.get("acc") or {}).get(slot)
    if not aid:
        return "❌ Slot này đang trống."
    p["acc"][slot] = None
    _gear_add(u, aid)
    return f"✅ Đã tháo **{PI.ACCESSORIES[aid]['name']}** về kho."


def star_plan(u, pid):
    """→ (thú, số thú cần hiến = ★ hiện tại, thú có thể hiến — cấp thấp nhất trước); thú = None nếu không có."""
    p = find_pet(u, pid)
    if p is None:
        return None, 0, []
    fodder = sorted((q for q in u["pets"] if q["sp"] == p["sp"] and q["id"] != pid and not q.get("shiny")
                     and not is_away(q) and not any((q.get("acc") or {}).values())), key=lambda q: q["lv"])
    return p, p.get("star", 1), fodder


def star_up(u, pid):
    """Nâng ★n → ★n+1 bằng cách hiến n thú trùng loài (không Shiny, không đang đi, không mặc đồ)."""
    p, star, fodder = star_plan(u, pid)
    if p is None:
        return "❌ Không có thú mang số # đó."
    if star >= MAX_STAR:
        return f"❌ Thú đã đạt ★{MAX_STAR} tối đa."
    if len(fodder) < star:
        return f"❌ Lên ★{star + 1} cần hiến **{star}** thú cùng loài (không Shiny, không đang đi, không mặc đồ) — bạn có {len(fodder)}."
    for q in fodder[:star]:
        u["pets"].remove(q)
    p["star"] = star + 1
    return f"⭐ **{SP[p['sp']]['name']}** lên ★{star + 1}! (hiến {star} thú trùng loài, +10% vàng thám hiểm mỗi sao)"


HUNT_CD = 60   # giây giữa hai lần !santhu
STREAK_GOLD = 20_000   # vàng thưởng mỗi ngày trong chuỗi (tối đa 7 ngày)


def streak_text(u):
    t = today()
    if u["pet_free"] == t:
        return f"Trứng miễn phí: đã nhận hôm nay • chuỗi 🔥 {u['pet_streak']} ngày."
    if u["pet_free"] == t - 1:
        return f"🎁 **Trứng miễn phí hôm nay đang chờ bạn!** Nhận để chuỗi lên 🔥 {u['pet_streak'] + 1} ngày."
    return "🎁 **Trứng miễn phí hôm nay đang chờ bạn!** (bắt đầu chuỗi mới)"


def hunt_reward(pet, rng=random):
    """Thưởng một lần săn: XP và vàng cố định theo cấp; một lần quay duy nhất chia loại rơi:
    1% Trứng Bạc • 2% phụ kiện • 10% Bánh Quy • còn lại không rơi."""
    roll = rng.random()
    drop = "egg" if roll < 0.01 else "acc" if roll < 0.03 else "cookie" if roll < 0.13 else None
    return {"xp": 2 + pet["lv"] // 10, "gold": 200 + 10 * pet["lv"], "drop": drop}


def roll_drop(rng=random):
    """Phụ kiện rơi sau chuyến thám hiểm thành công → mã phụ kiện | None."""
    return rng.choice(list(PI.ACCESSORIES)) if rng.random() < DROP_RATE else None


def roll_trip(pet, dest, up, rng=random):
    """→ (vàng, 'ok' | 'treasure' | 'fail')."""
    _, _, base, risk = DESTS[dest]
    if rng.random() < max(0.0, risk - 0.02 * up.get("bua", 0)):
        return 0, "fail"
    mult = PI.RARITY[SP[pet["sp"]]["r"]][2]
    gold = base * mult * (1 + 0.04 * (pet["lv"] - 1)) * (1 + 0.08 * up.get("balo", 0)) * rng.uniform(0.85, 1.25)
    bonus = pet_bonus(pet)
    gold *= bonus["gold"]
    if rng.random() < 0.08 + 0.03 * up.get("bua", 0) + bonus["treasure"]:
        return int(gold * 2), "treasure"
    return int(gold), "ok"


def trip_seconds(dest, up, pets=()):
    cut = max((pet_bonus(p)["time"] for p in pets), default=0.0)   # tối đa 24%/thú (3 slot) nên không cần trần
    return int(DESTS[dest][1] * (1 - 0.06 * up.get("laban", 0)) * (1 - cut))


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
        streak = u["pet_streak"] + 1 if u["pet_free"] == today() - 1 else 1   # nhận hôm qua → nối chuỗi, bỏ ngày → về 1
        egg, gold = ("bac" if streak % 7 == 0 else "thuong"), min(streak, 7) * STREAK_GOLD
        u["pet_streak"], u["pet_free"] = streak, today()
        u["pet_eggs"].append({"t": egg, "ready": time.time() + PI.EGGS[egg]["secs"]})
        u["money"] += gold
        self.bot.money_src[int(uid)] = ("Thú Cưng · chuỗi ngày", time.time())
        self.bot.save_local()
        return (f"🎁 Nhận **{PI.EGGS[egg]['name']} miễn phí** + **{gold:,} Vàng** — chuỗi 🔥 **{streak}** ngày! "
                f"Nở sau {fmt_dur(PI.EGGS[egg]['secs'])}." + ("" if egg == "bac" else f" (Ngày {streak + 7 - streak % 7} được Trứng Bạc.)"))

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
        gain = feed_xp(p, xp)
        up = add_xp(p, gain)
        self.bot.save_local()
        nm = SP[p["sp"]]["name"]
        extra = f" 🆙 **Lên cấp {p['lv']}!**" if up else ""
        return f"{name} → **{nm}** +{gain} XP.{extra} (Cấp {p['lv']}, còn {u['money']:,} Vàng)"

    def do_dispatch(self, uid, pids, dest):
        u, up, now = self.prof(uid), self.prof(uid)["pet_up"], time.time()
        pets = [find_pet(u, i) for i in pids]
        if not pets or any(p is None or is_away(p) for p in pets):
            return "❌ Có thú đang đi thám hiểm hoặc không tồn tại."
        secs = trip_seconds(dest, up, pets)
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
            add_xp(p, DESTS[a["d"]][1] // (240 if res == "fail" else 120))   # = 30 XP/giờ (15 khi về tay trắng)
            p["away"] = None
            total += gold
            last = a["d"]
            drop = roll_drop() if res != "fail" else None
            if drop:
                _gear_add(u, drop)
                u["pet_msgs"].append(f"🎁 {SP[p['sp']]['name']} nhặt được **{PI.ACCESSORIES[drop]['name']}** khi thám hiểm!")
            rows.append((p["sp"], p["lv"], gold, res, look_of(p)))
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
        strip_acc(u, p)   # phụ kiện về kho của chủ, không bán kèm
        u["pets"].remove(p)
        u["pet_listings"].append({"lid": lid, "pet": p, "price": price})
        self.bot.save_local()
        return (f"🏪 Đã rao bán **{pet_title(p)}** Cấp {p['lv']} giá **{price:,}** "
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
    def do_buy_acc(self, uid, acc_id):
        u, a = self.prof(uid), PI.ACCESSORIES.get(acc_id)
        if a is None:
            return "❌ Không có phụ kiện này."
        if u["money"] < a["price"]:
            return f"❌ Cần **{a['price']:,}** Vàng, bạn chỉ có {u['money']:,}."
        u["money"] -= a["price"]
        _gear_add(u, acc_id)
        self.bot.save_local()
        return f"✅ Đã mua **{a['name']}** ({acc_desc(a)}). Còn {u['money']:,} Vàng. Mặc ở nút **Trang bị** hoặc `!mac <số #> {acc_id}`."

    def _saved(self, msg):
        if msg[0] in "✅⭐":
            self.bot.save_local()
        return msg

    def do_equip(self, uid, pid, acc_id):
        return self._saved(equip(self.prof(uid), pid, acc_id))

    def do_unequip(self, uid, pid, slot):
        return self._saved(unequip(self.prof(uid), pid, slot))

    def do_star(self, uid, pid):
        return self._saved(star_up(self.prof(uid), pid))

    def do_hunt(self, uid, pid=None, rng=random):
        u, now = self.prof(uid), time.time()
        wait = u["pet_hunt_at"] + HUNT_CD - now
        if wait > 0:
            return f"⏳ Thú đang nghỉ lấy sức — săn tiếp sau **{int(wait) + 1} giây**."
        if pid is None:
            idle = [p for p in u["pets"] if not is_away(p)]
            if not idle:
                return "❌ Bạn chưa có thú nào rảnh để đi săn."
            p = max(idle, key=lambda q: q["lv"])
        else:
            p = find_pet(u, pid)
            if p is None:
                return "❌ Không tìm thấy thú mang số # đó."
            if is_away(p):
                return "❌ Thú này đang đi thám hiểm, chưa săn được."
        r, notes, xp = hunt_reward(p, rng), [], 0
        base_xp = r["xp"]
        if r["drop"] == "cookie":
            base_xp += FOODS["quy"][2]
            notes.append(f"🍪 nhặt được Bánh Quy, ăn luôn (+{FOODS['quy'][2]} XP)")
        elif r["drop"] == "acc":
            aid = rng.choice(list(PI.ACCESSORIES))
            _gear_add(u, aid)
            notes.append(f"🎁 nhặt được **{PI.ACCESSORIES[aid]['name']}**")
        elif r["drop"] == "egg":
            if len(u["pet_eggs"]) < EGG_SLOTS:
                u["pet_eggs"].append({"t": "bac", "ready": now + PI.EGGS["bac"]["secs"]})
                notes.append("🥚 nhặt được **Trứng Bạc** (đã cho vào lò ấp)")
            else:
                notes.append("🥚 thấy một Trứng Bạc nhưng Lò ấp đầy nên bỏ lại")
        up = 0
        if p["lv"] < MAX_LV:
            xp = feed_xp(p, base_xp)
            up = add_xp(p, xp)
        u["money"] += r["gold"]
        u["pet_hunt_at"] = now
        self.bot.money_src[int(uid)] = ("Thú Cưng · săn thú", now)
        self.bot.save_local()
        msg = f"🏹 **{SP[p['sp']]['name']}** đi săn: +{r['gold']:,} Vàng" + (f", +{xp} XP" if xp else "") + "."
        if up:
            msg += f" 🆙 **Lên cấp {p['lv']}!**"
        return msg + "".join("\n" + n for n in notes)

    def do_claim_zoo(self, uid):
        u = self.prof(uid)
        sync_dex(u)
        got = claim_zoo(u)
        if not got:
            return "Chưa đủ bộ để nhận thưởng — sưu tầm thêm loài (xem `!bosuutap`)."
        self.bot.save_local()
        return f"🏆 Hoàn thành bộ sưu tập! Nhận **+{got:,} Vàng**."

    async def main_view(self, user):
        """→ (embed, file|None) cho màn hình chuồng chính."""
        u, now = self.prof(user.id), time.time()
        pets = []
        for p in u["pets"]:
            st, ready = pet_status(p, now)
            xr = 1.0 if p["lv"] >= MAX_LV else p["xp"] / xp_need(p["lv"])
            pets.append((p["sp"], p["lv"], xr, st, ready, p["id"], look_of(p)))
        eggs = [(e["t"], max(0.0, 1 - max(0, e["ready"] - now) / PI.EGGS[e["t"]]["secs"]), e["ready"] <= now) for e in u["pet_eggs"]]
        e = discord.Embed(title="🐾 NUÔI THÚ CƯNG & THÁM HIỂM", color=0xffc45a)
        ups = " • ".join(f"{UPGRADES[c][0].split(' ', 1)[0]} {u['pet_up'].get(c, 0)}" for c in UPGRADES)
        free = streak_text(u)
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

    @commands.command(name="xem", aliases=["thexem", "petcard"])
    async def xem(self, ctx, pid: int = None, member: discord.Member = None):
        if pid is None:
            return await ctx.send("Cách dùng: `!xem <số #> [@người]` — xem thẻ thú để khoe.")
        owner = member or ctx.author
        p = find_pet(self.prof(owner.id), pid)
        if p is None:
            return await ctx.send("❌ Không tìm thấy thú mang số # đó.")
        gear = ", ".join(PI.ACCESSORIES[a]["name"] for a in (p.get("acc") or {}).values() if a in PI.ACCESSORIES)
        lines = bonus_lines(p) + ([f"Mặc: {gear}"] if gear else [])
        e = discord.Embed(title=f"🐾 {pet_title(p)} — Cấp {p['lv']} • {PI.lv_title(p['lv'])}", color=0xffc45a)
        e.set_footer(text=f"Chủ nhân: {owner.display_name}")
        kw = {}
        if HAS_PIL:
            try:
                e.set_image(url="attachment://the.png")
                kw["file"] = to_file(await asyncio.to_thread(
                    lambda: PI.pet_card(p["sp"], p["lv"], f"Thú của {owner.display_name}"[:28], lines=lines, **card_kwargs(p))), "the.png")
            except Exception as ex:
                print(f"⚠️ Lỗi vẽ thẻ thú: {ex}")
        if "file" not in kw:
            e.description = "\n".join(lines) or "Chưa có chỉ số cộng thêm."
        await ctx.send(embed=e, **kw)

    @commands.command(name="mac", aliases=["wear"])
    async def mac(self, ctx, pid: int = None, acc_id: str = None):
        if pid is None or acc_id is None:
            return await ctx.send("Cách dùng: `!mac <số #> <mã phụ kiện>` — xem mã ở `!phukien`.")
        await ctx.send(self.do_equip(ctx.author.id, pid, acc_id.lower()))

    @commands.command(name="thao", aliases=["unwear"])
    async def thao(self, ctx, pid: int = None, slot: str = None):
        if pid is None or slot is None:
            return await ctx.send("Cách dùng: `!thao <số #> <hat|back|aura>`.")
        await ctx.send(self.do_unequip(ctx.author.id, pid, slot.lower()))

    @commands.command(name="nangsao", aliases=["starup"])
    async def nangsao(self, ctx, pid: int = None):
        if pid is None:
            return await ctx.send("Cách dùng: `!nangsao <số #>` — hiến các thú trùng loài để thêm ★ (+10% vàng/sao).")
        await ctx.send(self.do_star(ctx.author.id, pid))

    @commands.command(name="santhu", aliases=["hunt"])
    async def santhu(self, ctx, pid: int = None):
        await ctx.send(self.do_hunt(ctx.author.id, pid))

    @commands.command(name="bosuutap", aliases=["zoo", "bst"])
    @commands.cooldown(1, 5, commands.BucketType.user)
    async def bosuutap(self, ctx):
        reward = self.do_claim_zoo(ctx.author.id)
        u = self.prof(ctx.author.id)
        lines = []
        for r, (have, total) in zoo_progress(u).items():
            tag = (" ✅ đã nhận thưởng" if r in u["pet_zoo_claimed"] else f" • thưởng {ZOO_REWARDS[r]:,} Vàng") if r in ZOO_REWARDS else ""
            lines.append(f"**{PI.RARITY[r][0]}**: {have}/{total}{tag}")
        e = discord.Embed(title="📖 BỘ SƯU TẬP THÚ CƯNG", color=0xffc45a,
                          description=(reward + "\n\n" if reward.startswith("🏆") else "") + "\n".join(lines))
        kw = {}
        if HAS_PIL:
            try:
                e.set_image(url="attachment://zoo.png")
                kw["file"] = to_file(await asyncio.to_thread(PI.zoo_image, set(u["pet_dex"])), "zoo.png")
            except Exception as ex:
                print(f"⚠️ Lỗi vẽ bộ sưu tập: {ex}")
        await ctx.send(embed=e, **kw)

    @commands.command(name="toppet", aliases=["xephangpet", "petrank"])
    @commands.cooldown(1, 5, commands.BucketType.user)
    async def toppet(self, ctx):
        e = discord.Embed(title="🏆 BẢNG XẾP HẠNG THÚ CƯNG", color=0xffc45a)
        for key, title, fmt in (("lv", "⭐ Thú cấp cao nhất", lambda v: f"Cấp {v}"),
                                ("zoo", "📖 Bộ sưu tập", lambda v: f"{v}/{len(SP)} loài"),
                                ("gold", "💰 Vàng kiếm từ thám hiểm", lambda v: f"{v:,}")):
            rows = top_rows(self.bot.db, key)[:5]
            e.add_field(name=title, inline=False,
                        value="\n".join(f"**{i}.** {n} — {fmt(v)}" for i, (_, n, v) in enumerate(rows, 1)) or "Chưa có ai.")
        await ctx.send(embed=e)

    @commands.command(name="phukien", aliases=["shopphukien", "petgear"])
    async def phukien(self, ctx):
        view = AccessoryShopView(self, ctx.author)
        e, f = await view.render()
        view.message = await ctx.send(embed=e, view=view, **({"file": f} if f else {}))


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

    @discord.ui.button(label="Trang bị", style=discord.ButtonStyle.secondary, emoji="👑", row=1)
    async def b_gear(self, interaction, button):
        v = EquipView(self.cog, self.user)
        await interaction.response.send_message(embed=v.embed(), view=v, ephemeral=True)

    @discord.ui.button(label="Nâng sao", style=discord.ButtonStyle.secondary, emoji="⭐", row=1)
    async def b_star(self, interaction, button):
        if not self.cog.prof(self.user.id)["pets"]:
            return await interaction.response.send_message("Bạn chưa có thú nào để nâng sao.", ephemeral=True)
        v = StarView(self.cog, self.user)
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
            e = discord.Embed(title=f"🐣 Nở ra {'✨ Shiny ' if p.get('shiny') else ''}{sp['name']} ({rar})!", color=0xffc45a)
            kw = {}
            if HAS_PIL:
                try:
                    e.set_image(url="attachment://tho.png")
                    kw["file"] = to_file(await asyncio.to_thread(PI.pet_card, p["sp"], p["lv"], shiny=p.get("shiny", False), star=p.get("star", 1), acc=p.get("acc")), "tho.png")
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
            for i, (code, (name, cost, xp)) in enumerate(FOODS.items()):
                b = Button(label=f"{name} {cost:,} (+{xp} XP)"[:80], style=discord.ButtonStyle.primary, row=1 + i // 5)
                b.callback = self.make_feed(code)
                self.add_item(b)

    def embed(self):
        return discord.Embed(title="🍖 CHO ĂN", color=0xe98a4f, description=(
            f"Chọn thú rồi bấm món ăn. Cấp tối đa **{MAX_LV}**; mỗi cấp cần nhiều XP hơn cấp trước.\n"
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


SHOP_PAGE = 6


class AccessoryShopView(OwnedView):
    """Shop có ảnh từng món, mỗi trang SHOP_PAGE món."""
    def __init__(self, cog, user):
        super().__init__(cog, user)
        self.page, self.pages = 0, -(-len(PI.ACCESSORIES) // SHOP_PAGE)
        self.build()

    def items(self):
        return list(PI.ACCESSORIES.items())[self.page * SHOP_PAGE:][:SHOP_PAGE]

    def build(self):
        self.clear_items()
        sel = Select(placeholder="Mua phụ kiện...", row=0, options=[
            discord.SelectOption(label=f"{a['name']} • {a['price']:,} Vàng"[:100], value=c,
                                 description=f"{SLOT_NAME[a['slot']]} • {acc_desc(a)}"[:100]) for c, a in self.items()])
        sel.callback = self.buy
        self.add_item(sel)
        for label, step, dis in (("◀ Trước", -1, self.page == 0), ("Sau ▶", 1, self.page == self.pages - 1)):
            b = Button(label=label, style=discord.ButtonStyle.secondary, row=1, disabled=dis)
            b.callback = self.make_turn(step)
            self.add_item(b)

    async def render(self):
        """→ (embed, file|None) của trang hiện tại."""
        u = self.cog.prof(self.user.id)
        rows = [(c, a["name"], f"{SLOT_NAME[a['slot']]} • {acc_desc(a)}", f"{a['price']:,} Vàng") for c, a in self.items()]
        own = ", ".join(f"{PI.ACCESSORIES[c]['name']} ×{n}" for c, n in u["pet_gear"].items() if n > 0 and c in PI.ACCESSORIES)
        e = discord.Embed(title=f"👑 SHOP PHỤ KIỆN — trang {self.page + 1}/{self.pages}", color=0xc77dff)
        e.add_field(name="Kho của bạn", value=(own or "Trống")[:1000], inline=False)
        e.set_footer(text="Mặc/tháo bằng nút Trang bị ở chuồng • hoặc !mac <số #> <mã> / !thao <số #> <hat|back|aura>")
        if HAS_PIL:
            try:
                e.set_image(url="attachment://shop.png")
                return e, to_file(await asyncio.to_thread(PI.accessory_shop_image, rows, self.page + 1, self.pages), "shop.png")
            except Exception as ex:
                print(f"⚠️ Lỗi vẽ shop phụ kiện: {ex}")
        e.description = "\n".join(f"`{c}` **{n}** — {l1} • {l2}" for c, n, l1, l2 in rows)
        return e, None

    def make_turn(self, step):
        async def cb(interaction):
            self.page = max(0, min(self.pages - 1, self.page + step))
            self.build()
            await interaction.response.defer()
            e, f = await self.render()
            await interaction.edit_original_response(embed=e, attachments=[f] if f else [], view=self)
        return cb

    async def buy(self, interaction):
        await interaction.response.send_message(self.cog.do_buy_acc(self.user.id, interaction.data["values"][0]), ephemeral=True)


def _pet_options(pets, pid):
    return [discord.SelectOption(label=f"#{p['id']} {pet_title(p)} • Cấp {p['lv']}"[:100], value=str(p["id"]), default=p["id"] == pid)
            for p in pets[:25]]


class EquipView(OwnedView):
    """Chọn thú → 3 menu Mũ/Lưng/Hào quang: chọn là mặc/tháo ngay, bảng cập nhật tại chỗ."""
    def __init__(self, cog, user):
        super().__init__(cog, user)
        self.pid, self.note = None, ""
        self.build()

    def pet(self):
        return find_pet(self.cog.prof(self.user.id), self.pid)

    def build(self):
        self.clear_items()   # dựng lại vì kho đồ đổi sau mỗi lần mặc/tháo
        u = self.cog.prof(self.user.id)
        if u["pets"]:
            sel = Select(placeholder="Chọn thú để trang bị", options=_pet_options(u["pets"], self.pid), row=0)
            sel.callback = self.pick
            self.add_item(sel)
        p = self.pet()
        for row, slot in enumerate(SLOT_NAME, 1):
            if p is None:
                break
            worn = (p.get("acc") or {}).get(slot)
            opts = [discord.SelectOption(label="Tháo", value="-", emoji="❌")] + [
                discord.SelectOption(label=f"{a['name']} ×{u['pet_gear'][c]}"[:100], value=c, description=acc_desc(a))
                for c, a in PI.ACCESSORIES.items() if a["slot"] == slot and u["pet_gear"].get(c, 0) > 0]
            s = Select(placeholder=f"{SLOT_NAME[slot]}: {PI.ACCESSORIES[worn]['name'] if worn in PI.ACCESSORIES else 'trống'}",
                       options=opts, row=row)
            s.callback = self.make_pick(slot)
            self.add_item(s)
        b = Button(label="Mua phụ kiện", style=discord.ButtonStyle.secondary, emoji="🛍️", row=4)
        b.callback = self.shop
        self.add_item(b)

    def embed(self):
        p = self.pet()
        if p is None:
            body = ("Chọn thú ở menu bên dưới, rồi chọn món cho từng ô — chọn là mặc/tháo ngay."
                    if self.cog.prof(self.user.id)["pets"] else "Bạn chưa có thú — mua phụ kiện trước cũng được.")
        else:
            worn = p.get("acc") or {}
            body = (f"**{pet_title(p)}** • Cấp {p['lv']}\n"
                    + "\n".join(f"{SLOT_NAME[s]}: {PI.ACCESSORIES[worn[s]]['name'] if worn.get(s) in PI.ACCESSORIES else '—'}" for s in SLOT_NAME)
                    + "\n" + ("\n".join(bonus_lines(p)) or "Chưa có chỉ số cộng thêm."))
        return discord.Embed(title="👑 TRANG BỊ", color=0xc77dff, description=(self.note + "\n\n" if self.note else "") + body)

    async def refresh(self, interaction):
        self.build()
        await interaction.response.edit_message(embed=self.embed(), view=self)

    async def pick(self, interaction):
        self.pid, self.note = int(interaction.data["values"][0]), ""
        await self.refresh(interaction)

    def make_pick(self, slot):
        async def cb(interaction):
            v = interaction.data["values"][0]
            self.note = self.cog.do_unequip(self.user.id, self.pid, slot) if v == "-" else self.cog.do_equip(self.user.id, self.pid, v)
            await self.refresh(interaction)
        return cb

    async def shop(self, interaction):
        v = AccessoryShopView(self.cog, self.user)
        e, f = await v.render()
        await interaction.response.send_message(embed=e, view=v, ephemeral=True, **({"file": f} if f else {}))


class StarView(OwnedView):
    """Chọn thú → thấy rõ sẽ hiến thú số # nào → bấm Nâng sao để chốt."""
    def __init__(self, cog, user):
        super().__init__(cog, user)
        self.pid, self.note = None, ""
        self.build()

    def build(self):
        self.clear_items()
        u = self.cog.prof(self.user.id)
        pets = [p for p in u["pets"] if p.get("star", 1) < MAX_STAR]
        if pets:
            sel = Select(placeholder="Chọn thú muốn nâng sao", options=_pet_options(pets, self.pid), row=0)
            sel.callback = self.pick
            self.add_item(sel)
        p, need, fodder = star_plan(u, self.pid)
        b = Button(label="Nâng sao", style=discord.ButtonStyle.success, emoji="⭐", row=1,
                   disabled=p is None or need >= MAX_STAR or len(fodder) < need)
        b.callback = self.confirm
        self.add_item(b)

    def embed(self):
        p, need, fodder = star_plan(self.cog.prof(self.user.id), self.pid)
        if p is None:
            body = "Chọn thú ở menu bên dưới để xem cần hiến những thú nào."
        elif need >= MAX_STAR:
            body = f"**{pet_title(p)}** đã đạt ★{MAX_STAR} tối đa."
        elif len(fodder) < need:
            body = (f"**{pet_title(p)}** — ★{need} → ★{need + 1}: cần **{need}** thú trùng loài, bạn có **{len(fodder)}**.\n"
                    "Thú hiến phải cùng loài, không Shiny, không đang đi, không mặc đồ.")
        else:
            body = (f"**{pet_title(p)}** — ★{need} → ★{need + 1}: cần **{need}** thú trùng loài, bạn có **{len(fodder)}**.\n"
                    "Sẽ hiến: " + ", ".join(f"#{q['id']} (Cấp {q['lv']})" for q in fodder[:need]))
        return discord.Embed(title="⭐ NÂNG SAO", color=0xffc45a, description=(self.note + "\n\n" if self.note else "") + body
                             + "\n\n+10% vàng thám hiểm mỗi sao • tối đa ★5")

    async def refresh(self, interaction):
        self.build()
        await interaction.response.edit_message(embed=self.embed(), view=self)

    async def pick(self, interaction):
        self.pid, self.note = int(interaction.data["values"][0]), ""
        await self.refresh(interaction)

    async def confirm(self, interaction):
        self.note = self.cog.do_star(self.user.id, self.pid)
        await self.refresh(interaction)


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
                    label=f"{pet_title(L['pet'])} Cấp {L['pet']['lv']} • {L['price']:,}"[:100], value=L["lid"],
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
                         + ("\n".join(f"`{L['lid']}` **{pet_title(L['pet'])}** Cấp {L['pet']['lv']} "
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
