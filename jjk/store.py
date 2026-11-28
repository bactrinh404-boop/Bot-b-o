"""Lưu dữ liệu JJK của người chơi vào bot.db[uid]["jjk"] (cùng file JSON với các game khác)."""
from . import config as C


def get(bot, uid, name=None):
    u = bot.get_profile(uid)
    if name:
        u["name"] = name
    j = u.setdefault("jjk", {})
    for k in ("wins", "losses", "games", "points", "boss_wins"):
        j.setdefault(k, 0)
    chars = j.setdefault("chars", {})
    if C.bal("grant_all", True):  # đặt "grant_all": false trong balance.json để quay lại kiểu mở khoá bằng vàng
        mx = C.bal("levels.max", 20)
        for cid in C.CHARS:
            if chars.get(cid, {}).get("level", 0) < mx:
                chars[cid] = {"level": mx, "xp": 0}
    starters = C.bal("starters", [])
    for sid in starters:
        if sid in C.CHARS:
            chars.setdefault(sid, {"level": 1, "xp": 0})
    if j.get("selected") not in chars:
        j["selected"] = next(iter(chars), None)
    return j


def need_xp(level):
    return level * C.bal("levels.xp_per_level", 100)


def add_xp(entry, xp):
    """Cộng XP, trả về số cấp tăng."""
    mx = C.bal("levels.max", 20)
    entry["xp"] += int(xp)
    ups = 0
    while entry["level"] < mx and entry["xp"] >= need_xp(entry["level"]):
        entry["xp"] -= need_xp(entry["level"])
        entry["level"] += 1
        ups += 1
    if entry["level"] >= mx:
        entry["xp"] = 0
    return ups


def buy(bot, uid, cid):
    """(ok, msg)"""
    c = C.CHARS.get(cid)
    j = get(bot, uid)
    if not c:
        return False, "Nhân vật không tồn tại."
    if cid in j["chars"]:
        return False, "Bạn đã sở hữu nhân vật này."
    u = bot.get_profile(uid)
    p = C.price(c)
    if u["money"] < p:
        return False, f"Không đủ vàng ({p:,} cần, bạn có {u['money']:,})."
    u["money"] -= p
    j["chars"][cid] = {"level": 1, "xp": 0}
    bot.save_local()
    return True, f"Đã mở khoá **{c['name']}** với {p:,} vàng."
