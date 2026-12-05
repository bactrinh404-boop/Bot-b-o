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


LV_TITLES = ((30, "Huyền Thoại"), (20, "Tinh Anh"), (10, "Chiến Binh"), (1, "Tân Binh"))
AWAKEN_LVS = (10, 20, 30)   # mốc thức tỉnh: mỗi mốc +5% vàng thám hiểm vĩnh viễn


def lv_title(lv):
    return next(name for need, name in LV_TITLES if lv >= need)


def awaken_tier(lv):
    """Số mốc thức tỉnh (10/20/30) đã qua: 0–3. Tính thẳng từ cấp nên thú cũ tự có."""
    return sum(lv >= m for m in AWAKEN_LVS)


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
    # --- Đợt 1b ---
    "meo_den": {"name": "Mèo Đen", "kind": "cat", "r": "C", "x": (),
                "pal": _p((58, 58, 72), (32, 32, 44), (120, 120, 142), (230, 140, 160))},
    "tho_nau": {"name": "Thỏ Nâu", "kind": "bunny", "r": "C", "x": (),
                "pal": _p((170, 120, 76), (120, 80, 46), (236, 214, 184), (250, 170, 190))},
    "rua_dat": {"name": "Rùa Đất", "kind": "turtle", "r": "C", "x": (),
                "pal": _p((150, 120, 70), (104, 80, 44), (214, 196, 150), (110, 150, 70))},
    "cao_tuyet": {"name": "Cáo Tuyết", "kind": "cat", "r": "R", "x": ("fox",),
                  "pal": _p((236, 242, 250), (176, 196, 224), (255, 255, 255), (70, 90, 130))},
    "vet_bien": {"name": "Vẹt Biển", "kind": "bird", "r": "R", "x": ("crest",),
                 "pal": _p((40, 184, 196), (24, 128, 150), (150, 236, 236), (255, 196, 60))},
    "tho_trang": {"name": "Thỏ Trăng", "kind": "bunny", "r": "R", "x": (),
                  "pal": _p((200, 190, 236), (150, 140, 200), (250, 246, 255), (255, 230, 150))},
    "soi_dem": {"name": "Sói Bóng Đêm", "kind": "cat", "r": "E", "x": ("wolf",),
                "pal": _p((74, 64, 112), (44, 36, 76), (150, 140, 200), (200, 120, 255))},
    "hoa_long": {"name": "Hỏa Long Con", "kind": "dragon", "r": "E", "x": (),
                 "pal": _p((232, 70, 40), (160, 36, 24), (255, 190, 90), (255, 220, 70))},
    "ky_lan_den": {"name": "Kỳ Lân Hắc Ám", "kind": "dog", "r": "L", "x": ("horn", "mane"),
                   "pal": _p((60, 52, 84), (34, 28, 54), (130, 110, 180), (190, 90, 255))},
    "rong_bang": {"name": "Rồng Băng Thần", "kind": "dragon", "r": "M", "x": ("cosmic",),
                  "pal": _p((130, 210, 255), (70, 140, 220), (235, 248, 255), (180, 240, 255))},
    # --- Đợt 1c ---
    "cho_trang": {"name": "Chó Trắng", "kind": "dog", "r": "C", "x": (),
                  "pal": _p((244, 240, 232), (196, 188, 176), (255, 255, 255), (60, 40, 30))},
    "bo_cau": {"name": "Bồ Câu", "kind": "bird", "r": "C", "x": (),
               "pal": _p((170, 178, 190), (120, 128, 146), (230, 234, 242), (240, 150, 160))},
    "meo_xiem": {"name": "Mèo Xiêm", "kind": "cat", "r": "R", "x": (),
                 "pal": _p((236, 214, 178), (110, 76, 56), (250, 238, 214), (110, 190, 255))},
    "rua_bien": {"name": "Rùa Biển", "kind": "turtle", "r": "R", "x": (),
                 "pal": _p((66, 150, 210), (36, 96, 156), (180, 226, 240), (250, 220, 130))},
    "tho_dao": {"name": "Thỏ Hoa Đào", "kind": "bunny", "r": "R", "x": (),
                "pal": _p((255, 186, 206), (226, 130, 164), (255, 238, 244), (255, 110, 150))},
    "ho_trang": {"name": "Hổ Trắng", "kind": "cat", "r": "E", "x": ("stripes",),
                 "pal": _p((240, 244, 250), (150, 170, 206), (255, 255, 255), (110, 180, 255))},
    "dai_bang": {"name": "Đại Bàng Gió", "kind": "bird", "r": "E", "x": ("crest",),
                 "pal": _p((140, 100, 62), (92, 62, 38), (250, 244, 230), (255, 196, 60))},
    "rong_ngoc": {"name": "Rồng Ngọc Lục Bảo", "kind": "dragon", "r": "L", "x": (),
                  "pal": _p((60, 200, 130), (30, 130, 90), (190, 250, 200), (255, 220, 90))},
    "ky_lan_lua": {"name": "Kỳ Lân Lửa", "kind": "dog", "r": "L", "x": ("horn", "mane"),
                   "pal": _p((255, 150, 80), (214, 80, 40), (255, 226, 160), (255, 70, 50))},
    "rong_hu_khong": {"name": "Rồng Hư Không", "kind": "dragon", "r": "M", "x": ("cosmic",),
                      "pal": _p((40, 28, 70), (20, 12, 44), (190, 80, 230), (255, 70, 190))},
}

# 6 loại trứng: giá, giây ấp, tỉ lệ độ hiếm (tổng 100)
EGGS = {
    "thuong": {"name": "Trứng Thường", "cost": 300_000, "secs": 3 * 60, "color": (190, 200, 190),
               "odds": {"C": 70, "R": 22, "E": 7, "L": 1}},
    "bac": {"name": "Trứng Bạc", "cost": 1_500_000, "secs": 10 * 60, "color": (150, 190, 255),
            "odds": {"C": 35, "R": 40, "E": 20, "L": 5}},
    "vang": {"name": "Trứng Vàng", "cost": 8_000_000, "secs": 30 * 60, "color": (255, 205, 80),
             "odds": {"R": 40, "E": 45, "L": 14, "M": 1}},
    "kim_cuong": {"name": "Trứng Kim Cương", "cost": 40_000_000, "secs": 3600, "color": (150, 230, 255),
                  "odds": {"E": 56, "L": 40, "M": 4}},
    "tinh_van": {"name": "Trứng Tinh Vân", "cost": 150_000_000, "secs": 2 * 3600, "color": (120, 90, 220),
                 "odds": {"E": 62, "L": 25, "M": 13}},
    "bi_an": {"name": "Trứng Bí Ẩn", "cost": 15_000_000, "secs": 20 * 60, "color": (200, 120, 230),
              "odds": {"R": 30, "E": 45, "L": 22, "M": 3}},
}

# Phụ kiện: slot, tên, giá shop, chỉ số (gold = % vàng, xp = % XP, time = -% thời gian đi, treasure = +% kho báu x2)
ACCESSORIES = {
    "vuong_mien": {"slot": "hat", "name": "Vương Miện Vàng", "price": 6_000_000, "stat": "gold", "val": 0.10},
    "phu_thuy": {"slot": "hat", "name": "Mũ Phù Thủy", "price": 3_000_000, "stat": "xp", "val": 0.15},
    "kinh_ram": {"slot": "hat", "name": "Kính Râm Ngầu", "price": 2_000_000, "stat": "treasure", "val": 0.04},
    "no_hong": {"slot": "hat", "name": "Nơ Hồng", "price": 1_000_000, "stat": "xp", "val": 0.08},
    "sung_quy": {"slot": "hat", "name": "Sừng Ác Quỷ", "price": 4_000_000, "stat": "time", "val": 0.06},
    "canh_tt": {"slot": "back", "name": "Cánh Thiên Thần", "price": 8_000_000, "stat": "time", "val": 0.08},
    "canh_rong": {"slot": "back", "name": "Cánh Rồng Đen", "price": 8_000_000, "stat": "gold", "val": 0.12},
    "ao_choang": {"slot": "back", "name": "Áo Choàng Hoàng Gia", "price": 5_000_000, "stat": "xp", "val": 0.12},
    "balo_mini": {"slot": "back", "name": "Balo Mini", "price": 2_000_000, "stat": "gold", "val": 0.05},
    "vong_sang": {"slot": "aura", "name": "Vòng Sáng Thần Thánh", "price": 10_000_000, "stat": "gold", "val": 0.15},
    "lua_xanh": {"slot": "aura", "name": "Lửa Xanh", "price": 6_000_000, "stat": "treasure", "val": 0.06},
    "sao_bang": {"slot": "aura", "name": "Sao Băng Xoay", "price": 7_000_000, "stat": "time", "val": 0.10},
    "bui_sao": {"slot": "aura", "name": "Bụi Tinh Tú", "price": 4_000_000, "stat": "xp", "val": 0.10},
    # --- Đợt 1b: đổi kiểu, không mạnh hơn món cũ cùng slot ---
    "cao_boi": {"slot": "hat", "name": "Mũ Cao Bồi", "price": 4_000_000, "stat": "gold", "val": 0.08},
    "dau_bep": {"slot": "hat", "name": "Mũ Đầu Bếp", "price": 2_500_000, "stat": "xp", "val": 0.12},
    "mu_len": {"slot": "hat", "name": "Mũ Len", "price": 2_500_000, "stat": "treasure", "val": 0.05},
    "canh_buom": {"slot": "back", "name": "Cánh Bướm", "price": 6_000_000, "stat": "time", "val": 0.07},
    "canh_co_khi": {"slot": "back", "name": "Cánh Cơ Khí", "price": 5_000_000, "stat": "gold", "val": 0.10},
    "khan_choang": {"slot": "back", "name": "Khăn Choàng", "price": 4_000_000, "stat": "xp", "val": 0.10},
    "vong_tim": {"slot": "aura", "name": "Vòng Tim", "price": 5_000_000, "stat": "xp", "val": 0.12},
    "tuyet_roi": {"slot": "aura", "name": "Tuyết Rơi", "price": 5_500_000, "stat": "time", "val": 0.08},
    "tia_set": {"slot": "aura", "name": "Tia Sét", "price": 9_000_000, "stat": "gold", "val": 0.14},
    # --- Đợt 1c ---
    "vong_hoa": {"slot": "hat", "name": "Vòng Hoa", "price": 2_500_000, "stat": "xp", "val": 0.10},
    "bang_do_ninja": {"slot": "hat", "name": "Băng Đô Ninja", "price": 3_000_000, "stat": "time", "val": 0.05},
    "non_sinh_nhat": {"slot": "hat", "name": "Nón Sinh Nhật", "price": 1_500_000, "stat": "treasure", "val": 0.03},
    "mu_hai_tac": {"slot": "hat", "name": "Mũ Hải Tặc", "price": 4_500_000, "stat": "gold", "val": 0.09},
    "canh_doi": {"slot": "back", "name": "Cánh Dơi", "price": 7_000_000, "stat": "gold", "val": 0.11},
    "ao_phap_su": {"slot": "back", "name": "Áo Choàng Pháp Sư", "price": 5_500_000, "stat": "xp", "val": 0.14},
    "canh_ong": {"slot": "back", "name": "Cánh Ong", "price": 4_500_000, "stat": "time", "val": 0.06},
    "hoa_dao": {"slot": "aura", "name": "Hoa Đào Rơi", "price": 3_500_000, "stat": "xp", "val": 0.09},
    "bong_bong": {"slot": "aura", "name": "Bong Bóng", "price": 4_500_000, "stat": "time", "val": 0.07},
    "lua_do": {"slot": "aura", "name": "Lửa Đỏ", "price": 8_000_000, "stat": "gold", "val": 0.13},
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


# Điểm gắn phụ kiện (toạ độ sprite 32x32): hat = đỉnh đầu, eyes = (giữa, hàng mắt, nửa khoảng cách; 0 = nhìn nghiêng),
# back = (giữa lưng x, y, nửa sải cánh, nhìn nghiêng? → đồ lưng vẽ ĐÈ lên thân), halo = tâm vòng sáng (mặc định = hat), center = tâm thân (hào quang vẽ quanh đây)
ANCHORS = {
    "cat": {"hat": (16, 5), "eyes": (16, 13, 4), "back": (16, 23, 12, False), "center": (16, 18)},
    "dog": {"hat": (16, 5), "eyes": (16, 11, 5), "back": (16, 23, 12, False), "center": (16, 18)},
    "bird": {"hat": (16, 8), "eyes": (16, 14, 5), "back": (16, 18, 13, False), "center": (16, 19)},
    "bunny": {"hat": (16, 8), "halo": (16, 4), "eyes": (16, 14, 5), "back": (16, 21, 12, False), "center": (16, 18)},
    "turtle": {"hat": (26, 12), "eyes": (27, 16, 0), "back": (15, 15, 10, True), "center": (15, 18)},
    "dragon": {"hat": (20, 4), "eyes": (21, 9, 0), "back": (13, 20, 11, True), "center": (16, 16)},
}


def shiny_pal(pal):
    """Bảng màu Shiny: pha ánh kim vàng rồi sáng thêm."""
    def f(c):
        return tuple(min(255, int(v * 1.05)) for v in mix(c, (255, 225, 140), 0.25))
    return {k: f(v) for k, v in pal.items()}


def acc_key(acc):
    return tuple((acc or {}).get(s) for s in ("hat", "back", "aura"))


# --- phụ kiện: mỗi hàm vẽ bằng toạ độ sprite (đã bọc _Shift) theo ANCHORS[kind] ---
def _hat_crown(d, A):
    x, y = A["hat"]
    d.polygon([(x - 4, y), (x - 4, y - 5), (x - 2, y - 3), (x, y - 6), (x + 2, y - 3), (x + 4, y - 5), (x + 4, y)], fill=(255, 208, 64))
    d.rectangle([x - 4, y - 1, x + 4, y], fill=(222, 160, 30))
    d.point((x, y - 1), fill=(230, 50, 70))


def _hat_witch(d, A):
    x, y = A["hat"]
    d.polygon([(x - 3, y - 1), (x + 1, y - 9), (x + 3, y - 1)], fill=(86, 46, 140))
    d.rectangle([x - 6, y - 1, x + 6, y], fill=(60, 30, 100))
    d.line([(x - 3, y - 2), (x + 3, y - 2)], fill=(255, 200, 70))


def _hat_shades(d, A):
    x, y, h = A["eyes"]
    for lx in ((x - h, x + h) if h else (x,)):
        d.rectangle([lx - 2, y - 1, lx + 1, y + 1], fill=(14, 12, 20))
        d.point((lx - 2, y - 1), fill=(200, 210, 255))
    if h:
        d.line([(x - h + 2, y), (x + h - 2, y)], fill=(14, 12, 20))


def _hat_bow(d, A):
    x, y = A["hat"]
    x = min(x + 5, 29)
    d.polygon([(x - 4, y - 3), (x - 4, y + 1), (x, y - 1)], fill=(255, 120, 170))
    d.polygon([(x + 4, y - 3), (x + 4, y + 1), (x, y - 1)], fill=(255, 120, 170))
    d.rectangle([x - 1, y - 2, x + 1, y], fill=(235, 60, 120))


def _hat_horns(d, A):
    x, y = A["hat"]
    for hx in (x - 5, x + 5):
        d.polygon([(hx - 1, y + 1), (hx + 1, y + 1), (hx, y - 4)], fill=(210, 40, 50))


def _hat_cowboy(d, A):
    x, y = A["hat"]
    d.rectangle([x - 3, y - 5, x + 3, y - 1], fill=(150, 98, 52))
    d.rectangle([x - 7, y - 1, x + 7, y], fill=(120, 76, 40))
    d.line([(x - 3, y - 2), (x + 3, y - 2)], fill=(230, 190, 90))


def _hat_chef(d, A):
    x, y = A["hat"]
    d.ellipse([x - 5, y - 6, x + 5, y - 2], fill=(250, 250, 250))
    d.rectangle([x - 4, y - 3, x + 4, y], fill=(236, 236, 242))
    d.line([(x - 4, y - 1), (x + 4, y - 1)], fill=(190, 196, 214))


def _hat_wool(d, A):
    x, y = A["hat"]
    d.polygon([(x - 5, y), (x - 4, y - 4), (x, y - 5), (x + 4, y - 4), (x + 5, y)], fill=(70, 140, 220))
    d.rectangle([x - 5, y - 2, x + 5, y], fill=(240, 240, 250))
    d.rectangle([x - 1, y - 6, x + 1, y - 4], fill=(255, 120, 130))


def _hat_flowers(d, A):
    x, y = A["hat"]
    d.line([(x - 6, y), (x + 6, y)], fill=(70, 160, 80))
    for dx, c in ((-5, (255, 120, 170)), (-2, (255, 255, 255)), (1, (255, 120, 170)), (4, (255, 200, 90))):
        d.rectangle([x + dx, y - 2, x + dx + 2, y], fill=c)
        d.point((x + dx + 1, y - 1), fill=(255, 226, 90))


def _hat_ninja(d, A):
    x, y = A["hat"]
    d.rectangle([x - 6, y, x + 6, y + 1], fill=(40, 60, 150))
    d.rectangle([x - 2, y, x + 2, y + 1], fill=(200, 206, 218))
    d.polygon([(x + 6, y), (x + 11, y - 3), (x + 10, y + 1)], fill=(40, 60, 150))
    d.polygon([(x + 6, y + 1), (x + 11, y + 4), (x + 9, y)], fill=(40, 60, 150))


def _hat_party(d, A):
    x, y = A["hat"]
    d.polygon([(x - 3, y), (x, y - 6), (x + 3, y)], fill=(255, 120, 200))
    d.line([(x - 2, y - 2), (x + 2, y - 2)], fill=(255, 230, 90))
    d.point((x, y - 6), fill=(255, 230, 90))


def _hat_pirate(d, A):
    x, y = A["hat"]
    d.polygon([(x - 7, y), (x - 4, y - 5), (x + 4, y - 5), (x + 7, y)], fill=(34, 30, 44))
    d.line([(x - 6, y - 1), (x + 6, y - 1)], fill=(230, 190, 70))
    d.point((x, y - 3), fill=(255, 255, 255))
    d.point((x - 1, y - 2), fill=(255, 255, 255))
    d.point((x + 1, y - 2), fill=(255, 255, 255))


def _wings(fill, rib):
    def draw(d, A):
        x, y, sp, side = A["back"]
        for g in ((-1,) if side else (-1, 1)):
            d.polygon([(x + g * 3, y), (x + g * sp, y - 9), (x + g * (sp + 2), y - 2), (x + g * (sp - 1), y + 3), (x + g * 3, y + 4)], fill=fill)
            d.line([(x + g * 4, y + 1), (x + g * sp, y - 5)], fill=rib, width=1)
    return draw


def _cape(fill, trim):
    def draw(d, A):
        x, y, sp, side = A["back"]
        if side:   # nhìn nghiêng: dải áo buông sau lưng
            d.polygon([(x - 1, y - 4), (x + 4, y - 4), (x - 1, y + 9), (x - 8, y + 9)], fill=fill)
            d.rectangle([x - 1, y - 5, x + 4, y - 3], fill=trim)
            return
        d.polygon([(x - 7, y - 4), (x + 7, y - 4), (x + sp + 3, y + 9), (x - sp - 3, y + 9)], fill=fill)
        d.rectangle([x - 6, y - 5, x + 6, y - 3], fill=trim)
    return draw


def _back_scarf(d, A):   # hai dải khăn bay ra hai bên (nhìn nghiêng: một dải sau lưng)
    x, y, sp, side = A["back"]
    for g in ((-1,) if side else (-1, 1)):
        d.polygon([(x + g * 3, y - 4), (x + g * (sp + 3), y - 1), (x + g * (sp + 3), y + 4), (x + g * 3, y)], fill=(214, 70, 70))
        d.line([(x + g * 4, y - 2), (x + g * (sp + 2), y + 1)], fill=(255, 214, 190))


def _back_pack(d, A):
    x, y, sp, side = A["back"]
    bx = x - sp - 2 if side else x + sp - 4
    d.rectangle([bx, y - 3, bx + 5, y + 6], fill=(70, 130, 200))
    d.rectangle([bx, y - 3, bx + 5, y - 1], fill=(244, 190, 70))


def _aura_halo(d, A):
    x, y = A.get("halo", A["hat"])
    d.ellipse([x - 6, y - 6, x + 6, y - 2], outline=(255, 238, 150), width=2)


def _flames(c0, c1):
    def draw(d, A):
        x, y = A["center"]
        for g in (-1, 1):
            for k, (dx, h) in enumerate(((14, 12), (16, 7))):
                fx = x + g * dx
                d.polygon([(fx - 2, y + 12), (fx, y + 9 - h), (fx + 2, y + 12)], fill=c0 if k == 0 else c1)
    return draw


def _aura_stars(d, A):
    x, y = A["center"]
    for dx, dy in ((13, -4), (-13, 4), (5, -15), (-7, 14)):
        d.line([(x + dx, y + dy), (x + dx - 5, y + dy + 3)], fill=(255, 220, 120), width=1)
        d.rectangle([x + dx, y + dy, x + dx + 1, y + dy + 1], fill=(255, 255, 255))


def _aura_dust(d, A):
    x, y = A["center"]
    rng = random.Random(11)
    for _ in range(22):
        a, r = rng.uniform(0, 6.28), rng.uniform(11, 16)
        d.point((int(x + r * math.cos(a)), int(y + r * math.sin(a))), fill=rng.choice(((255, 255, 255), (170, 200, 255), (255, 230, 150))))


def _aura_petals(d, A):
    x, y = A["center"]
    rng = random.Random(5)
    for _ in range(18):
        a, r = rng.uniform(0, 6.28), rng.uniform(12, 17)
        px, py = int(x + r * math.cos(a)), int(y + r * math.sin(a))
        d.rectangle([px, py, px + 1, py + 1], fill=rng.choice(((255, 170, 200), (255, 208, 224))))


def _aura_bubbles(d, A):
    x, y = A["center"]
    for dx, dy, r in ((13, -7, 3), (-15, 2, 2), (5, -15, 2), (-9, 12, 3), (14, 9, 2)):
        d.ellipse([x + dx - r, y + dy - r, x + dx + r, y + dy + r], outline=(170, 225, 255))
        d.point((x + dx - 1, y + dy - 1), fill=(255, 255, 255))


def _aura_hearts(d, A):
    x, y = A["center"]
    for dx, dy in ((13, -8), (-16, 3), (6, -15), (-9, 11)):
        hx, hy, c = x + dx, y + dy, (255, 90, 130)
        d.rectangle([hx, hy, hx + 1, hy + 1], fill=c)
        d.rectangle([hx + 3, hy, hx + 4, hy + 1], fill=c)
        d.rectangle([hx, hy + 1, hx + 4, hy + 2], fill=c)
        d.rectangle([hx + 1, hy + 3, hx + 3, hy + 3], fill=c)
        d.point((hx + 2, hy + 4), fill=c)


def _aura_snow(d, A):
    x, y = A["center"]
    for dx, dy in ((13, -6), (-14, 2), (4, -15), (-8, 13), (12, 10), (-3, -12)):
        d.line([(x + dx - 1, y + dy), (x + dx + 1, y + dy)], fill=(235, 245, 255))
        d.line([(x + dx, y + dy - 1), (x + dx, y + dy + 1)], fill=(235, 245, 255))


def _aura_bolt(d, A):
    x, y = A["center"]
    for g in (-1, 1):
        bx = x + g * 14
        d.polygon([(bx + 2, y - 10), (bx - 3, y + 1), (bx, y + 1), (bx - 2, y + 10), (bx + 3, y - 2), (bx, y - 2)], fill=(255, 226, 70))


_HAT = {"vuong_mien": _hat_crown, "phu_thuy": _hat_witch, "kinh_ram": _hat_shades, "no_hong": _hat_bow, "sung_quy": _hat_horns,
        "cao_boi": _hat_cowboy, "dau_bep": _hat_chef, "mu_len": _hat_wool,
        "vong_hoa": _hat_flowers, "bang_do_ninja": _hat_ninja, "non_sinh_nhat": _hat_party, "mu_hai_tac": _hat_pirate}
_BACK = {"canh_tt": _wings((245, 245, 255), (196, 208, 236)), "canh_rong": _wings((52, 40, 70), (150, 70, 170)),
         "ao_choang": _cape((176, 28, 52), (246, 240, 226)), "balo_mini": _back_pack,
         "canh_buom": _wings((255, 170, 215), (210, 90, 160)), "canh_co_khi": _wings((150, 160, 178), (60, 70, 90)),
         "khan_choang": _back_scarf,
         "canh_doi": _wings((150, 40, 70), (235, 120, 150)), "canh_ong": _wings((255, 236, 120), (220, 170, 40)),
         "ao_phap_su": _cape((52, 70, 170), (255, 214, 90))}
_AURA = {"vong_sang": _aura_halo, "lua_xanh": _flames((70, 190, 255), (170, 235, 255)), "sao_bang": _aura_stars, "bui_sao": _aura_dust,
         "vong_tim": _aura_hearts, "tuyet_roi": _aura_snow, "tia_set": _aura_bolt,
         "hoa_dao": _aura_petals, "bong_bong": _aura_bubbles, "lua_do": _flames((255, 90, 50), (255, 200, 90))}


def _outlined(layer):
    out = Image.new("RGBA", layer.size, (0, 0, 0, 0))
    edge = layer.getchannel("A").filter(ImageFilter.MaxFilter(3))
    out.paste(Image.new("RGBA", layer.size, INK + (255,)), (0, 0), edge)
    out.alpha_composite(layer)
    return out


def pet_sprite(spec, shiny=False, acc=None):
    """Trả ảnh RGBA 32x32 của một loài (có viền). shiny đổi bảng màu; acc = {hat, back, aura}."""
    acc = acc or {}
    kind, x = spec["kind"], spec["x"]
    pal = shiny_pal(spec["pal"]) if shiny else spec["pal"]
    A = ANCHORS[kind]
    size = (S + 4, S + 4)

    def layer(fn):
        im = Image.new("RGBA", size, (0, 0, 0, 0))
        fn(_Shift(ImageDraw.Draw(im), 2, 2), A)
        return im

    body = Image.new("RGBA", size, (0, 0, 0, 0))
    if acc.get("aura") in _AURA:          # hào quang và lưng nằm phía sau thân
        body.alpha_composite(layer(_AURA[acc["aura"]]))
    side = A["back"][3]                   # thú nhìn nghiêng (rùa, rồng): đồ lưng vẽ đè lên thân vì phía sau bị che
    if acc.get("back") in _BACK and not side:
        body.alpha_composite(_outlined(layer(_BACK[acc["back"]])))
    draw, eyes = KINDS[kind]
    off = Image.new("RGBA", size, (0, 0, 0, 0))   # vẽ lệch 2px để cánh/đuôi tràn mép không bị cắt
    draw(_Shift(ImageDraw.Draw(off), 2, 2), pal, x)
    if "cosmic" in x:  # rắc sao vũ trụ lên thân
        rng = random.Random(7)
        for _ in range(9):
            px, py = rng.randint(9, 26), rng.randint(14, 30)
            if off.getpixel((px, py))[3]:
                off.putpixel((px, py), (255, 255, 255, 255))
    edge = off.getchannel("A").filter(ImageFilter.MaxFilter(3))
    body.paste(Image.new("RGBA", size, INK + (255,)), (0, 0), edge)
    body.alpha_composite(off)
    if acc.get("back") in _BACK and side:
        body.alpha_composite(_outlined(layer(_BACK[acc["back"]])))
    eyes(_Shift(ImageDraw.Draw(body), 2, 2), pal, x)
    if acc.get("hat") in _HAT:            # mũ/kính nằm trên cùng, sau mắt
        body.alpha_composite(_outlined(layer(_HAT[acc["hat"]])))
    if shiny:                              # lấp lánh ở góc (chỉ vẽ lên ô trống)
        for sx, sy in ((4, 5), (31, 3), (3, 28)):
            for dx, dy in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)):
                if body.getpixel((sx + dx, sy + dy))[3] == 0:
                    body.putpixel((sx + dx, sy + dy), (255, 255, 255, 255) if dx == dy == 0 else (255, 244, 190, 255))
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
CACHE_MAX = 400   # giới hạn số sprite giữ trong bộ nhớ (mỗi tổ hợp loài/shiny/phụ kiện/kích thước là một ảnh)


def sprite_scaled(code, px, shiny=False, acc=None):
    """Sprite của loài `code` phóng to lên px x px (NEAREST, giữ pixel art)."""
    key = (code, px, bool(shiny), acc_key(acc))
    if key not in _CACHE:
        if len(_CACHE) >= CACHE_MAX:
            _CACHE.clear()
        _CACHE[key] = pet_sprite(SPECIES[code], shiny, dict(zip(("hat", "back", "aura"), key[3]))).resize((px, px), Image.NEAREST)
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


def draw_egg(d, cx, cy, h, color, progress=1.0, egg=None):
    """Quả trứng đứng. progress < 1 → sẫm màu; progress >= 1 → nứt phát sáng.
    egg = mã trứng: kim_cuong (mặt cắt), tinh_van (sao vũ trụ), bi_an (dấu ?); loại khác giữ hoa văn chấm cũ."""
    w = int(h * 0.74)
    col = mix((60, 66, 84), color, 0.35 + 0.65 * progress)
    d.ellipse([cx - w // 2 - 2, cy - h // 2 - 2, cx + w // 2 + 2, cy + h // 2 + 2], fill=INK)
    d.ellipse([cx - w // 2, cy - h // 2, cx + w // 2, cy + h // 2], fill=col)
    spot = mix(col, (255, 255, 255), 0.35)
    for (ox, oy, r) in ((-0.18, -0.12, 0.09), (0.15, 0.05, 0.07), (-0.05, 0.22, 0.06)):
        rr = int(h * r)
        d.ellipse([cx + int(h * ox) - rr, cy + int(h * oy) - rr, cx + int(h * ox) + rr, cy + int(h * oy) + rr], fill=spot)
    d.arc([cx - w // 2 + 4, cy - h // 2 + 4, cx, cy], 200, 280, fill=(255, 255, 255), width=2)
    if egg == "kim_cuong":
        lit = mix(col, (255, 255, 255), 0.7)
        for fx in (-0.5, 0.0, 0.5):
            d.line([(cx, cy - h // 2 + 4), (cx + int(w * fx), cy + h // 10)], fill=lit, width=1)
        d.line([(cx - w // 2 + 3, cy - h // 8), (cx + w // 2 - 3, cy - h // 8)], fill=lit, width=1)
        sx, sy = cx + w // 4, cy - h // 4
        d.line([(sx - 4, sy), (sx + 4, sy)], fill=(255, 255, 255), width=1)
        d.line([(sx, sy - 4), (sx, sy + 4)], fill=(255, 255, 255), width=1)
    elif egg == "tinh_van":
        d.line([(cx - w // 2 + 5, cy + h // 6), (cx + w // 2 - 5, cy - h // 6)], fill=mix(col, (20, 10, 50), 0.5), width=2)
        rng = random.Random(5)
        for _ in range(16):
            dx, dy = rng.uniform(-0.45, 0.45) * w, rng.uniform(-0.45, 0.45) * h
            if (dx / (w / 2)) ** 2 + (dy / (h / 2)) ** 2 < 0.75:
                d.point((cx + int(dx), cy + int(dy)), fill=(255, 255, 255))
                if rng.random() < 0.35:
                    d.point((cx + int(dx) + 1, cy + int(dy)), fill=(190, 200, 255))
    elif egg == "bi_an":
        f = get_font(max(10, h // 2))
        d.text((cx + 1, cy + h // 12 + 1), "?", font=f, fill=INK, anchor="mm")
        d.text((cx, cy + h // 12), "?", font=f, fill=(255, 255, 255), anchor="mm")
    if progress >= 1.0:
        k = h // 8
        crack = [(cx - k * 2, cy), (cx - k, cy - k), (cx, cy + 2), (cx + k, cy - k), (cx + k * 2, cy)]
        d.line(crack, fill=INK, width=2)
        d.line(crack, fill=(255, 240, 150), width=1)


# ==========================================
# ẢNH 1: THẺ THÚ MỚI NỞ
# ==========================================
MAX_STAR = 5


def _star5(d, cx, cy, r, fill, outline=None):
    pts = [(cx + (r if i % 2 == 0 else r * 0.45) * math.cos(-math.pi / 2 + i * math.pi / 5),
            cy + (r if i % 2 == 0 else r * 0.45) * math.sin(-math.pi / 2 + i * math.pi / 5)) for i in range(10)]
    d.polygon(pts, fill=fill, outline=outline)


SHINY_GOLD = (255, 215, 90)
AWAKEN_COLORS = ((None), (205, 127, 50), (200, 212, 228), (120, 235, 255))   # đồng • bạc • xanh sáng


def frame_style(shiny, awk, rcol):
    """Khung ô thú ở chuồng → (màu viền, độ dày, màu dải trên, có hào quang ngoài?).
    Viền: Shiny = vàng; ngược lại theo mức thức tỉnh. Dải trên: theo mức thức tỉnh, chưa thức tỉnh thì theo độ hiếm."""
    strip = AWAKEN_COLORS[awk] or rcol
    if shiny:
        return SHINY_GOLD, 3, strip, awk == 3
    if awk:
        return AWAKEN_COLORS[awk], 3, strip, awk == 3
    return mix(BG_BOT, rcol, 0.6), 2, strip, False


def pet_card(code, lv=1, title="Trứng đã nở!", shiny=False, star=1, acc=None, lines=None, xp=None):
    """Thẻ thú. shiny/star/acc hiển thị bản đặc biệt; lines = tối đa 3 dòng chữ phụ (chỉ số...).
    xp=(hiện có, cần) → hiện danh hiệu + thanh XP (cần = 0: đã max cấp) và thẻ cao hơn."""
    if not HAS_PIL:
        return None
    spec = SPECIES[code]
    rname, rcol, mult = RARITY[spec["r"]]
    W, H = 560, 350 if xp else 330
    tier = RARITY_ORDER.index(spec["r"])
    img = gradient(W, H, mix(BG_TOP, rcol, 0.22), mix(BG_BOT, rcol, 0.08)).convert("RGBA")
    if tier >= 2:
        _rays(img, 150, 170, rcol, n=14, length=420, alpha=22 + tier * 10)
    if shiny:
        _rays(img, 150, 170, SHINY_GOLD, n=10, length=380, alpha=34)
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 6], fill=rcol)
    # bục đứng
    d.ellipse([40, 262, 262, 300], fill=mix(BG_BOT, rcol, 0.3))
    sp = sprite_scaled(code, 220, shiny, acc)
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
    if xp:
        awk, (cur, need) = awaken_tier(lv), xp
        d.text((300, 232), T(lv_title(lv) + (f" • Thức tỉnh {awk}" if awk else "")), font=get_font(14),
               fill=AWAKEN_COLORS[awk] or (150, 165, 188))
        bar(d, 300, 254, 220, 10, 1.0 if not need else cur / need, (110, 190, 255))
        d.text((300, 270), T(f"XP {cur:,}/{need:,}" if need else "Cấp tối đa"), font=get_font(12, False), fill=(170, 184, 206))
    else:
        d.text((300, 232), T("Cho ăn để lên cấp, rồi đi thám hiểm."), font=get_font(13, False), fill=(150, 165, 188))
    if shiny:
        px = 300 + int(text_w(d, T(rname), get_font(16))) + 44
        rounded(d, [px, 106, px + 92, 138], r=16, fill=mix(BG_BOT, SHINY_GOLD, 0.45), outline=SHINY_GOLD, width=2)
        d.text((px + 46, 122), "SHINY", font=get_font(15), fill=(255, 244, 190), anchor="mm")
    if star > 1:
        for i in range(MAX_STAR):
            _star5(d, 410 + i * 26, 182, 10, SHINY_GOLD if i < star else (58, 66, 88), outline=INK)
    for i, ln in enumerate((lines or [])[:3]):
        d.text((300, (288 if xp else 262) + i * 20), T(ln), font=get_font(14), fill=(120, 230, 150))
    return img


# ==========================================
# ẢNH 2: CHUỒNG THÚ CƯNG (danh sách thú + trứng đang ấp)
# ==========================================
def pet_roster(pets, eggs, slots, money):
    """pets: list[(code, lv, xp_ratio, status, ready_bool, pet_id[, (shiny, star, acc)])]; eggs: list[(egg_code, progress0..1, ready_bool)]."""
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
    for i, (code, lv, xr, status, ready, pid, *rest) in enumerate(pets):
        shiny, star, acc = rest[0] if rest else (False, 1, None)
        spec = SPECIES[code]
        rname, rcol, _ = RARITY[spec["r"]]
        x0 = 14 + (i % cols) * cw
        y0 = 90 + (i // cols) * ch
        edge, ew, strip, glow = frame_style(shiny, awaken_tier(lv), rcol)
        rounded(d, [x0 + 4, y0 + 4, x0 + cw - 4, y0 + ch - 4], r=14, fill=mix(BG_BOT, rcol, 0.16), outline=edge, width=ew)
        if glow:
            rounded(d, [x0 + 1, y0 + 1, x0 + cw - 1, y0 + ch - 1], r=16, outline=mix(BG_BOT, AWAKEN_COLORS[3], 0.45), width=1)
        d.rectangle([x0 + 18, y0 + 4, x0 + cw - 18, y0 + 7], fill=strip)
        img.alpha_composite(sprite_scaled(code, 96, shiny, acc), (x0 + (cw - 96) // 2, y0 + 14))
        d = ImageDraw.Draw(img)
        for k in range(star if star > 1 else 0):
            _star5(d, x0 + cw // 2 + 14 - (star - 1) * 5 + k * 10, y0 + 140, 4, SHINY_GOLD, outline=INK)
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
        draw_egg(d, cx, ey + 50, 52, EGGS[ecode]["color"], 1.0 if ready else prog * 0.9, ecode)
        d.text((cx + 34, ey + 50), T("Sẵn sàng" if ready else f"{int(prog * 100)}%"), font=get_font(13),
               fill=(120, 230, 150) if ready else (170, 184, 206), anchor="lm")
    return img.convert("RGB")


# ==========================================
# ẢNH 3: KẾT QUẢ THÁM HIỂM
# ==========================================
def expedition_result(dest_name, rows, total):
    """rows: list[(code, lv, vàng, kết_quả 'ok'|'fail'|'treasure'[, (shiny, star, acc)])]."""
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
    for i, (code, lv, gold, res, *rest) in enumerate(rows):
        shiny, star, acc = rest[0] if rest else (False, 1, None)
        y = 140 + i * 64
        spec = SPECIES[code]
        rname, rcol, _ = RARITY[spec["r"]]
        rounded(d, [20, y, W - 20, y + 56], r=12, fill=mix(BG_BOT, rcol, 0.14), outline=mix(BG_BOT, rcol, 0.5), width=1)
        img.alpha_composite(sprite_scaled(code, 48, shiny, acc), (28, y + 4))
        d = ImageDraw.Draw(img)
        d.text((92, y + 18), T(spec["name"], 22), font=get_font(17), fill=(255, 255, 255), anchor="lm")
        tag = (" • Shiny" if shiny else "") + (f" • {star} sao" if star > 1 else "")
        d.text((92, y + 40), T(f"Cấp {lv} • {rname}{tag}"), font=get_font(12, False), fill=SHINY_GOLD if shiny else rcol, anchor="lm")
        label, col = tags[res]
        d.text((420, y + 28), T(label), font=get_font(14), fill=col, anchor="lm")
        d.text((W - 36, y + 28), f"+{gold:,}", font=get_font(18), fill=(253, 227, 120), anchor="rm")
    return img.convert("RGB")


# ==========================================
# ẢNH 4: BỘ SƯU TẬP (ZOO)
# ==========================================
def accessory_shop_image(items, page=1, pages=1):
    """items: [(mã, tên, dòng 1, dòng 2)] — mỗi món vẽ trên một chú mèo mặc thử."""
    if not HAS_PIL:
        return None
    cols, cw, ch = 3, 230, 200
    W, H = cols * cw + 28, 90 + math.ceil(len(items) / cols) * ch + 14
    img = gradient(W, H, BG_TOP, BG_BOT).convert("RGBA")
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 6], fill=AMBER)
    shadow_text(d, (22, 18), T("Shop phụ kiện"), get_font(28), (255, 255, 255))
    d.text((24, 58), T(f"Trang {page}/{pages}"), font=get_font(15, False), fill=(170, 184, 206))
    for i, (code, name, l1, l2) in enumerate(items):
        x0, y0 = 14 + (i % cols) * cw, 90 + (i // cols) * ch
        rounded(d, [x0 + 4, y0 + 4, x0 + cw - 4, y0 + ch - 4], r=14, fill=mix(BG_BOT, AMBER, 0.08), outline=mix(BG_BOT, AMBER, 0.4), width=2)
        img.alpha_composite(sprite_scaled("meo_muop", 96, acc={ACCESSORIES[code]["slot"]: code}), (x0 + (cw - 96) // 2, y0 + 12))
        d = ImageDraw.Draw(img)
        d.text((x0 + cw // 2, y0 + 124), T(name, 22), font=get_font(15), fill=(255, 255, 255), anchor="mm")
        d.text((x0 + cw // 2, y0 + 147), T(l1, 30), font=get_font(12, False), fill=(170, 184, 206), anchor="mm")
        d.text((x0 + cw // 2, y0 + 170), T(l2, 22), font=get_font(14), fill=AMBER, anchor="mm")
    return img.convert("RGB")


def zoo_image(owned):
    """owned: tập mã loài đã từng sở hữu. Loài chưa có hiện bóng xám."""
    if not HAS_PIL:
        return None
    codes = sorted(SPECIES, key=lambda c: (RARITY_ORDER.index(SPECIES[c]["r"]), c))
    cols, cw, ch = 5, 150, 150
    rows = math.ceil(len(codes) / cols)
    W, H = cols * cw + 28, 120 + rows * ch + 14
    img = gradient(W, H, BG_TOP, BG_BOT).convert("RGBA")
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 6], fill=AMBER)
    have = sum(1 for c in codes if c in owned)
    shadow_text(d, (22, 18), T("Bộ sưu tập thú cưng"), get_font(28), (255, 255, 255))
    d.text((24, 58), T(f"Đã sưu tầm {have}/{len(codes)} loài"), font=get_font(15, False), fill=(170, 184, 206))
    for i, r in enumerate(RARITY_ORDER):
        tot = sum(1 for c in codes if SPECIES[c]["r"] == r)
        got = sum(1 for c in codes if SPECIES[c]["r"] == r and c in owned)
        rname, rcol, _ = RARITY[r]
        x = 24 + i * 150
        rounded(d, [x, 84, x + 136, 108], r=12, fill=mix(BG_BOT, rcol, 0.35), outline=rcol, width=2 if got == tot else 1)
        d.text((x + 68, 96), T(f"{rname} {got}/{tot}"), font=get_font(13), fill=(255, 255, 255), anchor="mm")
    for i, code in enumerate(codes):
        spec = SPECIES[code]
        rname, rcol, _ = RARITY[spec["r"]]
        x0, y0 = 14 + (i % cols) * cw, 120 + (i // cols) * ch
        got = code in owned
        rounded(d, [x0 + 4, y0 + 4, x0 + cw - 4, y0 + ch - 4], r=14, fill=mix(BG_BOT, rcol, 0.16 if got else 0.04),
                outline=mix(BG_BOT, rcol, 0.6 if got else 0.2), width=2)
        sp = sprite_scaled(code, 96)
        if not got:  # bóng xám: giữ hình, bỏ màu
            sil = Image.new("RGBA", sp.size, (34, 40, 54, 255))
            sil.putalpha(sp.getchannel("A"))
            sp = sil
        img.alpha_composite(sp, (x0 + (cw - 96) // 2, y0 + 14))
        d = ImageDraw.Draw(img)
        label = T(spec["name"], 18) if got else "???"
        d.text((x0 + cw // 2, y0 + 122), label, font=fit_font(d, label, 15, cw - 16),
               fill=(255, 255, 255) if got else (92, 104, 128), anchor="mm")
        d.text((x0 + cw // 2, y0 + 140), T(rname), font=get_font(12, False), fill=rcol if got else (80, 92, 116), anchor="mm")
    return img.convert("RGB")
