"""Bộ dụng cụ vẽ (Pillow): font, màu, chữ, thanh máu và chân dung nhân vật.

Toàn bộ hình do code tự vẽ (sân khấu giấy cắt riêng từng nhân vật + avatar người chơi), KHÔNG tải ảnh từ mạng.
Muốn dùng tranh riêng: bỏ file vào jjk/art/<id>.png (hoặc .jpg/.webp), bot sẽ tự dùng làm chân dung.
"""
import glob
import io
import math
import os
import random
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

from . import config as C

HERE = os.path.dirname(os.path.abspath(__file__))

# ---------------------------------------------------------------- font
_LATIN = ["DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
          "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
          "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf", "C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/arialbd.ttf",
          "/System/Library/Fonts/Supplemental/Arial Bold.ttf", "/Library/Fonts/Arial Bold.ttf"]
_CJK = ["/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc", "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/opentype/noto/NotoSerifCJK-Bold.ttc", "/usr/share/fonts/truetype/noto/NotoSansCJK-Bold.ttc",
        "/usr/share/fonts/noto-cjk/NotoSansCJK-Bold.ttc", "/usr/share/fonts/google-noto-cjk/NotoSansCJK-Bold.ttc",
        "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc", "C:/Windows/Fonts/YuGothB.ttc", "C:/Windows/Fonts/meiryob.ttc",
        "C:/Windows/Fonts/msgothic.ttc", "/System/Library/Fonts/Hiragino Sans GB.ttc",
        "/System/Library/Fonts/ヒラギノ角ゴシック W6.ttc"]


def _first_font(user_path, local_globs, candidates):
    paths = []
    if user_path:
        paths.append(user_path)
    for g in local_globs:
        paths += sorted(glob.glob(os.path.join(HERE, "fonts", g)))
    paths += candidates
    for p in paths:
        if p and os.path.exists(p):
            return p
    return None


@lru_cache(maxsize=None)
def _paths():
    return (_first_font(C.bal("images.font_latin"), ["*Bold*.ttf", "*Bold*.otf", "*.ttf"], _LATIN),
            _first_font(C.bal("images.font_cjk"), ["*CJK*", "*JP*", "*Gothic*", "*Mincho*"], _CJK))


@lru_cache(maxsize=256)
def font(size, cjk=False):
    latin, cjkp = _paths()
    p = cjkp if cjk else latin
    if p:
        try:
            return ImageFont.truetype(p, int(size))
        except Exception:
            pass
    try:
        return ImageFont.load_default(int(size))
    except TypeError:  # Pillow cũ
        return ImageFont.load_default()


def has_cjk():
    return _paths()[1] is not None


def _is_cjk(ch):
    o = ord(ch)
    return o >= 0x2E80


def _runs(s):
    out, cur, kind = [], "", None
    for ch in s:
        k = _is_cjk(ch)
        if kind is None or k == kind:
            cur += ch
        else:
            out.append((cur, kind))
            cur = ch
        kind = k
    if cur:
        out.append((cur, kind))
    return out


def text_w(s, size, spacing=0):
    w = 0
    for run, k in _runs(s):
        w += font(size, k).getlength(run) + spacing * len(run)
    return w


def draw_text(d, xy, s, size, fill=(255, 255, 255, 255), anchor="l", shadow=None, stroke=0, stroke_fill=(0, 0, 0, 255), spacing=0):
    """Vẽ chữ (tự đổi font cho chữ Hán/Nhật). anchor: l/m/r theo chiều ngang, căn giữa theo chiều dọc."""
    x, y = xy
    w = text_w(s, size, spacing)
    if anchor == "m":
        x -= w / 2
    elif anchor == "r":
        x -= w
    for run, k in _runs(s):
        f = font(size, k)
        if shadow:
            d.text((x + shadow[0], y + shadow[1]), run, font=f, fill=shadow[2], anchor="lm")
        d.text((x, y), run, font=f, fill=fill, anchor="lm", stroke_width=stroke, stroke_fill=stroke_fill)
        x += f.getlength(run) + spacing * len(run)
    return w


def fit_text(s, size, maxw, min_size=10):
    while size > min_size and text_w(s, size) > maxw:
        size -= 1
    if text_w(s, size) > maxw:
        while len(s) > 1 and text_w(s + "…", size) > maxw:
            s = s[:-1]
        s += "…"
    return s, size


def wrap(s, size, maxw):
    lines, cur = [], ""
    for word in s.split():
        t = (cur + " " + word).strip()
        if text_w(t, size) <= maxw or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines


# ---------------------------------------------------------------- màu
def hex_rgb(h, default=(149, 165, 166)):
    try:
        h = str(h).lstrip("#")
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
    except Exception:
        return default


def mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def lighten(c, t):
    return mix(c, (255, 255, 255), t)


def darken(c, t):
    return mix(c, (0, 0, 0), t)


def luma(c):
    return 0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2]


def vivid(c):
    """Màu nhân vật quá tối (vd Megumi #2c3e50) sẽ khó nhìn trên nền tối -> sáng lên một chút để làm màu nhấn."""
    return lighten(c, 0.45) if luma(c) < 70 else (lighten(c, 0.15) if luma(c) < 110 else c)


RARITY = {"common": (154, 165, 177), "rare": (74, 163, 255), "epic": (180, 107, 255), "legendary": (255, 197, 74)}
RARITY_VN = {"common": "THƯỜNG", "rare": "HIẾM", "epic": "CỰC HIẾM", "legendary": "HUYỀN THOẠI"}


def a(c, alpha):
    return (c[0], c[1], c[2], int(alpha))


# ---------------------------------------------------------------- hình cơ bản
def gradient(size, top, bottom):
    w, h = size
    g = Image.linear_gradient("L").resize((w, h))
    return Image.composite(Image.new("RGB", size, bottom), Image.new("RGB", size, top), g)


def radial(size, center, radius, col, alpha=255):
    """Quầng sáng tròn mờ dần ra ngoài (RGBA)."""
    m = Image.radial_gradient("L").resize((int(radius * 2), int(radius * 2)))
    m = ImageOps.invert(m.point(lambda v: min(255, v * 255 // 180))).point(lambda v: int(v * alpha / 255))
    layer = Image.new("RGBA", size, (0, 0, 0, 0))
    solid = Image.new("RGBA", m.size, col + (255,))
    solid.putalpha(m)
    layer.paste(solid, (int(center[0] - radius), int(center[1] - radius)), solid)
    return layer


def glow_blob(img, center, radius, col, alpha=255):
    """Quầng sáng tròn mờ dần, vẽ thẳng lên ảnh RGB."""
    m = Image.radial_gradient("L").resize((int(radius * 2), int(radius * 2)))
    m = ImageOps.invert(m.point(lambda v: min(255, v * 255 // 180))).point(lambda v: int(v * alpha / 255))
    img.paste(Image.new("RGB", m.size, tuple(col)), (int(center[0] - radius), int(center[1] - radius)), m)
    return img


def glow_text(img, xy, s, size, fill, glow_col=None, anchor="m", radius=8, strength=1.0, spacing=0):
    """Chữ có quầng sáng. Trả về ảnh cùng mode với ảnh vào."""
    glow_col = glow_col or fill
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)
    draw_text(ld, xy, s, size, a(glow_col, 255), anchor, spacing=spacing, stroke=2, stroke_fill=a(glow_col, 255))
    layer = layer.filter(ImageFilter.GaussianBlur(radius))
    if strength != 1.0:
        layer.putalpha(layer.getchannel("A").point(lambda v: min(255, int(v * strength))))
    top = Image.new("RGBA", img.size, (0, 0, 0, 0))
    td = ImageDraw.Draw(top)
    draw_text(td, xy, s, size, a(fill, 255), anchor, shadow=(2, 2, (0, 0, 0, 160)), spacing=spacing)
    base = img.convert("RGBA")
    base.alpha_composite(layer)
    base.alpha_composite(top)
    return base.convert(img.mode if img.mode in ("RGB", "RGBA") else "RGB")


def rrect(d, box, r, fill=None, outline=None, width=1):
    d.rounded_rectangle(box, r, fill=fill, outline=outline, width=width)


def bar(img, box, ratio, col_a, col_b, back=(10, 12, 20), label=None, label_size=13, radius=None):
    """Thanh tiến độ bo tròn có gradient + chữ ở giữa."""
    x0, y0, x1, y1 = [int(v) for v in box]
    w, h = x1 - x0, y1 - y0
    r = radius if radius is not None else h // 2
    d = ImageDraw.Draw(img, "RGBA")
    rrect(d, (x0 - 1, y0 - 1, x1 + 1, y1 + 1), r + 1, fill=(0, 0, 0, 150))
    rrect(d, (x0, y0, x1, y1), r, fill=a(back, 255))
    ratio = max(0.0, min(1.0, ratio))
    fw = int(w * ratio)
    if fw > 0:
        fw = max(fw, h)
        grad = Image.linear_gradient("L").rotate(90).resize((fw, h))
        fillimg = Image.composite(Image.new("RGB", (fw, h), col_b), Image.new("RGB", (fw, h), col_a), grad.transpose(Image.FLIP_LEFT_RIGHT))
        mask = Image.new("L", (fw, h), 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, fw - 1, h - 1), r, fill=255)
        img.paste(fillimg.convert(img.mode if img.mode != "RGBA" else "RGB"), (x0, y0), mask)
        d.rounded_rectangle((x0 + 2, y0 + 1, x0 + fw - 3, y0 + max(2, h // 3)), max(1, r // 2), fill=(255, 255, 255, 55))
    if label:
        draw_text(d, (x0 + w / 2, y0 + h / 2 - 1), label, label_size, (255, 255, 255, 255), "m", shadow=(1, 1, (0, 0, 0, 200)))


def hp_colors(ratio):
    if ratio > 0.5:
        return (46, 204, 113), (39, 174, 96)
    if ratio > 0.25:
        return (241, 196, 15), (230, 126, 34)
    return (231, 76, 60), (192, 57, 43)


def vignette(img, strength=0.55):
    m = Image.radial_gradient("L").resize(img.size)
    m = m.point(lambda v: int(max(0, v - 90) * strength * 1.6))
    black = Image.new("RGB", img.size, (0, 0, 0))
    out = img.convert("RGB")
    out.paste(black, (0, 0), m)
    return out


# ---------------------------------------------------------------- dữ liệu thẩm mỹ riêng từng nhân vật
def base_id(cid):
    return cid[5:] if cid.startswith("boss_") else cid


MONO = {"itadori": "悠", "nobara": "薔", "panda": "熊", "megumi": "恵", "inumaki": "棘", "nanami": "七", "maki": "真",
        "hanami": "花", "toji": "甚", "mahito": "人", "jogo": "漏", "geto": "傑", "gojo": "悟", "sukuna": "宿",
        "yuta": "憂", "hakari": "秤"}
MONO_LATIN = {"itadori": "Y", "nobara": "N", "panda": "P", "megumi": "M", "inumaki": "T", "nanami": "K", "maki": "M",
              "hanami": "H", "toji": "T", "mahito": "M", "jogo": "J", "geto": "G", "gojo": "G", "sukuna": "S",
              "yuta": "Y", "hakari": "H"}
MOTIF = {"itadori": "bolt", "nobara": "nail", "panda": "yin", "megumi": "shadow", "inumaki": "wave", "nanami": "grid",
         "maki": "slash", "hanami": "leaf", "toji": "slash", "mahito": "stitch", "jogo": "flame", "geto": "shadow",
         "gojo": "orb", "sukuna": "slash", "yuta": "ring", "hakari": "dice"}

def mono_char(cid):
    b = base_id(cid)
    if has_cjk() and b in MONO:
        return MONO[b]
    return MONO_LATIN.get(b, b[:1].upper() or "?")


# ---------------------------------------------------------------- thế giới "giấy cắt lớp"
# Mỗi nhân vật là một sân khấu 5 lớp giấy cắt xếp chồng, đổ bóng lên nhau; lãnh địa chính là sân khấu đó
# bật lên như sách pop-up. Mép giấy mỗi nhân vật một kiểu (xem _ridge). Không có ánh neon, không dùng cảnh trong phim.
PAD = 24  # mỗi lớp rộng hơn khung PAD px mỗi bên để khi trôi nhẹ không lộ mép
TEETH = {"nail": 16, "bolt": 7, "grid": 8, "slash": 6, "yin": 3, "wave": 7, "leaf": 6, "flame": 7, "stitch": 4, "shadow": 3}


def _ridge(kind, rng):
    """f(u) -> [0,1]: dáng mép trên của một lớp giấy (u = vị trí tính theo 'răng')."""
    if kind == "slash":
        return lambda u: 1 - (u % 1)
    if kind == "nail":
        return lambda u: max(0.0, 1 - abs((u % 1) - .5) * 7)
    if kind == "flame":
        return lambda u: math.sin(math.pi * (u % 1) ** .8) ** 1.6
    if kind in ("wave", "yin"):
        return lambda u: math.sqrt(max(0.0, 1 - (2 * (u % 1) - 1) ** 2))
    if kind == "leaf":
        return lambda u: (1 - abs(2 * (u % 1) - 1)) ** .6
    if kind == "bolt":
        hs = [rng.uniform(.3, 1) for _ in range(256)]
        return lambda u: hs[int(u) % 256] * (1 - abs(2 * (u % 1) - 1))
    if kind == "grid":
        hs = [rng.choice((.25, .5, .75, 1)) for _ in range(256)]
        return lambda u: hs[int(u) % 256]
    if kind == "stitch":
        ph = [rng.uniform(0, 6.3) for _ in range(2)]
        return lambda u: .5 + .25 * math.sin(u * 2.3 + ph[0]) + .25 * math.sin(u * 5.1 + ph[1])
    return lambda u: .5 + .5 * math.sin(6.283 * u)  # shadow: sóng mềm


def _rot(x, y, ang):
    return x * math.cos(ang) - y * math.sin(ang), x * math.sin(ang) + y * math.cos(ang)


def _cut(kind, i, n, rng, w, h, m, d, var=(1.0, 1)):
    """Vẽ lớp giấy thứ i (0 = xa nhất) vào mặt nạ m (L, kích thước + PAD)."""
    P, k, mn = PAD, i / (n - 1), min(w, h)
    if kind == "orb":  # các đĩa giấy đồng tâm lệch nhẹ như đường hầm
        r = mn * (.8 - .15 * i)
        cx, cy = w * .5 + P + rng.uniform(-.04, .04) * w, h * .48 + P
        d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=255)
    elif kind == "ring":  # vòng giấy mảnh giao nhau
        for _ in range(2):
            r, cx, cy = mn * rng.uniform(.25, .85), rng.uniform(0, w) + P, rng.uniform(.1, .9) * h + P
            d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=255)
            r -= mn * (.045 + .01 * i)
            d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=0)
    elif kind == "dice":  # quân xúc xắc giấy, lớp gần nhất được đục lỗ chấm
        for _ in range((7, 6, 5, 4, 3)[i]):
            s, cx, cy, ang = mn * (.1 + .03 * i), rng.uniform(.05, .95) * w + P, rng.uniform(.05, .95) * h + P, rng.uniform(-.6, .6)
            d.polygon([(cx + _rot(sx * s, sy * s, ang)[0], cy + _rot(sx * s, sy * s, ang)[1]) for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))], fill=255)
            if i == n - 1:
                for px, py in ((-.45, -.45), (.45, .45), (0, 0), (-.45, .45), (.45, -.45))[:rng.choice((1, 3, 5))]:
                    qx, qy = _rot(px * s, py * s, ang)
                    d.ellipse((cx + qx - s * .13, cy + qy - s * .13, cx + qx + s * .13, cy + qy + s * .13), fill=0)
    else:
        f, nt = _ridge(kind, rng), TEETH.get(kind, 5) * (1.6 - k) * var[0]
        per, off, amp, y0 = w / nt, rng.uniform(0, w), h * (.1 + .1 * k), h * (.3 + .14 * i)
        pts = [(x, y0 - amp * f(var[1] * (x - P + off) / per + 400) + P) for x in range(0, w + 2 * P + 1, 6)]
        d.polygon([(0, h + 2 * P)] + pts + [(w + 2 * P, h + 2 * P)], fill=255)
        if kind == "stitch":  # đục lỗ may dọc mép như giấy đục lỗ
            for j in range(0, len(pts) - 1, 2):
                d.line((pts[j][0], pts[j][1] + 9, pts[j + 1][0], pts[j + 1][1] + 9), fill=0, width=2)


@lru_cache(maxsize=48)
def _layers(kind, col, w, h, seed):
    """(nền giấy, [(mặt nạ, màu, bóng)]) từ xa đến gần. Có cache: một nhân vật chỉ dựng một lần."""
    rng, n = random.Random(seed), 5
    bg = gradient((w, h), lighten(col, .62), lighten(col, .3))
    bg = Image.blend(bg, Image.effect_noise((w, h), 26).convert("RGB"), .05)  # thớ giấy
    layers = []
    for i in range(n):
        m = Image.new("L", (w + 2 * PAD, h + 2 * PAD), 0)
        _cut(kind, i, n, rng, w, h, m, ImageDraw.Draw(m), (.7 + (seed % 6) * .12, 1 - 2 * (seed % 2)))
        c = mix(lighten(col, .42), darken(col, .84), i / (n - 1))
        if kind == "yin":  # lớp trắng đen xen kẽ
            c = (238, 233, 220) if i % 2 == 0 else (28, 28, 34)
        sh = m.filter(ImageFilter.GaussianBlur(5)).point(lambda v: int(v * .55))
        layers.append((m, c, sh))
    return bg, layers


def scene(kind, col, w, h, seed, p=1.0, t=0.0):
    """Sân khấu giấy cắt (RGB). p: 0 -> 1 các lớp trồi lên lần lượt (pop-up); t: pha trôi nhẹ của các lớp."""
    bg, layers = _layers(kind, tuple(col), int(w), int(h), seed)
    img = bg.copy()
    for i, (m, c, sh) in enumerate(layers):
        e = min(1.0, max(0.0, (p - i * .1) / .5))
        if e <= 0:
            continue
        e = 1 - (1 - e) ** 3
        dx, dy = int(math.sin(t * 6.283 + i * 1.3) * (1 + i) * 1.6), int((1 - e) * h * 1.05)
        img.paste((0, 0, 0), (-PAD + dx, -PAD + dy - 7), sh)  # bóng đổ lên lớp phía sau
        img.paste(c, (-PAD + dx, -PAD + dy), m)
    return img


@lru_cache(maxsize=64)
def _avatar(data, d):
    im = Image.open(io.BytesIO(data)).convert("RGBA")
    base = Image.new("RGBA", im.size, (244, 238, 224, 255))
    base.alpha_composite(im)
    return ImageOps.fit(base.convert("RGB"), (d, d), Image.LANCZOS)


def seal(img, center, d, col, avatar=None, glyph=None):
    """Đĩa giấy tròn đặt lên ảnh: avatar người chơi (bytes ảnh) hoặc ký hiệu nhân vật khi không có avatar."""
    S, R = 4, d // 2
    rim = max(3, d // 14)
    cx, cy = int(center[0]), int(center[1])
    sh = Image.new("L", img.size, 0)
    ImageDraw.Draw(sh).ellipse((cx - R, cy - R + 6, cx + R, cy + R + 6), fill=150)
    img.paste((0, 0, 0), (0, 0), sh.filter(ImageFilter.GaussianBlur(6)))
    big = Image.new("RGBA", (d * S, d * S), (0, 0, 0, 0))
    bd = ImageDraw.Draw(big, "RGBA")
    bd.ellipse((0, 0, d * S - 1, d * S - 1), fill=(244, 238, 224, 255))
    inner = (d - 2 * rim) * S
    circle = Image.new("L", (inner, inner), 0)
    ImageDraw.Draw(circle).ellipse((0, 0, inner - 1, inner - 1), fill=255)
    if avatar:
        big.paste(_avatar(avatar, inner), (rim * S, rim * S), circle)
    else:
        big.paste(darken(col, .8), (rim * S, rim * S), circle)
        draw_text(bd, (d * S / 2, d * S / 2), glyph or "?", int(inner * .62), (244, 238, 224, 255), "m")
    bd.ellipse((rim * S - 2 * S, rim * S - 2 * S, (d - rim) * S + 2 * S, (d - rim) * S + 2 * S), outline=a(col, 255), width=2 * S)
    out = big.resize((d, d), Image.LANCZOS)
    img.paste(out, (cx - R, cy - R), out)
    return img


@lru_cache(maxsize=64)
def _custom_art(cid):
    for stem in (cid, base_id(cid)):
        for ext in ("png", "jpg", "jpeg", "webp"):
            p = os.path.join(HERE, "art", f"{stem}.{ext}")
            if os.path.exists(p):
                try:
                    return Image.open(p).convert("RGB")
                except Exception:
                    return None
    return None


_PORTRAITS = {}


def portrait(char, w, h, avatar=None):
    """Chân dung (RGB, w x h): sân khấu giấy cắt của nhân vật + đĩa giữa (avatar người chơi; Bot/Boss/thẻ thông tin dùng ký hiệu).
    Ưu tiên tranh riêng trong jjk/art/ (khi đó avatar thành huy hiệu nhỏ ở góc)."""
    w, h = int(w), int(h)
    key = (char["id"], w, h)
    col = vivid(hex_rgb(char.get("color")))
    custom = _custom_art(char["id"])
    bg = _PORTRAITS.get(key)
    if bg is None:
        bg = ImageOps.fit(custom, (w, h), centering=(0.5, 0.25)) if custom is not None else \
            vignette(scene(MOTIF.get(base_id(char["id"]), "ring"), col, w, h, sum(map(ord, char["id"]))), .3)
        if len(_PORTRAITS) > 120:
            _PORTRAITS.clear()
        _PORTRAITS[key] = bg
    img = bg.copy()
    if custom is None:
        seal(img, (w / 2, h * .48), int(min(w, h) * .56), col, avatar, mono_char(char["id"]))
    elif avatar:
        d = int(min(w, h) * .3)
        seal(img, (d // 2 + 10, h - d // 2 - 10), d, col, avatar)
    return img


def grayscale(img, dim=0.55):
    g = ImageOps.grayscale(img).convert("RGB")
    return Image.blend(g, Image.new("RGB", g.size, (0, 0, 0)), dim)


def frame_border(img, col, width=4, glow=False):
    """Viền màu (có thể phát sáng) quanh ảnh RGB."""
    w, h = img.size
    d = ImageDraw.Draw(img, "RGBA")
    if glow:
        for i in range(6, 0, -1):
            d.rectangle((i, i, w - 1 - i, h - 1 - i), outline=a(col, 18 * (7 - i)), width=1)
    d.rectangle((0, 0, w - 1, h - 1), outline=a(col, 255), width=width)
    return img
