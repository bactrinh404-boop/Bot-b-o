"""
extra_images.py — Ảnh cho Đua Ngựa và Nhật ký tiền người chơi (Pillow, dùng chung font/hàm vẽ của game_images).

• Không dùng emoji trong ảnh — ngựa, cờ đích, huy chương đều vẽ bằng hình.
• Hàm đồng bộ → gọi bằng `await asyncio.to_thread(...)`.
"""
import math

from game_images import (HAS_PIL, RESAMPLE, Image, ImageDraw, T, coin, fit_font, get_font, gradient, mix, rounded,
                         shadow_text)

GOLD = (241, 196, 15)
GREEN = (46, 204, 113)
RED = (231, 76, 60)
MUTED = (150, 165, 190)
MEDAL = {1: (241, 196, 15), 2: (189, 195, 199), 3: (205, 127, 50)}

W = 820                      # bề ngang ảnh nhật ký
RW = 900                     # bề ngang ảnh đua ngựa
HEAD, LANE, FOOT = 86, 78, 66
TRACK_X0, TRACK_X1 = 268, 735  # vạch xuất phát → vạch đích
SS = 4                       # vẽ ngựa to gấp 4 rồi thu nhỏ → mượt, không răng cưa
_SPR = {}


def _sprite(color, phase, run):
    """Ngựa + nài nhìn ngang quay sang phải, ảnh RGBA 84x56. Chân sau chạm đất tại y=50."""
    key = (color, round(phase % (2 * math.pi), 1) if run else -1)
    if key in _SPR:
        return _SPR[key]
    if len(_SPR) > 400:
        _SPR.clear()
    w, h = 84, 56
    im = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    P = lambda *pts: [(x * SS, y * SS) for x, y in pts]
    dark = mix(color, (0, 0, 0), 0.5)
    shade = mix(color, (0, 0, 0), 0.25)
    bob = math.sin(phase * 2) * 1.2 if run else 0
    if run:  # bụi sau chân
        for k, (dx, dy, r) in enumerate(((8, 48, 3.5), (3, 45, 2.5), (13, 50, 2))):
            d.ellipse(P((dx - r, dy - r), (dx + r, dy + r)), fill=(214, 190, 150, 120 - k * 25))

    def leg(hx, k, c):
        a = math.sin(phase + k) * 0.85 if run else 0
        kx, ky = hx + 8.5 * math.sin(a), 32 + bob + 8.5 * math.cos(a)
        b = a * 0.5 - (0.45 * (1 + math.cos(phase + k)) / 2 if run else 0)
        fx, fy = kx + 9 * math.sin(b), ky + 9 * math.cos(b)
        d.line(P((hx, 32 + bob), (kx, ky), (fx, fy)), fill=c, width=int(3.2 * SS), joint="curve")
        d.ellipse(P((fx - 1.9, fy - 1.3), (fx + 1.9, fy + 1.6)), fill=(30, 26, 24, 255))

    leg(23, 0.0, dark), leg(52, 2.4, dark)                                     # chân xa
    d.polygon(P((20, 24 + bob), (9, 27 + bob + math.sin(phase) * 2 * run), (5, 38), (10, 34),
                (20, 31 + bob)), fill=dark)                                    # đuôi
    d.ellipse(P((17, 20 + bob), (58, 40 + bob)), fill=color)                   # thân
    d.ellipse(P((22, 31 + bob), (50, 40 + bob)), fill=shade)                   # bóng bụng
    leg(29, 3.1, shade), leg(57, 5.5, shade)                                   # chân gần
    d.polygon(P((50, 24 + bob), (59, 7 + bob), (68, 10 + bob), (62, 30 + bob)), fill=color)   # cổ
    d.polygon(P((60, 7 + bob), (66, 3 + bob), (79, 15 + bob), (76, 20 + bob),
                (69, 19 + bob), (62, 14 + bob)), fill=color)                  # đầu
    d.polygon(P((64, 4 + bob), (65, 0 + bob), (68, 4 + bob)), fill=dark)       # tai
    d.line(P((52, 22 + bob), (57, 12 + bob), (62, 5 + bob)), fill=dark, width=int(3 * SS), joint="curve")  # bờm
    d.ellipse(P((70, 10 + bob), (72.4, 12.4 + bob)), fill=(15, 15, 15, 255))   # mắt
    silk = (250, 250, 250) if sum(color) < 560 else (30, 30, 40)
    d.polygon(P((32, 12 + bob), (44, 12 + bob), (47, 22 + bob), (33, 24 + bob)), fill=silk)    # áo nài
    d.line(P((43, 15 + bob), (57, 16 + bob)), fill=silk, width=int(2.4 * SS))                 # tay cầm cương
    d.ellipse(P((36, 3 + bob), (46, 13 + bob)), fill=(238, 205, 170, 255))                    # đầu nài
    d.pieslice(P((35.5, 2 + bob), (46.5, 13 + bob)), 180, 360, fill=mix(color, (255, 255, 255), 0.15))  # mũ
    im = im.resize((int(w * 1.15), int(h * 1.15)), RESAMPLE)
    _SPR[key] = im
    return im


def _checker(d, x, y0, y1, size=6):
    for i, yy in enumerate(range(y0, y1, size)):
        for j in range(2):
            c = (245, 245, 245) if (i + j) % 2 == 0 else (25, 25, 25)
            d.rectangle([x + j * size, yy, x + (j + 1) * size - 1, min(yy + size - 1, y1)], fill=c)


def _pill(d, cx, cy, text, w, fill, ink, size=20):
    rounded(d, [cx - w // 2, cy - 17, cx + w // 2, cy + 17], r=17, fill=fill)
    d.text((cx, cy), text, font=get_font(size), fill=ink, anchor="mm")


def race_image(horses, pos, odds=None, pools=None, ranks=None, finish=100.0, footer="", title="ĐUA NGỰA",
               sub="", frame=0):
    """horses: [{name, color, trait}] • pos: vị trí từng ngựa (0..finish) • odds: tỉ lệ ăn (lobby)
    pools: tổng vàng cược mỗi ngựa • ranks: [chỉ_số_ngựa theo hạng] (khi có kết quả)."""
    if not HAS_PIL:
        return None
    n = len(horses)
    H = HEAD + n * LANE + FOOT
    img = gradient(RW, H, (11, 15, 27), (20, 26, 44))
    d = ImageDraw.Draw(img)

    # tiêu đề: vạch vàng + chữ, đường phân cách mờ
    d.rectangle([28, 22, 33, 58], fill=GOLD)
    shadow_text(d, (46, 18), T(title), get_font(32), (255, 255, 255))
    if sub:
        d.text((RW - 28, 40), T(sub), font=get_font(16, False), fill=MUTED, anchor="rm")
    d.line([(28, HEAD - 8), (RW - 28, HEAD - 8)], fill=(40, 49, 72), width=1)

    rank_of = {h: r for r, h in enumerate(ranks or [], 1)}
    lead = max(range(n), key=lambda i: pos[i]) if not ranks and max(pos) > 0 else None
    tx0, tx1 = TRACK_X0, TRACK_X1
    for i, h in enumerate(horses):
        y0 = HEAD + i * LANE
        win = rank_of.get(i) == 1
        hot = win or i == lead
        c = h["color"]
        # thẻ làn
        rounded(d, [20, y0 + 4, RW - 20, y0 + LANE - 4], r=14, fill=mix((22, 28, 44), c, 0.16 if hot else 0.07),
                outline=GOLD if win else (mix((52, 62, 88), GOLD, 0.55) if hot else (44, 54, 78)),
                width=3 if win else 2 if hot else 1)
        # nhãn trái: huy hiệu số + tên + đặc điểm
        d.ellipse([34, y0 + 18, 70, y0 + 54], fill=c, outline=(255, 255, 255), width=2)
        d.text((52, y0 + 36), str(i + 1), font=get_font(20), fill=(255, 255, 255) if sum(c) < 520 else (20, 20, 20), anchor="mm")
        nm = T(h["name"])
        d.text((84, y0 + 20), nm, font=fit_font(d, nm, 20, 150), fill=(244, 247, 252))
        d.text((84, y0 + 46), T(h["trait"]), font=get_font(13, False), fill=MUTED)
        # đường đua cỏ: sọc cắt cỏ, vạch xuất phát, mốc 25/50/75%, vạch đích caro
        ty0, ty1 = y0 + 10, y0 + LANE - 10
        rounded(d, [tx0 - 16, ty0, tx1 + 40, ty1], r=10, fill=(30, 78, 50))
        for k, sx in enumerate(range(tx0 - 8, tx1 + 28, 38)):
            d.rectangle([sx, ty0 + 3, min(sx + 37, tx1 + 28), ty1 - 3], fill=(36, 92, 58) if k % 2 else (31, 82, 52))
        d.line([(tx0, ty0 + 3), (tx0, ty1 - 3)], fill=(235, 235, 235), width=2)
        for q in (0.25, 0.5, 0.75):
            qx = int(tx0 + 24 + q * (tx1 - tx0 - 30))
            d.line([(qx, ty1 - 8), (qx, ty1 - 3)], fill=(150, 205, 170), width=2)
        d.line([(tx0 - 8, ty1 - 3), (tx1 + 30, ty1 - 3)], fill=(170, 130, 90), width=3)  # mép đất
        _checker(d, tx1 + 22, ty0 + 3, ty1 - 3, 6)
        # ngựa
        frac = max(0.0, min(1.0, pos[i] / finish))
        hx = int(tx0 + 24 + frac * (tx1 - tx0 - 30))
        spr = _sprite(c, (pos[i] * 0.55) + frame, bool(0 < frac < 1))
        img.paste(spr, (hx - 52, y0 + LANE - 13 - 58), spr)
        # cột phải
        rx = RW - 70
        if ranks:
            r = rank_of.get(i, n)
            if r <= 3:
                m = MEDAL[r]
                d.ellipse([rx - 20, y0 + 19, rx + 20, y0 + 59], fill=m, outline=mix(m, (0, 0, 0), 0.4), width=3)
                d.text((rx, y0 + 39), str(r), font=get_font(22), fill=(20, 20, 20), anchor="mm")
            else:
                d.text((rx, y0 + 39), str(r), font=get_font(20), fill=MUTED, anchor="mm")
        elif odds:
            _pill(d, rx, y0 + 28, "x%g" % odds[i], 92, (52, 42, 12), GOLD, 22)
            if pools is not None:
                d.text((rx, y0 + 55), "%s" % _short(pools[i]), font=get_font(13, False), fill=MUTED, anchor="mm")
        else:
            d.text((rx, y0 + 39), "%d%%" % int(frac * 100), font=get_font(20), fill=GOLD if hot else MUTED, anchor="mm")

    fy = HEAD + n * LANE + 12
    if footer:
        t = T(footer)
        rounded(d, [20, fy, RW - 20, fy + 42], r=14, fill=(34, 42, 66), outline=(70, 84, 120), width=2)
        d.text((RW // 2, fy + 21), t, font=fit_font(d, t, 20, RW - 90), fill=(255, 235, 150), anchor="mm")
    return img


def _short(v):
    if v >= 1_000_000:
        return "%.1fM" % (v / 1_000_000)
    if v >= 1_000:
        return "%dk" % (v // 1000)
    return str(v)


def ledger_image(rows, title="NHẬT KÝ TIỀN NGƯỜI CHƠI", sub=""):
    """rows: [(giờ, tên, số_tiền_nhận, nguồn, số_dư_sau)] — mới nhất ở trên."""
    if not HAS_PIL:
        return None
    RH = 50
    H = 96 + max(1, len(rows)) * RH + 20
    img = gradient(W, H, (14, 18, 28), (20, 26, 40))
    d = ImageDraw.Draw(img)
    shadow_text(d, (28, 16), T(title), get_font(26), (255, 255, 255))
    if sub:
        d.text((W - 28, 24), T(sub), font=get_font(14, False), fill=MUTED, anchor="ra")
    for x, label, anc in ((28, "GIỜ", "la"), (110, "NGƯỜI CHƠI", "la"), (300, "HÀNH ĐỘNG", "la"), (W - 28, "NHẬN ĐƯỢC", "ra")):
        d.text((x, 68), T(label), font=get_font(11), fill=MUTED, anchor=anc)
    if not rows:
        d.text((W // 2, 130), T("Chưa có ai nhận trên mức quy định."), font=get_font(18, False), fill=MUTED, anchor="mm")
    for i, (t, name, amount, src, bal) in enumerate(rows):
        y = 90 + i * RH
        rounded(d, [20, y, W - 20, y + RH - 6], r=10, fill=(26, 33, 50) if i % 2 == 0 else (22, 28, 44))
        d.text((28, y + 14), T(t), font=get_font(13, False), fill=MUTED)
        nm = T(name, 22)
        d.text((110, y + 14), nm, font=fit_font(d, nm, 16, 175), fill=(240, 244, 250))
        s = T(src, 80)
        d.text((300, y + 7), s, font=fit_font(d, s, 14, 330, False), fill=(205, 214, 230))
        d.text((300, y + 26), T("Số dư sau đó: %s" % format(bal, ",")), font=get_font(11, False), fill=MUTED)
        coin(d, W - 190, y + 20, 8)
        d.text((W - 28, y + 20), "+%s" % format(amount, ","), font=get_font(19), fill=GREEN, anchor="rm")
    return img


if __name__ == "__main__":  # xem thử nhanh: python extra_images.py
    hs = [dict(name="Ngựa %d" % i, color=c, trait="Nước rút") for i, c in
          enumerate([(231, 76, 60), (52, 152, 219), (46, 204, 113), (241, 196, 15), (155, 89, 182), (230, 126, 34)], 1)]
    race_image(hs, [10, 40, 25, 70, 55, 33], footer="test").save("race_test.png")
    ledger_image([("29/11 20:15", "An", 7_500_000, "Cướp Ngân Hàng · Fort Knox", 9_000_000)]).save("ledger_test.png")
