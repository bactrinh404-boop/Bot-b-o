import discord
from discord.ext import commands, tasks
from discord.ui import View, Select, Button
import random, json, os, asyncio, time, io
from threading import Thread
from flask import Flask

# ==========================================
# [1] CẤU HÌNH SERVER & FLASK (KEEP ALIVE)
# ==========================================
app = Flask('')

@app.route('/')
def home():
    return "Bot Fishing Master Ultimate is Online!"

def run_flask():
    # Render sẽ cấp PORT qua biến môi trường, mặc định 8080 nếu chạy local
    port = int(os.environ.get("PORT", 8080))
    app.run(host='0.0.0.0', port=port)

def keep_alive():
    t = Thread(target=run_flask)
    t.start()

# ==========================================
# [2] CẤU HÌNH BOT & ID
# ==========================================
# Lấy token từ biến môi trường (Bảo mật)
TOKEN = os.getenv('DISCORD_TOKEN') 

# ID các kênh và Admin (Thay đổi nếu cần)
ADMIN_IDS = [ 
    1199996452999532565,
    1329789949372797001
]
TY_GIA_KC = 10000000 
ID_KENH_THONG_BAO = 1359853999976615978
ID_KENH_CA_HIEM = 1391406922674208820
ID_KENH_BACKUP = 1468827017393737901 

# Setup Intents
intents = discord.Intents.default()
intents.message_content = True 
bot = commands.Bot(command_prefix='!', intents=intents, help_command=None)

# ==========================================
# [3] DỮ LIỆU GAME (FULL UPDATE)
# ==========================================
GOLDEN_HOUR = {"active": False, "end_time": 0, "multiplier": 1}
DB_FILE = "fishing_v6_data.json"
CODE_FILE = "giftcodes.json"

data = {} 
codes = {}

# Hệ thống Cần câu (Cập nhật mới nhất)
RODS = {
    1: {"n": "🎋 Cần Tre", "price": 0, "rate": 30},
    2: {"n": "🪵 Cần Gỗ Sồi", "price": 150000, "rate": 45},
    3: {"n": "🎣 Cần Carbon", "price": 1500000, "rate": 60}, 
    4: {"n": "⚙️ Cần Máy Shimano", "price": 8000000, "rate": 75},
    5: {"n": "🔱 Cần Poseidon", "price": 30000000, "rate": 90},
    6: {"n": "🐉 Cần Long Thần", "price": 150000000, "rate": 105},
    7: {"n": "🌌 Cần Hư Vô", "price": 800000000, "rate": 120},
    8: {"n": "☄️ Cần Thiên Thạch", "price": 4000000000, "rate": 135},
    9: {"n": "🧬 Cần Lượng Tử", "price": 15000000000, "rate": 150},
    10: {"n": "⏳ Cần Thời Gian", "price": 80000000000, "rate": 165},
    11: {"n": "⚫ Cần Hố Đen", "price": 400000000000, "rate": 180},
    12: {"n": "👑 Cần Sáng Thế", "price": 1500000000000, "rate": 200},
    13: {"n": "🌌 Cần Tinh Vân", "price": 8000000000000, "rate": 220},
    14: {"n": "💠 Cần Đa Chiều", "price": 40000000000000, "rate": 240},
    15: {"n": "🌀 Cần Vòng Lặp", "price": 150000000000000, "rate": 260},
    16: {"n": "🎭 Cần Ảo Ảnh", "price": 600000000000000, "rate": 280},
    17: {"n": "☀️ Cần Thái Dương", "price": 2500000000000000, "rate": 300},
    18: {"n": "🛸 Cần Alien", "price": 8000000000000000, "rate": 325},
    19: {"n": "🧬 Cần Mã Nguồn", "price": 40000000000000000, "rate": 350},
    20: {"n": "🌠 Cần Vĩnh Hằng", "price": 150000000000000000, "rate": 380},
    21: {"n": "🌋 Cần Tâm Trái Đất", "price": 800000000000000000, "rate": 420},
    22: {"n": "🕉️ Cần Tối Thượng", "price": 4000000000000000000, "rate": 500},
    23: {"n": "👾 Cần Hacker", "price": 20000000000000000000, "rate": 600},
    24: {"n": "📜 Cần Lời Phán Quyết", "price": 100000000000000000000, "rate": 750},
    25: {"n": "♾️ Cần Vô Cực", "price": 999999999999999999999, "rate": 1000},
}

# Hệ thống Địa điểm (Full Map từ bản cập nhật)
LOCATIONS = {
    "ho_lang": {"n": "🌿 Hồ Làng", "price": 0, "diff": 0},
    "song_amazon": {"n": "🐊 Sông Amazon", "price": 2000000, "diff": 15},
    "bien_sau": {"n": "⚓ Biển Sâu", "price": 20000000, "diff": 30},
    "dao_dau_lau": {"n": "☠️ Đảo Đầu Lâu", "price": 100000000, "diff": 45},
    "vuc_tham": {"n": "🌑 Vực Thẳm", "price": 500000000, "diff": 60},
    "thien_ha": {"n": "✨ Dải Ngân Hà", "price": 5000000000, "diff": 75},
    "chan_troi": {"n": "🌅 Chân Trời", "price": 20000000000, "diff": 90},
    "da_vu_tru": {"n": "🌀 Đa Vũ Trụ", "price": 100000000000, "diff": 105},
    "hu_khong": {"n": "🔮 Cõi Hư Không", "price": 500000000000, "diff": 120},
    "chieu_thu_5": {"n": "💠 Chiều Thứ 5", "price": 2000000000000, "diff": 135},
    "khoi_nguyen": {"n": "🕉️ Vùng Khởi Nguyên", "price": 10000000000000, "diff": 150},
    "vung_lo_den": {"n": "🕳️ Vùng Lỗ Đen", "price": 50000000000000, "diff": 165},
    "nghia_dia_sao": {"n": "☄️ Nghĩa Địa Sao", "price": 250000000000000, "diff": 180},
    "cong_vinh_cuu": {"n": "⛩️ Cổng Vĩnh Cửu", "price": 1000000000000000, "diff": 200},
    "dao_ngu_sac": {"n": "🌈 Đảo Ngũ Sắc", "price": 5000000000000000, "diff": 220},
    "vung_dat_chet": {"n": "💀 Vùng Đất Chết", "price": 20000000000000000, "diff": 250},
    "tinh_cau_pha_le": {"n": "💎 Tinh Cầu Pha Lê", "price": 100000000000000000, "diff": 280},
    "su_on_ao": {"n": "🎷 Sự Ồn Ào Vĩnh Hằng", "price": 500000000000000000, "diff": 310},
    "diem_khong": {"n": "📍 Điểm Không", "price": 2000000000000000000, "diff": 350},
    "vuon_dia_dang": {"n": "🍎 Vườn Địa Đàng", "price": 10000000000000000000, "diff": 400},
    "be_ngan_ha": {"n": "🌌 Bể Ngân Hà", "price": 50000000000000000000, "diff": 450},
    "ma_tran_so": {"n": "👾 Ma Trận Số", "price": 200000000000000000000, "diff": 500},
    "tang_dia_nguc": {"n": "🔥 Tầng Địa Ngục 18", "price": 800000000000000000000, "diff": 550},
    "cong_thien_duong": {"n": "☁️ Cổng Thiên Đường", "price": 3000000000000000000000, "diff": 600},
    "dong_thoi_gian": {"n": "⏳ Dòng Thời Gian", "price": 10000000000000000000000, "diff": 650},
    "the_gioi_song_song": {"n": "👯 Thế Giới Song Song", "price": 50000000000000000000000, "diff": 700},
    "vuc_sau_tam_tri": {"n": "🧠 Vực Sâu Tâm Trí", "price": 200000000000000000000000, "diff": 750},
    "tan_cung_vu_tru": {"n": "🚧 Tận Cùng Vũ Trụ", "price": 1000000000000000000000000, "diff": 800},
    "coi_huyen_bi": {"n": "🧙 Cõi Huyền Bí", "price": 5000000000000000000000000, "diff": 900},
}

# Database Cá (Full list từ bản cập nhật)
FISH_DB = [
    {"n": "Cá Rô", "p": 3000, "loc": "ho_lang", "w": 120},
    {"n": "Cá Trê", "p": 4000, "loc": "ho_lang", "w": 90},
    {"n": "Cá Chép", "p": 5000, "loc": "ho_lang", "w": 100},
    {"n": "Tôm Càng Xanh", "p": 8000, "loc": "ho_lang", "w": 80},
    {"n": "🐢 Rùa Vàng", "p": 100000, "loc": "ho_lang", "w": 2},
    {"n": "Cá Piranha", "p": 50000, "loc": "song_amazon", "w": 60},
    {"n": "Lươn Điện", "p": 80000, "loc": "song_amazon", "w": 40},
    {"n": "Cá Sấu", "p": 120000, "loc": "song_amazon", "w": 30},
    {"n": "Cá Hải Tượng", "p": 150000, "loc": "song_amazon", "w": 20},
    {"n": "🐍 Trăn Anaconda", "p": 200000, "loc": "song_amazon", "w": 10},
    {"n": "Sứa Độc", "p": 300000, "loc": "bien_sau", "w": 50},
    {"n": "Cá Ngừ Đại Dương", "p": 500000, "loc": "bien_sau", "w": 40},
    {"n": "Cá Mập Trắng", "p": 1000000, "loc": "bien_sau", "w": 15},
    {"n": "Cá Voi Xanh", "p": 2000000, "loc": "bien_sau", "w": 10},
    {"n": "🦑 Mực Khổng Lồ", "p": 2500000, "loc": "bien_sau", "w": 5},
    {"n": "Cá Xương", "p": 5000000, "loc": "dao_dau_lau", "w": 40},
    {"n": "Rắn Biển Độc", "p": 8000000, "loc": "dao_dau_lau", "w": 30},
    {"n": "Bạch Tuộc Ma", "p": 10000000, "loc": "dao_dau_lau", "w": 20},
    {"n": "Thuyền Trưởng Ma", "p": 30000000, "loc": "dao_dau_lau", "w": 5},
    {"n": "🐙 Thủy Quái Kraken", "p": 50000000, "loc": "dao_dau_lau", "w": 2},
    {"n": "Cá Lồng Đèn", "p": 50000000, "loc": "vuc_tham", "w": 30},
    {"n": "Lươn Vực Sâu", "p": 80000000, "loc": "vuc_tham", "w": 20},
    {"n": "Cá Răng Kiếm", "p": 70000000, "loc": "vuc_tham", "w": 25},
    {"n": "Quái Vật Bóng Tối", "p": 100000000, "loc": "vuc_tham", "w": 10},
    {"n": "🐉 Rồng Bóng Đêm", "p": 200000000, "loc": "vuc_tham", "w": 1},
    {"n": "Cá Tinh Tú", "p": 500000000, "loc": "thien_ha", "w": 40},
    {"n": "Sao Biển Lấp Lánh", "p": 800000000, "loc": "thien_ha", "w": 30},
    {"n": "Cá Voi Vũ Trụ", "p": 1200000000, "loc": "thien_ha", "w": 20},
    {"n": "Phượng Hoàng Lửa", "p": 1500000000, "loc": "thien_ha", "w": 5},
    {"n": "🦄 Kỳ Lân Tinh Tú", "p": 2000000000, "loc": "thien_ha", "w": 2},
    {"n": "Cá Ánh Dương", "p": 2000000000, "loc": "chan_troi", "w": 40},
    {"n": "Mực Cầu Vồng", "p": 4000000000, "loc": "chan_troi", "w": 30},
    {"n": "Cá Bay Ánh Sáng", "p": 6000000000, "loc": "chan_troi", "w": 20},
    {"n": "Rồng Bình Minh", "p": 8000000000, "loc": "chan_troi", "w": 5},
    {"n": "👑 Phượng Hoàng Kim", "p": 10000000000, "loc": "chan_troi", "w": 1},
    {"n": "Cá Gương", "p": 10000000000, "loc": "da_vu_tru", "w": 40},
    {"n": "Cá Song Song", "p": 20000000000, "loc": "da_vu_tru", "w": 30},
    {"n": "Cá Phân Thân", "p": 35000000000, "loc": "da_vu_tru", "w": 20},
    {"n": "Quái Vật Đa Chiều", "p": 45000000000, "loc": "da_vu_tru", "w": 5},
    {"n": "📍 Chúa Tể Không Gian", "p": 50000000000, "loc": "da_vu_tru", "w": 1},
    {"n": "Cá Vô Hình", "p": 50000000000, "loc": "hu_khong", "w": 40},
    {"n": "Linh Hồn Biển", "p": 80000000000, "loc": "hu_khong", "w": 30},
    {"n": "Cá Mắt Ma", "p": 120000000000, "loc": "hu_khong", "w": 20},
    {"n": "Rồng Hư Không", "p": 200000000000, "loc": "hu_khong", "w": 5},
    {"n": "🔮 Thực Thể Hỗn Mang", "p": 250000000000, "loc": "hu_khong", "w": 1},
    {"n": "Cá Hình Khối", "p": 200000000000, "loc": "chieu_thu_5", "w": 40},
    {"n": "Cá Logic", "p": 400000000000, "loc": "chieu_thu_5", "w": 30},
    {"n": "Cá Trừu Tượng", "p": 600000000000, "loc": "chieu_thu_5", "w": 20},
    {"n": "Quái Vật 5 Chiều", "p": 800000000000, "loc": "chieu_thu_5", "w": 5},
    {"n": "📐 Thần Toán Học", "p": 1000000000000, "loc": "chieu_thu_5", "w": 1},
    {"n": "Cá Nguyên Thủy", "p": 1000000000000, "loc": "khoi_nguyen", "w": 40},
    {"n": "Cá Bụi Sao", "p": 2000000000000, "loc": "khoi_nguyen", "w": 30},
    {"n": "Rồng Khai Sinh", "p": 3500000000000, "loc": "khoi_nguyen", "w": 20},
    {"n": "Thần Biển Cả", "p": 4500000000000, "loc": "khoi_nguyen", "w": 5},
    {"n": "💥 Big Bang Fish", "p": 5000000000000, "loc": "khoi_nguyen", "w": 1},
    {"n": "Cá Trọng Lực", "p": 5000000000000, "loc": "vung_lo_den", "w": 40},
    {"n": "Cá Bị Nuốt Chửng", "p": 10000000000000, "loc": "vung_lo_den", "w": 30},
    {"n": "Hào Quang Sự Kiện", "p": 20000000000000, "loc": "vung_lo_den", "w": 20},
    {"n": "Hố Đen Mini", "p": 40000000000000, "loc": "vung_lo_den", "w": 5},
    {"n": "🕳️ Thực Thể Vô Tận", "p": 50000000000000, "loc": "vung_lo_den", "w": 1},
    {"n": "Mảnh Vỡ Sao Băng", "p": 25000000000000, "loc": "nghia_dia_sao", "w": 40},
    {"n": "Cá Hóa Thạch", "p": 50000000000000, "loc": "nghia_dia_sao", "w": 30},
    {"n": "Linh Hồn Tinh Cầu", "p": 100000000000000, "loc": "nghia_dia_sao", "w": 20},
    {"n": "Cá Cảnh Báo", "p": 200000000000000, "loc": "nghia_dia_sao", "w": 5},
    {"n": "💀 Tử Thần Sao", "p": 250000000000000, "loc": "nghia_dia_sao", "w": 1},
    {"n": "Cá Bất Tử", "p": 100000000000000, "loc": "cong_vinh_cuu", "w": 40},
    {"n": "Người Gác Cổng", "p": 250000000000000, "loc": "cong_vinh_cuu", "w": 30},
    {"n": "Cá Thời Gian", "p": 500000000000000, "loc": "cong_vinh_cuu", "w": 20},
    {"n": "Hồn Ma Vĩnh Cửu", "p": 800000000000000, "loc": "cong_vinh_cuu", "w": 5},
    {"n": "⛩️ Hộ Vệ Vĩnh Hằng", "p": 1000000000000000, "loc": "cong_vinh_cuu", "w": 1},
    {"n": "Cá Thất Sắc", "p": 500000000000000, "loc": "dao_ngu_sac", "w": 40},
    {"n": "Cá Lấp Lánh", "p": 1000000000000000, "loc": "dao_ngu_sac", "w": 30},
    {"n": "Mực Neon", "p": 2000000000000000, "loc": "dao_ngu_sac", "w": 20},
    {"n": "Long Ngư Cầu Vồng", "p": 4000000000000000, "loc": "dao_ngu_sac", "w": 5},
    {"n": "🌈 Thiên Long Bảy Màu", "p": 5000000000000000, "loc": "dao_ngu_sac", "w": 1},
    {"n": "Cá Khô Lâu", "p": 2000000000000000, "loc": "vung_dat_chet", "w": 40},
    {"n": "Cá Thối Rữa", "p": 4000000000000000, "loc": "vung_dat_chet", "w": 30},
    {"n": "Linh Hồn Oán Than", "p": 8000000000000000, "loc": "vung_dat_chet", "w": 20},
    {"n": "Cá Phán Xét", "p": 15000000000000000, "loc": "vung_dat_chet", "w": 5},
    {"n": "🐲 Hắc Long Vương", "p": 20000000000000000, "loc": "vung_dat_chet", "w": 1},
    {"n": "Cá Thạch Anh", "p": 10000000000000000, "loc": "tinh_cau_pha_le", "w": 40},
    {"n": "Cá Sapphire", "p": 25000000000000000, "loc": "tinh_cau_pha_le", "w": 30},
    {"n": "Cá Ruby", "p": 50000000000000000, "loc": "tinh_cau_pha_le", "w": 20},
    {"n": "Cá Kim Cương", "p": 80000000000000000, "loc": "tinh_cau_pha_le", "w": 5},
    {"n": "💎 Pha Lê Đế Vương", "p": 100000000000000000, "loc": "tinh_cau_pha_le", "w": 1},
    {"n": "Cá Tần Số", "p": 50000000000000000, "loc": "su_on_ao", "w": 40},
    {"n": "Sóng Âm Biển", "p": 100000000000000000, "loc": "su_on_ao", "w": 30},
    {"n": "Cá Bass Cực Đại", "p": 250000000000000000, "loc": "su_on_ao", "w": 20},
    {"n": "Tiếng Thét Đại Dương", "p": 400000000000000000, "loc": "su_on_ao", "w": 5},
    {"n": "🎷 Jazz Shark", "p": 500000000000000000, "loc": "su_on_ao", "w": 1},
    {"n": "Cá Số 0", "p": 200000000000000000, "loc": "diem_khong", "w": 40},
    {"n": "Hạt Cơ Bản", "p": 500000000000000000, "loc": "diem_khong", "w": 30},
    {"n": "Cá Đóng Băng", "p": 1000000000000000000, "loc": "diem_khong", "w": 20},
    {"n": "Vật Chất Tối", "p": 1500000000000000000, "loc": "diem_khong", "w": 5},
    {"n": "📍 Thực Thể Điểm Không", "p": 2000000000000000000, "loc": "diem_khong", "w": 1},
    {"n": "Cá Thiên Thần", "p": 1000000000000000000, "loc": "vuon_dia_dang", "w": 40},
    {"n": "Trái Cấm Biển", "p": 2500000000000000000, "loc": "vuon_dia_dang", "w": 30},
    {"n": "Cá Hòa Bình", "p": 5000000000000000000, "loc": "vuon_dia_dang", "w": 20},
    {"n": "Thần Rắn Eva", "p": 8000000000000000000, "loc": "vuon_dia_dang", "w": 5},
    {"n": "🍎 Adam's Fish", "p": 10000000000000000000, "loc": "vuon_dia_dang", "w": 1},
    {"n": "Cá Bơi Ngược Sao", "p": 5000000000000000000, "loc": "be_ngan_ha", "w": 40},
    {"n": "Cá Trăng Rằm", "p": 10000000000000000000, "loc": "be_ngan_ha", "w": 30},
    {"n": "Cá Nhật Thực", "p": 25000000000000000000, "loc": "be_ngan_ha", "w": 20},
    {"n": "Tinh Vân Biển", "p": 40000000000000000000, "loc": "be_ngan_ha", "w": 5},
    {"n": "🌌 Chúa Tể Ngân Hà", "p": 50000000000000000000, "loc": "be_ngan_ha", "w": 1},
    {"n": "Cá Binary (0101)", "p": 20000000000000000000, "loc": "ma_tran_so", "w": 40},
    {"n": "Cá Malware", "p": 50000000000000000000, "loc": "ma_tran_so", "w": 30},
    {"n": "Cá Thuật Toán", "p": 100000000000000000000, "loc": "ma_tran_so", "w": 20},
    {"n": "Hacker Fish", "p": 150000000000000000000, "loc": "ma_tran_so", "w": 5},
    {"n": "👾 Virus Hệ Thống", "p": 200000000000000000000, "loc": "ma_tran_so", "w": 1},
    {"n": "Cá Quỷ", "p": 80000000000000000000, "loc": "tang_dia_nguc", "w": 40},
    {"n": "Cá Lửa Ngục", "p": 200000000000000000000, "loc": "tang_dia_nguc", "w": 30},
    {"n": "Diêm Vương Cá", "p": 400000000000000000000, "loc": "tang_dia_nguc", "w": 20},
    {"n": "Rồng Lửa Ngục", "p": 600000000000000000000, "loc": "tang_dia_nguc", "w": 5},
    {"n": "🔥 Satan's Pet", "p": 800000000000000000000, "loc": "tang_dia_nguc", "w": 1},
    {"n": "Cá Mây Trắng", "p": 300000000000000000000, "loc": "cong_thien_duong", "w": 40},
    {"n": "Cá Thánh Ca", "p": 800000000000000000000, "loc": "cong_thien_duong", "w": 30},
    {"n": "Hộ Vệ Thiên Giới", "p": 1500000000000000000000, "loc": "cong_thien_duong", "w": 20},
    {"n": "Cá Cánh Bạc", "p": 2500000000000000000000, "loc": "cong_thien_duong", "w": 5},
    {"n": "☁️ Tổng Lãnh Thiên Thần", "p": 3000000000000000000000, "loc": "cong_thien_duong", "w": 1},
    {"n": "Cá Quá Khứ", "p": 1000000000000000000000, "loc": "dong_thoi_gian", "w": 40},
    {"n": "Cá Hiện Tại", "p": 2500000000000000000000, "loc": "dong_thoi_gian", "w": 30},
    {"n": "Cá Tương Lai", "p": 5000000000000000000000, "loc": "dong_thoi_gian", "w": 20},
    {"n": "Đồng Hồ Cát Biển", "p": 8000000000000000000000, "loc": "dong_thoi_gian", "w": 5},
    {"n": "⏳ Chúa Tể Thời Gian", "p": 10000000000000000000000, "loc": "dong_thoi_gian", "w": 1},
    {"n": "Cá Đối Lập", "p": 5000000000000000000000, "loc": "the_gioi_song_song", "w": 40},
    {"n": "Cá Ngược Đời", "p": 12000000000000000000000, "loc": "the_gioi_song_song", "w": 30},
    {"n": "Bản Sao Của Bạn", "p": 25000000000000000000000, "loc": "the_gioi_song_song", "w": 20},
    {"n": "Thực Thể Song Sinh", "p": 40000000000000000000000, "loc": "the_gioi_song_song", "w": 5},
    {"n": "👯 Đa Nhân Cách Fish", "p": 50000000000000000000000, "loc": "the_gioi_song_song", "w": 1},
    {"n": "Cá Ý Nghĩ", "p": 20000000000000000000000, "loc": "vuc_sau_tam_tri", "w": 40},
    {"n": "Cá Ký Ức", "p": 50000000000000000000000, "loc": "vuc_sau_tam_tri", "w": 30},
    {"n": "Cá Ám Ảnh", "p": 100000000000000000000000, "loc": "vuc_sau_tam_tri", "w": 20},
    {"n": "Cơn Ác Mộng", "p": 150000000000000000000000, "loc": "vuc_sau_tam_tri", "w": 5},
    {"n": "🧠 Thần Thấu Thị", "p": 200000000000000000000000, "loc": "vuc_sau_tam_tri", "w": 1},
    {"n": "Mảnh Vỡ Không Gian", "p": 100000000000000000000000, "loc": "tan_cung_vu_tru", "w": 40},
    {"n": "Cá Ranh Giới", "p": 250000000000000000000000, "loc": "tan_cung_vu_tru", "w": 30},
    {"n": "Hư Vô Thể", "p": 500000000000000000000000, "loc": "tan_cung_vu_tru", "w": 20},
    {"n": "Cá Bức Tường Trắng", "p": 800000000000000000000000, "loc": "tan_cung_vu_tru", "w": 5},
    {"n": "🚧 Bức Tường Planck", "p": 1000000000000000000000000, "loc": "tan_cung_vu_tru", "w": 1},
    {"n": "Cá Phù Thủy", "p": 500000000000000000000000, "loc": "coi_huyen_bi", "w": 40},
    {"n": "Long Ngư Thượng Cổ", "p": 1200000000000000000000000, "loc": "coi_huyen_bi", "w": 30},
    {"n": "Cá Voi Cổ Đại", "p": 2500000000000000000000000, "loc": "coi_huyen_bi", "w": 20},
    {"n": "System Error 404", "p": 4000000000000000000000000, "loc": "coi_huyen_bi", "w": 5},
    {"n": "🧙 Phù Thủy Tối Thượng", "p": 5000000000000000000000000, "loc": "coi_huyen_bi", "w": 1},
]

TITLES = [
    (0, "Ngư Dân Tập Sự"), 
    (1000000, "Người Câu Cá"), 
    (10000000, "Thợ Câu Lành Nghề"),
    (50000000, "Sát Thủ Đại Dương"), 
    (100000000, "Bá Chủ Vùng Nước"),
    (500000000, "Vua Biển Cả"), 
    (2000000000, "Huyền Thoại Biển Xanh"),
    (10000000000, "Poseidon Tái Thế"), 
    (50000000000, "Thần Câu Cá"),
    (100000000000, "Độc Cô Cầu Bại"), 
    (500000000000, "Thống Lĩnh Ngân Hà"),
    (2000000000000, "Kẻ Chinh Phục Vũ Trụ"),
    (10000000000000, "Thực Thể Vũ Trụ"),
    (50000000000000, "Chúa Tể Hố Đen"),
    (200000000000000, "Người Nắm Giữ Sao"),
    (1000000000000000, "Vĩnh Cửu Chân Nhân"),
    (10000000000000000, "Đấng Sáng Tạo"),
    (500000000000000000, "Thần Hủy Diệt"),
    (2000000000000000000, "Chúa Tể Không Gian"),
    (10000000000000000000, "Chúa Tể Thời Gian"),
    (50000000000000000000, "Đa Vũ Trụ Chí Tôn"),
    (500000000000000000000, "Bất Tử"),
    (1000000000000000000000, "Toàn Năng"),
    (100000000000000000000000, "System Admin"), 
]

# ==========================================
# [4] HỆ THỐNG QUẢN LÝ DỮ LIỆU & BACKUP
# ==========================================

def load_local_db():
    """Load dữ liệu từ file local trên máy/render"""
    global data, codes
    if not os.path.exists(DB_FILE):
        with open(DB_FILE, "w") as f: json.dump({}, f)
    if not os.path.exists(CODE_FILE):
        with open(CODE_FILE, "w") as f: json.dump({}, f)

    try:
        with open(DB_FILE, "r") as f: data = json.load(f)
    except: data = {}
    
    try:
        with open(CODE_FILE, "r") as f: codes = json.load(f)
    except: codes = {}
    print("📂 Đã load dữ liệu Local.")

async def load_data_from_discord():
    """Load dữ liệu backup từ kênh Discord khi khởi động"""
    global data
    await bot.wait_until_ready()
    channel = bot.get_channel(ID_KENH_BACKUP)
    if not channel:
        print("❌ Không tìm thấy kênh Backup! Dùng dữ liệu Local.")
        return

    print("☁️ Đang tìm bản backup trên Discord...")
    try:
        # Tìm trong 10 tin nhắn gần nhất
        async for message in channel.history(limit=10):
            if message.attachments:
                for att in message.attachments:
                    if att.filename == "fishing_v6_data.json":
                        content = await att.read()
                        data = json.loads(content.decode('utf-8'))
                        print(f"✅ Đã khôi phục dữ liệu thành công từ Discord! (Users: {len(data)})")
                        return
    except Exception as e:
        print(f"⚠️ Lỗi load data Discord: {e}. Sử dụng dữ liệu hiện tại.")

async def save_system():
    """Lưu dữ liệu xuống local VÀ gửi lên Discord"""
    channel = bot.get_channel(ID_KENH_BACKUP)
    
    # 1. Lưu Local
    try:
        with open(DB_FILE, "w") as f: json.dump(data, f, indent=4)
        with open(CODE_FILE, "w") as f: json.dump(codes, f, indent=4)
    except Exception as e:
        print(f"Lỗi save local: {e}")

    # 2. Backup Discord
    if channel:
        try:
            json_data = json.dumps(data, indent=4, ensure_ascii=False)
            file_bytes = io.BytesIO(json_data.encode('utf-8'))
            file_discord = discord.File(file_bytes, filename="fishing_v6_data.json")
            await channel.send(f"🔄 **Auto Backup:** {time.ctime()} | Users: {len(data)}", file=file_discord)
        except Exception as e:
            print(f"Lỗi backup Discord: {e}")

@tasks.loop(minutes=10)
async def auto_backup():
    await save_system()

def get_user(uid):
    uid = str(uid)
    if uid not in data:
        data[uid] = {
            "name": "Unknown", "money": 0, "kc": 0, "rod": 1,
            "bag": [], "maps": ["ho_lang"], "used_codes": [],
            "luck_end": 0 
        }
    
    # Validate dữ liệu cũ/thiếu
    if "maps" not in data[uid] or not isinstance(data[uid]["maps"], list): 
        data[uid]["maps"] = ["ho_lang"]
    if "kc" not in data[uid]: data[uid]["kc"] = 0
    if "luck_end" not in data[uid]: data[uid]["luck_end"] = 0
    if "rod" not in data[uid]: data[uid]["rod"] = 1
    
    # Ép kiểu cần câu về int để tránh lỗi
    try:
        data[uid]["rod"] = int(data[uid]["rod"])
    except:
        data[uid]["rod"] = 1

    return data[uid]

def get_title(money):
    current_title = "Vô Danh"
    for m, t in TITLES:
        if money >= m: current_title = t
    return current_title

# ==========================================
# [5] GIAO DIỆN (UI) - BUTTONS & SELECT
# ==========================================
class HelpSelect(Select):
    def __init__(self):
        options = [
            discord.SelectOption(label="🔰 Tân Thủ", description="Cách bắt đầu cho người mới", emoji="👶", value="newbie"),
            discord.SelectOption(label="🎣 Kỹ Thuật Câu", description="Tỷ lệ dính cá và độ khó Map", emoji="🐟", value="fishing"),
            discord.SelectOption(label="🛶 Hệ Thống Đảo", description="Danh sách các vùng đất và mã mua", emoji="🗺️", value="maps"),
            discord.SelectOption(label="💰 Kinh Tế & Shop", description="Cần câu, Kim Cương và Bùa", emoji="💵", value="shop"),
            discord.SelectOption(label="🎲 Casino & Giải Trí", description="Cách chơi các Game cá cược", emoji="🎰", value="game"),
            discord.SelectOption(label="👑 Danh Hiệu", description="Các mốc vinh danh đại gia", emoji="🏆", value="title"),
        ]
        super().__init__(placeholder="🔻 Chọn chủ đề bạn muốn tìm hiểu...", min_values=1, max_values=1, options=options)

    async def callback(self, interaction: discord.Interaction):
        val = self.values[0]
        embed = discord.Embed(color=0x3498db)
        if val == "newbie":
            embed.title = "🔰 HƯỚNG DẪN CHO TÂN THỦ"
            embed.description = (
                "Chào mừng bạn đến với **Fishing Master**!\n\n"
                "**• Bước 1:** Sử dụng lệnh `!cau` để bắt đầu câu cá tại Hồ Làng (miễn phí).\n"
                "**• Bước 2:** Sau khi câu được cá, dùng `!banca` để đổi lấy tiền mặt.\n"
                "**• Bước 3:** Dùng tiền để `!muacan` (tăng tỷ lệ dính cá) hoặc `!mua [tên_map]` để đi đến các vùng đất mới với loài cá đắt tiền hơn."
            )
        elif val == "fishing":
            embed.title = "🎣 CƠ CHẾ CÂU CÁ"
            embed.description = (
                "Tỷ lệ thành công = **(Sức mạnh Cần) - (Độ khó Map)**\n\n"
                "• Map càng xa xôi (Vũ trụ, Địa ngục) thì độ khó càng cao.\n"
                "• Nếu Cần yếu hơn Map, tỷ lệ câu trúng sẽ cực thấp (2%).\n"
                "• Dùng **Bùa May Mắn** để tăng tỷ lệ gặp cá hiếm."
            )
        elif val == "maps":
            embed.title = "🗺️ HỆ THỐNG ĐẢO"
            embed.description = "Gõ `!maps` để xem danh sách đầy đủ.\nDùng `!mua [mã]` để mở khóa map mới."
        elif val == "shop":
            embed.title = "💰 SHOP"
            embed.description = "`!muacan`, `!muakc`, `!muabua`"
        elif val == "game":
            embed.title = "🎲 CASINO"
            embed.description = "`!taixiu`, `!baucua`, `!slot`, `!xoso`"
        elif val == "title":
            embed.title = "👑 DANH HIỆU"
            embed.description = "Danh hiệu sẽ tự động cập nhật khi bạn đạt mốc tiền yêu cầu."
        
        await interaction.response.edit_message(embed=embed, view=self.view)

class HelpView(View):
    def __init__(self):
        super().__init__(timeout=120)
        self.add_item(HelpSelect())

class MainView(View):
    def __init__(self, ctx):
        super().__init__(timeout=None)
        self.ctx = ctx

    @discord.ui.button(label="Cửa Hàng", emoji="🛒", style=discord.ButtonStyle.primary, row=0)
    async def shop_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        user_id = str(interaction.user.id)
        u = get_user(user_id)
        embed = discord.Embed(title="🛒 CỬA HÀNG NHANH", color=0xf1c40f)
        
        # Cần câu
        current_rod_id = int(u.get('rod', 1)) 
        next_rod_id = current_rod_id + 1
        if next_rod_id in RODS:
            rod_info = RODS[next_rod_id]
            rod_text = f"🪝 **{rod_info['n']}**\n💰 Giá: {rod_info['price']:,}$"
        else:
            rod_text = "✨ Bạn đã Max Cấp!"
        embed.add_field(name="🎣 Nâng Cấp Cần", value=rod_text, inline=False)

        # Map thông minh
        map_text = ""
        count = 0
        user_maps = u.get('maps', ["ho_lang"])
        for k, v in LOCATIONS.items():
            if k not in user_maps:
                map_text += f"• `{k}`: {v['n']} - 💰 {v['price']:,}$\n"
                count += 1
                if count >= 3: # Chỉ hiện 3 map gợi ý
                    map_text += "...(Gõ `!maps` để xem thêm)"
                    break
        if not map_text: map_text = "✅ Đã sở hữu tất cả!"
        
        embed.add_field(name="🗺️ Map Gợi Ý", value=map_text, inline=False)
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @discord.ui.button(label="Top BXH", emoji="🏆", style=discord.ButtonStyle.primary, row=0)
    async def top_btn(self, interaction, button):
        sorted_users = sorted(data.items(), key=lambda x: x[1]['money'], reverse=True)[:10]
        desc = ""
        for i, (uid, info) in enumerate(sorted_users, 1):
            icon = "🥇" if i==1 else "🥈" if i==2 else "🥉" if i==3 else f"#{i}"
            desc += f"{icon} **{info['name']}**: {info['money']:,}$ - *{get_title(info['money'])}*\n"
        embed = discord.Embed(title="🏆 BẢNG XẾP HẠNG", description=desc, color=0xffd700)
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @discord.ui.button(label="Túi Đồ", emoji="🎒", style=discord.ButtonStyle.secondary, row=1)
    async def bag_btn(self, interaction, button):
        u = get_user(interaction.user.id)
        if not u['bag']: return await interaction.response.send_message("Túi trống!", ephemeral=True)
        count = {}
        for f in u['bag']: count[f['n']] = count.get(f['n'], 0) + 1
        msg = "\n".join([f"🐟 {k} x{v}" for k,v in count.items()])
        if len(msg) > 1900: msg = msg[:1900] + "\n... (Hãy bán bớt)"
        await interaction.response.send_message(embed=discord.Embed(title="🎒 Túi Cá", description=msg), ephemeral=True)

    @discord.ui.button(label="Giải Trí", emoji="🎲", style=discord.ButtonStyle.success, row=1)
    async def game_btn(self, interaction, button):
        msg = "**🎲 GAME CASINO**\n`!taixiu`, `!baucua`, `!xoso`, `!slot`"
        await interaction.response.send_message(embed=discord.Embed(title="🎲 MENU GAME", description=msg, color=0xe91e63), ephemeral=True)

    @discord.ui.button(label="Admin", emoji="🛠️", style=discord.ButtonStyle.danger, row=1)
    async def admin_btn(self, interaction, button):
        if interaction.user.id != ADMIN_ID:
            return await interaction.response.send_message("⛔ Bạn không phải Admin!", ephemeral=True)
        msg = "**🛠️ ADMIN MENU**\n`!giovang`, `!taocode`, `!thongbao`, `!congtien`, `!trutien`, `!setrod`"
        await interaction.response.send_message(msg, ephemeral=True)

# ==========================================
# [6] LỆNH ADMIN (QUẢN TRỊ)
# ==========================================
@bot.command()
async def giovang(ctx, phut: int, he_so: int):
    if ctx.author.id != ADMIN_IDS: return
    GOLDEN_HOUR["active"] = True
    GOLDEN_HOUR["end_time"] = time.time() + (phut * 60)
    GOLDEN_HOUR["multiplier"] = he_so
    msg = f"🌟 **SỰ KIỆN GIỜ VÀNG!**\n⏳ Trong {phut} phút - Nhân {he_so} tiền bán cá!"
    
    channel = bot.get_channel(ID_KENH_THONG_BAO)
    if channel: await channel.send(msg)
    else: await ctx.send(msg)

    await asyncio.sleep(phut * 60)
    if time.time() >= GOLDEN_HOUR["end_time"]:
        GOLDEN_HOUR["active"] = False
        if channel: await channel.send("🛑 **HẾT GIỜ VÀNG!**")

@bot.command()
async def taocode(ctx, ma: str, tien: int, luot: int = 999):
    if ctx.author.id != ADMIN_IDS: return
    codes[ma.upper()] = {"val": tien, "left": luot}
    await save_system()
    await ctx.send(f"✅ Code `{ma.upper()}`: {tien:,}$ ({luot} lượt)")

@bot.command()
async def thongbao(ctx, *, noidung: str):
    if ctx.author.id != ADMIN_IDS: return
    channel = bot.get_channel(ID_KENH_THONG_BAO)
    if channel:
        embed = discord.Embed(title="📢 THÔNG BÁO", description=noidung, color=0xe74c3c)
        embed.set_footer(text=f"Admin: {ctx.author.name}")
        # Quan trọng: allowed_mentions=discord.AllowedMentions.none() để KHÔNG ping everyone dù có tag
        await channel.send(embed=embed, allowed_mentions=discord.AllowedMentions.none()) 
        await ctx.send("✅ Đã gửi (Không ping everyone).")
    else: await ctx.send("❌ Không tìm thấy kênh thông báo.")

@bot.command()
async def congtien(ctx, member: discord.Member, amount: int):
    if ctx.author.id != ADMIN_IDS: return
    u = get_user(member.id)
    u['money'] += amount
    await save_system()
    await ctx.send(f"✅ Đã cộng **{amount:,}$** cho {member.name}")

@bot.command()
async def trutien(ctx, member: discord.Member, amount: int):
    if ctx.author.id != ADMIN_IDS: return
    u = get_user(member.id)
    u['money'] -= amount
    if u['money'] < 0: u['money'] = 0
    await save_system()
    await ctx.send(f"✅ Đã trừ **{amount:,}$** của {member.name}")

@bot.command()
async def setrod(ctx, member: discord.Member, rod_lvl: int):
    if ctx.author.id != ADMIN_IDS: return
    u = get_user(member.id)
    u['rod'] = rod_lvl
    await save_system()
    await ctx.send(f"✅ Đã set cần cấp {rod_lvl} cho {member.name}")

@bot.command()
async def check(ctx, member: discord.Member):
    if ctx.author.id != ADMIN_IDS: return
    u = get_user(member.id)
    msg = f"👤 **{member.name}**\n💰 Tiền: {u['money']:,}\n🎣 Cần: {u['rod']}\n🗺️ Maps: {len(u['maps'])}"
    await ctx.send(msg)

@bot.command()
async def reset(ctx, member: discord.Member):
    if ctx.author.id != ADMIN_IDS: return
    if str(member.id) in data:
        del data[str(member.id)]
        await save_system()
        await ctx.send(f"✅ Đã reset tài khoản {member.name}")

# ==========================================
# [7] LỆNH NGƯỜI CHƠI (GAMEPLAY)
# ==========================================
@bot.command()
async def menu(ctx):
    u = get_user(ctx.author.id) 
    u['name'] = ctx.author.name 
    rod_id = int(u.get('rod', 1)) 
    rod_info = RODS.get(rod_id, {"n": f"Cần Cấp {rod_id}"})
    
    embed = discord.Embed(title="🎣 FISHING MASTER", color=0x2ecc71)
    if ctx.author.display_avatar:
        embed.set_thumbnail(url=ctx.author.display_avatar.url)

    embed.add_field(name="👤 Hồ Sơ", value=f"💵 Tiền: **{u['money']:,}$**\n💎 KC: **{u['kc']:,}**\n🎣 Cần: **{rod_info['n']}**", inline=True)
    embed.add_field(name="🏆 Danh Hiệu", value=f"**{get_title(u['money'])}**", inline=True)

    if GOLDEN_HOUR["active"]:
        embed.add_field(name="🌟 SỰ KIỆN", value=f"🔥 **X{GOLDEN_HOUR['multiplier']}** giá trị cá bán ra!", inline=False)

    embed.set_footer(text="Chọn nút bên dưới 👇")
    await ctx.send(embed=embed, view=MainView(ctx))

@bot.command()
async def help(ctx):
    embed = discord.Embed(title="📖 CẨM NANG NGƯ DÂN", description="Chọn chủ đề bên dưới:", color=0x00a8ff)
    await ctx.send(embed=embed, view=HelpView())

@bot.command()
async def cau(ctx, noi: str = "ho_lang"):
    u = get_user(ctx.author.id)
    loc = noi.lower()
    if loc not in LOCATIONS: return await ctx.send("❌ Sai tên map! Gõ `!maps` để xem list.")
    if loc not in u['maps']: return await ctx.send(f"🔒 Bạn chưa mua map `{loc}`!")

    rod_power = RODS.get(int(u['rod']), {"rate": 0})['rate']
    map_diff = LOCATIONS[loc]['diff']

    # Logic: Nếu cần yếu hơn map -> Tỷ lệ cực thấp
    if rod_power < map_diff:
        chance = 2 
    else:
        chance = rod_power - map_diff

    # Giới hạn tỷ lệ max 90%
    if chance > 90: chance = 90
    if chance < 1: chance = 1

    pool = [f for f in FISH_DB if f['loc'] == loc]
    if not pool: pool = [{"n": "Cá Bí Ẩn", "p": 1000, "loc": loc, "w": 100}]

    roll = random.randint(1, 100)
    if roll <= chance:
        weights = [f['w'] for f in pool]
        is_lucky = False
        if time.time() < u['luck_end']:
            is_lucky = True
            weights = [w * 2 if w <= 5 else w for w in weights] 

        ca = random.choices(pool, weights=weights, k=1)[0]
        u['bag'].append({"n": ca['n'], "p": ca['p']})
        await save_system() # Lưu ngay khi câu được
        
        msg = f"🎣 Dính! Bạn câu được **{ca['n']}** tại {LOCATIONS[loc]['n']}"
        if is_lucky: msg += " | 🔮 Lucky"
        
        # Thông báo cá hiếm (tỷ lệ <= 2)
        if ca.get('w', 100) <= 2: 
             channel = bot.get_channel(ID_KENH_CA_HIEM)
             if channel:
                 await channel.send(embed=discord.Embed(title="🌟 HÀNG KHỦNG!", description=f"{ctx.author.name} câu được **{ca['n']}** ({ca['p']:,}$)", color=0x9b59b6))
        await ctx.send(msg)
    else:
        await ctx.send(f"💨 Hụt rồi! (Tỷ lệ: {chance}%) - Cần nâng cấp cần!")

@bot.command()
async def banca(ctx):
    u = get_user(ctx.author.id)
    if not u['bag']: return await ctx.send("🎒 Túi trống!")
    total = sum(item['p'] for item in u['bag'])
    if GOLDEN_HOUR["active"]: total *= GOLDEN_HOUR["multiplier"]
    u['money'] += int(total)
    count = len(u['bag'])
    u['bag'] = []
    await save_system()
    await ctx.send(f"💰 Bán {count} cá nhận **{total:,}$**")

@bot.command()
async def maps(ctx):
    u = get_user(ctx.author.id)
    user_maps = u.get('maps', [])
    chunks = []
    temp = "**🗺️ DANH SÁCH BẢN ĐỒ**\n"
    for k, v in LOCATIONS.items():
        status = "✅" if k in user_maps else f"💰 {v['price']:,}$"
        line = f"`{k}` : {v['n']} ({status})\n"
        if len(temp) + len(line) > 1900:
            chunks.append(temp)
            temp = line
        else:
            temp += line
    chunks.append(temp)
    for chunk in chunks:
        await ctx.send(embed=discord.Embed(description=chunk, color=0x3498db))

@bot.command()
async def mua(ctx, item: str = None):
    if not item: return await ctx.send("Gõ `!mua [mã_map]` (Xem mã trong `!maps`)")
    u = get_user(ctx.author.id)
    item = item.lower()
    if item in LOCATIONS:
        info = LOCATIONS[item]
        if item in u['maps']: return await ctx.send("✅ Đã có map này!")
        if u['money'] < info['price']: return await ctx.send("❌ Không đủ tiền!")
        u['money'] -= info['price']
        u['maps'].append(item)
        await save_system()
        await ctx.send(f"🗺️ Mua thành công **{info['n']}**!")
    else: await ctx.send("❌ Không tìm thấy map.")

@bot.command()
async def muacan(ctx):
    u = get_user(ctx.author.id)
    next_lvl = int(u['rod']) + 1
    if next_lvl not in RODS: return await ctx.send("🔥 Max cấp!")
    info = RODS[next_lvl]
    if u['money'] < info['price']: return await ctx.send(f"❌ Cần **{info['price']:,}$**")
    u['money'] -= info['price']
    u['rod'] = next_lvl
    await save_system()
    await ctx.send(f"🆙 Lên cấp **{info['n']}**!")

@bot.command()
async def muakc(ctx, soluong: int):
    if soluong <= 0: return
    u = get_user(ctx.author.id)
    chi_phi = soluong * TY_GIA_KC
    if u['money'] < chi_phi: return await ctx.send(f"❌ Cần {chi_phi:,}$")
    u['money'] -= chi_phi
    u['kc'] += soluong
    await save_system()
    await ctx.send(f"💎 Đã mua {soluong} KC.")

@bot.command()
async def muabua(ctx, soluong: int = 1):
    u = get_user(ctx.author.id)
    chi_phi = soluong
    add_time = soluong * 300
    if u['luck_end'] > time.time(): u['luck_end'] += add_time
    else: u['luck_end'] = time.time() + add_time
    await save_system()
    await ctx.send(f"🔮 Đã mua bùa may mắn {soluong * 5} phút.")

@bot.command()
async def code(ctx, ma: str):
    u = get_user(ctx.author.id)
    ma = ma.upper()
    if ma in codes and codes[ma]['left'] > 0 and ma not in u['used_codes']:
        val = codes[ma]['val']
        u['money'] += val
        u['used_codes'].append(ma)
        codes[ma]['left'] -= 1
        await save_system()
        await ctx.send(f"🎉 Nhận **{val:,}$**")
    else: await ctx.send("❌ Code lỗi hoặc đã dùng.")

@bot.command()
async def pay(ctx, member: discord.Member, amount: int):
    if amount <= 0: return await ctx.send("❌ Số tiền phải lớn hơn 0!")
    sender = get_user(ctx.author.id)      
    receiver = get_user(member.id)        
    
    if sender['money'] < amount:
        return await ctx.send(f"❌ Bạn không đủ tiền! Bạn chỉ có **{sender['money']:,}$**.")
    
    sender['money'] -= amount
    receiver['money'] += amount
    await save_system()
    await ctx.send(f"💸 Đã chuyển **{amount:,}$** cho {member.mention}")

@pay.error
async def pay_error(ctx, error):
    if isinstance(error, commands.MissingRequiredArgument):
        await ctx.send("⚠️ Cú pháp: `!pay @user [số tiền]`")
    elif isinstance(error, commands.BadArgument):
        await ctx.send("⚠️ Không tìm thấy người dùng hoặc số tiền không hợp lệ!")

# ==========================================
# [8] GAME CỜ BẠC (MINI GAMES)
# ==========================================
@bot.command()
async def taixiu(ctx, cuoc: int, chon: str):
    u = get_user(ctx.author.id)
    if cuoc <= 0 or u['money'] < cuoc: return await ctx.send("❌ Tiền không hợp lệ.")
    chon = chon.lower()
    if chon not in ["tai", "xiu"]: return await ctx.send("❌ Chọn tai/xiu")
    d1, d2, d3 = random.randint(1,6), random.randint(1,6), random.randint(1,6)
    tong = d1+d2+d3
    kq = "tai" if tong >= 11 else "xiu"
    u['money'] -= cuoc
    embed = discord.Embed(title=f"🎲 {tong} ĐIỂM ({d1},{d2},{d3})", description=f"Kết quả: **{kq.upper()}**")
    if chon == kq:
        u['money'] += cuoc * 2
        embed.color = 0x2ecc71
        embed.add_field(name="WIN", value=f"+{cuoc:,}$")
    else:
        embed.color = 0xe74c3c
        embed.add_field(name="LOSE", value=f"-{cuoc:,}$")
    await save_system()
    await ctx.send(embed=embed)

@bot.command()
async def slot(ctx, cuoc: int):
    u = get_user(ctx.author.id)
    if cuoc <= 0 or u['money'] < cuoc: return await ctx.send("❌ Tiền không hợp lệ.")
    u['money'] -= cuoc
    icons = ["🍒", "🔔", "💎", "7️⃣", "🍇"]
    a, b, c = random.choice(icons), random.choice(icons), random.choice(icons)
    embed = discord.Embed(title="🎰 SLOT", description=f"| {a} | {b} | {c} |")
    win = 0
    if a==b==c: win = cuoc * 10 
    elif a==b or b==c or a==c: win = cuoc * 2
    if win > 0:
        u['money'] += win
        embed.color = 0xf1c40f
        embed.add_field(name="WIN", value=f"+{win:,}$")
    else:
        embed.color = 0x95a5a6
        embed.add_field(name="LOSE", value="Chúc may mắn")
    await save_system()
    await ctx.send(embed=embed)

@bot.command()
async def baucua(ctx, cuoc: int, chon: str):
    u = get_user(ctx.author.id)
    valid = ["nai", "bau", "ga", "ca", "cua", "tom"]
    map_emoji = {"nai":"🦌", "bau":"🎃", "ga":"🐓", "ca":"🐟", "cua":"🦀", "tom":"🦐"}
    chon = chon.lower()
    if cuoc <= 0 or u['money'] < cuoc: return await ctx.send("❌ Tiền không hợp lệ.")
    if chon not in valid: return await ctx.send(f"❌ Chọn: {', '.join(valid)}")
    u['money'] -= cuoc
    dice = [random.choice(valid) for _ in range(3)]
    hits = dice.count(chon)
    embed = discord.Embed(title="🎍 BẦU CUA", description=f"Ra: {' '.join([map_emoji[x] for x in dice])}")
    if hits > 0:
        win = cuoc + (cuoc * hits)
        u['money'] += win
        embed.color = 0x2ecc71
        embed.add_field(name="THẮNG", value=f"Về {hits} con {map_emoji[chon]} (+{win:,}$)")
    else:
        embed.color = 0xe74c3c
        embed.add_field(name="THUA", value=f"Mất {cuoc:,}$")
    await save_system()
    await ctx.send(embed=embed)

@bot.command()
async def xoso(ctx, cuoc: int, so: int):
    u = get_user(ctx.author.id)
    if cuoc <= 0 or u['money'] < cuoc: return await ctx.send("❌ Tiền không hợp lệ.")
    if not (0 <= so <= 99): return await ctx.send("❌ Chọn số 00-99")
    u['money'] -= cuoc
    kq = random.randint(0, 99)
    embed = discord.Embed(title="🎰 XỔ SỐ", description=f"Bạn chọn: {so} | Kết quả: {kq}")
    if so == kq:
        win = cuoc * 70
        u['money'] += win
        embed.color = 0xf1c40f
        embed.add_field(name="TRÚNG ĐỘC ĐẮC!", value=f"+{win:,}$")
        c = bot.get_channel(ID_KENH_THONG_BAO)
        if c: await c.send(f"📢 **{ctx.author.name}** vừa trúng xổ số **{win:,}$**!")
    else:
        embed.color = 0x34495e
        embed.add_field(name="Tạch lô", value="Chúc may mắn lần sau")
    await save_system()
    await ctx.send(embed=embed)

# ==========================================
# [9] CHẠY BOT
# ==========================================

@bot.event
async def setup_hook():
    # Load extension nếu bạn có file fun_commands.py
    try:
        await bot.load_extension("fun_commands")
        print("✅ Đã load thành công Extension")
    except Exception as e:
        print(f"⚠️ Không tìm thấy hoặc lỗi extension fun_commands (Có thể bỏ qua): {e}")

@bot.event
async def on_ready():
    print(f'✅ Bot đã đăng nhập: {bot.user}')
    
    # 1. Load dữ liệu từ Local
    load_local_db()
    
    # 2. Thử đè bằng dữ liệu Discord (Nếu có bản mới hơn)
    await load_data_from_discord()
    
    # 3. Bắt đầu vòng lặp backup
    if not auto_backup.is_running():
        auto_backup.start()
        print("✅ Đã bật Auto Backup")
        
    try:
        await bot.change_presence(activity=discord.Game(name="!menu or !help | Fishing V6"))
    except: pass

if __name__ == "__main__":
    if not TOKEN:
        print("❌ Lỗi: Chưa có DISCORD_TOKEN trong Environment Variable!")
    else:
        keep_alive() # Chạy Flask
        try:
            bot.run(TOKEN)
        except Exception as e:
            print(f"Lỗi khởi động: {e}")
