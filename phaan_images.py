"""
phaan_images.py — Ảnh cho game Phá Án (Pillow): bảng hồ sơ nghi phạm + 5 manh mối, và ảnh kết án.

Phong cách: bảng chứng cứ tối màu, thẻ trắng, MỘT màu đỏ duy nhất dành cho hung thủ / sợi dây đỏ.
Thiếu Pillow → trả None, game tự dùng embed chữ.
"""
import hashlib
import random

from game_images import (HAS_PIL, T, get_font, gradient, mix, rounded, shadow_text, fit_font, text_w, wrap_text, to_file)

if HAS_PIL:
    from PIL import Image, ImageDraw

WALL_TOP, WALL_BOT = (30, 38, 52), (13, 17, 26)
CARD, CARD_EDGE, INK = (238, 241, 246), (176, 186, 204), (28, 34, 48)
RED = (229, 57, 53)
CAT_COLOR = {"PHAPY": (64, 200, 190), "HIENTRUONG": (255, 184, 76), "KYTHUAT": (90, 160, 255),
             "THAMVAN": (170, 130, 255), "HOSO": (110, 210, 130)}
ATTR_LABEL = [("height", "Cao"), ("shoe", "Giày"), ("blood", "Máu"), ("motive", "Lý do")]
CW, CH, GAP = 150, 246, 8


def _seed(name):
    return int(hashlib.md5(name.encode("utf-8")).hexdigest()[:8], 16)


def _portrait(img, x, y, w, h, name):
    rng = random.Random(_seed(name))
    skin = rng.choice([(242, 208, 174), (224, 180, 142), (190, 142, 106), (150, 106, 78)])
    cloth = rng.choice([(70, 90, 130), (120, 70, 92), (60, 112, 100), (112, 100, 60), (92, 72, 122), (132, 92, 62)])
    hair = rng.choice([(30, 26, 26), (72, 50, 36), (122, 88, 52), (205, 205, 210), (150, 62, 42)])
    bg = Image.new("RGB", (w, h))
    bg.paste(gradient(w, h, mix(cloth, (255, 255, 255), 0.35), mix(cloth, (0, 0, 0), 0.3)))
    d = ImageDraw.Draw(bg)
    cx = w // 2
    d.ellipse([cx - 44, h - 34, cx + 44, h + 40], fill=cloth)                 # vai
    d.rectangle([cx - 8, h - 46, cx + 8, h - 28], fill=mix(skin, (0, 0, 0), 0.12))  # cổ
    style = rng.randrange(3)
    if style == 0:
        d.ellipse([cx - 27, 10, cx + 27, 54], fill=hair)                       # tóc dài phía sau
    d.ellipse([cx - 22, 18, cx + 22, h - 38], fill=skin)                       # mặt
    if style == 1:
        d.pieslice([cx - 25, 11, cx + 25, 52], 180, 360, fill=hair)            # tóc ngắn
    elif style == 2:
        d.pieslice([cx - 24, 12, cx + 24, 50], 190, 350, fill=hair)
        d.ellipse([cx - 9, 4, cx + 9, 22], fill=hair)                          # búi
    else:
        d.pieslice([cx - 24, 12, cx + 24, 50], 180, 360, fill=hair)
    d.ellipse([cx - 11, 40, cx - 7, 44], fill=INK)                             # mắt
    d.ellipse([cx + 7, 40, cx + 11, 44], fill=INK)
    d.arc([cx - 8, 48, cx + 8, 58], 20, 160, fill=INK, width=2)
    acc = rng.randrange(4)
    if acc == 0:
        d.ellipse([cx - 16, 36, cx - 3, 49], outline=INK, width=2)
        d.ellipse([cx + 3, 36, cx + 16, 49], outline=INK, width=2)
        d.line([(cx - 3, 42), (cx + 3, 42)], fill=INK, width=2)
    elif acc == 1:
        d.rectangle([cx - 26, 24, cx + 26, 30], fill=INK)                      # mũ
        d.rectangle([cx - 18, 10, cx + 18, 26], fill=INK)
    elif acc == 2:
        d.pieslice([cx - 17, 44, cx + 17, 74], 10, 170, fill=hair)             # râu
    img.paste(bg, (x, y))


def _chip(d, x, y, w, text, col, size=12):
    rounded(d, [x, y, x + w, y + 20], r=10, fill=mix(CARD, col, 0.28), outline=col, width=1)
    d.text((x + w // 2, y + 10), T(text, 16), font=fit_font(d, T(text, 16), size, w - 8, min_size=9), fill=INK, anchor="mm")


def _card(img, x, y, i, s, mark=None, dim=False, votes=None):
    """Một thẻ nghi phạm. mark: None | 'culprit' | 'innocent'."""
    d = ImageDraw.Draw(img)
    edge = RED if mark == "culprit" else CARD_EDGE
    rounded(d, [x + 3, y + 5, x + CW + 3, y + CH + 5], r=12, fill=(8, 10, 16))
    rounded(d, [x, y, x + CW, y + CH], r=12, fill=CARD, outline=edge, width=4 if mark == "culprit" else 2)
    _portrait(img, x + 8, y + 8, CW - 16, 92, s["name"])
    d = ImageDraw.Draw(img)
    d.ellipse([x + 12, y + 12, x + 38, y + 38], fill=INK)
    d.text((x + 25, y + 25), chr(65 + i), font=get_font(16), fill=(255, 255, 255), anchor="mm")
    nm = T(s["name"], 20)
    d.text((x + CW // 2, y + 114), nm, font=fit_font(d, nm, 15, CW - 16), fill=INK, anchor="mm")
    d.text((x + CW // 2, y + 133), T(s["dept"], 22), font=fit_font(d, T(s["dept"], 22), 12, CW - 16, False), fill=(90, 100, 124), anchor="mm")
    for k, (key, label) in enumerate(ATTR_LABEL):
        yy = y + 150 + k * 22
        d.text((x + 12, yy + 8), T(label), font=get_font(11, False), fill=(110, 120, 144), anchor="lm")
        val = T(str(s[key]), 14)
        d.text((x + CW - 12, yy + 8), val, font=fit_font(d, val, 12, CW - 70), fill=INK, anchor="rm")
    if votes is not None:                                           # số phiếu bầu cho nghi phạm này
        d = ImageDraw.Draw(img)
        bx, by = x + CW - 26, y + 26
        d.ellipse([bx - 15, by - 15, bx + 15, by + 15], fill=RED if mark == "culprit" else (96, 108, 134), outline=(255, 255, 255), width=2)
        d.text((bx, by - 2), str(votes), font=get_font(15), fill=(255, 255, 255), anchor="mm")
        d.text((bx, by + 9), "phiếu", font=get_font(8, False), fill=(255, 255, 255), anchor="mm")
    if dim or mark == "innocent":
        ov = Image.new("RGBA", (CW, CH), (13, 17, 26, 150))
        img.paste(ov, (x, y), ov)
    if mark == "culprit":
        _stamp(img, x + CW // 2 - 4, y + 70, "HUNG THỦ", RED)


def _stamp(img, cx, cy, text, col):
    f = get_font(20)
    tmp = Image.new("RGBA", (CW + 40, 70), (0, 0, 0, 0))
    td = ImageDraw.Draw(tmp)
    w = int(text_w(td, T(text), f)) + 24
    ox = (tmp.width - w) // 2
    td.rounded_rectangle([ox, 10, ox + w, 58], radius=6, outline=col + (255,), width=4)
    td.text((tmp.width // 2, 34), T(text), font=f, fill=col + (255,), anchor="mm")
    tmp = tmp.rotate(14, expand=True, resample=Image.BICUBIC)
    img.paste(tmp, (cx - tmp.width // 2, cy - tmp.height // 2), tmp)


def _board(case, found=None, closed=None, votes=None):
    n = len(case["sus"])
    W = max(760, 40 + n * (CW + GAP) - GAP)
    H = 112 + CH + 30 + 96 + 24
    img = gradient(W, H, WALL_TOP, WALL_BOT)
    d = ImageDraw.Draw(img)
    for gx in range(0, W, 28):                                       # lưới mờ của bảng
        d.line([(gx, 0), (gx, H)], fill=mix(WALL_TOP, WALL_BOT, 0.55))
    d.rectangle([0, 0, W, 6], fill=RED)
    title = T(case["title"], 48)
    shadow_text(d, (28, 22), title, fit_font(d, title, 28, W - 56), (255, 255, 255))
    sub = T(f"Nạn nhân: {case['victim']}  •  {case['scene']}", 110)
    d.text((30, 66), sub, font=fit_font(d, sub, 14, W - 60, False), fill=(172, 184, 208))
    d.text((30, 90), T(f"{n} nghi phạm, 5 manh mối. Mỗi manh mối nói về hung thủ — hãy đối chiếu với hồ sơ."), font=get_font(13, False), fill=(130, 144, 172))
    x0 = (W - (n * (CW + GAP) - GAP)) // 2
    for i, s in enumerate(case["sus"]):
        mark = None
        if closed is not None:
            mark = "culprit" if i == closed["culprit"] else "innocent"
        _card(img, x0 + i * (CW + GAP), 112, i, s, mark, votes=None if votes is None else votes[i])
    d = ImageDraw.Draw(img)
    # hàng thẻ manh mối
    ty = 112 + CH + 30
    tw = (W - 56 - 4 * 10) // 5
    for k, c in enumerate(case["clues"]):
        tx = 28 + k * (tw + 10)
        col = CAT_COLOR[c["cat"]]
        got = bool(found and found.get(k))
        rounded(d, [tx, ty, tx + tw, ty + 86], r=10, fill=mix(WALL_BOT, col, 0.22 if got else 0.1), outline=col, width=3 if got else 1)
        d.ellipse([tx + 10, ty + 10, tx + 36, ty + 36], fill=col)
        d.text((tx + 23, ty + 23), str(k + 1), font=get_font(15), fill=INK, anchor="mm")
        d.text((tx + 46, ty + 23), T(c["label"], 16), font=fit_font(d, T(c["label"], 16), 14, tw - 54), fill=(255, 255, 255), anchor="lm")
        d.text((tx + 12, ty + 52), T(c["title"], 26), font=fit_font(d, T(c["title"], 26), 12, tw - 24, False), fill=(200, 210, 228), anchor="lm")
        status = "Đã điều tra" if got else "Chưa điều tra"
        d.text((tx + 12, ty + 72), T(status), font=get_font(11), fill=col if got else (120, 134, 160), anchor="lm")
    return img, x0


def case_board(case, found=None):
    """Bảng đầu vụ án. found: {chỉ_số_manh_mối: True} để đánh dấu đã điều tra."""
    if not HAS_PIL:
        return None
    return _board(case, found)[0]


def case_closed(case, votes):
    """Ảnh kết án. votes: list[int] số phiếu mỗi nghi phạm; sợi dây đỏ nối hung thủ xuống 5 manh mối."""
    if not HAS_PIL:
        return None
    img, x0 = _board(case, {i: True for i in range(5)}, {"culprit": case["culprit"]}, votes)
    d = ImageDraw.Draw(img)
    cx = x0 + case["culprit"] * (CW + GAP) + CW // 2
    ty = 112 + CH + 30
    W = img.width
    tw = (W - 56 - 4 * 10) // 5
    d.line([(cx, 112 + CH), (cx, ty - 12)], fill=RED, width=3)
    for k in range(5):                                              # dây đỏ chia nhánh tới từng manh mối
        tx = 28 + k * (tw + 10) + tw // 2
        d.line([(cx, ty - 12), (tx, ty - 12), (tx, ty)], fill=RED, width=2)
        d.ellipse([tx - 5, ty - 5, tx + 5, ty + 5], fill=RED)
    d.ellipse([cx - 6, 112 + CH - 6, cx + 6, 112 + CH + 6], fill=RED)
    return img


def case_closed_file(case, votes, name="ket_an.png"):
    img = case_closed(case, votes)
    return None if img is None else to_file(img, name)
