"""
pet_images.py — Dữ liệu loài thú + vẽ ảnh cho game Nuôi Thú Cưng (Pillow).

• Mỗi thú được vẽ procedural ở khung 32x32 rồi phóng to bằng NEAREST (cùng kiểu pixel art với Đào Vàng).
• Đổi/thêm loài: sửa SPECIES (kind = cat | dog | bird | bunny | turtle | dragon).
• Thiếu Pillow → các hàm trả None, game tự dùng embed chữ.
"""
import colorsys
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
    "X": ("Giới Hạn", (64, 224, 208), 6.0),        # Limited: chỉ rơi từ thám hiểm đúng vùng + thời tiết, KHÔNG nằm trong odds trứng
    "Z": ("Giới Hạn VIP", (255, 64, 96), 12.0),    # Limited siêu VIP: chỉ nguyệt thực / cầu vồng
}
RARITY_ORDER = ["C", "R", "E", "L", "M", "X", "Z"]


def short(n):
    """Rút gọn số tiền lớn: 1_234_567 → '1.23m', 5_000_000_000 → '5tỷ'; dưới 10 nghìn giữ nguyên. Cùng đuôi k/m/tỷ với parse_gold nên gõ lại vào !banthu được."""
    n = int(n)
    s, n = ("-" if n < 0 else ""), abs(n)
    for lo, div, suf in ((10**9, 10**9, "tỷ"), (10**6, 10**6, "m"), (10**4, 10**3, "k")):   # (từ mức, số chia, đuôi)
        if n >= lo:
            return f"{s}{n / div:.2f}".rstrip("0").rstrip(".") + suf
    return f"{s}{n:,}"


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
    # --- Đợt 2: 50 loài (16 C • 14 R • 11 E • 6 L • 3 M) ---
    "cho_vang": {"name": "Chó Vàng", "kind": "dog", "r": "C", "x": (),
               "pal": _p((222, 176, 84), (168, 122, 48), (252, 232, 176), (60, 40, 30))},
    "cho_den": {"name": "Chó Đen", "kind": "dog", "r": "C", "x": (),
              "pal": _p((54, 54, 62), (30, 30, 38), (116, 116, 130), (220, 90, 90))},
    "cho_dom": {"name": "Chó Đốm", "kind": "dog", "r": "C", "x": (),
              "pal": _p((232, 224, 208), (130, 100, 70), (255, 252, 240), (70, 50, 40))},
    "meo_tam_the": {"name": "Mèo Tam Thể", "kind": "cat", "r": "C", "x": ("stripes",),
                  "pal": _p((240, 240, 236), (120, 84, 60), (255, 255, 255), (240, 150, 70))},
    "meo_xam": {"name": "Mèo Xám", "kind": "cat", "r": "C", "x": (),
              "pal": _p((150, 156, 168), (104, 110, 124), (214, 218, 228), (240, 150, 160))},
    "meo_cam": {"name": "Mèo Cam", "kind": "cat", "r": "C", "x": ("stripes",),
              "pal": _p((244, 160, 60), (196, 112, 30), (255, 226, 176), (250, 140, 150))},
    "ga_trong": {"name": "Gà Trống", "kind": "bird", "r": "C", "x": ("tuft",),
               "pal": _p((200, 70, 50), (150, 40, 30), (250, 200, 120), (250, 200, 50))},
    "vit_con": {"name": "Vịt Con", "kind": "bird", "r": "C", "x": (),
              "pal": _p((252, 226, 90), (224, 184, 50), (255, 244, 170), (250, 140, 40))},
    "se_nau": {"name": "Sẻ Nâu", "kind": "bird", "r": "C", "x": (),
             "pal": _p((160, 120, 80), (112, 80, 50), (230, 210, 180), (240, 180, 70))},
    "bo_cau_trang": {"name": "Bồ Câu Trắng", "kind": "bird", "r": "C", "x": (),
                   "pal": _p((244, 246, 250), (190, 196, 214), (255, 255, 255), (240, 150, 160))},
    "tho_xam": {"name": "Thỏ Xám", "kind": "bunny", "r": "C", "x": (),
              "pal": _p((160, 164, 176), (116, 120, 136), (226, 228, 238), (250, 170, 190))},
    "tho_den": {"name": "Thỏ Đen", "kind": "bunny", "r": "C", "x": (),
              "pal": _p((60, 56, 70), (34, 30, 44), (120, 116, 136), (250, 150, 170))},
    "tho_ca_rot": {"name": "Thỏ Cà Rốt", "kind": "bunny", "r": "C", "x": (),
                 "pal": _p((244, 170, 90), (200, 120, 50), (255, 232, 196), (110, 190, 80))},
    "rua_xanh": {"name": "Rùa Xanh Lá", "kind": "turtle", "r": "C", "x": (),
               "pal": _p((92, 170, 96), (56, 120, 64), (190, 226, 170), (230, 206, 110))},
    "rua_vang": {"name": "Rùa Vàng", "kind": "turtle", "r": "C", "x": (),
               "pal": _p((226, 190, 80), (176, 136, 40), (250, 236, 170), (120, 150, 70))},
    "rua_cat": {"name": "Rùa Cát", "kind": "turtle", "r": "C", "x": (),
              "pal": _p((214, 184, 130), (160, 130, 84), (240, 226, 190), (110, 140, 70))},
    "cao_do": {"name": "Cáo Đỏ Rừng", "kind": "cat", "r": "R", "x": ("fox",),
             "pal": _p((222, 92, 48), (166, 56, 28), (255, 232, 206), (50, 30, 26))},
    "cao_bac": {"name": "Cáo Bạc", "kind": "cat", "r": "R", "x": ("fox",),
              "pal": _p((190, 198, 210), (130, 140, 160), (240, 244, 252), (90, 110, 150))},
    "meo_lam_ngoc": {"name": "Mèo Lam Ngọc", "kind": "cat", "r": "R", "x": (),
                   "pal": _p((96, 160, 210), (60, 110, 160), (200, 230, 250), (255, 220, 120))},
    "meo_anh_dao": {"name": "Mèo Anh Đào", "kind": "cat", "r": "R", "x": (),
                  "pal": _p((252, 196, 214), (214, 140, 170), (255, 240, 246), (250, 120, 160))},
    "soi_xam": {"name": "Sói Xám", "kind": "cat", "r": "R", "x": ("wolf",),
              "pal": _p((140, 146, 158), (96, 102, 116), (220, 224, 234), (240, 200, 80))},
    "cu_tuyet": {"name": "Cú Tuyết", "kind": "bird", "r": "R", "x": ("owl",),
               "pal": _p((240, 244, 250), (186, 196, 214), (255, 255, 255), (255, 196, 60))},
    "cu_rung": {"name": "Cú Rừng", "kind": "bird", "r": "R", "x": ("owl",),
              "pal": _p((150, 112, 72), (104, 74, 44), (230, 210, 176), (240, 190, 60))},
    "vet_do": {"name": "Vẹt Đỏ", "kind": "bird", "r": "R", "x": ("crest",),
             "pal": _p((230, 60, 60), (170, 34, 40), (255, 176, 120), (70, 150, 230))},
    "cong_xanh": {"name": "Chim Công Xanh", "kind": "bird", "r": "R", "x": ("crest",),
                "pal": _p((36, 150, 170), (20, 100, 130), (150, 230, 210), (250, 210, 80))},
    "tho_ngoc_hong": {"name": "Thỏ Ngọc Hồng", "kind": "bunny", "r": "R", "x": (),
                    "pal": _p((250, 170, 190), (214, 120, 150), (255, 236, 242), (255, 100, 140))},
    "tho_mat_ong": {"name": "Thỏ Mật Ong", "kind": "bunny", "r": "R", "x": (),
                  "pal": _p((240, 200, 110), (196, 150, 60), (255, 238, 190), (160, 110, 50))},
    "rua_san_ho": {"name": "Rùa San Hô", "kind": "turtle", "r": "R", "x": (),
                 "pal": _p((240, 130, 120), (190, 84, 84), (255, 214, 200), (80, 190, 190))},
    "rua_da_nui": {"name": "Rùa Đá Núi", "kind": "turtle", "r": "R", "x": (),
                 "pal": _p((130, 130, 140), (86, 86, 100), (196, 198, 208), (140, 180, 100))},
    "cho_soi_rung": {"name": "Chó Sói Rừng", "kind": "dog", "r": "R", "x": ("mane",),
                   "pal": _p((128, 106, 84), (86, 66, 48), (214, 196, 170), (240, 196, 70))},
    "bao_dem": {"name": "Báo Đêm", "kind": "cat", "r": "E", "x": ("stripes",),
              "pal": _p((44, 44, 60), (24, 24, 36), (110, 110, 140), (250, 210, 60))},
    "su_tu_vang": {"name": "Sư Tử Vàng", "kind": "dog", "r": "E", "x": ("mane",),
                 "pal": _p((232, 176, 72), (176, 116, 36), (255, 230, 168), (150, 80, 30))},
    "soi_lua": {"name": "Sói Lửa", "kind": "cat", "r": "E", "x": ("wolf",),
              "pal": _p((232, 100, 48), (168, 56, 28), (255, 200, 120), (255, 230, 90))},
    "ho_lam_ngoc": {"name": "Hổ Lam Ngọc", "kind": "cat", "r": "E", "x": ("stripes",),
                  "pal": _p((70, 160, 214), (40, 104, 160), (220, 244, 255), (255, 255, 255))},
    "dai_bang_dem": {"name": "Đại Bàng Đêm", "kind": "bird", "r": "E", "x": ("crest",),
                   "pal": _p((60, 52, 92), (34, 28, 60), (160, 140, 220), (255, 196, 60))},
    "phuong_bang": {"name": "Phượng Băng", "kind": "bird", "r": "E", "x": ("crest",),
                  "pal": _p((150, 214, 255), (90, 150, 224), (240, 250, 255), (255, 255, 200))},
    "cu_tinh_tu": {"name": "Cú Tinh Tú", "kind": "bird", "r": "E", "x": ("owl", "cosmic"),
                 "pal": _p((90, 80, 160), (56, 48, 116), (190, 180, 240), (255, 220, 90))},
    "rua_co_dai": {"name": "Rùa Vàng Cổ Đại", "kind": "turtle", "r": "E", "x": (),
                 "pal": _p((244, 200, 70), (190, 140, 30), (255, 240, 170), (120, 90, 40))},
    "rua_dai_duong": {"name": "Rùa Đại Dương", "kind": "turtle", "r": "E", "x": (),
                    "pal": _p((40, 110, 190), (20, 70, 140), (150, 200, 240), (120, 230, 230))},
    "long_luc": {"name": "Long Con Lục", "kind": "dragon", "r": "E", "x": (),
               "pal": _p((70, 180, 110), (40, 120, 70), (200, 244, 200), (250, 220, 90))},
    "long_tim": {"name": "Long Con Tím", "kind": "dragon", "r": "E", "x": (),
               "pal": _p((150, 90, 220), (100, 56, 170), (226, 200, 255), (255, 200, 90))},
    "rong_huyet": {"name": "Rồng Đỏ Huyết", "kind": "dragon", "r": "L", "x": (),
                 "pal": _p((210, 50, 50), (140, 24, 34), (255, 170, 120), (255, 220, 80))},
    "rong_lam_hai": {"name": "Rồng Lam Hải", "kind": "dragon", "r": "L", "x": (),
                   "pal": _p((50, 130, 230), (28, 84, 170), (170, 220, 255), (255, 230, 120))},
    "ky_lan_hoang_kim": {"name": "Kỳ Lân Hoàng Kim", "kind": "dog", "r": "L", "x": ("horn", "mane"),
                       "pal": _p((252, 214, 100), (206, 150, 40), (255, 244, 190), (255, 120, 80))},
    "ky_lan_dao": {"name": "Kỳ Lân Đào", "kind": "dog", "r": "L", "x": ("horn", "mane"),
                 "pal": _p((255, 190, 214), (224, 130, 170), (255, 240, 246), (255, 110, 160))},
    "phuong_hoang_lua": {"name": "Phượng Hoàng Lửa", "kind": "bird", "r": "L", "x": ("crest",),
                       "pal": _p((255, 120, 40), (210, 60, 24), (255, 210, 110), (255, 240, 120))},
    "ho_than_set": {"name": "Hổ Thần Sấm Chớp", "kind": "cat", "r": "L", "x": ("stripes", "bolt"),
                  "pal": _p((255, 210, 70), (190, 130, 24), (255, 246, 200), (90, 200, 255))},
    "rong_thai_duong": {"name": "Rồng Thái Dương", "kind": "dragon", "r": "M", "x": ("cosmic",),
                      "pal": _p((255, 170, 40), (214, 100, 24), (255, 236, 150), (255, 80, 60))},
    "phuong_cuc_quang": {"name": "Phượng Hoàng Cực Quang", "kind": "bird", "r": "M", "x": ("crest", "cosmic"),
                       "pal": _p((60, 220, 170), (30, 150, 140), (190, 255, 230), (180, 120, 255))},
    "ky_lan_vu_tru": {"name": "Kỳ Lân Vũ Trụ", "kind": "dog", "r": "M", "x": ("horn", "mane", "cosmic"),
                    "pal": _p((80, 60, 170), (46, 34, 120), (150, 230, 255), (255, 120, 220))},
    # --- Đợt 1: Giới Hạn (lim = (vùng thám hiểm, thời tiết)); không có trong trứng ---
    "soi_suong": {"name": "Sói Sương Mù", "kind": "cat", "r": "X", "x": ("wolf",), "lim": ("rung", "suongmu"),
                  "pal": _p((176, 190, 200), (118, 134, 150), (232, 240, 246), (150, 230, 220))},
    "rong_bao": {"name": "Rồng Bão Táp", "kind": "dragon", "r": "X", "x": (), "lim": ("dao", "bao"),
                 "pal": _p((70, 96, 150), (40, 58, 106), (170, 200, 255), (255, 235, 90))},
    "cao_sao_bang": {"name": "Cáo Sao Băng", "kind": "cat", "r": "X", "x": ("fox",), "lim": ("nuituyet", "saobang"),
                     "pal": _p((120, 110, 220), (76, 66, 170), (230, 226, 255), (255, 230, 120))},
    "ky_lan_tuyet": {"name": "Kỳ Lân Tuyết Vũ", "kind": "dog", "r": "X", "x": ("horn", "mane"), "lim": ("nuituyet", "tuyet"),
                     "pal": _p((226, 240, 255), (160, 190, 230), (255, 255, 255), (120, 210, 255))},
    "phuong_nguyet": {"name": "Phượng Nguyệt Thực", "kind": "bird", "r": "Z", "x": ("crest", "cosmic"), "lim": ("may", "nguyetthuc"),
                      "pal": _p((60, 40, 96), (34, 22, 62), (255, 90, 90), (255, 214, 120))},
    "rong_cau_vong": {"name": "Rồng Cầu Vồng", "kind": "dragon", "r": "Z", "x": ("cosmic",), "lim": ("dao", "cauvong"),
                      "pal": _p((255, 120, 190), (120, 90, 230), (255, 245, 150), (90, 230, 200))},
    # --- Đợt 6: thú mới (ra từ trứng / thú hoang khi thám hiểm + !santhu); X = Giới Hạn theo thời tiết mới ---
    "meo_kem": {"name": "Mèo Kem", "kind": "cat", "r": "C", "x": (),
               "pal": _p((240, 222, 184), (196, 170, 128), (255, 246, 226), (240, 150, 160))},
    "cho_nau": {"name": "Chó Nâu", "kind": "dog", "r": "C", "x": (),
               "pal": _p((150, 100, 60), (104, 64, 34), (222, 196, 160), (50, 34, 28))},
    "cho_xam": {"name": "Chó Xám", "kind": "dog", "r": "C", "x": (),
               "pal": _p((160, 164, 172), (110, 114, 124), (222, 224, 230), (50, 50, 60))},
    "ga_nau": {"name": "Gà Nâu", "kind": "bird", "r": "C", "x": ('tuft',),
              "pal": _p((176, 112, 64), (126, 76, 38), (232, 196, 150), (220, 60, 50))},
    "tho_kem": {"name": "Thỏ Kem", "kind": "bunny", "r": "C", "x": (),
               "pal": _p((246, 230, 198), (206, 184, 148), (255, 250, 236), (250, 170, 170))},
    "rua_xam": {"name": "Rùa Xám", "kind": "turtle", "r": "C", "x": (),
               "pal": _p((134, 142, 150), (92, 100, 110), (200, 206, 212), (150, 170, 120))},
    "cao_hoang_hon": {"name": "Cáo Hoàng Hôn", "kind": "cat", "r": "R", "x": ('fox',),
                     "pal": _p((255, 150, 70), (204, 96, 40), (255, 226, 190), (120, 50, 90))},
    "soi_den": {"name": "Sói Đen", "kind": "cat", "r": "R", "x": ('wolf',),
               "pal": _p((70, 72, 90), (38, 40, 56), (150, 154, 176), (255, 210, 80))},
    "cu_meo_nau": {"name": "Cú Mèo Nâu", "kind": "bird", "r": "R", "x": ('owl',),
                  "pal": _p((150, 104, 70), (104, 68, 44), (226, 196, 160), (255, 200, 60))},
    "vet_xanh_la": {"name": "Vẹt Xanh Lá", "kind": "bird", "r": "R", "x": ('crest',),
                   "pal": _p((70, 200, 90), (40, 140, 64), (190, 240, 170), (250, 80, 70))},
    "rua_lam_ngoc": {"name": "Rùa Lam Ngọc", "kind": "turtle", "r": "R", "x": (),
                    "pal": _p((70, 140, 210), (40, 96, 160), (180, 220, 250), (240, 220, 120))},
    "tho_oai_huong": {"name": "Thỏ Oải Hương", "kind": "bunny", "r": "R", "x": (),
                     "pal": _p((190, 160, 230), (140, 110, 190), (240, 228, 255), (255, 170, 210))},
    "cho_soi_tuyet": {"name": "Chó Sói Tuyết", "kind": "dog", "r": "R", "x": ('mane',),
                     "pal": _p((226, 232, 240), (170, 182, 204), (255, 255, 255), (90, 150, 200))},
    "bao_tuyet": {"name": "Báo Tuyết", "kind": "cat", "r": "E", "x": ('stripes',),
                 "pal": _p((220, 226, 236), (150, 160, 184), (250, 252, 255), (70, 80, 120))},
    "su_tu_bang": {"name": "Sư Tử Lam Băng", "kind": "dog", "r": "E", "x": ('mane',),
                  "pal": _p((120, 180, 236), (70, 126, 196), (214, 238, 255), (255, 255, 255))},
    "soi_set_chop": {"name": "Sói Sấm Chớp", "kind": "cat", "r": "E", "x": ('wolf', 'bolt'),
                    "pal": _p((96, 104, 170), (60, 66, 124), (190, 200, 250), (255, 226, 70))},
    "dai_bang_vang": {"name": "Đại Bàng Vàng", "kind": "bird", "r": "E", "x": ('crest',),
                     "pal": _p((236, 176, 48), (176, 116, 24), (255, 232, 150), (120, 70, 30))},
    "long_hong": {"name": "Long Con Hồng", "kind": "dragon", "r": "E", "x": (),
                 "pal": _p((250, 130, 180), (196, 80, 130), (255, 214, 230), (255, 230, 120))},
    "rua_pha_le": {"name": "Rùa Pha Lê", "kind": "turtle", "r": "E", "x": (),
                  "pal": _p((140, 220, 240), (80, 170, 200), (220, 248, 255), (255, 255, 255))},
    "rong_tim_huyen_bi": {"name": "Rồng Tím Huyền Bí", "kind": "dragon", "r": "L", "x": (),
                         "pal": _p((150, 90, 220), (100, 52, 160), (220, 190, 255), (255, 210, 90))},
    "ky_lan_ngoc_bich": {"name": "Kỳ Lân Ngọc Bích", "kind": "dog", "r": "L", "x": ('horn', 'mane'),
                        "pal": _p((90, 220, 170), (50, 160, 120), (210, 255, 236), (255, 230, 130))},
    "phuong_bang_gia": {"name": "Phượng Hoàng Băng Giá", "kind": "bird", "r": "L", "x": ('crest',),
                       "pal": _p((120, 210, 255), (70, 150, 214), (226, 246, 255), (255, 255, 255))},
    "ho_hoang_kim": {"name": "Hổ Hoàng Kim", "kind": "cat", "r": "L", "x": ('stripes',),
                    "pal": _p((255, 200, 60), (206, 140, 24), (255, 240, 176), (120, 60, 20))},
    "cao_gio_loc": {"name": "Cáo Gió Lốc", "kind": "cat", "r": "X", "x": ('fox',), "lim": ('dong', 'gio'),
                   "pal": _p((170, 220, 200), (110, 170, 150), (236, 250, 244), (255, 255, 255))},
    "rong_nang_gat": {"name": "Rồng Nắng Gắt", "kind": "dragon", "r": "X", "x": (), "lim": ('samac', 'nonggat'),
                     "pal": _p((255, 120, 50), (200, 60, 24), (255, 214, 120), (255, 240, 90))},
    "ky_lan_giong_set": {"name": "Kỳ Lân Giông Sét", "kind": "dog", "r": "X", "x": ('horn', 'mane'), "lim": ('longdia', 'giongset'),
                        "pal": _p((70, 60, 130), (40, 34, 92), (170, 150, 240), (255, 230, 70))},
    "cu_cuc_quang": {"name": "Cú Cực Quang", "kind": "bird", "r": "X", "x": ('owl', 'cosmic'), "lim": ('thienha', 'cucquang'),
                    "pal": _p((60, 200, 150), (30, 140, 120), (170, 250, 220), (190, 120, 255))},
    "rua_thuy_trieu": {"name": "Rùa Thủy Triều", "kind": "turtle", "r": "X", "x": (), "lim": ('vucsau', 'trieu'),
                      "pal": _p((40, 120, 190), (24, 80, 140), (140, 210, 250), (120, 240, 230))},
    "tho_trang_ram": {"name": "Thỏ Trăng Rằm", "kind": "bunny", "r": "X", "x": (), "lim": ('dainguyen', 'trangram'),
                     "pal": _p((250, 246, 214), (206, 200, 150), (255, 255, 240), (255, 214, 90))},
    # loài Sự Kiện (hạng X): chỉ nở từ Trứng Sự Kiện của đúng sự kiện "ev"
    "ky_lan_lua_tet": {"name": "Kỳ Lân Lửa Tết", "kind": "dog", "r": "X", "x": ("horn", "mane", "halo"), "ev": "tet",
                      "pal": _p((255, 90, 50), (190, 40, 30), (255, 210, 110), (255, 220, 70))},
    "ho_ly_chin_duoi": {"name": "Hồ Ly Chín Đuôi", "kind": "cat", "r": "X", "x": ("fox", "nine_tails"), "ev": "trungthu",
                       "pal": _p((250, 250, 255), (190, 196, 224), (255, 255, 255), (120, 190, 255))},
    "ma_meo_bi_ngo": {"name": "Ma Mèo Bí Ngô", "kind": "cat", "r": "X", "x": ("pumpkin",), "ev": "halloween",
                     "pal": _p((110, 70, 160), (66, 40, 110), (190, 160, 230), (255, 140, 30))},
    "rong_bang_tuyet": {"name": "Rồng Băng Tuyết", "kind": "dragon", "r": "X", "x": ("frost_aura",), "ev": "giangsinh",
                       "pal": _p((170, 225, 255), (100, 170, 230), (235, 250, 255), (255, 255, 255))},
    "phuong_nhat_thuc": {"name": "Phượng Hoàng Nhật Thực", "kind": "bird", "r": "X", "x": ("crest", "angel_wings"), "ev": "nhatthuc",
                        "pal": _p((60, 50, 90), (30, 24, 54), (255, 214, 120), (255, 170, 40))},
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
    "su_kien": {"name": "Trứng Sự Kiện", "cost": 0, "secs": 30 * 60, "color": (255, 120, 90), "ev": True,   # chỉ mua bằng Token khi sự kiện chạy
                "odds": {"X": 15, "E": 45, "L": 30, "M": 10}},
}

# Phụ kiện: slot, tên, giá shop, chỉ số: gold = +% vàng • xp = +% XP • time = -% thời gian đi • treasure = +% kho báu x2
# • safe = -điểm% rủi ro về tay trắng (cộng cùng Bùa May Mắn) • wild = +% tỉ lệ gặp thú hoang (tối đa +100%) • drop = +% tỉ lệ rơi phụ kiện
# Trần để không phá kinh tế (có test): mỗi slot không vượt món cũ mạnh nhất cùng chỉ số; bản ✦ (ghép 3) = ×1,3; bộ đủ 3 món có thêm 1 chỉ số.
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
    # --- Đợt 4: Bộ Rừng Xanh (tier 1) ---
    "chon_non": {"slot": "hat", "name": "Mũ Chồi Non", "price": 4_000_000, "stat": "wild", "val": 0.15},
    "canh_la": {"slot": "back", "name": "Cánh Lá", "price": 7_000_000, "stat": "safe", "val": 0.015},
    "la_roi": {"slot": "aura", "name": "Lá Rơi", "price": 2_500_000, "stat": "drop", "val": 0.3},
    # --- Đợt 4: Bộ Biển Xanh (tier 1) ---
    "mu_bien": {"slot": "hat", "name": "Mũ Len Biển", "price": 2_000_000, "stat": "xp", "val": 0.08},
    "vay_ca": {"slot": "back", "name": "Vây Cá", "price": 3_000_000, "stat": "time", "val": 0.03},
    "bot_bien": {"slot": "aura", "name": "Bọt Biển", "price": 7_000_000, "stat": "safe", "val": 0.015},
    # --- Đợt 4: Bộ Đồng Lúa (tier 1) ---
    "non_rom": {"slot": "hat", "name": "Nón Rơm", "price": 2_500_000, "stat": "treasure", "val": 0.03},
    "gui_tre": {"slot": "back", "name": "Gùi Tre", "price": 3_000_000, "stat": "gold", "val": 0.05},
    "bui_lua": {"slot": "aura", "name": "Bụi Lúa", "price": 2_000_000, "stat": "xp", "val": 0.08},
    # --- Đợt 4: Bộ Băng Giá (tier 1) ---
    "mu_tuyet": {"slot": "hat", "name": "Mũ Tuyết", "price": 3_000_000, "stat": "time", "val": 0.03},
    "khan_bang": {"slot": "back", "name": "Khăn Băng", "price": 2_000_000, "stat": "xp", "val": 0.08},
    "vong_bang": {"slot": "aura", "name": "Vòng Băng", "price": 4_000_000, "stat": "wild", "val": 0.15},
    # --- Đợt 4: Bộ Lễ Hội (tier 1) ---
    "non_le_hoi": {"slot": "hat", "name": "Nón Lễ Hội", "price": 2_500_000, "stat": "drop", "val": 0.3},
    "co_le_hoi": {"slot": "back", "name": "Cờ Lễ Hội", "price": 2_500_000, "stat": "drop", "val": 0.3},
    "phao_hoa": {"slot": "aura", "name": "Pháo Hoa", "price": 4_000_000, "stat": "wild", "val": 0.15},
    # --- Đợt 4: Bộ Học Việc (tier 1) ---
    "mu_hoc_viec": {"slot": "hat", "name": "Mũ Học Việc", "price": 2_000_000, "stat": "xp", "val": 0.1},
    "ao_hoc_viec": {"slot": "back", "name": "Áo Học Việc", "price": 2_000_000, "stat": "xp", "val": 0.08},
    "tinh_tu_nho": {"slot": "aura", "name": "Tinh Tú Nhỏ", "price": 7_000_000, "stat": "safe", "val": 0.015},
    # --- Đợt 4: Bộ Hiệp Sĩ (tier 2) ---
    "mu_giap": {"slot": "hat", "name": "Mũ Giáp Hiệp Sĩ", "price": 27_000_000, "stat": "safe", "val": 0.02},
    "kiem_hiep_si": {"slot": "back", "name": "Kiếm Hiệp Sĩ", "price": 15_500_000, "stat": "gold", "val": 0.08},
    "anh_thep": {"slot": "aura", "name": "Ánh Thép", "price": 11_000_000, "stat": "treasure", "val": 0.04},
    # --- Đợt 4: Bộ Thám Hiểm (tier 2) ---
    "mu_tham_hiem": {"slot": "hat", "name": "Mũ Thám Hiểm", "price": 16_500_000, "stat": "wild", "val": 0.22},
    "balo_tham_hiem": {"slot": "back", "name": "Ba Lô Thám Hiểm", "price": 12_000_000, "stat": "drop", "val": 0.45},
    "la_ban": {"slot": "aura", "name": "La Bàn Xoay", "price": 15_000_000, "stat": "time", "val": 0.05},
    # --- Đợt 4: Bộ Bóng Đêm (tier 2) ---
    "khan_bong_dem": {"slot": "hat", "name": "Khăn Bóng Đêm", "price": 15_000_000, "stat": "time", "val": 0.05},
    "kiem_bong_dem": {"slot": "back", "name": "Kiếm Bóng Đêm", "price": 27_000_000, "stat": "safe", "val": 0.02},
    "khoi_tim": {"slot": "aura", "name": "Khói Tím", "price": 12_000_000, "stat": "drop", "val": 0.45},
    # --- Đợt 4: Bộ Giả Kim (tier 2) ---
    "mu_gia_kim": {"slot": "hat", "name": "Mũ Giả Kim", "price": 8_000_000, "stat": "xp", "val": 0.12},
    "ao_gia_kim": {"slot": "back", "name": "Áo Giả Kim", "price": 13_500_000, "stat": "gold", "val": 0.07},
    "bong_thuoc": {"slot": "aura", "name": "Bong Bóng Thuốc", "price": 11_000_000, "stat": "treasure", "val": 0.04},
    # --- Đợt 4: Bộ Hoa Sen (tier 2) ---
    "mu_sen": {"slot": "hat", "name": "Mũ Hoa Sen", "price": 16_500_000, "stat": "wild", "val": 0.22},
    "canh_sen": {"slot": "back", "name": "Cánh Hoa Sen", "price": 27_000_000, "stat": "safe", "val": 0.02},
    "sen_roi": {"slot": "aura", "name": "Cánh Sen Rơi", "price": 12_000_000, "stat": "drop", "val": 0.45},
    # --- Đợt 4: Bộ Thợ Máy (tier 2) ---
    "mu_bao_ho": {"slot": "hat", "name": "Mũ Bảo Hộ", "price": 27_000_000, "stat": "safe", "val": 0.02},
    "canh_dong": {"slot": "back", "name": "Cánh Đồng Thau", "price": 13_500_000, "stat": "gold", "val": 0.07},
    "tia_lua_han": {"slot": "aura", "name": "Tia Lửa Hàn", "price": 12_000_000, "stat": "drop", "val": 0.45},
    # --- Đợt 4: Bộ Long Vương (tier 3) ---
    "mu_long_vuong": {"slot": "hat", "name": "Vương Miện Long Vương", "price": 52_000_000, "stat": "gold", "val": 0.1},
    "canh_long_vuong": {"slot": "back", "name": "Cánh Long Vương", "price": 52_000_000, "stat": "gold", "val": 0.1},
    "lua_long": {"slot": "aura", "name": "Lửa Rồng Vàng", "price": 90_000_000, "stat": "safe", "val": 0.025},
    # --- Đợt 4: Bộ Thiên Hà (tier 3) ---
    "mu_tinh_van": {"slot": "hat", "name": "Mũ Tinh Vân", "price": 60_000_000, "stat": "wild", "val": 0.3},
    "ao_tinh_van": {"slot": "back", "name": "Áo Choàng Tinh Vân", "price": 43_000_000, "stat": "drop", "val": 0.6},
    "ngan_ha": {"slot": "aura", "name": "Dải Ngân Hà", "price": 36_000_000, "stat": "treasure", "val": 0.05},
    # --- Đợt 4: Bộ Nguyệt Thực (tier 3) ---
    "mu_nguyet": {"slot": "hat", "name": "Vương Miện Nguyệt", "price": 90_000_000, "stat": "safe", "val": 0.025},
    "canh_nguyet": {"slot": "back", "name": "Cánh Nguyệt Thực", "price": 26_500_000, "stat": "xp", "val": 0.15},
    "vanh_nguyet": {"slot": "aura", "name": "Vành Nguyệt", "price": 43_000_000, "stat": "drop", "val": 0.6},
    # --- Đợt 4: Bộ Cầu Vồng (tier 3) ---
    "mu_cau_vong": {"slot": "hat", "name": "Mũ Cầu Vồng", "price": 26_500_000, "stat": "xp", "val": 0.15},
    "canh_cau_vong": {"slot": "back", "name": "Cánh Cầu Vồng", "price": 60_000_000, "stat": "wild", "val": 0.3},
    "hoa_cau_vong": {"slot": "aura", "name": "Hoa Cầu Vồng", "price": 36_000_000, "stat": "treasure", "val": 0.05},
    # --- Đợt 4: món lẻ ---
    "mu_len_do": {"slot": "hat", "name": "Mũ Len Đỏ", "price": 2_000_000, "stat": "xp", "val": 0.08},
    "khan_vang": {"slot": "back", "name": "Khăn Choàng Vàng", "price": 2_500_000, "stat": "drop", "val": 0.3},
}

# Bộ trang bị: mặc đủ 3 món (bản thường hoặc ✦ đều tính) trên cùng một thú → cộng thêm chỉ số của bộ.
SETS = {
    "hoang_gia": {"name": "Bộ Hoàng Gia", "hat": "vuong_mien", "back": "ao_choang", "aura": "vong_sang", "stat": "gold", "val": 0.05},
    "tien_canh": {"name": "Bộ Tiên Cảnh", "hat": "vong_hoa", "back": "canh_buom", "aura": "hoa_dao", "stat": "xp", "val": 0.08},
    "ac_quy": {"name": "Bộ Ác Quỷ", "hat": "sung_quy", "back": "canh_doi", "aura": "lua_do", "stat": "treasure", "val": 0.04},
    "phu_thuy": {"name": "Bộ Phù Thủy", "hat": "phu_thuy", "back": "ao_phap_su", "aura": "bui_sao", "stat": "xp", "val": 0.10},
    "rung_xanh": {"name": "Bộ Rừng Xanh", "hat": "chon_non", "back": "canh_la", "aura": "la_roi", "stat": "wild", "val": 0.1},
    "bien_xanh": {"name": "Bộ Biển Xanh", "hat": "mu_bien", "back": "vay_ca", "aura": "bot_bien", "stat": "safe", "val": 0.01},
    "dong_lua": {"name": "Bộ Đồng Lúa", "hat": "non_rom", "back": "gui_tre", "aura": "bui_lua", "stat": "gold", "val": 0.03},
    "bang_gia": {"name": "Bộ Băng Giá", "hat": "mu_tuyet", "back": "khan_bang", "aura": "vong_bang", "stat": "xp", "val": 0.06},
    "le_hoi": {"name": "Bộ Lễ Hội", "hat": "non_le_hoi", "back": "co_le_hoi", "aura": "phao_hoa", "stat": "drop", "val": 0.3},
    "hoc_viec": {"name": "Bộ Học Việc", "hat": "mu_hoc_viec", "back": "ao_hoc_viec", "aura": "tinh_tu_nho", "stat": "xp", "val": 0.06},
    "hiep_si": {"name": "Bộ Hiệp Sĩ", "hat": "mu_giap", "back": "kiem_hiep_si", "aura": "anh_thep", "stat": "safe", "val": 0.015},
    "tham_hiem": {"name": "Bộ Thám Hiểm", "hat": "mu_tham_hiem", "back": "balo_tham_hiem", "aura": "la_ban", "stat": "wild", "val": 0.2},
    "bong_dem": {"name": "Bộ Bóng Đêm", "hat": "khan_bong_dem", "back": "kiem_bong_dem", "aura": "khoi_tim", "stat": "treasure", "val": 0.04},
    "gia_kim": {"name": "Bộ Giả Kim", "hat": "mu_gia_kim", "back": "ao_gia_kim", "aura": "bong_thuoc", "stat": "xp", "val": 0.08},
    "hoa_sen": {"name": "Bộ Hoa Sen", "hat": "mu_sen", "back": "canh_sen", "aura": "sen_roi", "stat": "safe", "val": 0.015},
    "tho_may": {"name": "Bộ Thợ Máy", "hat": "mu_bao_ho", "back": "canh_dong", "aura": "tia_lua_han", "stat": "gold", "val": 0.03},
    "long_vuong": {"name": "Bộ Long Vương", "hat": "mu_long_vuong", "back": "canh_long_vuong", "aura": "lua_long", "stat": "gold", "val": 0.05},
    "thien_ha": {"name": "Bộ Thiên Hà", "hat": "mu_tinh_van", "back": "ao_tinh_van", "aura": "ngan_ha", "stat": "wild", "val": 0.25},
    "nguyet_thuc": {"name": "Bộ Nguyệt Thực", "hat": "mu_nguyet", "back": "canh_nguyet", "aura": "vanh_nguyet", "stat": "safe", "val": 0.02},
    "cau_vong": {"name": "Bộ Cầu Vồng", "hat": "mu_cau_vong", "back": "canh_cau_vong", "aura": "hoa_cau_vong", "stat": "treasure", "val": 0.04},
}
SET_OF = {a[s]: k for k, a in SETS.items() for s in ("hat", "back", "aura")}   # mã món → mã bộ

# Bản cao cấp ✦ của MỌI món: chỉ có bằng cách ghép 3 món trùng (!ghep), không bán, không rơi.
PREMIUM_MULT = 1.3
for _c, _a in list(ACCESSORIES.items()):
    ACCESSORIES[_c + "_p"] = {**_a, "name": _a["name"] + " ✦", "val": round(_a["val"] * PREMIUM_MULT, 3), "from": _c}
SHOP_ACC = {c: a for c, a in ACCESSORIES.items() if "from" not in a}   # bán ở shop + rơi ngẫu nhiên
_DROP_W = [1 / a["price"] for a in SHOP_ACC.values()]


def random_acc(rng=random):
    """Phụ kiện rơi ngẫu nhiên: xác suất tỉ lệ nghịch với giá, nên món đắt hiếm hơn và shop vẫn là chỗ tiêu vàng."""
    return rng.choices(list(SHOP_ACC), _DROP_W)[0]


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
    if "nine_tails" in x:   # 8 đuôi xoè quạt + đuôi gốc = chín đuôi
        for ex, ey in ((31, 8), (31, 13), (31, 18), (30, 23), (2, 10), (1, 15), (1, 20), (2, 25)):
            d.line([(16, 26), (ex, ey)], fill=l, width=2)
            d.point((ex, ey), fill=a)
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
    if "pumpkin" in x:   # quả bí ngô dưới chân
        d.ellipse([20, 22, 31, 31], fill=(255, 140, 30))
        d.line([(23, 24), (23, 30)], fill=(200, 90, 10))
        d.line([(27, 24), (27, 30)], fill=(200, 90, 10))
        d.line([(25, 22), (25, 20)], fill=(70, 150, 60), width=2)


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
    if "halo" in x:   # vòng lửa quanh sừng
        d.ellipse([9, -2, 23, 3], outline=a, width=1)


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
    if "angel_wings" in x:   # đôi cánh thiên thần trắng xoè hai bên
        _poly(d, [(8, 20), (-1, 6), (-1, 14), (3, 24)], (250, 250, 255))
        _poly(d, [(24, 20), (33, 6), (33, 14), (29, 24)], (250, 250, 255))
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
    if "frost_aura" in x:   # bông tuyết quanh thân
        for fx, fy in ((2, 6), (30, 26), (4, 30), (26, 1)):
            d.line([(fx - 2, fy), (fx + 2, fy)], fill=l, width=1)
            d.line([(fx, fy - 2), (fx, fy + 2)], fill=l, width=1)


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


def _variant(fn, **kw):
    """Bản sao hàm vẽ phụ kiện kèm cờ: tint=(xoay sắc độ°, nhân bão hòa, nhân độ sáng) • prem=True (đánh dấu ✦)."""
    def draw(d, A):
        fn(d, A)
    draw.__dict__.update(getattr(fn, "__dict__", {}), **kw)
    return draw


def _tint(fn, hue=0, sat=1.0, val=1.0):
    return _variant(fn, tint=(hue, sat, val))


def _retint(im, hue, sat, val):
    px = im.load()
    for x in range(im.width):
        for y in range(im.height):
            r, g, b, a = px[x, y]
            if a:
                h, s, v = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
                r, g, b = colorsys.hsv_to_rgb((h + hue / 360) % 1, min(1.0, s * sat), min(1.0, v * val))
                px[x, y] = (int(r * 255), int(g * 255), int(b * 255), a)


def _hat_helmet(fill, trim):
    def draw(d, A):
        x, y = A["hat"]
        d.polygon([(x - 5, y), (x - 4, y - 5), (x, y - 7), (x + 4, y - 5), (x + 5, y)], fill=fill)
        d.rectangle([x - 5, y - 2, x + 5, y], fill=trim)
        d.line([(x, y - 7), (x, y - 3)], fill=trim)
    return draw


def _hat_sprout(stem, leaf):
    def draw(d, A):
        x, y = A["hat"]
        d.line([(x, y), (x, y - 4)], fill=stem)
        d.polygon([(x, y - 4), (x - 5, y - 6), (x - 3, y - 2)], fill=leaf)
        d.polygon([(x, y - 4), (x + 5, y - 7), (x + 3, y - 2)], fill=leaf)
    return draw


def _back_sword(blade, hilt):
    def draw(d, A):
        x, y, sp, side = A["back"]
        tx = x - sp - 1 if side else x + sp - 3   # nhìn nghiêng: đeo sau lưng; nhìn thẳng: nhô lên bên phải
        d.line([(tx + 6, y - 12), (tx, y + 3)], fill=blade, width=2)
        d.line([(tx - 2, y + 1), (tx + 3, y + 4)], fill=hilt, width=2)
        d.rectangle([tx - 1, y + 4, tx + 1, y + 7], fill=hilt)
    return draw


def _back_flag(cloth, pole):
    def draw(d, A):
        x, y, sp, side = A["back"]
        fx = x - sp + 1 if side else x + sp - 3
        d.line([(fx, y - 14), (fx, y + 8)], fill=pole)
        d.polygon([(fx + 1, y - 14), (fx + 9, y - 11), (fx + 1, y - 8)], fill=cloth)
    return draw


def _aura_ring(c0, c1):
    def draw(d, A):
        x, y = A["center"]
        d.ellipse([x - 15, y + 5, x + 15, y + 17], outline=c0)
        for dx, dy in ((-15, 11), (15, 11), (0, 5), (0, 17)):
            d.rectangle([x + dx - 1, y + dy - 1, x + dx, y + dy], fill=c1)
    return draw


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

_HAT.update({
    "chon_non": _hat_sprout((60, 130, 60), (110, 210, 90)),
    "mu_bien": _tint(_hat_wool, -32),
    "non_rom": _tint(_hat_cowboy, 17, 0.8, 1.45),
    "mu_tuyet": _tint(_hat_wool, 0, 0.3, 1.15),
    "non_le_hoi": _tint(_hat_party, 80),
    "mu_hoc_viec": _tint(_hat_witch, -88),
    "mu_giap": _hat_helmet((170, 180, 196), (110, 120, 140)),
    "mu_tham_hiem": _tint(_hat_cowboy, 15, 0.7, 1.3),
    "khan_bong_dem": _tint(_hat_ninja, 50),
    "mu_gia_kim": _tint(_hat_witch, 100, 1.1),
    "mu_sen": _tint(_hat_flowers, -30),
    "mu_bao_ho": _hat_helmet((250, 200, 40), (200, 150, 20)),
    "mu_long_vuong": _tint(_hat_crown, -42),
    "mu_tinh_van": _tint(_hat_witch, -70, 0.8, 1.3),
    "mu_nguyet": _tint(_hat_crown, 190, 0.5, 1.0),
    "mu_cau_vong": _tint(_hat_party, 140),
    "mu_len_do": _tint(_hat_wool, 150),
})
_BACK.update({
    "canh_la": _wings((90, 200, 100), (40, 120, 60)),
    "vay_ca": _wings((70, 200, 220), (30, 120, 160)),
    "gui_tre": _tint(_back_pack, -100, 0.7, 0.9),
    "khan_bang": _tint(_back_scarf, 205),
    "co_le_hoi": _back_flag((230, 60, 70), (220, 220, 230)),
    "ao_hoc_viec": _cape((50, 150, 110), (255, 240, 200)),
    "kiem_hiep_si": _back_sword((220, 228, 240), (214, 170, 60)),
    "balo_tham_hiem": _tint(_back_pack, 175),
    "kiem_bong_dem": _back_sword((150, 110, 210), (60, 40, 90)),
    "ao_gia_kim": _cape((110, 50, 150), (255, 210, 90)),
    "canh_sen": _wings((255, 190, 225), (220, 110, 170)),
    "canh_dong": _wings((205, 125, 65), (100, 55, 30)),
    "canh_long_vuong": _wings((200, 45, 45), (255, 160, 60)),
    "ao_tinh_van": _cape((40, 30, 110), (150, 220, 255)),
    "canh_nguyet": _wings((40, 36, 64), (255, 130, 60)),
    "canh_cau_vong": _wings((255, 205, 240), (110, 200, 255)),
    "khan_vang": _tint(_back_scarf, 50, 0.9, 1.2),
})
_AURA.update({
    "la_roi": _tint(_aura_petals, -220),
    "bot_bien": _tint(_aura_bubbles, -30),
    "bui_lua": _tint(_aura_dust, 15, 1.6),
    "vong_bang": _aura_ring((120, 210, 255), (235, 250, 255)),
    "phao_hoa": _tint(_aura_stars, 290),
    "tinh_tu_nho": _tint(_aura_dust, 70, 1.5),
    "anh_thep": _aura_ring((200, 208, 222), (255, 255, 255)),
    "la_ban": _aura_ring((255, 200, 70), (255, 240, 170)),
    "khoi_tim": _tint(_aura_dust, 60, 1.4),
    "bong_thuoc": _tint(_aura_bubbles, 130),
    "sen_roi": _tint(_aura_petals, -40, 1.2),
    "tia_lua_han": _flames((255, 190, 60), (255, 245, 190)),
    "lua_long": _flames((255, 205, 70), (255, 245, 170)),
    "ngan_ha": _tint(_aura_stars, 145),
    "vanh_nguyet": _tint(_aura_halo, -22, 1.4),
    "hoa_cau_vong": _tint(_aura_petals, 80, 1.3),
})
for _reg in (_HAT, _BACK, _AURA):   # bản ✦ dùng lại hình của bản thường, thêm dấu sao vàng ở góc
    for _c, _fn in list(_reg.items()):
        _reg[_c + "_p"] = _variant(_fn, prem=True)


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
        if getattr(fn, "tint", None):
            _retint(im, *fn.tint)
        if getattr(fn, "prem", False):   # dấu ✦ vẽ sau khi đổi màu để luôn vàng
            d = ImageDraw.Draw(im)
            d.point((33, 4), fill=(255, 214, 80))
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                d.point((33 + dx, 4 + dy), fill=(255, 244, 170))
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


def pet_card(code, lv=1, title="Trứng đã nở!", shiny=False, star=1, acc=None, lines=None, xp=None, dy=0):
    """Thẻ thú. shiny/star/acc hiển thị bản đặc biệt; lines = tối đa 4 dòng chữ phụ (chỉ số...).
    xp=(hiện có, cần) → hiện danh hiệu + thanh XP (cần = 0: đã max cấp) và thẻ cao hơn. dy = dịch sprite theo y (khung nhún của GIF !xem)."""
    if not HAS_PIL:
        return None
    spec = SPECIES[code]
    rname, rcol, mult = RARITY[spec["r"]]
    W, H = 560, (350 if xp else 330) + (20 if len(lines or []) > 3 else 0)
    tier = min(RARITY_ORDER.index(spec["r"]), 4)   # X/Z dùng chung hiệu ứng với M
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
    img.alpha_composite(sp, (40, 56 + dy))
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
        d.text((300, 270), T(f"XP {short(cur)}/{short(need)}" if need else "Cấp tối đa"), font=get_font(12, False), fill=(170, 184, 206))
    else:
        d.text((300, 232), T("Cho ăn để lên cấp, rồi đi thám hiểm."), font=get_font(13, False), fill=(150, 165, 188))
    if shiny:
        px = 300 + int(text_w(d, T(rname), get_font(16))) + 44
        rounded(d, [px, 106, px + 92, 138], r=16, fill=mix(BG_BOT, SHINY_GOLD, 0.45), outline=SHINY_GOLD, width=2)
        d.text((px + 46, 122), "SHINY", font=get_font(15), fill=(255, 244, 190), anchor="mm")
    if star > 1:
        for i in range(MAX_STAR):
            _star5(d, 410 + i * 26, 182, 10, SHINY_GOLD if i < star else (58, 66, 88), outline=INK)
    for i, ln in enumerate((lines or [])[:4]):
        d.text((300, (288 if xp else 262) + i * 20), T(ln), font=get_font(14), fill=(120, 230, 150))
    return img


# ==========================================
# ẢNH 2: CHUỒNG THÚ CƯNG (danh sách thú + trứng đang ấp)
# ==========================================
def pet_roster(pets, eggs, slots, money, title="Chuồng thú cưng"):
    """pets: list[(code, lv, xp_ratio, status, ready_bool, pet_id[, (shiny, star, acc)])]; eggs: list[(egg_code, progress0..1, ready_bool)]."""
    if not HAS_PIL:
        return None
    cols = 5
    cw, ch = 164, 178
    rows = max(1, math.ceil(max(1, len(pets)) / cols))
    W = cols * cw + 28
    egg_h = 96 if eggs is not None else 0   # eggs=None: màn túi, không có lò ấp
    H = 96 + rows * ch + egg_h + 20
    img = gradient(W, H, BG_TOP, BG_BOT).convert("RGBA")
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 6], fill=AMBER)
    shadow_text(d, (22, 20), T(title), get_font(28), (255, 255, 255))
    d.text((24, 62), T(f"{len(pets)}/{slots} thú"), font=get_font(15, False), fill=(170, 184, 206))
    coin(d, W - 190, 40, 12)
    d.text((W - 168, 40), f"{short(money)}", font=get_font(20), fill=(253, 227, 120), anchor="lm")
    if not pets:
        d.text((W // 2, 96 + ch // 2), T("Chuồng trống — mua trứng để bắt đầu." if eggs is not None else "Túi trống — thú dư sẽ tự vào đây."), font=get_font(18, False),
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
    if eggs is None:
        return img.convert("RGB")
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
    d.text((70, 108), f"+{short(total)}", font=get_font(30), fill=(253, 227, 120), anchor="lm")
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
        d.text((W - 36, y + 28), f"+{short(gold)}", font=get_font(18), fill=(253, 227, 120), anchor="rm")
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


def gear_guide_image(title, sub, cells):
    """Ảnh hướng dẫn đồ: mỗi ô = (phụ kiện đang mặc {hat, back, aura}, tên, dòng 1, dòng 2) vẽ trên một chú mèo mặc thử."""
    if not HAS_PIL:
        return None
    cols, cw, ch = 3, 230, 215
    W, H = cols * cw + 28, 90 + math.ceil(len(cells) / cols) * ch + 14
    img = gradient(W, H, BG_TOP, BG_BOT).convert("RGBA")
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 6], fill=AMBER)
    shadow_text(d, (22, 18), T(title, 26), get_font(26), (255, 255, 255))
    d.text((24, 58), T(sub), font=get_font(15, False), fill=(170, 184, 206))
    for i, (acc, name, l1, l2) in enumerate(cells):
        x0, y0 = 14 + (i % cols) * cw, 90 + (i // cols) * ch
        rounded(d, [x0 + 4, y0 + 4, x0 + cw - 4, y0 + ch - 4], r=14, fill=mix(BG_BOT, AMBER, 0.08), outline=mix(BG_BOT, AMBER, 0.4), width=2)
        img.alpha_composite(sprite_scaled("meo_muop", 112, acc=acc), (x0 + (cw - 112) // 2, y0 + 10))
        d = ImageDraw.Draw(img)
        d.text((x0 + cw // 2, y0 + 140), T(name, 22), font=fit_font(d, T(name, 22), 15, cw - 20), fill=(255, 255, 255), anchor="mm")
        d.text((x0 + cw // 2, y0 + 165), T(l1, 34), font=fit_font(d, T(l1, 34), 13, cw - 20), fill=AMBER, anchor="mm")
        d.text((x0 + cw // 2, y0 + 188), T(l2, 30), font=get_font(12, False), fill=(170, 184, 206), anchor="mm")
    return img.convert("RGB")


def pet_guide_image(title, sub, cells):
    """Ảnh hướng dẫn kiếm thú: mỗi ô = (mã loài hoặc mã trứng, tên, dòng 1, dòng 2)."""
    if not HAS_PIL:
        return None
    cols, cw, ch = 3, 230, 215
    W, H = cols * cw + 28, 90 + math.ceil(len(cells) / cols) * ch + 14
    img = gradient(W, H, BG_TOP, BG_BOT).convert("RGBA")
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 6], fill=AMBER)
    shadow_text(d, (22, 18), T(title, 26), get_font(26), (255, 255, 255))
    d.text((24, 58), T(sub), font=get_font(15, False), fill=(170, 184, 206))
    for i, (code, name, l1, l2) in enumerate(cells):
        x0, y0 = 14 + (i % cols) * cw, 90 + (i // cols) * ch
        col = RARITY[SPECIES[code]["r"]][1] if code in SPECIES else AMBER
        rounded(d, [x0 + 4, y0 + 4, x0 + cw - 4, y0 + ch - 4], r=14, fill=mix(BG_BOT, col, 0.12), outline=mix(BG_BOT, col, 0.5), width=2)
        if code in SPECIES:
            img.alpha_composite(sprite_scaled(code, 112), (x0 + (cw - 112) // 2, y0 + 10))
            d = ImageDraw.Draw(img)
        else:   # mã trứng
            draw_egg(d, x0 + cw // 2, y0 + 68, 100, EGGS[code]["color"], 1.0, code)
        d.text((x0 + cw // 2, y0 + 140), T(name, 22), font=fit_font(d, T(name, 22), 15, cw - 20), fill=(255, 255, 255), anchor="mm")
        d.text((x0 + cw // 2, y0 + 165), T(l1, 34), font=fit_font(d, T(l1, 34), 13, cw - 20), fill=col, anchor="mm")
        d.text((x0 + cw // 2, y0 + 188), T(l2, 40), font=fit_font(d, T(l2, 40), 12, cw - 20), fill=(170, 184, 206), anchor="mm")
    return img.convert("RGB")


ZOO_PER = 20   # loài mỗi trang của sổ sưu tầm (4 hàng × 5 cột): ảnh đủ to để đọc trên điện thoại


def zoo_codes():
    return sorted(SPECIES, key=lambda c: (RARITY_ORDER.index(SPECIES[c]["r"]), c))


def zoo_image(owned, page=None):
    """owned: tập mã loài đã từng sở hữu. Loài chưa có hiện bóng xám. page (từ 0) = chỉ vẽ ZOO_PER loài của trang đó; None = tất cả."""
    if not HAS_PIL:
        return None
    all_codes = zoo_codes()
    codes = all_codes if page is None else all_codes[page * ZOO_PER:][:ZOO_PER]
    cols, cw, ch = 5, 150, 150
    rows = math.ceil(len(codes) / cols)
    chip_rows = math.ceil(len(RARITY_ORDER) / 5)   # 5 chip/hàng (C-M một hàng như cũ, X-Z hàng thứ hai)
    top = 88 + 32 * chip_rows                       # = 120 khi chỉ có một hàng chip
    W, H = cols * cw + 28, top + rows * ch + 14
    img = gradient(W, H, BG_TOP, BG_BOT).convert("RGBA")
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 6], fill=AMBER)
    have = sum(1 for c in all_codes if c in owned)
    shadow_text(d, (22, 18), T("Bộ sưu tập thú cưng"), get_font(28), (255, 255, 255))
    pg = "" if page is None else f" • trang {page + 1}/{math.ceil(len(all_codes) / ZOO_PER)}"
    d.text((24, 58), T(f"Đã sưu tầm {have}/{len(all_codes)} loài{pg}"), font=get_font(15, False), fill=(170, 184, 206))
    for i, r in enumerate(RARITY_ORDER):
        tot = sum(1 for c in all_codes if SPECIES[c]["r"] == r)
        got = sum(1 for c in all_codes if SPECIES[c]["r"] == r and c in owned)
        rname, rcol, _ = RARITY[r]
        x, y = 24 + (i % 5) * 150, 84 + (i // 5) * 32
        rounded(d, [x, y, x + 136, y + 24], r=12, fill=mix(BG_BOT, rcol, 0.35), outline=rcol, width=2 if got == tot else 1)
        d.text((x + 68, y + 12), T(f"{rname} {got}/{tot}"), font=get_font(13), fill=(255, 255, 255), anchor="mm")
    for i, code in enumerate(codes):
        spec = SPECIES[code]
        rname, rcol, _ = RARITY[spec["r"]]
        x0, y0 = 14 + (i % cols) * cw, top + (i // cols) * ch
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


def top_image(title, subtitle, rows):
    """Bảng xếp hạng dạng ảnh. rows = [(tên, giá trị dạng chữ, mã loài thú mạnh nhất | None, shiny)] đã xếp hạng, tối đa 10."""
    if not HAS_PIL:
        return None
    W, rh = 560, 64
    img = gradient(W, 96 + max(1, len(rows)) * rh + 14, BG_TOP, BG_BOT).convert("RGBA")
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 6], fill=AMBER)
    shadow_text(d, (22, 18), T(title), get_font(26), (255, 255, 255))
    d.text((24, 56), T(subtitle), font=get_font(14, False), fill=(170, 184, 206))
    medal = ((255, 205, 80), (200, 212, 228), (214, 140, 80))
    for i, (name, val, code, shiny) in enumerate(rows):
        y, col = 90 + i * rh, medal[i] if i < 3 else (90, 104, 130)
        rounded(d, [14, y + 3, W - 14, y + rh - 3], r=14, fill=mix(BG_BOT, col, 0.22 if i < 3 else 0.08), outline=mix(BG_BOT, col, 0.7 if i < 3 else 0.25), width=2)
        d.ellipse([26, y + 14, 62, y + 50], fill=col)
        d.text((44, y + 32), str(i + 1), font=get_font(18), fill=INK, anchor="mm")
        if code in SPECIES:
            img.alpha_composite(sprite_scaled(code, 52, shiny), (76, y + 6))
            d = ImageDraw.Draw(img)
        d.text((140, y + rh // 2), T(name, 18), font=fit_font(d, T(name, 18), 18, 250), fill=(255, 255, 255), anchor="lm")
        d.text((W - 28, y + rh // 2), T(val), font=get_font(18), fill=AMBER if i < 3 else (225, 232, 245), anchor="rm")
    if not rows:
        d.text((W // 2, 130), T("Chưa có ai."), font=get_font(18, False), fill=(170, 184, 206), anchor="mm")
    return img.convert("RGB")


# ==========================================
# ĐẤU PET • THÀNH TỰU • CHỢ THÚ (ảnh)
# ==========================================
def _dim(sp):
    """Thú đã gục: phủ tối, giữ nguyên hình."""
    out = Image.alpha_composite(sp, Image.new("RGBA", sp.size, (14, 18, 30, 150)))
    out.putalpha(sp.getchannel("A"))
    return out


def _stars(d, x, y, n, r=6):
    for i in range(n):
        _star5(d, x - i * (2 * r + 2), y, r, SHINY_GOLD, outline=INK)


def _fslot(img, x, y, w, f, enemy):
    """Một ô thú ở màn đấu. f = fighter: sp, name, lv, hp, max, atk, spd, look=(shiny, sao, phụ kiện)."""
    rname, rcol, _ = RARITY[SPECIES[f["sp"]]["r"]]
    dead = f["hp"] <= 0
    d = ImageDraw.Draw(img)
    rounded(d, [x, y, x + w, y + 96], r=14, fill=mix(BG_BOT, rcol, 0.05 if dead else 0.16),
            outline=mix(BG_BOT, rcol, 0.25 if dead else 0.75), width=2)
    shiny, star, acc = f["look"]
    sp = sprite_scaled(f["sp"], 80, shiny, acc)
    img.alpha_composite(_dim(sp) if dead else sp, (x + 8, y + 8))
    d, tx = ImageDraw.Draw(img), x + 98
    nm = T(_plain(f["name"]), 20)
    d.text((tx, y + 10), nm, font=fit_font(d, nm, 17, w - 108 - (14 * star if star > 1 else 0)), fill=(130, 140, 160) if dead else (255, 255, 255))
    if star > 1:
        _stars(d, x + w - 12, y + 18, star)
    d.text((tx, y + 34), T(f"Cấp {f['lv']} • {rname}"), font=get_font(13, False), fill=(110, 120, 140) if dead else rcol)
    bar(d, tx, y + 56, w - 112, 10, max(0.0, f["hp"]) / f["max"], (226, 84, 84) if enemy else (90, 210, 130))
    t = T(f"HP {short(max(0, int(f['hp'])))} • ATK {short(int(f['atk']))} • DEF {short(int(f.get('def', 0)))} • SPD {f['spd']}")
    d.text((tx, y + 72), t, font=fit_font(d, t, 12, w - 108), fill=(190, 200, 218))


STAT_ROWS = (("hp", "HP — máu", (90, 210, 130)), ("atk", "ATK — sức đánh", (255, 120, 90)), ("def", "DEF — phòng thủ", (90, 160, 255)),
             ("spd", "SPD — tốc độ", (255, 205, 80)), ("crit", "Chí mạng", (255, 100, 180)), ("eva", "Né đòn", (160, 120, 255)))


def stat_card(code, lv, title, st, role, mult, mult_all, spd_top, lines=(), shiny=False, star=1, acc=None, xp=None):
    """Thẻ chỉ số chiến đấu. st = combat_stats(); mult = (nhân HP, ATK, DEF...) của hệ thú, mult_all = của mọi hệ.
    Thanh dài = mạnh so với hệ mạnh nhất ở chỉ số đó (cùng cấp, độ hiếm) → nhìn ra vai trò; con số bên phải là chỉ số thật."""
    if not HAS_PIL:
        return None
    W, H = 640, 150 + len(STAT_ROWS) * 44 + 28 + 22 * len(lines)
    img = gradient(W, H, BG_TOP, BG_BOT).convert("RGBA")
    rname, rcol, _ = RARITY[SPECIES[code]["r"]]
    ImageDraw.Draw(img).rectangle([0, 0, W, 6], fill=rcol)
    img.alpha_composite(sprite_scaled(code, 110, shiny, acc), (20, 22))
    d = ImageDraw.Draw(img)
    shadow_text(d, (150, 24), T(_plain(title), 26), get_font(26), (255, 255, 255))
    d.text((152, 66), T(f"{_plain(SPECIES[code]['name'])} • Cấp {lv} • {rname}", 40), font=get_font(16, False), fill=rcol)
    d.text((152, 94), T(f"Vai trò: {_plain(role)}"), font=get_font(16), fill=AMBER)
    for i, (k, lab, col) in enumerate(STAT_ROWS):
        y = 150 + i * 44
        if k in ("crit", "eva"):
            frac, val = st[k] / 0.25, f"{st[k]:.0%}"
        elif k == "spd":
            frac, val = st[k] / spd_top, str(st[k])
        else:
            j = ("hp", "atk", "def").index(k)
            frac, val = mult[j] / max(m[j] for m in mult_all), short(st[k])
        d.text((24, y + 10), T(lab), font=get_font(15), fill=(214, 222, 236), anchor="lm")
        bar(d, 190, y + 3, 330, 14, max(0.04, min(1.0, frac)), col)
        d.text((W - 24, y + 10), T(val), font=get_font(17), fill=(255, 255, 255), anchor="rm")
    for i, ln in enumerate(lines):
        d.text((24, 150 + len(STAT_ROWS) * 44 + 10 + 22 * i), T(_plain(ln), 70), font=get_font(14, False), fill=(170, 184, 206))
    return img.convert("RGB")


def stat_table(rows, title, first, total):
    """Bảng chỉ số nhiều thú. rows = [{id, sp, lv, look=(shiny, sao, phụ kiện), st=combat_stats, role, tag}]; first = thứ tự dòng đầu, total = tổng số thú."""
    if not HAS_PIL:
        return None
    W, RH, X = 960, 68, (340, 440, 530, 615, 690, 765, 860)
    img = gradient(W, 112 + RH * len(rows) + 10, BG_TOP, BG_BOT).convert("RGBA")
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 6], fill=AMBER)
    shadow_text(d, (22, 16), T(_plain(title), 28), get_font(28), (255, 255, 255))
    d.text((24, 54), T(f"Thú {first}–{first + len(rows) - 1} / {total} • xếp theo lực chiến"), font=get_font(14, False), fill=(170, 184, 206))
    for x, h in zip(X[1:], ("HP", "ATK", "DEF", "SPD", "Chí mạng", "Né")):
        d.text((x + 70, 86), T(h), font=get_font(13), fill=AMBER, anchor="rm")
    d.text((340, 86), T("Vai trò"), font=get_font(13), fill=AMBER)
    for i, r in enumerate(rows):
        y = 104 + i * RH
        rname, rcol, _ = RARITY[SPECIES[r["sp"]]["r"]]
        shiny, star, acc = r["look"]
        rounded(d, [14, y, W - 14, y + RH - 6], r=12, fill=mix(BG_BOT, rcol, 0.14), outline=mix(BG_BOT, rcol, 0.6), width=2)
        img.alpha_composite(sprite_scaled(r["sp"], 56, shiny, acc), (22, y + 3))
        d = ImageDraw.Draw(img)
        nm = T(f"#{r['id']} {_plain(SPECIES[r['sp']]['name'])}" + (f" {'★' * star}" if star > 1 else ""), 30)
        d.text((88, y + 12), nm, font=fit_font(d, nm, 16, 250), fill=(255, 255, 255))
        d.text((88, y + 36), T(f"Cấp {r['lv']} • {rname}" + (f" • {r['tag']}" if r["tag"] else "")), font=get_font(12, False), fill=rcol)
        d.text((X[0], y + 31), T(_plain(r["role"])), font=get_font(15), fill=(235, 240, 250), anchor="lm")
        st = r["st"]
        for x, v in zip(X[1:], (short(st["hp"]), short(st["atk"]), short(st["def"]), str(st["spd"]), f"{st['crit']:.0%}", f"{st['eva']:.0%}")):
            d.text((x + 70, y + 31), T(v), font=get_font(16), fill=(255, 255, 255), anchor="rm")
    return img.convert("RGB")


def battle_image(title, sub, left, right, left_label, right_label, verdict=None, boss=None):
    """Màn đấu pet: hai đội đối đầu. left/right = list fighter (hp giảm dần sau trận).
    verdict = (chữ, màu, dòng phụ) → dải kết quả; boss = {sp, name, lv, done} → dải boss ngày."""
    if not HAS_PIL:
        return None
    W, G, cw = 780, 10, 330
    n = max(len(left), len(right), 1)
    H = 104 + n * (96 + G) + (66 if verdict else 0) + (70 if boss else 0) + 8
    img = gradient(W, H, BG_TOP, BG_BOT).convert("RGBA")
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 6], fill=(229, 72, 77))
    shadow_text(d, (22, 18), T(_plain(title), 30), get_font(28), (255, 255, 255))
    d.text((24, 56), T(_plain(sub)), font=get_font(14, False), fill=(170, 184, 206))
    for x0, lab, col, side, enemy in ((20, left_label, (90, 210, 130), left, False), (W - 20 - cw, right_label, (226, 84, 84), right, True)):
        d.text((x0 + 4, 88), T(lab), font=get_font(13), fill=col)
        for i, f in enumerate(side):
            _fslot(img, x0, 104 + i * (96 + G), cw, f, enemy)
        d = ImageDraw.Draw(img)
        if not side:
            d.text((x0 + cw // 2, 104 + 48), T("Chưa có" if not enemy else "Đã vượt hết các ải"), font=get_font(16, False), fill=(130, 144, 168), anchor="mm")
    cy = 104 + (n * (96 + G) - G) // 2
    d.ellipse([W // 2 - 24, cy - 24, W // 2 + 24, cy + 24], fill=mix(BG_BOT, (229, 72, 77), 0.6), outline=(229, 72, 77), width=2)
    d.text((W // 2, cy), "VS", font=get_font(18), fill=(255, 255, 255), anchor="mm")
    y = 104 + n * (96 + G) + 2
    if verdict:
        word, col, info = verdict
        rounded(d, [20, y, W - 20, y + 54], r=14, fill=mix(BG_BOT, col, 0.35), outline=col, width=3)
        d.text((44, y + 27), T(word), font=get_font(28), fill=(255, 255, 255), anchor="lm")
        d.text((W - 44, y + 27), T(info), font=get_font(16, False), fill=(235, 240, 250), anchor="rm")
        y += 66
    if boss:
        rounded(d, [20, y, W - 20, y + 62], r=14, fill=mix(BG_BOT, (176, 110, 255), 0.18), outline=mix(BG_BOT, (176, 110, 255), 0.7), width=2)
        img.alpha_composite(sprite_scaled(boss["sp"], 52), (30, y + 5))
        d = ImageDraw.Draw(img)
        d.text((96, y + 20), T("Boss ngày: " + _plain(boss["name"])), font=get_font(17), fill=(255, 255, 255), anchor="lm")
        d.text((96, y + 43), T(f"Cấp {boss['lv']} • " + ("ĐÃ ĐÁNH hôm nay" if boss["done"] else "chưa đánh hôm nay")), font=get_font(13, False),
               fill=(120, 230, 150) if boss["done"] else AMBER, anchor="lm")
    return img.convert("RGB")


ACH_TITLE = {"hatch": "Nở trứng", "dex": "Số loài trong sổ", "mythic": "Có thú Thần Thoại", "trips": "Chuyến thám hiểm",
             "stage": "Vượt ải Đấu Pet", "wins": "Thắng PvP", "treasure": "Kho báu x2"}
ACH_TIER = ((205, 127, 50), (200, 212, 228), (255, 205, 80))   # đồng • bạc • vàng


def _glyph(d, kind, cx, cy, r, col):
    """Biểu tượng vẽ tay trong huy hiệu thành tựu."""
    w = max(2, r // 6)
    if kind == "hatch":
        d.ellipse([cx - r * .6, cy - r * .75, cx + r * .6, cy + r * .8], fill=col)
        d.line([(cx - r * .55, cy), (cx - r * .25, cy - r * .2), (cx, cy + r * .1), (cx + r * .25, cy - r * .2), (cx + r * .55, cy)], fill=INK, width=w)
    elif kind == "dex":
        d.rectangle([cx - r * .7, cy - r * .6, cx + r * .7, cy + r * .65], fill=col)
        d.line([(cx, cy - r * .6), (cx, cy + r * .65)], fill=INK, width=w)
        for k in (-.25, .05, .35):
            d.line([(cx - r * .5, cy + r * k), (cx - r * .15, cy + r * k)], fill=INK, width=1)
            d.line([(cx + r * .15, cy + r * k), (cx + r * .5, cy + r * k)], fill=INK, width=1)
    elif kind == "mythic":
        _star5(d, cx, cy + 1, r * .85, col, outline=INK)
    elif kind == "trips":
        d.ellipse([cx - r * .75, cy - r * .75, cx + r * .75, cy + r * .75], outline=col, width=w)
        d.polygon([(cx + r * .45, cy - r * .45), (cx + r * .1, cy + r * .1), (cx - r * .1, cy - r * .1)], fill=col)
        d.polygon([(cx - r * .45, cy + r * .45), (cx - r * .1, cy + r * .1), (cx + r * .1, cy - r * .1)], fill=mix(col, INK, 0.5))
    elif kind == "stage":
        d.rectangle([cx - r * .6, cy - r * .1, cx + r * .6, cy + r * .7], fill=col)
        for k in (-.6, -.12, .36):
            d.rectangle([cx + r * k, cy - r * .55, cx + r * (k + .24), cy - r * .1], fill=col)
        d.rectangle([cx - r * .14, cy + r * .2, cx + r * .14, cy + r * .7], fill=INK)
    elif kind == "wins":
        d.line([(cx - r * .65, cy - r * .65), (cx + r * .55, cy + r * .55)], fill=col, width=w + 1)
        d.line([(cx + r * .65, cy - r * .65), (cx - r * .55, cy + r * .55)], fill=col, width=w + 1)
        d.line([(cx - r * .2, cy + r * .2), (cx - r * .55, cy - r * .1)], fill=col, width=w)
        d.line([(cx + r * .2, cy + r * .2), (cx + r * .55, cy - r * .1)], fill=col, width=w)
    else:   # treasure: viên kim cương
        d.polygon([(cx - r * .7, cy - r * .2), (cx - r * .4, cy - r * .7), (cx + r * .4, cy - r * .7), (cx + r * .7, cy - r * .2), (cx, cy + r * .8)], fill=col)
        d.line([(cx - r * .7, cy - r * .2), (cx + r * .7, cy - r * .2)], fill=INK, width=1)
        d.line([(cx - r * .2, cy - r * .2), (cx, cy + r * .8), (cx + r * .2, cy - r * .2)], fill=INK, width=1)


def achievement_image(rows):
    """rows = achievements(u): [{id, have, goal, done, claimed, gold, acc}] — id dạng 'hatch10' (chỉ số + mốc)."""
    if not HAS_PIL:
        return None
    cols, cw, ch = 2, 390, 98
    W, H = cols * cw + 28, 98 + math.ceil(len(rows) / cols) * ch + 14
    img = gradient(W, H, BG_TOP, BG_BOT).convert("RGBA")
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 6], fill=AMBER)
    got = sum(a["claimed"] or a["done"] for a in rows)
    shadow_text(d, (22, 18), T("Thành tựu thú cưng"), get_font(28), (255, 255, 255))
    d.text((24, 58), T(f"Đã đạt {got}/{len(rows)} thành tựu"), font=get_font(15, False), fill=(170, 184, 206))
    bar(d, W - 260, 38, 230, 14, got / max(1, len(rows)), AMBER)
    seen, total = {}, {}
    for a in rows:
        total[a["id"].rstrip("0123456789")] = total.get(a["id"].rstrip("0123456789"), 0) + 1
    for i, a in enumerate(rows):
        m = a["id"].rstrip("0123456789")
        tier = seen.get(m, 0) + (3 - total[m])   # mốc cuối luôn là vàng
        seen[m] = seen.get(m, 0) + 1
        tcol, ok = ACH_TIER[tier], a["done"] or a["claimed"]
        x0, y0 = 14 + (i % cols) * cw, 90 + (i // cols) * ch
        rounded(d, [x0 + 4, y0 + 4, x0 + cw - 4, y0 + ch - 4], r=14, fill=mix(BG_BOT, tcol, 0.16 if ok else 0.05),
                outline=mix(BG_BOT, tcol, 0.85 if ok else 0.25), width=3 if ok else 2)
        bx, by = x0 + 50, y0 + ch // 2
        d.ellipse([bx - 32, by - 32, bx + 32, by + 32], fill=tcol if ok else mix(BG_BOT, tcol, 0.2), outline=mix(tcol, (255, 255, 255), 0.4) if ok else None, width=3)
        _glyph(d, m, bx, by, 24, (255, 255, 255) if ok else mix(BG_BOT, tcol, 0.5))
        t = T(ACH_TITLE[m] + (f" {a['goal']}" if a["goal"] > 1 else ""), 30)
        d.text((x0 + 96, y0 + 16), t, font=fit_font(d, t, 17, 200), fill=(255, 255, 255) if ok else (170, 184, 206))
        bar(d, x0 + 96, y0 + 44, 190, 10, a["have"] / a["goal"], tcol if ok else (90, 104, 130))
        d.text((x0 + 296, y0 + 49), T(f"{short(a['have'])}/{short(a['goal'])}"), font=get_font(13), fill=(214, 222, 236), anchor="lm")
        d.text((x0 + 96, y0 + 66), T(f"{short(a['gold'])} Vàng" + (f" + {a['acc']} phụ kiện" if a["acc"] else "")), font=get_font(13, False), fill=AMBER if ok else (120, 132, 156))
        if a["claimed"]:   # dấu tích xanh
            cx, cy = x0 + cw - 34, y0 + 28
            d.ellipse([cx - 14, cy - 14, cx + 14, cy + 14], fill=(70, 190, 110))
            d.line([(cx - 7, cy), (cx - 2, cy + 6), (cx + 8, cy - 6)], fill=(255, 255, 255), width=3)
        elif a["done"]:
            rounded(d, [x0 + cw - 78, y0 + 14, x0 + cw - 14, y0 + 40], r=13, fill=AMBER)
            d.text((x0 + cw - 46, y0 + 27), "NHẬN", font=get_font(14), fill=INK, anchor="mm")
    return img.convert("RGB")


def market_image(cards, page=1, pages=1, total=0):
    """Chợ thú dạng thẻ. cards = [{n, code, name, lv, look=(shiny, sao, phụ kiện), kind, price, lid, seller, stats=(hp, atk, spd), lines, mine}]."""
    if not HAS_PIL:
        return None
    cols, cw, ch = 3, 270, 312
    W, H = cols * cw + 28, 96 + math.ceil(max(1, len(cards)) / cols) * ch + 14
    img = gradient(W, H, BG_TOP, BG_BOT).convert("RGBA")
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 6], fill=AMBER)
    shadow_text(d, (22, 18), T("Chợ Thú"), get_font(28), (255, 255, 255))
    d.text((24, 58), T(f"{total} tin rao • giá từ thấp đến cao • trang {page}/{pages}"), font=get_font(15, False), fill=(170, 184, 206))
    for i, c in enumerate(cards):
        spec = SPECIES[c["code"]]
        rname, rcol, _ = RARITY[spec["r"]]
        shiny, star, acc = c["look"]
        x0, y0 = 14 + (i % cols) * cw, 90 + (i // cols) * ch
        rounded(d, [x0 + 4, y0 + 4, x0 + cw - 4, y0 + ch - 4], r=16, fill=mix(BG_BOT, rcol, 0.14), outline=SHINY_GOLD if shiny else mix(BG_BOT, rcol, 0.8), width=3 if shiny else 2)
        d.ellipse([x0 + 78, y0 + 118, x0 + cw - 78, y0 + 142], fill=mix(BG_BOT, rcol, 0.3))
        img.alpha_composite(sprite_scaled(c["code"], 110, shiny, acc), (x0 + (cw - 110) // 2, y0 + 28))
        d = ImageDraw.Draw(img)
        d.ellipse([x0 + 14, y0 + 14, x0 + 42, y0 + 42], fill=AMBER)
        d.text((x0 + 28, y0 + 28), str(c["n"]), font=get_font(15), fill=INK, anchor="mm")
        rw = int(text_w(d, T(rname), get_font(12))) + 20
        rounded(d, [x0 + cw - 14 - rw, y0 + 16, x0 + cw - 14, y0 + 38], r=11, fill=mix(BG_BOT, rcol, 0.5), outline=rcol, width=1)
        d.text((x0 + cw - 14 - rw // 2, y0 + 27), T(rname), font=get_font(12), fill=(255, 255, 255), anchor="mm")
        if shiny:
            d.text((x0 + 18, y0 + 52), "SHINY", font=get_font(12), fill=SHINY_GOLD)
        nm = T(c["name"], 22)
        d.text((x0 + cw // 2, y0 + 152), nm, font=fit_font(d, nm, 18, cw - 24), fill=(255, 255, 255), anchor="mm")
        if star > 1:
            _stars(d, x0 + cw // 2 + 7 * (star - 1), y0 + 172, star)
        d.text((x0 + cw // 2, y0 + (190 if star > 1 else 176)), T(f"Cấp {c['lv']} • Hệ {c['kind']}"), font=get_font(13, False), fill=(170, 184, 206), anchor="mm")
        for k, (lab, v, col) in enumerate(zip(("HP", "ATK", "SPD"), c["stats"], ((90, 210, 130), (226, 120, 100), (110, 190, 255)))):
            d.text((x0 + 22 + k * 82, y0 + 208), T(f"{lab} {short(v)}"), font=get_font(13), fill=col, anchor="lm")
        lines = c["lines"][:2] or ["Chưa có chỉ số cộng thêm"]
        for k, ln in enumerate(lines):
            t = T(ln, 40)
            d.text((x0 + cw // 2, y0 + 232 + k * 17), t, font=fit_font(d, t, 12, cw - 24), fill=(120, 230, 150) if c["lines"] else (110, 122, 146), anchor="mm")
        d.rectangle([x0 + 6, y0 + 262, x0 + cw - 6, y0 + 264], fill=mix(BG_BOT, rcol, 0.4))
        d.text((x0 + cw // 2, y0 + 278), T(f"{short(c['price'])} Vàng"), font=get_font(19), fill=AMBER, anchor="mm")
        who = "Tin của bạn" if c["mine"] else T(c["seller"], 16)
        d.text((x0 + cw // 2, y0 + 300), T(f"Mã {c['lid']} • {who}"), font=get_font(11, False), fill=(130, 144, 168), anchor="mm")
    if not cards:
        d.text((W // 2, 160), T("Chưa có ai rao bán. Hãy là người đầu tiên!"), font=get_font(18, False), fill=(170, 184, 206), anchor="mm")
    return img.convert("RGB")


# ==========================================
# CỬA HÀNG TRỨNG • CHO ĂN • THÁM HIỂM (ảnh)
# ==========================================
def egg_shop_image(items, money):
    """items = [(mã trứng, chữ thời gian ấp)] — mỗi thẻ: quả trứng, giá, thời gian ấp, thanh tỉ lệ độ hiếm."""
    if not HAS_PIL:
        return None
    cols, cw, ch = 3, 270, 330
    W, H = cols * cw + 28, 96 + math.ceil(len(items) / cols) * ch + 14
    img = gradient(W, H, BG_TOP, BG_BOT).convert("RGBA")
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 6], fill=(127, 209, 174))
    shadow_text(d, (22, 18), T("Cửa hàng trứng"), get_font(28), (255, 255, 255))
    d.text((24, 58), T(f"Bạn có {short(money)} Vàng • chọn trứng ở menu bên dưới"), font=get_font(15, False), fill=(170, 184, 206))
    for i, (code, dur) in enumerate(items):
        e = EGGS[code]
        col, ok = e["color"], money >= e["cost"]
        x0, y0 = 14 + (i % cols) * cw, 90 + (i // cols) * ch
        rounded(d, [x0 + 4, y0 + 4, x0 + cw - 4, y0 + ch - 4], r=16, fill=mix(BG_BOT, col, 0.14), outline=mix(BG_BOT, col, 0.8), width=2)
        d.ellipse([x0 + 70, y0 + 126, x0 + cw - 70, y0 + 150], fill=mix(BG_BOT, col, 0.3))
        draw_egg(d, x0 + cw // 2, y0 + 82, 108, col, 0.95, code)
        d.text((x0 + cw // 2, y0 + 172), T(e["name"]), font=fit_font(d, T(e["name"]), 19, cw - 24), fill=(255, 255, 255), anchor="mm")
        d.text((x0 + cw // 2, y0 + 198), T(f"{short(e['cost'])} Vàng"), font=get_font(18), fill=AMBER if ok else (226, 120, 100), anchor="mm")
        d.text((x0 + cw // 2, y0 + 220), T(f"Ấp {dur}"), font=get_font(13, False), fill=(170, 184, 206), anchor="mm")
        bx, bw, cur = x0 + 20, cw - 40, 0.0
        for r in RARITY_ORDER:   # thanh tỉ lệ: mỗi hạng một đoạn đúng màu hạng
            w = e["odds"].get(r)
            if w:
                d.rectangle([bx + int(bw * cur / 100), y0 + 238, bx + int(bw * (cur + w) / 100) - 1, y0 + 250], fill=RARITY[r][1])
                cur += w
        for k, (r, w) in enumerate(sorted(e["odds"].items(), key=lambda x: RARITY_ORDER.index(x[0]))):
            lx, ly = x0 + 72, y0 + 264 + k * 17
            d.rectangle([lx, ly - 6, lx + 11, ly + 5], fill=RARITY[r][1])
            d.text((lx + 18, ly), T(f"{RARITY[r][0]} {w}%"), font=get_font(13), fill=(225, 232, 245), anchor="lm")
    return img.convert("RGB")


def _food(d, code, cx, cy, r):
    """Biểu tượng món ăn vẽ tay."""
    if code == "carot":
        d.polygon([(cx - r * .4, cy - r * .5), (cx + r * .4, cy - r * .5), (cx, cy + r * .9)], fill=(240, 130, 40), outline=INK)
        d.ellipse([cx - r * .45, cy - r * .95, cx - r * .05, cy - r * .5], fill=(90, 190, 80))
        d.ellipse([cx + r * .05, cy - r * .95, cx + r * .45, cy - r * .5], fill=(90, 190, 80))
    elif code == "quy":
        d.ellipse([cx - r * .8, cy - r * .8, cx + r * .8, cy + r * .8], fill=(222, 168, 98), outline=INK)
        for ox, oy in ((-.3, -.25), (.25, -.1), (-.05, .35)):
            d.ellipse([cx + r * ox - 4, cy + r * oy - 4, cx + r * ox + 4, cy + r * oy + 4], fill=(110, 66, 40))
    elif code == "ca":
        d.polygon([(cx + r * .45, cy), (cx + r * .95, cy - r * .45), (cx + r * .95, cy + r * .45)], fill=(80, 150, 230), outline=INK)
        d.ellipse([cx - r * .9, cy - r * .5, cx + r * .6, cy + r * .5], fill=(110, 180, 245), outline=INK)
        d.ellipse([cx - r * .6, cy - r * .2, cx - r * .4, cy], fill=INK)
    elif code == "thit":
        d.rectangle([cx + r * .2, cy + r * .1, cx + r * .9, cy + r * .35], fill=(245, 235, 215), outline=INK)
        d.ellipse([cx - r * .9, cy - r * .6, cx + r * .4, cy + r * .6], fill=(170, 90, 50), outline=INK)
    elif code == "banh":
        d.rectangle([cx - r * .8, cy, cx + r * .8, cy + r * .7], fill=(250, 170, 190), outline=INK)
        d.rectangle([cx - r * .8, cy - r * .35, cx + r * .8, cy], fill=(255, 245, 235), outline=INK)
        d.ellipse([cx - 5, cy - r * .7, cx + 5, cy - r * .3], fill=(226, 60, 70))
    elif code == "trai":
        d.ellipse([cx - r * .75, cy - r * .5, cx + r * .75, cy + r * .85], fill=(226, 60, 70), outline=INK)
        d.line([(cx, cy - r * .5), (cx + r * .1, cy - r * .9)], fill=(110, 70, 40), width=3)
        d.ellipse([cx + r * .1, cy - r * .95, cx + r * .55, cy - r * .6], fill=(90, 190, 80))
    elif code == "mat":
        d.rounded_rectangle([cx - r * .6, cy - r * .5, cx + r * .6, cy + r * .85], radius=6, fill=(250, 190, 50), outline=INK)
        d.rectangle([cx - r * .7, cy - r * .85, cx + r * .7, cy - r * .5], fill=(150, 90, 40), outline=INK)
        d.ellipse([cx - r * .25, cy - r * .1, cx + r * .25, cy + r * .4], fill=(255, 230, 130))
    elif code == "keo":
        d.polygon([(cx, cy - r * .9), (cx + r * .75, cy), (cx, cy + r * .9), (cx - r * .75, cy)], fill=(130, 225, 255), outline=INK)
        d.line([(cx - r * .3, cy - r * .2), (cx, cy - r * .5)], fill=(255, 255, 255), width=2)
    else:   # rong: miếng thịt lớn + tia lửa
        d.ellipse([cx - r * .9, cy - r * .6, cx + r * .5, cy + r * .6], fill=(190, 40, 50), outline=(255, 190, 60), width=2)
        d.rectangle([cx + r * .3, cy + r * .1, cx + r * .95, cy + r * .35], fill=(245, 235, 215), outline=INK)
        _star5(d, cx + r * .6, cy - r * .6, r * .35, (255, 200, 60), outline=INK)


def feed_image(pet, foods, money):
    """pet = {code, name, lv, look, xp, need (0 = tối đa), title} | None; foods = [(mã, tên, giá, xp)]."""
    if not HAS_PIL:
        return None
    rows = math.ceil(len(foods) / 3)
    ph = rows * 122 - 8
    W, H = 800, 90 + ph + 16
    img = gradient(W, H, BG_TOP, BG_BOT).convert("RGBA")
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 6], fill=(233, 138, 79))
    shadow_text(d, (22, 18), T("Cho thú ăn"), get_font(28), (255, 255, 255))
    d.text((24, 58), T(f"Bạn có {short(money)} Vàng • chọn thú ở menu rồi bấm món ăn"), font=get_font(15, False), fill=(170, 184, 206))
    rcol = RARITY[SPECIES[pet["code"]]["r"]][1] if pet else (90, 104, 130)
    rounded(d, [20, 90, 300, 90 + ph], r=16, fill=mix(BG_BOT, rcol, 0.14), outline=mix(BG_BOT, rcol, 0.8), width=2)
    if pet:
        d.ellipse([70, 214, 250, 244], fill=mix(BG_BOT, rcol, 0.3))
        img.alpha_composite(sprite_scaled(pet["code"], 150, pet["look"][0], pet["look"][2]), (85, 74 + 40))
        d = ImageDraw.Draw(img)
        d.text((160, 270), T(pet["name"], 22), font=fit_font(d, T(pet["name"], 22), 22, 250), fill=(255, 255, 255), anchor="mm")
        d.text((160, 296), T(f"Cấp {pet['lv']} • {pet['title']}"), font=get_font(14, False), fill=rcol, anchor="mm")
        full = pet["need"] == 0
        bar(d, 40, 316, 240, 12, 1.0 if full else pet["xp"] / pet["need"], (110, 190, 255))
        d.text((160, 344), T("Cấp tối đa" if full else f"Còn {short(pet['need'] - pet['xp'])} XP để lên cấp {pet['lv'] + 1}"), font=get_font(13), fill=AMBER, anchor="mm")
    else:
        d.text((160, 90 + ph // 2), T("Chọn thú ở menu bên dưới"), font=get_font(16, False), fill=(130, 144, 168), anchor="mm")
    for i, (code, name, cost, xp) in enumerate(foods):
        ok = money >= cost
        x0, y0 = 316 + (i % 3) * 156, 90 + (i // 3) * 122
        rounded(d, [x0, y0, x0 + 148, y0 + 114], r=14, fill=mix(BG_BOT, AMBER, 0.1 if ok else 0.03), outline=mix(BG_BOT, AMBER, 0.55 if ok else 0.2), width=2)
        _food(d, code, x0 + 74, y0 + 32, 22)
        nm = T(_plain(name), 18)
        d.text((x0 + 74, y0 + 68), nm, font=fit_font(d, nm, 14, 136), fill=(255, 255, 255) if ok else (120, 132, 156), anchor="mm")
        d.text((x0 + 74, y0 + 87), T(f"+{short(xp)} XP"), font=get_font(13), fill=(120, 230, 150) if ok else (90, 120, 104), anchor="mm")
        d.text((x0 + 74, y0 + 104), T(f"{short(cost)} Vàng"), font=get_font(12), fill=AMBER if ok else (226, 120, 100), anchor="mm")
    return img.convert("RGB")


def explore_image(cards, page, pages, party):
    """cards = [{name, scene, dur, gold, risk, kinds, weather (1 thuận | -1 bất lợi | 0), event, sel}]; party = [(mã thú, (shiny, sao, phụ kiện))] thú sẽ đi."""
    if not HAS_PIL:
        return None
    cols, cw, ch = 3, 270, 262
    W = cols * cw + 28
    H = 96 + math.ceil(max(1, len(cards)) / cols) * ch + (68 if party else 0) + 14
    img = gradient(W, H, BG_TOP, BG_BOT).convert("RGBA")
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 6], fill=(79, 163, 233))
    shadow_text(d, (22, 18), T("Thám hiểm"), get_font(28), (255, 255, 255))
    d.text((24, 58), T(f"Trang {page}/{pages} • thú sẽ đi: {len(party)} • chọn điểm đến ở menu bên dưới"), font=get_font(15, False), fill=(170, 184, 206))
    mask = Image.new("L", (cw - 24, 100), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, cw - 25, 99], radius=10, fill=255)
    for i, c in enumerate(cards):
        x0, y0 = 14 + (i % cols) * cw, 90 + (i // cols) * ch
        sel = c["sel"]
        rounded(d, [x0 + 4, y0 + 4, x0 + cw - 4, y0 + ch - 4], r=16, fill=mix(BG_BOT, AMBER if sel else (79, 163, 233), 0.16),
                outline=AMBER if sel else mix(BG_BOT, (79, 163, 233), 0.6), width=4 if sel else 2)
        img.paste(_scene_bg(c["scene"]).resize((cw - 24, 100)).convert("RGB"), (x0 + 12, y0 + 12), mask)
        d = ImageDraw.Draw(img)
        if sel:
            rounded(d, [x0 + 20, y0 + 20, x0 + 104, y0 + 42], r=11, fill=AMBER)
            d.text((x0 + 62, y0 + 31), "ĐÃ CHỌN", font=get_font(12), fill=INK, anchor="mm")
        nm = T(_plain(c["name"]), 26)
        d.text((x0 + cw // 2, y0 + 130), nm, font=fit_font(d, nm, 18, cw - 24), fill=(255, 255, 255), anchor="mm")
        d.text((x0 + cw // 2, y0 + 154), T(f"{c['dur']} • rủi ro {c['risk']:.0%}"), font=get_font(13, False), fill=(170, 184, 206), anchor="mm")
        d.text((x0 + cw // 2, y0 + 178), T(f"~{short(c['gold'])} Vàng/thú"), font=get_font(16), fill=AMBER, anchor="mm")
        kt = T("Hệ hợp: " + c["kinds"], 40)
        d.text((x0 + cw // 2, y0 + 200), kt, font=fit_font(d, kt, 12, cw - 24), fill=(150, 165, 188), anchor="mm")
        chips = [("Thời tiết thuận", (70, 190, 110))] * (c["weather"] > 0) + [("Thời tiết bất lợi", (226, 84, 84))] * (c["weather"] < 0) + [("Điểm sự kiện", (176, 110, 255))] * c["event"]
        for k, (txt, col) in enumerate(chips):
            w = int(text_w(d, T(txt), get_font(12))) + 16
            cx = x0 + cw // 2 + (0 if len(chips) == 1 else (-1 if k == 0 else 1) * (w // 2 + 4))
            rounded(d, [cx - w // 2, y0 + 218, cx + w // 2, y0 + 238], r=10, fill=mix(BG_BOT, col, 0.45), outline=col, width=1)
            d.text((cx, y0 + 228), T(txt), font=get_font(12), fill=(255, 255, 255), anchor="mm")
    if party:
        y = 96 + math.ceil(max(1, len(cards)) / cols) * ch
        rounded(d, [18, y, W - 18, y + 58], r=14, fill=mix(BG_BOT, AMBER, 0.08), outline=mix(BG_BOT, AMBER, 0.4), width=2)
        d.text((32, y + 29), T("Thú sẽ đi:"), font=get_font(14), fill=AMBER, anchor="lm")
        for k, (code, (shiny, _, acc)) in enumerate(party[:12]):
            img.alpha_composite(sprite_scaled(code, 44, shiny, acc), (130 + k * 50, y + 7))
        d = ImageDraw.Draw(img)
        if len(party) > 12:
            d.text((130 + 12 * 50 + 4, y + 29), T(f"+{len(party) - 12}"), font=get_font(16), fill=(255, 255, 255), anchor="lm")
    return img.convert("RGB")


# ==========================================
# ĐỢT 5 — HOẠT ẢNH GIF (chỉ dịch/phóng sprite_scaled có sẵn trên nền cảnh; không vẽ chân thú cử động)
# ==========================================
ANIM_W, ANIM_H, HORIZON = 400, 220, 150
# cảnh: (trời trên, trời dưới, đất, màu điểm xuyết) — nền phẳng ít màu cho GIF 256 màu
SCENES = {"rung": ((120, 196, 232), (170, 222, 200), (74, 138, 84), (40, 100, 56)),
          "sanho": ((110, 200, 240), (140, 225, 235), (236, 214, 150), (232, 120, 120)),
          "hang": ((58, 52, 92), (86, 76, 128), (70, 64, 96), (150, 220, 255)),
          "tuyet": ((170, 196, 226), (212, 228, 244), (238, 244, 250), (150, 176, 210)),
          "sa": ((240, 190, 120), (250, 214, 150), (222, 180, 110), (190, 140, 80)),
          "lua": ((90, 36, 40), (150, 60, 40), (60, 40, 44), (255, 120, 40)),
          "may": ((150, 190, 245), (200, 224, 250), (236, 242, 252), (255, 255, 255)),
          "dem": ((16, 18, 48), (34, 30, 80), (40, 44, 90), (255, 240, 170))}
_BG = {}
_FX = {"mua": "rain", "bao": "rain", "tuyet": "snow", "saobang": "meteor", "suongmu": "fog", "cauvong": "rainbow", "nguyetthuc": "dark",
       "nang": "sun", "gio": "wind", "nonggat": "heat", "giongset": "storm", "trieu": "wave", "trangram": "moon",
       "binhminh": "dawn", "cucquang": "aurora", "muaphun": "rain"}
# thời tiết → cảnh nền của thẻ !thoitiet (khóa của SCENES)
WSCENE = {"nang": "rung", "mua": "sanho", "suongmu": "hang", "tuyet": "tuyet", "bao": "sanho", "saobang": "dem", "cauvong": "may", "nguyetthuc": "dem",
          "gio": "may", "nonggat": "sa", "giongset": "dem", "trieu": "sanho", "trangram": "dem", "binhminh": "sanho", "cucquang": "tuyet", "muaphun": "rung"}


def _scene_bg(key):
    """Nền cảnh (cache). key lạ → rừng."""
    key = key if key in SCENES else "rung"
    if key not in _BG:
        top, mid, gnd, acc = SCENES[key]
        im = Image.new("RGBA", (ANIM_W, ANIM_H), top + (255,))
        d = ImageDraw.Draw(im)
        d.rectangle([0, 70, ANIM_W, HORIZON], fill=mid)
        d.rectangle([0, HORIZON, ANIM_W, ANIM_H], fill=gnd)
        rng = random.Random(key)
        for _ in range(9):
            x, h = rng.randint(0, ANIM_W), rng.randint(14, 44)
            if key in ("rung", "hang", "lua"):
                d.polygon([(x - h // 3, HORIZON), (x, HORIZON - h), (x + h // 3, HORIZON)], fill=acc)
            elif key in ("may", "tuyet", "sa"):
                d.ellipse([x - h, HORIZON - h // 3, x + h, HORIZON + h // 3], fill=acc if key != "sa" else gnd)
            else:
                d.ellipse([x - 2, 20 + h, x + 2, 24 + h], fill=acc)
        _BG[key] = im
    return _BG[key]


def _weather_fx(f, w, i):
    """Lớp phủ thời tiết w ở khung i (mưa/tuyết/sao băng/sương/cầu vồng/tối); w lạ hoặc nắng → không vẽ."""
    kind = _FX.get(w)
    if not kind:
        return
    d, rng = ImageDraw.Draw(f), random.Random(7)
    if kind in ("rain", "snow"):
        for _ in range(26):
            x, y = rng.randint(0, ANIM_W), rng.randint(0, ANIM_H)
            x, y = (x + i * (6 if kind == "rain" else 3)) % ANIM_W, (y + i * (30 if kind == "rain" else 9)) % ANIM_H
            if kind == "rain":
                d.line([(x, y), (x - 5, y + 12)], fill=(190, 215, 255), width=1)
            else:
                d.ellipse([x - 2, y - 2, x + 2, y + 2], fill=(255, 255, 255))
    elif kind == "meteor":
        for k in range(3):
            x, y = (k * 170 + i * 44) % (ANIM_W + 120) - 40, 12 + k * 34 + (i * 9) % 20
            d.line([(x, y), (x - 44, y - 18)], fill=(255, 240, 170), width=2)
    elif kind == "fog":
        f.alpha_composite(Image.new("RGBA", f.size, (230, 236, 245, 70)))
    elif kind == "rainbow":
        for k, c in enumerate(((255, 80, 80), (255, 190, 60), (250, 240, 90), (90, 210, 110), (90, 170, 255), (170, 110, 255))):
            d.arc([50 + k * 5, 10 + k * 5, 350 - k * 5, 330 - k * 5], 200, 340, fill=c, width=5)
    elif kind in ("sun", "heat", "dawn"):   # mặt trời (tia nhấp nháy theo khung); nóng/bình minh phủ thêm màu ấm
        cx, cy, r = (60, HORIZON - 20, 26) if kind == "dawn" else (330, 40, 22)
        if kind != "sun":
            f.alpha_composite(Image.new("RGBA", f.size, (255, 120, 40, 50) if kind == "heat" else (255, 170, 80, 55)))
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(255, 190, 90) if kind == "dawn" else (255, 230, 110))
        for k in range(8):
            a, n = math.radians(k * 45 + i * 6), r + 12 + i % 3 * 3
            d.line([(cx + math.cos(a) * (r + 4), cy + math.sin(a) * (r + 4)), (cx + math.cos(a) * n, cy + math.sin(a) * n)], fill=(255, 220, 90), width=2)
    elif kind == "wind":
        for _ in range(10):
            x, y = (rng.randint(0, ANIM_W) + i * 38) % (ANIM_W + 40) - 40, rng.randint(10, HORIZON)
            d.line([(x, y), (x + 34, y)], fill=(236, 242, 248), width=1)
            d.arc([x + 28, y - 5, x + 40, y + 5], 270, 90, fill=(236, 242, 248))
    elif kind == "storm":
        _weather_fx(f, "mua", i)
        if i % 3 == 0:   # chớp
            f.alpha_composite(Image.new("RGBA", f.size, (255, 255, 220, 70)))
            d.line([(300, 0), (284, 40), (298, 40), (270, 96)], fill=(255, 240, 120), width=3)
    elif kind == "wave":
        ov = Image.new("RGBA", f.size, (0, 0, 0, 0))
        ImageDraw.Draw(ov).polygon([(x, HORIZON - 10 + 8 * math.sin((x + i * 30) / 28)) for x in range(0, ANIM_W + 1, 10)] + [(ANIM_W, ANIM_H), (0, ANIM_H)], fill=(60, 140, 220, 140))
        f.alpha_composite(ov)
    elif kind == "moon":
        f.alpha_composite(Image.new("RGBA", f.size, (10, 12, 40, 80)))
        d.ellipse([296, 18, 346, 68], fill=(250, 246, 214))
        d.ellipse([308, 32, 318, 42], fill=(226, 220, 184))
        d.ellipse([326, 46, 336, 56], fill=(226, 220, 184))
    elif kind == "aurora":
        f.alpha_composite(Image.new("RGBA", f.size, (8, 14, 40, 90)))
        for k, c in enumerate(((60, 230, 160, 110), (150, 110, 255, 100))):
            ov, y = Image.new("RGBA", f.size, (0, 0, 0, 0)), lambda x, o: o + k * 26 + 14 * math.sin((x + i * 20) / 40 + k)
            ImageDraw.Draw(ov).polygon([(x, y(x, 40)) for x in range(0, ANIM_W + 1, 10)] + [(x, y(x, 90)) for x in range(ANIM_W, -1, -10)], fill=c)
            f.alpha_composite(ov)
    else:
        f.alpha_composite(Image.new("RGBA", f.size, (10, 10, 40, 90)))


def _plain(s):
    """Bỏ emoji (font ảnh không vẽ được): giữ chữ, số, dấu câu thường."""
    return " ".join("".join(c for c in s if ord(c) < 0x2100).split())


def weather_card(code, name, temp, wind, hum, blurb, lines, forecast):
    """Thẻ thời tiết 620x452: cảnh + hiệu ứng, nhiệt độ/gió/độ ẩm, tác động lên vùng, dự báo 4 khối giờ tới. forecast = [(giờ, tên)]; chữ có emoji tự bị lược."""
    if not HAS_PIL:
        return None
    W, H = 620, 452
    img = gradient(W, H, BG_TOP, BG_BOT).convert("RGBA")
    scene = _scene_bg(WSCENE.get(code, "rung")).copy()
    _weather_fx(scene, code, 3)
    img.alpha_composite(scene, (14, 18))
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 6], fill=AMBER)
    d.rectangle([14, 18, 14 + ANIM_W, 18 + ANIM_H], outline=INK, width=3)
    shadow_text(d, (432, 24), T(_plain(name)), get_font(20), (255, 255, 255))
    for k, (lab, val) in enumerate((("Nhiệt độ", f"{temp}°C"), ("Gió", f"{wind} km/h"), ("Độ ẩm", f"{hum}%"))):
        d.text((432, 66 + k * 52), T(lab), font=get_font(14, False), fill=(170, 184, 206))
        d.text((432, 84 + k * 52), T(val), font=get_font(24), fill=(255, 255, 255))
    d.text((14, 252), T(_plain(blurb)), font=get_font(15, False), fill=(210, 220, 236))
    for k, ln in enumerate(lines[:4]):
        d.text((14, 282 + k * 22), T("- " + _plain(ln)), font=get_font(15, False), fill=(255, 220, 130))
    d.text((14, 372), T("Dự báo 12 giờ tới"), font=get_font(14, False), fill=(170, 184, 206))
    for k, (hh, nm) in enumerate(forecast[:4]):
        x = 14 + k * 150
        d.rectangle([x, 392, x + 142, 440], fill=(14, 24, 40), outline=(60, 80, 110))
        d.text((x + 10, 398), T(hh), font=get_font(15), fill=AMBER)
        d.text((x + 10, 418), T(_plain(nm)[:16]), font=get_font(15, False), fill=(255, 255, 255))
    return img.convert("RGB")


def _label(d, xy, s, size, fill):
    f = get_font(size)
    for ox, oy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
        d.text((xy[0] + ox, xy[1] + oy), T(s), font=f, fill=INK, anchor="mm")
    d.text(xy, T(s), font=f, fill=fill, anchor="mm")


def _loot(d, kind, cx, cy):
    """Biểu tượng vật rơi: egg | acc | cookie | shard."""
    if kind == "egg":
        draw_egg(d, cx, cy, 34, (205, 210, 225), 0.8)
    elif kind == "acc":
        d.rectangle([cx - 14, cy - 10, cx + 14, cy + 12], fill=(220, 70, 80), outline=INK)
        d.rectangle([cx - 3, cy - 10, cx + 3, cy + 12], fill=(255, 220, 90))
        d.ellipse([cx - 9, cy - 18, cx, cy - 8], outline=(255, 220, 90), width=2)
        d.ellipse([cx, cy - 18, cx + 9, cy - 8], outline=(255, 220, 90), width=2)
    elif kind == "cookie":
        d.ellipse([cx - 13, cy - 13, cx + 13, cy + 13], fill=(214, 160, 90), outline=INK)
        for ox, oy in ((-5, -4), (4, -6), (1, 5)):
            d.ellipse([cx + ox - 2, cy + oy - 2, cx + ox + 2, cy + oy + 2], fill=(110, 70, 40))
    elif kind == "shard":
        d.polygon([(cx, cy - 15), (cx + 10, cy), (cx, cy + 15), (cx - 10, cy)], fill=(170, 120, 255), outline=INK)
        d.line([(cx, cy - 12), (cx - 3, cy)], fill=(235, 220, 255), width=2)


def _lerp(a, b, t):
    return a + (b - a) * t


def hunt_frames(code, res, shiny=False, acc=None, scene="rung", weather=None):
    """Khung săn thú (14 khung, ~3 giây). res = kết cục ĐÃ ghi vào dữ liệu: {"gold", "drop": egg|acc|cookie|None, "shard": bool, "up": cấp mới | 0}.
    Cảnh: thú chạy nhún tới bụi cỏ → dấu "!" → lao tới, đánh → vật rơi + vàng bay lên (khớp phần thưởng). → (frames, ms)."""
    pet = sprite_scaled(code, 88, shiny, acc)
    xs = (-90, -45, 0, 50, 100, 110, 150, 200, 230, 190, 150, 140, 140, 140)
    bobs = (0, -12, 0, -12, 0, 0, -14, -6, 0, 0, -6, 0, -6, 0)
    bx, foot, frames = 310, 196, []
    for i in range(14):
        f = _scene_bg(scene).copy()
        _weather_fx(f, weather, i)
        d = ImageDraw.Draw(f)
        sx = (i % 2 * 6 - 3) if 3 <= i <= 6 else 0                      # bụi cỏ rung khi thú tới gần
        for ox, oy, r in ((-18, 0, 22), (0, -8, 26), (20, 0, 22)):
            d.ellipse([bx + sx + ox - r, foot - 26 + oy - r // 2, bx + sx + ox + r, foot - 26 + oy + r // 2 + 14], fill=SCENES.get(scene, SCENES["rung"])[3], outline=INK)
        x, top = xs[i], foot - 88 + bobs[i]
        d.ellipse([x + 14, foot - 5, x + 74, foot + 5], fill=(0, 0, 0))
        f.alpha_composite(pet, (x, top))
        d = ImageDraw.Draw(f)
        if 4 <= i <= 6:
            _label(d, (x + 44, top - 10), "!", 30, (255, 90, 80))
        if i in (8, 9):
            _sparkle(d, bx - 30, foot - 50, 24, (255, 255, 255))
            _sparkle(d, bx - 30, foot - 50, 14, (255, 220, 90))
        if i >= 9:
            t = i - 9
            if res["drop"] or res["shard"]:
                if t >= 1:
                    _rays(f, bx, foot - 50 - 12 * t, SHINY_GOLD, n=10, length=90, alpha=50)
                    d = ImageDraw.Draw(f)
                if res["drop"]:
                    _loot(d, res["drop"], bx, foot - 50 - 12 * t)
                if res["shard"]:
                    _loot(d, "shard", bx - 36, foot - 40 - 10 * t)
            else:
                for k in range(3):                                      # không rơi gì: bụi tan
                    d.ellipse([bx - 30 + k * 22 - t * 3, foot - 30 - t * 6, bx - 14 + k * 22 + t * 3, foot - 14 - t * 6], outline=(230, 230, 230))
            _label(d, (x + 44, top - 16 - 4 * t), f"+{short(res['gold'])}", 20, AMBER)
            if res["up"] and i >= 11:
                rounded(d, [110, 8, 290, 40], r=14, fill=(40, 70, 130), outline=SHINY_GOLD, width=2)
                _label(d, (200, 24), f"LÊN CẤP {res['up']}!", 18, (255, 244, 190))
        frames.append(f)
    ms = [130] * 8 + [110, 110, 160, 160, 200, 1200]
    return frames, ms


def reveal_frames(code, banner, shiny=False, acc=None, egg=None, scene="dem", weather=None):
    """Khung lộ diện thú (nở trứng / triệu hồi / lai / nâng sao / gặp thú hoang). egg = mã trứng → trứng rung, nứt, loé sáng rồi mới lộ thú.
    Hạng L/M/Giới Hạn (hoặc Shiny) có tia sáng + lấp lánh. → (frames, ms)"""
    spec = SPECIES[code]
    rcol, tier = RARITY[spec["r"]][1], RARITY_ORDER.index(spec["r"])
    frames, ms = [], []

    def new(i):
        f = _scene_bg(scene).copy()
        _weather_fx(f, weather, i)
        return f, ImageDraw.Draw(f)

    n = 0
    if egg:
        for dx in (0, -4, 4, -6, 6, -8):
            f, d = new(n)
            draw_egg(d, 200 + dx, 110, 120, EGGS.get(egg, {}).get("color", (190, 200, 190)), 1.0 if n >= 3 else 0.8, egg)
            frames.append(f)
            ms.append(110)
            n += 1
    for k, size in enumerate((0, 0, 64, 104, 136, 128, 128, 128, 128, 128)):   # 2 khung loé sáng, rồi thú phóng to + nhún
        f, d = new(n)
        if size:
            if tier >= 3 or shiny:
                _rays(f, 200, 105, SHINY_GOLD if shiny else rcol, n=14, length=300, alpha=40 + 10 * (k % 2))
            f.alpha_composite(sprite_scaled(code, size, shiny, acc), (200 - size // 2, 160 - size - (6 if k % 3 == 0 and k > 4 else 0)))
            d = ImageDraw.Draw(f)
            if tier >= 3 or shiny:
                rng = random.Random(f"{code}{k}")
                for _ in range(5):
                    _sparkle(d, rng.randint(40, 360), rng.randint(20, 150), rng.randint(3, 7), mix(rcol, (255, 255, 255), 0.6))
            if k >= 4:
                _label(d, (200, 178), spec["name"], 20, (255, 255, 255))
                _label(d, (200, 202), banner + (" • SHINY" if shiny else ""), 14, rcol)
        else:
            f.alpha_composite(Image.new("RGBA", f.size, (255, 255, 255, 235 if k == 0 else 130)))
        frames.append(f)
        ms.append(90 if k < 4 else 150)
        n += 1
    ms[-1] = 1500
    return frames, ms


def depart_frames(code, label, shiny=False, acc=None, scene="rung", weather=None):
    """Khung xuất phát thám hiểm: thú chạy nhún từ trái sang phải rồi khuất khỏi cảnh (10 khung). → (frames, ms)"""
    pet, frames = sprite_scaled(code, 88, shiny, acc), []
    for i in range(10):
        f = _scene_bg(scene).copy()
        _weather_fx(f, weather, i)
        x, hop = int(_lerp(20, 420, min(1, i / 8) ** 1.5)), 10 if i % 2 else 0
        ImageDraw.Draw(f).ellipse([x + 14, 191, x + 74, 201], fill=(0, 0, 0))
        f.alpha_composite(pet, (x, 108 - hop))
        _label(ImageDraw.Draw(f), (200, 28), label, 18, (255, 255, 255))
        frames.append(f)
    return frames, [110] * 9 + [700]


def card_bob_frames(code, **kw):
    """Khung thẻ !xem với thú nhún nhẹ: cùng pet_card, chỉ dịch sprite theo y. → (frames, ms)"""
    ys = (0, -3, -6, -3, 0, 0)
    return [pet_card(code, dy=y, **kw) for y in ys], [140] * 6


def gif_bytes(frames, ms):
    """Khung → bytes GIF. Một bảng 256 màu chung cho mọi khung (lấy từ ảnh ghép các khung thu nhỏ), không dither:
    nhỏ file và không nhiễu hạt giữa các khung. Đủ nhỏ để gửi Discord (thường vài trăm KB)."""
    import io
    rgb = [f.convert("RGB") for f in frames]
    w, h = rgb[0].size
    sheet = Image.new("RGB", (w // 2, h // 2 * len(rgb)))
    for k, f in enumerate(rgb):
        sheet.paste(f.resize((w // 2, h // 2)), (0, k * (h // 2)))
    pal = sheet.quantize(256, method=Image.MEDIANCUT)
    q = [f.quantize(palette=pal, dither=0) for f in rgb]
    buf = io.BytesIO()
    q[0].save(buf, "GIF", save_all=True, append_images=q[1:], duration=ms, loop=0, optimize=False)
    return buf.getvalue()
