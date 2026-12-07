"""Test nhanh cho chỉ số / đánh quái / GIF thách đấu:  python test_pet_battle.py  (không cần discord thật — thiếu thì dùng bản giả)."""
import random
import sys
import types

try:
    import discord  # noqa: F401
except ImportError:
    class _Meta(type):
        def __getattr__(cls, n):
            return Stub

    class Stub(metaclass=_Meta):
        def __init_subclass__(cls, **k): pass
        def __init__(self, *a, **k): pass
        def __call__(self, *a, **k): return a[0] if len(a) == 1 and callable(a[0]) and not k else (lambda f: f)
        def __getattr__(self, n): return Stub()

    class _Mod(types.ModuleType):
        def __getattr__(self, n): return Stub
    for m in ("discord", "discord.ui", "discord.ext", "discord.ext.commands"):
        sys.modules[m] = _Mod(m)
    sys.modules["discord"].ui, sys.modules["discord"].ext = sys.modules["discord.ui"], sys.modules["discord.ext"]
    sys.modules["discord.ext"].commands = sys.modules["discord.ext.commands"]

import pet_game as G
from pet_images import HAS_PIL

SP = G.SP
pick = lambda kind, r="R": next((c for c, s in SP.items() if s["kind"] == kind and s["r"] == r), None) or next(c for c, s in SP.items() if s["kind"] == kind)
mk = lambda kind, lv=30, r="R": {"id": 1, "sp": pick(kind, r), "lv": lv, "xp": 0}

# 1) chỉ số: vai trò khác nhau, ổn định giữa các lần gọi
t, c = G.combat_stats(mk("turtle")), G.combat_stats(mk("cat"))
assert t["def"] > c["def"] and t["hp"] > c["hp"] and c["crit"] > t["crit"] and c["atk"] > t["atk"], (t, c)
assert G.combat_stats(mk("cat")) == c and G.HUNT_CD == 30

# 2) DEF giảm sát thương thật: cùng một đòn đánh, thủ có DEF cao mất ít máu hơn
atk = G.fighter(mk("dragon", 40)); atk["crit"] = atk["eva"] = 0
def dmg_to(kind):
    foe = G.fighter(mk(kind, 40)); foe["eva"] = 0
    G.simulate([dict(atk)], [foe], random.Random(1), rounds=1)
    return foe["max"] - foe["hp"]
assert dmg_to("turtle") < dmg_to("bird")

# 3) simulate có snap (đầu trận + mỗi vòng) và né thì không mất máu
a, b = [G.fighter(mk("dog"))], [G.fighter(mk("cat"))]
res = G.simulate(a, b, random.Random(2))
assert len(res["snap"]) >= 2 and res["snap"][0][0][0] == a[0]["max"]
ev = G.fighter(mk("bunny")); ev["eva"] = 1.0
x = G.fighter(mk("dog")); G.simulate([x], [ev], random.Random(3), rounds=2)
assert ev["hp"] == ev["max"]

# 4) quái ngẫu nhiên + do_monster (bot giả)
pets = [mk("turtle"), mk("cat"), mk("bird")]
for i, p in enumerate(pets, 1): p["id"] = i
mons = G.monster_team(pets, random.Random(5))
assert len(mons) == 3 and all("def" in m and 1 <= m["lv"] for m in mons)
db = {"1": {"money": 0, "pets": pets, "pet_team": [1, 2, 3]}}
bot = types.SimpleNamespace(get_profile=lambda uid: db[str(uid)], money_src={}, save_local=lambda: None, db=db, admin_ids=[])
cog = G.PetCog(bot)
out = cog.do_monster(1, random.Random(7))
assert "Đánh quái" in out and "\n" in out or "⏳" not in out
assert "⏳" in cog.do_monster(1)                      # hồi 30s
db["2"] = {"money": 0, "pets": [], "pet_team": []}
assert "Chưa có đội" in cog.do_monster(2)             # chưa có đội: không dính hồi chiêu
assert G.pstate(db["2"])["pet_mon_at"] == 0

# 5) trận trực tiếp: mỗi vòng có đòn đánh riêng; chuỗi thắng tăng/reset; thanh máu; thẻ chỉ số vẽ được
assert len(res["rl"]) == len(res["snap"]) - 1 and all(res["rl"])
assert G.hp_bar(0, 10, "🟩") == "⬛" * 10 and G.hp_bar(1, 100, "🟩").count("🟩") == 1 and G.hp_bar(10, 10, "🟩") == "🟩" * 10
wins = []
for seed in range(40):
    db["1"]["pet_mon_at"] = 0
    cog.do_monster(1, random.Random(seed))
    wins.append(db["1"]["pet_mon_streak"])
assert max(wins) >= 2 and all(b == a + 1 or b == 0 for a, b in zip(wins, wins[1:])), wins
if HAS_PIL:
    p = pets[0]; c = G.combat_stats(p)
    img = G.PI.stat_card(p["sp"], p["lv"], "Test", c, "🛡️ Tanker", G.KIND_ROLE["turtle"], list(G.KIND_ROLE.values()), 10 + p["lv"] // 5 + 4, ["Mặc: thử"])
    assert img.size[0] == 640
# 6) Thần Thoại > Giới Hạn khi đánh nhau; bảng chỉ số tất cả thú vẽ được; thách đấu chạy được
assert G.CMB_RARITY["M"] > max(G.CMB_RARITY["X"], G.CMB_RARITY["Z"]) and G.CMB_RARITY["L"] < G.CMB_RARITY["X"]
if HAS_PIL:
    rows = [{"id": p["id"], "sp": p["sp"], "lv": p["lv"], "look": G.look_of(p), "st": G.combat_stats(p), "role": G.ROLE_NAME[SP[p["sp"]]["kind"]], "tag": "túi" if i else ""} for i, p in enumerate(pets)]
    G.PI.stat_table(rows, "Test", 1, 3).save("/tmp/table.png")
db["3"] = {"money": 0, "pets": [mk("dog")], "pet_team": [1]}
note, fight = cog.run_fight(1, "Thách đấu", cog.do_duel, types.SimpleNamespace(id=3, display_name="Bạn"), random.Random(4))
assert "Thách đấu" in note and fight and "🟦" not in note and "🟥" not in note, note
print("OK")
