"""
extra_images.py — Ảnh cho Đua Ngựa và Nhật ký tiền người chơi (Pillow, dùng chung font/hàm vẽ của game_images).

• Không dùng emoji trong ảnh — ngựa, cờ đích, huy chương đều vẽ bằng hình.
• Sự kiện đua ngựa (bão sét, lốc xoáy, nắng nóng, sương mù, mưa tiền, chơi đá, bom nguyên tử) vẽ thành lớp phủ trên đường đua;
  mỗi ảnh chiếu một khung khác nhau nên khi bot sửa tin nhắn liên tục sẽ thành hoạt ảnh. Ngựa bị loại gục xuống màu xám.
• Hàm đồng bộ → gọi bằng `await asyncio.to_thread(...)`.
"""
import math
import random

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


def _fallen(spr):
    """Ngựa gục: xám, lật ngửa chân chổng lên trời."""
    return spr.convert("LA").convert("RGBA").transpose(getattr(Image, "Transpose", Image).FLIP_TOP_BOTTOM)


def _syringe(o, x, y, a=235):
    """Ống tiêm nằm ngang + vài viên 'đá' (tinh thể) bên cạnh."""
    o.rectangle([x, y - 6, x + 40, y + 6], fill=(226, 236, 246, a), outline=(120, 140, 165, a), width=2)
    o.rectangle([x + 8, y - 4, x + 30, y + 4], fill=(120, 230, 255, a))
    o.rectangle([x - 16, y - 9, x - 12, y + 9], fill=(160, 175, 195, a))
    o.line([(x - 12, y), (x, y)], fill=(160, 175, 195, a), width=3)
    o.line([(x + 40, y), (x + 58, y)], fill=(210, 220, 235, a), width=2)
    for dx, dy in ((68, -14), (76, 6), (62, 15)):
        o.polygon([(x + dx, y + dy - 7), (x + dx + 5, y + dy), (x + dx, y + dy + 7), (x + dx - 5, y + dy)],
                  fill=(196, 246, 255, a), outline=(255, 255, 255, a))


def _fx(img, event, frame, box, pos, finish):
    """Lớp phủ sự kiện lên đường đua. event = (loại, tuổi, [ngựa dính]); tuổi = số ảnh kể từ lúc sự kiện nổ ra."""
    key, age, ids = event
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    rnd = random.Random(age * 977 + int(frame * 10))
    work = img.copy()
    o = ImageDraw.Draw(work, "RGBA")  # chế độ RGBA trên ảnh RGB → các nét vẽ trong suốt hoà vào nhau

    def horse_x(i):
        return int(TRACK_X0 + 24 + max(0.0, min(1.0, pos[i] / finish)) * (TRACK_X1 - TRACK_X0 - 30))

    if key == "storm":
        o.rectangle(box, fill=(8, 14, 36, 125))
        for _ in range(110):
            x, y = rnd.randint(x0, x1 + 20), rnd.randint(y0, y1)
            o.line([(x, y), (x - 7, y + 18)], fill=(196, 220, 255, 140), width=1)
        if age % 2 == 0:  # chớp xen kẽ từng ảnh
            pts = [(rnd.randint(x0 + 120, x1 - 80), y0)]
            while pts[-1][1] < y1:
                pts.append((pts[-1][0] + rnd.randint(-24, 24), pts[-1][1] + rnd.randint(24, 42)))
            o.line(pts, fill=(255, 245, 170, 90), width=16)
            o.line(pts, fill=(255, 255, 235, 255), width=4)
            o.rectangle(box, fill=(255, 255, 255, 55))
    elif key == "tornado":
        o.rectangle(box, fill=(30, 36, 48, 95))
        cx = x0 + 110 + (age * 150) % (w - 220)  # vòi rồng trôi dọc đường đua
        for k in range(16):
            t = k / 15
            sx = cx + math.sin(frame * 1.7 + k * 0.7) * (14 - 9 * t)
            half, yy = 70 - 62 * t, y0 + 6 + t * (h - 12)
            o.ellipse([sx - half, yy - 9, sx + half, yy + 9], fill=(188, 196, 208, 120), outline=(120, 130, 148, 190))
        for _ in range(16):
            a, r = rnd.random() * 6.28, rnd.randint(30, 95)
            x, y = cx + math.cos(a) * r, y0 + rnd.randint(10, h - 10)
            o.rectangle([x, y, x + 5, y + 3], fill=(96, 74, 52, 235))
    elif key == "heat":
        o.rectangle(box, fill=(255, 110, 20, 60))
        sx, sy, r = x1 - 70, y0 + 46, 28
        for k in range(14):
            a = k * math.pi / 7 + frame * 0.5
            o.line([(sx + math.cos(a) * (r + 6), sy + math.sin(a) * (r + 6)),
                    (sx + math.cos(a) * (r + 18), sy + math.sin(a) * (r + 18))], fill=(255, 226, 120, 230), width=3)
        o.ellipse([sx - r, sy - r, sx + r, sy + r], fill=(255, 220, 90, 255))
        for k in range(6):  # hơi nóng bốc lên
            yy = y0 + 80 + k * (h - 100) / 5
            o.line([(x, yy + math.sin(x * 0.04 + frame * 2 + k) * 5) for x in range(x0, x1, 12)],
                   fill=(255, 235, 170, 80), width=2)
    elif key == "fog":
        o.rectangle(box, fill=(222, 228, 238, 75))
        for k in range(6):
            bx, by = x0 - 220 + (age * 70 + k * 190) % (w + 220), y0 + 20 + k * (h - 40) / 5
            o.ellipse([bx, by - 34, bx + 440, by + 34], fill=(236, 240, 246, 70))
    elif key == "bribe":
        for i in ids:  # hào quang + vệt tốc độ cho ngựa được 'bơm'
            ly, hx = HEAD + i * LANE, horse_x(i)
            o.ellipse([hx - 60, ly + 8, hx + 40, ly + LANE - 8], fill=(255, 215, 80, 70))
            for j in range(4):
                yy = ly + 24 + j * 9
                o.line([(hx - 100 - j * 8, yy), (hx - 52, yy)], fill=(255, 225, 120, 150), width=2)
        for _ in range(16):  # mưa tiền
            x, y = rnd.randint(x0 + 10, x1 - 10), rnd.randint(y0 + 10, y1 - 10)
            o.ellipse([x - 10, y - 10, x + 10, y + 10], fill=(241, 196, 15, 235), outline=(160, 118, 0, 255), width=2)
            o.line([(x, y - 5), (x, y + 5)], fill=(160, 118, 0, 255), width=2)
    elif key == "doping":
        for i in ids:
            ly, hx = HEAD + i * LANE, horse_x(i)
            o.rectangle([x0, ly + 10, x1, ly + LANE - 10], outline=(231, 76, 60, 235 if age % 2 == 0 else 120), width=4)
            _syringe(o, min(hx + 20, x1 - 100), ly + 38)
    elif key == "nuke":
        cx = x0 + w // 2
        if age == 0:  # loé sáng
            o.rectangle(box, fill=(255, 252, 235, 225))
        else:
            g = min(1.0, 0.45 + age * 0.3)  # nấm lớn dần theo từng ảnh
            o.rectangle(box, fill=(255, 96, 16, 85))
            base, r = y1 - 6, 90 + age * 110
            o.ellipse([cx - r, base - r * 0.22, cx + r, base + r * 0.22], outline=(255, 226, 150, 210), width=5)
            top = base - h * 0.6 * g
            o.polygon([(cx - 34 * g, base), (cx - 14 * g, top + 30), (cx + 14 * g, top + 30), (cx + 34 * g, base)],
                      fill=(96, 58, 36, 240))
            for dx, dy, rx, ry, col in ((0, 0, 110, 56, (178, 64, 16, 245)), (-52, 22, 70, 38, (206, 86, 20, 245)),
                                        (52, 22, 70, 38, (206, 86, 20, 245)), (0, -14, 78, 40, (248, 150, 34, 250)),
                                        (0, -26, 40, 22, (255, 226, 120, 255))):
                o.ellipse([cx + (dx - rx) * g, top + (dy - ry) * g, cx + (dx + rx) * g, top + (dy + ry) * g], fill=col)
    res = img.copy()
    res.paste(work.crop(box), (x0, y0))  # chỉ lấy phần trong khung → hiệu ứng không tràn ra ngoài đường đua
    return res


def _checker(d, x, y0, y1, size=6):
    for i, yy in enumerate(range(y0, y1, size)):
        for j in range(2):
            c = (245, 245, 245) if (i + j) % 2 == 0 else (25, 25, 25)
            d.rectangle([x + j * size, yy, x + (j + 1) * size - 1, min(yy + size - 1, y1)], fill=c)


def _pill(d, cx, cy, text, w, fill, ink, size=20):
    rounded(d, [cx - w // 2, cy - 17, cx + w // 2, cy + 17], r=17, fill=fill)
    d.text((cx, cy), text, font=get_font(size), fill=ink, anchor="mm")


def race_image(horses, pos, odds=None, pools=None, ranks=None, finish=100.0, footer="", title="ĐUA NGỰA",
               sub="", frame=0, event=None, out=()):
    """horses: [{name, color, trait}] • pos: vị trí từng ngựa (0..finish) • odds: tỉ lệ ăn (lobby)
    pools: tổng vàng cược mỗi ngựa • ranks: [chỉ_số_ngựa theo hạng] (khi có kết quả)
    event: (loại, tuổi, [ngựa dính]) — lớp phủ sự kiện • out: ngựa đã bị loại/chết (vẽ gục, màu xám)."""
    if not HAS_PIL:
        return None
    n = len(horses)
    out = set(out)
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
    lead = max((i for i in range(n) if i not in out), key=lambda i: pos[i], default=None) if not ranks and max(pos) > 0 else None
    tx0, tx1 = TRACK_X0, TRACK_X1
    for i, h in enumerate(horses):
        y0 = HEAD + i * LANE
        win = rank_of.get(i) == 1 and i not in out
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
        if i in out:
            spr = _fallen(_sprite(c, 0, False))
            img.paste(spr, (hx - 52, y0 + 1), spr)
        else:
            spr = _sprite(c, (pos[i] * 0.55) + frame, bool(0 < frac < 1))
            img.paste(spr, (hx - 52, y0 + LANE - 13 - 58), spr)
        # cột phải
        rx = RW - 70
        if i in out:
            d.text((rx, y0 + 39), T("Bị loại"), font=get_font(16), fill=RED, anchor="mm")
        elif ranks:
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

    if event:
        img = _fx(img, event, frame, (TRACK_X0 - 16, HEAD, TRACK_X1 + 40, HEAD + n * LANE), pos, finish)
        d = ImageDraw.Draw(img)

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
