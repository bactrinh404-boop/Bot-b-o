import io
import random
import discord

try:
    from PIL import Image, ImageDraw, ImageFont
    HAS_PIL = True
except ImportError:
    HAS_PIL = False

EVENT_LABELS = {
    "CLEAR": "BAU TROI QUANG DANG",
    "MUD": "BUN LAY PASSCHENDAELE",
    "ARTILLERY": "MUA PHAO KICH MAN DEM",
    "AIR_SUPPORT": "TRINH SAT KHONG QUAN",
    "FOG": "SUONG MU DAY DAC",
    "ANTHEM": "KHUC QUAN HANH VANG VONG",
    "DINH_CHIEN": "KET THUC CHIEN DICH"
}

def _get_font(size):
    if not HAS_PIL:
        return None
    for font_name in ["DejaVuSans-Bold.ttf", "Arial.ttf", "arial.ttf"]:
        try:
            return ImageFont.truetype(font_name, size)
        except:
            continue
    try:
        return ImageFont.load_default(size=size)
    except:
        return ImageFont.load_default()

def generate_battlefield_image(turn, phase, hp_entente, hp_central, mor_entente, mor_central, event_code, fx_list=None):
    """Vẽ bản đồ chiến thuật 860x430 hiển thị giai đoạn Ngày/Đêm, HP, Sĩ khí, Chiến hào & Hiệu ứng"""
    if not HAS_PIL:
        return None

    fx_list = fx_list or []
    W, H = 860, 430

    is_night = (phase == "NIGHT")
    bg_color = (14, 17, 26) if is_night else (28, 32, 40)
    header_color = (10, 12, 18) if is_night else (20, 24, 32)
    phase_label = "BAN DEM - MAT LENH" if is_night else "BAN NGAY - HOI NGHI"
    phase_color = (155, 89, 182) if is_night else (241, 196, 15)

    img = Image.new("RGB", (W, H), bg_color)
    draw = ImageDraw.Draw(img)

    font_title = _get_font(15)
    font_med = _get_font(13)
    font_small = _get_font(11)

    # 1. HEADER BAR
    draw.rectangle([0, 0, W, 92], fill=header_color)
    draw.text((25, 10), f"GREAT WAR 1914-1918  |  LUOT {turn}  |  {phase_label}", fill=phase_color, font=font_title)

    # Phe Hiệp Ước (Trái)
    draw.text((25, 36), f"HIEP UOC - Phong tuyen: {hp_entente}/100", fill=(93, 173, 226), font=font_med)
    draw.rectangle([25, 54, 385, 66], fill=(35, 40, 48), outline=(52, 152, 219))
    w_hp_ent = int(358 * (max(0, min(100, hp_entente)) / 100))
    if w_hp_ent > 0:
        draw.rectangle([26, 55, 26 + w_hp_ent, 65], fill=(52, 152, 219))

    draw.text((25, 70), f"Si khi quan doi: {mor_entente}/100", fill=(133, 193, 233), font=font_small)
    draw.rectangle([180, 72, 385, 81], fill=(35, 40, 48), outline=(46, 204, 113))
    w_mor_ent = int(203 * (max(0, min(100, mor_entente)) / 100))
    if w_mor_ent > 0:
        draw.rectangle([181, 73, 181 + w_mor_ent, 80], fill=(46, 204, 113))

    # Phe Liên Minh (Phải)
    draw.text((475, 36), f"LIEN MINH - Phong tuyen: {hp_central}/100", fill=(236, 112, 99), font=font_med)
    draw.rectangle([475, 54, 835, 66], fill=(35, 40, 48), outline=(231, 76, 60))
    w_hp_cen = int(358 * (max(0, min(100, hp_central)) / 100))
    if w_hp_cen > 0:
        draw.rectangle([834 - w_hp_cen, 55, 834, 65], fill=(231, 76, 60))

    draw.text((475, 70), f"Si khi quan doi: {mor_central}/100", fill=(241, 148, 138), font=font_small)
    draw.rectangle([630, 72, 835, 81], fill=(35, 40, 48), outline=(243, 156, 18))
    w_mor_cen = int(203 * (max(0, min(100, mor_central)) / 100))
    if w_mor_cen > 0:
        draw.rectangle([834 - w_mor_cen, 73, 834, 80], fill=(243, 156, 18))

    # 2. KHU VỰC CHIẾN TRƯỜNG
    top_y, bot_y = 102, 375
    total_hp = max(1, hp_entente + hp_central)
    frontline_x = int(140 + (W - 280) * (hp_entente / total_hp))
    frontline_x = max(210, min(W - 210, frontline_x))

    ent_fill = (20, 38, 62) if is_night else (28, 54, 86)
    cen_fill = (62, 20, 26) if is_night else (86, 28, 34)

    draw.rectangle([30, top_y, frontline_x, bot_y], fill=ent_fill, outline=(52, 152, 219), width=2)
    draw.rectangle([frontline_x, top_y, W - 30, bot_y], fill=cen_fill, outline=(231, 76, 60), width=2)

    for gx in range(80, W - 40, 70):
        draw.line([(gx, top_y), (gx, bot_y)], fill=(45, 52, 62), width=1)
    for gy in range(top_y + 45, bot_y, 55):
        draw.line([(30, gy), (W - 30, gy)], fill=(45, 52, 62), width=1)

    # Vùng đất chết & Dây thép gai
    draw.rectangle([frontline_x - 18, top_y, frontline_x + 18, bot_y], fill=(42, 38, 34))
    for y in range(top_y + 10, bot_y - 10, 24):
        draw.line([(frontline_x - 9, y), (frontline_x + 9, y + 12)], fill=(170, 170, 170), width=2)
        draw.line([(frontline_x + 9, y), (frontline_x - 9, y + 12)], fill=(170, 170, 170), width=2)

    # Chiến hào răng cưa 2 bên
    for y in range(top_y + 12, bot_y - 18, 26):
        draw.line([(frontline_x - 42, y), (frontline_x - 28, y + 12), (frontline_x - 42, y + 24)], fill=(93, 173, 226), width=3)
        draw.line([(frontline_x + 42, y), (frontline_x + 28, y + 12), (frontline_x + 42, y + 24)], fill=(236, 112, 99), width=3)

    rng = random.Random(turn * 101 + hp_entente + hp_central)
    for _ in range(14):
        cx = rng.randint(frontline_x - 130, frontline_x + 130)
        cy = rng.randint(top_y + 15, bot_y - 15)
        r = rng.randint(4, 9)
        draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(28, 25, 23), outline=(110, 100, 90))

    # 3. HIỆU ỨNG VŨ KHÍ & KỸ NĂNG CHỨC VỤ
    if "SABOTAGE" in fx_list:
        for _ in range(6):
            sx = rng.randint(frontline_x - 140, frontline_x + 140)
            sy = rng.randint(top_y + 20, bot_y - 20)
            draw.ellipse([sx - 12, sy - 12, sx + 12, sy + 12], fill=(142, 68, 173), outline=(210, 180, 222), width=2)

    if "HEAL" in fx_list:
        for _ in range(6):
            hx = rng.randint(frontline_x - 120, frontline_x + 120)
            hy = rng.randint(top_y + 20, bot_y - 20)
            draw.ellipse([hx - 11, hy - 11, hx + 11, hy + 11], fill=(46, 204, 113), outline=(171, 235, 198), width=2)

    if "GAS" in fx_list:
        for _ in range(8):
            gx = rng.randint(frontline_x - 90, frontline_x + 90)
            gy = rng.randint(top_y + 20, bot_y - 20)
            draw.ellipse([gx - 22, gy - 16, gx + 22, gy + 16], fill=(130, 180, 50), outline=(180, 230, 80))

    if "ARTILLERY" in fx_list or "ATTACK" in fx_list or "SKILL" in fx_list:
        for _ in range(7):
            ex = rng.randint(frontline_x - 85, frontline_x + 85)
            ey = rng.randint(top_y + 20, bot_y - 20)
            draw.ellipse([ex - 15, ey - 15, ex + 15, ey + 15], fill=(243, 156, 18), outline=(231, 76, 60), width=2)
            draw.ellipse([ex - 6, ey - 6, ex + 6, ey + 6], fill=(255, 250, 200))

    # 4. FOOTER
    ev_label = EVENT_LABELS.get(event_code, event_code)
    draw.rectangle([0, 385, W, H], fill=header_color)
    draw.text((25, 398), f"[{ev_label}]", fill=(241, 196, 15), font=font_small)
    draw.text((260, 398), "[XANH] HIEP UOC   |   [XXX] NO MAN'S LAND   |   [DO] LIEN MINH", fill=(189, 195, 199), font=font_small)

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return discord.File(buf, filename="ban_do_chien_truong.png")

def build_ascii_status(hp_entente, hp_central, mor_entente, mor_central):
    total = max(1, hp_entente + hp_central)
    ent_blocks = max(1, min(13, round((hp_entente / total) * 14)))
    cen_blocks = 14 - ent_blocks
    front_bar = "🟦" * ent_blocks + "💥" + "🟥" * cen_blocks
    return (
        f"🏰 **Phòng tuyến:** `{hp_entente} HP` {front_bar} `{hp_central} HP`\n"
        f"🔥 **Sĩ khí quân đội:** 🔵 `{mor_entente}/100`  ⚔️  🔴 `{mor_central}/100`"
    )
