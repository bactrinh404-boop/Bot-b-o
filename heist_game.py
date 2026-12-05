import discord
from discord.ext import commands
from discord.ui import View, Select, Button
import random
import asyncio
import json
import os
import re
import time

from game_hub import IDLE_TIMEOUT, wait_or_cancel, enter_room
from game_images import HAS_PIL, heist_status_image, heist_result_image, text_file, to_file

HEIST_SHORT = {"HACKER": "Hacker", "DEMO": "Chất Nổ", "GUNNER": "Tay Súng", "DRIVER": "Quái Xế",
               "THIEF": "Siêu Trộm", "DISGUISE": "Ngụy Trang", "MEDIC": "Bác Sĩ", "BOSS": "Ông Trùm",
               "SNIPER": "Xạ Thủ", "ENGINEER": "Kỹ Sư", "NEGOTIATOR": "Đàm Phán", "GHOST": "Bóng Ma",
               "LOCKPICK": "Thợ Khóa", "SCOUT": "Trinh Sát", "CHEMIST": "Hóa Học", "MERC": "Đánh Thuê",
               "ASSASSIN": "Sát Thủ", "FORGER": "Làm Giả", "DRONE": "Drone", "TACTICIAN": "Chiến Thuật",
               "SHADOW": "Vua Bóng Tối", "KINGPIN": "Huyền Thoại", "KAITO": "Kaito Kid",
               "PHANTOM": "Bóng Ảo", "ALCHEMIST": "Giả Kim", "WARDEN": "Hộ Vệ Thép",
               "DOUBLE": "Hai Mang", "SURVIVOR": "Sống Sót", "CHRONO": "Lữ Khách"}

# ==========================================
# CẤU HÌNH ĐỘ KHÓ (đọc từ heist_config.json)
# ==========================================
CONFIG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "heist_config.json")

# Giá trị mặc định: thiếu mục nào trong file JSON thì lấy ở đây
DIFF_DEFAULT = {
    "name": "🟡 Thường", "desc": "",
    "alert_gain_mult": 1.25, "alert_relief_mult": 0.8, "damage_mult": 1.2, "heal_mult": 0.85,
    "loot_mult": 1.1, "start_alert": 5, "alert_creep": 3,
    "event_chance": 0.6, "bad_event_chance": 0.5,
    "ambush_chance": 0.25, "ambush_from_stage": 3, "ambush_damage": [5, 11],
    "max_hp_bonus": 0, "bail_fee": 40000, "stage_seconds": 20, "min_crew": 1,
}
# (thấp nhất, cao nhất) cho từng khóa số — chặn giá trị vô lý làm hỏng game
DIFF_LIMITS = {
    "alert_gain_mult": (0.1, 5), "alert_relief_mult": (0.0, 3), "damage_mult": (0.1, 6), "heal_mult": (0.0, 3),
    "loot_mult": (0.1, 10), "start_alert": (0, 90), "alert_creep": (0, 30),
    "event_chance": (0, 1), "bad_event_chance": (0, 1), "ambush_chance": (0, 1), "ambush_from_stage": (1, 5),
    "max_hp_bonus": (-80, 200), "bail_fee": (0, 5_000_000), "stage_seconds": (8, 120), "min_crew": (1, 8),
}

CFG = {"lobby_timeout_seconds": IDLE_TIMEOUT, "afk_stages_to_cancel": 2, "default_difficulty": "normal",
       "difficulties": {"normal": dict(DIFF_DEFAULT)}}


def _clean_diff(raw):
    d = dict(DIFF_DEFAULT)
    for k, v in (raw or {}).items():
        if k in ("name", "desc"):
            d[k] = str(v)
        elif k == "ambush_damage":
            try:
                lo, hi = int(v[0]), int(v[1])
                d[k] = [max(0, min(lo, hi)), max(0, max(lo, hi))]
            except (TypeError, ValueError, IndexError):
                pass
        elif k in DIFF_LIMITS and isinstance(v, (int, float)) and not isinstance(v, bool):
            lo, hi = DIFF_LIMITS[k]
            d[k] = max(lo, min(hi, v))
    for k in ("start_alert", "alert_creep", "ambush_from_stage", "max_hp_bonus", "bail_fee", "stage_seconds", "min_crew"):
        d[k] = int(d[k])
    return d


def load_config():
    """Nạp heist_config.json → (ok, thông báo). Lỗi thì GIỮ cấu hình đang chạy."""
    try:
        with open(CONFIG_FILE, encoding="utf-8") as f:
            raw = json.load(f)
        diffs = {str(code): _clean_diff(d) for code, d in (raw.get("difficulties") or {}).items()}
        if not diffs:
            return False, "File không có mục `difficulties`."
        default = raw.get("default_difficulty", "normal")
        if default not in diffs:
            default = next(iter(diffs))
        CFG["difficulties"] = diffs
        CFG["default_difficulty"] = default
        CFG["lobby_timeout_seconds"] = int(max(30, min(1800, raw.get("lobby_timeout_seconds", IDLE_TIMEOUT))))
        CFG["afk_stages_to_cancel"] = int(max(1, min(5, raw.get("afk_stages_to_cancel", 2))))
        return True, f"Đã nạp {len(diffs)} độ khó: {', '.join(diffs)}"
    except FileNotFoundError:
        return False, "Không thấy heist_config.json — đang dùng cấu hình mặc định."
    except (json.JSONDecodeError, OSError, AttributeError, TypeError, ValueError) as e:
        return False, f"File cấu hình bị lỗi ({e}) — giữ cấu hình cũ."


def get_diff(code):
    return CFG["difficulties"].get(code) or CFG["difficulties"][CFG["default_difficulty"]]


def diff_codes():
    return list(CFG["difficulties"].keys())


load_config()

# ==========================================
# DỮ LIỆU PHI VỤ CƯỚP NGÂN HÀNG NÂNG CẤP
# ==========================================

HEIST_TARGETS = {
    "bank": {
        "name": "🏦 Ngân Hàng Trung Ương Quốc Gia",
        "stars": "⭐⭐ (Trung Bình)",
        "base_loot": 1200000,
        "alert_mult": 1.05,
        "dmg_mult": 1.05,
        "desc": "Hệ thống laser tiêu chuẩn & két sắt thủy lực. Thích hợp để khởi động băng cướp."
    },
    "museum": {
        "name": "💎 Bảo Tàng Kim Cương Hoàng Gia",
        "stars": "⭐⭐⭐ (Khó)",
        "base_loot": 1800000,
        "alert_mult": 1.25,
        "dmg_mult": 0.95,
        "desc": "Cảm biến nhiệt dày đặc! Báo động tăng nhanh nhưng kho báu cực kỳ giá trị."
    },
    "casino": {
        "name": "🎰 Siêu Sòng Bạc Tỷ Phú Macau",
        "stars": "⭐⭐⭐⭐ (Rất Khó)",
        "base_loot": 2500000,
        "alert_mult": 1.2,
        "dmg_mult": 1.3,
        "desc": "Vệ sĩ vũ trang hạng nặng tuần tra khắp sảnh VIP và hầm tiền."
    },
    "train": {
        "name": "🚂 Chuyến Tàu Chở Vàng Xuyên Lục Địa",
        "stars": "⭐⭐⭐⭐ (Rất Khó)",
        "base_loot": 3000000,
        "alert_mult": 1.3,
        "dmg_mult": 1.25,
        "desc": "Đột kích trên đường ray tốc độ cao! Yêu cầu chất nổ và tay lái thượng hạng."
    },
    "fortknox": {
        "name": "🏛️ Kho Dự Trữ Vàng Liên Bang (Fort Knox)",
        "stars": "⭐⭐⭐⭐⭐ (Cực Hạn)",
        "base_loot": 5000000,
        "alert_mult": 1.4,
        "dmg_mult": 1.45,
        "desc": "Pháo đài bất khả xâm phạm được đặc nhiệm SWAT canh giữ 24/7. Phần thưởng khổng lồ!"
    },
    "swissvault": {
        "name": "🌐 Ngân Hàng Ngầm Thụy Sĩ — Hầm Đen",
        "stars": "⭐⭐⭐⭐⭐⭐ (Huyền Thoại)",
        "base_loot": 7500000,
        "stage6_bonus": 4_000_000,
        "alert_mult": 1.55,
        "dmg_mult": 1.65,
        "min_crew": 3,
        "desc": "Hầm đen của giới tỷ phú: AI giám sát, cửa sinh trắc học, lính đánh thuê tuần tra. Cần tối thiểu 3 thành viên — thưởng cực lớn!"
    },
    "orbital": {
        "name": "🛰️ Ngân Hàng Quỹ Đạo — Hầm Thiên Hà",
        "stars": "⭐⭐⭐⭐⭐⭐⭐ (Thần Thoại)",
        "base_loot": 11000000,
        "stage6_bonus": 7_000_000,
        "alert_mult": 1.7,
        "dmg_mult": 1.8,
        "min_crew": 4,
        "desc": "Hầm vàng trên trạm vũ trụ: laser vệ tinh, drone tự động, biệt đội đặc nhiệm quỹ đạo. Cần tối thiểu 4 thành viên — phần thưởng cao nhất game!"
    },
    "eternal": {
        "name": "⏳ Ngân Hàng Thời Gian — Hầm Vĩnh Cửu",
        "stars": "⭐⭐⭐⭐⭐⭐⭐⭐ (Vĩnh Cửu)",
        "base_loot": 16000000,
        "stage6_bonus": 9_000_000,
        "stage7_bonus": 14_000_000,
        "alert_mult": 1.8,
        "dmg_mult": 1.95,
        "min_crew": 5,
        "rules": True,  # mỗi chặng bốc 1 Luật Hầm (VAULT_RULES)
        "desc": "Hầm nằm ngoài dòng thời gian: mỗi chặng có một LUẬT HẦM khác nhau làm đảo lộn cách chơi. Cần tối thiểu 5 thành viên — thưởng khủng ở chặng 6 và 7!"
    }
}

HEIST_ROLES = {
    "KAITO": {
        "name": "🃏 Kaito Kid", "emoji": "🃏", "price": 1_000_000_000,
        "passive": "Giảm 45% mức tăng Báo động, 40% sát thương, +40% tiền vơ vét; chặng 1-2 giảm thêm 20% Báo động.",
        "skill_name": "⚡ Màn Ảo Thuật Thế Kỷ",
        "skill_desc": "Đánh lạc hướng toàn bộ đội tuần tra: khóa đứng Báo động, miễn sát thương chặng này, **-60% Báo động**, **+60 HP** và **+3,000,000 Vàng**!",
        "code": "KAITO", "pas": {"alert": 0.55, "dmg": 0.60, "loot": 0.40}
    },
    "HACKER": {
        "name": "💻 Hacker Siêu Hạng",
        "emoji": "💻",
        "passive": "Giảm 25% mức tăng Báo động cho cả đội ở mọi chặng.",
        "skill_name": "⚡ Vô Hiệu Hóa Camera",
        "skill_desc": "Xóa ngay -30% Báo động hiện tại và mở khóa cửa từ an toàn!",
        "code": "HACKER"
    },
    "DEMO": {
        "name": "🧨 Chuyên Gia Chất Nổ",
        "emoji": "🧨",
        "passive": "Tăng +25% tiền vơ vét khi phá két sắt & mở lối tắt.",
        "skill_name": "⚡ Thuốc Nổ C4 Siêu Thanh",
        "skill_desc": "Phá tung két phụ thu về ngay +350,000 Vàng tiền mặt (+15% Báo động).",
        "code": "DEMO"
    },
    "GUNNER": {
        "name": "🔫 Tay Súng Hạng Nặng",
        "emoji": "🔫",
        "passive": "Giảm 30% sát thương HP cho cả đội khi đụng độ cảnh sát/SWAT.",
        "skill_name": "⚡ Hỏa Lực Áp Đảo",
        "skill_desc": "Miễn nhiễm sát thương cho cả đội trong chặng này và hồi +15 HP!",
        "code": "GUNNER"
    },
    "DRIVER": {
        "name": "🏎️ Quái Xế Tẩu Thoát",
        "emoji": "🏎️",
        "passive": "Giảm mạnh thiệt hại ở chặng truy đuổi và tăng +15% tốc độ rút lui.",
        "skill_name": "⚡ Drift Xuyên Màn Đêm",
        "skill_desc": "Cắt đuôi trực thăng cảnh sát: giảm -25% Báo động và hồi +10 HP!",
        "code": "DRIVER"
    },
    "THIEF": {
        "name": "🥷 Siêu Trộm Bóng Đêm",
        "emoji": "🥷",
        "passive": "Tự động cuỗm thêm +20% giá trị hiện vật quý hiếm mỗi chặng.",
        "skill_name": "⚡ Bàn Tay Ma Thuật",
        "skill_desc": "Trộm báu vật bí mật trị giá +450,000 Vàng với 0% tiếng động (0% Báo động)!",
        "code": "THIEF"
    },
    "DISGUISE": {
        "name": "🎭 Bậc Thầy Ngụy Trang",
        "emoji": "🎭",
        "passive": "Đánh lừa bảo vệ vòng ngoài, giảm 20% rủi ro chạm trán.",
        "skill_name": "⚡ Giả Dạng Thanh Tra",
        "skill_desc": "Đánh lạc hướng toàn bộ đội tuần tra: khóa đứng Báo động (0% tăng) chặng này!",
        "code": "DISGUISE"
    },
    "MEDIC": {
        "name": "🩺 Bác Sĩ Chiến Trường",
        "emoji": "🩺",
        "passive": "Tự động sơ cứu hồi +8 HP cho cả đội sau mỗi chặng.",
        "skill_name": "⚡ Tiêm Adrenaline",
        "skill_desc": "Hồi ngay +35 HP cho cả băng cướp và ổn định tinh thần!",
        "code": "MEDIC"
    },
    "BOSS": {
        "name": "🎩 Ông Trùm Chỉ Huy",
        "emoji": "🎩",
        "passive": "Toàn đội nhận thêm +15% tổng tiền thưởng khi tẩu thoát thành công.",
        "skill_name": "⚡ Kế Hoạch Dự Phòng B",
        "skill_desc": "Xoay chuyển cục diện: hồi +20 HP, giảm -20% Báo động & cộng +250,000 Vàng!",
        "code": "BOSS"
    },
    "SNIPER": {
        "name": "🎯 Xạ Thủ Bắn Tỉa",
        "emoji": "🎯",
        "passive": "Giảm 15% sát thương HP cho cả đội ở mọi chặng.",
        "skill_name": "⚡ Bắn Tỉa Đèn Pha",
        "skill_desc": "Hạ gục đèn pha & lính canh: **-15% Báo động** và **+12 HP**!",
        "code": "SNIPER", "pas": {"dmg": 0.85}, "fx": {"alert": -15, "hp": 12}
    },
    "ENGINEER": {
        "name": "🔧 Kỹ Sư Điện Tử",
        "emoji": "🔧",
        "passive": "Giảm 10% mức tăng Báo động cho cả đội ở mọi chặng.",
        "skill_name": "⚡ Quá Tải Lưới Điện",
        "skill_desc": "Cắt điện cả khu: **-35% Báo động** và lấy thêm **+120,000 Vàng** từ két điện tử!",
        "code": "ENGINEER", "pas": {"alert": 0.90}, "fx": {"alert": -35, "loot": 120000}
    },
    "NEGOTIATOR": {
        "name": "🗣️ Kẻ Đàm Phán",
        "emoji": "🗣️",
        "passive": "Tăng +10% tiền vơ vét được mỗi chặng nhờ thương lượng.",
        "skill_name": "⚡ Đổi Chác Con Tin",
        "skill_desc": "Câu giờ với cảnh sát: **-20% Báo động**, **+10 HP** và **+200,000 Vàng**!",
        "code": "NEGOTIATOR", "pas": {"loot": 0.10}, "fx": {"alert": -20, "hp": 10, "loot": 200000}
    },
    "GHOST": {
        "name": "🕶️ Bóng Ma Hầm Tối",
        "emoji": "🕶️",
        "passive": "Giảm 5% mức tăng Báo động và 5% sát thương cho cả đội.",
        "skill_name": "⚡ Lẻn Vào Hầm Cấm",
        "skill_desc": "Cuỗm kho báu cấm **+500,000 Vàng** nhưng kinh động bảo vệ (**+10% Báo động**)!",
        "code": "GHOST", "pas": {"alert": 0.95, "dmg": 0.95}, "fx": {"loot": 500000, "alert": 10}
    },
    # --- Nhân vật mới: có "price" = phải mở khóa vĩnh viễn bằng Vàng (nút 🔓 ở sảnh); không có = miễn phí ---
    "LOCKPICK": {
        "name": "🔑 Thợ Khóa Thiên Tài", "emoji": "🔑",
        "passive": "Giảm 5% mức tăng Báo động cho cả đội ở mọi chặng.",
        "skill_name": "⚡ Mở Khóa Trong 3 Giây",
        "skill_desc": "Mở két phụ êm ru: **-15% Báo động** và **+150,000 Vàng**!",
        "code": "LOCKPICK", "pas": {"alert": 0.95}, "fx": {"alert": -15, "loot": 150000}
    },
    "SCOUT": {
        "name": "🔭 Trinh Sát Viên", "emoji": "🔭",
        "passive": "Giảm 7% sát thương HP cho cả đội ở mọi chặng.",
        "skill_name": "⚡ Dò Đường An Toàn",
        "skill_desc": "Vạch lối tránh camera: **-20% Báo động** và **+8 HP**!",
        "code": "SCOUT", "pas": {"dmg": 0.93}, "fx": {"alert": -20, "hp": 8}
    },
    "CHEMIST": {
        "name": "🧪 Nhà Hóa Học Điên", "emoji": "🧪", "price": 50_000_000,
        "passive": "Tăng +12% tiền vơ vét được mỗi chặng.",
        "skill_name": "⚡ Bom Khí Gây Mê",
        "skill_desc": "Hạ gục lính canh: **+25 HP** và **+300,000 Vàng**!",
        "code": "CHEMIST", "pas": {"loot": 0.12}, "fx": {"hp": 25, "loot": 300000}
    },
    "MERC": {
        "name": "🪖 Lính Đánh Thuê", "emoji": "🪖", "price": 80_000_000,
        "passive": "Giảm 20% sát thương HP cho cả đội ở mọi chặng.",
        "skill_name": "⚡ Lá Chắn Sống",
        "skill_desc": "Che chắn đồng đội: **+20 HP**, **-10% Báo động** và **+250,000 Vàng**!",
        "code": "MERC", "pas": {"dmg": 0.80}, "fx": {"hp": 20, "alert": -10, "loot": 250000}
    },
    "ASSASSIN": {
        "name": "🗡️ Sát Thủ Im Lặng", "emoji": "🗡️", "price": 120_000_000,
        "passive": "Giảm 12% mức tăng Báo động và 8% sát thương cho cả đội.",
        "skill_name": "⚡ Nhát Dao Câm Lặng",
        "skill_desc": "Xử lý đội tuần tra không tiếng động: **-30% Báo động** và **+400,000 Vàng**!",
        "code": "ASSASSIN", "pas": {"alert": 0.88, "dmg": 0.92}, "fx": {"alert": -30, "loot": 400000}
    },
    "FORGER": {
        "name": "📜 Thợ Làm Giả Hoàn Hảo", "emoji": "📜", "price": 180_000_000,
        "passive": "Tăng +15% tiền vơ vét và giảm 7% mức tăng Báo động cho cả đội.",
        "skill_name": "⚡ Hộ Chiếu Ngoại Giao",
        "skill_desc": "Qua mặt mọi chốt kiểm soát: **-25% Báo động** và **+600,000 Vàng**!",
        "code": "FORGER", "pas": {"loot": 0.15, "alert": 0.93}, "fx": {"alert": -25, "loot": 600000}
    },
    "DRONE": {
        "name": "🛸 Phi Công Drone", "emoji": "🛸", "price": 250_000_000,
        "passive": "Giảm 15% mức tăng Báo động cho cả đội ở mọi chặng.",
        "skill_name": "⚡ Bầy Drone Gây Nhiễu",
        "skill_desc": "Làm mù camera cả khu: **-35% Báo động**, **+15 HP** và **+500,000 Vàng**!",
        "code": "DRONE", "pas": {"alert": 0.85}, "fx": {"alert": -35, "hp": 15, "loot": 500000}
    },
    "TACTICIAN": {
        "name": "🧠 Chiến Thuật Gia", "emoji": "🧠", "price": 350_000_000,
        "passive": "Giảm 15% mức tăng Báo động, giảm 15% sát thương, +10% tiền vơ vét.",
        "skill_name": "⚡ Kế Hoạch Hoàn Hảo",
        "skill_desc": "Mọi thứ đi đúng kịch bản: **-35% Báo động**, **+20 HP** và **+600,000 Vàng**!",
        "code": "TACTICIAN", "pas": {"alert": 0.85, "dmg": 0.85, "loot": 0.10}, "fx": {"alert": -35, "hp": 20, "loot": 600000}
    },
    "SHADOW": {
        "name": "🌑 Vua Bóng Tối", "emoji": "🌑", "price": 500_000_000,
        "passive": "Giảm 22% mức tăng Báo động, giảm 15% sát thương, +15% tiền vơ vét.",
        "skill_name": "⚡ Màn Đêm Nuốt Chửng",
        "skill_desc": "Cả đội biến mất khỏi radar: **-45% Báo động**, **+25 HP** và **+1,000,000 Vàng**!",
        "code": "SHADOW", "pas": {"alert": 0.78, "dmg": 0.85, "loot": 0.15}, "fx": {"alert": -45, "hp": 25, "loot": 1000000}
    },
    "KINGPIN": {
        "name": "👑 Huyền Thoại Tội Phạm", "emoji": "👑", "price": 800_000_000,
        "passive": "Giảm 30% mức tăng Báo động, giảm 25% sát thương, +25% tiền vơ vét.",
        "skill_name": "⚡ Đế Chế Ngầm",
        "skill_desc": "Gọi viện binh từ thế giới ngầm: **-60% Báo động**, **+40 HP** và **+2,000,000 Vàng**!",
        "code": "KINGPIN", "pas": {"alert": 0.70, "dmg": 0.75, "loot": 0.25}, "fx": {"alert": -60, "hp": 40, "loot": 2000000}
    },
    # --- Nhân vật mới: "price" = mua bằng Vàng; "quest" = (bộ đếm trong hồ sơ, số cần đạt, mô tả nhiệm vụ) ---
    "PHANTOM": {
        "name": "👤 Bóng Ảo Hư Vô", "emoji": "👤", "price": 650_000_000,
        "passive": "Giảm 20% mức tăng Báo động và 10% sát thương cho cả đội.",
        "skill_name": "⚡ Tan Vào Hư Không",
        "skill_desc": "Biến mất khỏi mọi camera: **-40% Báo động**, **+20 HP** và **+1,500,000 Vàng**!",
        "code": "PHANTOM", "pas": {"alert": 0.80, "dmg": 0.90}, "fx": {"alert": -40, "hp": 20, "loot": 1500000}
    },
    "ALCHEMIST": {
        "name": "⚗️ Giả Kim Thuật Sĩ", "emoji": "⚗️", "price": 700_000_000,
        "passive": "Tăng +20% tiền vơ vét và giảm 10% mức tăng Báo động.",
        "skill_name": "⚡ Biến Chì Thành Vàng",
        "skill_desc": "Luyện kim ngay tại hầm: **+35 HP** và **+2,000,000 Vàng**!",
        "code": "ALCHEMIST", "pas": {"loot": 0.20, "alert": 0.90}, "fx": {"hp": 35, "loot": 2000000}
    },
    "WARDEN": {
        "name": "🛡️ Hộ Vệ Thép", "emoji": "🛡️", "price": 400_000_000,
        "passive": "Giảm 25% sát thương HP cho cả đội ở mọi chặng.",
        "skill_name": "⚡ Bức Tường Thép",
        "skill_desc": "Chắn đạn cho cả đội: **+30 HP**, **-15% Báo động** và **+600,000 Vàng**!",
        "code": "WARDEN", "pas": {"dmg": 0.75}, "fx": {"hp": 30, "alert": -15, "loot": 600000}
    },
    "DOUBLE": {
        "name": "🕵️ Điệp Viên Hai Mang", "emoji": "🕵️", "quest": ("heist_wins", 10, "Thắng 10 phi vụ"),
        "passive": "Giảm 10% mức tăng Báo động và +12% tiền vơ vét.",
        "skill_name": "⚡ Báo Cáo Giả",
        "skill_desc": "Đánh lạc hướng cảnh sát: **-25% Báo động** và **+800,000 Vàng**!",
        "code": "DOUBLE", "pas": {"alert": 0.90, "loot": 0.12}, "fx": {"alert": -25, "loot": 800000}
    },
    "SURVIVOR": {
        "name": "💀 Kẻ Sống Sót", "emoji": "💀", "quest": ("heist_hard_wins", 3, "Thắng 3 phi vụ độ khó Khó trở lên"),
        "passive": "Giảm 20% sát thương HP cho cả đội ở mọi chặng.",
        "skill_name": "⚡ Chưa Chết Được Đâu",
        "skill_desc": "Gượng dậy giữa làn đạn: **+30 HP** và **-20% Báo động**!",
        "code": "SURVIVOR", "pas": {"dmg": 0.80}, "fx": {"hp": 30, "alert": -20}
    },
    "CHRONO": {
        "name": "⏳ Lữ Khách Thời Gian", "emoji": "⏳", "quest": ("heist_vault_wins", 2, "Thắng 2 phi vụ ở Hầm Vĩnh Cửu"),
        "passive": "Giảm 15% mức tăng Báo động, 10% sát thương và +10% tiền vơ vét.",
        "skill_name": "⚡ Tua Ngược Thời Gian",
        "skill_desc": "Quay lại trước khi bị phát hiện: **-30% Báo động**, **+20 HP** và **+1,000,000 Vàng**!",
        "code": "CHRONO", "pas": {"alert": 0.85, "dmg": 0.90, "loot": 0.10}, "fx": {"alert": -30, "hp": 20, "loot": 1000000}
    }
}


def gold_short(n):
    return f"{n // 1_000_000_000} tỷ" if n % 1_000_000_000 == 0 else f"{n // 1_000_000}M"


def role_usable(profile, code):
    """Nhân vật không có `price`/`quest` ai cũng dùng được; ngược lại phải nằm trong profile['heist_roles']."""
    r = HEIST_ROLES[code]
    return not (r.get("price") or r.get("quest")) or code in (profile or {}).get("heist_roles", [])


def quest_progress(profile, code):
    key, need, _ = HEIST_ROLES[code]["quest"]
    return f"{min((profile or {}).get(key, 0), need)}/{need}"


def check_quests(profile):
    """Thêm vào profile['heist_roles'] các nhân vật nhiệm vụ đã đạt; trả về danh sách code vừa mở."""
    owned = profile.setdefault("heist_roles", [])
    new = [c for c, r in HEIST_ROLES.items()
           if r.get("quest") and c not in owned and profile.get(r["quest"][0], 0) >= r["quest"][1]]
    owned.extend(new)
    return new


def hard_win(diff_code):
    """Độ khó từ "Khó" trở lên? Khớp theo tên trong heist_config.json (đổi tên bỏ chữ "khó" thì nhiệm vụ này không đếm được)."""
    codes = diff_codes()
    code = diff_code if diff_code in codes else CFG["default_difficulty"]
    start = next((i for i, c in enumerate(codes) if "khó" in CFG["difficulties"][c]["name"].lower()), None)
    return start is not None and codes.index(code) >= start


ROLE_PAGE = 20  # nhân vật mỗi trang menu (Discord: tối đa 25 ô/menu, còn 1 ô cho "Ngẫu nhiên")


def role_page_count():
    return -(-len(HEIST_ROLES) // ROLE_PAGE)


def role_options(page):
    """Các ô của menu chọn nhân vật ở trang `page` (lật vòng tròn)."""
    codes = list(HEIST_ROLES)
    page %= role_page_count()
    opts = [discord.SelectOption(label="🎲 Vai trò Ngẫu nhiên", value="RANDOM", description="Hệ thống tự phân bổ vai trò chuyên môn")]
    for code in codes[page * ROLE_PAGE:(page + 1) * ROLE_PAGE]:
        info = HEIST_ROLES[code]
        if info.get("price"):
            prefix = f"💎 {gold_short(info['price'])} • "
        elif info.get("quest"):
            prefix = f"📜 NV: {info['quest'][2]} • "
        else:
            prefix = ""
        opts.append(discord.SelectOption(label=info["name"], value=code, description=(prefix + info["passive"])[:100]))
    return opts


# Công cụ: "fx" khai báo hiệu ứng (mỗi loại chỉ tính 1 lần cho cả đội, dù nhiều người mang):
#   start_alert (cộng vào Báo động đầu), max_hp (cộng), loot_pct (cộng % quỹ đầu), alert/dmg (nhân hệ số),
#   stage_hp (HP mỗi chặng), last_loot / last_alert (chỉ chặng cuối)
HEIST_GEAR = {
    "NONE": {"name": "🚫 Không mang trang bị", "cost": 0, "desc": "Đi tay không, tiết kiệm chi phí."},
    "JAMMER": {"name": "📡 Thiết Bị Phá Sóng", "cost": 5_000_000,
               "desc": "Giảm -15% mức Báo động khởi đầu của phi vụ.", "fx": {"start_alert": -15}},
    "KEVLAR": {"name": "🦺 Áo Giáp Kevlar", "cost": 8_000_000,
               "desc": "Tăng +25 HP tối đa cho cả băng cướp.", "fx": {"max_hp": 25}},
    "MEDKIT": {"name": "🧰 Hộp Cứu Thương Dã Chiến", "cost": 10_000_000,
               "desc": "Hồi +5 HP cho cả đội sau mỗi chặng.", "fx": {"stage_hp": 5}},
    "DRILL": {"name": "💎 Máy Khoan Kim Cương", "cost": 12_000_000,
              "desc": "Tăng +25% tổng tiền cướp được từ két sắt.", "fx": {"loot_pct": 0.25}},
    "EMP": {"name": "⚡ Bom Xung Điện EMP", "cost": 15_000_000,
            "desc": "Giảm 10% mức tăng Báo động cho cả đội ở mọi chặng.", "fx": {"alert": 0.90}},
    "SMOKE": {"name": "💨 Lựu Đạn Khói", "cost": 18_000_000,
              "desc": "Giảm 10% sát thương HP cho cả đội ở mọi chặng.", "fx": {"dmg": 0.90}},
    "CHOPPER": {"name": "🚁 Trực Thăng Đón Nóc Nhà", "cost": 20_000_000,
                "desc": "Thưởng thêm +350,000 Vàng & giảm 15% Báo động chặng cuối!",
                "fx": {"last_loot": 350000, "last_alert": -15}},
    "NVG": {"name": "🥽 Kính Nhìn Đêm", "cost": 25_000_000,
            "desc": "Giảm -10% Báo động khởi đầu và 5% mức tăng Báo động.", "fx": {"start_alert": -10, "alert": 0.95}},
    "EXO": {"name": "🦾 Bộ Giáp Cơ Khí", "cost": 40_000_000,
            "desc": "Tăng +45 HP tối đa và giảm 8% sát thương cho cả đội.", "fx": {"max_hp": 45, "dmg": 0.92}},
    "THERMITE": {"name": "🔥 Thuốc Nổ Nhiệt Nhôm", "cost": 45_000_000,
                 "desc": "Tăng +40% tổng tiền cướp được từ két sắt.", "fx": {"loot_pct": 0.40}},
    "CLOAK": {"name": "👻 Áo Choàng Tàng Hình", "cost": 60_000_000,
              "desc": "Giảm -25% Báo động khởi đầu và 12% mức tăng Báo động.", "fx": {"start_alert": -25, "alert": 0.88}},
    "ARMORVAN": {"name": "🚚 Xe Bọc Thép Chở Vàng", "cost": 80_000_000,
                 "desc": "Tăng +20% tiền két sắt và thêm +500,000 Vàng ở chặng cuối.",
                 "fx": {"loot_pct": 0.20, "last_loot": 500000}},
    "SATLINK": {"name": "🛰️ Liên Kết Vệ Tinh", "cost": 120_000_000,
                "desc": "Giảm -20% Báo động khởi đầu và 15% mức tăng Báo động.", "fx": {"start_alert": -20, "alert": 0.85}},
    "JET": {"name": "🚀 Phi Cơ Tẩu Thoát Riêng", "cost": 200_000_000,
            "desc": "Thưởng thêm +1,200,000 Vàng & giảm 30% Báo động chặng cuối!",
            "fx": {"last_loot": 1200000, "last_alert": -30}},
    "MAGNET": {"name": "🧲 Nam Châm Vàng", "cost": 30_000_000,
               "desc": "Tăng +30% tổng tiền cướp được từ két sắt.", "fx": {"loot_pct": 0.30}},
    "PARACHUTE": {"name": "🪂 Dù Tẩu Thoát", "cost": 70_000_000,
                  "desc": "Thưởng thêm +900,000 Vàng & giảm 20% Báo động chặng cuối!",
                  "fx": {"last_loot": 900000, "last_alert": -20}},
    "AEGIS": {"name": "🧿 Khiên Năng Lượng", "cost": 55_000_000,
              "desc": "Tăng +35 HP tối đa và giảm 7% sát thương cho cả đội.", "fx": {"max_hp": 35, "dmg": 0.93}},
    "CHRONOWATCH": {"name": "⏱️ Đồng Hồ Ngưng Đọng", "cost": 90_000_000,
                    "desc": "Giảm -18% Báo động khởi đầu và 8% mức tăng Báo động.", "fx": {"start_alert": -18, "alert": 0.92}},
}

# ⚡ FLASH SELL: công cụ giảm 87,5% (món xịn nhất còn 25M) trong 67 năm (đến 02/12/2093). Nhân vật không giảm. Đổi GEAR_SALE_PCT = 0 để tắt.
GEAR_SALE_PCT = 87.5
GEAR_SALE_UNTIL = time.mktime((2093, 12, 2, 0, 0, 0, 0, 0, -1))
if GEAR_SALE_PCT and time.time() < GEAR_SALE_UNTIL:
    for _g in HEIST_GEAR.values():
        _g["list_cost"] = _g["cost"]
        _g["cost"] = round(_g["cost"] * (100 - GEAR_SALE_PCT) / 100)

HEIST_STAGES = [
    ("CHẶNG 1: XÂM NHẬP VÒNG NGOÀI", "Đội hình tiếp cận mục tiêu dưới màn đêm. Camera hồng ngoại và lính gác đang tuần tra dày đặc!"),
    ("CHẶNG 2: BẺ KHÓA HỆ THỐNG AN NINH", "Cánh cửa thép dày 2 mét cùng lưới laser dày đặc chắn ngay trước hành lang dẫn vào hầm ngầm!"),
    ("CHẶNG 3: PHÁ KÉT SẮT & VƠ VÉT TÀI SẢN", "Cửa két trung tâm đã hé mở! Hàng tấn vàng thỏi, tiền mặt và kim cương đang nằm trước mắt!"),
    ("CHẶNG 4: BÁO ĐỘNG ĐỎ & VÒNG VÂY SWAT", "Còi báo động hú vang trời! Đặc nhiệm SWAT đang đổ bộ phong tỏa mọi lối ra!"),
    ("CHẶNG 5: CUỘC RƯỢT ĐUỔI TẨU THOÁT", "Xe tẩu thoát gầm rú lao ra đại lộ trong tiếng còi hụ của hàng chục xe cảnh sát truy đuổi!")
]

# Chặng phụ chèn TRƯỚC chặng tẩu thoát: ngân hàng -> (từ khóa tên độ khó bắt đầu có chặng phụ, chặng).
# Mốc tính theo thứ tự độ khó trong heist_config.json, từ độ khó đó trở lên đều có.
# shortcut: khớp theo tên độ khó (không phân biệt hoa/thường); đổi tên trong JSON thì sửa từ khóa ở đây.
EXTRA_STAGES = {
    "swissvault": [("địa ngục", ("CHẶNG PHỤ: HẦM LÕI AI PHẢN CÔNG", "AI trung tâm phát hiện kẻ xâm nhập, khóa toàn bộ cửa sinh trắc học và thả lính đánh thuê vào hầm lõi!"))],
    "orbital": [("cực khó", ("CHẶNG PHỤ: MẤT TRỌNG LỰC TRÊN TRẠM", "Hệ thống trọng lực hỏng, drone tự động và biệt đội quỹ đạo bao vây khoang chứa vàng!"))],
    "eternal": [("cực khó", ("CHẶNG PHỤ: HẦM LÕI NGƯNG ĐỌNG", "Kim đồng hồ khổng lồ đứng im, lính canh bị đóng băng giữa không trung — nhưng hệ thống phòng thủ lõi đã tỉnh giấc!")),
                ("siêu ác mộng", ("CHẶNG PHỤ: PHÒNG LÕI VĨNH CỬU", "Căn phòng cuối cùng lặp đi lặp lại vô tận. Chỉ kẻ nào phá được vòng lặp mới mang được kho báu ra ngoài!"))],
}


# 💰 Thưởng CHẶNG 6 / CHẶNG 7 = khóa "stage6_bonus" / "stage7_bonus" của mục tiêu trong HEIST_TARGETS (Vàng cộng thẳng vào quỹ).
# Chỉ có tác dụng khi phi vụ đủ 6 / 7 chặng (mục tiêu có chặng phụ, xem EXTRA_STAGES). Đặt 0 hoặc xóa khóa để tắt.
# Quỹ sau đó vẫn được nhân thưởng độ khó như bình thường.


def get_stages(target_code, diff_code=None):
    """Danh sách chặng của phi vụ (đã đánh số lại); chặng tẩu thoát luôn là chặng cuối."""
    stages = list(HEIST_STAGES)
    codes = diff_codes()
    code = diff_code if diff_code in codes else CFG["default_difficulty"]
    for keyword, extra in EXTRA_STAGES.get(target_code, []):
        start = next((i for i, c in enumerate(codes) if keyword in CFG["difficulties"][c]["name"].lower()), None)
        if start is not None and codes.index(code) >= start:
            stages.insert(-1, extra)
    return [(re.sub(r"CHẶNG (\d+|PHỤ)", f"CHẶNG {i}", t), d) for i, (t, d) in enumerate(stages, 1)]

MID_EVENTS = [
    ("💎 Phát hiện ngăn kéo bí mật!", "Băng cướp tìm thấy hộp trang sức cổ: **+250,000 Vàng**!", 250000, 0, 0),
    ("⚡ Mất điện toàn khu vực!", "Hệ thống đèn và camera tắt phụt trong 30 giây: **-12% Báo động**!", 0, -12, 0),
    ("🚨 Cảnh sát trưởng kiểm tra đột xuất!", "Bị phát hiện bất ngờ: **+12% Báo động** và **-8 HP**!", 0, 12, -8),
    ("🚁 Trực thăng rọi đèn pha!", "Cả đội phải ẩn nấp gấp: **+10% Báo động**!", 0, 10, 0),
    ("🧰 Tìm thấy tủ y tế dự phòng!", "Băng cướp tranh thủ băng bó vết thương: **+12 HP**!", 0, 0, 12),
    ("🐕 Chó nghiệp vụ đánh hơi!", "Đàn chó nghiệp vụ lần theo dấu vết: **+8% Báo động** và **-5 HP**!", 0, 8, -5),
    ("🔒 Cửa thép tự khóa!", "Hệ thống dự phòng kích hoạt, phải vòng đường khác: **+15% Báo động**!", 0, 15, 0)
]

# 📜 Luật Hầm: mục tiêu có "rules": True mỗi chặng bốc 1 luật (roll_rules), công khai trước khi chọn hành động.
VAULT_RULES = {
    "SILENT": {"name": "🤫 Im Lặng Tuyệt Đối", "desc": "Vơ vét tăng Báo động **+50%**, Lén lút chỉ tăng **một nửa**."},
    "ANTIMATTER": {"name": "💠 Ngân Khố Phản Vật Chất", "desc": "Tiền cướp **x1.5** nhưng sát thương HP **x1.3**."},
    "GRAVITY": {"name": "🌀 Trọng Lực Đảo", "desc": "Yểm trợ **vô hiệu** (không hồi HP, không giảm Báo động), nhưng Vơ vét **không mất HP**."},
    "TIMELOOP": {"name": "♾️ Vòng Lặp Thời Gian", "desc": "Tuyệt chiêu dùng ở chặng này **không bị tính là đã dùng** — dùng lại được!"},
}


def roll_rules(total, rng=random):
    """Luật cho từng chặng: bốc hết bộ bài 4 luật rồi xáo lại; không bao giờ trùng luật chặng liền trước."""
    out, deck = [], []
    for _ in range(total):
        if not deck:
            deck = list(VAULT_RULES)
            rng.shuffle(deck)
            if out and deck[-1] == out[-1]:
                deck[0], deck[-1] = deck[-1], deck[0]
        out.append(deck.pop())
    return out


def resolve_stage(state, players, idx, target, diff, roles_present, gears_used, rng=random, total=5, rule=None):
    """Tính kết quả 1 chặng. Cập nhật state {hp,max_hp,alert,loot}, trả về danh sách dòng nhật ký.
    `rule`: mã Luật Hầm của chặng này (VAULT_RULES) hoặc None."""
    stage_logs = []
    loot_gain = 0
    alert_delta = 0
    hp_delta = 0
    lock_alert = False
    immune_dmg = False

    # Hiệu ứng bị động đội hình
    alert_reduction = 0.75 if "HACKER" in roles_present else 1.0
    if ("DISGUISE" in roles_present or "KAITO" in roles_present) and idx <= 2:
        alert_reduction *= 0.80
    dmg_reduction = 0.70 if "GUNNER" in roles_present else 1.0
    if "DRIVER" in roles_present and idx == total:
        dmg_reduction *= 0.75
    for rc in roles_present:  # bị động khai báo trong HEIST_ROLES[rc]["pas"]
        pas = HEIST_ROLES[rc].get("pas", {})
        alert_reduction *= pas.get("alert", 1.0)
        dmg_reduction *= pas.get("dmg", 1.0)
    loot_pct = sum(HEIST_ROLES[rc].get("pas", {}).get("loot", 0) for rc in roles_present)
    for gc in sorted(set(gears_used)):
        gf = HEIST_GEAR[gc].get("fx", {})
        alert_reduction *= gf.get("alert", 1.0)
        dmg_reduction *= gf.get("dmg", 1.0)
    if rule == "ANTIMATTER":
        dmg_reduction *= 1.3

    for p in players.values():
        ch = p["choice"]
        r = HEIST_ROLES[p["role"]]
        rcode = p["role"]

        if ch == "SKILL" and not p["skill_used"]:
            p["skill_used"] = True
            if rcode == "HACKER":
                alert_delta -= 30
                loot_gain += 100000
                stage_logs.append(f"💻 **{p['name']}** tung **Vô Hiệu Hóa Camera**: Tắt toàn bộ mắt thần (**-30% Báo động**, **+100,000 Vàng**)!")
            elif rcode == "DEMO":
                loot_gain += 350000
                alert_delta += 15
                stage_logs.append(f"🧨 **{p['name']}** kích nổ **C4 Siêu Thanh**: Thổi tung két phụ (**+350,000 Vàng**, **+15% Báo động**)!")
            elif rcode == "GUNNER":
                immune_dmg = True
                hp_delta += 15
                stage_logs.append(f"🔫 **{p['name']}** xả **Hỏa Lực Áp Đảo**: Đẩy lùi đặc nhiệm SWAT (Miễn sát thương chặng này & **+15 HP**)!")
            elif rcode == "DRIVER":
                alert_delta -= 25
                hp_delta += 10
                stage_logs.append(f"🏎️ **{p['name']}** biểu diễn **Drift Xuyên Màn Đêm**: Cắt đuôi trực thăng (**-25% Báo động**, **+10 HP**)!")
            elif rcode == "THIEF":
                loot_gain += 450000
                stage_logs.append(f"🥷 **{p['name']}** thi triển **Bàn Tay Ma Thuật**: Cuỗm trộm kim cương không gây tiếng động (**+450,000 Vàng**, **0% Báo động**)!")
            elif rcode == "DISGUISE":
                lock_alert = True
                stage_logs.append(f"🎭 **{p['name']}** kích hoạt **Giả Dạng Thanh Tra**: Đánh lừa toàn bộ cảnh sát (Khóa đứng Báo động chặng này)!")
            elif rcode == "KAITO":
                lock_alert = True
                immune_dmg = True
                alert_delta -= 60
                hp_delta += 60
                loot_gain += 3000000
                stage_logs.append(f"🃏 **{p['name']}** tung **Màn Ảo Thuật Thế Kỷ**: Đánh lừa toàn bộ cảnh sát (Khóa đứng Báo động, miễn sát thương, **-60% Báo động**, **+60 HP**, **+3,000,000 Vàng**)!")
            elif rcode == "MEDIC":
                hp_delta += 35
                stage_logs.append(f"🩺 **{p['name']}** tiêm **Adrenaline**: Hồi phục thần tốc **+35 HP** cho toàn đội!")
            elif rcode == "BOSS":
                hp_delta += 20
                alert_delta -= 20
                loot_gain += 250000
                stage_logs.append(f"🎩 **{p['name']}** triển khai **Kế Hoạch Dự Phòng B**: **+20 HP**, **-20% Báo động** & **+250,000 Vàng**!")
            else:  # vai trò mới: hiệu ứng nằm trong HEIST_ROLES[...]["fx"]
                fx = r["fx"]
                alert_delta += fx.get("alert", 0)
                hp_delta += fx.get("hp", 0)
                loot_gain += fx.get("loot", 0)
                stage_logs.append(f"{r['emoji']} **{p['name']}** tung **{r['skill_name']}**: {r['skill_desc']}")
            if rule == "TIMELOOP":
                p["skill_used"] = False
                stage_logs.append(f"♾️ *Vòng Lặp Thời Gian:* tuyệt chiêu của **{p['name']}** quay về — vẫn dùng lại được!")

        elif ch == "STEALTH":
            g = rng.randint(90000, 160000)
            a = rng.randint(4, 9)
            if rule == "SILENT":
                a //= 2
            loot_gain += g
            alert_delta += a
            stage_logs.append(f"🥷 **{p['name']}** ({r['emoji']}) xử lý lén lút: **+{g:,} Vàng**, **+{a}% Báo động**.")

        elif ch == "RUSH":
            g = rng.randint(200000, 340000)
            a = rng.randint(12, 18)
            d = rng.randint(4, 10) if idx >= 3 else rng.randint(0, 5)
            if rule == "SILENT":
                a = int(a * 1.5)
            if rule == "GRAVITY":
                d = 0
            loot_gain += g
            alert_delta += a
            hp_delta -= d
            stage_logs.append(f"💥 **{p['name']}** ({r['emoji']}) vơ vét thần tốc: **+{g:,} Vàng**, **+{a}% Báo động**, **-{d} HP**.")

        else:  # SUPPORT
            h = rng.randint(8, 14)
            a = rng.randint(6, 11)
            if rule == "GRAVITY":
                stage_logs.append(f"🌀 **{p['name']}** ({r['emoji']}) yểm trợ nhưng trọng lực đảo ngược — **vô hiệu**!")
            else:
                hp_delta += h
                alert_delta -= a
                stage_logs.append(f"🛡️ **{p['name']}** ({r['emoji']}) yểm trợ đội hình: **+{h} HP**, **-{a}% Báo động**.")

    # Bị động tăng tiền & hồi máu
    if "DEMO" in roles_present and idx == 3:
        bonus_demo = int(loot_gain * 0.25)
        loot_gain += bonus_demo
        stage_logs.append(f"🧨 *Bị động Chất Nổ:* Phá két siêu tốc cộng thêm **+{bonus_demo:,} Vàng**!")
    if "THIEF" in roles_present:
        bonus_thief = int(loot_gain * 0.20)
        loot_gain += bonus_thief
        stage_logs.append(f"🥷 *Bị động Siêu Trộm:* Vơ vét thêm cổ vật trị giá **+{bonus_thief:,} Vàng**!")
    if loot_pct and loot_gain > 0:
        bonus_loot = int(loot_gain * loot_pct)
        loot_gain += bonus_loot
        stage_logs.append(f"🗣️ *Bị động Đàm Phán:* Mặc cả thêm **+{bonus_loot:,} Vàng**!")
    if "MEDIC" in roles_present:
        hp_delta += 8
        stage_logs.append("🩺 *Bị động Bác Sĩ:* Sơ cứu cuối chặng hồi **+8 HP**!")
    for gc in sorted(set(gears_used)):
        gf = HEIST_GEAR[gc].get("fx", {})
        gl = gf.get("last_loot", 0) if idx == total else 0
        ga = gf.get("last_alert", 0) if idx == total else 0
        gh = gf.get("stage_hp", 0)
        if gl or ga or gh:
            loot_gain += gl
            alert_delta += ga
            hp_delta += gh
            bits = ([f"**+{gl:,} Vàng**"] if gl else []) + ([f"**{ga:+d}% Báo động**"] if ga else []) + ([f"**+{gh} HP**"] if gh else [])
            stage_logs.append(f"🎒 *Trang bị {HEIST_GEAR[gc]['name']}:* " + ", ".join(bits) + "!")

    if rule == "ANTIMATTER" and loot_gain > 0:
        loot_gain = int(loot_gain * 1.5)
        stage_logs.append("💠 *Phản Vật Chất:* tiền cướp được nhân **x1.5** (sát thương HP cũng **x1.3**)!")

    # Áp dụng độ khó địa điểm + độ khó phi vụ
    if alert_delta > 0:
        alert_delta = int(alert_delta * target["alert_mult"] * alert_reduction * diff["alert_gain_mult"])
    elif alert_delta < 0:
        alert_delta = int(alert_delta * diff["alert_relief_mult"])

    creep = 0 if lock_alert else int(diff["alert_creep"] * idx * target["alert_mult"])
    if creep:
        alert_delta += creep
        stage_logs.append(f"📈 *Cảnh sát siết chặt vòng vây:* **+{creep}% Báo động**.")
    if lock_alert and alert_delta > 0:
        alert_delta = 0

    if hp_delta < 0:
        hp_delta = 0 if immune_dmg else -int(abs(hp_delta) * target["dmg_mult"] * dmg_reduction * diff["damage_mult"])
    elif hp_delta > 0:
        hp_delta = int(hp_delta * diff["heal_mult"])

    # Sự kiện ngẫu nhiên giữa chặng
    if rng.random() < diff["event_chance"]:
        bad = [e for e in MID_EVENTS if e[3] > 0 or e[4] < 0]
        good = [e for e in MID_EVENTS if not (e[3] > 0 or e[4] < 0)]
        ev_title, ev_desc, ev_gold, ev_al, ev_hp = rng.choice(bad if rng.random() < diff["bad_event_chance"] else good)
        loot_gain += ev_gold
        if not (lock_alert and ev_al > 0):
            alert_delta += ev_al
        if not (immune_dmg and ev_hp < 0):
            hp_delta += ev_hp
        stage_logs.append(f"\n🎲 **SỰ KIỆN BẤT NGỜ — {ev_title}** {ev_desc}")

    # SWAT phục kích (chỉ có ở độ khó cao)
    if idx >= diff["ambush_from_stage"] and rng.random() < diff["ambush_chance"]:
        lo, hi = diff["ambush_damage"]
        if immune_dmg:
            stage_logs.append("🚁 **SWAT phục kích!** Nhưng Hỏa Lực Áp Đảo đã chặn đứng toàn bộ loạt đạn.")
        else:
            dmg = int(rng.randint(lo, hi) * target["dmg_mult"] * dmg_reduction)
            hp_delta -= dmg
            stage_logs.append(f"🚁 **SWAT phục kích từ nóc nhà!** Cả đội mất **-{dmg} HP**.")

    # 💰 Thưởng chặng 6 (chỉ phi vụ có chặng phụ)
    for n in (6, 7):
        if total >= n and idx == n and target.get(f"stage{n}_bonus", 0):
            b = target[f"stage{n}_bonus"]
            loot_gain += b
            stage_logs.append(f"💰 *Thưởng Chặng {n}:* Kho báu hầm lõi được khuân lên xe — **+{b:,} Vàng**!")

    state["loot"] = max(0, state["loot"] + loot_gain)
    state["alert"] = max(0, min(100, state["alert"] + alert_delta))
    state["hp"] = max(0, min(state["max_hp"], state["hp"] + hp_delta))
    return stage_logs


async def abort_heist(bot, channel, players, reason):
    """Huỷ phi vụ giữa chừng: hoàn tiền trang bị, trả lại lượt chơi, báo kênh."""
    refunds = []
    for pid, p in players.items():
        if p["is_ai"]:
            continue
        u = bot.get_profile(pid)
        paid = p.get("gear_paid", 0)
        u["money"] += paid
        u["heist_games"] = max(0, u.get("heist_games", 1) - 1)
        if paid:
            refunds.append(f"{p['user'].name} (+{paid:,})")
    bot.save_local()
    why = {
        "afk": "⌛ **Phi vụ bị huỷ vì cả băng im lặng quá lâu — không ai ra lệnh.**",
        "host": "🛑 **Phi vụ đã bị huỷ theo lệnh `!huy`.**",
    }.get(reason, "🛑 **Phi vụ đã bị huỷ.**")
    extra = ("\n💸 Hoàn tiền trang bị: " + ", ".join(refunds)) if refunds else ""
    await channel.send(why + extra)


async def _render_status(target, idx, total, hp, max_hp, alert, loot, players):
    """Ảnh trạng thái phi vụ (None nếu thiếu Pillow / lỗi → dùng thanh chữ)."""
    if not HAS_PIL:
        return None
    try:
        crew = [(HEIST_SHORT.get(p["role"], p["role"]), p["role"]) for p in players.values()]
        img = await asyncio.to_thread(heist_status_image, target["name"], idx, total, hp, max_hp, alert, loot, crew)
        return to_file(img, "heist_status.png")
    except Exception as e:
        print(f"⚠️ Lỗi vẽ ảnh phi vụ: {e}")
        return None


async def _render_result(success, target, loot, rows, reason=""):
    if not HAS_PIL:
        return None
    try:
        img = await asyncio.to_thread(heist_result_image, success, target["name"], loot, rows, reason)
        return to_file(img, "heist_result.png")
    except Exception as e:
        print(f"⚠️ Lỗi vẽ ảnh kết quả: {e}")
        return None


def build_heist_bars(hp, max_hp, alert, loot):
    hp_ratio = max(0.0, min(1.0, hp / max(1, max_hp)))
    hp_blocks = round(hp_ratio * 10)
    hp_bar = "🟩" * hp_blocks + "⬛" * (10 - hp_blocks)

    al_ratio = max(0.0, min(1.0, alert / 100.0))
    al_blocks = round(al_ratio * 10)
    al_bar = "🟥" * al_blocks + "⬜" * (10 - al_blocks)

    return (
        f"❤️ **Sinh lực đội:** `{hp}/{max_hp} HP` {hp_bar}\n"
        f"🚨 **Mức Báo động:** `{alert}%/100%` {al_bar}\n"
        f"💰 **Chiến lợi phẩm:** `{loot:,} Vàng`"
    )

# ==========================================
# CÁC MENU TƯƠNG TÁC SẢNH CHỜ
# ==========================================
class TargetSelect(Select):
    def __init__(self, lobby):
        self.lobby = lobby
        options = []
        for code, info in HEIST_TARGETS.items():
            options.append(
                discord.SelectOption(
                    label=f"{info['name']} ({info['stars']})",
                    value=code,
                    description=f"Quỹ cơ bản: {info['base_loot']:,} Vàng"
                )
            )
        super().__init__(placeholder="🎯 Chủ phòng: Chọn mục tiêu đột nhập...", min_values=1, max_values=1, options=options, row=0)

    async def callback(self, interaction: discord.Interaction):
        if self.lobby.started:
            return await interaction.response.send_message("⚠️ Phi vụ đã bắt đầu!", ephemeral=True)
        if interaction.user.id != self.lobby.host.id:
            return await interaction.response.send_message("⛔ Chỉ Ông Trùm lập phòng mới được chọn mục tiêu!", ephemeral=True)
        self.lobby.target_code = self.values[0]
        t = HEIST_TARGETS[self.lobby.target_code]
        await interaction.response.send_message(f"🎯 Đã đổi mục tiêu sang **{t['name']}** (Quỹ cơ bản: **{t['base_loot']:,} Vàng**)!", ephemeral=True)
        await self.lobby.refresh_lobby(interaction)

class RoleSelect(Select):
    def __init__(self, lobby):
        self.lobby = lobby
        super().__init__(min_values=1, max_values=1, options=role_options(lobby.role_page), row=1)
        self.set_page(lobby.role_page)

    def set_page(self, page):
        self.options = role_options(page)
        self.placeholder = f"🎭 Chọn chuyên môn (trang {page % role_page_count() + 1}/{role_page_count()})..."

    async def callback(self, interaction: discord.Interaction):
        if self.lobby.started:
            return await interaction.response.send_message("⚠️ Phi vụ đã bắt đầu!", ephemeral=True)
        uid = interaction.user.id
        if uid not in self.lobby.players:
            return await interaction.response.send_message("⚠️ Hãy bấm **🎭 Tham gia băng** trước khi chọn vai trò!", ephemeral=True)

        choice = self.values[0]
        if choice == "RANDOM":
            self.lobby.players[uid]["preferred_role"] = None
            await interaction.response.send_message("🎲 Bạn đã chọn nhận vai trò **Ngẫu nhiên**.", ephemeral=True)
        elif not role_usable(self.lobby.bot.get_profile(uid), choice):
            r = HEIST_ROLES[choice]
            if r.get("quest"):
                return await interaction.response.send_message(
                    f"🔒 **{r['name']}** mở khóa bằng nhiệm vụ: **{r['quest'][2]}** — tiến độ của bạn: "
                    f"**{quest_progress(self.lobby.bot.get_profile(uid), choice)}**.", ephemeral=True)
            return await interaction.response.send_message(
                f"🔒 **{r['name']}** cần mở khóa vĩnh viễn: **{r['price']:,} Vàng**. Bấm nút **🔓 Mở Khóa Nhân Vật** bên dưới!", ephemeral=True)
        else:
            for pid, pdata in self.lobby.players.items():
                if pid != uid and pdata.get("preferred_role") == choice:
                    return await interaction.response.send_message(f"❌ Vai trò **{HEIST_ROLES[choice]['name']}** đã có đồng đội khác chọn rồi!", ephemeral=True)
            self.lobby.players[uid]["preferred_role"] = choice
            r = HEIST_ROLES[choice]
            await interaction.response.send_message(
                f"✅ Bạn đã đăng ký vai trò **{r['name']}**!\n"
                f"• **Bị động:** {r['passive']}\n"
                f"• **Tuyệt chiêu:** {r['skill_name']} — *{r['skill_desc']}*",
                ephemeral=True
            )
        await self.lobby.refresh_lobby(interaction)

class GearSelect(Select):
    def __init__(self, lobby):
        self.lobby = lobby
        options = []
        for code, info in HEIST_GEAR.items():
            cost_txt = "Miễn phí" if info["cost"] == 0 else f"Giá: {info['cost']:,} Vàng" + (f" 🔥-{GEAR_SALE_PCT:g}%" if info.get("list_cost") else "")
            options.append(
                discord.SelectOption(
                    label=f"{info['name']} ({cost_txt})",
                    value=code,
                    description=info["desc"][:95]
                )
            )
        super().__init__(placeholder="🎒 Chọn trang bị hỗ trợ mang theo (tùy chọn)...", min_values=1, max_values=1, options=options, row=2)

    async def callback(self, interaction: discord.Interaction):
        if self.lobby.started:
            return await interaction.response.send_message("⚠️ Phi vụ đã bắt đầu!", ephemeral=True)
        uid = interaction.user.id
        if uid not in self.lobby.players:
            return await interaction.response.send_message("⚠️ Hãy bấm **🎭 Tham gia băng** trước!", ephemeral=True)

        code = self.values[0]
        gear = HEIST_GEAR[code]
        u = self.lobby.bot.get_profile(uid)
        if u["money"] < gear["cost"]:
            return await interaction.response.send_message(f"❌ Bạn không đủ **{gear['cost']:,} Vàng** để mua trang bị này (Hiện có: {u['money']:,} Vàng)!", ephemeral=True)

        self.lobby.players[uid]["gear"] = code
        await interaction.response.send_message(
            f"🎒 Bạn đã trang bị **{gear['name']}** (Tiền sẽ trừ khi phi vụ chính thức bắt đầu).",
            ephemeral=True
        )
        await self.lobby.refresh_lobby(interaction)

class UnlockSelect(Select):
    def __init__(self, bot, codes):
        self.bot = bot
        options = [discord.SelectOption(label=HEIST_ROLES[c]["name"][:100], value=c,
                                        description=f"{HEIST_ROLES[c]['price']:,} Vàng • {HEIST_ROLES[c]['skill_name']}"[:100])
                   for c in codes]
        super().__init__(placeholder="🔓 Chọn nhân vật muốn mở khóa vĩnh viễn...", min_values=1, max_values=1, options=options)

    async def callback(self, interaction: discord.Interaction):
        code = self.values[0]
        r = HEIST_ROLES[code]
        u = self.bot.get_profile(interaction.user.id)
        owned = u.setdefault("heist_roles", [])
        if code in owned:
            return await interaction.response.send_message("✅ Bạn đã sở hữu nhân vật này rồi!", ephemeral=True)
        if u["money"] < r["price"]:
            return await interaction.response.send_message(
                f"❌ Cần **{r['price']:,} Vàng** để mở khóa **{r['name']}** (Hiện có: {u['money']:,}).", ephemeral=True)
        u["money"] -= r["price"]  # không có await giữa kiểm tra và trừ tiền → không bị mua 2 lần
        owned.append(code)
        self.bot.save_local()
        await interaction.response.edit_message(
            content=f"🔓 Đã mở khóa vĩnh viễn **{r['name']}**! Còn lại **{u['money']:,} Vàng**. Chọn ở menu 🎭 trong sảnh nhé.", view=None)


class HeistLobbyView(View):
    def __init__(self, bot, host, channel_id):
        super().__init__(timeout=CFG["lobby_timeout_seconds"])  # tính theo thời gian KHÔNG AI bấm → 5 phút
        self.bot = bot
        self.host = host
        self.channel_id = channel_id
        self.target_code = "bank"
        self.diff_code = CFG["default_difficulty"]
        self.role_page = 0
        self.players = {}
        self.ai_counter = 0
        self.started = False
        self.message = None

        self.add_item(TargetSelect(self))
        self.add_item(RoleSelect(self))
        self.add_item(GearSelect(self))
        self.diff_btn.label = f"Độ khó: {get_diff(self.diff_code)['name']}"

    def build_embed(self):
        t = HEIST_TARGETS[self.target_code]
        d = get_diff(self.diff_code)
        lines = []
        for pid, p in self.players.items():
            name_tag = f"🤖 **Đồng phạm AI #{abs(pid)}**" if p["is_ai"] else p["user"].mention
            r_code = p.get("preferred_role")
            r_txt = HEIST_ROLES[r_code]["name"] if r_code else "🎲 *Ngẫu nhiên*"
            g_code = p.get("gear", "NONE")
            g_txt = f" | {HEIST_GEAR[g_code]['name']}" if g_code != "NONE" else ""
            lines.append(f"• {name_tag} — **{r_txt}**{g_txt}")

        need = f" • cần tối thiểu **{d['min_crew']}** thành viên" if d["min_crew"] > 1 else ""
        desc = (
            f"🎯 **Mục tiêu:** **{t['name']}** ({t['stars']})\n"
            f"💰 **Quỹ két sắt ước tính:** `{t['base_loot']:,} Vàng`\n"
            f"📜 *{t['desc']}*\n"
            f"🎚️ **Độ khó:** **{d['name']}** — thưởng x{d['loot_mult']:g}{need}\n"
            f"*{d['desc']}*\n\n"
            f"👑 **Chủ mưu:** {self.host.mention}\n"
            f"👥 **Thành viên băng cướp ({len(self.players)}/8):**\n"
            + ("\n".join(lines) if lines else "*Chưa có ai tham gia... Bấm nút **Tham gia băng** bên dưới!*")
        )
        embed = discord.Embed(title="🏦 SẢNH CHỜ: PHI VỤ CƯỚP NGÂN HÀNG THẾ KỶ", description=desc, color=0xe74c3c)
        embed.set_footer(text="1–8 người (thêm Bot AI nếu thiếu) • Chủ mưu bấm [Độ khó] để đổi • 5 phút không ai bấm sảnh tự đóng • !huy để huỷ")
        return embed

    async def refresh_lobby(self, interaction):
        self.diff_btn.label = f"Độ khó: {get_diff(self.diff_code)['name']}"
        try:
            await interaction.message.edit(embed=self.build_embed(), view=self)
        except Exception:
            pass

    async def interaction_check(self, interaction):
        return True  # hết hạn tính lại sau mỗi lượt bấm (cơ chế timeout của discord.py)

    async def cancel_cb(self, reason):
        """Hub gọi khi !huy lúc còn ở sảnh chờ."""
        if self.started:
            return  # đã chạy → vòng lặp phi vụ tự nhận tín hiệu huỷ
        self.started = True
        self.stop()
        self.bot.active_games.discard(self.channel_id)
        self.bot.hub.unregister(f"ch{self.channel_id}")
        if self.message:
            try:
                await self.message.edit(content="🛑 **Sảnh chờ Cướp Ngân Hàng đã bị huỷ.**", embed=None, view=None)
            except Exception:
                pass

    @discord.ui.button(label="Độ khó", style=discord.ButtonStyle.secondary, emoji="🎚️", row=4)
    async def diff_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.started:
            return await interaction.response.send_message("⚠️ Phi vụ đã bắt đầu!", ephemeral=True)
        if interaction.user.id != self.host.id:
            return await interaction.response.send_message("⛔ Chỉ Ông Trùm lập phòng mới được đổi độ khó!", ephemeral=True)
        codes = diff_codes()
        i = codes.index(self.diff_code) if self.diff_code in codes else -1
        self.diff_code = codes[(i + 1) % len(codes)]
        d = get_diff(self.diff_code)
        button.label = f"Độ khó: {d['name']}"
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    @discord.ui.button(label="Tham gia băng", style=discord.ButtonStyle.success, emoji="🎭", row=3)
    async def join_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.started:
            return await interaction.response.send_message("⚠️ Phi vụ đã bắt đầu!", ephemeral=True)
        user = interaction.user
        if user.id in self.players:
            return await interaction.response.send_message("⚠️ Bạn đã có tên trong băng cướp rồi!", ephemeral=True)
        if len(self.players) >= 8:
            return await interaction.response.send_message("❌ Băng cướp đã đủ 8 thành viên!", ephemeral=True)

        self.players[user.id] = {
            "user": user,
            "name": user.name,
            "is_ai": False,
            "preferred_role": None,
            "role": None,
            "gear": "NONE",
            "skill_used": False,
            "choice": None,
            "betray": False
        }
        await interaction.response.send_message(f"🕶️ **{user.name}** đã gia nhập băng cướp! Hãy chọn chuyên môn và trang bị ở menu trên.", ephemeral=True)
        await self.refresh_lobby(interaction)

    @discord.ui.button(label="+ Bot AI", style=discord.ButtonStyle.secondary, emoji="🤖", row=3)
    async def add_ai_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.started:
            return await interaction.response.send_message("⚠️ Phi vụ đã bắt đầu!", ephemeral=True)
        if interaction.user.id != self.host.id:
            return await interaction.response.send_message("⛔ Chỉ chủ mưu mới được gọi thêm đồng phạm AI!", ephemeral=True)
        if len(self.players) >= 8:
            return await interaction.response.send_message("❌ Băng cướp đã đủ 8 người!", ephemeral=True)

        self.ai_counter += 1
        ai_id = -self.ai_counter
        self.players[ai_id] = {
            "user": None,
            "name": f"Đồng phạm AI #{self.ai_counter}",
            "is_ai": True,
            "preferred_role": None,
            "role": None,
            "gear": "NONE",
            "skill_used": False,
            "choice": None,
            "betray": False
        }
        await interaction.response.send_message(f"🤖 Đã tuyển **Đồng phạm AI #{self.ai_counter}** vào đội hình!", ephemeral=True)
        await self.refresh_lobby(interaction)

    @discord.ui.button(label="Rời băng", style=discord.ButtonStyle.secondary, emoji="🚪", row=3)
    async def leave_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.started:
            return await interaction.response.send_message("⚠️ Phi vụ đã bắt đầu!", ephemeral=True)
        uid = interaction.user.id
        if uid not in self.players:
            return await interaction.response.send_message("Bạn chưa tham gia băng cướp này.", ephemeral=True)
        del self.players[uid]
        await interaction.response.send_message("🚪 Bạn đã rút khỏi phi vụ.", ephemeral=True)
        await self.refresh_lobby(interaction)

    @discord.ui.button(label="Bắt đầu Phi vụ!", style=discord.ButtonStyle.danger, emoji="🔥", row=3)
    async def start_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.started:
            return await interaction.response.send_message("⚠️ Phi vụ đang khởi hành!", ephemeral=True)
        if interaction.user.id != self.host.id:
            return await interaction.response.send_message("⛔ Chỉ chủ mưu mới được phát lệnh hành động!", ephemeral=True)
        if len(self.players) < 1:
            return await interaction.response.send_message("⚠️ Cần ít nhất **1 người chơi** bấm Tham gia để bắt đầu!", ephemeral=True)
        tmin = HEIST_TARGETS[self.target_code].get("min_crew", 1)
        if len(self.players) < tmin:
            return await interaction.response.send_message(
                f"⚠️ **{HEIST_TARGETS[self.target_code]['name']}** cần ít nhất **{tmin}** thành viên (tính cả Bot AI). Hiện có {len(self.players)}.", ephemeral=True)
        d = get_diff(self.diff_code)
        if len(self.players) < d["min_crew"]:
            return await interaction.response.send_message(
                f"⚠️ Độ khó **{d['name']}** cần ít nhất **{d['min_crew']}** thành viên (tính cả Bot AI). Hiện có {len(self.players)}.", ephemeral=True)

        # Kiểm tra lại số dư mua trang bị của tất cả người chơi trước khi trừ tiền
        for pid, p in self.players.items():
            if not p["is_ai"]:
                gear = HEIST_GEAR[p["gear"]]
                u = self.bot.get_profile(pid)
                if u["money"] < gear["cost"]:
                    p["gear"] = "NONE"

        for pid, p in self.players.items():
            if not p["is_ai"]:
                gear = HEIST_GEAR[p["gear"]]
                u = self.bot.get_profile(pid)
                u["name"] = p["user"].name
                p["gear_paid"] = gear["cost"]
                if gear["cost"] > 0:
                    u["money"] -= gear["cost"]

        self.started = True
        self.stop()

        # Phân bổ 8 vai trò không trùng lặp
        used_roles = set()
        for p in self.players.values():
            pref = p.get("preferred_role")
            if pref and pref not in used_roles:
                p["role"] = pref
                used_roles.add(pref)

        for pid, p in self.players.items():
            if not p["role"]:
                prof = None if p["is_ai"] else self.bot.get_profile(pid)
                pool = [c for c in HEIST_ROLES if c not in used_roles and role_usable(prof, c)]
                p["role"] = random.choice(pool or [c for c in HEIST_ROLES if role_usable(None, c)])
                used_roles.add(p["role"])

        await interaction.response.edit_message(content="🚐 **XE TẢI ĐEN ĐÃ TỚI ĐIỂM TẬP KẾT! ĐANG PHÂN CÔNG VỊ TRÍ ĐỘT NHẬP...**", embed=None, view=None)
        room, note = await enter_room(self.bot, interaction.channel, "cuop-ngan-hang", self.players)  # sau khi đã phản hồi: tạo phòng có thể mất vài giây
        if note:
            await interaction.edit_original_response(content="🚐 **XE TẢI ĐEN ĐÃ TỚI ĐIỂM TẬP KẾT! ĐANG PHÂN CÔNG VỊ TRÍ ĐỘT NHẬP...**" + note)
        await run_heist_game(self.bot, room, self.players, self.target_code, self.diff_code)

    @discord.ui.button(label="Trang NV", style=discord.ButtonStyle.secondary, emoji="📄", row=4)
    async def page_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.started:
            return await interaction.response.send_message("⚠️ Phi vụ đã bắt đầu!", ephemeral=True)
        self.role_page = (self.role_page + 1) % role_page_count()
        for c in self.children:
            if isinstance(c, RoleSelect):
                c.set_page(self.role_page)
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    @discord.ui.button(label="Mở Khóa Nhân Vật", style=discord.ButtonStyle.primary, emoji="🔓", row=4)
    async def unlock_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        u = self.bot.get_profile(interaction.user.id)
        if check_quests(u):  # hồ sơ cũ đã đủ điều kiện từ trước thì mở luôn
            self.bot.save_local()
        owned = u.get("heist_roles", [])
        locked = [c for c, r in HEIST_ROLES.items() if r.get("price") and c not in owned]
        quests = [f"• {r['name']}: {r['quest'][2]} — **{quest_progress(u, c)}**"
                  for c, r in HEIST_ROLES.items() if r.get("quest") and c not in owned]
        if not locked and not quests:
            return await interaction.response.send_message("🏆 Bạn đã mở khóa toàn bộ nhân vật xịn!", ephemeral=True)
        text = (f"💰 Số dư: **{u['money']:,} Vàng**. Nhân vật mở khóa là **vĩnh viễn**, dùng ở mọi phi vụ."
                if locked else "💰 Bạn đã mua hết nhân vật bán bằng Vàng!")
        if quests:
            text += "\n\n📜 **Nhân vật làm nhiệm vụ** (tự mở khi đạt):\n" + "\n".join(quests)
        if not locked:
            return await interaction.response.send_message(text, ephemeral=True)
        view = View(timeout=60)
        view.add_item(UnlockSelect(self.bot, locked))
        await interaction.response.send_message(text, view=view, ephemeral=True)

    @discord.ui.button(label="Sổ Tay Cướp", style=discord.ButtonStyle.primary, emoji="📖", row=4)
    async def guide_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_message(embed=build_heist_guide_embed(), ephemeral=True)

    async def on_timeout(self):
        if not self.started:
            self.started = True
            if self.channel_id in self.bot.active_games:
                self.bot.active_games.remove(self.channel_id)
            self.bot.hub.unregister(f"ch{self.channel_id}")
            if self.message:
                try:
                    await self.message.edit(content="⌛ **Sảnh chờ Cướp Ngân Hàng đã tự đóng: 5 phút không ai thao tác.**", view=None)
                except:
                    pass

# ==========================================
# GIAO DIỆN CHỌN CHIẾN THUẬT TỪNG CHẶNG
# ==========================================
class StageActionView(View):
    def __init__(self, players, ready_event, seconds=20):
        super().__init__(timeout=seconds)
        self.players = players
        self.ready_event = ready_event

    async def set_choice(self, interaction: discord.Interaction, code: str, label: str):
        uid = interaction.user.id
        if uid not in self.players:
            return await interaction.response.send_message("❌ Bạn không có tên trong băng cướp này!", ephemeral=True)

        p = self.players[uid]
        if code == "SKILL" and p["skill_used"]:
            return await interaction.response.send_message("⚠️ Bạn đã dùng hết **Tuyệt Chiêu Nhân Vật** trong phi vụ này rồi!", ephemeral=True)

        p["choice"] = code
        r = HEIST_ROLES[p["role"]]
        await interaction.response.send_message(f"✅ **{r['name']}** đã chốt hành động: **{label}**", ephemeral=True)

        if all(pl["choice"] is not None for pl in self.players.values() if not pl["is_ai"]):
            self.ready_event.set()

    @discord.ui.button(label="Hành động lén lút", style=discord.ButtonStyle.primary, emoji="🥷", row=0)
    async def btn_stealth(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.set_choice(interaction, "STEALTH", "🥷 Xử lý lén lút & Kỹ thuật (An toàn, ít Báo động)")

    @discord.ui.button(label="Vơ vét tốc độ cao", style=discord.ButtonStyle.danger, emoji="💥", row=0)
    async def btn_rush(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.set_choice(interaction, "RUSH", "💥 Đột kích vơ vét nhanh (Nhiều tiền, tăng Báo động)")

    @discord.ui.button(label="Yểm trợ & Sơ cứu", style=discord.ButtonStyle.secondary, emoji="🛡️", row=0)
    async def btn_support(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.set_choice(interaction, "SUPPORT", "🛡️ Yểm trợ đồng đội (Hồi HP & Giảm Báo động)")

    @discord.ui.button(label="Tuyệt Chiêu Nhân Vật (1 lần/trận)", style=discord.ButtonStyle.success, emoji="⚡", row=1)
    async def btn_skill(self, interaction: discord.Interaction, button: discord.ui.Button):
        uid = interaction.user.id
        if uid in self.players:
            r = HEIST_ROLES[self.players[uid]["role"]]
            await self.set_choice(interaction, "SKILL", f"{r['skill_name']}")
        else:
            await self.set_choice(interaction, "SKILL", "⚡ Tuyệt Chiêu Nhân Vật")

    @discord.ui.button(label="Xem Vai Trò Của Tôi", style=discord.ButtonStyle.secondary, emoji="🪪", row=1)
    async def btn_info(self, interaction: discord.Interaction, button: discord.ui.Button):
        uid = interaction.user.id
        if uid not in self.players:
            return await interaction.response.send_message("❌ Bạn là khán giả trận này!", ephemeral=True)
        p = self.players[uid]
        r = HEIST_ROLES[p["role"]]
        g = HEIST_GEAR[p["gear"]]
        status_sk = "Đã sử dụng ❌" if p["skill_used"] else "Sẵn sàng ✅"
        await interaction.response.send_message(
            f"🪪 **Vai trò:** **{r['name']}**\n"
            f"• **Bị động:** {r['passive']}\n"
            f"• **Tuyệt chiêu ({status_sk}):** {r['skill_name']} — *{r['skill_desc']}*\n"
            f"• **Trang bị:** {g['name']}",
            ephemeral=True
        )

# ==========================================
# CÚ TWIST CUỐI TRẬN: CHIA ĐỀU VS ÔM TIỀN BỎ TRỐN
# ==========================================
class SplitOrStealView(View):
    def __init__(self, players, ready_event):
        super().__init__(timeout=20)
        self.players = players
        self.ready_event = ready_event
        self.voted = set()

    async def cast_decision(self, interaction: discord.Interaction, betray: bool):
        uid = interaction.user.id
        if uid not in self.players:
            return await interaction.response.send_message("❌ Bạn không nằm trong băng cướp này!", ephemeral=True)

        self.players[uid]["betray"] = betray
        self.voted.add(uid)

        msg = (
            "🗡️ Bạn đã bí mật rút súng chuẩn bị **ÔM TIỀN BỎ TRỐN (PHẢN BỘI)**!"
            if betray else
            "🤝 Bạn đã chọn **CHIA ĐỀU SÒNG PHẲNG** với anh em!"
        )
        await interaction.response.send_message(msg, ephemeral=True)

        humans = [pid for pid, pl in self.players.items() if not pl["is_ai"]]
        if all(pid in self.voted for pid in humans):
            self.ready_event.set()

    @discord.ui.button(label="🤝 Chia Đều Sòng Phẳng (+20% Thưởng)", style=discord.ButtonStyle.success)
    async def btn_split(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.cast_decision(interaction, False)

    @discord.ui.button(label="🗡️ Ôm Tiền Bỏ Trốn (Phản Bội)", style=discord.ButtonStyle.danger)
    async def btn_steal(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.cast_decision(interaction, True)

# ==========================================
# VÒNG LẶP CHÍNH CỦA PHI VỤ CƯỚP NGÂN HÀNG
# ==========================================
async def run_heist_game(bot, channel, players, target_code, diff_code=None):
    session = bot.hub.get(f"ch{channel.id}")
    try:
        target = HEIST_TARGETS[target_code]
        diff = get_diff(diff_code)
        gears_used = [p["gear"] for p in players.values()]

        gfx = [HEIST_GEAR[g].get("fx", {}) for g in sorted(set(gears_used))]
        max_hp = max(30, 100 + sum(f.get("max_hp", 0) for f in gfx) + diff["max_hp_bonus"])
        hp = max_hp
        alert = max(0, 10 + diff["start_alert"] + sum(f.get("start_alert", 0) for f in gfx))
        loot = int(target["base_loot"] * (0.27 + 0.25 * len(players)) * (1 + sum(f.get("loot_pct", 0) for f in gfx)))

        roles_present = {p["role"] for p in players.values()}

        crew_lines = []
        for p in players.values():
            if not p["is_ai"]:
                u = bot.get_profile(p["user"].id)
                u["heist_games"] = u.get("heist_games", 0) + 1
            r = HEIST_ROLES[p["role"]]
            g = HEIST_GEAR[p["gear"]]
            tag = f"🤖 {p['name']}" if p["is_ai"] else p["user"].mention
            g_str = f" | 🎒 `{g['name']}`" if p["gear"] != "NONE" else ""
            crew_lines.append(f"• {tag} — **{r['name']}**{g_str}\n  └ *{r['skill_name']}: {r['skill_desc']}*")

        intro = discord.Embed(
            title=f"🎬 KHỞI ĐỘNG PHI VỤ: {target['name'].upper()}",
            description=(
                f"*{target['desc']}*\n"
                f"🎚️ **Độ khó:** {diff['name']} — thưởng cuối x{diff['loot_mult']:g}\n\n"
                f"**👥 ĐỘI HÌNH BĂNG CƯỚP ({len(players)} thành viên):**\n" + "\n".join(crew_lines)
            ),
            color=0xe67e22
        )
        await channel.send(embed=intro)
        await asyncio.sleep(5)

        stages = get_stages(target_code, diff_code)
        total = len(stages)
        rules = roll_rules(total) if target.get("rules") else [None] * total
        escaped = True
        fail_reason = ""
        afk_stages = 0
        full_log = [f"PHI VỤ: {target['name']} | Độ khó: {re.sub(r'[^\\w ]', '', diff['name']).strip()} | Số thành viên: {len(players)}"]

        for idx, (stage_title, stage_desc) in enumerate(stages, 1):
            if session and session.cancelled:
                await abort_heist(bot, channel, players, session.reason)
                return
            for p in players.values():
                p["choice"] = None

            ready_ev = asyncio.Event()
            view = StageActionView(players, ready_ev, diff["stage_seconds"])

            status_file = await _render_status(target, idx, total, hp, max_hp, alert, loot, players)
            embed = discord.Embed(
                title=f"🔥 {stage_title} ({idx}/{total})",
                description=f"*{stage_desc}*" + ("" if status_file else f"\n\n{build_heist_bars(hp, max_hp, alert, loot)}"),
                color=0x3498db if idx < total - 1 else 0xe74c3c
            )
            rule = rules[idx - 1]
            if rule:
                embed.add_field(name=f"📜 Luật Hầm: {VAULT_RULES[rule]['name']}", value=VAULT_RULES[rule]["desc"], inline=False)
            embed.set_footer(text=f"Bạn có {diff['stage_seconds']} giây để chọn chiến thuật hoặc kích hoạt Tuyệt Chiêu Nhân Vật!")
            if status_file:
                embed.set_image(url="attachment://heist_status.png")
                msg = await channel.send(embed=embed, file=status_file, view=view)
            else:
                msg = await channel.send(embed=embed, view=view)

            wres = await wait_or_cancel(session, ready_ev, diff["stage_seconds"])

            try:
                await msg.edit(view=None)
            except:
                pass

            if wres == "cancel":
                await abort_heist(bot, channel, players, session.reason)
                return

            # Không người thật nào bấm gì → đếm chặng "bỏ mặc"
            if any(p["choice"] is not None for p in players.values() if not p["is_ai"]):
                afk_stages = 0
            else:
                afk_stages += 1
                if afk_stages >= CFG["afk_stages_to_cancel"]:
                    await abort_heist(bot, channel, players, "afk")
                    return

            # AI tự chọn hành động thông minh
            for p in players.values():
                if not p["choice"]:
                    if p["is_ai"]:
                        if not p["skill_used"] and (idx >= 3 or alert >= 65 or hp <= 45):
                            p["choice"] = "SKILL"
                        elif alert >= 70:
                            p["choice"] = "STEALTH"
                        elif hp <= 50:
                            p["choice"] = "SUPPORT"
                        else:
                            p["choice"] = random.choice(["STEALTH", "RUSH", "SUPPORT"])
                    else:
                        p["choice"] = "STEALTH"

            state = {"hp": hp, "max_hp": max_hp, "alert": alert, "loot": loot}
            stage_logs = resolve_stage(state, players, idx, target, diff, roles_present, gears_used, total=total, rule=rule)
            full_log.append(f"\n=== {stage_title} ===" + (f" [Luật Hầm: {VAULT_RULES[rule]['name']}]" if rule else ""))
            full_log.extend(stage_logs)
            hp, alert, loot = state["hp"], state["alert"], state["loot"]
            full_log.append(f"-> HP {hp}/{max_hp} | Báo động {alert}% | Chiến lợi phẩm {loot:,}")

            res_embed = discord.Embed(
                title=f"📋 KẾT QUẢ {stage_title}",
                description="\n".join(stage_logs) + f"\n\n{build_heist_bars(hp, max_hp, alert, loot)}",
                color=0x2ecc71 if (hp > 0 and alert < 100) else 0xe74c3c
            )
            await channel.send(embed=res_embed)

            if hp <= 0:
                escaped = False
                fail_reason = "💔 **Toàn đội đã gục ngã dưới làn đạn của đặc nhiệm SWAT!**"
                break
            if alert >= 100:
                escaped = False
                fail_reason = "🚨 **Mức Báo động chạm 100%! Toàn bộ khu vực bị phong tỏa hoàn toàn, băng cướp bị tóm gọn!**"
                break

            await asyncio.sleep(3)

        # KẾT THÚC PHI VỤ
        if not escaped:
            paid = []
            for pid, p in players.items():
                if not p["is_ai"]:
                    u = bot.get_profile(pid)
                    fee = min(u["money"], diff["bail_fee"])
                    u["money"] -= fee
                    paid.append(f"{p['user'].name} (-{fee:,})")
            await bot.save_system()
            fail_embed = discord.Embed(
                title="🚔 PHI VỤ THẤT BẠI — CẢ ĐỘI VÀO TÙ!",
                description=(
                    f"{fail_reason}\n\n"
                    f"💸 Toàn bộ **{loot:,} Vàng** chiến lợi phẩm bị cảnh sát tịch thu!\n"
                    f"⚖️ Tiền bảo lãnh tại đồn cảnh sát: " + (", ".join(paid) if paid else "*(không có người thật)*")
                ),
                color=0x992d22
            )
            fail_img = await _render_result(False, target, loot, [], re.sub(r"[*_`]", "", fail_reason))
            if fail_img:
                fail_embed.set_image(url="attachment://heist_result.png")
                await channel.send(embed=fail_embed, file=fail_img)
            else:
                await channel.send(embed=fail_embed)
            full_log.append(f"\nKẾT QUẢ: THẤT BẠI — {re.sub(r'[*_`]', '', fail_reason)}")
            await channel.send("📎 **Nhật ký phi vụ** (file .txt):", file=text_file(full_log, "nhat_ky_phi_vu.txt"))
            return

        # Bị động Ông Trùm tăng 15% tổng quỹ
        if "BOSS" in roles_present:
            boss_bonus = int(loot * 0.15)
            loot += boss_bonus

        # Thưởng theo độ khó
        if diff["loot_mult"] != 1:
            loot = int(loot * diff["loot_mult"])

        # CÚ TWIST CUỐI TRẬN: CHIA ĐỀU VS PHẢN BỘI (Nếu có >= 2 người chơi thật)
        human_players = [p for p in players.values() if not p["is_ai"]]
        for p in players.values():
            p["betray"] = False

        if len(human_players) >= 2:
            twist_ev = asyncio.Event()
            twist_view = SplitOrStealView(players, twist_ev)
            twist_embed = discord.Embed(
                title="💼 TẨU THOÁT THÀNH CÔNG — GIỜ PHÚT QUYẾT ĐỊNH (20 GIÂY)!",
                description=(
                    f"Xe tẩu thoát đã về đến nhà kho an toàn với **{loot:,} Vàng**!\n\n"
                    f"🤝 **Nếu tất cả cùng Chia Đều:** Mọi người nhận đủ phần chia + **Thưởng Đồng Đội (+20% Vàng)**!\n"
                    f"🗡️ **Nếu có 1–2 kẻ Phản Bội:** Kẻ phản bội cướp **70% tổng quỹ**, những người trung thực chỉ chia 30% còn lại!\n"
                    f"💥 **Nếu từ 3 kẻ trở lên cùng Phản Bội:** Nổ ra đấu súng nội bộ, làm cháy mất **50% số tiền**!"
                ),
                color=0xf1c40f
            )
            t_msg = await channel.send(embed=twist_embed, view=twist_view)
            tres = await wait_or_cancel(session, twist_ev, 20.0)
            try:
                await t_msg.edit(view=None)
            except:
                pass
            if tres == "cancel":
                await abort_heist(bot, channel, players, session.reason)
                return

        traitors = [p for p in players.values() if not p["is_ai"] and p["betray"]]
        loyal_all = [p for p in players.values() if not p["betray"]]
        loyal_humans = [p for p in human_players if not p["betray"]]

        payouts = {}  # pid -> gold
        twist_summary = ""

        if len(traitors) == 0:
            bonus_loot = int(loot * 1.20)
            share = bonus_loot // len(players)
            for pid in players:
                payouts[pid] = share
            twist_summary = f"🤝 **TÌNH ANH EM BẤT DIỆT!** Không ai phản bội! Cả băng nhận thưởng đồng đội (+20%) nâng tổng quỹ lên **{bonus_loot:,} Vàng**!"

        elif len(traitors) <= 2:
            steal_pool = int(loot * 0.70)
            remain_pool = loot - steal_pool
            t_share = steal_pool // len(traitors)
            l_share = (remain_pool // len(loyal_all)) if loyal_all else 0
            for p in traitors:
                payouts[p["user"].id] = t_share
            for pid, p in players.items():
                if not p["betray"]:
                    payouts[pid] = l_share
            t_names = ", ".join([f"**{p['name']}**" for p in traitors])
            twist_summary = f"🗡️ **CÚ LỪA NGOẠN MỤC!** {t_names} đã rút súng phản bội cả băng, ôm trọn **70% tổng quỹ** ({t_share:,} Vàng/người) bỏ trốn!"

        else:
            burned_loot = int(loot * 0.50)
            share = burned_loot // len(players)
            for pid in players:
                payouts[pid] = share
            twist_summary = f"💥 **ĐẤU SÚNG NỘI BỘ ĐẪM MÁU!** Có tới **{len(traitors)} kẻ phản bội** cùng rút súng! Kho tiền bốc cháy mất 50%, chỉ còn **{burned_loot:,} Vàng** chia đều!"

        reward_lines = []
        winners_hall = []
        for pid, p in players.items():
            r = HEIST_ROLES[p["role"]]
            gold = payouts.get(pid, 0)
            if p["is_ai"]:
                reward_lines.append(f"🤖 **{p['name']}** [{r['name']}]: `{gold:,} Vàng`")
                continue

            u = bot.get_profile(pid)
            u["money"] += gold
            bot.money_src[pid] = (f"Cướp Ngân Hàng · {target['name']} · {diff['name']}" + (" · phản bội" if p["betray"] else ""), time.time())
            u["heist_wins"] = u.get("heist_wins", 0) + 1
            u["heist_loot"] = u.get("heist_loot", 0) + gold
            if hard_win(diff_code):
                u["heist_hard_wins"] = u.get("heist_hard_wins", 0) + 1
            if target_code == "eternal":
                u["heist_vault_wins"] = u.get("heist_vault_wins", 0) + 1
            for qc in check_quests(u):
                reward_lines.append(f"🎉 **{p['user'].name}** hoàn thành nhiệm vụ, mở khóa nhân vật **{HEIST_ROLES[qc]['name']}**!")
            tag_betray = "🗡️ *[Phản bội]*" if p["betray"] else "🤝 *[Trung thành]*"
            reward_lines.append(f"💰 **{p['user'].name}** [{r['name']}] {tag_betray}: **+{gold:,} Vàng**")
            winners_hall.append(f"{p['user'].name} (+{gold:,})")

        await bot.save_system()

        win_embed = discord.Embed(
            title=f"🏆 PHI VỤ THÀNH CÔNG RỰC RỠ — {target['name'].upper()} [{diff['name']}]",
            description=(
                f"{twist_summary}\n\n"
                f"**💵 BẢNG CHIA CHIẾN LỢI PHẨM:**\n" + "\n".join(reward_lines)
            ),
            color=0x2ecc71
        )
        win_embed.set_footer(text="Gõ !hoso để xem tài sản hoặc !nangcap để đầu tư quân sự!")
        img_rows = [(p["name"], HEIST_SHORT.get(p["role"], p["role"]), payouts.get(pid, 0), bool(p["betray"]))
                    for pid, p in players.items()]
        win_img = await _render_result(True, target, loot, img_rows)
        if win_img:
            win_embed.set_image(url="attachment://heist_result.png")
            await channel.send(embed=win_embed, file=win_img)
        else:
            await channel.send(embed=win_embed)
        full_log.append(f"\nKẾT QUẢ: THÀNH CÔNG — tổng quỹ {loot:,} Vàng")
        full_log.append(re.sub(r"[*_`]", "", twist_summary))
        await channel.send("📎 **Nhật ký phi vụ** (file .txt):", file=text_file(full_log, "nhat_ky_phi_vu.txt"))

        hall = bot.get_channel(bot.channel_rare)
        if hall and winners_hall:
            await hall.send(embed=discord.Embed(
                title="🏦 BẢNG VÀNG SIÊU TRỘM NGÂN HÀNG",
                description=f"**Mục tiêu:** {target['name']} • **Độ khó:** {diff['name']}\n**Băng cướp:** {', '.join(winners_hall)}",
                color=0xf1c40f
            ))

    finally:
        if channel.id in bot.active_games:
            bot.active_games.remove(channel.id)
        bot.hub.unregister(f"ch{channel.id}")

# ==========================================
# EMBED SỔ TAY HƯỚNG DẪN & COG LỆNH
# ==========================================
def build_heist_guide_embed():
    embed = discord.Embed(
        title="📖 SỔ TAY PHI VỤ CƯỚP NGÂN HÀNG (NÂNG CẤP)",
        description="Gõ `!cuopnganhang` (hoặc `!heist`, `!cuop`) để mở sảnh chờ từ **1–8 người**.",
        color=0xe67e22
    )
    def chunked(lines):  # mỗi field embed tối đa 1024 ký tự
        out, cur = [], ""
        for ln in lines:
            if len(cur) + len(ln) + 1 > 1000:
                out.append(cur)
                cur = ""
            cur += ln + "\n"
        return out + [cur]

    role_lines = [f"• **{v['name']}**" + (f" 💎{gold_short(v['price'])}" if v.get("price") else "")
                  + (f" 📜{v['quest'][2]}" if v.get("quest") else "") + f" — *{v['skill_name']}*"
                  for v in HEIST_ROLES.values()]
    chunks = chunked(role_lines)
    target_lines = [f"• **{v['name']}** {v['stars']} — Quỹ: `{v['base_loot']:,} Vàng`"
                    + (f" • 💰 Chặng 6: `+{v['stage6_bonus']:,}`" if v.get("stage6_bonus") else "")
                    + (f" • 💰 Chặng 7: `+{v['stage7_bonus']:,}`" if v.get("stage7_bonus") else "")
                    + (" • 📜 Luật Hầm mỗi chặng" if v.get("rules") else "")
                    for v in HEIST_TARGETS.values()]
    target_chunks = chunked(target_lines)
    diff_txt = "\n".join(f"• **{v['name']}** — thưởng x{v['loot_mult']:g}, tối thiểu {v['min_crew']} người — *{v['desc']}*"
                         for v in CFG["difficulties"].values())
    embed.add_field(name="🎚️ Độ Khó (Ông Trùm bấm nút Độ khó ở sảnh)", value=diff_txt[:1024], inline=False)
    for i, c in enumerate(target_chunks, 1):
        embed.add_field(name=f"🎯 {len(HEIST_TARGETS)} Mục Tiêu Đột Nhập ({i}/{len(target_chunks)})", value=c, inline=False)
    for i, c in enumerate(chunks, 1):
        embed.add_field(name=f"🎭 {len(role_lines)} Nhân Vật ({i}/{len(chunks)}) • 💎 = mua bằng Vàng • 📜 = làm nhiệm vụ", value=c, inline=False)
    return embed

class HeistCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.command(name="cuopnganhang", aliases=["heist", "cuop"])
    async def cuopnganhang(self, ctx):
        if ctx.channel.id in self.bot.active_games:
            return await ctx.send("⚠️ Kênh này đang có một trò chơi khác diễn ra!")

        self.bot.active_games.add(ctx.channel.id)
        lobby = HeistLobbyView(self.bot, ctx.author, ctx.channel.id)
        self.bot.hub.register(f"ch{ctx.channel.id}", "Cướp Ngân Hàng", ctx.channel.id, ctx.author.id, lobby.cancel_cb)
        lobby.message = await ctx.send(embed=lobby.build_embed(), view=lobby)

    @commands.command(name="dokhocuop", aliases=["dokho", "heistdiff"])
    async def dokhocuop(self, ctx):
        e = discord.Embed(title="🎚️ ĐỘ KHÓ CƯỚP NGÂN HÀNG", color=0xe67e22,
                          description="Ông Trùm bấm nút **Độ khó** ở sảnh chờ để đổi. Chỉnh trong `heist_config.json`.")
        for code, d in CFG["difficulties"].items():
            e.add_field(name=f"{d['name']}  (`{code}`)", inline=False, value=(
                f"*{d['desc']}*\n"
                f"Thưởng **x{d['loot_mult']:g}** • Báo động mở đầu **{10 + d['start_alert']}%** • Tăng thêm mỗi chặng **{d['alert_creep']}%**\n"
                f"Sát thương x{d['damage_mult']:g} • Hồi máu x{d['heal_mult']:g} • SWAT phục kích **{int(d['ambush_chance'] * 100)}%**\n"
                f"Tối thiểu **{d['min_crew']}** người • {d['stage_seconds']}s/chặng • Bảo lãnh **{d['bail_fee']:,}**"))
        await ctx.send(embed=e)

    @commands.command(name="taicauhinh", aliases=["reloadheist"])
    async def taicauhinh(self, ctx):
        if ctx.author.id not in self.bot.admin_ids:
            return
        ok, msg = load_config()
        await ctx.send(("✅ " if ok else "⚠️ ") + msg)

    @commands.command(name="nhanvatcuop", aliases=["heistroles", "vaitrocuop"])
    async def nhanvatcuop(self, ctx):
        await ctx.send(embed=build_heist_guide_embed())

async def setup(bot):
    await bot.add_cog(HeistCog(bot))
