"""Nạp balance.json / characters.json / assets.json. Lỗi cú pháp -> giữ cấu hình cũ, bot không crash."""
import json
import os

BASE = os.path.dirname(os.path.abspath(__file__))
BALANCE, CHARS, BOSSES, ASSETS = {}, {}, {}, {}

MOVE_DEFAULT = {"type": "single", "cost": 0, "cd": 0, "power": 1.0, "acc": 1.0, "effects": [], "emoji": "✨", "desc": ""}


def _read(name):
    with open(os.path.join(BASE, name), "r", encoding="utf-8") as f:
        return json.load(f)


def bal(path, default=None):
    cur = BALANCE
    for k in path.split("."):
        if not isinstance(cur, dict) or k not in cur:
            return default
        cur = cur[k]
    return cur


def _norm_char(c):
    for k in ("id", "name", "hp", "atk", "def", "spd"):
        if k not in c:
            raise ValueError(f"nhân vật {c.get('id', '?')} thiếu '{k}'")
    c.setdefault("ce", 0)
    c.setdefault("rarity", "common")
    c.setdefault("emoji", "🧿")
    c.setdefault("color", "#95a5a6")
    c.setdefault("trait", {})
    c.setdefault("domain", None)
    c.setdefault("desc", "")
    c["moves"] = [{**MOVE_DEFAULT, **m} for m in c.get("moves", [])]
    if c["domain"]:
        c["domain"].setdefault("duration", 3)
        c["domain"].setdefault("effects", [])
        c["domain"].setdefault("emoji", "🌌")
    return c


def color_int(c):
    try:
        return int(str(c.get("color", "#95a5a6")).lstrip("#"), 16)
    except ValueError:
        return 0x95a5a6


def load():
    """Trả về (ok, thông báo). Chỉ thay cấu hình khi đọc OK toàn bộ."""
    global BALANCE, CHARS, BOSSES, ASSETS
    try:
        b = _read("balance.json")
        raw = _read("characters.json")
        chars = {c["id"]: _norm_char(c) for c in raw.get("characters", [])}
        bosses = {c["id"]: _norm_char(c) for c in raw.get("bosses", [])}
        try:
            assets = _read("assets.json")
        except Exception as e:  # assets hỏng không được làm sập game
            print(f"⚠️ JJK assets.json lỗi, bỏ qua: {e}")
            assets = {}
        if not chars:
            raise ValueError("không có nhân vật nào")
    except Exception as e:
        print(f"⚠️ JJK nạp cấu hình lỗi, giữ cấu hình cũ: {e}")
        return False, str(e)
    BALANCE, CHARS, BOSSES, ASSETS = b, chars, bosses, assets
    return True, f"{len(chars)} nhân vật, {len(bosses)} boss"


def rarity(c):
    return bal(f"rarity.{c['rarity']}", {"name": c["rarity"], "emoji": "⚪", "price": 0})


def price(c):
    return int(rarity(c).get("price", 0))


load()
