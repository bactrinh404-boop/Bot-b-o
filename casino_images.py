"""
casino_images.py — Ảnh cho Tài Xỉu, Quay Hũ, Đoán Số (Pillow, dùng chung font/hàm vẽ của game_images).

• Không dùng emoji trong ảnh — mọi biểu tượng (xúc xắc, cherry, chuông, kim cương...) đều vẽ bằng hình.
• Hàm đồng bộ → gọi bằng `await asyncio.to_thread(...)`.
• Mỗi hàm trả về Image (hoặc None nếu máy chủ không có Pillow → game tự dùng embed chữ).
"""
import math
import random

from game_images import (HAS_PIL, Image, ImageDraw, ImageFilter, T, bar, coin, fit_font, get_font, gradient,
                         mix, rounded, shadow_text)

GOLD = (241, 196, 15)
GREEN = (46, 204, 113)
RED = (231, 76, 60)
GREY = (149, 165, 166)


def _rgba(img):
    return img.convert("RGBA")


def _glow(img, box, color, radius=14, alpha=170, r=18):
    """Quầng sáng mờ quanh một khung chữ nhật (img là RGBA)."""
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(layer).rounded_rectangle(box, radius=r, outline=color + (alpha,), width=8)
    img.alpha_composite(layer.filter(ImageFilter.GaussianBlur(radius)))


def _shadow(img, box, r=18, alpha=110, off=6, blur=6):
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    x0, y0, x1, y1 = box
    ImageDraw.Draw(layer).rounded_rectangle([x0 + off, y0 + off, x1 + off, y1 + off], radius=r, fill=(0, 0, 0, alpha))
    img.alpha_composite(layer.filter(ImageFilter.GaussianBlur(blur)))


def _banner(img, y, text, color, sub=""):
    """Dải thông báo kết quả ở giữa ảnh."""
    W = img.size[0]
    d = ImageDraw.Draw(img)
    rounded(d, [60, y, W - 60, y + 64], r=16, fill=mix((10, 14, 20), color, 0.28), outline=color, width=3)
    t = T(text)
    shadow_text(d, (W // 2, y + 22 if sub else y + 32), t, fit_font(d, t, 30, W - 160), (255, 255, 255), anchor="mm")
    if sub:
        d.text((W // 2, y + 48), T(sub), font=get_font(15, False), fill=mix(color, (255, 255, 255), 0.55), anchor="mm")


def _footer(img, y, bet, balance, label_mid="", mid_color=GOLD):
    W = img.size[0]
    d = ImageDraw.Draw(img)
    d.text((70, y), T("CƯỢC"), font=get_font(12), fill=(150, 165, 190))
    coin(d, 84, y + 32, 11)
    d.text((104, y + 18), f"{bet:,}", font=get_font(22), fill=(253, 227, 120))
    if label_mid:
        d.text((W // 2, y + 30), T(label_mid), font=get_font(18), fill=mid_color, anchor="mm")
    d.text((W - 70, y), T("SỐ DƯ"), font=get_font(12), fill=(150, 165, 190), anchor="ra")
    d.text((W - 70, y + 18), f"{balance:,}", font=get_font(22), fill=(255, 255, 255), anchor="ra")


# ==========================================
# TÀI XỈU
# ==========================================
_PIPS = {1: [(1, 1)], 2: [(0, 0), (2, 2)], 3: [(0, 0), (1, 1), (2, 2)], 4: [(0, 0), (2, 0), (0, 2), (2, 2)],
         5: [(0, 0), (2, 0), (1, 1), (0, 2), (2, 2)], 6: [(0, 0), (2, 0), (0, 1), (2, 1), (0, 2), (2, 2)]}


def _die_tile(size, value, tint=None):
    tile = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(tile)
    body = (250, 248, 240) if tint is None else mix((250, 248, 240), tint, 0.25)
    rounded(d, [2, 2, size - 3, size - 3], r=size // 6, fill=(200, 196, 186))
    rounded(d, [4, 4, size - 6, size - 6], r=size // 6, fill=body)
    rounded(d, [8, 8, size - 10, size - 10], r=size // 7, outline=(255, 255, 255), width=2)
    g = [size * 0.28, size * 0.5, size * 0.72]
    for cx, cy in _PIPS[value]:
        px, py = g[cx], g[cy]
        if value == 1:
            r, col = size * 0.14, (214, 40, 40)
        else:
            r, col = size * 0.085, (30, 30, 36)
        d.ellipse([px - r, py - r, px + r, py + r], fill=col)
        d.ellipse([px - r * 0.5, py - r * 0.65, px - r * 0.05, py - r * 0.2], fill=mix(col, (255, 255, 255), 0.35))
    return tile


def _paste_rot(img, tile, cx, cy, angle):
    t = tile.rotate(angle, resample=Image.BICUBIC, expand=True)
    pad = 24
    sh = Image.new("RGBA", (t.size[0] + pad * 2, t.size[1] + pad * 2), (0, 0, 0, 0))
    sh.paste((0, 0, 0, 120), (pad, pad), mask=t.split()[3])
    img.alpha_composite(sh.filter(ImageFilter.GaussianBlur(8)), (int(cx - t.size[0] / 2 - pad + 6), int(cy - t.size[1] / 2 - pad + 10)))
    img.alpha_composite(t, (int(cx - t.size[0] / 2), int(cy - t.size[1] / 2)))


def _felt(W, H):
    img = _rgba(gradient(W, H, (20, 92, 62), (7, 38, 28)))
    d = ImageDraw.Draw(img)
    for r in range(0, 6):  # viền gỗ
        d.rounded_rectangle([r, r, W - 1 - r, H - 1 - r], radius=22 - r, outline=mix((92, 56, 30), (46, 26, 14), r / 5), width=1)
    d.rounded_rectangle([18, 18, W - 19, H - 19], radius=18, outline=(214, 180, 90), width=2)
    vign = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(vign).ellipse([-W * 0.2, -H * 0.3, W * 1.2, H * 1.3], outline=(0, 0, 0, 90), width=90)
    img.alpha_composite(vign.filter(ImageFilter.GaussianBlur(50)))
    return img


def dice_image(dice, state, pick, bet, balance, payout=0, rng=None):
    """state: "roll" (đang lắc) | "partial" (đã dừng len dice đầu) | "result".
    dice: list[int|None] — None = còn đang lăn. pick: "TAI"|"XIU"."""
    if not HAS_PIL:
        return None
    rng = rng or random
    W, H = 860, 548
    img = _felt(W, H)
    d = ImageDraw.Draw(img)
    shadow_text(d, (42, 30), T("TÀI XỈU"), get_font(40), (255, 255, 255))
    pick_txt = T("TÀI") if pick == "TAI" else T("XỈU")
    d.text((W - 44, 34), T("BẠN CƯỢC") + f" {bet:,} " + T("VÀO") + f" {pick_txt}", font=get_font(16), fill=(253, 227, 120), anchor="ra")

    size, gap = 128, 46
    x0 = W // 2 - (3 * size + 2 * gap) // 2 + size // 2
    spin_seed = rng.random()
    for i in range(3):
        cx, cy = x0 + i * (size + gap), 168
        if dice[i] is None:  # đang lăn: mặt ngẫu nhiên, nghiêng, kèm vệt chuyển động
            streak = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            sd = ImageDraw.Draw(streak)
            for k in range(3):
                sd.line([(cx - 52 + k * 18, cy - 78 - k * 6), (cx - 36 + k * 18, cy - 112 - k * 6)], fill=(255, 255, 255, 70), width=3)
            img.alpha_composite(streak)
            _paste_rot(img, _die_tile(size, rng.randint(1, 6)), cx, cy + rng.randint(-14, 8), rng.randint(-35, 35))
        else:
            _paste_rot(img, _die_tile(size, dice[i]), cx, cy, ((i * 7 + int(spin_seed * 10)) % 9) - 4 if state == "result" else rng.randint(-6, 6))

    rolling = state != "result"
    total = sum(dice) if all(v is not None for v in dice) else None
    triple = total is not None and dice[0] == dice[1] == dice[2]
    result = None if total is None else ("TAI" if total >= 11 else "XIU")
    won = state == "result" and (not triple) and result == pick

    # hai cửa Xỉu / Tài + vòng tổng điểm
    for side, (bx0, bx1, label, rng_txt) in {"XIU": (60, 340, "XỈU", "4 – 10"), "TAI": (520, 800, "TÀI", "11 – 17")}.items():
        box = [bx0, 300, bx1, 388]
        hit = state == "result" and result == side and not triple
        picked = side == pick
        col = GREEN if hit else ((120, 130, 140) if state == "result" else (214, 180, 90))
        rounded(d, box, r=16, fill=mix((8, 30, 22), col, 0.30 if hit else 0.10), outline=col if (hit or picked) else (70, 90, 80), width=4 if hit else 2)
        d.text(((bx0 + bx1) // 2, 332), T(label), font=get_font(34), fill=(255, 255, 255) if (hit or state != "result") else (150, 160, 155), anchor="mm")
        d.text(((bx0 + bx1) // 2, 364), rng_txt, font=get_font(15, False), fill=(190, 205, 195), anchor="mm")
        if picked:
            tag = T("BẠN CHỌN")
            tw = d.textlength(tag, font=get_font(11)) + 18
            rounded(d, [(bx0 + bx1) // 2 - tw / 2, 288, (bx0 + bx1) // 2 + tw / 2, 308], r=9, fill=GOLD)
            d.text(((bx0 + bx1) // 2, 298), tag, font=get_font(11), fill=(30, 24, 4), anchor="mm")
        if hit:
            _glow(img, box, GREEN, radius=10, alpha=200, r=16)
            d = ImageDraw.Draw(img)

    cx, cy = W // 2, 344
    ring = (95, 70, 125) if triple else (GOLD if not rolling else (120, 130, 125))
    d.ellipse([cx - 52, cy - 52, cx + 52, cy + 52], fill=(10, 24, 18), outline=ring, width=4)
    if total is None:
        d.text((cx, cy), "?", font=get_font(48), fill=(150, 160, 155), anchor="mm")
    else:
        d.text((cx, cy - 2), str(total), font=get_font(50), fill=(255, 255, 255), anchor="mm")

    if state == "result":
        if triple:
            _banner(img, 414, f"BỘ BA {dice[0]}-{dice[0]}-{dice[0]} — NHÀ CÁI ĂN", (155, 89, 182), "Bão: thua cả Tài lẫn Xỉu")
        elif won:
            _banner(img, 414, f"THẮNG  +{payout - bet:,} VÀNG", GREEN, f"Ra {'TÀI' if result == 'TAI' else 'XỈU'} {total} điểm")
        else:
            _banner(img, 414, f"THUA  -{bet:,} VÀNG", RED, f"Ra {'TÀI' if result == 'TAI' else 'XỈU'} {total} điểm")
        _footer(img, 494, bet, balance)
    else:
        _banner(img, 414, "ĐANG LẮC XÚC XẮC...", GOLD, "Xin chờ trong giây lát")
        _footer(img, 494, bet, balance)
    return img.convert("RGB")


# ==========================================
# QUAY HŨ
# ==========================================
SLOT_ORDER = ["🍒", "🍋", "🍇", "🔔", "💎", "7️⃣"]
_SLOT_NAMES = {"🍒": "cherry", "🍋": "lemon", "🍇": "grape", "🔔": "bell", "💎": "diamond", "7️⃣": "seven"}


def _draw_symbol(d, name, cx, cy, s):
    """Vẽ biểu tượng quay hũ, kích thước ~s."""
    if name == "cherry":
        d.line([(cx - s * 0.2, cy + s * 0.12), (cx + s * 0.05, cy - s * 0.38)], fill=(60, 130, 50), width=max(3, int(s * 0.05)))
        d.line([(cx + s * 0.22, cy + s * 0.14), (cx + s * 0.05, cy - s * 0.38)], fill=(60, 130, 50), width=max(3, int(s * 0.05)))
        d.polygon([(cx + s * 0.05, cy - s * 0.38), (cx + s * 0.3, cy - s * 0.46), (cx + s * 0.22, cy - s * 0.26)], fill=(76, 175, 80))
        for ox in (-0.2, 0.22):
            x, y, r = cx + s * ox, cy + s * 0.2, s * 0.21
            d.ellipse([x - r, y - r, x + r, y + r], fill=(200, 25, 40), outline=(120, 10, 20), width=2)
            d.ellipse([x - r * 0.5, y - r * 0.6, x - r * 0.1, y - r * 0.2], fill=(255, 150, 150))
    elif name == "lemon":
        d.ellipse([cx - s * 0.4, cy - s * 0.27, cx + s * 0.4, cy + s * 0.27], fill=(250, 220, 40), outline=(190, 150, 10), width=3)
        d.polygon([(cx - s * 0.44, cy), (cx - s * 0.32, cy - s * 0.1), (cx - s * 0.32, cy + s * 0.1)], fill=(250, 220, 40))
        d.polygon([(cx + s * 0.44, cy), (cx + s * 0.32, cy - s * 0.1), (cx + s * 0.32, cy + s * 0.1)], fill=(250, 220, 40))
        d.ellipse([cx - s * 0.24, cy - s * 0.18, cx + s * 0.02, cy - s * 0.06], fill=(255, 245, 160))
        d.polygon([(cx + s * 0.05, cy - s * 0.27), (cx + s * 0.28, cy - s * 0.42), (cx + s * 0.2, cy - s * 0.24)], fill=(76, 175, 80))
    elif name == "grape":
        pts = [(0, -0.18), (-0.16, 0.0), (0.16, 0.0), (-0.3, 0.18), (0.0, 0.18), (0.3, 0.18), (-0.15, 0.36), (0.15, 0.36), (0.0, 0.52)]
        for ox, oy in pts:
            x, y, r = cx + s * ox, cy + s * (oy - 0.1), s * 0.14
            d.ellipse([x - r, y - r, x + r, y + r], fill=(130, 60, 190), outline=(70, 20, 110), width=2)
            d.ellipse([x - r * 0.55, y - r * 0.6, x - r * 0.1, y - r * 0.15], fill=(200, 160, 235))
        d.line([(cx, cy - s * 0.3), (cx + s * 0.05, cy - s * 0.46)], fill=(100, 70, 30), width=4)
        d.polygon([(cx + s * 0.05, cy - s * 0.44), (cx + s * 0.3, cy - s * 0.5), (cx + s * 0.2, cy - s * 0.3)], fill=(76, 175, 80))
    elif name == "bell":
        d.pieslice([cx - s * 0.34, cy - s * 0.42, cx + s * 0.34, cy + s * 0.26], 180, 360, fill=(245, 190, 40), outline=(160, 110, 10), width=3)
        d.polygon([(cx - s * 0.34, cy - s * 0.08), (cx + s * 0.34, cy - s * 0.08), (cx + s * 0.44, cy + s * 0.22), (cx - s * 0.44, cy + s * 0.22)],
                  fill=(245, 190, 40), outline=(160, 110, 10))
        d.ellipse([cx - s * 0.12, cy + s * 0.18, cx + s * 0.12, cy + s * 0.42], fill=(190, 130, 20), outline=(120, 80, 10), width=2)
        d.ellipse([cx - s * 0.08, cy - s * 0.52, cx + s * 0.08, cy - s * 0.36], fill=(245, 190, 40), outline=(160, 110, 10), width=2)
        d.polygon([(cx - s * 0.2, cy - s * 0.3), (cx - s * 0.1, cy - s * 0.3), (cx - s * 0.18, cy + s * 0.1), (cx - s * 0.26, cy + s * 0.1)], fill=(255, 235, 150))
    elif name == "diamond":
        top = [(cx - s * 0.3, cy - s * 0.12), (cx - s * 0.16, cy - s * 0.34), (cx + s * 0.16, cy - s * 0.34), (cx + s * 0.3, cy - s * 0.12)]
        d.polygon(top, fill=(130, 220, 250), outline=(30, 120, 170))
        d.polygon([(cx - s * 0.3, cy - s * 0.12), (cx + s * 0.3, cy - s * 0.12), (cx, cy + s * 0.4)], fill=(60, 170, 230), outline=(30, 120, 170))
        d.polygon([(cx - s * 0.3, cy - s * 0.12), (cx - s * 0.1, cy - s * 0.12), (cx, cy + s * 0.4)], fill=(120, 210, 250))
        d.polygon([(cx - s * 0.16, cy - s * 0.34), (cx - s * 0.04, cy - s * 0.34), (cx - s * 0.1, cy - s * 0.12), (cx - s * 0.3, cy - s * 0.12)], fill=(190, 240, 255))
        d.line([(cx - s * 0.1, cy - s * 0.12), (cx, cy - s * 0.34)], fill=(30, 120, 170), width=2)
        d.line([(cx + s * 0.1, cy - s * 0.12), (cx, cy - s * 0.34)], fill=(30, 120, 170), width=2)
    else:  # seven
        f = get_font(int(s * 1.05))
        for ox, oy in ((-3, 3), (3, 3), (-3, -3), (3, -3), (0, 5)):
            d.text((cx + ox, cy + oy), "7", font=f, fill=(90, 8, 14), anchor="mm")
        d.text((cx, cy), "7", font=f, fill=(235, 35, 45), anchor="mm")
        d.text((cx - 2, cy - 3), "7", font=f, fill=(250, 70, 70), anchor="mm")


def _reel_tile(rw, rh, symbol, spinning, rng, win=False):
    tile = _rgba(gradient(rw, rh, (252, 252, 246), (222, 220, 208)))
    d = ImageDraw.Draw(tile)
    if spinning:
        pool = [_SLOT_NAMES[s] for s in SLOT_ORDER]
        for k in range(-1, 3):
            _draw_symbol(d, rng.choice(pool), rw // 2, rh // 2 + (k - 0.5) * rh * 0.62, rw * 0.5)
        tile = tile.filter(ImageFilter.GaussianBlur(5))
        d = ImageDraw.Draw(tile)
        streak = Image.new("RGBA", (rw, rh), (0, 0, 0, 0))
        sd = ImageDraw.Draw(streak)
        for _ in range(14):  # vệt tốc độ
            x = rng.randint(8, rw - 8)
            sd.line([(x, 0), (x, rh)], fill=(255, 255, 255, 60), width=2)
        tile.alpha_composite(streak)
        d = ImageDraw.Draw(tile)
    else:
        if win:
            d.ellipse([rw * 0.1, rh * 0.18, rw * 0.9, rh * 0.82], fill=(255, 240, 170))
        _draw_symbol(d, _SLOT_NAMES[symbol], rw // 2, rh // 2, rw * 0.62)
    # bóng tròn trụ trên/dưới
    sh = Image.new("RGBA", (rw, rh), (0, 0, 0, 0))
    sd = ImageDraw.Draw(sh)
    for y in range(rh // 3):
        a = int(110 * (1 - y / (rh / 3)))
        sd.line([(0, y), (rw, y)], fill=(40, 30, 20, a))
        sd.line([(0, rh - 1 - y), (rw, rh - 1 - y)], fill=(40, 30, 20, a))
    tile.alpha_composite(sh)
    return tile


def slot_image(reels, stopped, bet, balance, mult=0, state="spin", rng=None):
    """reels: 3 ký hiệu cuối cùng • stopped: số cuộn đã dừng (0–3) • state: "spin" | "result"."""
    if not HAS_PIL:
        return None
    rng = rng or random
    W, H = 860, 560
    img = _rgba(gradient(W, H, (44, 14, 70), (14, 6, 28)))
    d = ImageDraw.Draw(img)
    # đèn nền
    for x in range(0, W, 40):
        d.line([(x, 0), (x, H)], fill=(30, 12, 50))
    jackpot = state == "result" and mult >= 100
    win = state == "result" and mult > 1
    refund = state == "result" and mult == 1
    accent = GOLD if (win or jackpot) else ((140, 150, 160) if refund else (200, 170, 70))

    if jackpot:  # mưa vàng nằm phía sau máy, chỉ lộ ra ở rìa
        for _ in range(34):
            coin(d, rng.randint(18, W - 18), rng.randint(14, 440), rng.randint(9, 15))

    # thân máy
    body = [50, 24, W - 50, 396]
    _shadow(img, body, r=30, alpha=140, off=8, blur=10)
    d = ImageDraw.Draw(img)
    rounded(d, body, r=30, fill=(120, 24, 40), outline=(245, 200, 80), width=6)
    rounded(d, [60, 34, W - 60, 386], r=24, outline=(70, 10, 22), width=3)

    # biển hiệu + bóng đèn nhấp nháy
    rounded(d, [W // 2 - 190, 38, W // 2 + 190, 96], r=18, fill=(30, 8, 18), outline=(245, 200, 80), width=3)
    shadow_text(d, (W // 2, 68), T("QUAY HŨ"), get_font(36), GOLD if not jackpot else (255, 240, 120), anchor="mm")
    for i in range(14):
        bx = 92 + i * ((W - 184) / 13)
        if W // 2 - 205 < bx < W // 2 + 205:
            continue  # tránh biển hiệu
        on = (i + (stopped if state == "spin" else 0)) % 2 == 0 or win
        col = (255, 235, 120) if on else (120, 90, 30)
        d.ellipse([bx - 7, 66 - 7, bx + 7, 66 + 7], fill=col)

    # khung 3 cuộn
    rw, rh, gap = 190, 218, 22
    rx0 = W // 2 - (3 * rw + 2 * gap) // 2
    ry = 120
    rounded(d, [rx0 - 14, ry - 14, rx0 + 3 * rw + 2 * gap + 14, ry + rh + 14], r=18, fill=(26, 10, 20), outline=(245, 200, 80), width=3)
    for i in range(3):
        x = rx0 + i * (rw + gap)
        is_spin = state == "spin" and i >= stopped
        tile = _reel_tile(rw, rh, reels[i], is_spin, rng, win=win and (reels[0] == reels[1] == reels[2] or reels[i] == "🍒" and mult == 1))
        img.alpha_composite(tile, (x, ry))
        d = ImageDraw.Draw(img)
        d.rectangle([x, ry, x + rw, ry + rh], outline=(60, 40, 20), width=3)

    # đường trúng thưởng + mũi tên
    ly = ry + rh // 2
    lc = GREEN if win else (RED if state == "result" and not refund else (255, 90, 90))
    d.line([(rx0 - 10, ly), (rx0 + 3 * rw + 2 * gap + 10, ly)], fill=lc + (255,), width=3)
    d.polygon([(rx0 - 34, ly - 14), (rx0 - 34, ly + 14), (rx0 - 12, ly)], fill=GOLD)
    d.polygon([(rx0 + 3 * rw + 2 * gap + 34, ly - 14), (rx0 + 3 * rw + 2 * gap + 34, ly + 14), (rx0 + 3 * rw + 2 * gap + 12, ly)], fill=GOLD)

    if win:
        _glow(img, [rx0 - 14, ry - 14, rx0 + 3 * rw + 2 * gap + 14, ry + rh + 14], GOLD, radius=14, alpha=230, r=18)
    d = ImageDraw.Draw(img)

    # bảng thưởng nhỏ phía dưới thân máy
    d.text((W // 2, 372), T("3 GIỐNG NHAU = THẮNG LỚN  •  2 CHERRY = HOÀN CƯỢC"), font=get_font(12), fill=(250, 215, 140), anchor="mm")

    # kết quả
    if state == "result":
        if jackpot:
            _banner(img, 414, f"JACKPOT 777!  +{int(bet * mult) - bet:,} VÀNG", (255, 190, 30), f"Hệ số x{mult:g} — quá đỉnh!")
        elif win:
            _banner(img, 414, f"TRÚNG THƯỞNG  +{int(bet * mult) - bet:,} VÀNG", GREEN, f"Hệ số x{mult:g}")
        elif refund:
            _banner(img, 414, "HOÀN CƯỢC", (127, 140, 141), "2 quả cherry — bạn không mất gì")
        else:
            _banner(img, 414, f"TRƯỢT RỒI  -{bet:,} VÀNG", RED, "Chúc bạn may mắn lần sau")
        _footer(img, 490, bet, balance)
    else:
        _banner(img, 414, "ĐANG QUAY...", GOLD, f"Đã dừng {stopped}/3 cuộn")
        _footer(img, 490, bet, balance)
    return img.convert("RGB")


# ==========================================
# ĐOÁN SỐ
# ==========================================
def guess_image(history, low, high, used, max_guesses, mults, bet, balance, state="play", secret=None, payout=0):
    """history: list[(số_đoán, "high"|"low"|"hit")] — "high" nghĩa là số bí mật CAO HƠN số đã đoán.
    state: "play" | "win" | "lose" | "quit"."""
    if not HAS_PIL:
        return None
    W, H = 860, 492
    img = _rgba(gradient(W, H, (14, 28, 52), (6, 10, 22)))
    d = ImageDraw.Draw(img)
    for x in range(0, W, 30):
        d.line([(x, 0), (x, H)], fill=(18, 32, 58))
    accent = {"play": (52, 152, 219), "win": GREEN, "lose": RED, "quit": (127, 140, 141)}[state]
    d.rectangle([0, 0, W, 6], fill=accent)

    shadow_text(d, (32, 22), T("ĐOÁN SỐ 1 – 100"), get_font(36), (255, 255, 255))
    d.text((W - 44 - (max_guesses - 1) * 30 - 24, 56), T("LƯỢT"), font=get_font(12), fill=(150, 165, 190), anchor="rm")
    for i in range(max_guesses):
        cx = W - 44 - (max_guesses - 1 - i) * 30
        cy = 56
        if i < used:
            hit = i < len(history) and history[i][1] == "hit"
            d.ellipse([cx - 11, cy - 11, cx + 11, cy + 11], fill=GREEN if hit else (110, 120, 140))
        else:
            d.ellipse([cx - 11, cy - 11, cx + 11, cy + 11], fill=(20, 28, 46), outline=(84, 160, 220), width=2)

    # câu gợi ý lớn
    if state == "play":
        if used == 0:
            hint = "Gõ một số từ 1 đến 100 vào kênh"
        else:
            hint = f"Số bí mật nằm trong khoảng {low} – {high}"
        d.text((W // 2, 104), T(hint), font=fit_font(d, T(hint), 26, W - 80), fill=(255, 255, 255), anchor="mm")
    else:
        label = {"win": "ĐÚNG RỒI!", "lose": "HẾT LƯỢT!", "quit": "BỎ CUỘC"}[state]
        shadow_text(d, (W // 2, 104), T(label), get_font(34), accent, anchor="mm")

    # thanh số 1..100
    x0, x1, by, bh = 56, W - 56, 214, 34

    def X(n):
        return x0 + (n - 1) / 99 * (x1 - x0)

    rounded(d, [x0 - 4, by - 4, x1 + 4, by + bh + 4], r=14, fill=(18, 24, 40), outline=(60, 74, 110), width=2)
    # vùng còn khả dĩ sáng, vùng đã loại tối
    lo_i, hi_i = (low, high) if state == "play" else (1, 100)
    for n in range(1, 100):
        in_range = lo_i <= n <= hi_i
        col = mix((46, 120, 90), (60, 190, 120), n / 100) if in_range else (28, 34, 52)
        d.rectangle([X(n), by, X(n + 1), by + bh], fill=col)
    for n in (1, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100):
        d.line([(X(n), by + bh), (X(n), by + bh + 8)], fill=(150, 165, 190), width=2)
        d.text((X(n), by + bh + 20), str(n), font=get_font(12, False), fill=(150, 165, 190), anchor="mm")

    # dấu các số đã đoán (tam giác phía trên, so le để khỏi đè nhau)
    last = len(history) - 1
    for i, (g, res) in enumerate(history):
        gx = X(g)
        col = GREEN if res == "hit" else ((255, 159, 67) if res == "high" else (84, 160, 255))
        ty = by - 14 - (i % 2) * 24
        d.polygon([(gx - 8, ty - 12), (gx + 8, ty - 12), (gx, by - 2)], fill=col)
        d.line([(gx, by), (gx, by + bh)], fill=col, width=3)
        d.text((gx, ty - 20), str(g), font=get_font(15), fill=col, anchor="mm")
    # số bí mật khi kết thúc
    if secret is not None and state != "play":
        sx = X(secret)
        d.line([(sx, by - 4), (sx, by + bh + 4)], fill=GOLD, width=4)
        d.ellipse([sx - 15, by + bh + 36 - 15 + 10, sx + 15, by + bh + 36 + 15 + 10], fill=GOLD, outline=(160, 110, 10), width=3)
        d.text((sx, by + bh + 46), str(secret), font=get_font(15), fill=(40, 28, 4), anchor="mm")

    # nhật ký lượt đoán
    ly = 306
    if history:
        names = {"high": ("CAO HƠN", (255, 159, 67)), "low": ("THẤP HƠN", (84, 160, 255)), "hit": ("TRÚNG", GREEN)}
        for i, (g, res) in enumerate(history[-6:]):
            n = i + max(0, len(history) - 6) + 1
            cx = 56 + i * 128
            rounded(d, [cx, ly, cx + 118, ly + 52], r=10, fill=(20, 28, 48), outline=names[res][1], width=2)
            d.text((cx + 12, ly + 10), T(f"Lượt {n}"), font=get_font(11, False), fill=(150, 165, 190))
            d.text((cx + 12, ly + 24), str(g), font=get_font(20), fill=(255, 255, 255))
            lab = T(names[res][0])
            d.text((cx + 106, ly + 36), lab, font=get_font(11), fill=names[res][1], anchor="ra")
    else:
        d.text((W // 2, ly + 26), T("Chưa có lượt đoán nào"), font=get_font(15, False), fill=(120, 135, 165), anchor="mm")

    # bảng hệ số thưởng theo lượt
    d.text((56, 376), T("THƯỞNG THEO LƯỢT ĐOÁN ĐÚNG"), font=get_font(11), fill=(150, 165, 190))
    cw = (W - 112 - 5 * 10) // 6
    for k in range(1, max_guesses + 1):
        cx = 56 + (k - 1) * (cw + 10)
        passed = k <= used and state != "win"
        now = (k == used + 1 and state == "play") or (state == "win" and k == used)
        col = GREEN if (now and state == "win") else (GOLD if now else (70, 80, 110))
        fill = mix((18, 24, 40), col, 0.25 if now else 0.05)
        rounded(d, [cx, 392, cx + cw, 428], r=9, fill=fill, outline=col, width=3 if now else 1)
        txt = f"x{mults[k]:g}"
        d.text((cx + cw // 2, 410), txt, font=get_font(17), fill=(90, 98, 120) if passed else (255, 255, 255), anchor="mm")

    # chân trang
    if state == "win":
        _footer(img, 440, bet, balance, f"Nhận {payout:,} (+{payout - bet:,})", GREEN)
    elif state in ("lose", "quit"):
        _footer(img, 440, bet, balance, f"Mất {bet:,}", RED)
    else:
        _footer(img, 440, bet, balance, "Gõ số để đoán  •  !huy để bỏ cuộc", (150, 165, 190))
    return img.convert("RGB")
