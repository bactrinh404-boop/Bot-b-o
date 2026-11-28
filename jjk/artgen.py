"""Tạo ảnh & GIF cho game JJK bằng Pillow (không cần mạng, không dính bản quyền).

- arena_*   : thẻ trận (PNG) / thẻ trận kèm hiệu ứng đòn đánh (GIF chạy 1 lần rồi đứng yên)
- domain_*  : GIF "Mở rộng lãnh địa" riêng từng nhân vật
- clash_*   : GIF "Xung đột lãnh địa"
- result_*  : thẻ kết quả trận
- char_*    : thẻ thông tin nhân vật
Mọi hàm render_* là hàm thuần (dữ liệu vào -> bytes ra), chạy trong thread riêng qua run().
"""
import asyncio
import io
import math
import random
import time

from . import config as C

try:
    from PIL import Image, ImageDraw, ImageFilter

    from . import artkit as K
    PIL_OK = True
except Exception as _e:  # chưa cài Pillow -> game vẫn chạy bằng giao diện chữ
    PIL_OK = False
    print(f"⚠️ JJK: chưa có Pillow ({_e}) -> chạy giao diện chữ. Cài bằng: pip install pillow")

try:
    from .battle import STATUS
except Exception:  # pragma: no cover
    STATUS = {}

HOLD_MS = 120_000  # khung cuối của GIF "chạy 1 lần" giữ rất lâu -> trông như ảnh tĩnh
STATUS_COL = {"stun": (241, 196, 15), "burn": (230, 126, 34), "bleed": (192, 57, 43), "def_down": (155, 89, 182),
              "weaken": (127, 140, 141), "def_up": (52, 152, 219), "atk_up": (231, 76, 60), "regen": (46, 204, 113),
              "simple_domain": (189, 195, 199), "counter_domain": (26, 188, 156)}

_sem = None
_warned = set()


def enabled():
    return PIL_OK and bool(C.bal("images.enabled", True))


def _warn(tag, e):
    if tag not in _warned:
        _warned.add(tag)
        print(f"⚠️ JJK tạo ảnh lỗi ({tag}): {type(e).__name__}: {e} — bot dùng giao diện chữ thay thế.")


async def run(fn, *args):
    """Chạy hàm vẽ trong thread (không chặn bot). Lỗi/timeout -> None để bot dùng giao diện dự phòng."""
    global _sem
    if not enabled():
        return None
    if _sem is None:
        _sem = asyncio.Semaphore(2)
    loop = asyncio.get_running_loop()
    try:
        async with _sem:
            return await asyncio.wait_for(loop.run_in_executor(None, fn, *args), C.bal("images.timeout", 12))
    except Exception as e:
        _warn(fn.__name__, e)
        return None


def _png(img):
    buf = io.BytesIO()
    img.convert("RGB").save(buf, "PNG", optimize=False, compress_level=4)
    return buf.getvalue()


def _gif(frames, durations, loop=0):
    buf = io.BytesIO()
    frames[0].convert("RGB").save(buf, "GIF", save_all=True, append_images=[f.convert("RGB") for f in frames[1:]],
                                  duration=durations, loop=loop, optimize=False, disposal=1)
    return buf.getvalue()


# ============================================================== SNAPSHOT (lấy dữ liệu trên luồng chính)
def snap_fighter(f, actor=None):
    return {"uid": f.uid, "name": f.name, "cid": f.char["id"], "char": f.char, "color": f.char.get("color"),
            "rarity": f.char.get("rarity", "common"), "hp": max(0, int(f.hp)), "max_hp": f.max_hp, "ce": int(f.ce),
            "max_ce": f.max_ce, "no_ce": f.no_ce, "alive": f.alive, "team": f.team, "boss": f.is_boss, "ai": f.is_ai,
            "why": "đã rời" if f.left else ("AFK" if f.afk_out else "GỤC"), "level": f.level,
            "status": [(k, t) for k, t in f.status.items()], "actor": actor is f, "avatar": getattr(f, "avatar", None)}


def snap_match(match, actor=None, events=None):
    doms = []
    for d in match.domains:
        o = d["owner"]
        doms.append({"owner": o.uid, "owner_name": o.name, "name": d["spec"]["name"], "kanji": d["spec"].get("kanji"),
                     "turns": d["turns"], "color": o.char.get("color")})
    return {"mode": match.mode, "round": match.round, "fighters": [snap_fighter(f, actor) for f in match.fighters],
            "domains": doms, "events": list(events or [])}


def snap_domain(f):
    spec = f.domain
    return {"cid": f.char["id"], "color": f.char.get("color"), "name": spec["name"], "kanji": spec.get("kanji"),
            "owner": f.name, "char_name": f.char["name"], "avatar": getattr(f, "avatar", None)}


# ============================================================== THẺ TRẬN
MODE_NAME = {"ffa": "CHIẾN ĐẤU TỰ DO", "duel": "SONG ĐẤU 1V1", "team": "ĐẤU ĐỘI", "boss": "ĐẠI CHIẾN BOSS"}
CARD_W, CARD_H, GAP = 224, 232, 16


def _chips(d, x, y, status, maxw, size=12):
    cx = x
    shown = 0
    for k, t in status:
        nm = STATUS.get(k, ("", k))[1]
        txt = f"{nm} {t}"
        w = K.text_w(txt, size) + 12
        if cx + w > x + maxw:
            break
        col = STATUS_COL.get(k, (150, 150, 150))
        K.rrect(d, (cx, y, cx + w, y + size + 8), 8, fill=K.a(K.darken(col, 0.45), 235), outline=K.a(col, 255), width=1)
        K.draw_text(d, (cx + w / 2, y + (size + 8) / 2), txt, size, (255, 255, 255, 255), "m")
        cx += w + 5
        shown += 1
    return shown


def _layout(snap):
    """Trả về (W, H, {uid: (x, y, w, h, kiểu)})."""
    fs = snap["fighters"]
    if len(fs) == 2:
        W, H = 960, 470
        return W, H, {fs[0]["uid"]: (60, 78, 300, 340, "big"), fs[1]["uid"]: (600, 78, 300, 340, "big")}
    groups = []
    if snap["mode"] in ("team", "boss"):
        for t in sorted({f["team"] for f in fs}):
            groups.append([f for f in fs if f["team"] == t])
    else:
        groups = [fs]
    rows = []
    for g in groups:
        for i in range(0, len(g), 4):
            rows.append(g[i:i + 4])
    W = 960
    H = 62 + len(rows) * (CARD_H + 14) + 8
    pos = {}
    for r, row in enumerate(rows):
        total = len(row) * CARD_W + (len(row) - 1) * GAP
        x0 = (W - total) // 2
        for i, f in enumerate(row):
            pos[f["uid"]] = (x0 + i * (CARD_W + GAP), 62 + r * (CARD_H + 14), CARD_W, CARD_H, "small")
    return W, H, pos


def _background(snap, W, H, tint):
    img = K.gradient((W, H), K.darken(tint, 0.82), (7, 9, 16))
    K.glow_blob(img, (W / 2, H * 0.55), max(W, H) * 0.7, tint, 70)
    d = ImageDraw.Draw(img, "RGBA")
    for x in range(-H, W, 46):  # sọc chéo mờ
        d.line((x, H, x + H, 0), fill=(255, 255, 255, 6), width=2)
    return img


def _draw_card(img, f, rect, is_actor, mode):
    x, y, w, h, kind = rect
    col = K.vivid(K.hex_rgb(f["color"]))
    rc = K.RARITY.get(f["rarity"], (150, 150, 150))
    team_col = {0: (52, 152, 219), 1: (231, 76, 60)}.get(f["team"], rc) if mode in ("team", "boss") else rc
    d = ImageDraw.Draw(img, "RGBA")
    K.rrect(d, (x - 4, y - 4, x + w + 4, y + h + 4), 14, fill=(8, 10, 18, 215), outline=K.a(team_col, 230 if f["alive"] else 90), width=2)
    ph = 118 if kind == "small" else 190
    por = K.portrait(f["char"], w, ph, f.get("avatar"))
    if not f["alive"]:
        por = K.grayscale(por)
    mask = Image.new("L", por.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, por.size[0] - 1, por.size[1] - 1), 10, fill=255)
    img.paste(por, (x, y), mask)
    d = ImageDraw.Draw(img, "RGBA")
    # nhãn độ hiếm / boss / cấp
    tag = "BOSS" if f["boss"] else K.RARITY_VN.get(f["rarity"], "")
    tw = K.text_w(tag, 11) + 14
    K.rrect(d, (x + 6, y + 6, x + 6 + tw, y + 24), 8, fill=K.a(K.darken(rc, 0.55), 235), outline=K.a(rc, 255))
    K.draw_text(d, (x + 6 + tw / 2, y + 15), tag, 11, (255, 255, 255, 255), "m")
    if not f["boss"]:
        lv = f"Lv {f['level']}"
        lw = K.text_w(lv, 11) + 12
        K.rrect(d, (x + w - 6 - lw, y + 6, x + w - 6, y + 24), 8, fill=(0, 0, 0, 170))
        K.draw_text(d, (x + w - 6 - lw / 2, y + 15), lv, 11, (255, 255, 255, 255), "m")
    if f["ai"] and not f["boss"]:
        K.rrect(d, (x + 6, y + 28, x + 38, y + 44), 6, fill=(0, 0, 0, 170))
        K.draw_text(d, (x + 22, y + 36), "BOT", 10, (200, 200, 200, 255), "m")
    top = y + ph + 8
    name, ns = K.fit_text(f["name"], 18 if kind == "small" else 22, w - 16)
    K.draw_text(d, (x + 8, top + 9), name, ns, (255, 255, 255, 255) if f["alive"] else (150, 150, 150, 255), shadow=(1, 1, (0, 0, 0, 200)))
    cn, cs = K.fit_text(f["char"]["name"], 12, w - 16)
    K.draw_text(d, (x + 8, top + 29), cn, cs, K.a(K.lighten(col, 0.3), 255) if f["alive"] else (110, 110, 110, 255))
    if f["alive"]:
        r = f["hp"] / f["max_hp"] if f["max_hp"] else 0
        K.bar(img, (x + 8, top + 42, x + w - 8, top + 60), r, *K.hp_colors(r), label=f"HP {f['hp']}/{f['max_hp']}", label_size=12)
        if f["no_ce"]:
            K.draw_text(d, (x + 8, top + 70), "Không có chú lực", 11, (150, 170, 200, 255))
        else:
            K.bar(img, (x + 8, top + 64, x + w - 8, top + 78), f["ce"] / f["max_ce"] if f["max_ce"] else 0,
                  (52, 152, 219), (93, 173, 226), label=f"CE {f['ce']}/{f['max_ce']}", label_size=11)
        n_chips = _chips(d, x + 8, top + 84, f["status"], w - 16)
        if kind == "big":
            ch = f["char"]
            for i, (lb, v) in enumerate((("CÔNG", ch["atk"]), ("THỦ", ch["def"]), ("TỐC", ch["spd"]))):
                bx = x + 8 + i * 96
                K.rrect(d, (bx, top + 116, bx + 88, top + 142), 8, fill=(255, 255, 255, 18), outline=(255, 255, 255, 50))
                K.draw_text(d, (bx + 10, top + 129), lb, 11, (170, 178, 200, 255))
                K.draw_text(d, (bx + 80, top + 129), str(v), 14, (255, 255, 255, 255), "r")
    else:
        d.line((x + 14, y + 14, x + w - 14, y + ph - 14), fill=(220, 40, 40, 200), width=5)
        d.line((x + w - 14, y + 14, x + 14, y + ph - 14), fill=(220, 40, 40, 200), width=5)
        K.draw_text(d, (x + w / 2, top + 50), f["why"], 20, (231, 76, 60, 255), "m")
    if is_actor and f["alive"]:
        for i in range(5, 0, -1):
            d.rounded_rectangle((x - 4 - i, y - 4 - i, x + w + 4 + i, y + h + 4 + i), 14 + i, outline=K.a(col, 26 * (6 - i)), width=1)
        d.rounded_rectangle((x - 4, y - 4, x + w + 4, y + h + 4), 14, outline=K.a(col, 255), width=3)
        lb = "LƯỢT CỦA BẠN"
        lw = K.text_w(lb, 11) + 16
        K.rrect(d, (x + w / 2 - lw / 2, y - 14, x + w / 2 + lw / 2, y + 4), 8, fill=K.a(col, 255))
        K.draw_text(d, (x + w / 2, y - 5), lb, 11, (10, 10, 20, 255), "m")


def _base_arena(snap):
    W, H, pos = _layout(snap)
    actor = next((f for f in snap["fighters"] if f["actor"]), None)
    tint = K.vivid(K.hex_rgb(actor["color"])) if actor else (60, 70, 100)
    doms = snap["domains"]
    if doms:
        tint = K.vivid(K.hex_rgb(doms[0]["color"]))
    img = _background(snap, W, H, tint)
    d = ImageDraw.Draw(img, "RGBA")
    # tiêu đề
    d.rectangle((0, 0, W, 50), fill=(0, 0, 0, 150))
    d.line((0, 50, W, 50), fill=K.a(tint, 200), width=2)
    K.draw_text(d, (18, 25), MODE_NAME.get(snap["mode"], "TRẬN ĐẤU"), 20, (255, 255, 255, 255), shadow=(1, 1, (0, 0, 0, 200)), spacing=2)
    K.draw_text(d, (W / 2, 25), f"VÒNG {snap['round']}", 20, K.a(K.lighten(tint, 0.5), 255), "m", spacing=3)
    if doms:
        x = W - 16
        for dm in doms[:2][::-1]:
            kj = dm["kanji"] if (dm["kanji"] and K.has_cjk()) else dm["name"]
            txt = f"LÃNH ĐỊA  {kj}  ·  {dm['owner_name']}  ({dm['turns']})"
            txt, sz = K.fit_text(txt, 14, 330 if len(doms) > 1 else 440)
            w = K.text_w(txt, sz) + 22
            c = K.vivid(K.hex_rgb(dm["color"]))
            K.rrect(d, (x - w, 10, x, 40), 10, fill=K.a(K.darken(c, 0.55), 235), outline=K.a(c, 255), width=2)
            K.draw_text(d, (x - w / 2, 25), txt, sz, (255, 255, 255, 255), "m")
            x -= w + 8
    fmap = {f["uid"]: f for f in snap["fighters"]}
    for uid, rect in pos.items():
        _draw_card(img, fmap[uid], rect, fmap[uid]["actor"], snap["mode"])
    if len(snap["fighters"]) == 2:
        img = K.glow_text(img, (W / 2, H * 0.5), "VS", 74, (255, 255, 255), tint, radius=14)
    return img, pos


FX_COL = {"slash": None, "blast": None, "heal": (46, 204, 113), "aura": None, "domain": None, "hit": None}


def _anim_frames(base, pos, snap, n=12):
    """Các khung hiệu ứng đòn đánh phủ lên thẻ trận."""
    evs = [e for e in snap["events"] if e.get("tgt") in pos][:6]
    if not evs:
        return None
    fmap = {f["uid"]: f for f in snap["fighters"]}
    frames = []
    total = n + 2 * len(evs)
    for k in range(total):
        fr = base.copy().convert("RGBA")
        ov = Image.new("RGBA", fr.size, (0, 0, 0, 0))
        d = ImageDraw.Draw(ov, "RGBA")
        for i, e in enumerate(evs):
            t = (k - i * 2) / n
            if t < 0 or t > 1:
                continue
            x, y, w, h, _ = pos[e["tgt"]]
            src = fmap.get(e.get("src")) or fmap[e["tgt"]]
            col = K.lighten(K.vivid(K.hex_rgb(src["color"])), 0.25)
            fx, typ = e.get("fx", "hit"), e["type"]
            if typ == "heal" or fx == "heal":
                gc = (46, 204, 113)
                d.rectangle((x, y, x + w, y + h), fill=K.a(gc, 40 * (1 - t)))
                for j in range(9):
                    rr = random.Random(j + i * 31)
                    px = x + 14 + rr.random() * (w - 28)
                    py = y + h - 20 - t * (h * 0.7) * (0.6 + rr.random() * 0.6)
                    s = 5 + 4 * (1 - t)
                    d.line((px - s, py, px + s, py), fill=K.a(gc, 230 * (1 - t)), width=3)
                    d.line((px, py - s, px, py + s), fill=K.a(gc, 230 * (1 - t)), width=3)
            elif typ == "miss":
                K.draw_text(d, (x + w / 2, y + h * 0.35 - t * 24), "NÉ!", 34, K.a((255, 255, 255), 255 * (1 - t * 0.8)), "m", stroke=3)
            else:
                d.rectangle((x, y, x + w, y + h), fill=(255, 255, 255, int(120 * max(0, 1 - t * 2.5))))
                if fx in ("blast", "domain"):
                    r = (0.15 + t * 0.9) * max(w, h) * 0.6
                    cx, cy = x + w / 2, y + h * 0.4
                    d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=K.a(col, 255 * (1 - t)), width=max(2, int(10 * (1 - t))))
                    d.ellipse((cx - r * .6, cy - r * .6, cx + r * .6, cy + r * .6), fill=K.a(col, 150 * (1 - t)))
                else:  # slash / hit
                    p = min(1.0, t * 1.8)
                    for j in range(3):
                        ox = (j - 1) * w * 0.22
                        x0, y0 = x + w * 0.15 + ox, y + 10
                        x1, y1 = x0 + (w * 0.7) * p, y0 + (h * 0.55) * p
                        d.line((x0, y0, x1, y1), fill=K.a(col, 255 * (1 - t * 0.7)), width=9)
                        d.line((x0, y0, x1, y1), fill=(255, 255, 255, int(255 * (1 - t * 0.7))), width=3)
                dmg = e.get("dmg", 0)
                if dmg:
                    txt = f"-{dmg}"
                    big = e.get("crit")
                    K.draw_text(d, (x + w / 2, y + h * 0.42 - t * 40), txt, 46 if big else 34,
                                K.a((255, 214, 10) if big else (255, 90, 90), 255 * (1 - max(0, t - 0.6) * 2.5)), "m", stroke=3)
        fr.alpha_composite(ov)
        frames.append(fr.convert("RGB"))
    return frames


def render_arena(snap, animate=True):
    """(tên_file, bytes). Có sự kiện đòn đánh -> GIF chạy 1 lần rồi giữ khung cuối; không -> PNG."""
    base, pos = _base_arena(snap)
    if animate and C.bal("images.animate_moves", True):
        frames = _anim_frames(base, pos, snap)
        if frames:
            frames.append(base)
            dur = [70] * (len(frames) - 1) + [HOLD_MS]
            return "arena.gif", _gif(frames, dur)
    return "arena.png", _png(base)


# ============================================================== GIF MỞ RỘNG LÃNH ĐỊA
DW, DH = 640, 360


def render_domain(info):
    """GIF mở rộng lãnh địa: kết ấn -> loé sáng -> thế giới lãnh địa + tên."""
    col = K.darken(K.vivid(K.hex_rgb(info["color"])), .3)  # lãnh địa tối và nặng hơn nền thẻ
    kind = K.MOTIF.get(K.base_id(info["cid"]), "ring")
    kanji = info["kanji"] if (info.get("kanji") and K.has_cjk()) else None
    title = "領域展開" if K.has_cjk() else "DOMAIN"
    A, B, Cn = 11, 6, 22
    frames, dur = [], []
    seed = sum(map(ord, info["cid"]))
    for k in range(A + B + Cn):
        if k < A:
            t = k / (A - 1)
            img = K.gradient((DW, DH), (2, 2, 8), K.darken(col, 0.8))
            d = ImageDraw.Draw(img, "RGBA")
            cx, cy = DW / 2, DH * 0.46
            for i, r0 in enumerate((70, 112, 150)):
                r = r0 * min(1.0, t * 1.6 - i * 0.18 + 0.2) if t * 1.6 - i * 0.18 > -0.2 else 0
                if r > 0:
                    d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=K.a(col, 230), width=3)
            for j in range(12):  # chú văn chạy quanh
                ang = j / 12 * 6.283 + t * 2
                d.ellipse((cx + math.cos(ang) * 112 - 4, cy + math.sin(ang) * 112 - 4, cx + math.cos(ang) * 112 + 4, cy + math.sin(ang) * 112 + 4), fill=K.a(K.lighten(col, .5), 255))
            shown = title[:max(0, int(t * len(title) * 1.5))]
            if shown:
                img = K.glow_text(img, (cx, cy), shown, 76, (255, 255, 255), col, radius=12, spacing=14)
            d = ImageDraw.Draw(img, "RGBA")
            K.draw_text(d, (cx, DH * 0.78), "D O M A I N   E X P A N S I O N", 20, K.a(K.lighten(col, .6), int(255 * t)), "m")
            dur.append(75)
        elif k < A + B:
            t = (k - A) / (B - 1)
            img = K.scene(kind, col, DW, DH, seed, p=t)
            img.paste((255, 255, 255), (0, 0), Image.new("L", (DW, DH), int(200 * (1 - t))))
            d = ImageDraw.Draw(img, "RGBA")
            for j in range(18):  # tia nổ
                ang = j / 18 * 6.283
                r0, r1 = 40 + t * 80, 200 + t * 420
                d.line((DW / 2 + math.cos(ang) * r0, DH * .46 + math.sin(ang) * r0, DW / 2 + math.cos(ang) * r1, DH * .46 + math.sin(ang) * r1), fill=K.a(col, int(200 * (1 - t))), width=4)
            dur.append(45)
        else:
            kk = k - A - B
            img = K.vignette(K.scene(kind, col, DW, DH, seed, 1.0, kk / Cn), 0.55)
            K.seal(img, (DW / 2, DH * 0.37), 124, col, info.get("avatar"), K.mono_char(info["cid"]))
            img.paste((0, 0, 0), (0, DH - 128), Image.new("L", (DW, 116), 170))
            d = ImageDraw.Draw(img, "RGBA")
            d.line((0, DH - 128, DW, DH - 128), fill=K.a(col, 230), width=2)
            pulse = 1 + 0.03 * math.sin(kk / 2)
            name = kanji or info["name"]
            nm, sz = K.fit_text(name, int(46 * pulse), DW - 60)
            img = K.glow_text(img, (DW / 2, DH - 92), nm, sz, (255, 255, 255), col, radius=10, spacing=6 if kanji else 1)
            d = ImageDraw.Draw(img, "RGBA")
            sub = f"{info['name']}" if kanji else info["char_name"]
            K.draw_text(d, (DW / 2, DH - 52), sub, 19, K.a(K.lighten(col, 0.55), 255), "m")
            K.draw_text(d, (DW / 2, DH - 27), f"— {info['owner']} —", 15, (210, 210, 220, 255), "m")
            if kk % 9 in (4, 5):  # giật nhẹ
                img = img.convert("RGB").transform(img.size, Image.AFFINE, (1, 0, 3, 0, 1, 0))
            dur.append(95)
        frames.append(img.convert("RGB"))
    dur[-1] = HOLD_MS
    return "domain.gif", _gif(frames, dur)


_DOM_CACHE = {}


def domain_cached(info):
    """GIF lãnh địa là hàm thuần theo (nhân vật, chủ) -> nhớ lại để lần sau dùng ngay."""
    key = (info["cid"], info["owner"], info["name"])
    hit = _DOM_CACHE.get(key)
    if hit is None:
        if len(_DOM_CACHE) >= 24:
            _DOM_CACHE.pop(next(iter(_DOM_CACHE)))
        hit = _DOM_CACHE[key] = render_domain(info)
    return hit


# ============================================================== GIF XUNG ĐỘT
def render_clash(contest):
    """contest: [{'name','color','domain'}]. GIF lặp vô hạn: các mảng màu đẩy nhau, tia lửa dọc ranh giới."""
    n = len(contest)
    W, H = 640, 250
    frames = []
    cols = [K.vivid(K.hex_rgb(c["color"])) for c in contest]
    for k in range(18):
        ph = k / 18 * 6.283
        img = Image.new("RGB", (W, H), (0, 0, 0))
        d = ImageDraw.Draw(img, "RGBA")
        edges = [W * i / n + (math.sin(ph + i * 1.7) * 38 if 0 < i < n else 0) for i in range(n + 1)]
        for i, c in enumerate(contest):
            x0, x1 = edges[i], edges[i + 1]
            panel = K.gradient((max(1, int(x1 - x0)), H), K.darken(cols[i], 0.65), K.darken(cols[i], 0.9))
            img.paste(panel, (int(x0), 0))
            d = ImageDraw.Draw(img, "RGBA")
            for j in range(6):  # tia chú lực của mỗi bên
                yy = 40 + j * 36 + math.sin(ph * 2 + j) * 6
                d.line((x0 + 8, yy, x1 - 8, yy), fill=K.a(cols[i], 70), width=2)
            nm, sz = K.fit_text(c["name"], 22, max(60, x1 - x0 - 20))
            K.draw_text(d, ((x0 + x1) / 2, 34), nm, sz, (255, 255, 255, 255), "m", shadow=(1, 1, (0, 0, 0, 220)))
            dn, ds = K.fit_text(c["domain"], 15, max(60, x1 - x0 - 20))
            K.draw_text(d, ((x0 + x1) / 2, 62), dn, ds, K.a(K.lighten(cols[i], .5), 255), "m")
        rr = random.Random(k)
        for i in range(1, n):  # đường nứt + tia lửa
            x = edges[i]
            pts = [(x + rr.uniform(-14, 14), y) for y in range(0, H + 1, 25)]
            d.line(pts, fill=(255, 255, 255, 255), width=5)
            d.line(pts, fill=(255, 235, 150, 140), width=11)
            for _ in range(12):
                sx, sy = x + rr.uniform(-60, 60), rr.uniform(0, H)
                d.line((sx, sy, sx + rr.uniform(-14, 14), sy + rr.uniform(-14, 14)), fill=(255, 240, 180, 230), width=2)
        img = K.glow_text(img, (W / 2, H * 0.62), "XUNG ĐỘT LÃNH ĐỊA", 36, (255, 255, 255), (255, 80, 80), radius=10, spacing=3)
        frames.append(img.convert("RGB"))
    return "clash.gif", _gif(frames, [80] * len(frames))


# ============================================================== THẺ KẾT QUẢ
def render_result(winners, kind, title, subtitle, mode="ffa"):
    """winners: list snap_fighter (tối đa 6). kind: win | lose | draw."""
    W, H = 960, 380
    col = {"win": (255, 197, 74), "lose": (231, 76, 60), "draw": (149, 165, 166)}[kind]
    img = K.gradient((W, H), K.darken(col, 0.8), (6, 8, 14))
    K.glow_blob(img, (W / 2, H * .45), 520, col, 110)
    d = ImageDraw.Draw(img, "RGBA")
    rr = random.Random(5)
    for _ in range(70):  # tia sáng / confetti
        x, y = rr.uniform(0, W), rr.uniform(0, H)
        if kind == "win":
            d.rectangle((x, y, x + 5, y + 9), fill=K.a(rr.choice([col, (255, 255, 255), K.lighten(col, .4)]), rr.randint(80, 200)))
        else:
            d.ellipse((x, y, x + 3, y + 3), fill=(255, 255, 255, rr.randint(30, 110)))
    img = K.glow_text(img, (W / 2, 62), title, 56, K.lighten(col, 0.55), col, radius=14, spacing=6)
    d = ImageDraw.Draw(img, "RGBA")
    K.draw_text(d, (W / 2, 112), subtitle, 20, (230, 230, 240, 255), "m")
    ws = winners[:6]
    if ws:
        size = 150 if len(ws) <= 4 else 120
        total = len(ws) * size + (len(ws) - 1) * 24
        x0 = (W - total) // 2
        for i, f in enumerate(ws):
            x = x0 + i * (size + 24)
            y = 140
            por = K.portrait(f["char"], size, size, f.get("avatar"))
            K.frame_border(por, col, 4, glow=True)
            img.paste(por, (x, y))
            d = ImageDraw.Draw(img, "RGBA")
            nm, sz = K.fit_text(f["name"], 17, size + 16)
            K.draw_text(d, (x + size / 2, y + size + 18), nm, sz, (255, 255, 255, 255), "m", shadow=(1, 1, (0, 0, 0, 200)))
    return "result.png", _png(vignette_soft(img))


def vignette_soft(img):
    return K.vignette(img.convert("RGB"), 0.4)


# ============================================================== THẺ NHÂN VẬT
def _roster_max():
    mx = {"hp": 1, "atk": 1, "def": 1, "spd": 1, "ce": 1}
    for c in list(C.CHARS.values()):
        for k in mx:
            mx[k] = max(mx[k], c.get(k, 0))
    return mx


def render_char(char, entry=None):
    W, H = 960, 520
    col = K.vivid(K.hex_rgb(char.get("color")))
    rc = K.RARITY.get(char.get("rarity", "common"), (150, 150, 150))
    img = K.gradient((W, H), K.darken(col, 0.8), (6, 8, 14))
    K.glow_blob(img, (230, 260), 520, col, 90)
    d = ImageDraw.Draw(img, "RGBA")
    for x in range(-H, W, 46):
        d.line((x, H, x + H, 0), fill=(255, 255, 255, 5), width=2)
    por = K.portrait(char, 340, 440)
    K.frame_border(por, rc, 4, glow=True)
    img.paste(por, (30, 40))
    d = ImageDraw.Draw(img, "RGBA")
    tag = K.RARITY_VN.get(char.get("rarity", "common"), "")
    tw = K.text_w(tag, 14) + 22
    K.rrect(d, (30, 20, 30 + tw, 44), 10, fill=K.a(K.darken(rc, .5), 255), outline=K.a(rc, 255), width=2)
    K.draw_text(d, (30 + tw / 2, 32), tag, 14, (255, 255, 255, 255), "m", spacing=1)
    if entry:
        lv = f"Lv {entry['level']}"
        K.draw_text(d, (370, 482), lv, 18, (255, 255, 255, 255), "r", shadow=(1, 1, (0, 0, 0, 200)))
    x0 = 410
    nm, sz = K.fit_text(char["name"], 36, W - x0 - 30)
    K.draw_text(d, (x0, 52), nm, sz, (255, 255, 255, 255), shadow=(2, 2, (0, 0, 0, 200)))
    mx = _roster_max()
    stats = [("HP", char["hp"], mx["hp"], (46, 204, 113)), ("CE", char.get("ce", 0), mx["ce"], (52, 152, 219)),
             ("CÔNG", char["atk"], mx["atk"], (231, 76, 60)), ("THỦ", char["def"], mx["def"], (241, 196, 15)),
             ("TỐC", char["spd"], mx["spd"], (155, 89, 182))]
    for i, (lb, v, m, c) in enumerate(stats):
        y = 100 + i * 30
        K.draw_text(d, (x0, y + 10), lb, 14, (190, 195, 210, 255))
        K.bar(img, (x0 + 62, y, x0 + 360, y + 20), v / m if m else 0, K.lighten(c, .1), K.darken(c, .15), label=str(v), label_size=13)
    # đặc tính
    t = char.get("trait") or {}
    ty = 268
    if t.get("name"):
        K.draw_text(d, (x0, ty), "ĐẶC TÍNH · " + t["name"], 15, K.a(K.lighten(col, .5), 255))
        for j, ln in enumerate(K.wrap(t.get("desc", ""), 13, W - x0 - 30)[:3]):
            K.draw_text(d, (x0, ty + 22 + j * 18), ln, 13, (220, 222, 232, 255))
    # chiêu thức
    my = 352
    K.draw_text(d, (x0, my), "CHIÊU THỨC", 15, K.a(K.lighten(col, .5), 255))
    for j, m in enumerate(char["moves"][:4]):
        cx = x0 + (j % 2) * 255
        cy = my + 26 + (j // 2) * 28
        d.ellipse((cx, cy - 6, cx + 12, cy + 6), fill=K.a(col, 255))
        mn, ms = K.fit_text(m["name"], 14, 150)
        K.draw_text(d, (cx + 20, cy), mn, ms, (255, 255, 255, 255))
        K.draw_text(d, (cx + 240, cy), f"{m['cost']}CE", 12, (150, 170, 200, 255), "r")
    dm = char.get("domain")
    if dm:
        y = 448
        K.rrect(d, (x0, y, W - 30, y + 54), 12, fill=K.a(K.darken(col, .6), 230), outline=K.a(col, 255), width=2)
        kj = dm.get("kanji") if K.has_cjk() else None
        K.draw_text(d, (x0 + 16, y + 17), "LÃNH ĐỊA", 12, K.a(K.lighten(col, .6), 255), spacing=1)
        name = (kj + "  " if kj else "") + dm["name"]
        nn, ns = K.fit_text(name, 22, W - x0 - 60)
        K.draw_text(d, (x0 + 16, y + 38), nn, ns, (255, 255, 255, 255), shadow=(1, 1, (0, 0, 0, 200)))
        K.draw_text(d, (W - 46, y + 27), f"CE {dm.get('cost', 0)} · CD {dm.get('cd', 0)}", 13, (200, 205, 220, 255), "r")
    else:
        K.draw_text(d, (x0, 470), "Không có lãnh địa", 15, (140, 145, 160, 255))
    return "card.png", _png(K.vignette(img.convert("RGB"), 0.35))
