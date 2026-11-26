"""
game_images.py — Bộ vẽ ảnh dùng chung cho toàn bộ bot (Pillow).

• Tự tìm font hỗ trợ tiếng Việt (DejaVu / Liberation / Noto / Arial...).
  Nếu máy chủ không có font nào, tự động bỏ dấu để ảnh vẫn đọc được.
  👉 Muốn chữ có dấu 100%: tải DejaVuSans-Bold.ttf bỏ vào  assets/fonts/
• Không dùng emoji trong ảnh (font không vẽ được) — dùng hình vẽ thay thế.
• Mọi hàm vẽ là hàm đồng bộ → gọi bằng `await asyncio.to_thread(...)` để không treo bot.
"""
import io
import os
import re
import unicodedata
from functools import lru_cache

try:
    from PIL import Image, ImageDraw, ImageFont, ImageFilter
    HAS_PIL = True
except ImportError:  # bot vẫn chạy, chỉ là không có ảnh
    HAS_PIL = False
    Image = ImageDraw = ImageFont = ImageFilter = None

try:
    import discord
except ImportError:  # cho phép test không cần discord.py
    discord = None

RESAMPLE = getattr(getattr(Image, "Resampling", Image), "LANCZOS", None) if HAS_PIL else None

# ==========================================
# FONT & VĂN BẢN
# ==========================================
_BASE = os.path.dirname(os.path.abspath(__file__))
_FONT_BOLD = [
    os.path.join(_BASE, "assets", "fonts", "DejaVuSans-Bold.ttf"),
    os.path.join(_BASE, "assets", "fonts", "BeVietnamPro-Bold.ttf"),
    "DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
    "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf",
    "C:\\Windows\\Fonts\\arialbd.ttf",
    "/Library/Fonts/Arial Bold.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "arialbd.ttf",
]
_FONT_REG = [
    os.path.join(_BASE, "assets", "fonts", "DejaVuSans.ttf"),
    "DejaVuSans.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
    "C:\\Windows\\Fonts\\arial.ttf",
    "/Library/Fonts/Arial.ttf",
    "/System/Library/Fonts/Supplemental/Arial.ttf",
    "arial.ttf",
]


@lru_cache(maxsize=1)
def has_unicode_font():
    """True nếu tìm được 1 font TTF thật (đủ dấu tiếng Việt)."""
    if not HAS_PIL:
        return False
    for path in _FONT_BOLD + _FONT_REG:
        try:
            ImageFont.truetype(path, 12)
            return True
        except Exception:
            continue
    return False


@lru_cache(maxsize=128)
def get_font(size, bold=True):
    if not HAS_PIL:
        return None
    for path in (_FONT_BOLD if bold else _FONT_REG) + (_FONT_REG if bold else _FONT_BOLD):
        try:
            return ImageFont.truetype(path, size)
        except Exception:
            continue
    try:
        return ImageFont.load_default(size=size)
    except Exception:
        return ImageFont.load_default()


def strip_diacritics(s):
    s = s.replace("đ", "d").replace("Đ", "D")
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def strip_emoji(s):
    out = []
    for ch in str(s):
        o = ord(ch)
        if o in (0xFE0F, 0x200D, 0x20E3) or o >= 0x2190:
            continue
        out.append(ch)
    return re.sub(r"\s+", " ", "".join(out)).strip()


def T(s, max_len=None):
    """Làm sạch chữ để vẽ lên ảnh: bỏ emoji, bỏ dấu nếu thiếu font, cắt ngắn."""
    s = strip_emoji(s)
    s = re.sub(r"[*_`~]", "", s)
    if not has_unicode_font():
        s = strip_diacritics(s)
    if max_len and len(s) > max_len:
        s = s[: max_len - 3].rstrip() + "..."
    return s


def text_w(draw, text, font):
    try:
        return draw.textlength(text, font=font)
    except Exception:
        return len(text) * getattr(font, "size", 10) * 0.6


def fit_font(draw, text, size, max_w, bold=True, min_size=9):
    """Giảm cỡ chữ cho vừa bề ngang."""
    while size > min_size:
        f = get_font(size, bold)
        if text_w(draw, text, f) <= max_w:
            return f
        size -= 1
    return get_font(min_size, bold)


def wrap_text(draw, text, font, max_w):
    words = text.split()
    lines, cur = [], ""
    for w in words:
        test = (cur + " " + w).strip()
        if text_w(draw, test, font) <= max_w:
            cur = test
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def shadow_text(draw, xy, text, font, fill, shadow=(0, 0, 0), offset=2, anchor="la"):
    x, y = xy
    draw.text((x + offset, y + offset), text, font=font, fill=shadow, anchor=anchor)
    draw.text((x, y), text, font=font, fill=fill, anchor=anchor)


# ==========================================
# HÌNH KHỐI CƠ BẢN
# ==========================================
def gradient(w, h, top, bottom):
    img = Image.new("RGB", (w, h), top)
    d = ImageDraw.Draw(img)
    for y in range(h):
        t = y / max(1, h - 1)
        c = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
        d.line([(0, y), (w, y)], fill=c)
    return img


def mix(c1, c2, t):
    t = max(0.0, min(1.0, t))
    return tuple(int(c1[i] + (c2[i] - c1[i]) * t) for i in range(3))


def rounded(draw, box, r=10, fill=None, outline=None, width=1):
    draw.rounded_rectangle(box, radius=r, fill=fill, outline=outline, width=width)


def bar(draw, x, y, w, h, ratio, fill, bg=(35, 40, 48), outline=None, reverse=False):
    ratio = max(0.0, min(1.0, ratio))
    rounded(draw, [x, y, x + w, y + h], r=h // 2, fill=bg, outline=outline)
    fw = int((w - 2) * ratio)
    if fw > 0:
        if reverse:
            rounded(draw, [x + w - 1 - fw, y + 1, x + w - 1, y + h - 1], r=max(1, h // 2 - 1), fill=fill)
        else:
            rounded(draw, [x + 1, y + 1, x + 1 + fw, y + h - 1], r=max(1, h // 2 - 1), fill=fill)


def coin(draw, cx, cy, r, fill=(241, 196, 15), edge=(184, 134, 11)):
    draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=fill, outline=edge, width=2)
    draw.ellipse([cx - r + 4, cy - r + 4, cx + r - 4, cy + r - 4], outline=edge, width=1)


def circle_avatar(data, size):
    """Cắt avatar (bytes) thành hình tròn. Không có data → vẽ hình người mặc định."""
    out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    try:
        av = Image.open(io.BytesIO(data)).convert("RGBA").resize((size, size), RESAMPLE)
    except Exception:
        av = Image.new("RGBA", (size, size), (52, 73, 94, 255))
        d = ImageDraw.Draw(av)
        d.ellipse([size * 0.34, size * 0.2, size * 0.66, size * 0.5], fill=(189, 195, 199, 255))
        d.ellipse([size * 0.2, size * 0.55, size * 0.8, size * 1.1], fill=(189, 195, 199, 255))
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).ellipse([0, 0, size - 1, size - 1], fill=255)
    out.paste(av, (0, 0), mask)
    return out


def to_file(img, filename):
    buf = io.BytesIO()
    img.convert("RGB").save(buf, format="PNG", optimize=True)
    buf.seek(0)
    return discord.File(buf, filename=filename) if discord else buf


# ==========================================
# CỜ QUỐC GIA (vẽ bằng hình, không dùng emoji)
# ==========================================
FLAG_SPECS = {
    "anh": ("uk", None),
    "phap": ("v", [(0, 38, 160), (255, 255, 255), (237, 41, 57)]),
    "nga": ("h", [(255, 255, 255), (0, 57, 166), (213, 43, 30)]),
    "y": ("v", [(0, 146, 70), (255, 255, 255), (206, 43, 55)]),
    "my": ("us", None),
    "duc": ("h", [(20, 20, 20), (255, 255, 255), (221, 0, 0)]),
    "aohung": ("h", [(25, 25, 25), (252, 209, 22)]),
    "ottoman": ("ot", None),
    "bulgaria": ("h", [(255, 255, 255), (0, 150, 110), (214, 38, 18)]),
}


def draw_flag(draw, x, y, w, h, code):
    kind, cols = FLAG_SPECS.get(code, ("h", [(120, 120, 120), (200, 200, 200)]))
    if kind == "h":
        n = len(cols)
        for i, c in enumerate(cols):
            draw.rectangle([x, y + h * i // n, x + w, y + h * (i + 1) // n], fill=c)
    elif kind == "v":
        n = len(cols)
        for i, c in enumerate(cols):
            draw.rectangle([x + w * i // n, y, x + w * (i + 1) // n, y + h], fill=c)
    elif kind == "uk":
        draw.rectangle([x, y, x + w, y + h], fill=(1, 33, 105))
        draw.line([(x, y), (x + w, y + h)], fill=(255, 255, 255), width=max(2, h // 5))
        draw.line([(x, y + h), (x + w, y)], fill=(255, 255, 255), width=max(2, h // 5))
        draw.line([(x, y), (x + w, y + h)], fill=(200, 16, 46), width=max(1, h // 10))
        draw.line([(x, y + h), (x + w, y)], fill=(200, 16, 46), width=max(1, h // 10))
        draw.rectangle([x + w // 2 - h // 6, y, x + w // 2 + h // 6, y + h], fill=(255, 255, 255))
        draw.rectangle([x, y + h // 2 - h // 6, x + w, y + h // 2 + h // 6], fill=(255, 255, 255))
        draw.rectangle([x + w // 2 - h // 10, y, x + w // 2 + h // 10, y + h], fill=(200, 16, 46))
        draw.rectangle([x, y + h // 2 - h // 10, x + w, y + h // 2 + h // 10], fill=(200, 16, 46))
    elif kind == "us":
        sh = h / 7.0
        for i in range(7):
            draw.rectangle([x, y + int(sh * i), x + w, y + int(sh * (i + 1))],
                           fill=(178, 34, 52) if i % 2 == 0 else (255, 255, 255))
        draw.rectangle([x, y, x + int(w * 0.42), y + int(sh * 4)], fill=(60, 59, 110))
    elif kind == "ot":
        draw.rectangle([x, y, x + w, y + h], fill=(200, 16, 46))
        r = int(h * 0.3)
        cx, cy = x + int(w * 0.4), y + h // 2
        draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(255, 255, 255))
        r2 = int(r * 0.82)
        draw.ellipse([cx - r2 + r // 2, cy - r2, cx + r2 + r // 2, cy + r2], fill=(200, 16, 46))
        sr = max(2, h // 9)
        sx = x + int(w * 0.62)
        draw.ellipse([sx - sr, cy - sr, sx + sr, cy + sr], fill=(255, 255, 255))
    draw.rectangle([x, y, x + w, y + h], outline=(15, 15, 15), width=1)


# ==========================================
# ẢNH HỒ SƠ NGƯỜI CHƠI
# ==========================================
def profile_card(name, avatar_bytes, rank, money, ww1_wins, ww1_games,
                 heist_wins, heist_games, heist_loot, tech, streak=0, xd_wins=0, xd_games=0):
    if not HAS_PIL:
        return None
    W, H = 820, 450
    img = gradient(W, H, (20, 27, 44), (9, 11, 19))
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 6], fill=(241, 196, 15))
    for i in range(0, W, 40):  # hoa văn lưới mờ
        d.line([(i, 6), (i, H)], fill=(24, 31, 48))

    # Avatar + khung
    d.ellipse([30, 30, 188, 188], outline=(241, 196, 15), width=4)
    d.ellipse([36, 36, 182, 182], fill=(15, 18, 28))
    av = circle_avatar(avatar_bytes, 138)
    img.paste(av, (40, 40), av)

    d = ImageDraw.Draw(img)
    shadow_text(d, (212, 38), T(name, 22), fit_font(d, T(name, 22), 34, 570), (255, 255, 255))
    d.text((212, 86), T(rank), font=get_font(19), fill=(241, 196, 15))
    coin(d, 224, 134, 13)
    d.text((248, 120), f"{money:,} {T('Vàng')}", font=get_font(26), fill=(253, 227, 120))
    if streak > 0:
        rounded(d, [212, 158, 400, 186], r=14, fill=(39, 174, 96))
        d.text((306, 172), T(f"Điểm danh: chuỗi {streak} ngày"), font=get_font(13), fill=(255, 255, 255), anchor="mm")

    # 3 ô thống kê
    def panel(x, title, big, sub, ratio, color):
        rounded(d, [x, 212, x + 252, 322], r=14, fill=(26, 33, 52), outline=(52, 63, 92), width=2)
        d.text((x + 16, 224), T(title), font=get_font(14), fill=(150, 165, 190))
        d.text((x + 16, 246), big, font=get_font(30), fill=(255, 255, 255))
        d.text((x + 16, 284), T(sub), font=get_font(12, False), fill=(170, 180, 200))
        bar(d, x + 16, 304, 220, 8, ratio, color)

    r1 = ww1_wins / ww1_games if ww1_games else 0
    r2 = heist_wins / heist_games if heist_games else 0
    r3 = xd_wins / xd_games if xd_games else 0
    panel(24, "ĐẠI CHIẾN THẾ GIỚI I", f"{ww1_wins}/{ww1_games}", f"Tỉ lệ thắng {int(r1 * 100)}%", r1, (52, 152, 219))
    panel(284, "CƯỚP NGÂN HÀNG", f"{heist_wins}/{heist_games}", f"Tổng cướp {heist_loot:,} Vàng", r2, (231, 76, 60))
    panel(544, "XÌ DÁCH", f"{xd_wins}/{xd_games}", f"Tỉ lệ thắng {int(r3 * 100)}%", r3, (46, 204, 113))

    # Công nghệ
    d.text((28, 338), T("CÔNG NGHỆ QUÂN SỰ"), font=get_font(14), fill=(241, 196, 15))
    items = [("Pháo binh", "phaobinh", (231, 126, 34)), ("Thiết giáp", "thietgiap", (149, 165, 166)),
             ("Quân y", "quany", (46, 204, 113)), ("Tham mưu", "haucan", (155, 89, 182))]
    for i, (label, key, col) in enumerate(items):
        cx = 28 + (i % 2) * 400
        cy = 366 + (i // 2) * 38
        d.text((cx, cy), T(label), font=get_font(14), fill=(220, 225, 235))
        lv = int(tech.get(key, 0))
        for s in range(5):
            sx = cx + 120 + s * 42
            rounded(d, [sx, cy + 2, sx + 36, cy + 18], r=4, fill=col if s < lv else (35, 42, 60))
        d.text((cx + 340, cy), f"Lv.{lv}", font=get_font(14), fill=(200, 205, 215))
    return img


# ==========================================
# ẢNH BẢNG XẾP HẠNG
# ==========================================
def leaderboard_image(title, subtitle, rows):
    """rows: list[(tên, giá_trị_chuỗi, tỉ_lệ_0..1, mô_tả_phụ)]"""
    if not HAS_PIL:
        return None
    rows = rows[:10]
    W = 820
    H = 130 + max(1, len(rows)) * 54 + 20
    img = gradient(W, H, (22, 24, 40), (10, 11, 20))
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 6], fill=(241, 196, 15))
    shadow_text(d, (30, 24), T(title), get_font(30), (255, 255, 255))
    d.text((32, 72), T(subtitle), font=get_font(15, False), fill=(160, 170, 195))
    medals = [(241, 196, 15), (189, 195, 199), (205, 127, 50)]
    if not rows:
        d.text((W // 2, 190), T("Chưa có dữ liệu."), font=get_font(20), fill=(170, 175, 190), anchor="mm")
    for i, (name, value, ratio, sub) in enumerate(rows):
        y = 112 + i * 54
        rounded(d, [24, y, W - 24, y + 46], r=12, fill=(28, 32, 52) if i % 2 == 0 else (24, 27, 45))
        col = medals[i] if i < 3 else (70, 80, 110)
        d.ellipse([36, y + 7, 68, y + 39], fill=col)
        d.text((52, y + 23), str(i + 1), font=get_font(17), fill=(20, 20, 20) if i < 3 else (230, 230, 240), anchor="mm")
        d.text((82, y + 6), T(name, 20), font=get_font(18), fill=(255, 255, 255))
        d.text((82, y + 28), T(sub, 48), font=get_font(11, False), fill=(150, 160, 185))
        bar(d, 440, y + 17, 200, 12, ratio, col if i < 3 else (88, 101, 140))
        d.text((W - 40, y + 23), T(value), font=get_font(17), fill=(253, 227, 120), anchor="rm")
    return img


# ==========================================
# ẢNH CƯỚP NGÂN HÀNG
# ==========================================
ROLE_COLORS = {
    "HACKER": (52, 152, 219), "DEMO": (230, 126, 34), "GUNNER": (231, 76, 60), "DRIVER": (241, 196, 15),
    "THIEF": (155, 89, 182), "DISGUISE": (26, 188, 156), "MEDIC": (46, 204, 113), "BOSS": (189, 195, 199),
}


def heist_status_image(target_name, stage_idx, total_stages, hp, max_hp, alert, loot, crew):
    """crew: list[(tên_vai_ngắn, code_vai)]"""
    if not HAS_PIL:
        return None
    W, H = 860, 330
    tint = mix((14, 22, 40), (70, 12, 16), alert / 100.0)
    img = gradient(W, H, tint, (8, 9, 14))
    d = ImageDraw.Draw(img)
    for x in range(0, W, 30):
        d.line([(x, 0), (x, H)], fill=mix(tint, (255, 255, 255), 0.04))

    shadow_text(d, (28, 16), T(target_name, 44), fit_font(d, T(target_name, 44), 24, 640), (255, 255, 255))
    d.text((30, 52), T(f"CHẶNG {stage_idx}/{total_stages}"), font=get_font(14), fill=(241, 196, 15))

    # Còi báo động
    if alert >= 60:
        for r, a in ((26, 0.25), (18, 0.5), (10, 1.0)):
            d.ellipse([W - 56 - r, 42 - r, W - 56 + r, 42 + r], fill=mix(tint, (255, 60, 60), a))

    # Đường tiến độ chặng
    x0, x1, ty = 60, W - 60, 92
    d.line([(x0, ty), (x1, ty)], fill=(50, 58, 80), width=4)
    for i in range(total_stages):
        cx = x0 + (x1 - x0) * i // max(1, total_stages - 1)
        if i + 1 < stage_idx:
            d.ellipse([cx - 13, ty - 13, cx + 13, ty + 13], fill=(46, 204, 113))
            d.line([(cx - 6, ty), (cx - 2, ty + 5), (cx + 7, ty - 5)], fill=(255, 255, 255), width=3)
        elif i + 1 == stage_idx:
            d.ellipse([cx - 19, ty - 19, cx + 19, ty + 19], fill=mix(tint, (241, 196, 15), 0.35))
            d.ellipse([cx - 13, ty - 13, cx + 13, ty + 13], fill=(241, 196, 15))
            d.text((cx, ty), str(i + 1), font=get_font(14), fill=(20, 20, 20), anchor="mm")
        else:
            d.ellipse([cx - 13, ty - 13, cx + 13, ty + 13], fill=(26, 30, 46), outline=(80, 90, 120), width=2)
            d.text((cx, ty), str(i + 1), font=get_font(13), fill=(120, 130, 160), anchor="mm")

    # HP
    d.text((30, 132), T("SINH LỰC ĐỘI"), font=get_font(13), fill=(150, 165, 190))
    d.text((400, 132), f"{hp}/{max_hp}", font=get_font(15), fill=(255, 255, 255), anchor="ra")
    hp_ratio = hp / max(1, max_hp)
    bar(d, 30, 152, 370, 18, hp_ratio, mix((231, 76, 60), (46, 204, 113), hp_ratio))

    # Báo động
    d.text((450, 132), T("MỨC BÁO ĐỘNG"), font=get_font(13), fill=(150, 165, 190))
    d.text((830, 132), f"{alert}%", font=get_font(15), fill=(255, 255, 255), anchor="ra")
    bar(d, 450, 152, 380, 18, alert / 100.0, mix((241, 196, 15), (231, 76, 60), alert / 100.0))
    for t in (25, 50, 75):
        tx = 450 + int(380 * t / 100)
        d.line([(tx, 150), (tx, 172)], fill=(10, 12, 20), width=2)

    # Chiến lợi phẩm
    rounded(d, [30, 190, 830, 246], r=14, fill=(22, 27, 44), outline=(84, 70, 20), width=2)
    for i in range(3):
        coin(d, 62 + i * 8, 218 - i * 4, 14)
    d.text((110, 204), T("CHIẾN LỢI PHẨM"), font=get_font(12), fill=(170, 160, 110))
    d.text((110, 218), f"{loot:,} {T('Vàng')}", font=get_font(24), fill=(253, 227, 120))

    # Đội hình
    cw = min(100, (W - 60) // max(1, len(crew)) - 6)
    for i, (short, code) in enumerate(crew[:8]):
        cx = 30 + i * (cw + 6)
        col = ROLE_COLORS.get(code, (120, 130, 150))
        rounded(d, [cx, 266, cx + cw, 306], r=10, fill=mix((20, 24, 38), col, 0.28), outline=col, width=2)
        d.text((cx + cw // 2, 286), T(short, 12), font=fit_font(d, T(short, 12), 13, cw - 10), fill=(255, 255, 255), anchor="mm")
    return img


def heist_result_image(success, target_name, loot, rows, reason=""):
    """rows: list[(tên, vai, vàng, phản_bội_bool)]"""
    if not HAS_PIL:
        return None
    W = 860
    H = 250 + (len(rows[:8]) * 26 if success else 0) + (0 if success else 20)
    top, bot = ((12, 52, 34), (6, 16, 14)) if success else ((70, 14, 18), (14, 6, 8))
    img = gradient(W, H, top, bot)
    d = ImageDraw.Draw(img)
    accent = (46, 204, 113) if success else (231, 76, 60)
    d.rectangle([0, 0, W, 6], fill=accent)

    if success:
        for k in range(6):  # chồng tiền
            for j in range(k % 3 + 2):
                coin(d, W - 90 + (k % 3) * 22 - 20, 200 - j * 9 - (k // 3) * 6, 15)
        shadow_text(d, (30, 24), T("PHI VỤ THÀNH CÔNG"), get_font(38), (255, 255, 255))
    else:
        for x in range(0, W, 46):  # song sắt nhà tù
            d.rectangle([x + 18, 6, x + 26, H], fill=(8, 6, 8))
        shadow_text(d, (30, 24), T("BỊ BẮT — VÀO TÙ"), get_font(38), (255, 255, 255))
    d.text((32, 76), T(target_name, 52), font=get_font(18), fill=accent)
    if success:
        coin(d, 52, 134, 18)
        d.text((82, 116), f"{loot:,} {T('Vàng')}", font=get_font(34), fill=(253, 227, 120))
        for i, (name, role, gold, betray) in enumerate(rows[:8]):
            y = 170 + i * 26
            d.text((34, y), T(name, 16), font=get_font(15), fill=(255, 255, 255))
            d.text((250, y), T(role, 18), font=get_font(13, False), fill=(170, 190, 180))
            tag = T("PHẢN BỘI") if betray else T("Trung thành")
            d.text((470, y), tag, font=get_font(13), fill=(231, 76, 60) if betray else (46, 204, 113))
            d.text((650, y), f"+{gold:,}", font=get_font(15), fill=(253, 227, 120))
    else:
        d.text((32, 120), T("Toàn bộ chiến lợi phẩm bị tịch thu:"), font=get_font(15, False), fill=(220, 200, 200))
        d.text((32, 146), f"{loot:,} {T('Vàng')}", font=get_font(34), fill=(236, 112, 99))
        if reason:
            for i, line in enumerate(wrap_text(d, T(reason), get_font(14, False), W - 80)[:2]):
                d.text((32, 200 + i * 22), line, font=get_font(14, False), fill=(235, 215, 215))
    return img


# ==========================================
# FILE NHẬT KÝ .TXT (đính kèm cuối trận)
# ==========================================
def text_file(lines, filename, header=""):
    """Gộp các dòng log (bỏ ký hiệu markdown) thành file .txt gửi lên Discord."""
    body = "\n".join(re.sub(r"[*_`~]", "", str(l)) for l in lines)
    data = (header + "\n" if header else "") + body
    buf = io.BytesIO(data.encode("utf-8"))
    return discord.File(buf, filename=filename) if discord else buf
