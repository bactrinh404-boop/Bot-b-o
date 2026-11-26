"""
ww1_graphics.py — Đồ họa Đại Chiến Thế Giới I (bản nâng cấp)

Có sẵn:
  • generate_battlefield_image : bản đồ chiến trường (cờ, lính, xe tăng, thời tiết, hiệu ứng)
  • generate_role_card         : thẻ hồ sơ chức vụ (gửi riêng cho từng người chơi)
  • generate_victory_image     : poster kết thúc chiến dịch
  • build_ascii_status         : thanh trạng thái dạng emoji trong embed
Tất cả hàm vẽ là đồng bộ → gọi bằng asyncio.to_thread(...).
"""
import random

from game_images import (
    HAS_PIL, Image, ImageDraw, ImageFilter, get_font, T, gradient, mix, rounded, bar,
    draw_flag, shadow_text, wrap_text, fit_font, to_file,
)

EVENT_LABELS = {
    "CLEAR": "BẦU TRỜI QUANG ĐÃNG",
    "MUD": "BÙN LẦY PASSCHENDAELE",
    "ARTILLERY": "MƯA PHÁO KÍCH MÀN ĐÊM",
    "AIR_SUPPORT": "TRINH SÁT KHÔNG QUÂN",
    "FOG": "SƯƠNG MÙ DÀY ĐẶC",
    "ANTHEM": "KHÚC QUÂN HÀNH VANG VỌNG",
    "SNOW": "BÃO TUYẾT MÙA ĐÔNG",
    "SUPPLY_DROP": "THẢ DÙ TIẾP TẾ",
    "DINH_CHIEN": "KẾT THÚC CHIẾN DỊCH",
}

TEAM_VN = {"Entente": "HIỆP ƯỚC", "Central": "LIÊN MINH TRUNG TÂM"}
ENT_COL = (52, 152, 219)
CEN_COL = (231, 76, 60)


# ==========================================
# HÌNH VẼ NHỎ: LÍNH, XE TĂNG, MÁY BAY, DÙ
# ==========================================
def _soldier(d, x, y, col, facing=1, s=1.0):
    dark = mix(col, (0, 0, 0), 0.45)
    h = 11 * s
    d.rectangle([x - 3 * s, y - h, x + 3 * s, y], fill=col)                       # thân
    d.ellipse([x - 3 * s, y - h - 6 * s, x + 3 * s, y - h], fill=(222, 190, 160))  # đầu
    d.pieslice([x - 4 * s, y - h - 8 * s, x + 4 * s, y - h - 1 * s], 180, 360, fill=dark)  # mũ
    d.line([(x, y - h + 3 * s), (x + facing * 10 * s, y - h - 2 * s)], fill=(30, 30, 30), width=max(1, int(s)))  # súng


def _tank(d, x, y, col, facing=1):
    dark = mix(col, (0, 0, 0), 0.5)
    d.rounded_rectangle([x - 22, y - 6, x + 22, y + 10], radius=7, fill=dark)       # xích
    d.rectangle([x - 18, y - 12, x + 18, y - 3], fill=col)                         # thân
    d.rectangle([x - 8, y - 20, x + 8, y - 12], fill=mix(col, (255, 255, 255), 0.15))  # tháp pháo
    d.line([(x + facing * 8, y - 16), (x + facing * 30, y - 18)], fill=(25, 25, 25), width=3)  # nòng


def _plane(d, x, y, col, facing=1):
    d.polygon([(x - 18 * facing, y), (x + 18 * facing, y - 3), (x + 18 * facing, y + 3)], fill=col)
    d.polygon([(x - 4 * facing, y), (x + 4 * facing, y - 14), (x + 8 * facing, y - 14), (x + 6 * facing, y)], fill=col)
    d.polygon([(x - 4 * facing, y), (x + 4 * facing, y + 14), (x + 8 * facing, y + 14), (x + 6 * facing, y)], fill=col)


def _parachute(d, x, y):
    d.pieslice([x - 16, y - 18, x + 16, y + 14], 180, 360, fill=(215, 220, 205))
    d.line([(x - 16, y - 2), (x - 5, y + 18)], fill=(200, 200, 200), width=1)
    d.line([(x + 16, y - 2), (x + 5, y + 18)], fill=(200, 200, 200), width=1)
    d.rectangle([x - 6, y + 18, x + 6, y + 28], fill=(150, 105, 55), outline=(90, 60, 30))


# ==========================================
# BẢN ĐỒ CHIẾN TRƯỜNG 860x440
# ==========================================
def generate_battlefield_image(turn, phase, hp_entente, hp_central, mor_entente, mor_central,
                               event_code, fx_list=None, ent_nations=None, cen_nations=None):
    if not HAS_PIL:
        return None

    fx_list = fx_list or []
    ent_nations = ent_nations or []
    cen_nations = cen_nations or []
    W, H = 860, 440
    is_night = (phase == "NIGHT")
    header_color = (10, 12, 18) if is_night else (20, 24, 32)
    phase_label = T("BAN ĐÊM — MẬT LỆNH") if is_night else T("BAN NGÀY — HỘI NGHỊ")
    phase_color = (155, 89, 182) if is_night else (241, 196, 15)

    img = (gradient(W, H, (14, 17, 26), (8, 9, 14)) if is_night
           else gradient(W, H, (42, 48, 60), (24, 28, 36))).convert("RGBA")
    d = ImageDraw.Draw(img)
    rng = random.Random(turn * 101 + hp_entente * 7 + hp_central)

    # ---------- 1. HEADER ----------
    d.rectangle([0, 0, W, 92], fill=header_color)
    d.text((25, 10), T(f"GREAT WAR 1914-1918  |  LƯỢT {turn}") + "  |  " + phase_label, fill=phase_color, font=get_font(15))

    d.text((25, 34), T(f"HIỆP ƯỚC — Phòng tuyến: {hp_entente}/100"), fill=(93, 173, 226), font=get_font(13))
    bar(d, 25, 54, 360, 13, hp_entente / 100, ENT_COL, outline=(52, 152, 219))
    d.text((25, 70), T(f"Sĩ khí: {mor_entente}/100"), fill=(133, 193, 233), font=get_font(11))
    bar(d, 180, 72, 205, 9, mor_entente / 100, (46, 204, 113), outline=(46, 204, 113))

    d.text((475, 34), T(f"LIÊN MINH — Phòng tuyến: {hp_central}/100"), fill=(236, 112, 99), font=get_font(13))
    bar(d, 475, 54, 360, 13, hp_central / 100, CEN_COL, outline=(231, 76, 60), reverse=True)
    d.text((475, 70), T(f"Sĩ khí: {mor_central}/100"), fill=(241, 148, 138), font=get_font(11))
    bar(d, 630, 72, 205, 9, mor_central / 100, (243, 156, 18), outline=(243, 156, 18), reverse=True)

    # ---------- 2. CHIẾN TRƯỜNG ----------
    top_y, bot_y = 102, 375
    total_hp = max(1, hp_entente + hp_central)
    fx_ = int(140 + (W - 280) * (hp_entente / total_hp))
    fx_ = max(240, min(W - 240, fx_))

    ent_c = ((20, 38, 62), (12, 22, 38)) if is_night else ((34, 62, 96), (24, 44, 70))
    cen_c = ((62, 20, 26), (36, 12, 16)) if is_night else ((92, 30, 36), (60, 20, 24))
    img.paste(gradient(fx_ - 30, bot_y - top_y, *ent_c), (30, top_y))
    img.paste(gradient(W - 30 - fx_, bot_y - top_y, *cen_c), (fx_, top_y))
    d = ImageDraw.Draw(img)
    d.rectangle([30, top_y, fx_, bot_y], outline=ENT_COL, width=2)
    d.rectangle([fx_, top_y, W - 30, bot_y], outline=CEN_COL, width=2)

    grid = (45, 52, 62)
    for gx in range(80, W - 40, 70):
        d.line([(gx, top_y), (gx, bot_y)], fill=grid, width=1)
    for gy in range(top_y + 45, bot_y, 55):
        d.line([(30, gy), (W - 30, gy)], fill=grid, width=1)
    for _ in range(90):  # bụi đất
        px, py = rng.randint(34, W - 34), rng.randint(top_y + 4, bot_y - 4)
        d.point((px, py), fill=(70, 62, 54))

    if is_night:  # sao + trăng
        for _ in range(26):
            d.point((rng.randint(40, W - 40), rng.randint(top_y + 4, top_y + 42)), fill=(190, 200, 230))
        d.ellipse([W - 130, top_y + 10, W - 106, top_y + 34], fill=(232, 232, 210))
        d.ellipse([W - 122, top_y + 8, W - 98, top_y + 32], fill=(14, 17, 26))

    # Vùng đất chết + dây thép gai
    d.rectangle([fx_ - 18, top_y, fx_ + 18, bot_y], fill=(42, 38, 34))
    for y in range(top_y + 10, bot_y - 10, 24):
        d.line([(fx_ - 9, y), (fx_ + 9, y + 12)], fill=(170, 170, 170), width=2)
        d.line([(fx_ + 9, y), (fx_ - 9, y + 12)], fill=(170, 170, 170), width=2)
        d.line([(fx_ - 15, y + 6), (fx_ - 15, y + 20)], fill=(110, 90, 60), width=2)
        d.line([(fx_ + 15, y + 6), (fx_ + 15, y + 20)], fill=(110, 90, 60), width=2)

    # Chiến hào răng cưa + bao cát
    for y in range(top_y + 12, bot_y - 18, 26):
        d.line([(fx_ - 42, y), (fx_ - 28, y + 12), (fx_ - 42, y + 24)], fill=(93, 173, 226), width=3)
        d.line([(fx_ + 42, y), (fx_ + 28, y + 12), (fx_ + 42, y + 24)], fill=(236, 112, 99), width=3)
        d.rounded_rectangle([fx_ - 56, y + 8, fx_ - 46, y + 15], radius=3, fill=(120, 105, 80))
        d.rounded_rectangle([fx_ + 46, y + 8, fx_ + 56, y + 15], radius=3, fill=(120, 105, 80))

    # Hố bom
    for _ in range(14):
        cx = rng.randint(fx_ - 130, fx_ + 130)
        cy = rng.randint(top_y + 15, bot_y - 15)
        r = rng.randint(4, 9)
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(28, 25, 23), outline=(110, 100, 90))

    # Lính (số lượng phản ánh Sĩ khí)
    def troop_count(m):
        return 3 + int(round(5 * max(0, min(100, m)) / 100))
    for side, mor, col, sign in (("E", mor_entente, (70, 130, 190), -1), ("C", mor_central, (190, 80, 70), 1)):
        n = troop_count(mor)
        for i in range(n):
            sy = top_y + 34 + int(i * (bot_y - top_y - 100) / max(1, n - 1))
            sx = fx_ + sign * (66 + (i % 2) * 26)
            _soldier(d, sx, sy, col, facing=-sign, s=1.1)

    # Xe tăng khi có xung phong
    if "ATTACK" in fx_list:
        _tank(d, fx_ - 96, (top_y + bot_y) // 2 - 14, (70, 125, 185), 1)
        _tank(d, fx_ + 96, (top_y + bot_y) // 2 + 36, (185, 75, 65), -1)

    # Cờ các quốc gia còn trong trận
    fw, fh = 26, 17
    for i, code in enumerate(ent_nations[:5]):
        draw_flag(d, 40 + i * 31, bot_y - 28, fw, fh, code)
    for i, code in enumerate(cen_nations[:4]):
        draw_flag(d, W - 40 - fw - i * 31, bot_y - 28, fw, fh, code)

    # Cờ phướn "FRONT"
    d.line([(fx_, top_y + 2), (fx_, top_y + 30)], fill=(210, 210, 210), width=2)
    d.polygon([(fx_, top_y + 2), (fx_ + 20, top_y + 8), (fx_, top_y + 14)], fill=(241, 196, 15))

    # ---------- 3. THỜI TIẾT & HIỆU ỨNG (lớp RGBA trong suốt) ----------
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    fog = None

    if event_code == "MUD":
        for _ in range(8):
            px, py = rng.randint(60, W - 90), rng.randint(top_y + 30, bot_y - 20)
            od.ellipse([px, py, px + rng.randint(30, 60), py + rng.randint(8, 16)], fill=(90, 80, 60, 120))
        for _ in range(80):
            px, py = rng.randint(30, W - 30), rng.randint(top_y, bot_y - 10)
            od.line([(px, py), (px - 6, py + 14)], fill=(170, 190, 220, 120), width=1)
    elif event_code == "FOG":
        fog = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        fd = ImageDraw.Draw(fog)
        for _ in range(9):
            cx, cy = rng.randint(60, W - 60), rng.randint(top_y + 20, bot_y - 20)
            rx, ry = rng.randint(90, 170), rng.randint(26, 52)
            fd.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], fill=(215, 220, 230, 85))
        fog = fog.filter(ImageFilter.GaussianBlur(16))
    elif event_code == "ARTILLERY":
        for _ in range(9):
            ex, ey = rng.randint(50, W - 50), rng.randint(top_y + 15, bot_y - 15)
            od.ellipse([ex - 22, ey - 22, ex + 22, ey + 22], fill=(255, 140, 30, 70))
            od.ellipse([ex - 8, ey - 8, ex + 8, ey + 8], fill=(255, 240, 180, 230))
    elif event_code == "AIR_SUPPORT":
        _plane(od, 190 + rng.randint(-30, 30), top_y + 40, (30, 36, 48, 235), 1)
        _plane(od, W - 210 + rng.randint(-30, 30), top_y + 70, (30, 36, 48, 235), -1)
    elif event_code == "SNOW":
        for _ in range(130):
            px, py = rng.randint(30, W - 30), rng.randint(top_y, bot_y)
            r = rng.choice((1, 1, 2))
            od.ellipse([px - r, py - r, px + r, py + r], fill=(245, 248, 255, 210))
    elif event_code == "SUPPLY_DROP":
        for _ in range(3):
            _parachute(od, rng.randint(120, W - 120), rng.randint(top_y + 40, top_y + 150))
    elif event_code == "ANTHEM":
        step = 34
        for i, px in enumerate(range(40, W - 40, step)):
            c = (52, 152, 219, 235) if px < fx_ else (231, 76, 60, 235)
            od.polygon([(px, top_y + 3), (px + step - 4, top_y + 3), (px + (step - 4) // 2, top_y + 22)], fill=c)

    if "SABOTAGE" in fx_list:
        for _ in range(6):
            sx, sy = rng.randint(fx_ - 140, fx_ + 140), rng.randint(top_y + 20, bot_y - 20)
            od.ellipse([sx - 22, sy - 22, sx + 22, sy + 22], fill=(142, 68, 173, 80))
            od.ellipse([sx - 12, sy - 12, sx + 12, sy + 12], fill=(142, 68, 173, 235), outline=(210, 180, 222, 255), width=2)
    if "HEAL" in fx_list:
        for _ in range(6):
            hx, hy = rng.randint(fx_ - 120, fx_ + 120), rng.randint(top_y + 20, bot_y - 20)
            od.ellipse([hx - 16, hy - 16, hx + 16, hy + 16], fill=(46, 204, 113, 70))
            od.rectangle([hx - 3, hy - 10, hx + 3, hy + 10], fill=(235, 255, 240, 240))
            od.rectangle([hx - 10, hy - 3, hx + 10, hy + 3], fill=(235, 255, 240, 240))
    if "GAS" in fx_list:
        for _ in range(9):
            gx, gy = rng.randint(fx_ - 100, fx_ + 100), rng.randint(top_y + 20, bot_y - 20)
            od.ellipse([gx - 26, gy - 18, gx + 26, gy + 18], fill=(130, 180, 50, 120), outline=(180, 230, 80, 180))
    if any(k in fx_list for k in ("ARTILLERY", "ATTACK", "SKILL")):
        for _ in range(7):
            ex, ey = rng.randint(fx_ - 90, fx_ + 90), rng.randint(top_y + 20, bot_y - 20)
            od.ellipse([ex - 24, ey - 24, ex + 24, ey + 24], fill=(255, 150, 30, 70))
            od.ellipse([ex - 15, ey - 15, ex + 15, ey + 15], fill=(243, 156, 18, 255), outline=(231, 76, 60, 255), width=2)
            od.ellipse([ex - 6, ey - 6, ex + 6, ey + 6], fill=(255, 250, 200, 255))

    img = Image.alpha_composite(img, ov)
    if fog is not None:
        img = Image.alpha_composite(img, fog)
    d = ImageDraw.Draw(img)

    # ---------- 4. FOOTER ----------
    d.rectangle([0, 385, W, H], fill=header_color)
    label = T(EVENT_LABELS.get(event_code, event_code))
    lw = int(d.textlength(label, font=get_font(12))) + 26
    rounded(d, [25, 396, 25 + lw, 422], r=13, fill=(48, 40, 10), outline=(241, 196, 15), width=2)
    d.text((38, 409), label, fill=(241, 196, 15), font=get_font(12), anchor="lm")

    lx = max(300, 25 + lw + 30)
    for col, txt in ((ENT_COL, "HIỆP ƯỚC"), ((86, 74, 62), "ĐẤT CHẾT"), (CEN_COL, "LIÊN MINH")):
        d.rectangle([lx, 404, lx + 14, 418], fill=col)
        d.text((lx + 22, 411), T(txt), fill=(189, 195, 199), font=get_font(11), anchor="lm")
        lx += 32 + int(d.textlength(T(txt), font=get_font(11))) + 24

    return to_file(img, "ban_do_chien_truong.png")


# ==========================================
# THẺ HỒ SƠ CHỨC VỤ (gửi riêng, ephemeral)
# ==========================================
def generate_role_card(nation_code, nation_name, cover_team, true_team, role_name, role_short,
                       skill_title, role_desc, nation_skill, nation_skill_desc):
    if not HAS_PIL:
        return None
    W = 720
    is_spy = (cover_team != true_team)

    # --- đo trước để tính chiều cao ---
    probe = ImageDraw.Draw(Image.new("RGB", (4, 4)))
    desc_lines = wrap_text(probe, T(role_desc), get_font(14, False), W - 72)
    if len(desc_lines) > 5:
        desc_lines = desc_lines[:5]
        desc_lines[-1] = desc_lines[-1].rstrip(" .,;") + "..."
    ns_lines = wrap_text(probe, T(nation_skill_desc), get_font(13, False), W - 72)[:2]

    div = 134 + (26 if is_spy else 0)            # đường kẻ dưới phần đầu
    y_role = div + 12
    y_desc = div + 106
    y_ns = y_desc + max(len(desc_lines), 1) * 22 + 12
    H = y_ns + 34 + len(ns_lines) * 20 + 26

    top, bot = ((46, 24, 44), (20, 10, 20)) if is_spy else ((40, 46, 32), (18, 21, 15))
    img = gradient(W, H, top, bot).convert("RGBA")
    d = ImageDraw.Draw(img)
    gold = (214, 186, 120)
    d.rounded_rectangle([10, 10, W - 10, H - 10], radius=16, outline=gold, width=3)
    d.rounded_rectangle([18, 18, W - 18, H - 18], radius=12, outline=mix(gold, bot, 0.6), width=1)

    # Cờ + tên quốc gia
    draw_flag(d, 36, 36, 118, 78, nation_code)
    d.text((176, 38), T("QUỐC GIA LÃNH ĐẠO"), font=get_font(12), fill=(170, 165, 140))
    shadow_text(d, (176, 54), T(nation_name), fit_font(d, T(nation_name), 30, 240), (255, 255, 255))

    def chip(x, y, text, col):
        t = T(text)
        w = int(d.textlength(t, font=get_font(12))) + 22
        rounded(d, [x, y, x + w, y + 24], r=12, fill=mix((15, 15, 15), col, 0.35), outline=col, width=2)
        d.text((x + 11, y + 12), t, font=get_font(12), fill=(255, 255, 255), anchor="lm")
        return w

    cover_col = ENT_COL if cover_team == "Entente" else CEN_COL
    true_col = ENT_COL if true_team == "Entente" else CEN_COL
    chip(176, 90, f"Vỏ bọc: {TEAM_VN[cover_team]}", cover_col)
    if is_spy:
        chip(176, 118, f"PHỤC VỤ THẬT: {TEAM_VN[true_team]}", true_col)

    # Chức vụ
    d.line([(36, div), (W - 36, div)], fill=mix(gold, bot, 0.5), width=1)
    d.text((36, y_role), T("CHỨC VỤ BÍ MẬT"), font=get_font(12), fill=(170, 165, 140))
    shadow_text(d, (36, y_role + 18), T(role_name), fit_font(d, T(role_name), 32, W - 72), (253, 227, 120))
    d.text((36, y_role + 64), T(skill_title), font=get_font(16), fill=(255, 255, 255))
    for i, line in enumerate(desc_lines):
        d.text((36, y_desc + i * 22), line, font=get_font(14, False), fill=(222, 222, 214))

    # Tuyệt chiêu quốc gia
    d.line([(36, y_ns), (W - 36, y_ns)], fill=mix(gold, bot, 0.5), width=1)
    d.text((36, y_ns + 10), T(f"TUYỆT CHIÊU QUỐC GIA: {nation_skill}"), font=get_font(14),
           fill=(133, 193, 233) if cover_team == "Entente" else (241, 148, 138))
    for i, line in enumerate(ns_lines):
        d.text((36, y_ns + 34 + i * 20), line, font=get_font(13, False), fill=(200, 200, 192))

    # Con dấu TUYỆT MẬT (xoay nghiêng)
    stamp = Image.new("RGBA", (240, 72), (0, 0, 0, 0))
    sd = ImageDraw.Draw(stamp)
    sd.rounded_rectangle([3, 3, 237, 69], radius=9, outline=(210, 60, 50, 215), width=4)
    sd.text((120, 36), T("TUYỆT MẬT"), font=get_font(28), fill=(210, 60, 50, 215), anchor="mm")
    stamp = stamp.rotate(14, expand=True, resample=Image.BICUBIC)
    img.alpha_composite(stamp, (W - 40 - stamp.width, 22))

    return to_file(img, "the_chuc_vu.png")


# ==========================================
# POSTER KẾT THÚC CHIẾN DỊCH
# ==========================================
def generate_victory_image(win_team, reason, turns, hp_ent, hp_cen, mor_ent, mor_cen, flag_codes, mvp_text=""):
    if not HAS_PIL:
        return None
    W, H = 860, 420
    if win_team == "Entente":
        top, bot, accent, title = (30, 80, 130), (8, 20, 36), ENT_COL, "PHE HIỆP ƯỚC ĐẠI THẮNG"
    elif win_team == "Central":
        top, bot, accent, title = (130, 40, 34), (36, 8, 8), CEN_COL, "LIÊN MINH TRUNG TÂM ĐẠI THẮNG"
    else:
        top, bot, accent, title = (70, 74, 82), (20, 22, 26), (189, 195, 199), "HÒA NHAU — HÒA BÌNH TRONG DANH DỰ"
    img = gradient(W, H, top, bot).convert("RGBA")
    d = ImageDraw.Draw(img)
    rng = random.Random(turns * 37 + hp_ent + hp_cen)
    for _ in range(60):  # hoa giấy / tàn lửa
        px, py = rng.randint(0, W), rng.randint(0, 170)
        r = rng.randint(1, 3)
        d.ellipse([px - r, py - r, px + r, py + r], fill=mix(accent, (255, 255, 255), rng.random() * 0.6))
    d.rectangle([0, 0, W, 6], fill=accent)

    shadow_text(d, (W // 2, 44), T(title), fit_font(d, T(title), 40, W - 60), (255, 255, 255), anchor="mm", offset=3)
    d.text((W // 2, 82), T("KẾT THÚC SAU " + str(turns) + " LƯỢT GIAO TRANH"), font=get_font(14), fill=mix(accent, (255, 255, 255), 0.5), anchor="mm")

    # Hàng cờ
    codes = list(flag_codes)[:9]
    fw, fh, gap = 84, 56, 14
    total = len(codes) * fw + max(0, len(codes) - 1) * gap
    x = (W - total) // 2
    for code in codes:
        d.rectangle([x - 3, 112 - 3, x + fw + 3, 112 + fh + 3], fill=(240, 220, 150))
        draw_flag(d, x, 112, fw, fh, code)
        x += fw + gap

    # Lý do
    for i, line in enumerate(wrap_text(d, T(reason), get_font(15, False), W - 120)[:2]):
        d.text((W // 2, 196 + i * 22), line, font=get_font(15, False), fill=(235, 235, 235), anchor="mm")

    # Hai khối chỉ số
    def block(x, label, col, hp, mor):
        rounded(d, [x, 250, x + 380, 340], r=14, fill=mix((12, 14, 20), col, 0.18), outline=col, width=2)
        d.text((x + 16, 260), T(label), font=get_font(14), fill=col)
        d.text((x + 16, 284), T(f"Phòng tuyến {hp}/100"), font=get_font(12, False), fill=(220, 220, 220))
        bar(d, x + 150, 286, 214, 11, hp / 100, col)
        d.text((x + 16, 310), T(f"Sĩ khí {mor}/100"), font=get_font(12, False), fill=(220, 220, 220))
        bar(d, x + 150, 312, 214, 11, mor / 100, (243, 196, 15))
    block(40, "HIỆP ƯỚC", ENT_COL, hp_ent, mor_ent)
    block(440, "LIÊN MINH TRUNG TÂM", CEN_COL, hp_cen, mor_cen)

    if mvp_text:
        rounded(d, [40, 358, W - 40, 396], r=19, fill=(52, 42, 8), outline=(241, 196, 15), width=2)
        d.text((W // 2, 377), T("MVP CHIẾN DỊCH:  " + mvp_text, 80), font=get_font(16), fill=(253, 227, 120), anchor="mm")

    return to_file(img, "ket_qua_chien_dich.png")


# ==========================================
# THANH TRẠNG THÁI EMOJI TRONG EMBED
# ==========================================
def build_ascii_status(hp_entente, hp_central, mor_entente, mor_central):
    total = max(1, hp_entente + hp_central)
    ent_blocks = max(1, min(13, round((hp_entente / total) * 14)))
    cen_blocks = 14 - ent_blocks
    front_bar = "🟦" * ent_blocks + "💥" + "🟥" * cen_blocks
    return (
        f"🏰 **Phòng tuyến:** `{hp_entente} HP` {front_bar} `{hp_central} HP`\n"
        f"🔥 **Sĩ khí quân đội:** 🔵 `{mor_entente}/100`  ⚔️  🔴 `{mor_central}/100`"
    )
