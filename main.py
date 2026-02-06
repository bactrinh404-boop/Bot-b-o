import discord
from discord.ext import commands, tasks
from discord.ui import View, Select, Button
import random
import json
import os
import asyncio
import time
import io
import aiohttp 
from threading import Thread
from flask import Flask
from datetime import datetime

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/14.0.3 Safari/605.1.15",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:89.0) Gecko/20100101 Firefox/89.0",
]

def get_headers():
    return {
        "User-Agent": random.choice(USER_AGENTS),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
        "Connection": "keep-alive"
    }
    
# ==========================================
# [1] CẤU HÌNH SERVER & FLASK (KEEP ALIVE)
# ==========================================
app = Flask('')

@app.route('/')
def home():
    return "Bot Fishing Master Ultimate V9 is Online!"

def run_flask():
    port = int(os.environ.get("PORT", 8080))
    app.run(host='0.0.0.0', port=port)

def keep_alive():
    t = Thread(target=run_flask)
    t.start()

# ==========================================
# [2] CẤU HÌNH BOT & DANH SÁCH ADMIN
# ==========================================
TOKEN = os.getenv('DISCORD_TOKEN') 

# --- DANH SÁCH ADMIN ---
ADMIN_IDS = [
    1199996452999532565,  # Admin 1
    1329789949372797001   # Admin 2
]

# TỶ GIÁ MỚI: 1 KC = 1 TỶ MONEY
TY_GIA_KC = 1000000000 
ID_KENH_THONG_BAO = 1359853999976615978
ID_KENH_CA_HIEM = 1391406922674208820
ID_KENH_BACKUP = 1468827017393737901 

intents = discord.Intents.default()
intents.message_content = True 
bot = commands.Bot(command_prefix='!', intents=intents, help_command=None)

# ==========================================
# [3] DỮ LIỆU GAME (V9 - HYBRID CURRENCY)
# ==========================================
GOLDEN_HOUR = {"active": False, "end_time": 0, "multiplier": 1}
DB_FILE = "fishing_v6_data.json"
CODE_FILE = "giftcodes.json"

data = {} 
codes = {}

# --- HỆ THỐNG CẦN CÂU (Hybrid: Money & KC) ---
# "price": Giá tiền thường | "kc": Giá Kim Cương (Nếu có "kc" thì ưu tiên trừ KC)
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
    # --- CHUYỂN GIAO SANG HỆ KIM CƯƠNG (KC) ---
    26: {"n": "💎 Cần Hủy Diệt (VIP)", "kc": 50000, "rate": 1150},
    27: {"n": "💎 Cần Đấng Sáng Tạo", "kc": 200000, "rate": 1350},
    28: {"n": "💎 Cần Đa Vũ Trụ", "kc": 1000000, "rate": 1600},
    29: {"n": "💎 Cần Omnipotent", "kc": 50000000, "rate": 1900},
    30: {"n": "💎 Cần The End", "kc": 900000000, "rate": 2300},
    31: {"n": "💎 Cần Hỗn Mang", "kc": 5000000000, "rate": 2600},
    32: {"n": "💎 Cần Phong Ấn", "kc": 20000000000, "rate": 2900},
    33: {"n": "💎 Cần Thấu Thị", "kc": 100000000000, "rate": 3300},
    34: {"n": "💎 Cần Đảo Ngược", "kc": 800000000000, "rate": 3700},
    35: {"n": "💎 Cần Siêu Vật Chất", "kc": 5000000000000, "rate": 4200},
    36: {"n": "💎 Cần Tử Thần Đen", "kc": 30000000000000, "rate": 4800},
    37: {"n": "💎 Cần Rồng Thái Cổ", "kc": 200000000000000, "rate": 5500},
    38: {"n": "💎 Cần Nguyên Tử", "kc": 1000000000000000, "rate": 6300},
    39: {"n": "💎 Cần Đấng Toàn Năng", "kc": 8000000000000000, "rate": 7200},
    40: {"n": "👑 Cần Vua Của Mọi Vua", "kc": 50000000000000000, "rate": 8500},
}

# --- HỆ THỐNG MAP (Hybrid) ---
LOCATIONS = {
    # Page 1: Tiền thường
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
    
    # Page 2: Bắt đầu chuyển sang KC ở cuối
    "be_ngan_ha": {"n": "🌌 Bể Ngân Hà", "price": 50000000000000000000, "diff": 450},
    "ma_tran_so": {"n": "👾 Ma Trận Số", "price": 200000000000000000000, "diff": 500},
    "tang_dia_nguc": {"n": "🔥 Tầng Địa Ngục 18", "price": 800000000000000000000, "diff": 550},
    "cong_thien_duong": {"n": "☁️ Cổng Thiên Đường", "price": 3000000000000000000000, "diff": 600},
    "dong_thoi_gian": {"n": "⏳ Dòng Thời Gian", "price": 10000000000000000000000, "diff": 650},
    "the_gioi_song_song": {"n": "👯 Thế Giới Song Song", "price": 50000000000000000000000, "diff": 700},
    "vuc_sau_tam_tri": {"n": "🧠 Vực Sâu Tâm Trí", "price": 200000000000000000000000, "diff": 750},
    "tan_cung_vu_tru": {"n": "🚧 Tận Cùng Vũ Trụ", "price": 1000000000000000000000000, "diff": 800},
    "coi_huyen_bi": {"n": "🧙 Cõi Huyền Bí", "price": 5000000000000000000000000, "diff": 900},
    
    # --- MAP MUA BẰNG KIM CƯƠNG (KC) ---
    "vung_chan_khong": {"n": "🌑 Vùng Chân Không", "kc": 20000, "diff": 1050},
    "dai_duong_luong_tu": {"n": "⚛️ Đại Dương Lượng Tử", "kc": 100000, "diff": 1250},
    "the_gioi_gia_lap": {"n": "🧬 Thế Giới Giả Lập", "kc": 800000, "diff": 1500},
    "coi_niet_ban": {"n": "☸️ Cõi Niết Bàn", "kc": 5000000, "diff": 1800},
    "diem_ky_di": {"n": "⬛ Điểm Kỳ Dị", "kc": 90000000, "diff": 2200},
    "vung_hon_mang": {"n": "🌪️ Vùng Hỗn Mang", "kc": 500000000, "diff": 2600},
    "nghia_trang_thien_ha": {"n": "🪦 Nghĩa Trang Thiên Hà", "kc": 2000000000, "diff": 3000},
    "coi_am_duong": {"n": "🌗 Cõi Âm Dương", "kc": 8000000000, "diff": 3400},
    "thanh_dia_atlantis": {"n": "🏛️ Thánh Địa Atlantis", "kc": 40000000000, "diff": 3800},
    "may_chu_vinh_hang": {"n": "💾 Máy Chủ Vĩnh Hằng", "kc": 150000000000, "diff": 4300},
    "chieu_khong_gian_thu_10": {"n": "💠 Chiều Không Gian X", "kc": 600000000000, "diff": 4800},
    "dai_duong_plasma": {"n": "⚡ Đại Dương Plasma", "kc": 3000000000000, "diff": 5400},
    "tam_thuc_vu_tru": {"n": "🧠 Tâm Thức Vũ Trụ", "kc": 10000000000000, "diff": 6000},
    "vuc_sau_vo_tan": {"n": "⚫ Vực Sâu Vô Tận", "kc": 50000000000000, "diff": 7000},
    "coi_hu_vo_tuyet_doi": {"n": "⬛ Hư Vô Tuyệt Đối", "kc": 200000000000000, "diff": 8000},
}

# --- DATABASE CÁ (FULL LIST) ---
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
    {"n": "Cá Hỗn Loạn", "p": 2000000000000000000000000000000, "loc": "vung_hon_mang", "w": 50},
    {"n": "Lươn Rối Rắm", "p": 4000000000000000000000000000000, "loc": "vung_hon_mang", "w": 30},
    {"n": "Cua Nghịch Lý", "p": 6000000000000000000000000000000, "loc": "vung_hon_mang", "w": 15},
    {"n": "Rồng Nhiễu Loạn", "p": 10000000000000000000000000000000, "loc": "vung_hon_mang", "w": 4},
    {"n": "🌀 Chúa Tể Hỗn Mang", "p": 20000000000000000000000000000000, "loc": "vung_hon_mang", "w": 1},
    {"n": "Cá Xương Sao", "p": 10000000000000000000000000000000, "loc": "nghia_trang_thien_ha", "w": 50},
    {"n": "Vong Hồn Tinh Tú", "p": 20000000000000000000000000000000, "loc": "nghia_trang_thien_ha", "w": 30},
    {"n": "Mộ Bia Bay", "p": 30000000000000000000000000000000, "loc": "nghia_trang_thien_ha", "w": 15},
    {"n": "Tử Thần Vũ Trụ", "p": 50000000000000000000000000000000, "loc": "nghia_trang_thien_ha", "w": 4},
    {"n": "🪦 The Dead Galaxy", "p": 80000000000000000000000000000000, "loc": "nghia_trang_thien_ha", "w": 1},
    {"n": "Cá Trắng Đen", "p": 40000000000000000000000000000000, "loc": "coi_am_duong", "w": 50},
    {"n": "Rùa Thái Cực", "p": 60000000000000000000000000000000, "loc": "coi_am_duong", "w": 30},
    {"n": "Linh Hồn Cân Bằng", "p": 100000000000000000000000000000000, "loc": "coi_am_duong", "w": 15},
    {"n": "Rồng Âm Dương", "p": 150000000000000000000000000000000, "loc": "coi_am_duong", "w": 4},
    {"n": "🌗 Đạo Của Biển", "p": 250000000000000000000000000000000, "loc": "coi_am_duong", "w": 1},
    {"n": "Cá Cổ Ngữ", "p": 200000000000000000000000000000000, "loc": "thanh_dia_atlantis", "w": 50},
    {"n": "Chiến Binh Atlantis", "p": 400000000000000000000000000000000, "loc": "thanh_dia_atlantis", "w": 30},
    {"n": "Thần Thú Biển", "p": 600000000000000000000000000000000, "loc": "thanh_dia_atlantis", "w": 15},
    {"n": "Vua Atlantis", "p": 1000000000000000000000000000000000, "loc": "thanh_dia_atlantis", "w": 4},
    {"n": "🏛️ Poseidon Prime", "p": 2000000000000000000000000000000000, "loc": "thanh_dia_atlantis", "w": 1},
    {"n": "Cá Dữ Liệu", "p": 1000000000000000000000000000000000, "loc": "may_chu_vinh_hang", "w": 50},
    {"n": "Firewall Fish", "p": 2000000000000000000000000000000000, "loc": "may_chu_vinh_hang", "w": 30},
    {"n": "Bot AI", "p": 4000000000000000000000000000000000, "loc": "may_chu_vinh_hang", "w": 15},
    {"n": "Admin System", "p": 8000000000000000000000000000000000, "loc": "may_chu_vinh_hang", "w": 4},
    {"n": "💾 The Mainframe", "p": 15000000000000000000000000000000000, "loc": "may_chu_vinh_hang", "w": 1},
    {"n": "Cá Đa Giác", "p": 5000000000000000000000000000000000, "loc": "chieu_khong_gian_thu_10", "w": 50},
    {"n": "Khối Tesseract", "p": 10000000000000000000000000000000000, "loc": "chieu_khong_gian_thu_10", "w": 30},
    {"n": "Lươn Vô Tận", "p": 15000000000000000000000000000000000, "loc": "chieu_khong_gian_thu_10", "w": 15},
    {"n": "Quái Vật X", "p": 25000000000000000000000000000000000, "loc": "chieu_khong_gian_thu_10", "w": 4},
    {"n": "💠 Dimension Ruler", "p": 50000000000000000000000000000000000, "loc": "chieu_khong_gian_thu_10", "w": 1},
    {"n": "Cá Điện Tích", "p": 10000000000000000000000000000000000, "loc": "dai_duong_plasma", "w": 50},
    {"n": "Sóng Năng Lượng", "p": 20000000000000000000000000000000000, "loc": "dai_duong_plasma", "w": 30},
    {"n": "Mực Ion", "p": 40000000000000000000000000000000000, "loc": "dai_duong_plasma", "w": 15},
    {"n": "Rồng Plasma", "p": 80000000000000000000000000000000000, "loc": "dai_duong_plasma", "w": 4},
    {"n": "⚡ Pure Energy", "p": 150000000000000000000000000000000000, "loc": "dai_duong_plasma", "w": 1},
    {"n": "Ý Nghĩ Lang Thang", "p": 20000000000000000000000000000000000, "loc": "tam_thuc_vu_tru", "w": 50},
    {"n": "Cá Tri Giác", "p": 50000000000000000000000000000000000, "loc": "tam_thuc_vu_tru", "w": 30},
    {"n": "Mắt Thần", "p": 100000000000000000000000000000000000, "loc": "tam_thuc_vu_tru", "w": 15},
    {"n": "Linh Hồn Vũ Trụ", "p": 200000000000000000000000000000000000, "loc": "tam_thuc_vu_tru", "w": 4},
    {"n": "🧠 The Great Mind", "p": 500000000000000000000000000000000000, "loc": "tam_thuc_vu_tru", "w": 1},
    {"n": "Cá Rơi Tự Do", "p": 50000000000000000000000000000000000, "loc": "vuc_sau_vo_tan", "w": 50},
    {"n": "Cá Áp Suất Max", "p": 100000000000000000000000000000000000, "loc": "vuc_sau_vo_tan", "w": 30},
    {"n": "Quái Vật Đáy Cùng", "p": 200000000000000000000000000000000000, "loc": "vuc_sau_vo_tan", "w": 15},
    {"n": "Leviathan", "p": 500000000000000000000000000000000000, "loc": "vuc_sau_vo_tan", "w": 4},
    {"n": "⚫ THE ABYSS", "p": 900000000000000000000000000000000000, "loc": "vuc_sau_vo_tan", "w": 1},
    {"n": "Không Tồn Tại", "p": 100000000000000000000000000000000000, "loc": "coi_hu_vo_tuyet_doi", "w": 50},
    {"n": "Bóng Ma Hư Vô", "p": 200000000000000000000000000000000000, "loc": "coi_hu_vo_tuyet_doi", "w": 30},
    {"n": "Sự Biến Mất", "p": 400000000000000000000000000000000000, "loc": "coi_hu_vo_tuyet_doi", "w": 15},
    {"n": "Xóa Sổ Fish", "p": 800000000000000000000000000000000000, "loc": "coi_hu_vo_tuyet_doi", "w": 4},
    {"n": "⬛ NULL", "p": 999999999999999999999999999999999999, "loc": "coi_hu_vo_tuyet_doi", "w": 1},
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
]

# ==========================================
# [4] HỆ THỐNG QUẢN LÝ DỮ LIỆU & BACKUP
# ==========================================
async def safe_send(ctx, content=None, embed=None, view=None):
    try:
        await ctx.send(content=content, embed=embed, view=view)
    except discord.HTTPException as e:
        if e.status == 429:
            await asyncio.sleep(3)
            await ctx.send(content=content, embed=embed, view=view)
        else:
            print(f"Lỗi gửi tin: {e}")
            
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
# [5] GIAO DIỆN (UI) - MENUS & PAGINATION
# ==========================================

class MapsView(View):
    def __init__(self, ctx, user_maps):
        super().__init__(timeout=60)
        self.ctx = ctx
        self.user_maps = user_maps
        self.page = 0
        self.items_per_page = 10
        self.locations_list = list(LOCATIONS.items())
        self.total_pages = (len(self.locations_list) - 1) // self.items_per_page + 1

    def create_embed(self):
        start = self.page * self.items_per_page
        end = start + self.items_per_page
        current_batch = self.locations_list[start:end]
        
        desc = ""
        for k, v in current_batch:
            # Check giá KC hay Money
            if v.get('kc'):
                price_str = f"💎 {v['kc']:,} KC"
            else:
                price_str = f"💰 {v['price']:,}$"

            status = "✅ Đã sở hữu" if k in self.user_maps else price_str
            desc += f"**{v['n']}** (`{k}`)\n└ 💀 Diff: {v['diff']} | {status}\n\n"
            
        embed = discord.Embed(title=f"🗺️ DANH SÁCH BẢN ĐỒ (Trang {self.page + 1}/{self.total_pages})", description=desc, color=0x3498db)
        embed.set_footer(text=f"Tổng số map: {len(self.locations_list)} | 💎 = Mua bằng Kim Cương")
        return embed

    def update_buttons(self):
        self.children[0].disabled = (self.page == 0) # Prev
        self.children[1].disabled = (self.page == self.total_pages - 1) # Next

    @discord.ui.button(label="⬅️ Trước", style=discord.ButtonStyle.secondary)
    async def prev_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.ctx.author.id: return
        self.page -= 1
        self.update_buttons()
        await interaction.response.edit_message(embed=self.create_embed(), view=self)

    @discord.ui.button(label="Sau ➡️", style=discord.ButtonStyle.secondary)
    async def next_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.ctx.author.id: return
        self.page += 1
        self.update_buttons()
        await interaction.response.edit_message(embed=self.create_embed(), view=self)

class HelpSelect(Select):
    def __init__(self):
        options = [
            discord.SelectOption(label="🔰 Người Mới", description="Cách chơi cơ bản từ A-Z", emoji="👶", value="newbie"),
            discord.SelectOption(label="📜 Danh Sách Lệnh", description="Tất cả các lệnh game", emoji="💻", value="commands"),
            discord.SelectOption(label="🗺️ Bản Đồ & Cần Câu", description="Thông tin Map và Cần VIP", emoji="🌍", value="maps"),
            discord.SelectOption(label="💎 Hệ Thống Kim Cương", description="Cách dùng Kim Cương (KC)", emoji="💎", value="kc"),
            discord.SelectOption(label="🎲 Casino", description="Tỷ lệ cược các mini-game", emoji="🎰", value="casino"),
        ]
        super().__init__(placeholder="🔻 Chọn chủ đề bạn cần giúp đỡ...", min_values=1, max_values=1, options=options)

    async def callback(self, interaction: discord.Interaction):
        val = self.values[0]
        embed = discord.Embed(color=0x2f3136)
        
        if val == "newbie":
            embed.title = "🔰 HƯỚNG DẪN TÂN THỦ"
            embed.description = (
                "**1. Khởi đầu:**\n"
                "• Gõ `!cau` để câu cá tại Hồ Làng.\n"
                "• Gõ `!banca` để bán cá lấy tiền.\n\n"
                "**2. Nâng cấp:**\n"
                "• Khi có tiền, gõ `!muacan` để mua cần xịn hơn.\n"
                "• Gõ `!maps` để xem các vùng đất mới. Mua map bằng lệnh `!mua [mã_map]`.\n\n"
                "**3. Kim Cương (KC):**\n"
                "• Dùng tiền để mua KC: `!muakc [số_lượng]`.\n"
                "• KC dùng để mua Map cuối và Cần câu VIP."
            )
        elif val == "commands":
            embed.title = "📜 DANH SÁCH LỆNH"
            embed.add_field(name="🎮 Cơ Bản", value="`!menu`, `!cau`, `!banca`, `!bag`, `!top`", inline=False)
            embed.add_field(name="🛒 Mua Sắm", value="`!maps`, `!mua [mã]`, `!muacan`, `!shop`", inline=False)
            embed.add_field(name="💎 Tài Chính", value="`!muakc [số lượng]`, `!pay @user [tiền]`", inline=False)
            embed.add_field(name="🎲 Giải Trí", value="`!taixiu`, `!baucua`, `!slot`, `!xoso`", inline=False)
            embed.add_field(name="🔮 Vật Phẩm", value="`!muabua [số lượng]` (Mua bùa may mắn)", inline=False)
        elif val == "maps":
            embed.title = "🗺️ BẢN ĐỒ & CẦN CÂU"
            embed.description = "Sử dụng lệnh `!maps` để xem danh sách bản đồ. Có 2 loại tiền tệ:\n\n**💰 Tiền thường:** Mua map/cần cấp thấp.\n**💎 Kim Cương:** Mua map vũ trụ và cần cấp thần."
        elif val == "kc":
            embed.title = "💎 HỆ THỐNG KIM CƯƠNG"
            embed.description = f"**Tỷ giá:** 1 KC = {TY_GIA_KC:,}$\n\n**Công dụng:**\n• Mua 10 Map cuối (Vùng Chân Không -> Hư Vô).\n• Mua Cần câu cấp 26 trở lên.\n• Mua Bùa may mắn."
        elif val == "casino":
            embed.title = "🎲 TỶ LỆ CASINO"
            embed.description = "• **Tài Xỉu:** 1 ăn 1 (Tổng 3-10 Xỉu, 11-18 Tài)\n• **Slot:** 3 hình giống x10, 2 hình x2.\n• **Xổ Số:** 1 ăn 70."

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
        
        current_rod_id = int(u.get('rod', 1)) 
        next_rod_id = current_rod_id + 1
        if next_rod_id in RODS:
            rod_info = RODS[next_rod_id]
            if rod_info.get('kc'):
                price_text = f"💎 {rod_info['kc']:,} KC"
            else:
                price_text = f"💰 {rod_info['price']:,}$"
            rod_text = f"🪝 **{rod_info['n']}**\nGiá: {price_text} | 🎯 Rate: +{rod_info['rate']}"
        else:
            rod_text = "✨ Bạn đã Max Cấp!"
        embed.add_field(name="🎣 Nâng Cấp Cần", value=rod_text, inline=False)
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @discord.ui.button(label="Top BXH", emoji="🏆", style=discord.ButtonStyle.primary, row=0)
    async def top_btn(self, interaction, button):
        sorted_users = sorted(data.items(), key=lambda x: x[1]['money'], reverse=True)[:10]
        desc = ""
        for i, (uid, info) in enumerate(sorted_users, 1):
            desc += f"#{i} **{info['name']}**: {info['money']:,}$ - *{get_title(info['money'])}*\n"
        embed = discord.Embed(title="🏆 BẢNG XẾP HẠNG ĐẠI GIA", description=desc, color=0xffd700)
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @discord.ui.button(label="Túi Đồ", emoji="🎒", style=discord.ButtonStyle.secondary, row=1)
    async def bag_btn(self, interaction, button):
        u = get_user(interaction.user.id)
        if not u['bag']: return await interaction.response.send_message("Túi trống!", ephemeral=True)
        count = {}
        total_val = 0
        for f in u['bag']: 
            count[f['n']] = count.get(f['n'], 0) + 1
            total_val += f['p']
        
        msg = f"💰 **Tổng giá trị:** {total_val:,}$\n\n"
        msg += "\n".join([f"🐟 {k} x{v}" for k,v in count.items()])
        if len(msg) > 1900: msg = msg[:1900] + "\n... (Hãy bán bớt)"
        await interaction.response.send_message(embed=discord.Embed(title="🎒 TÚI CÁ", description=msg, color=0xe67e22), ephemeral=True)

    @discord.ui.button(label="Giải Trí", emoji="🎲", style=discord.ButtonStyle.success, row=1)
    async def game_btn(self, interaction, button):
        msg = "**🎲 GAME CASINO**\n`!taixiu`, `!baucua`, `!xoso`, `!slot`"
        await interaction.response.send_message(embed=discord.Embed(title="🎲 MENU", description=msg, color=0xe91e63), ephemeral=True)

# ==========================================
# [6] LỆNH ADMIN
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
        if channel: await channel.send("🛑 **HẾT GIỜ VÀNG!**")

@bot.command()
async def taocode(ctx, ma: str, tien: int, luot: int = 999):
    if int(ctx.author.id) not in ADMIN_IDS: return
    codes[ma.upper()] = {"val": tien, "left": luot}
    await save_system()
    await ctx.send(f"✅ Code `{ma.upper()}`: {tien:,}$ ({luot} lượt)")

@bot.command()
async def thongbao(ctx, *, noidung: str):
    if int(ctx.author.id) not in ADMIN_IDS: return
    channel = bot.get_channel(ID_KENH_THONG_BAO)
    if channel:
        embed = discord.Embed(title="📢 THÔNG BÁO", description=noidung, color=0xe74c3c)
        embed.set_footer(text=f"Admin: {ctx.author.name}")
        await channel.send(embed=embed, allowed_mentions=discord.AllowedMentions.none()) 
        await ctx.send("✅ Đã gửi (Không ping everyone).")
    else: await ctx.send("❌ Không tìm thấy kênh thông báo.")

@bot.command()
async def congtien(ctx, member: discord.Member, amount: int):
    if int(ctx.author.id) not in ADMIN_IDS: return
    u = get_user(member.id)
    u['money'] += amount
    await save_system()
    await ctx.send(f"✅ Đã cộng **{amount:,}$** cho {member.name}")

@bot.command()
async def congkc(ctx, member: discord.Member, amount: int):
    if int(ctx.author.id) not in ADMIN_IDS: return
    u = get_user(member.id)
    u['kc'] += amount
    await save_system()
    await ctx.send(f"✅ Đã cộng **{amount:,} KC** cho {member.name}")

@bot.command()
async def trutien(ctx, member: discord.Member, amount: int):
    if int(ctx.author.id) not in ADMIN_IDS: return
    u = get_user(member.id)
    u['money'] -= amount
    if u['money'] < 0: u['money'] = 0
    await save_system()
    await ctx.send(f"✅ Đã trừ **{amount:,}$** của {member.name}")

@bot.command()
async def setrod(ctx, member: discord.Member, rod_lvl: int):
    if int(ctx.author.id) not in ADMIN_IDS: return
    u = get_user(member.id)
    u['rod'] = rod_lvl
    await save_system()
    await ctx.send(f"✅ Đã set cần cấp {rod_lvl} cho {member.name}")

@bot.command()
async def check(ctx, member: discord.Member):
    if int(ctx.author.id) not in ADMIN_IDS: return
    u = get_user(member.id)
    msg = f"👤 **{member.name}**\n💰 Tiền: {u['money']:,}\n💎 KC: {u['kc']:,}\n🎣 Cần: {u['rod']}\n🗺️ Maps: {len(u['maps'])}"
    await ctx.send(msg)

@bot.command()
async def reset(ctx, member: discord.Member):
    if int(ctx.author.id) not in ADMIN_IDS: return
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
    rod_info = RODS.get(rod_id, {"n": f"Cần Cấp {rod_id}", "rate": 0})
    
    total_maps = len(LOCATIONS)
    user_maps_count = len(u.get('maps', []))
    map_progress = int((user_maps_count / total_maps) * 100)
    progress_bar = "▓" * (map_progress // 10) + "░" * (10 - (map_progress // 10))

    # Tính thời gian bùa
    now = time.time()
    if u['luck_end'] > now:
        diff = int(u['luck_end'] - now)
        mins, secs = divmod(diff, 60)
        luck_status = f"🍀 Đang bật ({mins}p {secs}s)"
    else:
        luck_status = "❌ Chưa kích hoạt"

    embed = discord.Embed(title=f"🎣 MENU NGƯ DÂN", description=f"Chào **{ctx.author.name}**! Hôm nay bạn muốn làm gì?", color=0x2ecc71)
    if ctx.author.display_avatar: embed.set_thumbnail(url=ctx.author.display_avatar.url)
    
    embed.add_field(name="💳 Tài Chính", value=f"💵 **{u['money']:,}$**\n💎 **{u['kc']:,} KC**", inline=True)
    embed.add_field(name="🎣 Trang Bị", value=f"**{rod_info['n']}**\n🎯 Rate: {rod_info['rate']}", inline=True)
    embed.add_field(name="🎒 Hành Trang", value=f"{len(u['bag'])} cá trong túi", inline=True)
    
    embed.add_field(name="🔮 Trạng Thái Bùa", value=luck_status, inline=True)
    embed.add_field(name="🏆 Danh Hiệu", value=f"👑 **{get_title(u['money'])}**", inline=True)
    
    embed.add_field(name="🗺️ Tiến Độ Map", value=f"{progress_bar} {map_progress}%\n({user_maps_count}/{total_maps} vùng đất)", inline=False)
    
    event_status = f"🔥 X{GOLDEN_HOUR['multiplier']} TIỀN BÁN CÁ" if GOLDEN_HOUR["active"] else "💤 Không có sự kiện"
    embed.set_footer(text=f"Server Event: {event_status}")
    
    await ctx.send(embed=embed, view=MainView(ctx))

@bot.command()
async def help(ctx):
    embed = discord.Embed(title="📖 CẨM NANG TOÀN THƯ", description="Hãy chọn một chủ đề bên dưới để xem chi tiết:", color=0x00a8ff)
    await ctx.send(embed=embed, view=HelpView())

@bot.command()
async def cau(ctx, noi: str = "ho_lang"):
    u = get_user(ctx.author.id)
    loc = noi.lower()
    if loc not in LOCATIONS: return await ctx.send("❌ Sai tên map! Gõ `!maps` để xem list.")
    if loc not in u['maps']: return await ctx.send(f"🔒 Bạn chưa mua map `{loc}`!")

    rod_power = RODS.get(int(u['rod']), {"rate": 0})['rate']
    map_diff = LOCATIONS[loc]['diff']

    if rod_power < map_diff:
        chance = 2 
    else:
        chance = int((rod_power - map_diff) * 0.9) 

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
        await save_system() 
        
        msg = f"🎣 Dính! Bạn câu được **{ca['n']}** tại {LOCATIONS[loc]['n']}"
        if is_lucky: msg += " | 🔮 Lucky"
        
        if ca.get('w', 100) <= 2: 
             channel = bot.get_channel(ID_KENH_CA_HIEM)
             if channel:
                 await channel.send(embed=discord.Embed(title="🌟 HÀNG KHỦNG!", description=f"{ctx.author.name} câu được **{ca['n']}** ({ca['p']:,}$)", color=0x9b59b6))
        await ctx.send(msg)
    else:
        await ctx.send(f"💨 Hụt rồi! (Tỷ lệ: {chance}%) - Map này quá khó, hãy nâng cấp cần!")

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
    view = MapsView(ctx, u.get('maps', []))
    view.update_buttons()
    await ctx.send(embed=view.create_embed(), view=view)

@bot.command()
async def mua(ctx, item: str = None):
    if not item: return await ctx.send("Gõ `!mua [mã_map]` (Xem mã trong `!maps`)")
    u = get_user(ctx.author.id)
    item = item.lower()
    
    if item in LOCATIONS:
        info = LOCATIONS[item]
        if item in u['maps']: return await ctx.send("✅ Đã có map này!")
        
        # Kiểm tra mua bằng KC hay Tiền
        if info.get('kc'):
            cost = info['kc']
            if u['kc'] < cost: return await ctx.send(f"❌ Map này cần **{cost:,} KC**!")
            u['kc'] -= cost
            currency = "KC"
        else:
            cost = info['price']
            if u['money'] < cost: return await ctx.send(f"❌ Map này cần **{cost:,}$**!")
            u['money'] -= cost
            currency = "$"

        u['maps'].append(item)
        await save_system()
        await ctx.send(f"🗺️ Mua thành công **{info['n']}** giá {cost:,} {currency}!")
    else: 
        await ctx.send("❌ Không tìm thấy map.")

@bot.command()
async def muacan(ctx):
    u = get_user(ctx.author.id)
    next_lvl = int(u['rod']) + 1
    if next_lvl not in RODS: return await ctx.send("🔥 Max cấp!")
    
    info = RODS[next_lvl]
    
    # Logic mua cần bằng KC hoặc Tiền
    if info.get('kc'):
        cost = info['kc']
        if u['kc'] < cost: return await ctx.send(f"❌ Cần tiếp theo giá **{cost:,} KC**!")
        u['kc'] -= cost
        currency = "KC"
    else:
        cost = info['price']
        if u['money'] < cost: return await ctx.send(f"❌ Cần tiếp theo giá **{cost:,}$**!")
        u['money'] -= cost
        currency = "$"

    u['rod'] = next_lvl
    await save_system()
    await ctx.send(f"🆙 Lên cấp **{info['n']}** (-{cost:,} {currency})!")

@bot.command()
async def muakc(ctx, soluong: int):
    if soluong <= 0: return
    u = get_user(ctx.author.id)
    chi_phi = soluong * TY_GIA_KC
    if u['money'] < chi_phi: return await ctx.send(f"❌ Cần **{chi_phi:,}$** để mua {soluong} KC")
    u['money'] -= chi_phi
    u['kc'] += soluong
    await save_system()
    await ctx.send(f"💎 Đã mua {soluong} KC (Trừ {chi_phi:,}$).")

@bot.command()
async def muabua(ctx, soluong: int = 1):
    u = get_user(ctx.author.id)
    chi_phi = soluong # 1 KC = 1 Bùa 5 phút (Hoặc đổi giá ở đây)
    
    if u['kc'] < chi_phi: return await ctx.send(f"❌ Bạn cần **{chi_phi} KC** để mua bùa!")
    
    u['kc'] -= chi_phi
    add_time = soluong * 300 # 300s = 5 phút
    if u['luck_end'] > time.time(): u['luck_end'] += add_time
    else: u['luck_end'] = time.time() + add_time
    
    await save_system()
    await ctx.send(f"🔮 Đã kích hoạt bùa may mắn {soluong * 5} phút (-{chi_phi} KC).")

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

# ==========================================
# [8] GAME CỜ BẠC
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
# [9] vòng lặp
# ==========================================

@tasks.loop(seconds=60)
async def auto_backup():
    """Tự động lưu file mỗi 60 giây nếu có thay đổi"""
    global IS_DATA_DIRTY
    if IS_DATA_DIRTY:
        await force_save_to_disk()
        IS_DATA_DIRTY = False

@bot.event
async def setup_hook():
    # Khởi tạo session mạng với Header giả lập (nếu cần dùng request)
    bot.session = aiohttp.ClientSession(headers=get_headers())

@bot.event
async def on_ready():
    print(f'🚀 THÀNH CÔNG: Bot đã Online với tên {bot.user}')
    
    # 1. Load Data
    load_database()
    
    # 2. Bắt đầu vòng lặp lưu file
    if not auto_backup.is_running():
        auto_backup.start()
        print("✅ Đã bật hệ thống Auto-Save (60s)")
    
    # 3. Set trạng thái bot
    await bot.change_presence(activity=discord.Game(name="Fishing Master V9 🐟"))

# ======================================================
# [10] chạy bot
# ======================================================
if __name__ == '__main__':
    keep_alive() # Chạy Flask web
    
    if not TOKEN:
        print("❌ LỖI: Thiếu DISCORD_TOKEN trong Environment Variables!")
    else:
        try:
            asyncio.run(bot.start(TOKEN))
        except KeyboardInterrupt:
            # Đóng session khi tắt thủ công
            if hasattr(bot, 'session') and not bot.session.closed:
                asyncio.run(bot.session.close())
        except Exception as e:
            print(f"❌ Lỗi Critical: {e}")
