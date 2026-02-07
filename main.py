import discord
from discord.ext import commands, tasks
from discord.ui import View, Select, Button
import random, json, os, asyncio, time, io
from threading import Thread
from flask import Flask

# ==========================================
# [1] CẤU HÌNH SERVER & FLASK
# ==========================================
app = Flask('')

@app.route('/')
def home():
    return "Bot Fishing Master Ultimate V8 is Online!"

def run_flask():
    port = int(os.environ.get("PORT", 8080))
    app.run(host='0.0.0.0', port=port)

def keep_alive():
    t = Thread(target=run_flask)
    t.start()

# ==========================================
# [2] CẤU HÌNH BOT
# ==========================================
TOKEN = os.getenv('DISCORD_TOKEN') 

ADMIN_IDS = [
    1199996452999532565,  
    1329789949372797001,
    1437696600918196256
]

TY_GIA_KC = 10000000 
ID_KENH_THONG_BAO = 1359853999976615978
ID_KENH_CA_HIEM = 1391406922674208820
ID_KENH_BACKUP = 1468827017393737901 

intents = discord.Intents.default()
intents.message_content = True 
bot = commands.Bot(command_prefix='!', intents=intents, help_command=None)

# ==========================================
# [3] DỮ LIỆU GAME (FULL 50 RODS - 54 MAPS - ALL FISH)
# ==========================================
GOLDEN_HOUR = {"active": False, "end_time": 0, "multiplier": 1}
DB_FILE = "fishing_v6_data.json"
CODE_FILE = "giftcodes.json"

data = {} 
codes = {}

# --- FULL 50 CẦN CÂU ---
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
    26: {"n": "⚡ Cần Hủy Diệt", "price": 50000000000000000000000, "rate": 1150},
    27: {"n": "🛠️ Cần Đấng Sáng Tạo", "price": 200000000000000000000000, "rate": 1350},
    28: {"n": "🌌 Cần Đa Vũ Trụ", "price": 1000000000000000000000000, "rate": 1600},
    29: {"n": "⚜️ Cần Omnipotent", "price": 50000000000000000000000000, "rate": 1900},
    30: {"n": "🏁 Cần The End", "price": 9000000000000000000000000000, "rate": 2300},
    # 20 Cần Mới (Siêu Cấp)
    31: {"n": "🪐 Cần Hành Tinh", "price": 50000000000000000000000000000, "rate": 2600},
    32: {"n": "☄️ Cần Siêu Tân Tinh", "price": 200000000000000000000000000000, "rate": 2900},
    33: {"n": "🔮 Cần Tiên Tri", "price": 800000000000000000000000000000, "rate": 3200},
    34: {"n": "🛡️ Cần Hộ Mệnh", "price": 3000000000000000000000000000000, "rate": 3500},
    35: {"n": "🎭 Cần Nhân Bản", "price": 10000000000000000000000000000000, "rate": 3800},
    36: {"n": "🕹️ Cần Glitch", "price": 50000000000000000000000000000000, "rate": 4200},
    37: {"n": "🧬 Cần DNA Vũ Trụ", "price": 200000000000000000000000000000000, "rate": 4600},
    38: {"n": "⛓️ Cần Phong Ấn", "price": 800000000000000000000000000000000, "rate": 5000},
    39: {"n": "🗝️ Cần Chìa Khóa Vàng", "price": 3000000000000000000000000000000000, "rate": 5400},
    40: {"n": "🗄️ Cần Database", "price": 10000000000000000000000000000000000, "rate": 5800},
    41: {"n": "💻 Cần Lập Trình Viên", "price": 50000000000000000000000000000000000, "rate": 6300},
    42: {"n": "🤖 Cần AI Siêu Việt", "price": 200000000000000000000000000000000000, "rate": 6800},
    43: {"n": "☁️ Cần Cloud Server", "price": 800000000000000000000000000000000000, "rate": 7300},
    44: {"n": "🐍 Cần Python", "price": 3000000000000000000000000000000000000, "rate": 7800},
    45: {"n": "🐧 Cần Linux", "price": 10000000000000000000000000000000000000, "rate": 8300},
    46: {"n": "📡 Cần Mạng Lưới", "price": 50000000000000000000000000000000000000, "rate": 8800},
    47: {"n": "👑 Cần Admin", "price": 200000000000000000000000000000000000000, "rate": 9300},
    48: {"n": "🔨 Cần Ban Hammer", "price": 800000000000000000000000000000000000000, "rate": 9800},
    49: {"n": "🌌 Cần Overlord", "price": 5000000000000000000000000000000000000000, "rate": 10500},
    50: {"n": "💠 Cần Source Code", "price": 9999999999999999999999999999999999999999, "rate": 12000},
}

# --- FULL DANH SÁCH BẢN ĐỒ (CŨ + 20 MỚI) ---
LOCATIONS = {
    # 34 Map Cũ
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
    "vung_chan_khong": {"n": "🌑 Vùng Chân Không", "price": 20000000000000000000000000, "diff": 1050},
    "dai_duong_luong_tu": {"n": "⚛️ Đại Dương Lượng Tử", "price": 100000000000000000000000000, "diff": 1250},
    "the_gioi_gia_lap": {"n": "🧬 Thế Giới Giả Lập", "price": 800000000000000000000000000, "diff": 1500},
    "coi_niet_ban": {"n": "☸️ Cõi Niết Bàn", "price": 5000000000000000000000000000, "diff": 1800},
    "diem_ky_di": {"n": "⬛ Điểm Kỳ Dị Cuối Cùng", "price": 90000000000000000000000000000, "diff": 2200},
    
    # 20 MAP MỚI
    "vung_ngoai_le": {"n": "🚫 Vùng Ngoại Lệ", "price": 200000000000000000000000000000, "diff": 2500},
    "khe_nut_khong_gian": {"n": "⚡ Khe Nứt Không Gian", "price": 500000000000000000000000000000, "diff": 2800},
    "the_gioi_guong": {"n": "🪞 Thế Giới Gương", "price": 1000000000000000000000000000000, "diff": 3100},
    "lanh_dia_chua": {"n": "🏛️ Lãnh Địa Của Chúa", "price": 5000000000000000000000000000000, "diff": 3400},
    "thu_vien_akasha": {"n": "📚 Thư Viện Akasha", "price": 20000000000000000000000000000000, "diff": 3700},
    "tang_thu_100": {"n": "🗼 Tầng Thứ 100 Aincrad", "price": 80000000000000000000000000000000, "diff": 4000},
    "mang_luoi_neural": {"n": "🧠 Mạng Lưới Neural", "price": 300000000000000000000000000000000, "diff": 4300},
    "may_chu_goc": {"n": "🖥️ Máy Chủ Gốc", "price": 1000000000000000000000000000000000, "diff": 4600},
    "vung_code_rac": {"n": "🗑️ Vùng Code Rác", "price": 5000000000000000000000000000000000, "diff": 5000},
    "dao_bitcoin": {"n": "₿ Đảo Bitcoin", "price": 20000000000000000000000000000000000, "diff": 5400},
    "hanh_tinh_ai": {"n": "🤖 Hành Tinh AI", "price": 80000000000000000000000000000000000, "diff": 5800},
    "the_gioi_cyberpunk": {"n": "🌃 Thế Giới Cyberpunk", "price": 300000000000000000000000000000000000, "diff": 6200},
    "coi_mong_mi": {"n": "💤 Cõi Mộng Mị", "price": 1000000000000000000000000000000000000, "diff": 6600},
    "vung_su_that": {"n": "👁️ Vùng Sự Thật", "price": 5000000000000000000000000000000000000, "diff": 7000},
    "diem_tuyet_doi": {"n": "⛔ Điểm Tuyệt Đối", "price": 20000000000000000000000000000000000000, "diff": 7500},
    "hu_khong_vo_tan": {"n": "⬛ Hư Không Vô Tận", "price": 80000000000000000000000000000000000000, "diff": 8000},
    "da_vu_tru_hon_loan": {"n": "🌀 Đa Vũ Trụ Hỗn Loạn", "price": 300000000000000000000000000000000000000, "diff": 8500},
    "canh_cong_cuoi_cung": {"n": "🚪 Cánh Cổng Cuối Cùng", "price": 1000000000000000000000000000000000000000, "diff": 9000},
    "noi_an_nghi_admin": {"n": "🛌 Nơi An Nghỉ Admin", "price": 5000000000000000000000000000000000000000, "diff": 9500},
    "khoi_nguon_code": {"n": "📜 Source Code Gốc", "price": 9999999999999999999999999999999999999999, "diff": 10000},
}

# --- FULL CƠ SỞ DỮ LIỆU CÁ (ALL OLD + 100 NEW) ---
FISH_DB = [
    # --- CÁ CŨ ---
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
    {"n": "Cá Cánh Bạc", "p": 250000000000000000000, "loc": "cong_thien_duong", "w": 5},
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
    {"n": "Bụi Vũ Trụ", "p": 10000000000000000000000000, "loc": "vung_chan_khong", "w": 50},
    {"n": "Cá Áp Suất", "p": 20000000000000000000000000, "loc": "vung_chan_khong", "w": 35},
    {"n": "Cá Chân Không", "p": 50000000000000000000000000, "loc": "vung_chan_khong", "w": 10},
    {"n": "Lỗ Hổng Không Gian", "p": 100000000000000000000000000, "loc": "vung_chan_khong", "w": 4},
    {"n": "🌑 Thực Thể Trống Rỗng", "p": 200000000000000000000000000, "loc": "vung_chan_khong", "w": 1},
    {"n": "Hạt Quark", "p": 50000000000000000000000000, "loc": "dai_duong_luong_tu", "w": 50},
    {"n": "Cá Chồng Chập", "p": 100000000000000000000000000, "loc": "dai_duong_luong_tu", "w": 35},
    {"n": "Sóng Lượng Tử", "p": 200000000000000000000000000, "loc": "dai_duong_luong_tu", "w": 10},
    {"n": "Cá Schrödinger", "p": 500000000000000000000000000, "loc": "dai_duong_luong_tu", "w": 4},
    {"n": "⚛️ Quan Sát Viên", "p": 1000000000000000000000000000, "loc": "dai_duong_luong_tu", "w": 1},
    {"n": "Pixel Fish", "p": 500000000000000000000000000, "loc": "the_gioi_gia_lap", "w": 50},
    {"n": "Cá NPC", "p": 1000000000000000000000000000, "loc": "the_gioi_gia_lap", "w": 35},
    {"n": "Code Bug", "p": 2000000000000000000000000000, "loc": "the_gioi_gia_lap", "w": 10},
    {"n": "Glitch Fish", "p": 5000000000000000000000000000, "loc": "the_gioi_gia_lap", "w": 4},
    {"n": "🧬 The Developer", "p": 10000000000000000000000000000, "loc": "the_gioi_gia_lap", "w": 1},
    {"n": "Cá Sen Trắng", "p": 2000000000000000000000000000, "loc": "coi_niet_ban", "w": 50},
    {"n": "Cá Thanh Tịnh", "p": 5000000000000000000000000000, "loc": "coi_niet_ban", "w": 35},
    {"n": "Linh Hồn Giác Ngộ", "p": 10000000000000000000000000000, "loc": "coi_niet_ban", "w": 10},
    {"n": "Cá Bát Nhã", "p": 20000000000000000000000000000, "loc": "coi_niet_ban", "w": 4},
    {"n": "☸️ Đức Phật Biển", "p": 50000000000000000000000000000, "loc": "coi_niet_ban", "w": 1},
    {"n": "Cá Alpha", "p": 50000000000000000000000000000, "loc": "diem_ky_di", "w": 50},
    {"n": "Cá Omega", "p": 100000000000000000000000000000, "loc": "diem_ky_di", "w": 35},
    {"n": "Sự Kết Thúc", "p": 200000000000000000000000000000, "loc": "diem_ky_di", "w": 10},
    {"n": "Thực Tại Cuối Cùng", "p": 500000000000000000000000000000, "loc": "diem_ky_di", "w": 4},
    {"n": "⬛ THE SINGULARITY", "p": 999999999999999999999999999999, "loc": "diem_ky_di", "w": 1},

    # --- 100 CÁ MỚI (CHO 20 MAP MỚI) ---
    {"n": "Cá Bug", "p": 200000000000000000000000000000, "loc": "vung_ngoai_le", "w": 50},
    {"n": "Cá Error", "p": 400000000000000000000000000000, "loc": "vung_ngoai_le", "w": 30},
    {"n": "Cá Crash", "p": 800000000000000000000000000000, "loc": "vung_ngoai_le", "w": 15},
    {"n": "Cá Lag", "p": 1600000000000000000000000000000, "loc": "vung_ngoai_le", "w": 5},
    {"n": "🚫 Exception Fish", "p": 5000000000000000000000000000000, "loc": "vung_ngoai_le", "w": 1},
    {"n": "Cá Nứt Gãy", "p": 500000000000000000000000000000, "loc": "khe_nut_khong_gian", "w": 50},
    {"n": "Cá Hổng", "p": 1000000000000000000000000000000, "loc": "khe_nut_khong_gian", "w": 30},
    {"n": "Mực Không Gian", "p": 2000000000000000000000000000000, "loc": "khe_nut_khong_gian", "w": 15},
    {"n": "Rồng Khe Nứt", "p": 4000000000000000000000000000000, "loc": "khe_nut_khong_gian", "w": 5},
    {"n": "⚡ The Rift Walker", "p": 10000000000000000000000000000000, "loc": "khe_nut_khong_gian", "w": 1},
    {"n": "Cá Phản Chiếu", "p": 1000000000000000000000000000000, "loc": "the_gioi_guong", "w": 50},
    {"n": "Cá Đối Xứng", "p": 2000000000000000000000000000000, "loc": "the_gioi_guong", "w": 30},
    {"n": "Cá Thủy Tinh", "p": 4000000000000000000000000000000, "loc": "the_gioi_guong", "w": 15},
    {"n": "Ảnh Ảo", "p": 8000000000000000000000000000000, "loc": "the_gioi_guong", "w": 5},
    {"n": "🪞 Mirror Lord", "p": 20000000000000000000000000000000, "loc": "the_gioi_guong", "w": 1},
    {"n": "Cá Thiên Thần", "p": 5000000000000000000000000000000, "loc": "lanh_dia_chua", "w": 50},
    {"n": "Cá Sứ Giả", "p": 10000000000000000000000000000000, "loc": "lanh_dia_chua", "w": 30},
    {"n": "Cá Ánh Sáng", "p": 20000000000000000000000000000000, "loc": "lanh_dia_chua", "w": 15},
    {"n": "Thần Thú", "p": 40000000000000000000000000000000, "loc": "lanh_dia_chua", "w": 5},
    {"n": "🏛️ Zeus Fish", "p": 100000000000000000000000000000000, "loc": "lanh_dia_chua", "w": 1},
    {"n": "Cá Tri Thức", "p": 20000000000000000000000000000000, "loc": "thu_vien_akasha", "w": 50},
    {"n": "Cá Ký Tự", "p": 40000000000000000000000000000000, "loc": "thu_vien_akasha", "w": 30},
    {"n": "Cá Sách Cổ", "p": 80000000000000000000000000000000, "loc": "thu_vien_akasha", "w": 15},
    {"n": "Thủ Thư", "p": 160000000000000000000000000000000, "loc": "thu_vien_akasha", "w": 5},
    {"n": "📚 All Knowing", "p": 500000000000000000000000000000000, "loc": "thu_vien_akasha", "w": 1},
    {"n": "Cá Kiếm Sĩ", "p": 80000000000000000000000000000000, "loc": "tang_thu_100", "w": 50},
    {"n": "Cá Boss", "p": 160000000000000000000000000000000, "loc": "tang_thu_100", "w": 30},
    {"n": "Rồng Tầng 100", "p": 320000000000000000000000000000000, "loc": "tang_thu_100", "w": 15},
    {"n": "Song Kiếm Fish", "p": 640000000000000000000000000000000, "loc": "tang_thu_100", "w": 5},
    {"n": "🗼 Kirito Fish", "p": 1500000000000000000000000000000000, "loc": "tang_thu_100", "w": 1},
    {"n": "Cá Neuron", "p": 300000000000000000000000000000000, "loc": "mang_luoi_neural", "w": 50},
    {"n": "Cá Xung Điện", "p": 600000000000000000000000000000000, "loc": "mang_luoi_neural", "w": 30},
    {"n": "Cá Bộ Nhớ", "p": 1200000000000000000000000000000000, "loc": "mang_luoi_neural", "w": 15},
    {"n": "Synapse Fish", "p": 2400000000000000000000000000000000, "loc": "mang_luoi_neural", "w": 5},
    {"n": "🧠 Deep Learning", "p": 5000000000000000000000000000000000, "loc": "mang_luoi_neural", "w": 1},
    {"n": "Cá Root", "p": 1000000000000000000000000000000000, "loc": "may_chu_goc", "w": 50},
    {"n": "Cá Admin", "p": 2000000000000000000000000000000000, "loc": "may_chu_goc", "w": 30},
    {"n": "Cá SuperUser", "p": 4000000000000000000000000000000000, "loc": "may_chu_goc", "w": 15},
    {"n": "Tường Lửa", "p": 8000000000000000000000000000000000, "loc": "may_chu_goc", "w": 5},
    {"n": "🖥️ Sudo Fish", "p": 20000000000000000000000000000000000, "loc": "may_chu_goc", "w": 1},
    {"n": "Cá Spaghetti", "p": 5000000000000000000000000000000000, "loc": "vung_code_rac", "w": 50},
    {"n": "Cá Thiếu Dấu Phẩy", "p": 10000000000000000000000000000000000, "loc": "vung_code_rac", "w": 30},
    {"n": "Cá Vòng Lặp Vô Hạn", "p": 20000000000000000000000000000000000, "loc": "vung_code_rac", "w": 15},
    {"n": "Memory Leak", "p": 40000000000000000000000000000000000, "loc": "vung_code_rac", "w": 5},
    {"n": "🗑️ Garbage Collector", "p": 100000000000000000000000000000000000, "loc": "vung_code_rac", "w": 1},
    {"n": "Cá Coin", "p": 20000000000000000000000000000000000, "loc": "dao_bitcoin", "w": 50},
    {"n": "Cá Blockchain", "p": 40000000000000000000000000000000000, "loc": "dao_bitcoin", "w": 30},
    {"n": "Thợ Đào Mỏ", "p": 80000000000000000000000000000000000, "loc": "dao_bitcoin", "w": 15},
    {"n": "Cá Sập Sàn", "p": 160000000000000000000000000000000000, "loc": "dao_bitcoin", "w": 5},
    {"n": "₿ Satoshi Fish", "p": 500000000000000000000000000000000000, "loc": "dao_bitcoin", "w": 1},
    {"n": "Cá Robot", "p": 80000000000000000000000000000000000, "loc": "hanh_tinh_ai", "w": 50},
    {"n": "Cá Android", "p": 160000000000000000000000000000000000, "loc": "hanh_tinh_ai", "w": 30},
    {"n": "Cá Cyborg", "p": 320000000000000000000000000000000000, "loc": "hanh_tinh_ai", "w": 15},
    {"n": "Skynet Fish", "p": 640000000000000000000000000000000000, "loc": "hanh_tinh_ai", "w": 5},
    {"n": "🤖 ChatGPT Fish", "p": 2000000000000000000000000000000000000, "loc": "hanh_tinh_ai", "w": 1},
    {"n": "Cá Neon", "p": 300000000000000000000000000000000000, "loc": "the_gioi_cyberpunk", "w": 50},
    {"n": "Cá Cấy Ghép", "p": 600000000000000000000000000000000000, "loc": "the_gioi_cyberpunk", "w": 30},
    {"n": "Hacker 2077", "p": 1200000000000000000000000000000000000, "loc": "the_gioi_cyberpunk", "w": 15},
    {"n": "Cá Arasaka", "p": 2400000000000000000000000000000000000, "loc": "the_gioi_cyberpunk", "w": 5},
    {"n": "🌃 Night City Legend", "p": 5000000000000000000000000000000000000, "loc": "the_gioi_cyberpunk", "w": 1},
    {"n": "Cá Mơ", "p": 1000000000000000000000000000000000000, "loc": "coi_mong_mi", "w": 50},
    {"n": "Cá Ngủ Gật", "p": 2000000000000000000000000000000000000, "loc": "coi_mong_mi", "w": 30},
    {"n": "Cừu Đếm", "p": 4000000000000000000000000000000000000, "loc": "coi_mong_mi", "w": 15},
    {"n": "Ác Mộng", "p": 8000000000000000000000000000000000000, "loc": "coi_mong_mi", "w": 5},
    {"n": "💤 Sandman", "p": 20000000000000000000000000000000000000, "loc": "coi_mong_mi", "w": 1},
    {"n": "Cá Thật", "p": 5000000000000000000000000000000000000, "loc": "vung_su_that", "w": 50},
    {"n": "Cá Dối Trá", "p": 10000000000000000000000000000000000000, "loc": "vung_su_that", "w": 30},
    {"n": "Cá Logic", "p": 20000000000000000000000000000000000000, "loc": "vung_su_that", "w": 15},
    {"n": "Nghịch Lý", "p": 40000000000000000000000000000000000000, "loc": "vung_su_that", "w": 5},
    {"n": "👁️ The Truth", "p": 100000000000000000000000000000000000000, "loc": "vung_su_that", "w": 1},
    {"n": "Cá Kelvin", "p": 20000000000000000000000000000000000000, "loc": "diem_tuyet_doi", "w": 50},
    {"n": "Cá 0 Độ", "p": 40000000000000000000000000000000000000, "loc": "diem_tuyet_doi", "w": 30},
    {"n": "Cá Băng Vĩnh Cửu", "p": 80000000000000000000000000000000000000, "loc": "diem_tuyet_doi", "w": 15},
    {"n": "Ngưng Đọng", "p": 160000000000000000000000000000000000000, "loc": "diem_tuyet_doi", "w": 5},
    {"n": "⛔ Absolute Zero", "p": 500000000000000000000000000000000000000, "loc": "diem_tuyet_doi", "w": 1},
    {"n": "Cá Trống", "p": 80000000000000000000000000000000000000, "loc": "hu_khong_vo_tan", "w": 50},
    {"n": "Cá Rỗng", "p": 160000000000000000000000000000000000000, "loc": "hu_khong_vo_tan", "w": 30},
    {"n": "Cá Không Tên", "p": 320000000000000000000000000000000000000, "loc": "hu_khong_vo_tan", "w": 15},
    {"n": "Bóng Ma", "p": 640000000000000000000000000000000000000, "loc": "hu_khong_vo_tan", "w": 5},
    {"n": "⬛ Endless Void", "p": 2000000000000000000000000000000000000000, "loc": "hu_khong_vo_tan", "w": 1},
    {"n": "Cá Spider-Verse", "p": 300000000000000000000000000000000000000, "loc": "da_vu_tru_hon_loan", "w": 50},
    {"n": "Cá Biến Thể", "p": 600000000000000000000000000000000000000, "loc": "da_vu_tru_hon_loan", "w": 30},
    {"n": "Cá Nexus", "p": 1200000000000000000000000000000000000000, "loc": "da_vu_tru_hon_loan", "w": 15},
    {"n": "Dòng Thời Gian Thiêng Liêng", "p": 2400000000000000000000000000000000000000, "loc": "da_vu_tru_hon_loan", "w": 5},
    {"n": "🌀 Kang The Conqueror", "p": 8000000000000000000000000000000000000000, "loc": "da_vu_tru_hon_loan", "w": 1},
    {"n": "Cá Cổng", "p": 1000000000000000000000000000000000000000, "loc": "canh_cong_cuoi_cung", "w": 50},
    {"n": "Cá Khóa", "p": 2000000000000000000000000000000000000000, "loc": "canh_cong_cuoi_cung", "w": 30},
    {"n": "Người Gác Đền", "p": 4000000000000000000000000000000000000000, "loc": "canh_cong_cuoi_cung", "w": 15},
    {"n": "Chìa Khóa Vạn Năng", "p": 8000000000000000000000000000000000000000, "loc": "canh_cong_cuoi_cung", "w": 5},
    {"n": "🚪 Final Gatekeeper", "p": 20000000000000000000000000000000000000000, "loc": "canh_cong_cuoi_cung", "w": 1},
    {"n": "Cá Coffee", "p": 5000000000000000000000000000000000000000, "loc": "noi_an_nghi_admin", "w": 50},
    {"n": "Cá Deadline", "p": 10000000000000000000000000000000000000000, "loc": "noi_an_nghi_admin", "w": 30},
    {"n": "Cá Fix Bug", "p": 20000000000000000000000000000000000000000, "loc": "noi_an_nghi_admin", "w": 15},
    {"n": "Server Maintainance", "p": 40000000000000000000000000000000000000000, "loc": "noi_an_nghi_admin", "w": 5},
    {"n": "🛌 Sleeping Admin", "p": 99999999999999999999999999999999999999999, "loc": "noi_an_nghi_admin", "w": 1},
    {"n": "import discord", "p": 10000000000000000000000000000000000000000, "loc": "khoi_nguon_code", "w": 50},
    {"n": "def main():", "p": 20000000000000000000000000000000000000000, "loc": "khoi_nguon_code", "w": 30},
    {"n": "class Bot:", "p": 50000000000000000000000000000000000000000, "loc": "khoi_nguon_code", "w": 15},
    {"n": "return True", "p": 100000000000000000000000000000000000000000, "loc": "khoi_nguon_code", "w": 5},
    {"n": "📜 HELLO WORLD", "p": 9999999999999999999999999999999999999999999, "loc": "khoi_nguon_code", "w": 1},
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
    (10000000000000000000000000000, "The One Above All"),
    (10000000000000000000000000000000, "Thực Tại Cuối Cùng"),
    (10000000000000000000000000000000000, "Đấng Sáng Tạo Code"),
]

# ==========================================
# [4] HỆ THỐNG QUẢN LÝ DỮ LIỆU & BACKUP
# ==========================================

def load_local_db():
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
    global data
    await bot.wait_until_ready()
    channel = bot.get_channel(ID_KENH_BACKUP)
    if not channel:
        print("❌ Không tìm thấy kênh Backup! Dùng dữ liệu Local.")
        return

    print("☁️ Đang tìm bản backup trên Discord...")
    try:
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
    channel = bot.get_channel(ID_KENH_BACKUP)
    try:
        with open(DB_FILE, "w") as f: json.dump(data, f, indent=4)
        with open(CODE_FILE, "w") as f: json.dump(codes, f, indent=4)
    except Exception as e:
        print(f"Lỗi save local: {e}")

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
    
    if "maps" not in data[uid] or not isinstance(data[uid]["maps"], list): 
        data[uid]["maps"] = ["ho_lang"]
    if "kc" not in data[uid]: data[uid]["kc"] = 0
    if "luck_end" not in data[uid]: data[uid]["luck_end"] = 0
    if "rod" not in data[uid]: data[uid]["rod"] = 1
    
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
# [5] GIAO DIỆN (UI) - PAGINATION MAPS (2+ TRANG)
# ==========================================
class MapsView(View):
    def __init__(self, ctx, user_maps):
        super().__init__(timeout=60)
        self.ctx = ctx
        self.user_maps = user_maps
        self.page = 0
        self.items_per_page = 12 
        self.locations_list = list(LOCATIONS.items())
        self.total_pages = (len(self.locations_list) - 1) // self.items_per_page + 1

    def get_embed(self):
        start = self.page * self.items_per_page
        end = start + self.items_per_page
        current_items = self.locations_list[start:end]
        
        desc = ""
        for k, v in current_items:
            status = "✅" if k in self.user_maps else f"💰 {v['price']:,}$"
            desc += f"**{v['n']}** (`{k}`)\n└ Diff: {v['diff']} | {status}\n"
        
        embed = discord.Embed(title=f"🗺️ DANH SÁCH BẢN ĐỒ (Trang {self.page + 1}/{self.total_pages})", description=desc, color=0x3498db)
        embed.set_footer(text=f"Tổng cộng {len(LOCATIONS)} bản đồ | Dùng nút để chuyển trang")
        return embed

    @discord.ui.button(label="⬅️ Trước", style=discord.ButtonStyle.primary)
    async def prev_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.page > 0:
            self.page -= 1
            await interaction.response.edit_message(embed=self.get_embed(), view=self)
        else:
            await interaction.response.defer()

    @discord.ui.button(label="Sau ➡️", style=discord.ButtonStyle.primary)
    async def next_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.page < self.total_pages - 1:
            self.page += 1
            await interaction.response.edit_message(embed=self.get_embed(), view=self)
        else:
            await interaction.response.defer()

class HelpSelect(Select):
    def __init__(self):
        options = [
            discord.SelectOption(label="🔰 Người Mới", description="Hướng dẫn cơ bản", emoji="👶", value="newbie"),
            discord.SelectOption(label="📜 Danh Sách Lệnh", description="Tất cả các lệnh", emoji="💻", value="commands"),
            discord.SelectOption(label="🎣 Cần Câu & Cá", description="Thông số", emoji="🐠", value="rods"),
            discord.SelectOption(label="🎲 Casino", description="Game đỏ đen", emoji="🎰", value="casino"),
        ]
        super().__init__(placeholder="🔻 Chọn chủ đề...", min_values=1, max_values=1, options=options)

    async def callback(self, interaction: discord.Interaction):
        val = self.values[0]
        embed = discord.Embed(color=0x2f3136)
        
        if val == "newbie":
            embed.title = "🔰 HƯỚNG DẪN TÂN THỦ"
            embed.description = "1. `!cau`: Câu cá kiếm tiền\n2. `!banca`: Bán cá\n3. `!muacan`: Nâng cấp cần\n4. `!mua [map]`: Mở map mới"
        elif val == "commands":
            embed.title = "📜 DANH SÁCH LỆNH"
            embed.description = "`!menu`, `!cau`, `!banca`, `!bag`, `!maps`, `!mua`, `!muacan`, `!top`, `!pay`\nCasino: `!taixiu`, `!baucua`, `!slot`, `!xoso`"
        elif val == "rods":
            embed.title = "🎣 THÔNG TIN CẦN"
            embed.description = f"Hiện tại có **{len(RODS)}** loại cần câu.\nCần mạnh nhất: **{RODS[len(RODS)]['n']}** (Rate: {RODS[len(RODS)]['rate']})"
        elif val == "casino":
            embed.title = "🎲 CASINO"
            embed.description = "Chơi tài xỉu, bầu cua, xổ số để thử vận may."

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
    async def shop_btn(self, interaction, button):
        u = get_user(interaction.user.id)
        next_rod = int(u['rod']) + 1
        rod_text = "Đã Max Cấp"
        if next_rod in RODS:
            r = RODS[next_rod]
            rod_text = f"🪝 **{r['n']}**\n💰 {r['price']:,}$ | 🎯 Rate: {r['rate']}"
        
        embed = discord.Embed(title="🛒 SHOP", description=f"Tiền: {u['money']:,}$", color=0xf1c40f)
        embed.add_field(name="Cần Tiếp Theo", value=rod_text)
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @discord.ui.button(label="Top BXH", emoji="🏆", style=discord.ButtonStyle.primary, row=0)
    async def top_btn(self, interaction, button):
        sorted_users = sorted(data.items(), key=lambda x: x[1]['money'], reverse=True)[:10]
        desc = ""
        for i, (uid, info) in enumerate(sorted_users, 1):
            desc += f"#{i} **{info['name']}**: {info['money']:,}$\n"
        embed = discord.Embed(title="🏆 BXH ĐẠI GIA", description=desc, color=0xffd700)
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @discord.ui.button(label="Túi Đồ", emoji="🎒", style=discord.ButtonStyle.secondary, row=1)
    async def bag_btn(self, interaction, button):
        u = get_user(interaction.user.id)
        if not u['bag']: return await interaction.response.send_message("Túi trống!", ephemeral=True)
        count = {}
        for f in u['bag']: count[f['n']] = count.get(f['n'], 0) + 1
        msg = "\n".join([f"🐟 {k} x{v}" for k,v in count.items()])
        if len(msg) > 1900: msg = msg[:1900] + "..."
        await interaction.response.send_message(embed=discord.Embed(title="🎒 TÚI CÁ", description=msg), ephemeral=True)

# ==========================================
# [6] LỆNH ADMIN (NO PING EVERYONE)
# ==========================================
@bot.command()
async def giovang(ctx, phut: int, he_so: int):
    if int(ctx.author.id) not in ADMIN_IDS: return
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

@bot.command()
async def taocode(ctx, ma: str, tien: int, luot: int = 999):
    if int(ctx.author.id) not in ADMIN_IDS: return
    codes[ma.upper()] = {"val": tien, "left": luot}
    await save_system()
    await ctx.send(f"✅ Code `{ma.upper()}`: {tien:,}$")

@bot.command()
async def thongbao(ctx, *, noidung: str):
    if int(ctx.author.id) not in ADMIN_IDS: return
    channel = bot.get_channel(ID_KENH_THONG_BAO)
    if channel:
        embed = discord.Embed(title="📢 THÔNG BÁO", description=noidung, color=0xe74c3c)
        # Sử dụng allowed_mentions=discord.AllowedMentions.none() để CHẶN PING EVERYONE
        await channel.send(embed=embed, allowed_mentions=discord.AllowedMentions.none())
        await ctx.send("✅ Đã gửi (Không ping everyone).")

@bot.command()
async def congtien(ctx, member: discord.Member, amount: int):
    if int(ctx.author.id) not in ADMIN_IDS: return
    u = get_user(member.id)
    u['money'] += amount
    await save_system()
    await ctx.send(f"✅ Đã cộng **{amount:,}$** cho {member.name}")

@bot.command()
async def setrod(ctx, member: discord.Member, rod_lvl: int):
    if int(ctx.author.id) not in ADMIN_IDS: return
    u = get_user(member.id)
    u['rod'] = rod_lvl
    await save_system()
    await ctx.send(f"✅ Đã set cần {rod_lvl} cho {member.name}")

# ==========================================
# [7] LỆNH NGƯỜI CHƠI (GAMEPLAY)
# ==========================================
@bot.command()
async def menu(ctx):
    u = get_user(ctx.author.id) 
    u['name'] = ctx.author.name 
    rod_id = int(u.get('rod', 1)) 
    rod_info = RODS.get(rod_id, {"n": f"Cần {rod_id}", "rate": 0})
    
    embed = discord.Embed(title=f"🎣 DASHBOARD", color=0x2ecc71)
    if ctx.author.display_avatar: embed.set_thumbnail(url=ctx.author.display_avatar.url)
    embed.add_field(name="💳 Tài Chính", value=f"💵 **{u['money']:,}$**\n💎 **{u['kc']:,} KC**", inline=True)
    embed.add_field(name="🎣 Trang Bị", value=f"**{rod_info['n']}**\nRate: {rod_info['rate']}", inline=True)
    embed.add_field(name="🗺️ Tiến Độ", value=f"Sở hữu {len(u['maps'])}/{len(LOCATIONS)} Map", inline=False)
    embed.add_field(name="🏆 Danh Hiệu", value=f"👑 **{get_title(u['money'])}**", inline=False)

    await ctx.send(embed=embed, view=MainView(ctx))

@bot.command()
async def help(ctx):
    embed = discord.Embed(title="📖 HƯỚNG DẪN", description="Chọn chủ đề bên dưới:", color=0x00a8ff)
    await ctx.send(embed=embed, view=HelpView())

@bot.command()
@commands.cooldown(1, 4, commands.BucketType.user)
async def cau(ctx, noi: str = "ho_lang"):
    u = get_user(ctx.author.id)
    loc = noi.lower()
    if loc not in LOCATIONS: return await ctx.send("❌ Sai tên map! Gõ `!maps` để xem.")
    if loc not in u['maps']: return await ctx.send(f"🔒 Bạn chưa mua map `{loc}`!")

    rod_power = RODS.get(int(u['rod']), {"rate": 0})['rate']
    map_diff = LOCATIONS[loc]['diff']

    if rod_power < map_diff: chance = 2 
    else: chance = rod_power - map_diff
    if chance > 90: chance = 90
    if chance < 1: chance = 1

    pool = [f for f in FISH_DB if f['loc'] == loc]
    if not pool: pool = [{"n": "Cá Bí Ẩn", "p": 1000, "loc": loc, "w": 100}]

    if random.randint(1, 100) <= chance:
        weights = [f['w'] for f in pool]
        if time.time() < u['luck_end']: weights = [w * 2 if w <= 5 else w for w in weights] 

        ca = random.choices(pool, weights=weights, k=1)[0]
        u['bag'].append({"n": ca['n'], "p": ca['p']})
        await save_system()
        
        msg = f"🎣 Bạn câu được **{ca['n']}**"
        if ca.get('w', 100) <= 2: 
             c = bot.get_channel(ID_KENH_CA_HIEM)
             if c: await c.send(embed=discord.Embed(title="🌟 HÀNG KHỦNG!", description=f"{ctx.author.name} câu được **{ca['n']}** ({ca['p']:,}$)", color=0x9b59b6))
        await ctx.send(msg)
    else:
        await ctx.send(f"💨 Hụt rồi! (Tỷ lệ: {chance}%)")

@bot.command()
async def banca(ctx):
    u = get_user(ctx.author.id)
    if not u['bag']: return await ctx.send("🎒 Túi trống!")
    total = sum(item['p'] for item in u['bag'])
    if GOLDEN_HOUR["active"]: total *= GOLDEN_HOUR["multiplier"]
    u['money'] += int(total)
    c = len(u['bag'])
    u['bag'] = []
    await save_system()
    await ctx.send(f"💰 Bán {c} cá nhận **{total:,}$**")

@bot.command()
async def maps(ctx):
    # Sử dụng Class MapsView để phân trang
    u = get_user(ctx.author.id)
    user_maps = u.get('maps', [])
    view = MapsView(ctx, user_maps)
    await ctx.send(embed=view.get_embed(), view=view)

@bot.command()
async def mua(ctx, item: str = None):
    if not item: return await ctx.send("Gõ `!mua [mã_map]`")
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
    add_time = soluong * 300
    u['luck_end'] = (time.time() if u['luck_end'] < time.time() else u['luck_end']) + add_time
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
    if amount <= 0: return
    sender = get_user(ctx.author.id)
    receiver = get_user(member.id)
    if sender['money'] < amount: return await ctx.send("❌ Không đủ tiền!")
    sender['money'] -= amount
    receiver['money'] += amount
    await save_system()
    await ctx.send(f"💸 Đã chuyển **{amount:,}$** cho {member.mention}")

# ==========================================
# [8] GAME CỜ BẠC
# ==========================================
@bot.command()
async def taixiu(ctx, cuoc: int, chon: str):
    u = get_user(ctx.author.id)
    if cuoc <= 0 or u['money'] < cuoc: return await ctx.send("❌ Tiền không hợp lệ.")
    chon = chon.lower()
    if chon not in ["tai", "xiu"]: return await ctx.send("❌ Chọn tai/xiu")
    u['money'] -= cuoc
    d = [random.randint(1,6) for _ in range(3)]
    tong = sum(d)
    kq = "tai" if tong >= 11 else "xiu"
    
    embed = discord.Embed(title=f"🎲 {tong} ({d[0]},{d[1]},{d[2]})", description=f"Ra: **{kq.upper()}**")
    if chon == kq:
        win = cuoc * 2
        u['money'] += win
        embed.color = 0x2ecc71
        embed.add_field(name="WIN", value=f"+{win:,}$")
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
    emoji = {"nai":"🦌", "bau":"🎃", "ga":"🐓", "ca":"🐟", "cua":"🦀", "tom":"🦐"}
    chon = chon.lower()
    if cuoc <= 0 or u['money'] < cuoc: return await ctx.send("❌ Tiền không hợp lệ.")
    if chon not in valid: return await ctx.send(f"❌ Chọn: {', '.join(valid)}")
    u['money'] -= cuoc
    dice = [random.choice(valid) for _ in range(3)]
    hits = dice.count(chon)
    
    embed = discord.Embed(title="🎍 BẦU CUA", description=f"Ra: {' '.join([emoji[x] for x in dice])}")
    if hits > 0:
        win = cuoc + (cuoc * hits)
        u['money'] += win
        embed.color = 0x2ecc71
        embed.add_field(name="THẮNG", value=f"+{win:,}$")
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
    embed = discord.Embed(title="🎰 XỔ SỐ", description=f"Bạn: {so} | KQ: {kq}")
    if so == kq:
        win = cuoc * 70
        u['money'] += win
        embed.color = 0xf1c40f
        embed.add_field(name="TRÚNG ĐỘC ĐẮC!", value=f"+{win:,}$")
        c = bot.get_channel(ID_KENH_THONG_BAO)
        if c: await c.send(f"📢 **{ctx.author.name}** trúng xổ số **{win:,}$**!")
    else:
        embed.color = 0x34495e
        embed.add_field(name="Tạch lô", value="Chúc may mắn")
    await save_system()
    await ctx.send(embed=embed)

@bot.event
async def on_command_error(ctx, error):
    if isinstance(error, commands.CommandOnCooldown):
        msg = f"⏳ Chờ {round(error.retry_after, 1)}s nữa!"
        await ctx.send(msg, delete_after=5)
    else:
        print(f"Error: {error}")

@bot.event
async def on_ready():
    print(f'✅ Bot Online: {bot.user}')
    load_local_db()
    await load_data_from_discord()
    if not auto_backup.is_running(): auto_backup.start()
    await bot.change_presence(activity=discord.Game(name="!menu | Fishing Ultimate V8"))

if __name__ == "__main__":
    if TOKEN:
        keep_alive()
        try: bot.run(TOKEN)
        except Exception as e: print(f"Start Error: {e}")
    else: print("❌ Missing TOKEN")
