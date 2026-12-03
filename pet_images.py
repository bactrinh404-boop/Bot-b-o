"""
pet_images.py — Dữ liệu loài thú + vẽ ảnh cho game Nuôi Thú Cưng (Pillow).

• Mỗi thú được vẽ procedural ở khung 32x32 rồi phóng to bằng NEAREST (cùng kiểu pixel art với Đào Vàng).
• Đổi/thêm loài: sửa SPECIES (kind = cat | dog | bird | bunny | turtle | dragon).
• Thiếu Pillow → các hàm trả None, game tự dùng embed chữ.
"""
import math
import random

from game_images import (HAS_PIL, T, get_font, gradient, mix, rounded, bar, coin,
                         shadow_text, fit_font, text_w, to_file)

if HAS_PIL:
    from PIL import Image, ImageDraw, ImageFilter

# ==========================================
# DỮ LIỆU: ĐỘ HIẾM & LOÀI
# ==========================================
# code: (tên, màu chính, hệ số thu nhập thám hiểm)
RARITY = {
    "C": ("Thường", (150, 170, 160), 1.0),
    "R": ("Hiếm", (84, 160, 255), 1.6),
    "E": ("Sử Thi", (176, 110, 255), 2.6),
    "L": ("Huyền Thoại", (255, 190, 60), 4.5),
    "M": ("Thần Thoại", (255, 105, 180), 8.0),
}
RARITY_ORDER = ["C", "R", "E", "L", "M"]


def _p(main, shade, light, accent):
    return {"main": main, "shade": shade, "light": light, "accent": accent}


SPECIES = {
    "meo_muop": {"name": "Mèo Mướp", "kind": "cat", "r": "C", "x": ("stripes",),
                 "pal": _p((224, 150, 72), (168, 98, 40), (250, 226, 190), (240, 150, 160))},
    "cho_co": {"name": "Chó Cỏ", "kind": "dog", "r": "C", "x": (),
               "pal": _p((206, 170, 110), (150, 108, 60), (246, 232, 204), (60, 40, 30))},
    "ga_con": {"name": "Gà Con", "kind": "bird", "r": "C", "x": ("tuft",),
               "pal": _p((250, 214, 70), (228, 168, 40), (255, 238, 150), (240, 128, 40))},
    "tho_bong": {"name": "Thỏ Bông", "kind": "bunny", "r": "C", "x": (),
                 "pal": _p((236, 236, 242), (196, 198, 216), (255, 255, 255), (250, 170, 190))},
    "cao_lua": {"name": "Cáo Lửa", "kind": "cat", "r": "R", "x": ("fox",),
                "pal": _p((240, 108, 40), (186, 70, 24), (255, 236, 214), (60, 36, 30))},
    "cu_dem": {"name": "Cú Đêm", "kind": "bird", "r": "R", "x": ("owl",),
               "pal": _p((124, 100, 156), (86, 68, 118), (206, 190, 226), (255, 200, 70))},
    "rua_ngoc": {"name": "Rùa Ngọc", "kind": "turtle", "r": "R", "x": (),
                 "pal": _p((62, 172, 130), (36, 118, 94), (190, 232, 190), (230, 210, 120))},
    "soi_bang": {"name": "Sói Băng", "kind": "cat", "r": "E", "x": ("wolf",),
                 "pal": _p((150, 190, 232), (96, 138, 190), (232, 244, 255), (120, 220, 255))},
    "ho_set": {"name": "Hổ Sấm", "kind": "cat", "r": "E", "x": ("stripes", "bolt"),
               "pal": _p((244, 190, 52), (178, 120, 24), (255, 240, 200), (90, 190, 255))},
    "phuong_non": {"name": "Phượng Non", "kind": "bird", "r": "E", "x": ("crest",),
                   "pal": _p((244, 108, 60), (196, 50, 40), (255, 190, 90), (255, 220, 80))},
    "rong_vang": {"name": "Rồng Vàng", "kind": "dragon", "r": "L", "x": (),
                  "pal": _p((250, 196, 50), (200, 130, 24), (255, 238, 170), (220, 60, 50))},
    "ky_lan": {"name": "Kỳ Lân Sao", "kind": "dog", "r": "L", "x": ("horn", "mane"),
               "pal": _p((246, 240, 255), (196, 176, 240), (255, 255, 255), (255, 214, 90))},
    "rong_tinh_van": {"name": "Rồng Tinh Vân", "kind": "dragon", "r": "M", "x": ("cosmic",),
                      "pal": _p((98, 74, 214), (60, 40, 150), (120, 230, 255), (255, 90, 200))},
    "phuong_hoang": {"name": "Phượng Hoàng Thiên Hà", "kind": "bird", "r": "M", "x": ("crest", "cosmic"),
                     "pal": _p((255, 96, 168), (190, 50, 140), (120, 230, 255), (255, 230, 120))},
}

# 3 loại trứng: giá, giây ấp, tỉ lệ độ hiếm (tổng 100)
EGGS = {
    "thuong": {"name": "Trứng Thường", "cost": 300_000, "secs": 10 * 60, "color": (190, 200, 190),
               "odds": {"C": 70, "R": 22, "E": 7, "L": 1}},
    "bac": {"name": "Trứng Bạc", "cost": 1_500_000, "secs": 45 * 60, "color": (150, 190, 255),
            "odds": {"C": 35, "R": 40, "E": 20, "L": 5}},
    "vang": {"name": "Trứng Vàng", "cost": 8_000_000, "secs": 3 * 3600, "color": (255, 205, 80),
             "odds": {"R": 40, "E": 45, "L": 14, "M": 1}},
}

BG_TOP, BG_BOT = (24, 38, 58), (9, 15, 28)
AMBER = (255, 196, 90)
INK = (22, 18, 28)
S = 32


# ==========================================
# VẼ MỘT CON THÚ (pixel art 32x32)
# ==========================================
def _poly(d, pts, c):
    d.polygon(pts, fill=c)


def _draw_cat(d, pal, x):
    m, s, l, a = pal["main"], pal["shade"], pal["light"], pal["accent"]
    fox, wolf = "fox" in x, "wolf" in x
    tail_c = l if fox else m
    d.line([(22, 27), (27, 24), (29, 18)], fill=m, width=3)
    if fox:
        d.ellipse([27, 14, 31, 20], fill=l)
    d.ellipse([8, 15, 24, 30], fill=m)
    d.ellipse([11, 19, 21, 30], fill=l)
    d.ellipse([9, 27, 14, 31], fill=l)
    d.ellipse([18, 27, 23, 31], fill=l)
    top = 0 if (fox or wolf) else 1
    _poly(d, [(7, 11), (7, top), (14, 6)], m)
    _poly(d, [(25, 11), (25, top), (18, 6)], m)
    _poly(d, [(9, 9), (9, top + 3), (12, 7)], a if not wolf else l)
    _poly(d, [(23, 9), (23, top + 3), (20, 7)], a if not wolf else l)
    d.ellipse([6, 5, 26, 22], fill=m)
    d.ellipse([11, 13, 21, 20], fill=l)
    if "stripes" in x:
        for (x0, y0, x1, y1) in [(16, 5, 16, 9), (12, 6, 13, 9), (20, 6, 19, 9), (8, 18, 11, 18), (21, 18, 24, 18),
                                 (9, 22, 12, 23), (20, 23, 23, 22)]:
            d.line([(x0, y0), (x1, y1)], fill=s, width=1)
    if "bolt" in x:
        d.line([(16, 10), (14, 13), (17, 13), (15, 16)], fill=a, width=1)


def _eyes_cat(d, pal, x):
    e = (28, 22, 32)
    for ex in (11, 19):
        d.rectangle([ex, 12, ex + 1, 14], fill=e)
        d.point((ex, 12), fill=(255, 255, 255))
    d.rectangle([15, 15, 16, 16], fill=pal["accent"] if "fox" not in x else e)
    d.point((15, 17), fill=e)
    d.point((16, 17), fill=e)


def _draw_dog(d, pal, x):
    m, s, l, a = pal["main"], pal["shade"], pal["light"], pal["accent"]
    d.line([(22, 26), (27, 20)], fill=m, width=3)
    d.ellipse([8, 15, 24, 30], fill=m)
    d.ellipse([11, 19, 21, 30], fill=l)
    d.ellipse([9, 27, 14, 31], fill=l)
    d.ellipse([18, 27, 23, 31], fill=l)
    if "mane" in x:
        d.ellipse([5, 14, 27, 26], fill=pal["accent"])
        d.ellipse([8, 15, 24, 30], fill=m)
    d.ellipse([6, 5, 26, 22], fill=m)
    d.ellipse([3, 6, 10, 19], fill=s)
    d.ellipse([22, 6, 29, 19], fill=s)
    d.ellipse([10, 12, 22, 21], fill=l)
    d.ellipse([14, 13, 18, 16], fill=(34, 26, 36))
    if "horn" in x:
        _poly(d, [(14, 6), (16, -3), (18, 6)], a)


def _eyes_dog(d, pal, x):
    e = (28, 22, 32)
    for ex in (10, 20):
        d.rectangle([ex, 10, ex + 1, 12], fill=e)
        d.point((ex, 10), fill=(255, 255, 255))
    d.line([(16, 17), (16, 18)], fill=e)
    d.line([(14, 19), (18, 19)], fill=e)


def _draw_bird(d, pal, x):
    m, s, l, a = pal["main"], pal["shade"], pal["light"], pal["accent"]
    if "crest" in x:
        for i, (cx, h) in enumerate([(11, 5), (14, 1), (17, 0), (20, 2), (23, 6)]):
            _poly(d, [(cx - 2, 12), (cx, h), (cx + 2, 12)], a if i % 2 == 0 else l)
        _poly(d, [(6, 24), (-1, 30), (4, 20)], s)
        _poly(d, [(26, 24), (33, 30), (28, 20)], s)
    if "owl" in x:
        _poly(d, [(7, 12), (6, 3), (13, 9)], s)
        _poly(d, [(25, 12), (26, 3), (19, 9)], s)
    d.ellipse([6, 8, 26, 29], fill=m)
    d.ellipse([10, 16, 22, 29], fill=l)
    d.ellipse([3, 15, 13, 26], fill=s)
    d.ellipse([19, 15, 29, 26], fill=s)
    if "tuft" in x:
        _poly(d, [(14, 9), (16, 3), (18, 9)], a)
    d.line([(12, 29), (12, 31)], fill=a, width=1)
    d.line([(20, 29), (20, 31)], fill=a, width=1)


def _eyes_bird(d, pal, x):
    e = (28, 22, 32)
    if "owl" in x:
        for ex in (11, 20):
            d.ellipse([ex - 3, 11, ex + 3, 18], fill=pal["light"])
            d.ellipse([ex - 1, 13, ex + 1, 16], fill=e)
        _poly(d, [(14, 18), (18, 18), (16, 22)], pal["accent"])
    else:
        for ex in (11, 20):
            d.rectangle([ex, 13, ex + 1, 15], fill=e)
            d.point((ex, 13), fill=(255, 255, 255))
        _poly(d, [(14, 17), (18, 17), (16, 21)], pal["accent"])


def _draw_bunny(d, pal, x):
    m, s, l, a = pal["main"], pal["shade"], pal["light"], pal["accent"]
    d.ellipse([8, 0, 14, 16], fill=m)
    d.ellipse([18, 0, 24, 16], fill=m)
    d.ellipse([10, 3, 12, 13], fill=a)
    d.ellipse([20, 3, 22, 13], fill=a)
    d.ellipse([22, 23, 30, 31], fill=l)
    d.ellipse([7, 14, 25, 31], fill=m)
    d.ellipse([11, 20, 21, 31], fill=l)
    d.ellipse([7, 8, 25, 24], fill=m)
    d.ellipse([11, 16, 21, 24], fill=l)


def _eyes_bunny(d, pal, x):
    e = (28, 22, 32)
    for ex in (11, 20):
        d.rectangle([ex, 13, ex + 1, 15], fill=e)
        d.point((ex, 13), fill=(255, 255, 255))
    d.rectangle([15, 17, 16, 18], fill=pal["accent"])


def _draw_turtle(d, pal, x):
    m, s, l, a = pal["main"], pal["shade"], pal["light"], pal["accent"]
    _poly(d, [(4, 24), (0, 27), (5, 27)], l)
    d.ellipse([6, 24, 13, 31], fill=l)
    d.ellipse([19, 24, 26, 31], fill=l)
    d.ellipse([21, 12, 31, 23], fill=l)
    d.ellipse([3, 8, 27, 28], fill=s)
    d.ellipse([5, 9, 25, 26], fill=m)
    for (x0, y0, x1, y1) in [(15, 10, 15, 25), (8, 17, 24, 17), (10, 12, 12, 17), (20, 12, 18, 17),
                             (10, 24, 12, 17), (20, 24, 18, 17)]:
        d.line([(x0, y0), (x1, y1)], fill=s, width=1)
    d.ellipse([13, 14, 18, 20], fill=a)


def _eyes_turtle(d, pal, x):
    d.rectangle([27, 15, 28, 17], fill=(28, 22, 32))
    d.point((27, 15), fill=(255, 255, 255))
    d.line([(29, 20), (31, 20)], fill=(28, 22, 32))


def _draw_dragon(d, pal, x):
    m, s, l, a = pal["main"], pal["shade"], pal["light"], pal["accent"]
    cosmic = "cosmic" in x
    _poly(d, [(8, 16), (-1, 3), (4, 12), (1, 17), (7, 20)], s)           # cánh
    _poly(d, [(10, 15), (3, 4), (8, 11), (6, 16)], a if cosmic else m)
    d.line([(7, 26), (3, 29), (0, 25)], fill=m, width=3)                 # đuôi
    _poly(d, [(0, 22), (-1, 26), (3, 25)], a)
    d.ellipse([7, 14, 23, 30], fill=m)
    d.ellipse([10, 18, 20, 30], fill=l)
    d.ellipse([9, 27, 14, 31], fill=l)
    d.ellipse([17, 27, 22, 31], fill=l)
    for i, cx in enumerate((10, 14, 18)):
        _poly(d, [(cx - 1, 15), (cx, 11), (cx + 1, 15)], a)
    d.ellipse([12, 4, 29, 18], fill=m)
    d.ellipse([20, 10, 31, 17], fill=l)
    _poly(d, [(15, 6), (12, -1), (19, 4)], a)
    _poly(d, [(23, 5), (27, -1), (26, 6)], a)


def _eyes_dragon(d, pal, x):
    d.rectangle([20, 8, 22, 10], fill=(255, 230, 90))
    d.point((21, 9), fill=(28, 22, 32))
    d.point((28, 13), fill=(28, 22, 32))
    d.point((29, 13), fill=(28, 22, 32))


KINDS = {"cat": (_draw_cat, _eyes_cat), "dog": (_draw_dog, _eyes_dog), "bird": (_draw_bird, _eyes_bird),
         "bunny": (_draw_bunny, _eyes_bunny), "turtle": (_draw_turtle, _eyes_turtle),
         "dragon": (_draw_dragon, _eyes_dragon)}


def pet_sprite(spec):
    """Trả ảnh RGBA 32x32 của một loài (có viền)."""
    body = Image.new("RGBA", (S + 4, S + 4), (0, 0, 0, 0))
    layer = Image.new("RGBA", (S + 4, S + 4), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    draw, eyes = KINDS[spec["kind"]]
    pal, x = spec["pal"], spec["x"]
    # vẽ lệch 2px để cánh/đuôi tràn mép không bị cắt
    off = Image.new("RGBA", (S + 4, S + 4), (0, 0, 0, 0))
    od = ImageDraw.Draw(off)
    draw(_Shift(od, 2, 2), pal, x)
    if "cosmic" in x:  # rắc sao vũ trụ lên thân
        rng = random.Random(7)
        for _ in range(9):
            px, py = rng.randint(9, 26), rng.randint(14, 30)
            if off.getpixel((px, py))[3]:
                off.putpixel((px, py), (255, 255, 255, 255))
    alpha = off.getchannel("A")
    edge = alpha.filter(ImageFilter.MaxFilter(3))
    outline = Image.new("RGBA", off.size, INK + (255,))
    body.paste(outline, (0, 0), edge)
    body.alpha_composite(off)
    eo = ImageDraw.Draw(body)
    eyes(_Shift(eo, 2, 2), pal, x)
    return body


class _Shift:
    """Bọc ImageDraw để mọi toạ độ tự dịch (dx, dy)."""
    def __init__(self, d, dx, dy):
        self.d, self.dx, self.dy = d, dx, dy

    def _pt(self, p):
        return (p[0] + self.dx, p[1] + self.dy)

    def _box(self, b):
        return [b[0] + self.dx, b[1] + self.dy, b[2] + self.dx, b[3] + self.dy]

    def ellipse(self, box, fill=None, **k):
        self.d.ellipse(self._box(box), fill=fill, **k)

    def rectangle(self, box, fill=None, **k):
        self.d.rectangle(self._box(box), fill=fill, **k)

    def polygon(self, pts, fill=None, **k):
        self.d.polygon([self._pt(p) for p in pts], fill=fill, **k)

    def line(self, pts, fill=None, width=1, **k):
        self.d.line([self._pt(p) for p in pts], fill=fill, width=width, **k)

    def point(self, p, fill=None):
        self.d.point(self._pt(p), fill=fill)


_CACHE = {}


def sprite_scaled(code, px):
    """Sprite của loài `code` phóng to lên px x px (NEAREST, giữ pixel art)."""
    key = (code, px)
    if key not in _CACHE:
        _CACHE[key] = pet_sprite(SPECIES[code]).resize((px, px), Image.NEAREST)
    return _CACHE[key]


# ==========================================
# HÌNH PHỤ: SAO, TIA SÁNG, TRỨNG
# ==========================================
def _sparkle(d, cx, cy, r, col):
    d.line([(cx - r, cy), (cx + r, cy)], fill=col, width=2)
    d.line([(cx, cy - r), (cx, cy + r)], fill=col, width=2)
    k = max(1, r // 2)
    d.line([(cx - k, cy - k), (cx + k, cy + k)], fill=col, width=1)
    d.line([(cx - k, cy + k), (cx + k, cy - k)], fill=col, width=1)


def _rays(img, cx, cy, col, n=14, length=400, alpha=70):
    ov = Image.new("RGBA", img.size, (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    for i in range(n):
        a0 = 2 * math.pi * i / n
        a1 = a0 + math.pi / n * 0.9
        od.polygon([(cx, cy), (cx + length * math.cos(a0), cy + length * math.sin(a0)),
                    (cx + length * math.cos(a1), cy + length * math.sin(a1))], fill=col + (alpha,))
    img.alpha_composite(ov)


def draw_egg(d, cx, cy, h, color, progress=1.0):
    """Quả trứng đứng. progress < 1 → sẫm màu và thêm vết nứt khi gần nở."""
    w = int(h * 0.74)
    col = mix((60, 66, 84), color, 0.35 + 0.65 * progress)
    d.ellipse([cx - w // 2 - 2, cy - h // 2 - 2, cx + w // 2 + 2, cy + h // 2 + 2], fill=INK)
    d.ellipse([cx - w // 2, cy - h // 2, cx + w // 2, cy + h // 2], fill=col)
    spot = mix(col, (255, 255, 255), 0.35)
    for (ox, oy, r) in ((-0.18, -0.12, 0.09), (0.15, 0.05, 0.07), (-0.05, 0.22, 0.06)):
        rr = int(h * r)
        d.ellipse([cx + int(h * ox) - rr, cy + int(h * oy) - rr, cx + int(h * ox) + rr, cy + int(h * oy) + rr], fill=spot)
    d.arc([cx - w // 2 + 4, cy - h // 2 + 4, cx, cy], 200, 280, fill=(255, 255, 255), width=2)
    if progress >= 1.0:
        k = h // 8
        d.line([(cx - k * 2, cy), (cx - k, cy - k), (cx, cy + 2), (cx + k, cy - k), (cx + k * 2, cy)], fill=INK, width=2)


# ==========================================
# ẢNH 1: THẺ THÚ MỚI NỞ
# ==========================================
def pet_card(code, lv=1, title="Trứng đã nở!"):
    if not HAS_PIL:
        return None
    spec = SPECIES[code]
    rname, rcol, mult = RARITY[spec["r"]]
    W, H = 560, 330
    tier = RARITY_ORDER.index(spec["r"])
    img = gradient(W, H, mix(BG_TOP, rcol, 0.22), mix(BG_BOT, rcol, 0.08)).convert("RGBA")
    if tier >= 2:
        _rays(img, 150, 170, rcol, n=14, length=420, alpha=22 + tier * 10)
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 6], fill=rcol)
    # bục đứng
    d.ellipse([40, 262, 262, 300], fill=mix(BG_BOT, rcol, 0.3))
    sp = sprite_scaled(code, 220)
    img.alpha_composite(sp, (40, 56))
    d = ImageDraw.Draw(img)
    rng = random.Random(code)
    n = 0
    while n < 4 + tier * 4:  # sao chỉ rơi quanh thú, không đè lên thân
        sx, sy = rng.randint(14, 290), rng.randint(30, 290)
        if 56 < sx < 250 and 66 < sy < 272:
            continue
        _sparkle(d, sx, sy, rng.randint(3, 7), mix(rcol, (255, 255, 255), 0.6))
        n += 1
    shadow_text(d, (300, 26), T(title), get_font(15, False), (200, 210, 225), offset=1)
    nm = T(spec["name"])
    shadow_text(d, (300, 54), nm, fit_font(d, nm, 34, W - 320), (255, 255, 255))
    rounded(d, [300, 106, 300 + int(text_w(d, T(rname), get_font(16))) + 28, 138], r=16, fill=mix(BG_BOT, rcol, 0.5), outline=rcol, width=2)
    d.text((314, 122), T(rname), font=get_font(16), fill=(255, 255, 255), anchor="lm")
    d.text((300, 168), f"Cấp {lv}", font=get_font(24), fill=AMBER)
    d.text((300, 206), T(f"Thu nhập thám hiểm x{mult:g}"), font=get_font(16, False), fill=(214, 222, 236))
    d.text((300, 232), T("Cho ăn để lên cấp, rồi đi thám hiểm."), font=get_font(13, False), fill=(150, 165, 188))
    return img


# ==========================================
# ẢNH 2: CHUỒNG THÚ CƯNG (danh sách thú + trứng đang ấp)
# ==========================================
def pet_roster(pets, eggs, slots, money):
    """pets: list[(code, lv, xp_ratio, status, ready_bool, pet_id)]; eggs: list[(egg_code, progress0..1, ready_bool)]."""
    if not HAS_PIL:
        return None
    cols = 5
    cw, ch = 164, 178
    rows = max(1, math.ceil(max(1, len(pets)) / cols))
    W = cols * cw + 28
    egg_h = 96
    H = 96 + rows * ch + egg_h + 20
    img = gradient(W, H, BG_TOP, BG_BOT).convert("RGBA")
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 6], fill=AMBER)
    shadow_text(d, (22, 20), T("Chuồng thú cưng"), get_font(28), (255, 255, 255))
    d.text((24, 62), T(f"{len(pets)}/{slots} thú"), font=get_font(15, False), fill=(170, 184, 206))
    coin(d, W - 190, 40, 12)
    d.text((W - 168, 40), f"{money:,}", font=get_font(20), fill=(253, 227, 120), anchor="lm")
    if not pets:
        d.text((W // 2, 96 + ch // 2), T("Chuồng trống — mua trứng để bắt đầu."), font=get_font(18, False),
               fill=(170, 184, 206), anchor="mm")
    for i, (code, lv, xr, status, ready, pid) in enumerate(pets):
        spec = SPECIES[code]
        rname, rcol, _ = RARITY[spec["r"]]
        x0 = 14 + (i % cols) * cw
        y0 = 90 + (i // cols) * ch
        rounded(d, [x0 + 4, y0 + 4, x0 + cw - 4, y0 + ch - 4], r=14, fill=mix(BG_BOT, rcol, 0.16), outline=mix(BG_BOT, rcol, 0.6), width=2)
        d.rectangle([x0 + 18, y0 + 4, x0 + cw - 18, y0 + 7], fill=rcol)
        img.alpha_composite(sprite_scaled(code, 96), (x0 + (cw - 96) // 2, y0 + 14))
        d = ImageDraw.Draw(img)
        nm = T(spec["name"], 18)
        d.text((x0 + cw // 2, y0 + 120), nm, font=fit_font(d, nm, 15, cw - 22), fill=(255, 255, 255), anchor="mm")
        d.text((x0 + 14, y0 + 140), f"Cấp {lv}", font=get_font(13), fill=AMBER, anchor="lm")
        d.text((x0 + cw - 14, y0 + 140), f"#{pid}", font=get_font(12, False), fill=(150, 165, 188), anchor="rm")
        bar(d, x0 + 14, y0 + 150, cw - 28, 6, xr, rcol)
        st = T(status, 20)
        d.text((x0 + cw // 2, y0 + 166), st, font=get_font(12), fill=(120, 230, 150) if ready else (170, 184, 206), anchor="mm")
    # hàng trứng
    ey = 90 + rows * ch + 6
    rounded(d, [14, ey, W - 14, ey + egg_h - 4], r=14, fill=(16, 26, 42), outline=(48, 66, 96), width=2)
    d.text((28, ey + 14), T("Lò ấp"), font=get_font(14), fill=(170, 184, 206))
    if not eggs:
        d.text((W // 2, ey + egg_h // 2 + 6), T("Chưa có trứng đang ấp."), font=get_font(15, False), fill=(120, 134, 156), anchor="mm")
    for i, (ecode, prog, ready) in enumerate(eggs[:5]):
        cx = 110 + i * 130
        draw_egg(d, cx, ey + 50, 52, EGGS[ecode]["color"], 1.0 if ready else prog * 0.9)
        d.text((cx + 34, ey + 50), T("Sẵn sàng" if ready else f"{int(prog * 100)}%"), font=get_font(13),
               fill=(120, 230, 150) if ready else (170, 184, 206), anchor="lm")
    return img.convert("RGB")


# ==========================================
# ẢNH 3: KẾT QUẢ THÁM HIỂM
# ==========================================
def expedition_result(dest_name, rows, total):
    """rows: list[(code, lv, vàng, kết_quả 'ok'|'fail'|'treasure')]."""
    if not HAS_PIL:
        return None
    rows = rows[:10]
    W = 720
    H = 150 + max(1, len(rows)) * 64 + 24
    img = gradient(W, H, BG_TOP, BG_BOT).convert("RGBA")
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 6], fill=AMBER)
    shadow_text(d, (24, 20), T(dest_name), get_font(26), (255, 255, 255))
    d.text((26, 62), T("Đoàn thám hiểm đã trở về"), font=get_font(15, False), fill=(170, 184, 206))
    coin(d, 42, 108, 15)
    d.text((70, 108), f"+{total:,}", font=get_font(30), fill=(253, 227, 120), anchor="lm")
    tags = {"ok": ("Thành công", (120, 230, 150)), "treasure": ("Kho báu x2", AMBER), "fail": ("Về tay trắng", (236, 112, 99))}
    for i, (code, lv, gold, res) in enumerate(rows):
        y = 140 + i * 64
        spec = SPECIES[code]
        rname, rcol, _ = RARITY[spec["r"]]
        rounded(d, [20, y, W - 20, y + 56], r=12, fill=mix(BG_BOT, rcol, 0.14), outline=mix(BG_BOT, rcol, 0.5), width=1)
        img.alpha_composite(sprite_scaled(code, 48), (28, y + 4))
        d = ImageDraw.Draw(img)
        d.text((92, y + 18), T(spec["name"], 22), font=get_font(17), fill=(255, 255, 255), anchor="lm")
        d.text((92, y + 40), T(f"Cấp {lv} • {rname}"), font=get_font(12, False), fill=rcol, anchor="lm")
        label, col = tags[res]
        d.text((420, y + 28), T(label), font=get_font(14), fill=col, anchor="lm")
        d.text((W - 36, y + 28), f"+{gold:,}", font=get_font(18), fill=(253, 227, 120), anchor="rm")
    return img.convert("RGB")
