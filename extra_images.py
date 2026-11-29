"""
extra_images.py — Ảnh cho Đua Ngựa và Nhật ký tiền người chơi (Pillow, dùng chung font/hàm vẽ của game_images).

• Không dùng emoji trong ảnh — ngựa, cờ đích, huy chương đều vẽ bằng hình.
• Hàm đồng bộ → gọi bằng `await asyncio.to_thread(...)`.
"""
import math

from game_images import (HAS_PIL, Image, ImageDraw, T, coin, fit_font, get_font, gradient, mix, rounded,
                         shadow_text)

GOLD = (241, 196, 15)
GREEN = (46, 204, 113)
RED = (231, 76, 60)
MUTED = (150, 165, 190)
MEDAL = {1: (241, 196, 15), 2: (189, 195, 199), 3: (205, 127, 50)}

W = 820
HEAD = 70
LANE = 58
FOOT = 56
TRACK_X0, TRACK_X1 = 230, 690  # vạch xuất phát → vạch đích


def _horse(d, x, y, color, phase, run=True):
    """Ngựa nhìn ngang, quay mặt sang phải. (x, y) = giữa thân, sát mặt đường là y + 16."""
    dark = mix(color, (0, 0, 0), 0.45)
    swing = (lambda k: int(math.sin(phase + k) * 7)) if run else (lambda k: 0)
    for k, lx in enumerate((-17, -11, 7, 13)):  # 4 chân: 2 sau, 2 trước
        d.line([(x + lx, y + 6), (x + lx + swing(k * 1.6), y + 18)], fill=dark, width=3)
    d.line([(x - 20, y - 4), (x - 31, y + 4 + swing(0.5) // 3)], fill=dark, width=3)  # đuôi
    d.ellipse([x - 22, y - 10, x + 15, y + 8], fill=color, outline=dark, width=2)       # thân
    d.polygon([(x + 8, y - 8), (x + 17, y - 21), (x + 24, y - 18), (x + 15, y - 4)], fill=color, outline=dark)  # cổ
    d.ellipse([x + 17, y - 25, x + 31, y - 14], fill=color, outline=dark, width=2)       # đầu
    d.ellipse([x + 25, y - 22, x + 27, y - 20], fill=(20, 20, 20))                       # mắt
    silk = mix(color, (255, 255, 255), 0.7)
    d.ellipse([x - 8, y - 22, x + 2, y - 12], fill=silk, outline=dark)                   # nài ngựa
    d.pieslice([x - 8, y - 26, x + 2, y - 14], 180, 360, fill=dark)                     # mũ


def _checker(d, x, y0, y1, size=8):
    for i, yy in enumerate(range(y0, y1, size)):
        for j in range(2):
            c = (245, 245, 245) if (i + j) % 2 == 0 else (25, 25, 25)
            d.rectangle([x + j * size, yy, x + (j + 1) * size - 1, min(yy + size - 1, y1)], fill=c)


def race_image(horses, pos, odds=None, pools=None, ranks=None, finish=100.0, footer="", title="ĐUA NGỰA",
               sub="", frame=0):
    """horses: [{name, color, trait}] • pos: vị trí từng ngựa (0..finish) • odds: tỉ lệ ăn (lobby)
    pools: tổng vàng cược mỗi ngựa • ranks: [chỉ_số_ngựa theo hạng] (khi có kết quả)."""
    if not HAS_PIL:
        return None
    n = len(horses)
    H = HEAD + n * LANE + FOOT
    img = gradient(W, H, (14, 18, 28), (22, 28, 42))
    d = ImageDraw.Draw(img)

    shadow_text(d, (28, 14), T(title), get_font(30), (255, 255, 255))
    if sub:
        d.text((W - 28, 26), T(sub), font=get_font(15, False), fill=MUTED, anchor="ra")

    rank_of = {h: r for r, h in enumerate(ranks or [], 1)}
    for i, h in enumerate(horses):
        y0 = HEAD + i * LANE
        win = rank_of.get(i) == 1
        # nhãn trái: số, tên, đặc điểm
        rounded(d, [20, y0 + 6, W - 20, y0 + LANE - 6], r=10,
                fill=mix((24, 30, 44), h["color"], 0.10 if not win else 0.28),
                outline=GOLD if win else (45, 54, 74), width=3 if win else 1)
        d.ellipse([30, y0 + 16, 58, y0 + 44], fill=h["color"], outline=(255, 255, 255), width=2)
        d.text((44, y0 + 30), str(i + 1), font=get_font(17), fill=(255, 255, 255), anchor="mm")
        nm = T(h["name"])
        d.text((68, y0 + 17), nm, font=fit_font(d, nm, 17, 150), fill=(240, 244, 250))
        d.text((68, y0 + 37), T(h["trait"]), font=get_font(12, False), fill=MUTED)
        # đường đua
        tx0, tx1 = TRACK_X0, TRACK_X1
        rounded(d, [tx0 - 12, y0 + 10, tx1 + 18, y0 + LANE - 10], r=8, fill=(74, 54, 38))
        d.line([(tx0, y0 + LANE - 12), (tx1, y0 + LANE - 12)], fill=(100, 76, 54), width=2)
        d.line([(tx0, y0 + 12), (tx0, y0 + LANE - 12)], fill=(120, 96, 70), width=2)
        _checker(d, tx1, y0 + 10, y0 + LANE - 10, 6)
        frac = max(0.0, min(1.0, pos[i] / finish))
        hx = tx0 + 24 + frac * (tx1 - tx0 - 40)
        _horse(d, int(hx), y0 + LANE // 2 - 4, h["color"], (pos[i] * 0.55) + frame, run=bool(frac and frac < 1))
        # cột phải: tỉ lệ ăn / hạng
        rx = W - 34
        if ranks:
            r = rank_of.get(i, n)
            if r <= 3:
                c = MEDAL[r]
                d.ellipse([rx - 50, y0 + 15, rx - 22, y0 + 43], fill=c, outline=mix(c, (0, 0, 0), 0.4), width=2)
                d.text((rx - 36, y0 + 29), str(r), font=get_font(16), fill=(20, 20, 20), anchor="mm")
            else:
                d.text((rx - 36, y0 + 29), str(r), font=get_font(16), fill=MUTED, anchor="mm")
        elif odds:
            d.text((rx, y0 + 16), "x%g" % odds[i], font=get_font(22), fill=GOLD, anchor="ra")
            if pools is not None:
                d.text((rx, y0 + 40), "%s" % _short(pools[i]), font=get_font(12, False), fill=MUTED, anchor="ra")

    fy = HEAD + n * LANE + 10
    if footer:
        t = T(footer)
        rounded(d, [20, fy, W - 20, fy + 38], r=12, fill=(30, 38, 58), outline=(60, 72, 100))
        d.text((W // 2, fy + 19), t, font=fit_font(d, t, 18, W - 80), fill=(255, 235, 150), anchor="mm")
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
