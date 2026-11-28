"""Nhân vật: dựng Fighter + embed thông tin. Dữ liệu gốc nằm ở characters.json."""
import discord

from . import assets
from . import config as C
from . import store
from .battle import Fighter, STATUS


def make_fighter(uid, name, cid, team, level=1, is_ai=False, boss=False, hp_mult=1.0):
    pool = C.BOSSES if boss else C.CHARS
    return Fighter(uid, name, pool[cid], team, level=level, is_ai=is_ai, is_boss=boss, hp_mult=hp_mult)


def char_embed(c, entry=None):
    r = C.rarity(c)
    e = discord.Embed(title=f"{c['emoji']} {c['name']}", description=c.get("desc") or None, color=C.color_int(c))
    lvl = f" • Lv {entry['level']}" if entry else ""
    e.add_field(name="Độ hiếm", value=f"{r['emoji']} {r['name']}{lvl}", inline=True)
    ce = "Không có chú lực" if c["trait"].get("no_ce") or not c.get("ce") else str(c["ce"])
    e.add_field(name="Chỉ số", value=f"❤️ {c['hp']} • 🔷 {ce}\n⚔️ {c['atk']} • 🛡️ {c['def']} • 💨 {c['spd']}", inline=True)
    t = c["trait"]
    if t.get("name"):
        e.add_field(name=f"✨ {t['name']}", value=t.get("desc", "—"), inline=False)
    lines = [f"{m['emoji']} **{m['name']}** — {m['cost']} CE, CD {m['cd']}: {m['desc']}" for m in c["moves"]]
    e.add_field(name="Chiêu thức", value="\n".join(lines)[:1024] or "—", inline=False)
    d = c.get("domain")
    if d:
        e.add_field(name=f"{d.get('emoji', '🌌')} Lãnh địa: {d['name']}",
                    value=f"{d.get('desc', '')}\nCE {d.get('cost', 0)} • CD {d.get('cd', 0)} • Sức mạnh {d.get('power', 0)}", inline=False)
    img = assets.char_image(c["id"])
    if img:
        e.set_image(url=img)
    return e


def profile_embed(bot, user):
    j = store.get(bot, user.id, user.name)
    g = j["games"]
    e = discord.Embed(title=f"📘 Hồ sơ Chú Thuật — {user.display_name}", color=0x8e44ad)
    e.add_field(name="Thành tích", value=f"🏆 {j['wins']} thắng / {j['losses']} thua ({int(j['wins'] / g * 100) if g else 0}%)\n"
                                         f"⭐ Điểm: **{j['points']}** • 👹 Boss: {j['boss_wins']}", inline=False)
    sel = C.CHARS.get(j["selected"])
    if sel:
        e.add_field(name="Nhân vật chính", value=f"{sel['emoji']} {sel['name']} (Lv {j['chars'][sel['id']]['level']})")
    rows = [f"{C.CHARS[c]['emoji']} {C.CHARS[c]['name']} — Lv {v['level']}" for c, v in j["chars"].items() if c in C.CHARS]
    e.add_field(name=f"Sở hữu ({len(rows)}/{len(C.CHARS)})", value="\n".join(rows)[:1024] or "—", inline=False)
    e.set_thumbnail(url=user.display_avatar.url)
    return e


def status_str(f):
    return " ".join(f"{STATUS[s][0]}{t}" for s, t in f.status.items() if s in STATUS)
