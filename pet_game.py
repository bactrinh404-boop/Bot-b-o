"""
pet_game.py — 🐾 Nuôi Thú Cưng & Thám Hiểm

Lệnh:  !thucung (pet, tc)          — mở chuồng: mua trứng, cho ăn, thám hiểm, nâng cấp, chợ, trang bị, nâng sao
       !chothu                      — mở thẳng Chợ Thú
       !banthu <số #> <giá>         — đăng bán nhanh (vd !banthu 3 50m)

Vòng chơi: mua trứng → ấp (3 phút – 2 giờ) → nở ra thú có độ hiếm → cho ăn lên cấp
→ cử đi thám hiểm 10 phút – 4 giờ → về nhận vàng. Thú hiếm + cấp cao + đồ nâng cấp = nhiều vàng hơn.
Mỗi ngày có 1 trứng thường miễn phí. Thú bán được cho nhau (thuế chợ 5% — vàng biến mất khỏi game).

Dữ liệu nằm trong hồ sơ người chơi (pets, pet_eggs, pet_up, pet_listings...) nên tự được backup cùng DB.
Thời gian lưu bằng mốc timestamp → bot restart không mất tiến độ ấp trứng / thám hiểm.
"""
import asyncio
import datetime
import io
import random
import string
import time
import typing
import unicodedata

import discord
from discord.ext import commands
from discord.ui import View, Select, Button, Modal, TextInput

from game_hub import IDLE_TIMEOUT
from game_images import HAS_PIL, to_file
import pet_images as PI

SP = PI.SPECIES
short = PI.short
BASE_SLOTS, EGG_SLOTS, MAX_LV = 5, 3, 50
BAG_SLOTS = 50   # túi chứa thú: thú mới khi chuồng đầy tự vào đây; shortcut: cố định cho mọi người, muốn nâng cấp được thì thêm vào UPGRADES
STAR_LV = 25   # mỗi ★ thêm cho thú +25 cấp tối đa (★1 = 50, ★5 = 150)
SHINY_RATE, MAX_STAR, DROP_RATE = 0.02, 5, 0.015   # shiny 2%/lần nở • sao tối đa • tỉ lệ rơi phụ kiện/chuyến (chuyến ngắn ~6 lần nên chia 6)
# Đợt 4: gear
MERGE_N, MERGE_FEE = 3, 0.5            # ghép 3 món trùng → bản ✦ (×1,3 chỉ số), phí = 50% giá món: chỗ tiêu vàng của gear
TIME_CUT_MAX, WILD_BOOST_MAX = 0.30, 1.0   # trần giảm thời gian đi (thú) • trần cộng tỉ lệ gặp thú hoang (+100%): chặn thu nhập/số thú tăng vô hạn khi chồng gear
# Bán ngay cho tiệm: giá cố định theo hạng, luôn thấp hơn giá trị kỳ vọng của trứng (không lời khi mua trứng rồi bán ngay) → chợ vẫn là nơi bán giá cao
SELL_NOW = {"C": 20_000, "R": 80_000, "E": 400_000, "L": 3_000_000, "M": 25_000_000}   # X/Z (Giới Hạn) không bán ngay: phải rao chợ
MARKET_TAX = 0.05                        # thuế khi bán — nơi tiêu vàng của chợ
PRICE_MIN, PRICE_MAX, MAX_LISTINGS = 10_000, 5_000_000_000, 5

# (tên, giá, XP)
FOODS = {"carot": ("🥕 Cà Rốt", 8_000, 18), "quy": ("🍪 Bánh Quy", 20_000, 50), "ca": ("🐟 Cá Tươi", 50_000, 140),
         "thit": ("🍖 Thịt Nướng", 100_000, 300), "banh": ("🍰 Bánh Kem", 250_000, 800),
         "trai": ("🍎 Trái Thần", 500_000, 2000), "mat": ("🍯 Mật Ong Vàng", 1_000_000, 4500),
         "keo": ("💎 Kẹo Pha Lê", 3_000_000, 15_000), "rong": ("🐉 Thịt Rồng", 10_000_000, 55_000)}
# (tên, giây đi, vàng gốc, rủi ro về tay trắng)
DESTS = {"suoi": ("🏞️ Suối Nhỏ", 60, 350, 0.02), "dong": ("🌾 Đồng Cỏ", 3 * 60, 1_100, 0.03),
         "bai": ("🏖️ Bãi Biển", 5 * 60, 1_900, 0.04),
         "rung": ("🌲 Rừng Rậm", 10 * 60, 4_200, 0.05), "sanho": ("🌊 Bãi San Hô", 20 * 60, 9_300, 0.07),
         "hang": ("🕳️ Hang Động Pha Lê", 30 * 60, 16_700, 0.10), "nuituyet": ("⛰️ Núi Tuyết", 45 * 60, 28_500, 0.12),
         "samac": ("🏜️ Sa Mạc Cổ Đại", 3600, 43_300, 0.15), "nuilua": ("🌋 Núi Lửa", 5400, 72_000, 0.18),
         "dao": ("🏝️ Đảo Thần Bí", 2 * 3600, 108_000, 0.22), "may": ("☁️ Thành Phố Mây", 3 * 3600, 180_000, 0.25),
         "tinhvan": ("🌌 Cổng Tinh Vân", 4 * 3600, 280_000, 0.30),
         "dainguyen": ("🏛️ Đền Thần Cổ", 5 * 3600, 400_000, 0.35), "vucsau": ("🌊 Vực Biển Sâu", 6 * 3600, 540_000, 0.38),
         "thienha": ("🪐 Thiên Hà Xa", 8 * 3600, 800_000, 0.42), "longdia": ("🐲 Long Địa", 10 * 3600, 1_100_000, 0.45),
         "hukhong": ("🕳️ Cõi Hư Không", 12 * 3600, 1_500_000, 0.48),
         # điểm sự kiện: chỉ xuất phát được khi thời tiết hiện tại đúng (xem EVENT_DEST); đi ≤ 2 giờ nên gọn trong một khối thời tiết
         "matbao": ("⛈️ Mắt Bão", 5400, 120_000, 0.20), "saoroi": ("🌠 Bãi Sao Rơi", 2 * 3600, 160_000, 0.20),
         "vucvong": ("🌈 Vườn Cầu Vồng", 3600, 100_000, 0.15), "nguyet": ("🌘 Điện Nguyệt Thực", 2 * 3600, 300_000, 0.20)}
EVENT_DEST = {"matbao": "bao", "saoroi": "saobang", "vucvong": "cauvong", "nguyet": "nguyetthuc"}   # điểm → thời tiết mở cửa
# (tên, mô tả mỗi cấp, giá cơ bản, cấp tối đa) — giá cấp k = giá * (k+1)^2
UPGRADES = {"balo": ("🎒 Balo Thám Hiểm", "+8% vàng", 2_000_000, 5),
            "laban": ("🧭 La Bàn Cổ", "-6% thời gian đi", 3_000_000, 5),
            "bua": ("🍀 Bùa May Mắn", "-2% rủi ro, +3% kho báu x2", 2_500_000, 5),
            "chuong": ("🏠 Mở Rộng Chuồng", "+2 chỗ nuôi", 5_000_000, 5)}

# ---- Đợt 1: thời tiết • thú hoang • mảnh linh hồn • thú Giới Hạn • lai tạo ----
# Thời tiết toàn server: tính thẳng từ đồng hồ (khối 3 giờ giờ VN) nên không lưu DB và mọi người thấy như nhau.
WEATHER_BLOCK, WEATHER_DEBUFF = 3 * 3600, 0.85
# mã: (tên, trọng số, vùng được buff, hệ số buff, vùng bị debuff | None) — trọng số là tương đối (tổng 135); nguyệt thực + cầu vồng + cực quang hiếm
WEATHER = {"nang": ("☀️ Nắng", 28, "rung", 1.15, "nuituyet"), "mua": ("🌧️ Mưa", 20, "sanho", 1.15, "samac"),
           "suongmu": ("🌫️ Sương mù", 13, "hang", 1.20, "rung"), "tuyet": ("❄️ Tuyết", 12, "nuituyet", 1.20, "nuilua"),
           "bao": ("⛈️ Bão", 12, "may", 1.20, "dao"), "saobang": ("🌠 Mưa sao băng", 10, "tinhvan", 1.25, "may"),
           "cauvong": ("🌈 Cầu vồng", 3, "dao", 1.50, None), "nguyetthuc": ("🌘 Nguyệt thực", 2, "nuilua", 1.50, None),
           "gio": ("🌬️ Gió Lớn", 8, "dong", 1.20, "bai"), "nonggat": ("🥵 Nắng Gắt", 6, "samac", 1.20, "suoi"),
           "giongset": ("🌩️ Giông Sét", 5, "longdia", 1.25, "dainguyen"), "trieu": ("🌊 Thủy Triều Dâng", 4, "vucsau", 1.25, "suoi"),
           "trangram": ("🌕 Trăng Rằm", 3, "dainguyen", 1.25, "hukhong"), "binhminh": ("🌅 Bình Minh Vàng", 3, "bai", 1.20, None),
           "cucquang": ("🌌 Cực Quang", 2, "thienha", 1.35, None), "muaphun": ("🌂 Mưa Phùn", 4, "suoi", 1.20, "nuilua")}
# chi tiết hiển thị (!thoitiet): (nhiệt độ °C thấp/cao, gió km/h thấp/cao, độ ẩm % thấp/cao, mô tả) — chỉ là chỉ số cho vui, không ảnh hưởng vàng
WEATHER_INFO = {"nang": (28, 36, 5, 15, 40, 60, "Trời quang mây tạnh, rừng cây tràn đầy sức sống."),
                "mua": (21, 26, 10, 25, 80, 95, "Mưa đều hạt, san hô lấp lánh còn sa mạc thì lầy lội."),
                "suongmu": (15, 20, 0, 8, 90, 100, "Sương trắng phủ kín lối, hang động hóa huyền ảo."),
                "tuyet": (-8, 0, 5, 20, 70, 90, "Tuyết rơi trắng xóa, núi cao lạnh buốt."),
                "bao": (24, 29, 50, 90, 85, 100, "Bão lớn gào thét, sóng dữ đánh vào đảo hoang."),
                "saobang": (10, 18, 0, 10, 30, 50, "Đêm quang đãng, sao băng vạch ngang Cổng Tinh Vân."),
                "cauvong": (22, 27, 5, 15, 65, 80, "Mưa vừa tạnh, cầu vồng bảy sắc bắc qua đảo."),
                "nguyetthuc": (12, 18, 0, 10, 40, 60, "Mặt trăng bị che khuất, núi lửa đỏ rực trong bóng tối."),
                "gio": (22, 28, 35, 60, 40, 60, "Gió lùa qua đồng cỏ, sóng dữ khiến bãi biển khó đi."),
                "nonggat": (38, 45, 0, 10, 10, 25, "Nắng như đổ lửa — sa mạc rực nóng, suối nhỏ cạn dần."),
                "giongset": (24, 28, 30, 65, 80, 95, "Mây đen kéo kín, sấm sét giáng xuống Long Địa."),
                "trieu": (25, 30, 10, 25, 70, 90, "Thủy triều dâng cao, vực sâu cuộn sóng xanh thẳm."),
                "trangram": (20, 25, 0, 10, 50, 70, "Trăng rằm sáng vằn vặc, đền cổ rực sáng, hư không tối thẳm."),
                "binhminh": (22, 26, 5, 15, 60, 80, "Bình minh vàng rực rỡ trải dài trên bãi biển."),
                "cucquang": (-5, 5, 0, 10, 20, 40, "Cực quang xanh tím vắt ngang trời Thiên Hà Xa."),
                "muaphun": (20, 24, 0, 10, 85, 98, "Mưa phùn lất phất, suối trong veo, núi lửa nguội bớt.")}
SEASON_DAYS = 30                         # một mùa Giới Hạn = 30 ngày
LIMITED_RATE = {"X": 0.04, "Z": 0.02}    # /chuyến thành công đúng vùng + thời tiết của loài đó
LIMITED_CAP = {"X": 8, "Z": 3}           # tối đa số con MỖI LOÀI, MỖI MÙA, toàn server
ANNOUNCE = ("L", "M", "X", "Z")          # nhận được hạng này thì báo cả kênh
WILD_PER_HOUR = 0.005                    # xác suất gặp thú hoang /chuyến thành công = 0,5% × số giờ đi (trần 5%) — tỉ lệ theo giờ để chuyến 1 phút không spam được
KIND_BONUS = 1.10                        # thú có "hệ" (kind) hợp vùng (DEST_KINDS) được +10% vàng ở vùng đó
KIND_NAME = {"cat": "Mèo", "dog": "Chó", "bird": "Chim", "bunny": "Thỏ", "turtle": "Rùa", "dragon": "Rồng"}
HUNT_WILD_RATE = 0.01                     # /lần !santhu gặp thú hoang (vùng bậc thấp: toàn Thường/Hiếm), nhân (1 + chỉ số thú hoang của thú đi săn)
HUNT_SHARD_RATE = 0.04                   # /lần !santhu rơi 1 mảnh (hạng Hiếm, vùng bậc thấp)
# "hệ" (kind) thích vùng nào: quyết định loài thú hoang / mảnh rơi ở vùng đó
DEST_KINDS = {"rung": ("bunny", "bird"), "sanho": ("turtle", "bird"), "hang": ("dog", "turtle"),
              "nuituyet": ("cat", "dog"), "samac": ("cat", "turtle"), "nuilua": ("dragon", "dog"),
              "dao": ("bird", "turtle", "dragon"), "may": ("bird", "dragon"), "tinhvan": ("dragon", "bird", "dog"),
              "suoi": ("turtle", "bird"), "dong": ("bunny", "dog"), "bai": ("turtle", "cat"),
              "dainguyen": ("cat", "dog", "bird"), "vucsau": ("turtle", "dragon"), "thienha": ("bird", "dragon", "cat"),
              "longdia": ("dragon", "dog"), "hukhong": ("dragon", "cat", "bird"),
              "matbao": ("bird", "dragon"), "saoroi": ("cat", "bird"), "vucvong": ("bunny", "bird", "dragon"), "nguyet": ("cat", "dragon")}
SHARD_RARITY = {"rung": "R", "sanho": "R", "hang": "R", "nuituyet": "E", "samac": "E", "nuilua": "E",
                "dao": "L", "may": "L", "tinhvan": "M", "suoi": "R", "dong": "R", "bai": "R", "dainguyen": "E",
                "vucsau": "L", "thienha": "L", "longdia": "M", "hukhong": "M",
                "matbao": "E", "saoroi": "L", "vucvong": "L", "nguyet": "M"}            # vùng nào rơi mảnh hạng nào
SHARD_NEED = {"R": 12, "E": 25, "L": 50, "M": 100}                 # đủ ngần này mảnh → triệu hồi chắc chắn
SUMMON_FEE = {"R": 1_500_000, "E": 15_000_000, "L": 100_000_000, "M": 600_000_000}   # chỗ tiêu vàng
# lai 2 thú CÙNG hạng: (phí, {hạng ra: %}); thứ tự = (giữ hạng, lên hạng); không bao giờ ra M/Giới Hạn
BREED = {"C": (500_000, {"C": 55, "R": 45}), "R": (4_000_000, {"R": 60, "E": 40}), "E": (30_000_000, {"E": 70, "L": 30})}
BREED_SAME = 10                          # hai con trùng loài: +10 điểm % chuyển từ "giữ hạng" sang "lên hạng"

# ---- Đợt 3: kinh tế (nhiệm vụ • mốc bộ sưu tập • vé sự kiện • thưởng săn) ----
HUNT_BASE, HUNT_PER_LV, HUNT_SQ, HUNT_RARITY_EXP = 800, 25, 22, 0.75   # vàng săn = (800 + 25×cấp + 22×cấp²) × hệ số độ hiếm^0.75 × chỉ số vàng của thú (★, Shiny, phụ kiện, thức tỉnh); đầu game vẫn ~0,9k, Lv50 thú Thường ~60k, Thần Thoại ~300k+ (cooldown 60s → ~18M/giờ nếu cày liên tục)
GOLD_MULT_HUNT, GOLD_MULT_TRIP = 2.0, 2.0   # nhân vàng !santhu / thám hiểm (ví u["money"] dùng chung với game khác nên chỉnh ở đây cho gọn); shortcut: một hệ số cho mọi vùng/hạng, muốn cân riêng thì chuyển thành bảng theo vùng
EVENT_TICKET = 0.20                      # vé điểm sự kiện = 20% vàng gốc mỗi thú (đã nhân độ hiếm + cấp): thu lại phần "premium" của sự kiện, tự lớn theo người chơi
LIMITED = ("X", "Z")                     # hạng Giới Hạn: không tính vào mốc số loài vì bị khóa suất theo mùa
ZOO_MILESTONES = {10: 1_000_000, 25: 8_000_000, 40: 40_000_000, 55: 150_000_000, 70: 600_000_000}   # số loài (không Giới Hạn) trong sổ → thưởng một lần
# Đợt 5 — hoạt ảnh GIF. "rare": chỉ chiếu GIF khi rơi đồ/thú hiếm (săn thường = ảnh tĩnh nhỏ) • "always": luôn GIF • "off": chỉ chữ
ANIM_MODE = "rare"
# vùng → cảnh nền của hoạt ảnh (khóa của PI.SCENES)
DEST_SCENE = {"suoi": "rung", "dong": "rung", "bai": "sanho", "rung": "rung", "sanho": "sanho", "hang": "hang", "nuituyet": "tuyet",
              "samac": "sa", "nuilua": "lua", "dao": "sanho", "may": "may", "tinhvan": "dem", "dainguyen": "sa", "vucsau": "sanho",
              "thienha": "dem", "longdia": "lua", "hukhong": "dem", "matbao": "may", "saoroi": "dem", "vucvong": "may", "nguyet": "dem"}
QUEST_UNIT = {"trip": 60_000, "hunt": 10_000, "feed": 40_000, "hatch": 150_000}   # vàng cho mỗi đơn vị mục tiêu (đã ×10), nhân (1 + cấp cao nhất // 10): 1×..6×
QUEST_NAME = {"trip": "Thu hoạch thám hiểm thành công", "hunt": "Đi săn (!santhu)", "feed": "Cho thú ăn", "hatch": "Nở trứng"}
QUEST_WEEK_MULT = 2                      # nhiệm vụ tuần trả gấp đôi trên mỗi đơn vị
DAILY_POOL = (("trip", 3), ("trip", 5), ("hunt", 10), ("hunt", 20), ("feed", 3), ("feed", 6), ("hatch", 1), ("hatch", 2))
WEEKLY_POOL = (("trip", 20), ("trip", 35), ("hunt", 80), ("hunt", 140), ("feed", 25), ("hatch", 6))


# ==========================================
# LOGIC THUẦN (không đụng Discord → dễ test)
# ==========================================
def max_lv(p):
    return MAX_LV + STAR_LV * (p.get("star", 1) - 1)


def xp_need(lv):
    return int(80 * lv ** 1.5)


def upgrade_cost(code, lv):
    return UPGRADES[code][2] * (lv + 1) ** 2


def today():
    return int((time.time() + 7 * 3600) // 86400)   # đổi ngày theo giờ Việt Nam


def fmt_dur(sec):
    sec = max(0, int(sec))
    h, m = sec // 3600, (sec % 3600) // 60
    return f"{h}g {m:02d}p" if h else f"{m}p {sec % 60:02d}s" if m < 5 else f"{m}p"


def parse_gold(text):
    """'50k' '1.5m' '2b' '3tỷ' '120000' → int | None."""
    t = str(text).lower().replace(",", "").replace(" ", "")
    mult = 1
    for suf, m in (("tỷ", 10**9), ("ty", 10**9), ("tr", 10**6), ("k", 10**3), ("m", 10**6), ("b", 10**9)):
        if t.endswith(suf):
            t, mult = t[:-len(suf)], m
            break
    try:
        v = float(t) * mult
    except ValueError:
        return None
    return int(v) if v == v and 0 < v < 10**13 else None


def pstate(u):
    for k, v in (("pets", []), ("pet_eggs", []), ("pet_up", {}), ("pet_seq", 0), ("pet_free", 0),
                 ("pet_listings", []), ("pet_msgs", []), ("pet_gear", {}), ("pet_dex", []),
                 ("pet_zoo_claimed", []), ("pet_hatched", 0), ("pet_streak", 0), ("pet_hunt_at", 0),
                 ("pet_shards", {}), ("pet_ltd", []), ("pet_quest", {}),
                 ("pet_team", []), ("pet_stage", 0), ("pet_arena", {}), ("pet_wins", 0), ("pet_tokens", {}),
                 ("pet_boss", {}), ("pet_mon_at", 0), ("pet_mon_streak", 0), ("pet_ach", []), ("pet_treasures", 0), ("pet_evt_claimed", []), ("pet_bag", [])):
        u.setdefault(k, v)
    now = time.time()
    for e in u["pet_eggs"]:
        e["ready"] = min(e["ready"], now + PI.EGGS[e["t"]]["secs"])
    for p in u["pets"]:
        if p.get("away"):
            p["away"]["end"] = min(p["away"]["end"], now + DESTS[p["away"]["d"]][1])
    return u


def slots(u):
    return BASE_SLOTS + 2 * u["pet_up"].get("chuong", 0)


def no_room(u):
    return len(u["pets"]) >= slots(u) and len(u["pet_bag"]) >= BAG_SLOTS


def full_msg(u):
    return f"🏠 Chuồng ({slots(u)} chỗ) và 🎒 túi ({BAG_SLOTS} chỗ) đều đầy — bán bớt thú hoặc nâng cấp chuồng."


def store(u, pet, force=False):
    """Cho thú vào chuồng, chuồng đầy thì vào túi → 'chuồng' | 'túi' | None (đầy cả hai). force=True: đầy cả hai vẫn nhét vào chuồng (thú Giới Hạn khỏi mất)."""
    where = "chuồng" if len(u["pets"]) < slots(u) else "túi" if len(u["pet_bag"]) < BAG_SLOTS else "chuồng" if force else None
    if where:
        (u["pets"] if where == "chuồng" else u["pet_bag"]).append(pet)
    return where


def bag_tag(where):
    return " 🎒 *(chuồng đầy nên vào túi)*" if where == "túi" else ""


def flat(s):
    """Bỏ dấu + chữ thường để gõ tên loài không dấu cũng khớp."""
    return "".join(c for c in unicodedata.normalize("NFD", s.lower().replace("đ", "d")) if unicodedata.category(c) != "Mn").strip()


def find_species(q):
    """Tên (không dấu cũng được) hoặc mã loài → list mã; khớp nguyên văn thì chỉ trả đúng 1, không thì mọi loài có tên chứa q."""
    q = flat(q).replace("_", " ")
    return [c for c, s in SP.items() if q in (c.replace("_", " "), flat(s["name"]))] or [c for c, s in SP.items() if q and q in flat(s["name"])]


def find_pet(u, pid):
    return next((p for p in u["pets"] if p["id"] == pid), None)


def is_away(p):
    return bool(p.get("away"))


def sync_dex(u):
    """Ghi các loài đang có (kể cả đang rao bán) vào sổ Zoo."""
    for sp in [p["sp"] for p in u["pets"] + u.get("pet_bag", [])] + [L["pet"]["sp"] for L in u["pet_listings"]]:
        if sp not in u["pet_dex"]:
            u["pet_dex"].append(sp)


def new_pet(u, sp, rng=random):
    """Tạo thú cấp 1 (chưa cho vào chuồng) — dùng chung cho nở trứng, thú hoang, triệu hồi, lai tạo."""
    u["pet_seq"] += 1
    return {"id": u["pet_seq"], "sp": sp, "lv": 1, "xp": 0, "away": None,
            "shiny": rng.random() < SHINY_RATE, "star": 1, "acc": {"hat": None, "back": None, "aura": None}}


def hatch(u, egg_code, rng=random, ev=None):
    """ev = mã sự kiện ghi trên Trứng Sự Kiện: hạng X chỉ ra loài của đúng sự kiện đó."""
    odds = PI.EGGS[egg_code]["odds"]
    r = rng.choices(list(odds), list(odds.values()))[0]
    pool = [c for c, s in SP.items() if s["r"] == r and (r != "X" or s.get("ev") == ev)] or [c for c, s in SP.items() if s["r"] == "E"]   # sự kiện đã bị xoá khỏi bảng → Sử Thi thay thế
    pet = new_pet(u, rng.choice(pool), rng)
    if egg_code == "bi_an":  # quà Bí Ẩn: 50% một phụ kiện, 50% +5 cấp
        if rng.random() < 0.5:
            gift = PI.random_acc(rng)
            u["pet_gear"][gift] = u["pet_gear"].get(gift, 0) + 1
            u["pet_msgs"].append(f"🎁 Trứng Bí Ẩn tặng kèm **{PI.ACCESSORIES[gift]['name']}**!")
        else:
            pet["lv"] = min(MAX_LV, pet["lv"] + 5)
    if store(u, pet, force=True) == "túi":
        u["pet_msgs"].append(f"🎒 **{SP[pet['sp']]['name']}** mới nở đã vào túi vì chuồng đầy (`!tui`).")
    u["pet_hatched"] += 1
    sync_dex(u)
    return pet


def add_xp(pet, n):
    """Cộng XP, trả số cấp đã lên."""
    gained, cap = 0, max_lv(pet)
    if pet["lv"] >= cap:
        return 0
    pet["xp"] += n
    while pet["lv"] < cap and pet["xp"] >= xp_need(pet["lv"]):
        pet["xp"] -= xp_need(pet["lv"])
        pet["lv"] += 1
        gained += 1
    if pet["lv"] >= cap:
        pet["xp"] = 0
    return gained


ZOO_REWARDS = {"C": 2_000_000, "R": 10_000_000, "E": 50_000_000, "L": 500_000_000, "M": 2_000_000_000}   # thưởng một lần khi đủ toàn bộ loài của hạng (X/Z không có)


def zoo_progress(u):
    """{hạng: (đã có, tổng)} theo sổ pet_dex."""
    dex = set(u["pet_dex"])
    return {r: (sum(1 for c, s in SP.items() if s["r"] == r and c in dex), sum(1 for s in SP.values() if s["r"] == r))
            for r in PI.RARITY_ORDER}


def claim_zoo(u):
    """Nhận thưởng các hạng vừa đủ bộ (mỗi hạng một lần) → số vàng nhận được."""
    got = 0
    for r, gold in ZOO_REWARDS.items():
        have, total = zoo_progress(u)[r]
        if have == total and r not in u["pet_zoo_claimed"]:
            u["pet_zoo_claimed"].append(r)
            u["money"] += gold
            got += gold
    return got


def dex_count(u):
    """Số loài (không tính Giới Hạn) đã có trong sổ Zoo."""
    return sum(1 for c in set(u["pet_dex"]) if c in SP and SP[c]["r"] not in LIMITED)


def claim_milestones(u):
    """Nhận thưởng các mốc số loài vừa đạt (mỗi mốc một lần, lưu "n10".. chung pet_zoo_claimed) → số vàng nhận được."""
    n, got = dex_count(u), 0
    for k, gold in ZOO_MILESTONES.items():
        if n >= k and f"n{k}" not in u["pet_zoo_claimed"]:
            u["pet_zoo_claimed"].append(f"n{k}")
            u["money"] += gold
            got += gold
    return got


def top_rows(db, key):
    """Bảng xếp hạng (uid, tên, giá trị) giảm dần, tối đa 10; key: lv | zoo | gold. Chỉ đọc, không ghi hồ sơ."""
    rows = []
    for uid, u in db.items():
        if not isinstance(u, dict):
            continue
        pets = u.get("pets", [])
        if key == "lv":
            val = max((p["lv"] for p in pets), default=0)
        elif key == "zoo":
            val = len({p["sp"] for p in pets} | set(u.get("pet_dex", [])))
        elif key == "power":
            val = team_power(u)
        elif key == "wins":
            val = u.get("pet_wins", 0)
        else:
            val = u.get("pet_gold", 0)
        if val > 0:
            rows.append((str(uid), u.get("name") or str(uid), val))
    return sorted(rows, key=lambda r: -r[2])[:10]


SLOT_NAME = {"hat": "Mũ", "back": "Lưng", "aura": "Hào quang"}
STAT_TEXT = {"gold": "vàng thám hiểm", "xp": "XP nhận thêm", "time": "thời gian đi", "treasure": "tỉ lệ kho báu x2",
             "safe": "rủi ro về tay trắng", "wild": "tỉ lệ gặp thú hoang", "drop": "tỉ lệ rơi phụ kiện"}


def pct(v):
    return f"{round(v * 100, 1):g}"   # 0.1 → "10", 0.015 → "1.5"


def acc_desc(a):
    return f"{'-' if a['stat'] in ('time', 'safe') else '+'}{pct(a['val'])}% {STAT_TEXT[a['stat']]}"


def set_id(acc):
    """Mã bộ nếu 3 slot đang mặc đủ 3 món (bản thường hoặc ✦) của cùng một bộ, ngược lại None."""
    ids = [(PI.ACCESSORIES.get((acc or {}).get(s)) or {}).get("from", (acc or {}).get(s)) for s in SLOT_NAME]
    return next((k for k, st in PI.SETS.items() if ids == [st[s] for s in SLOT_NAME]), None)


def acc_tag(c, a):
    """Mô tả một món kèm tên bộ (nếu thuộc bộ nào)."""
    sid = PI.SET_OF.get(a.get("from", c))
    return acc_desc(a) + (f" • {PI.SETS[sid]['name']}" if sid else "")


def pet_title(p):
    """Tên hiển thị kèm ✨ (Shiny) và ★n (sao)."""
    return ("✨ " if p.get("shiny") else "") + SP[p["sp"]]["name"] + (f" ★{p['star']}" if p.get("star", 1) > 1 else "")


def bonus_lines(p):
    """Tối đa 4 dòng chỉ số cộng thêm (đã gồm chỉ số của bộ nếu đủ bộ); thú không có gì → []."""
    b, a, c, d, e = pet_bonus(p), [], [], [], []
    if b["gold"] > 1:
        a.append(f"Vàng +{round((b['gold'] - 1) * 100)}%")
    if b["xp"]:
        a.append(f"XP +{round(b['xp'] * 100)}%")
    if b["time"]:
        c.append(f"Thời gian đi -{pct(min(b['time'], TIME_CUT_MAX))}%")
    if b["treasure"]:
        c.append(f"Kho báu x2 +{round(b['treasure'] * 100)}%")
    if b["safe"]:
        d.append(f"Tay trắng -{pct(b['safe'])}%")
    if b["wild"]:
        d.append(f"Thú hoang +{round(min(b['wild'], WILD_BOOST_MAX) * 100)}%")
    if b["drop"]:
        e.append(f"Rơi đồ +{round(b['drop'] * 100)}%")
    if (sid := set_id(p.get("acc"))):
        e.append(f"Đủ {PI.SETS[sid]['name']}")
    return [" • ".join(x) for x in (a, c, d, e) if x]


def card_kwargs(p):
    """Tham số hình thú cho PI.pet_card ở !xem: shiny/sao/phụ kiện + thanh XP (cần = 0 nếu đã max cấp)."""
    shiny, star, acc = look_of(p)
    return {"shiny": shiny, "star": star, "acc": acc, "xp": (p.get("xp", 0), xp_need(p["lv"]) if p["lv"] < max_lv(p) else 0)}


def look_of(pet):
    """(shiny, sao, phụ kiện) để vẽ ảnh; pet cũ trả (False, 1, {})."""
    return (bool(pet.get("shiny")), pet.get("star", 1), dict(pet.get("acc") or {}))


def pet_bonus(pet):
    """Chỉ số cộng thêm của một thú: gold = hệ số nhân; còn lại (xp/time/treasure/safe/wild/drop) = phần trăm cộng dồn (0.1 = 10%)."""
    b = {"gold": 1.0, "xp": 0.0, "time": 0.0, "treasure": 0.0, "safe": 0.0, "wild": 0.0, "drop": 0.0}
    gold_acc = 0.0
    fx = [(a["stat"], a["val"]) for aid in (pet.get("acc") or {}).values() if (a := PI.ACCESSORIES.get(aid))]
    if (sid := set_id(pet.get("acc"))):
        fx.append((PI.SETS[sid]["stat"], PI.SETS[sid]["val"]))
    for stat, val in fx:
        if stat == "gold":
            gold_acc += val
        else:
            b[stat] += val
    b["gold"] = ((1.5 if pet.get("shiny") else 1.0) * (1 + 0.1 * (pet.get("star", 1) - 1)) * (1 + gold_acc)
                 * (1 + 0.05 * PI.awaken_tier(pet.get("lv", 1))))
    return b


def feed_xp(pet, xp):
    return int(xp * (1 + pet_bonus(pet)["xp"]))


def _gear_add(u, aid, n=1):
    u["pet_gear"][aid] = u["pet_gear"].get(aid, 0) + n


def strip_acc(u, pet):
    """Tháo hết phụ kiện của thú về kho của chủ."""
    acc = pet.get("acc") or {}
    for slot in ("hat", "back", "aura"):
        if acc.get(slot):
            _gear_add(u, acc[slot])
            acc[slot] = None


def equip(u, pid, acc_id):
    p, a = find_pet(u, pid), PI.ACCESSORIES.get(acc_id)
    if p is None:
        return "❌ Không có thú mang số # đó."
    if a is None:
        return "❌ Không có phụ kiện này."
    if u["pet_gear"].get(acc_id, 0) < 1:
        return f"❌ Kho không có **{a['name']}** — mua ở Shop Phụ Kiện."
    acc = p.setdefault("acc", {"hat": None, "back": None, "aura": None})
    if acc.get(a["slot"]):
        _gear_add(u, acc[a["slot"]])
    u["pet_gear"][acc_id] -= 1
    if u["pet_gear"][acc_id] == 0:
        del u["pet_gear"][acc_id]
    acc[a["slot"]] = acc_id
    sid = set_id(acc)
    return f"✅ **{SP[p['sp']]['name']}** đã mặc **{a['name']}**." + (f" 🎽 Đủ **{PI.SETS[sid]['name']}**: {acc_desc(PI.SETS[sid])}!" if sid else "")


def unequip(u, pid, slot):
    p = find_pet(u, pid)
    if p is None:
        return "❌ Không có thú mang số # đó."
    if slot not in ("hat", "back", "aura"):
        return "❌ Slot phải là hat, back hoặc aura."
    aid = (p.get("acc") or {}).get(slot)
    if not aid:
        return "❌ Slot này đang trống."
    p["acc"][slot] = None
    _gear_add(u, aid)
    return f"✅ Đã tháo **{PI.ACCESSORIES[aid]['name']}** về kho."


def merge_gear(u, acc_id):
    """Ghép MERGE_N món trùng trong kho + phí → 1 bản ✦ (không ghép tiếp bản ✦). Kiểm tra rồi ghi liền nhau."""
    a = PI.SHOP_ACC.get(acc_id)
    if a is None:
        return "❌ Chỉ ghép được phụ kiện thường (mã ở `!phukien`), bản ✦ không ghép tiếp."
    have, fee = u["pet_gear"].get(acc_id, 0), int(a["price"] * MERGE_FEE)
    if have < MERGE_N:
        return f"❌ Cần **{MERGE_N}** món **{a['name']}** trong kho (bạn có {have}). Món đang mặc phải tháo ra trước."
    if u["money"] < fee:
        return f"❌ Phí ghép **{short(fee)} Vàng** (bạn có {short(u['money'])})."
    u["money"] -= fee
    u["pet_gear"][acc_id] -= MERGE_N
    if u["pet_gear"][acc_id] == 0:
        del u["pet_gear"][acc_id]
    _gear_add(u, acc_id + "_p")
    b = PI.ACCESSORIES[acc_id + "_p"]
    return f"✅ Ghép {MERGE_N} **{a['name']}** → **{b['name']}** ({acc_desc(b)}). Phí -{short(fee)} Vàng, còn {short(u['money'])}."


def star_plan(u, pid):
    """→ (thú, số thú cần hiến = ★ hiện tại, thú có thể hiến — cấp thấp nhất trước); thú = None nếu không có."""
    p = find_pet(u, pid)
    if p is None:
        return None, 0, []
    fodder = sorted((q for q in u["pets"] if q["sp"] == p["sp"] and q["id"] != pid and not q.get("shiny")
                     and not is_away(q) and not any((q.get("acc") or {}).values())), key=lambda q: q["lv"])
    return p, p.get("star", 1), fodder


def star_up(u, pid):
    """Nâng ★n → ★n+1 bằng cách hiến n thú trùng loài (không Shiny, không đang đi, không mặc đồ)."""
    p, star, fodder = star_plan(u, pid)
    if p is None:
        return "❌ Không có thú mang số # đó."
    if star >= MAX_STAR:
        return f"❌ Thú đã đạt ★{MAX_STAR} tối đa."
    if len(fodder) < star:
        return f"❌ Lên ★{star + 1} cần hiến **{star}** thú cùng loài (không Shiny, không đang đi, không mặc đồ) — bạn có {len(fodder)}."
    for q in fodder[:star]:
        u["pets"].remove(q)
    p["star"] = star + 1
    return f"⭐ **{SP[p['sp']]['name']}** lên ★{star + 1}! (hiến {star} thú trùng loài, +10% vàng thám hiểm & +{STAR_LV} cấp tối đa mỗi sao)"


def weather_at(t=None):
    """Mã thời tiết của khối giờ chứa t (mặc định: bây giờ). Cùng khối → cùng kết quả."""
    block = int(((time.time() if t is None else t) + 7 * 3600) // WEATHER_BLOCK)
    return random.Random(block).choices(list(WEATHER), [w[1] for w in WEATHER.values()])[0]


def weather_mult(dest, w):
    """Hệ số vàng của vùng dest dưới thời tiết w (w None/lạ = 1.0, vd chuyến đi từ trước Đợt 1)."""
    if w not in WEATHER:
        return 1.0
    _, _, up, k, down = WEATHER[w]
    return k if dest == up else WEATHER_DEBUFF if dest == down else 1.0


def weather_effects(w):
    """[(icon, chữ)] tác động của thời tiết w: vùng tăng/giảm vàng, điểm sự kiện mở cửa, thú Giới Hạn."""
    _, _, up, k, down = WEATHER[w]
    out = [("🔼", f"{DESTS[up][0]} +{round((k - 1) * 100)}% vàng")]
    if down:
        out.append(("🔽", f"{DESTS[down][0]} -{round((1 - WEATHER_DEBUFF) * 100)}% vàng"))
    if (ev := [DESTS[d][0] for d, x in EVENT_DEST.items() if x == w]):
        out.append(("🚪", "Mở điểm sự kiện " + ", ".join(ev)))
    if (ltd := sorted({DESTS[s["lim"][0]][0] for s in SP.values() if s.get("lim", (0, 0))[1] == w})):
        out.append(("✨", "Thú Giới Hạn xuất hiện ở " + ", ".join(ltd)))
    return out


def weather_line(t=None):
    t = time.time() if t is None else t
    w = weather_at(t)
    left = fmt_dur(WEATHER_BLOCK - int(t + 7 * 3600) % WEATHER_BLOCK)
    return "🌦️ " + " • ".join([f"{WEATHER[w][0]} (đổi sau {left})"] + [f"{i} {x}" for i, x in weather_effects(w)]) + " • `!thoitiet`"


def weather_detail(t=None):
    """Nhiệt độ/gió/độ ẩm của khối giờ chứa t — tính từ số khối (như weather_at) nên mọi người thấy giống nhau, không lưu DB."""
    t = time.time() if t is None else t
    w = weather_at(t)
    lo_t, hi_t, lo_w, hi_w, lo_h, hi_h, blurb = WEATHER_INFO[w]
    r = random.Random(int((t + 7 * 3600) // WEATHER_BLOCK) * 31 + 7)   # seed khác seed chọn loại thời tiết
    return {"code": w, "temp": r.randint(lo_t, hi_t), "wind": r.randint(lo_w, hi_w), "hum": r.randint(lo_h, hi_h), "blurb": blurb}


def weather_forecast(n=4, t=None):
    """[(giờ bắt đầu theo giờ VN, mã thời tiết)] của n khối kế tiếp."""
    t = time.time() if t is None else t
    start = (int(t + 7 * 3600) // WEATHER_BLOCK + 1) * WEATHER_BLOCK - 7 * 3600
    return [(time.gmtime(start + k * WEATHER_BLOCK + 7 * 3600).tm_hour, weather_at(start + k * WEATHER_BLOCK)) for k in range(n)]


def season():
    return today() // SEASON_DAYS


def ltd_count(db, sp, ssn):
    """Số con loài sp đã rơi trong mùa ssn trên toàn server — đếm từ pet_ltd của mọi hồ sơ (bán/hiến thú không làm tăng suất)."""
    return sum(1 for u in db.values() if isinstance(u, dict) for s, c in u.get("pet_ltd", []) if s == ssn and c == sp)


def roll_limited(db, dest, weather, rng=random):
    """Chuyến thành công → mã loài Giới Hạn | None. Chỉ loài đúng (vùng, thời tiết) và mùa này còn suất."""
    for c, s in SP.items():
        if s.get("lim") == (dest, weather) and rng.random() < LIMITED_RATE[s["r"]] and ltd_count(db, c, season()) < LIMITED_CAP[s["r"]]:
            return c
    return None


def dest_pool(dest, r):
    """Loài hạng r hợp với vùng (theo hệ); không có thì lấy mọi loài hạng r."""
    return [c for c, s in SP.items() if s["r"] == r and s["kind"] in DEST_KINDS[dest]] or [c for c, s in SP.items() if s["r"] == r]


def wild_odds(dest):
    """Hạng thú hoang theo bậc vùng: bậc thấp toàn Thường/Hiếm, vùng sâu mới có Sử Thi/Huyền Thoại; không bao giờ Thần Thoại."""
    secs = DESTS[dest][1]
    return {"C": 85, "R": 15} if secs < 2700 else {"C": 40, "R": 50, "E": 10} if secs < 7200 else {"R": 55, "E": 40, "L": 5}


def wild_rate(dest):
    return min(0.05, WILD_PER_HOUR * DESTS[dest][1] / 3600)


def roll_wild(dest, rng=random, boost=0.0, rate=None):
    """Chuyến thành công → mã loài thú hoang gặp được | None. boost = chỉ số "wild" của thú (tối đa +WILD_BOOST_MAX); không áp cho Giới Hạn."""
    if rng.random() >= (wild_rate(dest) if rate is None else rate) * (1 + min(boost, WILD_BOOST_MAX)):   # rate: thay tỉ lệ theo giờ (dùng cho !santhu)
        return None
    odds = wild_odds(dest)
    return rng.choice(dest_pool(dest, rng.choices(list(odds), list(odds.values()))[0]))


def shard_rate(dest):
    """Xác suất rơi 1 mảnh /chuyến thành công: tỉ lệ theo thời lượng (~0,12 mảnh/giờ, trần 0,9/chuyến) để chuyến ngắn không lợi hơn."""
    return min(0.9, 0.12 * DESTS[dest][1] / 3600)


def roll_shard(dest, rng=random):
    """Chuyến thành công → mã loài rơi mảnh | None."""
    return rng.choice(dest_pool(dest, SHARD_RARITY[dest])) if rng.random() < shard_rate(dest) else None


def add_shard(u, sp, n=1):
    u["pet_shards"][sp] = u["pet_shards"].get(sp, 0) + n


def summon(u, sp, rng=random):
    """Đổi đủ mảnh + phí lấy thú loài sp (chắc chắn, không may rủi) → (thông báo, thú | None)."""
    r = SP[sp]["r"] if sp in SP else None
    if r not in SHARD_NEED:
        return "❌ Loài này không triệu hồi được bằng mảnh linh hồn.", None
    need, fee, have = SHARD_NEED[r], SUMMON_FEE[r], u["pet_shards"].get(sp, 0)
    if have < need:
        return f"❌ **{SP[sp]['name']}** cần **{need}** mảnh (bạn có {have}).", None
    if u["money"] < fee:
        return f"❌ Phí triệu hồi **{short(fee)} Vàng** (bạn có {short(u['money'])}).", None
    if no_room(u):
        return full_msg(u), None
    u["pet_shards"][sp] = have - need
    u["money"] -= fee
    pet = new_pet(u, sp, rng)
    where = store(u, pet)
    sync_dex(u)
    return f"🔮 Triệu hồi thành công **{pet_title(pet)}**! (-{need} mảnh, -{short(fee)} Vàng)" + bag_tag(where), pet


def breed(u, a, b, rng=random):
    """Lai 2 thú cùng hạng (C/R/E, không Shiny, không đang đi) → 1 thú mới cấp 1; hai bố mẹ mất, phụ kiện về kho."""
    pa, pb = find_pet(u, a), find_pet(u, b)
    if a == b or pa is None or pb is None:
        return "❌ Chọn đúng 2 thú khác nhau.", None
    r = SP[pa["sp"]]["r"]
    if r != SP[pb["sp"]]["r"] or r not in BREED:
        return "❌ Cần 2 thú **cùng độ hiếm** Thường / Hiếm / Sử Thi.", None
    if any(p.get("shiny") or is_away(p) for p in (pa, pb)):
        return "❌ Thú Shiny hoặc đang thám hiểm không lai được.", None
    fee, odds = BREED[r]
    if u["money"] < fee:
        return f"❌ Phí lai tạo **{short(fee)} Vàng** (bạn có {short(u['money'])}).", None
    w = list(odds.values())
    if pa["sp"] == pb["sp"]:
        w[0], w[1] = w[0] - BREED_SAME, w[1] + BREED_SAME
    rr = rng.choices(list(odds), w)[0]
    kinds = {SP[pa["sp"]]["kind"], SP[pb["sp"]]["kind"]}
    sp = rng.choice([c for c, s in SP.items() if s["r"] == rr and s["kind"] in kinds] or [c for c, s in SP.items() if s["r"] == rr])
    for p in (pa, pb):
        strip_acc(u, p)
        u["pets"].remove(p)
    u["money"] -= fee
    pet = new_pet(u, sp, rng)
    u["pets"].append(pet)
    sync_dex(u)
    return f"🧬 Lai tạo ra **{pet_title(pet)}**! (-{short(fee)} Vàng, hai thú bố mẹ đã mất)", pet


HUNT_CD = 30   # giây giữa hai lần !santhu
STREAK_GOLD = 20_000   # vàng thưởng mỗi ngày trong chuỗi (tối đa 7 ngày)


def streak_text(u):
    t = today()
    if u["pet_free"] == t:
        return f"Trứng miễn phí: đã nhận hôm nay • chuỗi 🔥 {u['pet_streak']} ngày."
    if u["pet_free"] == t - 1:
        return f"🎁 **Trứng miễn phí hôm nay đang chờ bạn!** Nhận để chuỗi lên 🔥 {u['pet_streak'] + 1} ngày."
    return "🎁 **Trứng miễn phí hôm nay đang chờ bạn!** (bắt đầu chuỗi mới)"


def hunt_gold(pet):
    """Vàng của một lần săn (không ngẫu nhiên) — cũng là thước đo thưởng PvE."""
    return int((HUNT_BASE + HUNT_PER_LV * pet["lv"] + HUNT_SQ * pet["lv"] ** 2) * PI.RARITY[SP[pet["sp"]]["r"]][2] ** HUNT_RARITY_EXP
               * pet_bonus(pet)["gold"] * GOLD_MULT_HUNT)


def hunt_reward(pet, rng=random):
    """Thưởng một lần săn: XP cố định theo cấp, vàng theo cấp + độ hiếm; một lần quay duy nhất chia loại rơi:
    1% Trứng Bạc • 2% phụ kiện (×(1 + chỉ số drop)) • 10% Bánh Quy • còn lại không rơi."""
    roll, acc_hi = rng.random(), 0.01 + 0.02 * (1 + pet_bonus(pet)["drop"])   # phụ kiện 2% × (1 + drop); Bánh Quy giữ 10%
    drop = "egg" if roll < 0.01 else "acc" if roll < acc_hi else "cookie" if roll < acc_hi + 0.10 else None
    return {"xp": 2 + pet["lv"] // 10, "gold": hunt_gold(pet), "drop": drop}


# ---- Mẹo nuôi/nâng thú: thỉnh thoảng hiện ở !santhu, thu hoạch thám hiểm và màn chuồng ----
TIP_RATE = 0.12   # xác suất mỗi lần
PET_TIPS = (
    "Đồ ăn càng xịn càng rẻ trên mỗi XP (Thịt Rồng ~180 Vàng/XP, Cà Rốt ~440) — có vàng thì cho ăn đồ xịn để lên cấp rẻ hơn.",
    f"Thú đạt cấp tối đa thì nâng ★ để mở thêm {STAR_LV} cấp: hiến thú trùng loài (không Shiny, không mặc đồ), mỗi ★ còn +10% vàng.",
    f"Có {MERGE_N} phụ kiện trùng mã thì `!ghep <mã>` thành bản ✦ mạnh hơn ×{PI.PREMIUM_MULT}.",
    "Mặc đủ 3 món (Mũ + Lưng + Hào quang) cùng một bộ sẽ được cộng thêm chỉ số của bộ.",
    "Mỗi thời tiết buff vàng một vùng và giảm vàng một vùng khác — xem thời tiết trước khi xuất phát, buff tính theo lúc xuất phát.",
    f"Thú có hệ hợp vùng được +{round((KIND_BONUS - 1) * 100)}% vàng ở vùng đó — xem dòng \"hệ hợp\" trong menu Thám Hiểm.",
    "Thú lên cấp 10 / 20 / 30 sẽ thức tỉnh, mỗi mốc +5% vàng — dồn ăn cho một con chủ lực rất lời.",
    "`!santhu` không ghi số thì bot chọn thú rảnh cấp cao nhất; vàng săn tăng nhanh theo cấp và độ hiếm của thú.",
    "Chuyến thám hiểm thành công và `!santhu` có thể rơi mảnh linh hồn — đủ mảnh + phí là triệu hồi chắc chắn loài bạn muốn.",
    "Lai 2 thú cùng hạng (Thường / Hiếm / Sử Thi) có cơ hội ra hạng cao hơn; 2 con trùng loài còn được +10% cơ hội lên hạng.",
    "Thú ✨ Shiny cho ×1,5 vàng — giữ lại, đừng đem đi hiến hay lai.",
    "Vào mỗi ngày: trứng miễn phí + chuỗi ngày + `!nhiemvu` đều có thưởng vàng.",
    "Nâng cấp Balo (+8% vàng), La Bàn (-6% thời gian), Bùa May Mắn (bớt về tay trắng, thêm kho báu) có lợi cho cả đoàn.",
)
_last_tip = [None]   # shortcut: nhớ mẹo vừa hiện chung cho mọi người chơi (chỉ để khỏi lặp liền nhau); muốn riêng từng người thì lưu trong pstate


def tip_line(rng=random):
    """Thỉnh thoảng (TIP_RATE) trả một dòng mẹo, không lặp lại mẹo vừa hiện; còn lại trả ''."""
    if rng.random() >= TIP_RATE:
        return ""
    t = rng.choice([x for x in PET_TIPS if x != _last_tip[0]])
    _last_tip[0] = t
    return f"💡 **Mẹo:** {t}"


def want_anim(rare):
    """Có chiếu GIF không? rare = sự kiện này thuộc loại hiếm (rơi đồ hiếm, thú L/M/Giới Hạn...)."""
    return bool(HAS_PIL and (ANIM_MODE == "always" or (ANIM_MODE == "rare" and rare)))


def rare_pet(p):
    return SP[p["sp"]]["r"] in ("L", "M") + LIMITED or bool(p.get("shiny"))


def hunt_scene(pet):
    """Cảnh săn: vùng bậc thấp đầu tiên hợp "hệ" của thú (rừng/san hô/hang), không có thì rừng."""
    return DEST_SCENE[next((d for d in ("rung", "sanho", "hang") if SP[pet["sp"]]["kind"] in DEST_KINDS[d]), "rung")]


def gif_file(data, name):
    return discord.File(io.BytesIO(data), filename=name)


async def reveal_file(p, banner, egg=None, rare=None):
    """GIF lộ diện thú p (dựng ở thread riêng) | None nếu không cần chiếu hoặc lỗi. Gọi SAU khi đã ghi dữ liệu."""
    if not want_anim(rare_pet(p) if rare is None else rare):
        return None
    try:
        return gif_file(await asyncio.to_thread(lambda: PI.gif_bytes(*PI.reveal_frames(
            p["sp"], banner, p.get("shiny", False), p.get("acc"), egg, "dem", weather_at()))), "lo.gif")
    except Exception as ex:
        print(f"⚠️ Lỗi dựng GIF: {ex}")
        return None


async def send_msg_gif(interaction, msg, ok, rare, make):
    """Trả lời (ẩn) msg; ok (có đối tượng để dựng hình) và want_anim(rare) thì defer (dựng GIF mất thời gian) rồi gửi kèm GIF từ `make()` (coroutine → File | None).
    Dữ liệu đã ghi xong trước khi gọi."""
    if ok and want_anim(rare):
        await interaction.response.defer(ephemeral=True)
        f = await make()
        return await interaction.followup.send(msg, ephemeral=True, **({"file": f} if f else {}))
    await interaction.response.send_message(msg, ephemeral=True)


async def send_reveal(interaction, msg, pet, banner):
    await send_msg_gif(interaction, msg, bool(pet), bool(pet) and rare_pet(pet), lambda: reveal_file(pet, banner))


async def depart_file(p, dest):
    try:
        label = "XUẤT PHÁT • " + DESTS[dest][0].split(" ", 1)[1]   # bỏ emoji đầu tên (phông không vẽ được)
        return gif_file(await asyncio.to_thread(lambda: PI.gif_bytes(*PI.depart_frames(
            p["sp"], label, p.get("shiny", False), p.get("acc"), DEST_SCENE[dest], weather_at()))), "di.gif")
    except Exception as ex:
        print(f"⚠️ Lỗi dựng GIF: {ex}")
        return None


def week_id(day=None):
    return ((today() if day is None else day) + 3) // 7   # ngày 0 (1/1/1970) là thứ Năm → tuần đổi vào thứ Hai giờ VN


def quests(day=None):
    """→ [(mã, loại, mục tiêu, là_tuần)]: 3 nhiệm vụ ngày + 2 nhiệm vụ tuần, khác loại nhau trong mỗi nhóm.
    Tính thẳng từ ngày/tuần (như weather_at) nên không lưu DB, mọi người cùng bộ nhiệm vụ."""
    day, out = today() if day is None else day, []
    for tag, seed, pool, n in (("d", day, DAILY_POOL, 3), ("w", week_id(day), WEEKLY_POOL, 2)):
        kinds = set()
        for kind, goal in random.Random(f"{tag}{seed}").sample(pool, len(pool)):
            if kind not in kinds and len(kinds) < n:
                kinds.add(kind)
                out.append((f"{tag}:{kind}:{goal}", kind, goal, tag == "w"))
    return out


def quest_gold(u, kind, goal, weekly):
    """Thưởng theo tiến độ: cấp cao nhất 1–9 → ×1 … cấp 50 → ×6 (người mới được đủ dùng, cuối game không bị lạm phát)."""
    scale = 1 + max((p["lv"] for p in u["pets"]), default=1) // 10
    return QUEST_UNIT[kind] * goal * scale * (QUEST_WEEK_MULT if weekly else 1)


def quest_sync(u):
    """Reset tiến độ khi sang ngày/tuần mới (hồ sơ cũ chưa có pet_quest cũng chạy được) → dict trạng thái."""
    q, d, w = u["pet_quest"], today(), week_id()
    if q.get("d") != d:
        q.update(d=d, p={})
        q["paid"] = [x for x in q.get("paid", []) if x[0] == "w"]
    if q.get("w") != w:
        q.update(w=w, wp={})
        q["paid"] = [x for x in q.get("paid", []) if x[0] != "w"]
    q.setdefault("p", {}), q.setdefault("wp", {}), q.setdefault("paid", [])
    return q


def quest_add(u, kind, n=1):
    """Cộng tiến độ; nhiệm vụ nào vừa đủ thì trả vàng NGAY (mỗi nhiệm vụ một lần) → list dòng thông báo.
    Gọi trong cùng khối kiểm tra-ghi (đồng bộ) với hành động gây ra nó."""
    q, lines = quest_sync(u), []
    q["p"][kind] = q["p"].get(kind, 0) + n
    q["wp"][kind] = q["wp"].get(kind, 0) + n
    for qid, k, goal, weekly in quests():
        if k == kind and qid not in q["paid"] and q["wp" if weekly else "p"][k] >= goal:
            g = quest_gold(u, k, goal, weekly)
            q["paid"].append(qid)
            u["money"] += g
            lines.append(f"📜 Xong nhiệm vụ {'tuần' if weekly else 'ngày'} **{QUEST_NAME[k]} {goal} lần** — +{short(g)} Vàng")
    return lines


def quest_text(u):
    q = quest_sync(u)
    return "\n".join(f"{'✅' if qid in q['paid'] else '⬜'} {'📅 Tuần' if weekly else '☀️ Ngày'}: {QUEST_NAME[k]} "
                     f"{min(q['wp' if weekly else 'p'].get(k, 0), goal)}/{goal} — {short(quest_gold(u, k, goal, weekly))} Vàng"
                     for qid, k, goal, weekly in quests())


def ticket_fee(pets, dest):
    """Vé vào điểm sự kiện cho cả đoàn (điểm thường = 0)."""
    if dest not in EVENT_DEST:
        return 0
    return sum(int(EVENT_TICKET * DESTS[dest][2] * GOLD_MULT_TRIP * PI.RARITY[SP[p["sp"]]["r"]][2] * (1 + 0.04 * (p["lv"] - 1))) for p in pets)


def roll_drop(rng=random, boost=0.0):
    """Phụ kiện rơi sau chuyến thám hiểm thành công → mã phụ kiện | None. boost = chỉ số "drop" của thú (+% tỉ lệ rơi)."""
    return PI.random_acc(rng) if rng.random() < DROP_RATE * (1 + boost) else None


def roll_trip(pet, dest, up, rng=random, weather=None):
    """→ (vàng, 'ok' | 'treasure' | 'fail'). weather = mã thời tiết lúc xuất phát (None = không ảnh hưởng)."""
    _, _, base, risk = DESTS[dest]
    bonus = pet_bonus(pet)
    if rng.random() < max(0.0, risk - 0.02 * up.get("bua", 0) - bonus["safe"]):   # safe: điểm % trừ thẳng vào rủi ro, sàn 0
        return 0, "fail"
    mult = PI.RARITY[SP[pet["sp"]]["r"]][2]
    gold = base * mult * (1 + 0.04 * (pet["lv"] - 1)) * (1 + 0.08 * up.get("balo", 0)) * rng.uniform(0.85, 1.25)
    gold *= bonus["gold"] * weather_mult(dest, weather) * (KIND_BONUS if SP[pet["sp"]]["kind"] in DEST_KINDS[dest] else 1.0) * GOLD_MULT_TRIP
    if rng.random() < 0.08 + 0.03 * up.get("bua", 0) + bonus["treasure"]:
        return int(gold * 2), "treasure"
    return int(gold), "ok"


def trip_seconds(dest, up, pets=()):
    cut = min(TIME_CUT_MAX, max((pet_bonus(p)["time"] for p in pets), default=0.0))   # trần vì bản ✦/bộ có thể vượt 24% cũ
    return int(DESTS[dest][1] * (1 - 0.06 * up.get("laban", 0)) * (1 - cut))


def pet_status(p, now):
    a = p.get("away")
    if not a:
        return "Sẵn sàng", True
    if a["end"] <= now:
        return "Đã về — thu hoạch", True
    return f"Đi {fmt_dur(a['end'] - now)}", False


def all_listings(db):
    return [(uid, L) for uid, pu in db.items() if isinstance(pu, dict) for L in pu.get("pet_listings", [])]


# ==========================================
# ĐỢT 3: CHIẾN ĐẤU (hàm thuần)
# ==========================================
TEAM_MAX, ROUNDS_MAX, LOG_MAX = 3, 30, 12
# nhân sức mạnh chiến đấu theo hạng: Thần Thoại phải trên cả Giới Hạn (khác PI.RARITY vì Giới Hạn VIP ×12 ở đó là hệ số vàng, giữ nguyên cho kinh tế)
CMB_RARITY = {"C": 1.0, "R": 1.6, "E": 2.6, "L": 4.5, "X": 5.5, "Z": 7.0, "M": 8.0}
KIND_SPD = {"cat": 3, "bird": 4, "dog": 1, "bunny": 3, "dragon": 2, "turtle": -2}   # hệ số tốc độ theo hệ
# vai trò theo hệ: (nhân HP, nhân ATK, nhân DEF, tỉ lệ chí mạng, tỉ lệ né) — build đội: Rùa gánh đầu, Mèo/Rồng gây sát thương, Chim/Thỏ nhanh + né
KIND_ROLE = {"turtle": (1.35, 0.80, 1.60, 0.05, 0.00), "dog": (1.10, 1.10, 1.00, 0.10, 0.02), "cat": (0.90, 1.15, 0.80, 0.20, 0.08),
             "bird": (0.85, 1.05, 0.70, 0.12, 0.15), "bunny": (0.95, 0.90, 0.90, 0.10, 0.20), "dragon": (1.10, 1.20, 1.10, 0.15, 0.03)}
ROLE_NAME = {"turtle": "🛡️ Tanker", "dog": "⚔️ Chiến binh", "cat": "🗡️ Sát thủ", "bird": "🪽 Tốc độ", "bunny": "🌀 Né tránh", "dragon": "🐉 Bá chủ"}
# phụ kiện cộng theo Ô (không theo từng món); bản ✦ ×PREMIUM_MULT. shortcut: phụ kiện chưa cộng crit/né, thêm khi muốn món chuyên crit
ACC_COMBAT = {"hat": (("atk", 0.06),), "back": (("hp", 0.08), ("def", 0.08)), "aura": (("spd", 0.05),)}
CRIT_MULT = 1.5
SYN_SAME, SYN_MIXED = 0.15, 0.10         # 3 thú cùng hệ • 3 hệ khác nhau (cộng vào ATK và HP)
STAGE_MAX, STAGE_DAILY, PVP_DAILY = 60, 10, 10   # ải cuối • lượt ải/ngày • trận PvP thắng có thưởng/ngày
STAGE_RARITY = ((5, "C"), (12, "R"), (25, "E"), (40, "L"))   # ải ≤ mốc → hạng thú địch; qua hết = Thần Thoại
STAGE_GOLD = lambda n: 3 + n // 2        # vàng ải = hunt_gold(thú mạnh nhất) × hệ số này
BOSS_LV, BOSS_STAR, BOSS_HP_MULT = 80, 3, 3
BOSS_GOLD, BOSS_KILL = 30, 30            # boss ngày: × hunt_gold × (30 × %máu đã hạ) + 30 nếu hạ gục
XP_STAGE, XP_PVP = 10, 20                # XP mỗi thú của đội: 10 + 2×ải • 20 mỗi trận thắng PvP


def combat_stats(pet):
    """{hp, atk, def, spd, crit, eva} từ cấp, độ hiếm, sao, Shiny, hệ (vai trò), loài (lệch ±8% cố định) và phụ kiện (theo ô Mũ/Lưng/Hào quang)."""
    lv, sp = pet["lv"], SP[pet["sp"]]
    p = CMB_RARITY[sp["r"]] ** 0.6 * (1 + 0.1 * (pet.get("star", 1) - 1)) * (1.15 if pet.get("shiny") else 1.0)
    mh, ma, md, crit, eva = KIND_ROLE[sp["kind"]]
    jit = lambda k: 0.92 + 0.16 * random.Random(pet["sp"] + k).random()   # mỗi loài một chút khác nhau, không đổi giữa các lần
    st = {"hp": (60 + 12 * lv) * p * mh * jit("hp"), "atk": (8 + 2 * lv) * p * ma * jit("atk"), "def": (4 + lv) * p * md * jit("def"),
          "spd": 10 + lv // 5 + KIND_SPD[sp["kind"]]}
    for slot, fx in ACC_COMBAT.items():
        if (a := PI.ACCESSORIES.get((pet.get("acc") or {}).get(slot))):
            for k, v in fx:
                st[k] *= 1 + v * (PI.PREMIUM_MULT if "from" in a else 1)
    return {**{k: max(1, int(v)) for k, v in st.items()}, "crit": crit, "eva": eva}


def synergy(pets):
    """Cộng hưởng đội đủ 3 thú: cùng hệ +15%, 3 hệ khác nhau +10%, còn lại 0."""
    n = len({SP[p["sp"]]["kind"] for p in pets})
    return 0.0 if len(pets) < TEAM_MAX else SYN_SAME if n == 1 else SYN_MIXED if n == TEAM_MAX else 0.0


def fighter(pet, syn=0.0):
    s = combat_stats(pet)
    hp = s["hp"] * (1 + syn)
    return {"name": SP[pet["sp"]]["name"], "hp": hp, "max": hp, "atk": s["atk"] * (1 + syn), "def": s["def"] * (1 + syn), "spd": s["spd"],
            "crit": s["crit"], "eva": s["eva"],
            "sp": pet["sp"], "lv": pet["lv"], "look": look_of(pet)}   # 3 khoá cuối chỉ để vẽ ảnh trận đấu


def team_pets(u):
    """Thú trong đội (bỏ số # đã bán/đổi); đọc được cả hồ sơ chưa qua pstate."""
    by = {p["id"]: p for p in u.get("pets", [])}
    return [by[i] for i in u.get("pet_team", []) if i in by][:TEAM_MAX]


def team_fighters(u):
    pets = team_pets(u)
    return [fighter(p, synergy(pets)) for p in pets]


def team_power(u):
    """Lực chiến đội cho bảng xếp hạng."""
    return int(sum((f["max"] * f["atk"]) ** 0.5 for f in team_fighters(u)))


def simulate(a, b, rng=random, rounds=ROUNDS_MAX):
    """Hai đội (list fighter — bị sửa hp tại chỗ) đánh theo vòng, nhanh đánh trước, đòn nhắm địch còn sống đầu tiên.
    → {win: a|b|draw, log, snap, dmg_a, dmg_b, pct_a, pct_b}. Hết vòng: bên còn % HP tổng cao hơn thắng.
    Sát thương = ATK × ATK/(ATK+DEF thủ) (DEF càng cao càng giảm, không bao giờ về 0); chí mạng ×CRIT_MULT; thủ có thể né. snap = máu hai đội đầu trận + sau mỗi vòng, rl = các đòn của từng vòng (để diễn trận trực tiếp)."""
    side, dmg, log, cut = {"a": a, "b": b}, {"a": 0.0, "b": 0.0}, [], False
    alive = lambda t: [f for f in t if f["hp"] > 0]
    hps = lambda: ([f["hp"] for f in a], [f["hp"] for f in b])
    snap, rl = [hps()], []
    for _ in range(rounds):
        cur = []
        for f, k in sorted(((f, k) for k, t in side.items() for f in t), key=lambda x: -x[0]["spd"]):
            foes = alive(side["b" if k == "a" else "a"])
            if f["hp"] <= 0 or not foes:
                continue
            t, crit = foes[0], rng.random() < f.get("crit", 0.10)
            miss = rng.random() < t.get("eva", 0)
            hit = 0.0 if miss else min(f["atk"] * rng.uniform(0.9, 1.1) * (CRIT_MULT if crit else 1) * f["atk"] / (f["atk"] + t.get("def", 0)), t["hp"])   # không tính phần thừa khi hạ gục
            t["hp"] -= hit
            dmg[k] += hit
            line = f"{'🟦' if k == 'a' else '🟥'} {f['name']} → {t['name']} " + ("💨 né" if miss else f"-{short(int(hit))}{' 💥' if crit else ''}{' ☠️' if t['hp'] <= 0 else ''}")
            cur.append(line)
            if len(log) < LOG_MAX:
                log.append(line)
            else:
                cut = True
        snap.append(hps())
        rl.append(cur)
        if not alive(a) or not alive(b):
            break
    pct = {k: sum(max(0.0, f["hp"]) for f in t) / (sum(f["max"] for f in t) or 1) for k, t in side.items()}
    win = "a" if not alive(b) else "b" if not alive(a) else "a" if pct["a"] > pct["b"] else "b" if pct["b"] > pct["a"] else "draw"
    return {"win": win, "log": log + (["…"] if cut else []), "snap": snap, "rl": rl, "dmg_a": dmg["a"], "dmg_b": dmg["b"], "pct_a": pct["a"], "pct_b": pct["b"]}


def stage_enemies(n):
    """Ải n: 3 thú địch cấp 3+2n, độ hiếm tăng dần; cùng ải luôn ra cùng đội (hạt giống = n)."""
    rng = random.Random(n)
    pool = [c for c, s in SP.items() if s["r"] == next((r for cap, r in STAGE_RARITY if n <= cap), "M")]
    return [fighter({"sp": rng.choice(pool), "lv": 3 + 2 * n}) for _ in range(TEAM_MAX)]


MONSTER_CD = 30                                  # giây giữa hai lần !danhquai
MONSTER_RARITY = (("C", 55), ("R", 30), ("E", 12), ("L", 3))   # tỉ lệ hạng quái ngẫu nhiên
STREAK_BONUS, STREAK_CAP = 0.10, 10                 # mỗi trận thắng liên tiếp +10% vàng, tối đa 10 trận (+90%); thua là về 0
MONSTER_GOLD = 0.3                               # thắng: vàng = hunt_gold(thú mạnh nhất) × hệ số này (rẻ hơn !santhu vì đã có thêm XP)


def monster_team(pets, rng=random):
    """Quái ngẫu nhiên: bằng số thú trong đội, cấp quanh cấp trung bình (±2), hạng ngẫu nhiên theo MONSTER_RARITY."""
    lv = max(1, round(sum(p["lv"] for p in pets) / len(pets)))
    out = []
    for _ in pets:
        r = rng.choices([r for r, _ in MONSTER_RARITY], [w for _, w in MONSTER_RARITY])[0]
        out.append(fighter({"sp": rng.choice([c for c, s in SP.items() if s["r"] == r]), "lv": max(1, lv + rng.randint(-2, 2))}))
    return out


def boss_fighter(sp, hp_mult):
    f = fighter({"sp": sp, "lv": BOSS_LV, "star": BOSS_STAR})
    f["hp"] = f["max"] = f["hp"] * hp_mult
    f["name"] = f"👹 {f['name']}"
    return f


def daily_boss(day):
    """Cùng một boss Thần Thoại cho mọi người trong ngày."""
    return boss_fighter(random.Random(day).choice([c for c, s in SP.items() if s["r"] == "M"]), BOSS_HP_MULT)


def day_of(ts):
    return int((ts + 7 * 3600) // 86400)


def arena(u):
    """Bộ đếm lượt trong ngày (tự reset khi sang ngày VN): stage = lượt ải, pvp = trận thắng có thưởng, boss = đã đánh boss ngày."""
    a = u["pet_arena"]
    if a.get("day") != today():
        a.clear()
        a.update(day=today(), stage=0, pvp=0, boss=0)
    return a


def best_gold(pets):
    return max((hunt_gold(p) for p in pets), default=0)


def syn_text(pets):
    v = synergy(pets)
    return f"🔗 Cộng hưởng +{round(v * 100)}% ATK/HP ({'cùng hệ' if v == SYN_SAME else '3 hệ khác nhau'})" if v else "🔗 Không có cộng hưởng (đủ 3 thú cùng hệ hoặc 3 hệ khác nhau)"


# ==========================================
# ĐỢT 4: SỰ KIỆN, BOSS CỘNG ĐỒNG, THÀNH TỰU (hàm thuần)
# ==========================================
# Sự kiện theo ngày DƯƠNG lịch — XẤP XỈ vì lịch âm đổi theo năm (Tết, Trung Thu); admin sửa bảng này hoặc dùng !skpet. start None = chỉ bật thủ công.
EVENTS = {"tet": {"name": "Tết", "icon": "🧧", "start": (2, 1), "days": 14},
          "trungthu": {"name": "Trung Thu", "icon": "🥮", "start": (9, 15), "days": 7},
          "halloween": {"name": "Halloween", "icon": "🎃", "start": (10, 25), "days": 8},
          "giangsinh": {"name": "Giáng Sinh", "icon": "🎄", "start": (12, 20), "days": 8},
          "nhatthuc": {"name": "Nhật Thực", "icon": "🌑", "start": None, "days": 0}}
TOKEN_TRIP, TOKEN_HUNT = 1, 0.25         # Token/chuyến thành công (+1 nếu đi ≥ 2 giờ) • xác suất 1 Token/lần !santhu
EVENT_EGG_COST = 15                      # Token/Trứng Sự Kiện
EVENT_MILESTONES = {20: (1_500_000, 1, 0), 50: (6_000_000, 2, 0), 100: (25_000_000, 2, 1), 200: (100_000_000, 3, 1)}   # tổng Token kiếm được trong mùa → (vàng, phụ kiện, Trứng Sự Kiện)
BOSS_TURNS, BOSS_ROUNDS, BOSS_SERVER_HITS = 3, 12, 150   # lượt/người/ngày • số vòng mỗi lượt • số lượt đánh cả server cần để hạ boss
BOSS_HIT_CAP = 3                         # trần sát thương tính cho một lượt = 3 × lượt đội mẫu → một người mạnh không tự hạ boss một mình
BOSS_CHEST_GOLD, BOSS_CHEST_ACC, BOSS_CHEST_EGG = 40, 0.25, 0.03   # rương: 40 × hunt_gold • 25% phụ kiện • 3% Trứng Sự Kiện


def evt_override(db, admin_ids):
    """Bản ghi ghi đè mới nhất {code, at} trong hồ sơ các admin (bot.db không có khoá chung)."""
    recs = [o for aid in admin_ids if isinstance(u := db.get(str(aid)), dict) and (o := u.get("pet_evt_override"))]
    return max(recs, key=lambda o: o["at"], default=None)


def active_event(db, admin_ids, day=None):
    """→ {code, name, icon, season, left (số ngày còn lại | None nếu bật thủ công)} | None.
    Khoá mùa = mã:năm (theo lịch) hoặc mã:ngày bật (thủ công)."""
    day = today() if day is None else day
    o = evt_override(db, admin_ids)
    code = o["code"] if o else "auto"
    if code == "off":
        return None
    if code in EVENTS:
        return {"code": code, **{k: EVENTS[code][k] for k in ("name", "icon")}, "season": f"{code}:{day_of(o['at'])}", "left": None}
    d = datetime.date(1970, 1, 1) + datetime.timedelta(days=day)
    for c, e in EVENTS.items():
        for y in (d.year - 1, d.year):
            if e["start"] and (st := datetime.date(y, *e["start"])) <= d < st + datetime.timedelta(days=e["days"]):
                return {"code": c, "name": e["name"], "icon": e["icon"], "season": f"{c}:{y}", "left": (st + datetime.timedelta(days=e["days"]) - d).days}
    return None


def event_species(code):
    return next((c for c, s in SP.items() if s.get("ev") == code), None)


def tokens(u, ev):
    """(số dư, tổng đã kiếm trong mùa). Khoá theo MÙA nên Token mùa cũ không cộng sang mùa mới."""
    t = u["pet_tokens"]
    return t.get(ev["season"], 0), t.get(ev["season"] + "+", 0)


def add_tokens(u, ev, n):
    t, k = u["pet_tokens"], ev["season"]
    t[k] = t.get(k, 0) + n
    t[k + "+"] = t.get(k + "+", 0) + n


def boss_max_hp(code):
    """Máu boss cộng đồng = BOSS_SERVER_HITS × sát thương một lượt của đội mẫu (3 Sử Thi cấp 30, 3 hệ khác nhau) → cần ~150 lượt đánh cả server."""
    ref, seen = [], set()
    for c, s in SP.items():
        if s["r"] == "E" and s["kind"] not in seen and len(ref) < TEAM_MAX:
            seen.add(s["kind"])
            ref.append({"sp": c, "lv": 30})
    mine = [fighter(p, synergy(ref)) for p in ref]
    boss = event_boss(code, 1e15)
    return int(simulate(mine, [boss], random.Random(0), BOSS_ROUNDS)["dmg_a"] * BOSS_SERVER_HITS)


def event_boss(code, hp):
    f = boss_fighter(event_species(code) or next(c for c, s in SP.items() if s["r"] == "M"), 1)
    f["hp"] = f["max"] = hp
    return f


def boss_total(db, season):
    return sum(u["pet_boss"]["dmg"] for u in db.values() if isinstance(u, dict) and u.get("pet_boss", {}).get("key") == season)


def boss_state(u, ev):
    """Hồ sơ boss của người này trong mùa hiện tại (tự đặt lại khi sang mùa/ngày mới). Trả dict sống trong hồ sơ."""
    b = u["pet_boss"]
    if b.get("key") != ev["season"]:
        b.clear()
        b.update(key=ev["season"], dmg=0, day=today(), n=0, claimed=False)
    if b["day"] != today():
        b.update(day=today(), n=0)
    return b


ACH_METRICS = {"hatch": ("🐣 Nở trứng", lambda u: u.get("pet_hatched", 0)),
               "dex": ("📖 Số loài trong sổ", lambda u: dex_count(u)),
               "mythic": ("🌌 Có thú Thần Thoại", lambda u: int(any(SP[c]["r"] == "M" for c in set(u.get("pet_dex", [])) if c in SP))),
               "trips": ("🧭 Chuyến thám hiểm", lambda u: u.get("pet_trips", 0)),
               "stage": ("🏰 Ải cao nhất", lambda u: u.get("pet_stage", 0)),
               "wins": ("⚔️ Thắng PvP", lambda u: u.get("pet_wins", 0)),
               "treasure": ("💎 Kho báu x2", lambda u: u.get("pet_treasures", 0))}
# (chỉ số, mốc, vàng, số phụ kiện)
ACH_LIST = (("hatch", 10, 500_000, 0), ("hatch", 50, 4_000_000, 1), ("hatch", 200, 30_000_000, 1),
            ("dex", 15, 2_000_000, 0), ("dex", 40, 30_000_000, 1), ("mythic", 1, 20_000_000, 1),
            ("trips", 50, 2_000_000, 0), ("trips", 300, 20_000_000, 1),
            ("stage", 10, 3_000_000, 0), ("stage", 30, 30_000_000, 1),
            ("wins", 10, 3_000_000, 0), ("wins", 50, 30_000_000, 1),
            ("treasure", 10, 2_000_000, 0), ("treasure", 50, 15_000_000, 1))


def achievements(u):
    """[{id, name, have, goal, done, claimed, gold, acc}] tính từ dữ liệu có sẵn."""
    out = []
    for m, goal, gold, acc in ACH_LIST:
        label, fn = ACH_METRICS[m]
        have = fn(u)
        out.append({"id": f"{m}{goal}", "name": f"{label} {goal}", "have": min(have, goal), "goal": goal, "done": have >= goal,
                    "claimed": f"{m}{goal}" in u.get("pet_ach", []), "gold": gold, "acc": acc})
    return out


def claim_achievements(u, rng=random):
    """Nhận mọi thành tựu đã đạt, chưa nhận → (số vàng, [phụ kiện], [tên])."""
    gold, gear, names = 0, [], []
    for a in achievements(u):
        if a["done"] and not a["claimed"]:
            u["pet_ach"].append(a["id"])
            gold += a["gold"]
            gear += [PI.random_acc(rng) for _ in range(a["acc"])]
            names.append(a["name"])
    u["money"] += gold
    for g in gear:
        _gear_add(u, g)
    return gold, gear, names


# ==========================================
# COG
# ==========================================
class PetCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.last_fight = {}   # uid → (đội mình, đội địch, kết quả) của trận vừa đánh, để vẽ ảnh; được lấy ra ngay sau trận

    def prof(self, uid):
        return pstate(self.bot.get_profile(uid))

    # ---------- thao tác có đụng dữ liệu (đồng bộ: không await giữa kiểm tra và ghi) ----------
    def do_buy_egg(self, uid, code):
        u, e = self.prof(uid), PI.EGGS[code]
        if e.get("ev"):
            return "❌ Trứng Sự Kiện chỉ mua bằng Token ở nút **🎪 Sự Kiện**."
        if len(u["pet_eggs"]) >= EGG_SLOTS:
            return f"❌ Lò ấp đầy ({EGG_SLOTS} trứng). Nở trứng xong rồi mua tiếp."
        if u["money"] < e["cost"]:
            return f"❌ Cần **{short(e['cost'])} Vàng** (bạn có {short(u['money'])})."
        u["money"] -= e["cost"]
        u["pet_eggs"].append({"t": code, "ready": time.time() + e["secs"]})
        self.bot.save_local()
        return f"🥚 Đã đặt **{e['name']}** vào lò ấp — nở sau **{fmt_dur(e['secs'])}**. Còn {short(u['money'])} Vàng."

    def do_free_egg(self, uid):
        u = self.prof(uid)
        if u["pet_free"] == today():
            return "⏳ Hôm nay bạn nhận trứng miễn phí rồi — mai quay lại nhé!"
        if len(u["pet_eggs"]) >= EGG_SLOTS:
            return "❌ Lò ấp đầy, nở trứng trước đã."
        streak = u["pet_streak"] + 1 if u["pet_free"] == today() - 1 else 1   # nhận hôm qua → nối chuỗi, bỏ ngày → về 1
        egg, gold = ("bac" if streak % 7 == 0 else "thuong"), min(streak, 7) * STREAK_GOLD
        u["pet_streak"], u["pet_free"] = streak, today()
        u["pet_eggs"].append({"t": egg, "ready": time.time() + PI.EGGS[egg]["secs"]})
        u["money"] += gold
        self.bot.money_src[int(uid)] = ("Thú Cưng · chuỗi ngày", time.time())
        self.bot.save_local()
        return (f"🎁 Nhận **{PI.EGGS[egg]['name']} miễn phí** + **{short(gold)} Vàng** — chuỗi 🔥 **{streak}** ngày! "
                f"Nở sau {fmt_dur(PI.EGGS[egg]['secs'])}." + ("" if egg == "bac" else f" (Ngày {streak + 7 - streak % 7} được Trứng Bạc.)"))

    def do_hatch_ready(self, uid, eggs=None):
        """→ (list[pet mới], thông báo lỗi hoặc None). eggs (list, tuỳ chọn) nhận mã trứng của từng thú, cùng thứ tự (cho GIF nở trứng)."""
        u, now, born, err = self.prof(uid), time.time(), [], None
        for egg in list(u["pet_eggs"]):
            if egg["ready"] > now:
                continue
            if no_room(u):
                err = full_msg(u)
                break
            u["pet_eggs"].remove(egg)
            born.append(hatch(u, egg["t"], ev=egg.get("ev")))
            if eggs is not None:
                eggs.append(egg["t"])
        if born:
            u["pet_msgs"] += quest_add(u, "hatch", len(born))
            self.bot.save_local()
        return born, err

    def do_feed(self, uid, pid, food):
        u = self.prof(uid)
        p = find_pet(u, pid)
        name, cost, xp = FOODS[food]
        if p is None:
            return "❌ Không tìm thấy thú này."
        if p["lv"] >= max_lv(p):
            return "✨ Thú đã đạt cấp tối đa!" + ("" if p.get("star", 1) >= MAX_STAR else f' Nâng ★ để mở thêm {STAR_LV} cấp.')
        if u["money"] < cost:
            return f"❌ Cần **{short(cost)} Vàng** (bạn có {short(u['money'])})."
        u["money"] -= cost
        gain = feed_xp(p, xp)
        up = add_xp(p, gain)
        self.bot.save_local()
        nm = SP[p["sp"]]["name"]
        extra = f" 🆙 **Lên cấp {p['lv']}!**" if up else ""
        qn = quest_add(u, "feed")
        self.bot.save_local()
        return f"{name} → **{nm}** +{gain} XP.{extra} (Cấp {p['lv']}, còn {short(u['money'])} Vàng)" + "".join("\n" + x for x in qn)

    def do_dispatch(self, uid, pids, dest):
        u, up, now = self.prof(uid), self.prof(uid)["pet_up"], time.time()
        pets = [find_pet(u, i) for i in pids]
        if not pets or any(p is None or is_away(p) for p in pets):
            return "❌ Có thú đang đi thám hiểm hoặc không tồn tại."
        if dest in EVENT_DEST and weather_at(now) != EVENT_DEST[dest]:
            return f"❌ **{DESTS[dest][0]}** chỉ mở khi trời **{WEATHER[EVENT_DEST[dest]][0]}**."
        fee = ticket_fee(pets, dest)
        if u["money"] < fee:
            return f"❌ Vé vào **{DESTS[dest][0]}** cho {len(pets)} thú là **{short(fee)} Vàng** (bạn có {short(u['money'])})."
        u["money"] -= fee
        secs = trip_seconds(dest, up, pets)
        for p in pets:
            p["away"] = {"d": dest, "end": now + secs, "w": weather_at(now)}   # "w" thiếu ở chuyến cũ → weather_mult coi như 1.0
        self.bot.save_local()
        return f"🧭 **{len(pets)} thú** lên đường tới **{DESTS[dest][0]}** — về sau **{fmt_dur(secs)}**." + (f" Vé sự kiện: -{short(fee)} Vàng." if fee else "")

    def do_collect(self, uid):
        """→ (rows, total, last, notes, shout). rows: (code, lv, vàng, kết_quả, look); notes: dòng thông báo thêm
        (thú hoang, mảnh); shout: thú L/M/Giới Hạn vừa nhận để báo cả kênh."""
        u, now, rows, total, last = self.prof(uid), time.time(), [], 0, None
        found, shards, notes, shout = [], {}, [], []
        ev, tok = active_event(self.bot.db, self.bot.admin_ids), 0
        for p in u["pets"]:
            a = p.get("away")
            if not a or a["end"] > now:
                continue
            w = a.get("w")
            gold, res = roll_trip(p, a["d"], u["pet_up"], weather=w)
            add_xp(p, DESTS[a["d"]][1] // (240 if res == "fail" else 120))   # = 30 XP/giờ (15 khi về tay trắng)
            p["away"] = None
            total += gold
            last = a["d"]
            u["pet_treasures"] += res == "treasure"
            pb = pet_bonus(p)
            drop = roll_drop(boost=pb["drop"]) if res != "fail" else None
            if drop:
                _gear_add(u, drop)
                u["pet_msgs"].append(f"🎁 {SP[p['sp']]['name']} nhặt được **{PI.ACCESSORIES[drop]['name']}** khi thám hiểm!")
            if res != "fail":
                if ev:
                    tok += TOKEN_TRIP + (DESTS[a["d"]][1] >= 7200)
                if (sh := roll_shard(a["d"])):
                    shards[sh] = shards.get(sh, 0) + 1
                if (lim := roll_limited(self.bot.db, a["d"], w)):
                    u["pet_ltd"].append([season(), lim])   # ghi ngay để con sau trong cùng lượt thu hoạch đã tính suất
                if (wild := lim or roll_wild(a["d"], boost=pb["wild"])):
                    found.append((wild, bool(lim)))
            rows.append((p["sp"], p["lv"], gold, res, look_of(p)))
        for sp, is_ltd in found:   # thêm sau vòng lặp để không sửa list đang duyệt
            name = SP[sp]["name"]
            # shortcut: thú Giới Hạn vẫn vào chuồng khi cả chuồng lẫn túi đầy (khỏi mất con hiếm); cần giới hạn cứng thì bỏ force
            if is_ltd or not no_room(u):
                pet = new_pet(u, sp)
                where = store(u, pet, force=True)
                sync_dex(u)
                notes.append(f"{'✨' if is_ltd else '🐾'} Gặp **{pet_title(pet)}** hoang dã — đã vào {where}!")
                if SP[sp]["r"] in ANNOUNCE:
                    shout.append(pet)
            else:
                notes.append(f"🐾 Gặp **{name}** hoang dã nhưng chuồng và túi đều đầy nên nó bỏ đi.")
        for sp, n in shards.items():
            add_shard(u, sp, n)
            notes.append(f"🔮 +{n} mảnh **{SP[sp]['name']}** ({u['pet_shards'][sp]}/{SHARD_NEED[SP[sp]['r']]})")
        if tok:
            add_tokens(u, ev, tok)
            notes.append(f"🎟️ +{tok} Token **{ev['name']}**")
        if rows:
            u["money"] += total
            if (okc := sum(1 for r in rows if r[3] != "fail")):
                notes += quest_add(u, "trip", okc)
            u["pet_trips"] = u.get("pet_trips", 0) + len(rows)
            u["pet_gold"] = u.get("pet_gold", 0) + total
            if (tip := tip_line()):
                notes.append(tip)
            self.bot.money_src[int(uid)] = (f"Thú Cưng · thám hiểm {DESTS[last][0]}", time.time())
            self.bot.save_local()
        return rows, total, last, notes, shout

    def do_upgrade(self, uid, code):
        u = self.prof(uid)
        name, desc, _, mx = UPGRADES[code]
        lv = u["pet_up"].get(code, 0)
        if lv >= mx:
            return f"✨ **{name}** đã tối đa."
        cost = upgrade_cost(code, lv)
        if u["money"] < cost:
            return f"❌ Cần **{short(cost)} Vàng** (bạn có {short(u['money'])})."
        u["money"] -= cost
        u["pet_up"][code] = lv + 1
        self.bot.save_local()
        return f"🆙 **{name}** lên **cấp {lv + 1}/{mx}** ({desc} mỗi cấp). Còn {short(u['money'])} Vàng."

    def sell_now_price(self, p):
        """Giá tiệm trả: cơ bản theo hạng, +3%/cấp, +25%/sao; 0 = không nhận (thú Giới Hạn)."""
        return int(SELL_NOW.get(SP[p["sp"]]["r"], 0) * (1 + 0.03 * (p["lv"] - 1)) * (1 + 0.25 * (p.get("star", 1) - 1)))

    def do_sell_now(self, uid, pid):
        u = self.prof(uid)
        p = find_pet(u, pid)
        if p is None:
            return "❌ Không có thú mang số # đó."
        if is_away(p):
            return "❌ Thú đang thám hiểm — chờ nó về đã."
        price = self.sell_now_price(p)
        if not price:
            return "❌ Thú **Giới Hạn** quý hiếm, tiệm không mua — hãy rao ở Chợ Thú."
        strip_acc(u, p)   # phụ kiện về kho
        u["pets"].remove(p)
        u["money"] += price
        self.bot.money_src[int(uid)] = (f"Thú Cưng · bán ngay {SP[p['sp']]['name']}", time.time())
        self.bot.save_local()
        return f"💰 Đã bán ngay **{pet_title(p)}** Cấp {p['lv']} cho tiệm — nhận **{short(price)} Vàng**. (Rao ở Chợ Thú thường được giá cao hơn.)"

    def do_list(self, uid, pid, price):
        u = self.prof(uid)
        p = find_pet(u, pid)
        if p is None:
            return "❌ Không có thú mang số # đó."
        if is_away(p):
            return "❌ Thú đang thám hiểm — chờ nó về đã."
        if not PRICE_MIN <= price <= PRICE_MAX:
            return f"❌ Giá phải từ **{short(PRICE_MIN)}** đến **{short(PRICE_MAX)}** Vàng."
        if len(u["pet_listings"]) >= MAX_LISTINGS:
            return f"❌ Tối đa {MAX_LISTINGS} thú đang rao bán."
        used = {L["lid"] for _, L in all_listings(self.bot.db)}
        lid = next(x for x in ("".join(random.choices(string.ascii_lowercase + string.digits, k=4)) for _ in iter(int, 1))
                   if x not in used)
        strip_acc(u, p)   # phụ kiện về kho của chủ, không bán kèm
        u["pets"].remove(p)
        u["pet_listings"].append({"lid": lid, "pet": p, "price": price})
        self.bot.save_local()
        return (f"🏪 Đã rao bán **{pet_title(p)}** Cấp {p['lv']} giá **{short(price)}** "
                f"(người bán nhận {short(int(price * (1 - MARKET_TAX)))} sau thuế {MARKET_TAX:.0%}). Mã `{lid}`.")

    def do_unlist(self, uid, lid):
        u = self.prof(uid)
        L = next((x for x in u["pet_listings"] if x["lid"] == lid), None)
        if L is None:
            return "❌ Tin rao này không còn (có thể đã bán)."
        if no_room(u):
            return full_msg(u)
        u["pet_listings"].remove(L)
        u["pet_seq"] += 1
        L["pet"]["id"] = u["pet_seq"]
        where = store(u, L["pet"])
        self.bot.save_local()
        return f"↩️ Đã gỡ **{SP[L['pet']['sp']]['name']}** về {where}."

    def do_buy(self, uid, lid):
        u = self.prof(uid)
        hit = next(((sid, L) for sid, L in all_listings(self.bot.db) if L["lid"] == lid), None)
        if hit is None:
            return "❌ Thú này vừa được bán hoặc gỡ."
        sid, L = hit
        if sid == str(uid):
            return "❌ Không tự mua thú của mình."
        if u["money"] < L["price"]:
            return f"❌ Cần **{short(L['price'])} Vàng** (bạn có {short(u['money'])})."
        if no_room(u):
            return full_msg(u)
        seller = self.prof(sid)
        net = int(L["price"] * (1 - MARKET_TAX))
        u["money"] -= L["price"]
        seller["money"] += net
        seller["pet_listings"].remove(L)
        u["pet_seq"] += 1
        L["pet"]["id"] = u["pet_seq"]
        where = store(u, L["pet"])
        nm = SP[L["pet"]["sp"]]["name"]
        seller["pet_msgs"].append(f"💰 **{nm}** Cấp {L['pet']['lv']} đã bán — nhận **{short(net)} Vàng** (sau thuế).")
        self.bot.money_src[int(sid)] = (f"Thú Cưng · bán {nm}", time.time())
        self.bot.save_local()
        return f"🛒 Đã mua **{nm}** Cấp {L['pet']['lv']} giá **{short(L['price'])}**. Còn {short(u['money'])} Vàng." + bag_tag(where)

    # ---------- hiển thị ----------
    def do_buy_acc(self, uid, acc_id):
        u, a = self.prof(uid), PI.SHOP_ACC.get(acc_id)   # bản ✦ không bán
        if a is None:
            return "❌ Không có phụ kiện này."
        if u["money"] < a["price"]:
            return f"❌ Cần **{short(a['price'])}** Vàng, bạn chỉ có {short(u['money'])}."
        u["money"] -= a["price"]
        _gear_add(u, acc_id)
        self.bot.save_local()
        return f"✅ Đã mua **{a['name']}** ({acc_tag(acc_id, a)}). Còn {short(u['money'])} Vàng. Mặc ở nút **Trang bị** hoặc `!mac <số #> {acc_id}`."

    def _saved(self, msg):
        if msg[0] in "✅⭐":
            self.bot.save_local()
        return msg

    def do_equip(self, uid, pid, acc_id):
        return self._saved(equip(self.prof(uid), pid, acc_id))

    def do_unequip(self, uid, pid, slot):
        return self._saved(unequip(self.prof(uid), pid, slot))

    def do_merge(self, uid, acc_id):
        return self._saved(merge_gear(self.prof(uid), acc_id))

    def do_star(self, uid, pid):
        return self._saved(star_up(self.prof(uid), pid))

    def do_summon(self, uid, sp):
        msg, pet = summon(self.prof(uid), sp)
        if pet:
            self.bot.save_local()
        return msg, pet

    def do_breed(self, uid, a, b):
        msg, pet = breed(self.prof(uid), a, b)
        if pet:
            self.bot.save_local()
        return msg, pet

    def do_hunt(self, uid, pid=None, rng=random, info=None):
        """info (dict, tuỳ chọn) nhận kết cục đã ghi để dựng hoạt ảnh: sp, shiny, acc, scene, rare, res{gold,drop,shard,up}."""
        u, now = self.prof(uid), time.time()
        wait = u["pet_hunt_at"] + HUNT_CD - now
        if wait > 0:
            return f"⏳ Thú đang nghỉ lấy sức — săn tiếp sau **{int(wait) + 1} giây**."
        if pid is None:
            idle = [p for p in u["pets"] if not is_away(p)]
            if not idle:
                return "❌ Bạn chưa có thú nào rảnh để đi săn."
            p = max(idle, key=lambda q: q["lv"])
        else:
            p = find_pet(u, pid)
            if p is None:
                return "❌ Không tìm thấy thú mang số # đó."
            if is_away(p):
                return "❌ Thú này đang đi thám hiểm, chưa săn được."
        r, notes, xp, shard = hunt_reward(p, rng), [], 0, False
        base_xp = r["xp"]
        if r["drop"] == "cookie":
            base_xp += FOODS["quy"][2]
            notes.append(f"🍪 nhặt được Bánh Quy, ăn luôn (+{FOODS['quy'][2]} XP)")
        elif r["drop"] == "acc":
            aid = PI.random_acc(rng)
            _gear_add(u, aid)
            notes.append(f"🎁 nhặt được **{PI.ACCESSORIES[aid]['name']}**")
        elif r["drop"] == "egg":
            if len(u["pet_eggs"]) < EGG_SLOTS:
                u["pet_eggs"].append({"t": "bac", "ready": now + PI.EGGS["bac"]["secs"]})
                notes.append("🥚 nhặt được **Trứng Bạc** (đã cho vào lò ấp)")
            else:
                notes.append("🥚 thấy một Trứng Bạc nhưng Lò ấp đầy nên bỏ lại")
                r["drop"] = None   # không nhận được → hoạt ảnh không chiếu trứng
        if rng.random() < HUNT_SHARD_RATE:
            sh = rng.choice(dest_pool(rng.choice(("rung", "sanho", "hang")), "R"))
            add_shard(u, sh)
            shard = True
            notes.append(f"🔮 nhặt được 1 mảnh **{SP[sh]['name']}** ({u['pet_shards'][sh]}/{SHARD_NEED['R']})")
        if (wild := roll_wild(rng.choice(("rung", "sanho", "hang")), rng, pet_bonus(p)["wild"], HUNT_WILD_RATE)):
            if not no_room(u):
                wp = new_pet(u, wild, rng)
                where = store(u, wp)
                sync_dex(u)
                notes.append(f"🐾 Gặp **{pet_title(wp)}** hoang dã — đã vào {where}!")
            else:
                notes.append(f"🐾 Gặp **{SP[wild]['name']}** hoang dã nhưng chuồng và túi đều đầy nên nó bỏ đi.")
        up = 0
        if p["lv"] < max_lv(p):
            xp = feed_xp(p, base_xp)
            up = add_xp(p, xp)
        u["money"] += r["gold"]
        if (ev := active_event(self.bot.db, self.bot.admin_ids)) and rng.random() < TOKEN_HUNT:
            add_tokens(u, ev, 1)
            notes.append(f"🎟️ +1 Token **{ev['name']}**")
        notes += quest_add(u, "hunt")
        if (tip := tip_line()):
            notes.append(tip)
        u["pet_hunt_at"] = now
        self.bot.money_src[int(uid)] = ("Thú Cưng · săn thú", now)
        self.bot.save_local()
        if info is not None:
            res = {"gold": r["gold"], "drop": r["drop"], "shard": shard, "up": p["lv"] if up else 0}
            info.update(sp=p["sp"], shiny=p.get("shiny", False), acc=p.get("acc"), scene=hunt_scene(p), res=res,
                        rare=res["drop"] in ("egg", "acc") or shard or bool(wild) or SP[p["sp"]]["r"] in LIMITED)
        msg = f"🏹 **{SP[p['sp']]['name']}** đi săn: +{short(r['gold'])} Vàng" + (f", +{xp} XP" if xp else "") + "."
        if up:
            msg += f" 🆙 **Lên cấp {p['lv']}!**"
        return msg + "".join("\n" + n for n in notes)

    def do_give_pet(self, uid, names):
        """Admin: nhận đúng những loài chọn (tên hoặc mã, cách nhau dấu phẩy), mỗi con ★ tối đa + cấp tối đa. Cũng vào túi khi chuồng đầy."""
        u, got, bad = self.prof(uid), [], []
        for q in filter(None, (x.strip() for x in names.split(","))):
            hit = find_species(q)
            if len(hit) != 1:
                bad.append(f"`{q}` " + (f"(trùng: {', '.join(SP[c]['name'] for c in hit[:5])})" if hit else "(không có loài này)"))
            elif no_room(u):
                bad.append(f"`{q}` (chuồng và túi đều đầy)")
            else:
                pet = new_pet(u, hit[0])
                pet["star"] = MAX_STAR
                pet["lv"], pet["xp"] = max_lv(pet), 0
                got.append(f"**{pet_title(pet)}** → {store(u, pet)}")
        if got:
            sync_dex(u)
            self.bot.save_local()
        return ("🛠️ Đã nhận: " + ", ".join(got) + f" (★{MAX_STAR} • Cấp {MAX_LV + STAR_LV * (MAX_STAR - 1)})." if got else "") + ("\n❌ Bỏ qua: " + ", ".join(bad) if bad else "")

    def do_move(self, uid, ids, to_bag):
        """Chuyển thú giữa chuồng ↔ túi (phụ kiện của thú cất vào túi về kho)."""
        u = self.prof(uid)
        src, dst, cap = (u["pets"], u["pet_bag"], BAG_SLOTS) if to_bag else (u["pet_bag"], u["pets"], slots(u))
        moved, bad = [], []
        for pid in dict.fromkeys(ids):
            p = next((x for x in src if x["id"] == pid), None)
            if p is None:
                bad.append(f"#{pid} không " + ("ở trong chuồng" if to_bag else "ở trong túi"))
            elif to_bag and is_away(p):
                bad.append(f"#{pid} đang thám hiểm")
            elif len(dst) >= cap:
                bad.append(f"#{pid} — " + ("túi" if to_bag else "chuồng") + " đã đầy")
                break
            else:
                if to_bag:
                    strip_acc(u, p)
                src.remove(p)
                dst.append(p)
                moved.append(f"#{pid} {SP[p['sp']]['name']}")
        if moved:
            self.bot.save_local()
        return ((f"{'🎒 Đã cất vào túi' if to_bag else '🏠 Đã đưa ra chuồng'}: " + ", ".join(moved)) if moved else "") + ("\n❌ " + "; ".join(bad) if bad else "")

    async def bag_view(self, user):
        """→ (embed, file|None) màn túi chứa thú."""
        u = self.prof(user.id)
        pets = [(p["sp"], p["lv"], 1.0 if p["lv"] >= max_lv(p) else p["xp"] / xp_need(p["lv"]), "Trong túi", False, p["id"], look_of(p)) for p in u["pet_bag"]]
        e = discord.Embed(title="🎒 TÚI CHỨA THÚ", color=0xffc45a, description=(
            f"🎒 **{len(pets)}/{BAG_SLOTS}** thú • 🏠 chuồng {len(u['pets'])}/{slots(u)}\n"
            "Chuồng đầy thì thú mới (nở trứng, thú hoang, triệu hồi, mua chợ) **tự vào túi**.\n"
            "`!cattui <số #> [số #...]` cất thú vào túi • `!laytui <số #> [số #...]` đưa ra chuồng\n"
            "_Thú trong túi không đi thám hiểm / săn / đấu và không bán được — đưa ra chuồng trước._"))
        if HAS_PIL:
            try:
                img = await asyncio.to_thread(PI.pet_roster, pets, None, BAG_SLOTS, u["money"], "Túi chứa thú")
                e.set_image(url="attachment://tui.png")
                return e, to_file(img, "tui.png")
            except Exception as ex:
                print(f"⚠️ Lỗi vẽ túi thú: {ex}")
        e.add_field(name="Trong túi", value="\n".join(f"`#{p[5]}` {SP[p[0]]['name']} Cấp {p[1]}" for p in pets)[:1000] or "Túi trống.", inline=False)
        return e, None

    # ---------- Đợt 3: chiến đấu ----------
    def do_set_team(self, uid, ids):
        u, ids = self.prof(uid), list(dict.fromkeys(ids))
        if not 1 <= len(ids) <= TEAM_MAX:
            return f"❌ Đội hình cần 1–{TEAM_MAX} thú khác nhau."
        if any(find_pet(u, i) is None for i in ids):
            return "❌ Có số # không phải thú của bạn."
        u["pet_team"] = ids
        self.bot.save_local()
        pets = team_pets(u)
        return ("✅ Đội hình (thú đầu tiên đứng tuyến đầu, bị đánh trước — nên xếp Tanker 🛡️ lên đầu): "
                + " ➜ ".join(f"**{pet_title(p)}** {ROLE_NAME[SP[p['sp']]['kind']].split()[0]}" for p in pets) + f"\n{syn_text(pets)}")

    def _fight(self, uid, u, enemies, rng, rounds=ROUNDS_MAX):
        """→ (kết quả | None, lỗi). Thiếu đội thì không đánh."""
        fs = team_fighters(u)
        if not fs:
            return None, "❌ Chưa có đội hình — chọn 1–3 thú ở menu hoặc `!doihinh <số #> <số #> <số #>`."
        res = simulate(fs, enemies, rng, rounds)
        self.last_fight[int(uid)] = (fs, enemies, res)   # simulate sửa hp tại chỗ nên fs/enemies đã là máu cuối trận
        return res, ""

    def run_fight(self, uid, label, fn, *a):
        """Gọi một do_* có đánh nhau → (chữ, (đội mình, đội địch, kết quả, nhãn) | None nếu không đánh được)."""
        self.last_fight.pop(int(uid), None)
        note = fn(uid, *a)
        f = self.last_fight.pop(int(uid), None)
        return note, f and (*f, label)

    def _team_xp(self, u, xp):
        pets = team_pets(u)
        return sum(add_xp(p, feed_xp(p, max(1, xp // len(pets)))) for p in pets)

    def do_stage(self, uid, rng=random):
        u = self.prof(uid)
        a, n = arena(u), u["pet_stage"] + 1
        if n > STAGE_MAX:
            return f"🏆 Bạn đã vượt hết **{STAGE_MAX} ải**!"
        if a["stage"] >= STAGE_DAILY:
            return f"⏳ Hết **{STAGE_DAILY} lượt ải** hôm nay — mai quay lại nhé!"
        res, err = self._fight(uid, u, stage_enemies(n), rng)
        if err:
            return err
        a["stage"] += 1
        out = f"🏰 **Ải {n}** — {battle_text(res)}"
        if res["win"] == "a":
            gold = best_gold(team_pets(u)) * STAGE_GOLD(n)
            u["pet_stage"], u["money"] = n, u["money"] + gold
            ups = self._team_xp(u, XP_STAGE + 2 * n)
            self.bot.money_src[int(uid)] = ("Thú Cưng · đánh ải", time.time())
            out += f"\n💰 +{short(gold)} Vàng • XP cho đội" + (f" • 🆙 {ups} lần lên cấp" if ups else "")
        self.bot.save_local()
        return out + f"\n_(lượt ải hôm nay {a['stage']}/{STAGE_DAILY})_"

    def do_boss_day(self, uid, rng=random):
        u = self.prof(uid)
        a = arena(u)
        if a["boss"]:
            return "⏳ Hôm nay bạn đã đánh Boss ngày rồi — mai có boss mới!"
        boss = daily_boss(today())
        res, err = self._fight(uid, u, [boss], rng)
        if err:
            return err
        a["boss"] = 1
        lost, killed = 1 - res["pct_b"], res["pct_b"] <= 0
        gold = int(best_gold(team_pets(u)) * (BOSS_GOLD * lost + (BOSS_KILL if killed else 0)))
        u["money"] += gold
        self.bot.money_src[int(uid)] = ("Thú Cưng · boss ngày", time.time())
        self.bot.save_local()
        return (f"👹 **Boss ngày {boss['name'][2:]}** — {battle_text(res)}\nĐã hạ **{lost:.0%}** máu boss" + (" — **HẠ GỤC!** 🎉" if killed else "")
                + f"\n💰 +{short(gold)} Vàng")

    def do_monster(self, uid, rng=random):
        """Đánh quái ngẫu nhiên bằng đội hình (như owo): thắng được vàng + XP cho cả đội, thua chỉ được 1/4 XP. Hồi MONSTER_CD giây."""
        u, now = self.prof(uid), time.time()
        if (wait := u["pet_mon_at"] + MONSTER_CD - now) > 0:
            return f"⏳ Đội đang nghỉ — đánh quái tiếp sau **{int(wait) + 1} giây**."
        pets = team_pets(u)
        res, err = self._fight(uid, u, monster_team(pets, rng), rng) if pets else (None, "❌ Chưa có đội hình — chọn 1–3 thú ở `!daupet` hoặc `!doihinh <số #> <số #> <số #>`.")
        if err:
            return err
        u["pet_mon_at"] = now
        lv = max(f["lv"] for f in self.last_fight[int(uid)][1])
        won = res["win"] == "a"
        xp = (5 + lv // 2) if won else max(1, (5 + lv // 2) // 4)
        u["pet_mon_streak"] = u["pet_mon_streak"] + 1 if won else 0
        bonus = 1 + STREAK_BONUS * min(u["pet_mon_streak"] - 1, STREAK_CAP - 1) if won else 0
        gold = int(best_gold(pets) * MONSTER_GOLD * bonus) if won else 0
        ups = self._team_xp(u, xp)
        u["money"] += gold
        if gold:
            self.bot.money_src[int(uid)] = ("Thú Cưng · đánh quái", now)
        self.bot.save_local()
        return (f"👾 **Đánh quái** — {battle_head(res)}\n" + (f"💰 +{short(gold)} Vàng • " if won else "") + f"✨ +{xp} XP chia cho đội"
                + (f" • 🆙 {ups} lần lên cấp" if ups else "")
                + (f"\n🔥 **Chuỗi thắng {u['pet_mon_streak']}** (+{round((bonus - 1) * 100)}% vàng, tối đa +{round(STREAK_BONUS * (STREAK_CAP - 1) * 100)}%)" if won else "\n💔 Mất chuỗi thắng"))

    def do_duel(self, uid, target, rng=random):
        """Giao hữu với đội của người khác (họ không cần có mặt). Không cược vàng; chỉ thắng mới tính thưởng, tối đa PVP_DAILY trận/ngày."""
        if uid == target.id:
            return "❌ Không tự thách đấu chính mình."
        if str(target.id) not in self.bot.db:
            return "❌ Người này chưa chơi bot."
        u, t = self.prof(uid), self.prof(target.id)
        res, err = self._fight(uid, u, team_fighters(t), rng) if team_pets(t) else (None, f"❌ **{target.display_name}** chưa lập đội hình.")
        if err:
            return err
        a, out = arena(u), f"⚔️ **Thách đấu {target.display_name}** — {battle_head(res)}"
        if res["win"] == "a":
            if a["pvp"] < PVP_DAILY:
                a["pvp"] += 1
                u["pet_wins"] += 1
                ups = self._team_xp(u, XP_PVP * len(team_pets(u)))
                out += f"\n🏅 +1 thắng ({a['pvp']}/{PVP_DAILY} hôm nay) • XP cho đội" + (f" • 🆙 {ups} lần lên cấp" if ups else "")
            else:
                out += f"\n_(đã đủ {PVP_DAILY} trận thắng có thưởng hôm nay)_"
        self.bot.save_local()
        return out

    # ---------- Đợt 4: sự kiện ----------
    def ev(self):
        return active_event(self.bot.db, self.bot.admin_ids)

    def do_buy_event_egg(self, uid):
        u, ev = self.prof(uid), self.ev()
        if not ev:
            return "❌ Hiện không có sự kiện."
        bal = tokens(u, ev)[0]
        if len(u["pet_eggs"]) >= EGG_SLOTS:
            return f"❌ Lò ấp đầy ({EGG_SLOTS} trứng)."
        if bal < EVENT_EGG_COST:
            return f"❌ Cần **{EVENT_EGG_COST} Token** (bạn có {bal})."
        u["pet_tokens"][ev["season"]] = bal - EVENT_EGG_COST
        u["pet_eggs"].append({"t": "su_kien", "ev": ev["code"], "ready": time.time() + PI.EGGS["su_kien"]["secs"]})   # ghi mã sự kiện lúc mua: nở đúng loài dù sự kiện đã hết
        self.bot.save_local()
        return f"🥚 Đã đặt **Trứng Sự Kiện {ev['name']}** vào lò — nở sau {fmt_dur(PI.EGGS['su_kien']['secs'])}. Còn {bal - EVENT_EGG_COST} Token."

    def do_event_milestones(self, uid, rng=random):
        u, ev = self.prof(uid), self.ev()
        if not ev:
            return "❌ Hiện không có sự kiện."
        earned, lines = tokens(u, ev)[1], []
        for need, (gold, acc, egg) in EVENT_MILESTONES.items():
            key = f"{ev['season']}:{need}"
            if earned < need or key in u["pet_evt_claimed"]:
                continue
            if len(u["pet_eggs"]) + egg > EGG_SLOTS:
                lines.append(f"🥚 Mốc {need} cần trống {egg} chỗ trong lò ấp — nở bớt trứng rồi nhận lại.")
                break
            u["pet_evt_claimed"].append(key)
            u["money"] += gold
            gear = [PI.random_acc(rng) for _ in range(acc)]
            for g in gear:
                _gear_add(u, g)
            for _ in range(egg):
                u["pet_eggs"].append({"t": "su_kien", "ev": ev["code"], "ready": time.time() + PI.EGGS["su_kien"]["secs"]})
            lines.append(f"🎁 Mốc **{need} Token**: +{short(gold)} Vàng" + "".join(f", **{PI.ACCESSORIES[g]['name']}**" for g in gear) + (f", {egg} Trứng Sự Kiện" if egg else ""))
        if not lines:
            nxt = next((k for k in EVENT_MILESTONES if earned < k), None)
            return "Chưa có mốc mới để nhận." + (f" Mốc kế: **{nxt} Token** (bạn đã kiếm {earned})." if nxt else "")
        self.bot.money_src[int(uid)] = ("Thú Cưng · mốc sự kiện", time.time())
        self.bot.save_local()
        return "\n".join(lines)

    def do_boss_event(self, uid, rng=random):
        u, ev = self.prof(uid), self.ev()
        if not ev:
            return "❌ Hiện không có sự kiện."
        b, mx = boss_state(u, ev), boss_max_hp(ev["code"])
        if boss_total(self.bot.db, ev["season"]) >= mx:
            return "🎉 Boss đã bị cả server hạ gục — mở rương nhé!"
        if b["n"] >= BOSS_TURNS:
            return f"⏳ Hôm nay bạn đã dùng hết **{BOSS_TURNS} lượt** đánh Boss."
        res, err = self._fight(uid, u, [event_boss(ev["code"], 1e15)], rng, BOSS_ROUNDS)   # máu ảo: chỉ đếm sát thương gây ra
        if err:
            return err
        dmg = min(int(res["dmg_a"]), BOSS_HIT_CAP * mx // BOSS_SERVER_HITS)
        b["n"] += 1
        b["dmg"] += dmg
        self.bot.save_local()
        total = boss_total(self.bot.db, ev["season"])
        return (f"👹 **{event_boss(ev['code'], 1)['name'][2:]}** — {BOSS_ROUNDS} vòng\n" + "\n".join(res["log"])
                + f"\n💥 Bạn gây **{short(dmg)}** sát thương (tối đa {short(BOSS_HIT_CAP * mx // BOSS_SERVER_HITS)}/lượt) • cả server {short(min(total, mx))}/{short(mx)}" + (" — **BOSS ĐÃ GỤC!** 🎉" if total >= mx else ""))

    def do_boss_chest(self, uid, rng=random):
        u, ev = self.prof(uid), self.ev()
        if not ev:
            return "❌ Hiện không có sự kiện."
        b = boss_state(u, ev)
        if boss_total(self.bot.db, ev["season"]) < boss_max_hp(ev["code"]):
            return "❌ Boss chưa bị hạ — cả server cần đánh thêm."
        if b["dmg"] <= 0:
            return "❌ Bạn chưa gây sát thương nào lên Boss nên không có rương."
        if b["claimed"]:
            return "✅ Bạn đã nhận rương mùa này rồi."
        if len(u["pet_eggs"]) >= EGG_SLOTS:
            return "❌ Cần trống 1 chỗ trong lò ấp để mở rương."
        b["claimed"] = True
        gold = best_gold(u["pets"]) * BOSS_CHEST_GOLD
        u["money"] += gold
        out = f"🧰 Rương Boss: **+{short(gold)} Vàng**"
        if rng.random() < BOSS_CHEST_ACC:
            g = PI.random_acc(rng)
            _gear_add(u, g)
            out += f", **{PI.ACCESSORIES[g]['name']}**"
        if rng.random() < BOSS_CHEST_EGG:
            u["pet_eggs"].append({"t": "su_kien", "ev": ev["code"], "ready": time.time() + PI.EGGS["su_kien"]["secs"]})
            out += ", 🥚 **Trứng Sự Kiện**!"
        self.bot.money_src[int(uid)] = ("Thú Cưng · rương boss", time.time())
        self.bot.save_local()
        return out

    def do_claim_ach(self, uid):
        u = self.prof(uid)
        gold, gear, names = claim_achievements(u)
        if names:
            self.bot.money_src[int(uid)] = ("Thú Cưng · thành tựu", time.time())
            self.bot.save_local()
        return (f"🏅 Hoàn thành {len(names)} thành tựu: " + ", ".join(names) + f"\n+{short(gold)} Vàng" + "".join(f", **{PI.ACCESSORIES[g]['name']}**" for g in gear)) if names else ""

    async def weather_view(self):
        """→ (embed, file|None): thời tiết chi tiết có ảnh + dự báo 12 giờ."""
        now = time.time()
        dt, fc = weather_detail(now), weather_forecast(4, now)
        w, eff = dt["code"], weather_effects(dt["code"])
        left = fmt_dur(WEATHER_BLOCK - int(now + 7 * 3600) % WEATHER_BLOCK)
        e = discord.Embed(title=f"{WEATHER[w][0]} — đổi sau {left}", color=0x4fa3e9)
        e.description = (f"🌡️ **{dt['temp']}°C** • 💨 **{dt['wind']} km/h** • 💧 **{dt['hum']}%**\n_{dt['blurb']}_\n\n"
                         + "\n".join(f"{i} {x}" for i, x in eff))
        e.add_field(name="🕒 Dự báo 12 giờ tới", value="\n".join(
            f"`{h:02d}:00` {WEATHER[c][0]} — {DESTS[WEATHER[c][2]][0]} +{round((WEATHER[c][3] - 1) * 100)}%" for h, c in fc), inline=False)
        if HAS_PIL:
            try:
                img = await asyncio.to_thread(PI.weather_card, w, WEATHER[w][0], dt["temp"], dt["wind"], dt["hum"], dt["blurb"],
                                              [x for _, x in eff], [(f"{h:02d}:00", WEATHER[c][0]) for h, c in fc])
                e.set_image(url="attachment://thoitiet.png")
                return e, to_file(img, "thoitiet.png")
            except Exception as ex:
                print(f"⚠️ Lỗi vẽ thẻ thời tiết: {ex}")
        return e, None

    def do_claim_zoo(self, uid):
        u = self.prof(uid)
        sync_dex(u)
        got = claim_zoo(u) + claim_milestones(u)
        if not got:
            return "Chưa đủ bộ để nhận thưởng — sưu tầm thêm loài (xem `!bosuutap`)."
        self.bot.save_local()
        return f"🏆 Hoàn thành bộ sưu tập! Nhận **+{short(got)} Vàng**."

    async def main_view(self, user):
        """→ (embed, file|None) cho màn hình chuồng chính."""
        u, now = self.prof(user.id), time.time()
        pets = []
        for p in u["pets"]:
            st, ready = pet_status(p, now)
            xr = 1.0 if p["lv"] >= max_lv(p) else p["xp"] / xp_need(p["lv"])
            pets.append((p["sp"], p["lv"], xr, st, ready, p["id"], look_of(p)))
        eggs = [(e["t"], max(0.0, 1 - max(0, e["ready"] - now) / PI.EGGS[e["t"]]["secs"]), e["ready"] <= now) for e in u["pet_eggs"]]
        e = discord.Embed(title="🐾 NUÔI THÚ CƯNG & THÁM HIỂM", color=0xffc45a)
        ups = " • ".join(f"{UPGRADES[c][0].split(' ', 1)[0]} {u['pet_up'].get(c, 0)}" for c in UPGRADES)
        free = streak_text(u)
        e.description = (f"💰 **{short(u['money'])} Vàng** • 🏠 {len(u['pets'])}/{slots(u)} thú • 🎒 {len(u['pet_bag'])}/{BAG_SLOTS} túi • 🥚 {len(u['pet_eggs'])}/{EGG_SLOTS} trứng\n"
                         f"{free}\nNâng cấp: {ups}\n{weather_line()}\n"
                         f"📜 Nhiệm vụ hôm nay/tuần: {len(quest_sync(u)['paid'])}/{len(quests())} xong • `!nhiemvu`" + (f"\n{t}" if (t := tip_line()) else ""))
        if (ev := active_event(self.bot.db, self.bot.admin_ids)):
            e.description += f"\n{ev['icon']} **Sự kiện {ev['name']}** đang diễn ra — 🎟️ {tokens(u, ev)[0]} Token • nút **🎪 Sự Kiện**"
        if u["pet_msgs"]:
            e.add_field(name="Tin mới", value="\n".join(u["pet_msgs"][-5:])[:1000], inline=False)
            u["pet_msgs"].clear()
            self.bot.save_local()
        if u["pet_listings"]:
            e.add_field(name="Đang rao bán", value="\n".join(
                f"`{L['lid']}` {SP[L['pet']['sp']]['name']} Cấp {L['pet']['lv']} — {short(L['price'])}" for L in u["pet_listings"]), inline=False)
        e.set_footer(text=f"{user.display_name} • bảng tự đóng sau 5 phút không bấm")
        if HAS_PIL:
            try:
                img = await asyncio.to_thread(PI.pet_roster, pets, eggs, slots(u), u["money"])
                e.set_image(url="attachment://chuong.png")
                return e, to_file(img, "chuong.png")
            except Exception as ex:
                print(f"⚠️ Lỗi vẽ chuồng thú: {ex}")
        e.add_field(name="Thú của bạn", value="\n".join(
            f"`#{p[5]}` {SP[p[0]]['name']} Cấp {p[1]} — {p[3]}" for p in pets) or "Chưa có thú.", inline=False)
        return e, None

    async def open_hub(self, ctx):
        e, f = await self.main_view(ctx.author)
        view = PetHub(self, ctx.author)
        kw = {"file": f} if f else {}
        view.message = await ctx.send(embed=e, view=view, **kw)

    # ---------- lệnh ----------
    @commands.command(name="thucung", aliases=["pet", "pets", "tc"])
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def thucung(self, ctx):
        self.bot.get_profile(ctx.author.id)["name"] = ctx.author.name
        await self.open_hub(ctx)

    @commands.command(name="chothu", aliases=["petmarket", "chopet"])
    async def chothu(self, ctx):
        view = MarketView(self, ctx.author)
        e, f = await view.render()
        await ctx.send(embed=e, view=view, **({"file": f} if f else {}))

    @commands.command(name="banthu", aliases=["sellpet"])
    async def banthu(self, ctx, pid: int = None, price: str = None):
        v = parse_gold(price) if price else None
        if pid is None or v is None:
            return await ctx.send("Cách dùng: `!banthu <số #> <giá>` — ví dụ `!banthu 3 50m`.")
        await ctx.send(self.do_list(ctx.author.id, pid, v))

    @commands.command(name="banngay", aliases=["sellnow"])
    async def banngay(self, ctx, pid: int = None, ok: str = None):
        p = None if pid is None else find_pet(self.prof(ctx.author.id), pid)
        if p is None:
            return await ctx.send("Cách dùng: `!banngay <số #>` — bán thẳng thú cho tiệm, nhận vàng ngay (không thuế, giá thấp hơn chợ).")
        if (ok or "").lower() != "ok":   # bán là không hoàn lại → xem giá trước, gõ thêm `ok` để chốt
            price = self.sell_now_price(p)
            return await ctx.send(f"Tiệm trả **{short(price)} Vàng** cho **{pet_title(p)}** Cấp {p['lv']}. Chốt bán: `!banngay {pid} ok`"
                                  if price else "❌ Thú **Giới Hạn** quý hiếm, tiệm không mua — hãy rao ở Chợ Thú.")
        await ctx.send(self.do_sell_now(ctx.author.id, pid))

    @commands.command(name="xem", aliases=["thexem", "petcard"])
    async def xem(self, ctx, pid: int = None, member: discord.Member = None):
        if pid is None:
            return await ctx.send("Cách dùng: `!xem <số #> [@người]` — xem thẻ thú để khoe.")
        owner = member or ctx.author
        p = find_pet(self.prof(owner.id), pid)
        if p is None:
            return await ctx.send("❌ Không tìm thấy thú mang số # đó.")
        gear = ", ".join(PI.ACCESSORIES[a]["name"] for a in (p.get("acc") or {}).values() if a in PI.ACCESSORIES)
        lines = bonus_lines(p) + ([f"Mặc: {gear}"] if gear else [])
        e = discord.Embed(title=f"🐾 {pet_title(p)} — Cấp {p['lv']} • {PI.lv_title(p['lv'])}", color=0xffc45a)
        e.set_footer(text=f"Chủ nhân: {owner.display_name}")
        kw = {}
        if HAS_PIL:
            try:
                title = f"Thú của {owner.display_name}"[:28]
                if want_anim(rare_pet(p)):   # thú hiếm/Shiny: thẻ có thú nhún nhẹ
                    e.set_image(url="attachment://the.gif")
                    kw["file"] = gif_file(await asyncio.to_thread(lambda: PI.gif_bytes(*PI.card_bob_frames(
                        p["sp"], lv=p["lv"], title=title, lines=lines, **card_kwargs(p)))), "the.gif")
                else:
                    e.set_image(url="attachment://the.png")
                    kw["file"] = to_file(await asyncio.to_thread(
                        lambda: PI.pet_card(p["sp"], p["lv"], title, lines=lines, **card_kwargs(p))), "the.png")
            except Exception as ex:
                print(f"⚠️ Lỗi vẽ thẻ thú: {ex}")
        if "file" not in kw:
            e.description = "\n".join(lines) or "Chưa có chỉ số cộng thêm."
        await ctx.send(embed=e, **kw)

    @commands.command(name="mac", aliases=["wear"])
    async def mac(self, ctx, pid: int = None, acc_id: str = None):
        if pid is None or acc_id is None:
            return await ctx.send("Cách dùng: `!mac <số #> <mã phụ kiện>` — xem mã ở `!phukien`.")
        await ctx.send(self.do_equip(ctx.author.id, pid, acc_id.lower()))

    @commands.command(name="thao", aliases=["unwear"])
    async def thao(self, ctx, pid: int = None, slot: str = None):
        if pid is None or slot is None:
            return await ctx.send("Cách dùng: `!thao <số #> <hat|back|aura>`.")
        await ctx.send(self.do_unequip(ctx.author.id, pid, slot.lower()))

    @commands.command(name="ghep", aliases=["merge"])
    async def ghep(self, ctx, acc_id: str = None):
        if acc_id is None:
            u = self.prof(ctx.author.id)
            ok = [f"`{c}` {a['name']} ×{u['pet_gear'][c]} (phí {short(int(a['price'] * MERGE_FEE))})"
                  for c, a in PI.SHOP_ACC.items() if u["pet_gear"].get(c, 0) >= MERGE_N]
            return await ctx.send(f"Cách dùng: `!ghep <mã phụ kiện>` — ghép {MERGE_N} món trùng thành bản ✦ mạnh hơn {round((PI.PREMIUM_MULT - 1) * 100)}%.\n"
                                  + ("Đang ghép được: " + " • ".join(ok) if ok else "Chưa có món nào đủ số lượng."))
        await ctx.send(self.do_merge(ctx.author.id, acc_id.lower()))

    @commands.command(name="nangsao", aliases=["starup"])
    async def nangsao(self, ctx, pid: int = None):
        if pid is None:
            return await ctx.send("Cách dùng: `!nangsao <số #>` — hiến các thú trùng loài để thêm ★ (+10% vàng, +25 cấp tối đa/sao).")
        await ctx.send(self.do_star(ctx.author.id, pid))

    @commands.command(name="santhu")
    async def santhu(self, ctx, pid: int = None):
        info = {}
        msg = self.do_hunt(ctx.author.id, pid, info=info)   # quay thưởng + ghi dữ liệu xong rồi mới dựng hình
        kw = {}
        if info and HAS_PIL and ANIM_MODE != "off":
            try:
                args = (info["sp"], info["res"], info["shiny"], info["acc"], info["scene"], weather_at())
                if want_anim(info["rare"]):
                    kw["file"] = gif_file(await asyncio.to_thread(lambda: PI.gif_bytes(*PI.hunt_frames(*args))), "san.gif")
                else:   # săn thường: ảnh tĩnh nhỏ = khung cuối
                    kw["file"] = to_file(await asyncio.to_thread(lambda: PI.hunt_frames(*args)[0][-1]), "san.png")
            except Exception as ex:
                print(f"⚠️ Lỗi dựng hoạt ảnh săn: {ex}")
        await ctx.send(msg, **kw)

    @commands.command(name="laypet", aliases=["givepet"])
    @commands.check(lambda ctx: ctx.author.id in ctx.bot.admin_ids)   # cùng điều kiện với admin_only() bên admin_tools
    async def laypet(self, ctx, *, names: str = ""):
        await ctx.send(self.do_give_pet(ctx.author.id, names) if names.strip() else
                       "Dùng: `!laypet <tên hoặc mã loài>[, loài khác]` — vd `!laypet rồng băng thần, kỳ lân vũ trụ` (xem tên ở `!bosuutap`).")

    @commands.command(name="tui", aliases=["bag", "tuithu"])
    async def tui(self, ctx):
        e, f = await self.bag_view(ctx.author)
        await ctx.send(embed=e, **({"file": f} if f else {}))

    @commands.command(name="cattui", aliases=["catthu"])
    async def cattui(self, ctx, *ids: int):
        await ctx.send(self.do_move(ctx.author.id, ids, True) if ids else "Dùng: `!cattui <số #> [số #...]` — số # xem ở màn chuồng `!thucung`.")

    @commands.command(name="laytui", aliases=["lamthu"])
    async def laytui(self, ctx, *ids: int):
        await ctx.send(self.do_move(ctx.author.id, ids, False) if ids else "Dùng: `!laytui <số #> [số #...]` — số # xem ở `!tui`.")

    @commands.command(name="thoitiet")
    async def thoitiet(self, ctx):
        e, f = await self.weather_view()
        await ctx.send(embed=e, **({"file": f} if f else {}))

    @commands.command(name="nhiemvu", aliases=["quest", "nv"])
    async def nhiemvu(self, ctx):
        await ctx.send(embed=quest_embed(self.prof(ctx.author.id)))

    @commands.command(name="bosuutap", aliases=["zoo", "bst"])
    @commands.cooldown(1, 5, commands.BucketType.user)
    async def bosuutap(self, ctx):
        reward = self.do_claim_zoo(ctx.author.id)
        u = self.prof(ctx.author.id)
        lines = []
        for r, (have, total) in zoo_progress(u).items():
            tag = (" ✅ đã nhận thưởng" if r in u["pet_zoo_claimed"] else f" • thưởng {short(ZOO_REWARDS[r])} Vàng") if r in ZOO_REWARDS else ""
            lines.append(f"**{PI.RARITY[r][0]}**: {have}/{total}{tag}")
        nxt = next(((k, g) for k, g in ZOO_MILESTONES.items() if f"n{k}" not in u["pet_zoo_claimed"]), None)
        lines.append(f"**Mốc số loài** (không tính Giới Hạn): {dex_count(u)}" + (f" • mốc kế **{nxt[0]}** loài → +{short(nxt[1])} Vàng" if nxt else " ✅ đã nhận hết mốc"))
        e = discord.Embed(title="📖 BỘ SƯU TẬP THÚ CƯNG", color=0xffc45a,
                          description=(reward + "\n\n" if reward.startswith("🏆") else "") + "\n".join(lines))
        kw, view = {}, ZooView(self, ctx.author, set(u["pet_dex"]))
        if HAS_PIL:
            try:
                e.set_image(url="attachment://zoo.png")
                kw["file"], kw["view"] = await view.file(), view
            except Exception as ex:
                print(f"⚠️ Lỗi vẽ bộ sưu tập: {ex}")
        view.message = await ctx.send(embed=e, **kw)

    @commands.command(name="toppet", aliases=["xephangpet", "petrank"])
    @commands.cooldown(1, 5, commands.BucketType.user)
    async def toppet(self, ctx):
        view = TopView(self, ctx.author)
        e, f = await view.render()
        view.message = await ctx.send(embed=e, **({"file": f, "view": view} if f else {}))

    @commands.command(name="daupet", aliases=["arena", "dau"])
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def daupet(self, ctx):
        view = ArenaView(self, ctx.author)
        e, f = await view.render()
        view.message = await ctx.send(embed=e, view=view, **({"file": f} if f else {}))

    @commands.command(name="doihinh", aliases=["team"])
    async def doihinh(self, ctx, *ids: int):
        if not ids:
            return await ctx.send("Cách dùng: `!doihinh <số #> [số #] [số #]` — chọn 1–3 thú vào đội chiến đấu (hoặc dùng menu ở `!daupet`).")
        await ctx.send(self.do_set_team(ctx.author.id, list(ids)))

    @commands.command(name="thachdau", aliases=["duel"])
    @commands.cooldown(1, 5, commands.BucketType.user)
    async def thachdau(self, ctx, member: discord.Member = None):
        if member is None:
            return await ctx.send("Cách dùng: `!thachdau @người` — đánh giao hữu với đội của họ (không cược vàng).")
        note, fight = self.run_fight(ctx.author.id, f"Thách đấu {member.display_name}"[:30], self.do_duel, member)
        await play_fight(ctx, note, fight)

    @commands.command(name="danhquai", aliases=["quai", "monster", "dq"])
    async def danhquai(self, ctx):
        note, fight = self.run_fight(ctx.author.id, "Đánh quái", self.do_monster)
        await play_fight(ctx, note, fight)

    @commands.command(name="chiso", aliases=["stats", "thongso", "chisopet"])
    async def chiso(self, ctx, a: typing.Union[int, discord.Member] = None, b: discord.Member = None):
        """!chiso = bảng chỉ số mọi thú của bạn • !chiso @người = của họ • !chiso <số #> [@người] = thẻ chi tiết một thú."""
        pid, owner = (None, a) if isinstance(a, discord.Member) else (a, b)
        owner = owner or ctx.author
        u = self.prof(owner.id)
        if pid is None:
            pool = [(p, "") for p in u["pets"]] + [(p, "túi") for p in u["pet_bag"]]
            if not pool:
                return await ctx.send("🐾 Chưa có thú nào để xem chỉ số.")
            rows = sorted(({"id": p["id"], "sp": p["sp"], "lv": p["lv"], "look": look_of(p), "st": combat_stats(p), "role": ROLE_NAME[SP[p["sp"]]["kind"]], "tag": t,
                            "power": int((combat_stats(p)["hp"] * combat_stats(p)["atk"]) ** 0.5)} for p, t in pool), key=lambda r: -r["power"])
            head = f"📊 **Chỉ số {len(rows)} thú của {owner.display_name}** (xếp theo lực chiến) • xem kỹ một con: `!chiso <số #>`"
            if not HAS_PIL:
                return await ctx.send(head + "\n" + "\n".join(f"`#{r['id']}` {SP[r['sp']]['name']} Lv{r['lv']} {r['role']} — HP {short(r['st']['hp'])} ATK {short(r['st']['atk'])} DEF {short(r['st']['def'])} SPD {r['st']['spd']}" for r in rows[:25]))
            files = []
            for i in range(0, min(len(rows), STAT_PER_IMG * 5), STAT_PER_IMG):
                files.append(to_file(await asyncio.to_thread(PI.stat_table, rows[i:i + STAT_PER_IMG], f"Thú của {owner.display_name}"[:28], i + 1, len(rows)), f"chiso{i}.png"))
            return await ctx.send(head + (f"\n_(chỉ hiện {STAT_PER_IMG * 5} thú mạnh nhất)_" if len(rows) > STAT_PER_IMG * 5 else ""), files=files)
        p = find_pet(u, pid)
        if p is None:
            return await ctx.send("❌ Không tìm thấy thú mang số # đó trong chuồng (thú trong túi xem ở bảng `!chiso`).")
        c, kind = combat_stats(p), SP[p["sp"]]["kind"]
        text = f"**{pet_title(p)}** • Cấp {p['lv']} • {ROLE_NAME[kind]}"
        f = None
        if HAS_PIL:
            try:
                f = to_file(await asyncio.to_thread(lambda: PI.stat_card(p["sp"], p["lv"], f"Chỉ số của {owner.display_name}"[:28], c, ROLE_NAME[kind], KIND_ROLE[kind],
                                                                          list(KIND_ROLE.values()), 10 + p["lv"] // 5 + max(KIND_SPD.values()), bonus_lines(p), **card_kwargs(p))), "chiso.png")
            except Exception as ex:
                print(f"⚠️ Lỗi vẽ chỉ số: {ex}")
        await ctx.send(text if f else text + f"\n❤️ HP {short(c['hp'])} • ⚔️ ATK {short(c['atk'])} • 🛡️ DEF {short(c['def'])} • 💨 SPD {c['spd']} • 💥 {c['crit']:.0%} • 🌀 {c['eva']:.0%}", **({"file": f} if f else {}))

    @commands.command(name="thanhtuu", aliases=["thanhtich", "ach"])
    async def thanhtuu(self, ctx):
        e, f = await ach_render(self.prof(ctx.author.id), self.do_claim_ach(ctx.author.id))
        await ctx.send(embed=e, **({"file": f} if f else {}))

    @commands.command(name="skpet")
    @commands.check(lambda ctx: ctx.author.id in ctx.bot.admin_ids)   # cùng điều kiện với admin_only() bên admin_tools
    async def skpet(self, ctx, arg: str = None):
        """!skpet — xem • !skpet <mã> — bật • !skpet tat — tắt • !skpet auto — theo lịch."""
        a = (arg or "").lower()
        if a and a not in EVENTS and a not in ("tat", "auto"):
            return await ctx.send(f"❌ Mã không có. Dùng: {', '.join(f'`{c}`' for c in EVENTS)}, `tat`, `auto`.")
        if a:   # lưu vào hồ sơ của chính admin; bản ghi mới nhất của các admin thắng
            self.prof(ctx.author.id)["pet_evt_override"] = {"code": "off" if a == "tat" else a, "at": time.time()}
            self.bot.save_local()
        ev, o = self.ev(), evt_override(self.bot.db, self.bot.admin_ids)
        if ev:
            how = "bật thủ công" if o and o["code"] in EVENTS else f"theo lịch, còn {ev['left']} ngày"
            now = f"{ev['icon']} **{ev['name']}** ({how})"
        else:
            now = "không có sự kiện" + (" (đang **tắt** thủ công)" if o and o["code"] == "off" else "")
        cal = "\n".join(f"`{c}` {e['icon']} {e['name']} — " + (f"{e['start'][1]:02d}/{e['start'][0]:02d}, {e['days']} ngày (xấp xỉ)" if e["start"] else "chỉ bật thủ công")
                        for c, e in EVENTS.items())
        await ctx.send(f"🎪 Sự kiện đang chạy: {now}\n{cal}\n_Bật: `!skpet <mã>` • Tắt: `!skpet tat` • Về theo lịch: `!skpet auto`_")

    @commands.command(name="kiemdo", aliases=["dohay", "huongdando", "gearguide"])
    async def kiemdo(self, ctx):
        view = GuideView(self, ctx.author)
        e, f = await view.render()
        view.message = await ctx.send(embed=e, view=view, **({"file": f} if f else {}))

    @commands.command(name="kiempet", aliases=["petxin", "huongdanpet"])
    async def kiempet(self, ctx):
        view = GuideView(self, ctx.author, pet_guide_pages(), PI.pet_guide_image)
        e, f = await view.render()
        view.message = await ctx.send(embed=e, view=view, **({"file": f} if f else {}))

    @commands.command(name="phukien", aliases=["shopphukien", "petgear"])
    async def phukien(self, ctx):
        view = AccessoryShopView(self, ctx.author)
        e, f = await view.render()
        view.message = await ctx.send(embed=e, view=view, **({"file": f} if f else {}))


# ==========================================
# GIAO DIỆN
# ==========================================
class OwnedView(View):
    """View chỉ chủ nhân bấm được, tự đóng sau 5 phút không thao tác."""
    def __init__(self, cog, user):
        super().__init__(timeout=IDLE_TIMEOUT)
        self.cog, self.user, self.message = cog, user, None
        self.times, self.note = 1, ""   # times: số lần lặp mỗi cú bấm (×1/×5/×10/×25); note: dòng kết quả hiện ngay trên màn, khỏi sinh tin nhắn mới

    def times_button(self, row):
        self.tb = Button(label=f"Số lần: ×{self.times}", style=discord.ButtonStyle.secondary, emoji="🔁", row=row)
        self.tb.callback = self.cycle
        return self.tb

    async def cycle(self, interaction):
        self.times = {1: 5, 5: 10, 10: 25}.get(self.times, 1)
        self.tb.label = f"Số lần: ×{self.times}"
        await self.refresh(interaction)

    def repeat(self, fn):
        """Gọi fn() (trả chữ, ❌ = lỗi, ✨ = đã tối đa) tối đa self.times lần, dừng ở lần lỗi đầu tiên. → (dòng kết quả, list lần thành công)."""
        ok, stop = [], None
        for _ in range(self.times):
            m = fn()
            if m[0] in "❌✨":
                stop = m
                break
            ok.append(m)
        if not ok:
            return stop, ok
        extra = [x for m in ok[:-1] for x in m.split("\n")[1:]]   # dòng thưởng nhiệm vụ của các lần trước vẫn hiện
        return (f"×{len(ok)} " if len(ok) > 1 else "") + "\n".join(ok[-1].split("\n") + extra) + (f"\n{stop}" if stop else ""), ok

    async def refresh(self, interaction, note=None):
        """Vẽ lại màn tại chỗ (sửa chính tin nhắn này)."""
        if note is not None:
            self.note = note
        if hasattr(self, "build"):
            self.build()
        await interaction.response.edit_message(embed=self.embed(), view=self)

    def head(self):
        return f"{self.note}\n\n" if self.note else ""

    async def interaction_check(self, interaction):
        if interaction.user.id != self.user.id:
            await interaction.response.send_message("❌ Đây không phải chuồng của bạn! Gõ `!thucung` để mở chuồng riêng.", ephemeral=True)
            return False
        return True

    async def on_timeout(self):
        if self.message:
            try:
                await self.message.edit(view=None)
            except discord.HTTPException:
                pass


class ImageView(OwnedView):
    """View có ảnh. Lớp con khai báo IMG (tên file), image() (đồng bộ → ảnh PIL) và embed(img=False) — img=True bỏ phần chữ mà ảnh đã thay."""
    IMG = "anh.png"

    async def render(self):
        """→ (embed, file | None); không Pillow hoặc lỗi vẽ thì embed chữ."""
        if HAS_PIL:
            try:
                f = to_file(await asyncio.to_thread(self.image), self.IMG)
                e = self.embed(img=True)
                e.set_image(url=f"attachment://{self.IMG}")
                return e, f
            except Exception as ex:
                print(f"⚠️ Lỗi vẽ {self.IMG}: {ex}")
        return self.embed(), None

    async def refresh(self, interaction, note=None):
        if note is not None:
            self.note = note
        if hasattr(self, "build"):
            self.build()
        await interaction.response.defer()
        e, f = await self.render()
        await interaction.edit_original_response(embed=e, attachments=[f] if f else [], view=self)


async def open_view(interaction, v):
    """Mở view có ảnh thành tin ẩn (defer trước vì vẽ ảnh có thể quá 3 giây của Discord)."""
    await interaction.response.defer(ephemeral=True)
    e, f = await v.render()
    await interaction.followup.send(embed=e, view=v, ephemeral=True, **({"file": f} if f else {}))


class PetHub(OwnedView):
    @discord.ui.button(label="Trứng", style=discord.ButtonStyle.success, emoji="🥚", row=0)
    async def b_egg(self, interaction, button):
        await open_view(interaction, EggView(self.cog, self.user))

    @discord.ui.button(label="Cho ăn", style=discord.ButtonStyle.primary, emoji="🍖", row=0)
    async def b_feed(self, interaction, button):
        v = FeedView(self.cog, self.user)
        if not v.has_pets:
            return await interaction.response.send_message("Bạn chưa có thú nào cần cho ăn.", ephemeral=True)
        await open_view(interaction, v)

    @discord.ui.button(label="Thám hiểm", style=discord.ButtonStyle.primary, emoji="🧭", row=0)
    async def b_explore(self, interaction, button):
        await open_view(interaction, ExploreView(self.cog, self.user))

    @discord.ui.button(label="Nâng cấp", style=discord.ButtonStyle.secondary, emoji="🛒", row=1)
    async def b_up(self, interaction, button):
        v = UpgradeView(self.cog, self.user)
        await interaction.response.send_message(embed=v.embed(), view=v, ephemeral=True)

    @discord.ui.button(label="Chợ thú", style=discord.ButtonStyle.secondary, emoji="🏪", row=1)
    async def b_market(self, interaction, button):
        await open_view(interaction, MarketView(self.cog, self.user))

    @discord.ui.button(label="Trang bị", style=discord.ButtonStyle.secondary, emoji="👑", row=1)
    async def b_gear(self, interaction, button):
        v = EquipView(self.cog, self.user)
        await interaction.response.send_message(embed=v.embed(), view=v, ephemeral=True)

    @discord.ui.button(label="Nâng sao", style=discord.ButtonStyle.secondary, emoji="⭐", row=1)
    async def b_star(self, interaction, button):
        if not self.cog.prof(self.user.id)["pets"]:
            return await interaction.response.send_message("Bạn chưa có thú nào để nâng sao.", ephemeral=True)
        v = StarView(self.cog, self.user)
        await interaction.response.send_message(embed=v.embed(), view=v, ephemeral=True)

    @discord.ui.button(label="Linh hồn", style=discord.ButtonStyle.secondary, emoji="🔮", row=2)
    async def b_soul(self, interaction, button):
        v = SoulView(self.cog, self.user)
        await interaction.response.send_message(embed=v.embed(), view=v, ephemeral=True)

    @discord.ui.button(label="Lai tạo", style=discord.ButtonStyle.secondary, emoji="🧬", row=2)
    async def b_breed(self, interaction, button):
        v = BreedView(self.cog, self.user)
        if not v.can:
            return await interaction.response.send_message("Cần ít nhất 2 thú cùng độ hiếm (Thường/Hiếm/Sử Thi, không Shiny, đang rảnh) để lai.", ephemeral=True)
        await interaction.response.send_message(embed=v.embed(), view=v, ephemeral=True)

    @discord.ui.button(label="Nhiệm vụ", style=discord.ButtonStyle.secondary, emoji="📜", row=2)
    async def b_quest(self, interaction, button):
        await interaction.response.send_message(embed=quest_embed(self.cog.prof(self.user.id)), ephemeral=True)

    @discord.ui.button(label="Thời tiết", style=discord.ButtonStyle.secondary, emoji="☁️", row=2)
    async def b_weather(self, interaction, button):
        await interaction.response.defer(ephemeral=True)
        e, f = await self.cog.weather_view()
        await interaction.followup.send(embed=e, ephemeral=True, **({"file": f} if f else {}))

    @discord.ui.button(label="Đấu Pet", style=discord.ButtonStyle.danger, emoji="⚔️", row=2)
    async def b_arena(self, interaction, button):
        await open_view(interaction, ArenaView(self.cog, self.user))

    @discord.ui.button(label="Sự Kiện", style=discord.ButtonStyle.success, emoji="🎪", row=3)
    async def b_event(self, interaction, button):
        if not self.cog.ev():
            return await interaction.response.send_message("🎪 Hiện chưa có sự kiện nào — banner sẽ hiện ở chuồng khi có.", ephemeral=True)
        v = EventView(self.cog, self.user)
        await interaction.response.send_message(embed=v.embed(), view=v, ephemeral=True)

    @discord.ui.button(label="Thành tựu", style=discord.ButtonStyle.secondary, emoji="🏅", row=3)
    async def b_ach(self, interaction, button):
        await interaction.response.defer(ephemeral=True)
        e, f = await ach_render(self.cog.prof(self.user.id), self.cog.do_claim_ach(self.user.id))
        await interaction.followup.send(embed=e, ephemeral=True, **({"file": f} if f else {}))

    @discord.ui.button(label="Làm mới", style=discord.ButtonStyle.secondary, emoji="🔄", row=1)
    async def b_refresh(self, interaction, button):
        await interaction.response.defer()
        e, f = await self.cog.main_view(self.user)
        await interaction.edit_original_response(embed=e, attachments=[f] if f else [], view=self)


class EggView(ImageView):
    IMG = "trung.png"

    def __init__(self, cog, user):
        super().__init__(cog, user)
        sel = Select(placeholder="Mua trứng để ấp...", options=[
            discord.SelectOption(label=f"{e['name']} • {short(e['cost'])} Vàng", value=c, description=f"Ấp {fmt_dur(e['secs'])}")
            for c, e in PI.EGGS.items() if not e.get("ev")])
        sel.callback = self.buy
        self.add_item(sel)
        self.add_item(self.times_button(2))

    def image(self):
        return PI.egg_shop_image([(c, fmt_dur(e["secs"])) for c, e in PI.EGGS.items() if not e.get("ev")], self.cog.prof(self.user.id)["money"])

    def embed(self, img=False):
        lines = []
        for c, e in PI.EGGS.items():
            if e.get("ev"):
                continue
            odds = " • ".join(f"{PI.RARITY[r][0]} {w}%" for r, w in e["odds"].items())
            lines.append(f"**{e['name']}** — {short(e['cost'])} Vàng, ấp {fmt_dur(e['secs'])}\n└ {odds}")
        return discord.Embed(title="🥚 CỬA HÀNG TRỨNG", color=0x7fd1ae, description=self.head() + f"💰 Bạn có **{short(self.cog.prof(self.user.id)['money'])}** Vàng" + ("" if img else "\n\n" + "\n\n".join(lines)))

    async def buy(self, interaction):
        code = interaction.data["values"][0]
        await self.refresh(interaction, self.repeat(lambda: self.cog.do_buy_egg(self.user.id, code))[0])

    @discord.ui.button(label="Nhận trứng miễn phí hôm nay", style=discord.ButtonStyle.success, emoji="🎁", row=1)
    async def free(self, interaction, button):
        await interaction.response.send_message(self.cog.do_free_egg(self.user.id), ephemeral=True)

    @discord.ui.button(label="Nở trứng đã sẵn sàng", style=discord.ButtonStyle.primary, emoji="🐣", row=1)
    async def hatch_btn(self, interaction, button):
        eggs = []
        born, err = self.cog.do_hatch_ready(self.user.id, eggs)
        if not born:
            return await interaction.response.send_message(err or "⏳ Chưa có trứng nào nở — xem % ấp ở màn chuồng (🔄 Làm mới).", ephemeral=True)
        await interaction.response.defer(ephemeral=True)
        for p, egg in zip(born, eggs):
            if (gf := await reveal_file(p, "NỞ TRỨNG", egg)):
                await interaction.followup.send(file=gf, ephemeral=True)
            sp, rar = SP[p["sp"]], PI.RARITY[SP[p["sp"]]["r"]][0]
            e = discord.Embed(title=f"🐣 Nở ra {'✨ Shiny ' if p.get('shiny') else ''}{sp['name']} ({rar})!", color=0xffc45a)
            kw = {}
            if HAS_PIL:
                try:
                    e.set_image(url="attachment://tho.png")
                    kw["file"] = to_file(await asyncio.to_thread(PI.pet_card, p["sp"], p["lv"], shiny=p.get("shiny", False), star=p.get("star", 1), acc=p.get("acc")), "tho.png")
                except Exception as ex:
                    print(f"⚠️ Lỗi vẽ thẻ thú: {ex}")
            await interaction.followup.send(embed=e, ephemeral=True, **kw)
            if sp["r"] in ANNOUNCE:  # khoe cả kênh
                try:
                    await interaction.channel.send(f"🎉 {self.user.mention} vừa ấp ra **{sp['name']}** — độ hiếm **{rar}**!")
                except discord.HTTPException:
                    pass
        if err:
            await interaction.followup.send(err, ephemeral=True)


class FeedView(ImageView):
    IMG = "choan.png"

    def __init__(self, cog, user):
        super().__init__(cog, user)
        self.pid = None
        self.has_pets = bool(self.pets())
        self.build()

    def pets(self):
        return [p for p in self.cog.prof(self.user.id)["pets"] if p["lv"] < max_lv(p)][:25]

    def build(self):
        self.clear_items()
        pets = self.pets()
        if not pets:
            return
        sel = Select(placeholder="Chọn thú muốn cho ăn", options=[
            discord.SelectOption(label=f"#{p['id']} {SP[p['sp']]['name']} • Cấp {p['lv']}"[:100], value=str(p["id"]), default=p["id"] == self.pid)
            for p in pets])
        sel.callback = self.pick
        self.add_item(sel)
        for i, (code, (name, cost, xp)) in enumerate(FOODS.items()):
            b = Button(label=f"{name} {short(cost)} (+{xp} XP)"[:80], style=discord.ButtonStyle.primary, row=1 + i // 5)
            b.callback = self.make_feed(code)
            self.add_item(b)
        self.add_item(self.times_button(3))

    def image(self):
        u = self.cog.prof(self.user.id)
        p = find_pet(u, self.pid)
        pet = p and {"code": p["sp"], "name": SP[p["sp"]]["name"], "lv": p["lv"], "look": look_of(p), "xp": p.get("xp", 0),
                     "need": xp_need(p["lv"]) if p["lv"] < max_lv(p) else 0, "title": PI.lv_title(p["lv"])}
        return PI.feed_image(pet, [(c, n, cost, xp) for c, (n, cost, xp) in FOODS.items()], u["money"])

    def embed(self, img=False):
        p = find_pet(self.cog.prof(self.user.id), self.pid)
        pick = "" if p is None or p["lv"] >= max_lv(p) else (
            f"Đang chọn **#{p['id']} {SP[p['sp']]['name']}** Cấp {p['lv']} — còn {short(xp_need(p['lv']) - p['xp'])} XP để lên cấp {p['lv'] + 1}\n")
        return discord.Embed(title="🍖 CHO ĂN", color=0xe98a4f, description=(
            self.head() + pick + f"💰 Bạn có **{short(self.cog.prof(self.user.id)['money'])}** Vàng\n"
            f"Chọn thú rồi bấm món ăn (🔁 để cho ăn nhiều lần một cú bấm). Cấp tối đa **{MAX_LV}** (+{STAR_LV} mỗi ★ của thú).\n"
            + ("" if img else "\n".join(f"{n} — {short(c)} Vàng → +{x} XP" for n, c, x in FOODS.values()))))

    async def pick(self, interaction):
        self.pid = int(interaction.data["values"][0])
        await self.refresh(interaction)

    def make_feed(self, food):
        async def cb(interaction):
            if self.pid is None:
                return await interaction.response.send_message("Chọn thú trước đã.", ephemeral=True)
            note, ok = self.repeat(lambda: self.cog.do_feed(self.user.id, self.pid, food))
            p = find_pet(self.cog.prof(self.user.id), self.pid)
            anim = any("🆙" in m for m in ok) and p is not None and want_anim(p["lv"] % 10 == 0)   # "hiếm" = lên cấp mốc 10/20/30/40/50
            await self.refresh(interaction, note)
            if anim and (gf := await reveal_file(p, f"LÊN CẤP {p['lv']}", rare=True)):
                await interaction.followup.send(file=gf, ephemeral=True)
        return cb


class ExploreView(ImageView):
    IMG, PER = "thamhiem.png", 6   # PER = điểm đến mỗi trang ảnh (3 × 2)

    def __init__(self, cog, user):
        super().__init__(cog, user)
        self.dest, self.pids, self.sels, self.page = "rung", [], [], 0
        self.build()

    def dest_list(self):
        """Điểm đến đang mở: điểm sự kiện chỉ hiện khi thời tiết hiện tại đúng."""
        return [c for c in DESTS if c not in EVENT_DEST or weather_at() == EVENT_DEST[c]]

    def pages(self):
        return -(-len(self.dest_list()) // self.PER)

    def idle(self):
        return [p for p in self.cog.prof(self.user.id)["pets"] if not is_away(p)][:25]

    def build(self):
        """Dựng lại hai menu (giữ lựa chọn đang chọn làm mặc định) — nút bấm giữ nguyên."""
        for x in self.sels:
            self.remove_item(x)
        u, idle, lst = self.cog.prof(self.user.id), self.idle(), self.dest_list()
        if self.dest not in lst:   # điểm sự kiện đã đóng cửa
            self.dest = "rung"
        self.page = min(self.page, self.pages() - 1)
        self.prev.disabled, self.nxt.disabled = self.page == 0, self.page >= self.pages() - 1
        self.pids = [i for i in self.pids if any(p["id"] == i for p in idle)]
        d = Select(placeholder=f"Điểm đến: {DESTS[self.dest][0]}", options=[
            discord.SelectOption(label=f"{n} • {fmt_dur(trip_seconds(c, u['pet_up']))} • ~{short(int(base * GOLD_MULT_TRIP))}", value=c, default=c == self.dest,
                                 description=f"Rủi ro về tay trắng {max(0, risk - 0.02 * u['pet_up'].get('bua', 0)):.0%}{weather_tag(c)}")
            for c, (n, _, base, risk) in DESTS.items() if c in lst])
        d.callback = self.pick_dest
        self.sels = [d]
        if idle:
            s = Select(placeholder="Chọn thú đi (nhiều con cũng được)", min_values=1, max_values=len(idle), options=[
                discord.SelectOption(label=f"#{p['id']} {SP[p['sp']]['name']} • Cấp {p['lv']}"[:100], value=str(p["id"]), default=p["id"] in self.pids)
                for p in idle])
            s.callback = self.pick_pets
            self.sels.append(s)
        for x in self.sels:
            self.add_item(x)

    def image(self):
        u, w = self.cog.prof(self.user.id), weather_at()
        cards = []
        for c in self.dest_list()[self.page * self.PER:][:self.PER]:
            n, _, base, risk = DESTS[c]
            k = weather_mult(c, w)
            cards.append({"name": n, "scene": DEST_SCENE[c], "dur": fmt_dur(trip_seconds(c, u["pet_up"])), "gold": int(base * GOLD_MULT_TRIP),
                          "risk": max(0, risk - 0.02 * u["pet_up"].get("bua", 0)), "kinds": "/".join(KIND_NAME[x] for x in DEST_KINDS[c]),
                          "weather": (k > 1) - (k < 1), "event": c in EVENT_DEST, "sel": c == self.dest})
        party = [(p["sp"], look_of(p)) for i in self.pids if (p := find_pet(u, i))]
        return PI.explore_image(cards, self.page + 1, self.pages(), party)

    def embed(self, img=False):
        return discord.Embed(title="🧭 THÁM HIỂM", color=0x4fa3e9, description=(
            self.head() + f"Điểm đến: **{DESTS[self.dest][0]}** • Thú sẽ đi: **{len(self.pids)}**\n"
            "Chọn điểm đến + thú (hoặc **Tất cả thú rảnh**) rồi bấm **Xuất phát**. Về đúng giờ thì bấm **Thu hoạch**.\n"
            "Thú hiếm, cấp cao, Balo và Bùa may mắn cho nhiều vàng hơn. Đi hụt chỉ mất công, không mất thú.\n"
            "Thời tiết lúc **xuất phát** quyết định buff vàng và thú Giới Hạn của chuyến đó; chuyến thành công còn có thể gặp thú hoang hoặc nhặt mảnh linh hồn.\n"
            f"{weather_line()}\n\n"
            + (f"Hệ hợp vùng được +{round((KIND_BONUS - 1) * 100)}% vàng. Điểm sự kiện (vé {round(EVENT_TICKET * 100)}% vàng/thú) chỉ mở khi: " + " • ".join(f"{DESTS[c][0]} ({WEATHER[w][0]})" for c, w in EVENT_DEST.items())
               if img else
               "\n".join(f"**{n}** — {fmt_dur(s)}, ~{short(int(b * GOLD_MULT_TRIP))} Vàng cho thú Thường cấp 1 • hệ hợp: {'/'.join(KIND_NAME[k] for k in DEST_KINDS[c])} (+{round((KIND_BONUS - 1) * 100)}% vàng)"
                          + (f" • chỉ khi {WEATHER[EVENT_DEST[c]][0]} • vé {round(EVENT_TICKET * 100)}% vàng/thú" if c in EVENT_DEST else "") for c, (n, s, b, _) in DESTS.items()))))

    async def pick_dest(self, interaction):
        self.dest = interaction.data["values"][0]
        self.page = self.dest_list().index(self.dest) // self.PER
        await self.refresh(interaction)

    @discord.ui.button(label="Trước", style=discord.ButtonStyle.secondary, emoji="◀", row=2)
    async def prev(self, interaction, button):
        self.page = max(0, self.page - 1)
        await self.refresh(interaction)

    @discord.ui.button(label="Sau", style=discord.ButtonStyle.secondary, emoji="▶", row=2)
    async def nxt(self, interaction, button):
        self.page += 1   # build() kẹp lại nếu vượt trang cuối
        await self.refresh(interaction)

    async def pick_pets(self, interaction):
        self.pids = [int(x) for x in interaction.data["values"]]
        await self.refresh(interaction)

    @discord.ui.button(label="Tất cả thú rảnh", style=discord.ButtonStyle.secondary, emoji="🐾", row=2)
    async def all_idle(self, interaction, button):
        self.pids = [p["id"] for p in self.idle()]
        await self.refresh(interaction)

    @discord.ui.button(label="Xuất phát", style=discord.ButtonStyle.success, emoji="🚀", row=2)
    async def go(self, interaction, button):
        if not self.pids:
            return await interaction.response.send_message("Chọn thú trước đã.", ephemeral=True)
        msg = self.cog.do_dispatch(self.user.id, self.pids, self.dest)
        p = find_pet(self.cog.prof(self.user.id), self.pids[0]) if msg.startswith("🧭") else None
        dest = self.dest
        if p:
            self.pids = []
        await self.refresh(interaction, msg)   # kết quả hiện trên màn, menu thú cập nhật (thú đã đi biến khỏi danh sách)
        if p and want_anim(dest in EVENT_DEST) and (gf := await depart_file(p, dest)):   # rare = điểm sự kiện
            await interaction.followup.send(file=gf, ephemeral=True)

    @discord.ui.button(label="Thu hoạch", style=discord.ButtonStyle.primary, emoji="💰", row=2)
    async def collect(self, interaction, button):
        await interaction.response.defer(ephemeral=True)
        rows, total, last, notes, shout = self.cog.do_collect(self.user.id)
        if not rows:
            return await interaction.followup.send("Chưa có thú nào về tới nơi.", ephemeral=True)
        u = self.cog.prof(self.user.id)
        e = discord.Embed(title="💰 THÁM HIỂM VỀ", color=0xffc45a,
                          description=f"Nhận **+{short(total)} Vàng** — số dư **{short(u['money'])}**." + "".join("\n" + n for n in notes))
        kw = {}
        if HAS_PIL:
            try:
                e.set_image(url="attachment://ketqua.png")
                kw["file"] = to_file(await asyncio.to_thread(PI.expedition_result, DESTS[last][0], rows, total), "ketqua.png")
            except Exception as ex:
                print(f"⚠️ Lỗi vẽ kết quả thám hiểm: {ex}")
        if not kw:
            e.add_field(name="Chi tiết", value="\n".join(f"{SP[c]['name']} Cấp {l}: +{short(g)}" for c, l, g, _ in rows)[:1000])
        await interaction.followup.send(embed=e, ephemeral=True, **kw)
        for p in shout:   # thú hoang L/M/Giới Hạn: chiếu lộ diện
            if (gf := await reveal_file(p, "GẶP THÚ HOANG")):
                await interaction.followup.send(file=gf, ephemeral=True)
        await shout_rare(interaction, self.user, shout)


class UpgradeView(OwnedView):
    def __init__(self, cog, user):
        super().__init__(cog, user)
        self.build()

    def build(self):
        self.clear_items()
        u = self.cog.prof(self.user.id)
        sel = Select(placeholder="Chọn món muốn nâng cấp", options=[
            discord.SelectOption(
                label=f"{n} • cấp {u['pet_up'].get(c, 0)}/{mx}"[:100], value=c,
                description=(f"{desc} • giá {short(upgrade_cost(c, u['pet_up'].get(c, 0)))}" if u["pet_up"].get(c, 0) < mx else "Đã tối đa")[:100])
            for c, (n, desc, _, mx) in UPGRADES.items()])
        sel.callback = self.buy
        self.add_item(sel)
        self.add_item(self.times_button(1))

    def embed(self):
        u = self.cog.prof(self.user.id)
        return discord.Embed(title="🛒 ĐỒ NÂNG CẤP", color=0xb08cff, description=self.head() + f"💰 Bạn có **{short(u['money'])}** Vàng • chọn món là nâng ngay (🔁 để nâng nhiều cấp một lần)\n\n" + "\n".join(
            f"**{n}** — cấp {u['pet_up'].get(c, 0)}/{mx} • {d} mỗi cấp • giá cấp k: {short(b)} × (k+1)²" for c, (n, d, b, mx) in UPGRADES.items()))

    async def buy(self, interaction):
        code = interaction.data["values"][0]
        await self.refresh(interaction, self.repeat(lambda: self.cog.do_upgrade(self.user.id, code))[0])


class SoulView(OwnedView):
    def __init__(self, cog, user):
        super().__init__(cog, user)
        u = cog.prof(user.id)
        self.have = sorted(((c, n) for c, n in u["pet_shards"].items() if n > 0 and c in SP and SP[c]["r"] in SHARD_NEED),
                           key=lambda t: -t[1])[:25]
        if self.have:
            sel = Select(placeholder="Triệu hồi thú bằng mảnh linh hồn...", options=[
                discord.SelectOption(label=f"{SP[c]['name']} • {n}/{SHARD_NEED[SP[c]['r']]} mảnh"[:100], value=c,
                                     description=f"{PI.RARITY[SP[c]['r']][0]} • phí {short(SUMMON_FEE[SP[c]['r']])} Vàng"[:100])
                for c, n in self.have])
            sel.callback = self.pick
            self.add_item(sel)

    def embed(self):
        rule = " • ".join(f"{PI.RARITY[r][0]} {SHARD_NEED[r]} mảnh + {short(SUMMON_FEE[r])}" for r in SHARD_NEED)
        where = " • ".join(f"{DESTS[d][0]} → {PI.RARITY[r][0]}" for d, r in SHARD_RARITY.items())
        have = "\n".join(f"**{SP[c]['name']}** ({PI.RARITY[SP[c]['r']][0]}): {n}/{SHARD_NEED[SP[c]['r']]}" for c, n in self.have)
        return discord.Embed(title="🔮 MẢNH LINH HỒN", color=0xb08cff, description=(
            "Thám hiểm thành công (và đôi khi đi săn) rơi mảnh linh hồn của loài hợp với vùng. Đủ mảnh + trả phí là **triệu hồi chắc chắn**, không cần may mắn.\n"
            f"Cần: {rule}\nVùng rơi: {where}\n\n" + (have or "Bạn chưa có mảnh nào.")))

    async def pick(self, interaction):
        msg, pet = self.cog.do_summon(self.user.id, interaction.data["values"][0])
        await send_reveal(interaction, msg, pet, "TRIỆU HỒI")
        await shout_rare(interaction, self.user, [pet] if pet else [])


class BreedView(OwnedView):
    def __init__(self, cog, user):
        super().__init__(cog, user)
        self.pids = []
        u = cog.prof(user.id)
        ok = [p for p in u["pets"] if SP[p["sp"]]["r"] in BREED and not p.get("shiny") and not is_away(p)][:25]
        self.can = len(ok) >= 2
        if self.can:
            sel = Select(placeholder="Chọn đúng 2 thú cùng độ hiếm", min_values=2, max_values=2, options=[
                discord.SelectOption(label=f"#{p['id']} {SP[p['sp']]['name']} • Cấp {p['lv']}"[:100], value=str(p["id"]),
                                     description=PI.RARITY[SP[p["sp"]]["r"]][0]) for p in ok])
            sel.callback = self.pick
            self.add_item(sel)

    def embed(self):
        rows = "\n".join(f"**{PI.RARITY[r][0]}** — phí {short(fee)}: " + ", ".join(f"{PI.RARITY[k][0]} {v}%" for k, v in odds.items())
                         for r, (fee, odds) in BREED.items())
        return discord.Embed(title="🧬 LAI TẠO", color=0xe36fb0, description=(
            "Ghép **2 thú cùng độ hiếm** ra 1 thú mới cấp 1 (hệ giống một trong hai bố mẹ). Hai bố mẹ **mất**, phụ kiện trả về kho.\n"
            f"Hai con **trùng loài** được +{BREED_SAME}% cơ hội lên hạng. Không lai thú Shiny hoặc đang thám hiểm.\n\n{rows}"))

    async def pick(self, interaction):
        self.pids = [int(x) for x in interaction.data["values"]]
        await interaction.response.send_message(f"Đã chọn **#{self.pids[0]}** và **#{self.pids[1]}** — bấm **Lai tạo** để xác nhận.", ephemeral=True)

    @discord.ui.button(label="Lai tạo", style=discord.ButtonStyle.danger, emoji="🧬", row=1)
    async def go(self, interaction, button):
        if len(self.pids) != 2:
            return await interaction.response.send_message("Chọn đủ 2 thú trước đã.", ephemeral=True)
        msg, pet = self.cog.do_breed(self.user.id, *self.pids)
        self.pids = []
        await send_reveal(interaction, msg, pet, "LAI TẠO")
        await shout_rare(interaction, self.user, [pet] if pet else [])


def quest_embed(u):
    return discord.Embed(title="📜 NHIỆM VỤ", color=0xffc45a, description=quest_text(u) + "\n\nXong là được trả vàng ngay. Ngày đổi 0h, tuần đổi sáng thứ Hai (giờ VN). Thưởng tăng theo cấp thú cao nhất của bạn.")


def weather_tag(dest):
    """Gắn vào mô tả vùng: 🔼/🔽 theo thời tiết hiện tại."""
    k = weather_mult(dest, weather_at())
    return " • 🔼 thời tiết" if k > 1 else " • 🔽 thời tiết" if k < 1 else ""


async def shout_rare(interaction, user, pets):
    """Báo cả kênh khi nhận thú L/M/Giới Hạn (ngoài đường nở trứng, vốn đã tự báo)."""
    for p in pets:
        sp = SP[p["sp"]]
        if sp["r"] in ANNOUNCE:
            try:
                await interaction.channel.send(f"🎉 {user.mention} vừa nhận được **{sp['name']}** — độ hiếm **{PI.RARITY[sp['r']][0]}**!")
            except discord.HTTPException:
                pass


TOP_BOARDS = {"lv": ("⭐ Thú cấp cao nhất", lambda v: f"Cấp {v}"),
              "zoo": ("📖 Bộ sưu tập", lambda v: f"{v}/{len(SP)} loài"),
              "gold": ("💰 Vàng kiếm từ thám hiểm", lambda v: f"{short(v)}"),
              "power": ("⚔️ Lực chiến đội", lambda v: f"{short(v)}"),
              "wins": ("🏅 Thắng PvP", lambda v: f"{v} trận")}


class ZooView(OwnedView):
    """Sổ sưu tầm theo trang (PI.ZOO_PER loài/trang): ◀ ▶ hoặc menu nhảy thẳng tới hạng muốn xem."""
    def __init__(self, cog, user, owned):
        super().__init__(cog, user)
        self.owned, self.page = owned, 0
        self.pages = -(-len(SP) // PI.ZOO_PER)
        self.build()

    def build(self):
        self.clear_items()
        codes = PI.zoo_codes()
        sel = Select(placeholder="Nhảy tới hạng...", row=0, options=[
            discord.SelectOption(label=f"{PI.RARITY[r][0]} {sum(1 for c in SP if SP[c]['r'] == r and c in self.owned)}/{sum(1 for s in SP.values() if s['r'] == r)}",
                                 value=r) for r in PI.RARITY_ORDER])   # value = mã hạng (duy nhất); trước là số trang nên nhiều hạng trùng trang → Discord từ chối menu
        sel.callback = self.jump
        self.add_item(sel)
        for label, step, dis in (("◀ Trước", -1, self.page == 0), ("Sau ▶", 1, self.page == self.pages - 1)):
            b = Button(label=label, style=discord.ButtonStyle.secondary, row=1, disabled=dis)
            b.callback = self.make_turn(step)
            self.add_item(b)

    async def file(self):
        return to_file(await asyncio.to_thread(PI.zoo_image, self.owned, self.page), "zoo.png")

    async def show(self, interaction):
        self.build()
        await interaction.response.defer()
        await interaction.edit_original_response(attachments=[await self.file()], view=self)

    def make_turn(self, step):
        async def cb(interaction):
            self.page = max(0, min(self.pages - 1, self.page + step))
            await self.show(interaction)
        return cb

    async def jump(self, interaction):
        self.page = next(i for i, c in enumerate(PI.zoo_codes()) if SP[c]["r"] == interaction.data["values"][0]) // PI.ZOO_PER
        await self.show(interaction)


class TopView(OwnedView):
    """Bảng xếp hạng có ảnh (top 10, sprite thú mạnh nhất của từng người); menu đổi bảng."""
    def __init__(self, cog, user):
        super().__init__(cog, user)
        self.key = "lv"
        sel = Select(placeholder="Chọn bảng xếp hạng...", options=[
            discord.SelectOption(label=t, value=k, default=k == "lv") for k, (t, _) in TOP_BOARDS.items()])
        sel.callback = self.pick
        self.add_item(sel)

    def rows(self):
        db, fmt = self.cog.bot.db, TOP_BOARDS[self.key][1]
        out = []
        for uid, name, v in top_rows(db, self.key):
            u = db.get(uid) or db.get(int(uid)) or {}   # khóa hồ sơ là chuỗi hoặc số tùy bot
            best = max(u.get("pets", []), key=lambda p: (p["lv"], PI.RARITY[SP[p["sp"]]["r"]][2]), default=None)
            out.append((name, fmt(v), best and best["sp"], bool(best and best.get("shiny"))))
        return out

    async def render(self):
        """→ (embed, file | None); không có Pillow thì embed dạng chữ."""
        title, rows = TOP_BOARDS[self.key][0], self.rows()
        e = discord.Embed(title="🏆 BẢNG XẾP HẠNG THÚ CƯNG", color=0xffc45a)
        if HAS_PIL:
            try:
                e.set_image(url="attachment://top.png")
                return e, to_file(await asyncio.to_thread(PI.top_image, title.split(" ", 1)[1], "Top 10 • chọn bảng khác ở menu bên dưới", rows), "top.png")
            except Exception as ex:
                print(f"⚠️ Lỗi vẽ bảng xếp hạng: {ex}")
        e.description = f"**{title}**\n" + ("\n".join(f"**{i}.** {n} — {v}" for i, (n, v, _, _) in enumerate(rows, 1)) or "Chưa có ai.")
        return e, None

    async def pick(self, interaction):
        self.key = interaction.data["values"][0]
        for o in self.children[0].options:
            o.default = o.value == self.key
        await interaction.response.defer()
        e, f = await self.render()
        await interaction.edit_original_response(embed=e, attachments=[f] if f else [], view=self)


SHOP_PAGE = 6


class AccessoryShopView(OwnedView):
    """Shop có ảnh từng món, mỗi trang SHOP_PAGE món."""
    def __init__(self, cog, user):
        super().__init__(cog, user)
        self.page, self.fast = 0, False   # fast = "xem nhanh": danh sách chữ, 25 món/trang (menu mua tối đa 25 mục)
        self.build()

    @property
    def size(self):
        return 25 if self.fast else SHOP_PAGE

    @property
    def pages(self):
        return -(-len(PI.SHOP_ACC) // self.size)

    def items(self):
        return list(PI.SHOP_ACC.items())[self.page * self.size:][:self.size]

    def build(self):
        self.clear_items()
        sel = Select(placeholder="Mua phụ kiện...", row=0, options=[
            discord.SelectOption(label=f"{a['name']} • {short(a['price'])} Vàng"[:100], value=c,
                                 description=f"{SLOT_NAME[a['slot']]} • {acc_tag(c, a)}"[:100]) for c, a in self.items()])
        sel.callback = self.buy
        self.add_item(sel)
        for label, step, dis in (("◀ Trước", -1, self.page == 0), ("Sau ▶", 1, self.page == self.pages - 1)):
            b = Button(label=label, style=discord.ButtonStyle.secondary, row=1, disabled=dis)
            b.callback = self.make_turn(step)
            self.add_item(b)
        b = Button(label="Xem ảnh" if self.fast else "Xem nhanh", style=discord.ButtonStyle.primary, emoji="🖼️" if self.fast else "⚡", row=1)
        b.callback = self.toggle
        self.add_item(b)

    async def render(self):
        """→ (embed, file|None) của trang hiện tại."""
        u = self.cog.prof(self.user.id)
        rows = [(c, a["name"], f"{SLOT_NAME[a['slot']]} • {acc_tag(c, a)}", f"{short(a['price'])} Vàng") for c, a in self.items()]
        own = ", ".join(f"{PI.ACCESSORIES[c]['name']} ×{n}" for c, n in u["pet_gear"].items() if n > 0 and c in PI.ACCESSORIES)
        e = discord.Embed(title=f"👑 SHOP PHỤ KIỆN — trang {self.page + 1}/{self.pages}", color=0xc77dff)
        e.add_field(name="Kho của bạn", value=(own or "Trống")[:1000], inline=False)
        if self.fast:
            e.description = "\n".join(f"`{c}` **{n}** — {l1} • {l2} • **{pr}**" for c, n, l1, l2, pr in (
                (c, a["name"], SLOT_NAME[a["slot"]], acc_tag(c, a), f"{short(a['price'])}") for c, a in self.items()))
            return e, None
        e.set_footer(text=f"Mặc/tháo bằng nút Trang bị ở chuồng • hoặc !mac <số #> <mã> / !thao <số #> <hat|back|aura> • có {MERGE_N} món trùng: !ghep <mã> → bản ✦")
        if HAS_PIL:
            try:
                e.set_image(url="attachment://shop.png")
                return e, to_file(await asyncio.to_thread(PI.accessory_shop_image, rows, self.page + 1, self.pages), "shop.png")
            except Exception as ex:
                print(f"⚠️ Lỗi vẽ shop phụ kiện: {ex}")
        e.description = "\n".join(f"`{c}` **{n}** — {l1} • {l2}" for c, n, l1, l2 in rows)
        return e, None

    async def show(self, interaction):
        self.build()
        await interaction.response.defer()
        e, f = await self.render()
        await interaction.edit_original_response(embed=e, attachments=[f] if f else [], view=self)

    def make_turn(self, step):
        async def cb(interaction):
            self.page = max(0, min(self.pages - 1, self.page + step))
            await self.show(interaction)
        return cb

    async def toggle(self, interaction):
        self.fast, self.page = not self.fast, 0
        await self.show(interaction)

    async def buy(self, interaction):
        await interaction.response.send_message(self.cog.do_buy_acc(self.user.id, interaction.data["values"][0]), ephemeral=True)



# ==========================================
# HƯỚNG DẪN KIẾM ĐỒ XỊN (!kiemdo) — nhiều trang, mỗi trang có ảnh
# ==========================================
GUIDE_TEXT = (
    "**Có 5 cách kiếm phụ kiện:**\n"
    "🛒 **Shop** — `!phukien`, mua bằng Vàng (1tr – 90tr/món).\n"
    f"🗺️ **Thám hiểm** — mỗi chuyến thành công rơi đồ **{pct(DROP_RATE)}%**; món rẻ rơi nhiều hơn món đắt. "
    "Đồ có chỉ số *rơi đồ* (Khăn Choàng Vàng, Bộ Lễ Hội) giúp rơi nhiều hơn.\n"
    "🏹 **Săn nhanh** — `!santhu` thỉnh thoảng rơi phụ kiện.\n"
    "🎁 **Trứng Bí Ẩn** — 50% tặng kèm 1 phụ kiện.\n"
    f"✦ **Ghép** — `!ghep <mã>` gộp {MERGE_N} món trùng → bản ✦ mạnh ×{PI.PREMIUM_MULT} (phí {pct(MERGE_FEE)}% giá món).\n\n"
    "**Mặc đủ 3 món cùng bộ** (Mũ + Lưng + Hào quang) được cộng thêm chỉ số của bộ.\n"
    "Bấm ▶ để xem ảnh: món xịn nhất theo chỉ số • bản ✦ • từng bộ trang bị."
)


def guide_pages():
    """→ [(tiêu đề, mô tả, danh sách ô ảnh | None)]; ô ảnh = (phụ kiện đang mặc, tên, dòng 1, dòng 2)."""
    best = {}
    for c, a in PI.SHOP_ACC.items():
        if a["val"] > best.get(a["stat"], (None, {"val": 0}))[1]["val"]:
            best[a["stat"]] = (c, a)
    pages = [("📖 Các cách kiếm đồ", GUIDE_TEXT, None)]
    for title, suffix, note in (("🏆 Món xịn nhất theo chỉ số", "", "Mua ở `!phukien` (mã nằm trong ngoặc)."),
                                ("✦ Bản ✦ mạnh nhất", "_p", f"Ghép {MERGE_N} món trùng bằng `!ghep <mã>`.")):
        cells = []
        for stat, (c, a) in best.items():
            x = PI.ACCESSORIES[c + suffix]
            cells.append(({a["slot"]: c + suffix}, x["name"], acc_desc(x), f"{SLOT_NAME[a['slot']]} • mã {c}"))
        pages.append((title, note, cells))
    sets = list(PI.SETS.items())
    for i in range(0, len(sets), 6):
        cells = [({s: st[s] for s in SLOT_NAME}, st["name"], "Đủ 3 món: " + acc_desc(st), "Mũ + Lưng + Hào quang") for _, st in sets[i:i + 6]]
        pages.append((f"🎽 Bộ trang bị {i // 6 + 1}/{-(-len(sets) // 6)}", "Mặc đủ 3 món cùng bộ trên một thú để nhận chỉ số bộ.", cells))
    return pages


def _nm(label):
    return label.split(" ", 1)[-1]   # bỏ emoji đầu tên vùng / thời tiết (ảnh không vẽ được emoji)


def pet_guide_pages():
    """→ [(tiêu đề, mô tả, ô ảnh | None)]; ô ảnh = (mã loài/mã trứng, tên, dòng 1, dòng 2) — cùng dạng với guide_pages()."""
    eggs = [(c, e) for c, e in PI.EGGS.items() if not e.get("ev")]
    egg_lines = "\n".join(f"🥚 **{e['name']}** {short(e['cost'])} • ấp {fmt_dur(e['secs'])} — " + " • ".join(f"{PI.RARITY[r][0]} {w}%" for r, w in e["odds"].items()) for _, e in eggs)
    shard_dests = {r: [_nm(DESTS[d][0]) for d, rr in SHARD_RARITY.items() if rr == r and d in DESTS] for r in SHARD_NEED}
    best_egg = {r: max(eggs + [(c, e) for c, e in PI.EGGS.items() if e.get("ev")], key=lambda x: x[1]["odds"].get(r, 0))[1]["name"] for r in "LM"}

    def where(c):
        s = SP[c]
        if s.get("lim"):
            return f"{_nm(DESTS[s['lim'][0]][0])} + {_nm(WEATHER[s['lim'][1]][0])}"
        return f"Sự kiện {EVENTS[s['ev']]['name']}" if s.get("ev") else "Trứng • mảnh • thú hoang"

    def cells(rs, pred=lambda s: True):
        return [(c, s["name"], f"{PI.RARITY[s['r']][0]} • vàng ×{PI.RARITY[s['r']][2]:g}", where(c)) for c, s in SP.items() if s["r"] in rs and pred(s)]

    ltd = cells("XZ", lambda s: s.get("lim"))
    pages = [("📖 Các cách kiếm thú xịn", (
        "🥚 **Trứng** — `!thucung` → mua trứng; trứng càng đắt càng dễ ra thú hiếm (trang 2).\n"
        f"🔮 **Mảnh linh hồn** — thám hiểm / `!santhu` rơi mảnh; đủ mảnh + phí là **triệu hồi chắc chắn** đúng loài (trang 6).\n"
        f"🐾 **Thú hoang** — mỗi chuyến thám hiểm thành công gặp {pct(WILD_PER_HOUR)}% × số giờ đi (tối đa 5%); loài hợp hệ của vùng đó.\n"
        f"✨ **Giới Hạn** — chỉ rơi **đúng vùng + đúng thời tiết** (xem `!thoitiet`): {pct(LIMITED_RATE['X'])}% mỗi chuyến (VIP {pct(LIMITED_RATE['Z'])}%), "
        f"mỗi loài tối đa {LIMITED_CAP['X']} con (VIP {LIMITED_CAP['Z']}) toàn server mỗi mùa (trang 4–5).\n"
        f"🎪 **Sự kiện** — Trứng Sự Kiện {EVENT_EGG_COST} Token, 15% ra thú riêng của sự kiện (trang 5).\n"
        f"🧬 **Lai tạo** — 2 thú cùng hạng Thường/Hiếm/Sử Thi có thể ra hạng cao hơn.\n"
        f"⭐ **Nâng sao** — `!nangsao`: hiến thú trùng loài, mỗi ★ +{STAR_LV} cấp tối đa.\n"
        f"🎒 **Túi** — chuồng đầy thì thú mới tự vào `!tui` (tối đa {BAG_SLOTS}), không mất con nào nữa."), None),
        ("🥚 Trứng nào ra gì?", egg_lines, [(c, e["name"], f"Giá {short(e['cost'])} • ấp {fmt_dur(e['secs'])}", "Tốt nhất: " + (lambda r: f"{PI.RARITY[r][0]} {e['odds'][r]}%")(max(e["odds"], key=PI.RARITY_ORDER.index)))
                                          for c, e in eggs]),
        ("👑 Thú Thần Thoại", f"Vàng nhiều nhất game. Trứng dễ ra nhất: **{best_egg['M']}** • Huyền Thoại: **{best_egg['L']}**.\nHoặc gom **{SHARD_NEED['M']} mảnh** (phí {short(SUMMON_FEE['M'])}) ở: " + ", ".join(shard_dests["M"]) + ".", cells("M"))]
    for i in range(0, len(ltd), 6):
        pages.append((f"✨ Giới Hạn {i // 6 + 1}/{-(-len(ltd) // 6)}", "Đi **đúng vùng** khi **đúng thời tiết** (`!thoitiet`) — không có trong trứng. Dùng La Bàn Cổ / Bùa May Mắn để đi nhanh, nhiều chuyến.", ltd[i:i + 6]))
    pages.append(("🎪 Thú sự kiện", f"Chỉ ra từ **Trứng Sự Kiện** ({EVENT_EGG_COST} Token) khi sự kiện đang chạy (`!skpet` xem lịch).", cells("X", lambda s: s.get("ev"))))
    pages.append(("🔮 Mảnh linh hồn", "Đủ mảnh + phí = **triệu hồi chắc chắn** (nút Triệu hồi ở màn chuồng). Mảnh rơi khi thám hiểm / `!santhu` ở vùng tương ứng.",
                  [(next(c for c, s in SP.items() if s["r"] == r), f"Hạng {PI.RARITY[r][0]}", f"Cần {n} mảnh • phí {short(SUMMON_FEE[r])}", "Rơi ở: " + ", ".join(shard_dests[r][:2])) for r, n in SHARD_NEED.items()]))
    return pages


class GuideView(OwnedView):
    """Hướng dẫn kiếm đồ xịn: ◀ ▶ hoặc menu nhảy trang."""
    def __init__(self, cog, user, pages=None, img=PI.gear_guide_image):
        super().__init__(cog, user)
        self.pages, self.img, self.page = pages or guide_pages(), img, 0
        self.build()

    def build(self):
        self.clear_items()
        sel = Select(placeholder="Nhảy tới trang...", row=0, options=[
            discord.SelectOption(label=t[:100], value=str(i), default=i == self.page) for i, (t, _, _) in enumerate(self.pages)])
        sel.callback = self.jump
        self.add_item(sel)
        for label, step, dis in (("◀ Trước", -1, self.page == 0), ("Sau ▶", 1, self.page == len(self.pages) - 1)):
            b = Button(label=label, style=discord.ButtonStyle.secondary, row=1, disabled=dis)
            b.callback = self.make_turn(step)
            self.add_item(b)

    async def render(self):
        title, text, cells = self.pages[self.page]
        e = discord.Embed(title=title, description=text, color=0xc77dff)
        e.set_footer(text=f"Trang {self.page + 1}/{len(self.pages)}")
        if cells and HAS_PIL:
            try:
                e.set_image(url="attachment://guide.png")
                return e, to_file(await asyncio.to_thread(self.img, title, f"Trang {self.page + 1}/{len(self.pages)}", cells), "guide.png")
            except Exception as ex:
                print(f"⚠️ Lỗi vẽ hướng dẫn đồ: {ex}")
        if cells:
            e.description += "\n\n" + "\n".join(f"**{n}** — {l1} • {l2}" for _, n, l1, l2 in cells)
        return e, None

    async def show(self, interaction):
        self.build()
        await interaction.response.defer()
        e, f = await self.render()
        await interaction.edit_original_response(embed=e, attachments=[f] if f else [], view=self)

    def make_turn(self, step):
        async def cb(interaction):
            self.page = max(0, min(len(self.pages) - 1, self.page + step))
            await self.show(interaction)
        return cb

    async def jump(self, interaction):
        self.page = int(interaction.data["values"][0])
        await self.show(interaction)


def _pet_options(pets, pid):
    return [discord.SelectOption(label=f"#{p['id']} {pet_title(p)} • Cấp {p['lv']}"[:100], value=str(p["id"]), default=p["id"] == pid)
            for p in pets[:25]]


class EquipView(OwnedView):
    """Chọn thú → 3 menu Mũ/Lưng/Hào quang: chọn là mặc/tháo ngay, bảng cập nhật tại chỗ."""
    def __init__(self, cog, user):
        super().__init__(cog, user)
        self.pid, self.note = None, ""
        self.build()

    def pet(self):
        return find_pet(self.cog.prof(self.user.id), self.pid)

    def build(self):
        self.clear_items()   # dựng lại vì kho đồ đổi sau mỗi lần mặc/tháo
        u = self.cog.prof(self.user.id)
        if u["pets"]:
            sel = Select(placeholder="Chọn thú để trang bị", options=_pet_options(u["pets"], self.pid), row=0)
            sel.callback = self.pick
            self.add_item(sel)
        p = self.pet()
        for row, slot in enumerate(SLOT_NAME, 1):
            if p is None:
                break
            worn = (p.get("acc") or {}).get(slot)
            # shortcut: Select tối đa 25 mục → hiện 24 món mạnh nhất (bản ✦ trước, rồi giá cao); sở hữu >24 món/slot thì cần phân trang
            mine = sorted(((c, a) for c, a in PI.ACCESSORIES.items() if a["slot"] == slot and u["pet_gear"].get(c, 0) > 0),
                          key=lambda t: ("from" in t[1], t[1]["price"]), reverse=True)[:24]
            opts = [discord.SelectOption(label="Tháo", value="-", emoji="❌")] + [
                discord.SelectOption(label=f"{a['name']} ×{u['pet_gear'][c]}"[:100], value=c, description=acc_tag(c, a)[:100])
                for c, a in mine]
            s = Select(placeholder=f"{SLOT_NAME[slot]}: {PI.ACCESSORIES[worn]['name'] if worn in PI.ACCESSORIES else 'trống'}",
                       options=opts, row=row)
            s.callback = self.make_pick(slot)
            self.add_item(s)
        b = Button(label="Mua phụ kiện", style=discord.ButtonStyle.secondary, emoji="🛍️", row=4)
        b.callback = self.shop
        self.add_item(b)

    def embed(self):
        p = self.pet()
        if p is None:
            body = ("Chọn thú ở menu bên dưới, rồi chọn món cho từng ô — chọn là mặc/tháo ngay."
                    if self.cog.prof(self.user.id)["pets"] else "Bạn chưa có thú — mua phụ kiện trước cũng được.")
        else:
            worn = p.get("acc") or {}
            body = (f"**{pet_title(p)}** • Cấp {p['lv']}\n"
                    + "\n".join(f"{SLOT_NAME[s]}: {PI.ACCESSORIES[worn[s]]['name'] if worn.get(s) in PI.ACCESSORIES else '—'}" for s in SLOT_NAME)
                    + "\n" + ("\n".join(bonus_lines(p)) or "Chưa có chỉ số cộng thêm."))
        return discord.Embed(title="👑 TRANG BỊ", color=0xc77dff, description=(self.note + "\n\n" if self.note else "") + body)

    async def refresh(self, interaction):
        self.build()
        await interaction.response.edit_message(embed=self.embed(), view=self)

    async def pick(self, interaction):
        self.pid, self.note = int(interaction.data["values"][0]), ""
        await self.refresh(interaction)

    def make_pick(self, slot):
        async def cb(interaction):
            v = interaction.data["values"][0]
            self.note = self.cog.do_unequip(self.user.id, self.pid, slot) if v == "-" else self.cog.do_equip(self.user.id, self.pid, v)
            await self.refresh(interaction)
        return cb

    async def shop(self, interaction):
        v = AccessoryShopView(self.cog, self.user)
        e, f = await v.render()
        await interaction.response.send_message(embed=e, view=v, ephemeral=True, **({"file": f} if f else {}))


class StarView(OwnedView):
    """Chọn thú → thấy rõ sẽ hiến thú số # nào → bấm Nâng sao để chốt."""
    def __init__(self, cog, user):
        super().__init__(cog, user)
        self.pid, self.note = None, ""
        self.build()

    def build(self):
        self.clear_items()
        u = self.cog.prof(self.user.id)
        pets = [p for p in u["pets"] if p.get("star", 1) < MAX_STAR]
        if pets:
            sel = Select(placeholder="Chọn thú muốn nâng sao", options=_pet_options(pets, self.pid), row=0)
            sel.callback = self.pick
            self.add_item(sel)
        p, need, fodder = star_plan(u, self.pid)
        b = Button(label="Nâng sao", style=discord.ButtonStyle.success, emoji="⭐", row=1,
                   disabled=p is None or need >= MAX_STAR or len(fodder) < need)
        b.callback = self.confirm
        self.add_item(b)

    def embed(self):
        p, need, fodder = star_plan(self.cog.prof(self.user.id), self.pid)
        if p is None:
            body = "Chọn thú ở menu bên dưới để xem cần hiến những thú nào."
        elif need >= MAX_STAR:
            body = f"**{pet_title(p)}** đã đạt ★{MAX_STAR} tối đa."
        elif len(fodder) < need:
            body = (f"**{pet_title(p)}** — ★{need} → ★{need + 1}: cần **{need}** thú trùng loài, bạn có **{len(fodder)}**.\n"
                    "Thú hiến phải cùng loài, không Shiny, không đang đi, không mặc đồ.")
        else:
            body = (f"**{pet_title(p)}** — ★{need} → ★{need + 1}: cần **{need}** thú trùng loài, bạn có **{len(fodder)}**.\n"
                    "Sẽ hiến: " + ", ".join(f"#{q['id']} (Cấp {q['lv']})" for q in fodder[:need]))
        return discord.Embed(title="⭐ NÂNG SAO", color=0xffc45a, description=(self.note + "\n\n" if self.note else "") + body
                             + f"\n\n+10% vàng thám hiểm & +{STAR_LV} cấp tối đa mỗi sao • tối đa ★5")

    async def refresh(self, interaction):
        self.build()
        await interaction.response.edit_message(embed=self.embed(), view=self)

    async def pick(self, interaction):
        self.pid, self.note = int(interaction.data["values"][0]), ""
        await self.refresh(interaction)

    async def confirm(self, interaction):
        self.note = self.cog.do_star(self.user.id, self.pid)
        await self.refresh(interaction)
        if self.note.startswith("⭐") and (p := find_pet(self.cog.prof(self.user.id), self.pid)) \
                and (gf := await reveal_file(p, f"LÊN ★{p['star']}", rare=True)):
            await interaction.followup.send(file=gf, ephemeral=True)


class SellModal(Modal, title="Đăng bán thú"):
    pid = TextInput(label="Số # của thú (xem ở màn chuồng)", max_length=6)
    price = TextInput(label="Giá bán (vd 500k, 5m, 1.5b)", max_length=14)

    def __init__(self, cog):
        super().__init__()
        self.cog = cog

    async def on_submit(self, interaction):
        v = parse_gold(self.price.value)
        if not self.pid.value.strip().isdigit() or v is None:
            return await interaction.response.send_message("❌ Số # hoặc giá không hợp lệ.", ephemeral=True)
        await interaction.response.send_message(self.cog.do_list(interaction.user.id, int(self.pid.value), v), ephemeral=True)


class MarketView(OwnedView):
    PER = 6   # thẻ mỗi trang ảnh (3 × 2)

    def __init__(self, cog, user):
        super().__init__(cog, user)
        self.lid, self.page = None, 0
        mine = str(user.id)
        self.rows = sorted(all_listings(cog.bot.db), key=lambda x: x[1]["price"])[:25]
        self.pages = max(1, -(-len(self.rows) // self.PER))
        self.prev.disabled, self.nxt.disabled = True, self.pages == 1
        if self.rows:
            sel = Select(placeholder="Chọn thú muốn mua", options=[
                discord.SelectOption(
                    label=f"{n}. {pet_title(L['pet'])} Cấp {L['pet']['lv']} • {short(L['price'])}"[:100], value=L["lid"],
                    description=f"{PI.RARITY[SP[L['pet']['sp']]['r']][0]} • người bán {cog.bot.db[sid].get('name', '?')}"[:100])
                for n, (sid, L) in enumerate(self.rows, 1) if sid != mine] or [discord.SelectOption(label="(chỉ có tin của bạn)", value="-")])
            sel.callback = self.pick
            self.add_item(sel)
        sellable = [p for p in cog.prof(user.id)["pets"] if cog.sell_now_price(p) and not is_away(p)][:25]
        if sellable:
            sel3 = Select(placeholder="Bán ngay cho tiệm (chọn là bán!)", row=3, options=[
                discord.SelectOption(label=f"#{p['id']} {pet_title(p)} Cấp {p['lv']} • {short(cog.sell_now_price(p))}"[:100], value=str(p["id"]))
                for p in sellable])
            sel3.callback = self.sell_now
            self.add_item(sel3)
        own = cog.prof(user.id)["pet_listings"]
        if own:
            sel2 = Select(placeholder="Gỡ thú đang rao bán của bạn", row=1, options=[
                discord.SelectOption(label=f"`{L['lid']}` {SP[L['pet']['sp']]['name']} • {short(L['price'])}"[:100], value=L["lid"])
                for L in own])
            sel2.callback = self.unlist
            self.add_item(sel2)

    def embed(self):
        e = discord.Embed(title="🏪 CHỢ THÚ", color=0xe9c44f)
        e.description = (f"Thuế bán **{MARKET_TAX:.0%}**. Rao tối đa {MAX_LISTINGS} thú, giá {short(PRICE_MIN)} – {short(PRICE_MAX)}.\n\n"
                         + ("\n".join(f"`{L['lid']}` **{pet_title(L['pet'])}** Cấp {L['pet']['lv']} "
                                      f"({PI.RARITY[SP[L['pet']['sp']]['r']][0]}) — **{short(L['price'])}**" for _, L in self.rows[:15])
                            or "Chưa có ai rao bán. Hãy là người đầu tiên!"))
        return e

    def cards(self):
        """Dữ liệu thẻ của trang hiện tại cho PI.market_image (số thứ tự khớp menu chọn mua)."""
        db, out = self.cog.bot.db, []
        for n, (sid, L) in enumerate(self.rows[self.page * self.PER:][:self.PER], self.page * self.PER + 1):
            p, c = L["pet"], combat_stats(L["pet"])
            out.append({"n": n, "code": p["sp"], "name": SP[p["sp"]]["name"], "lv": p["lv"], "look": look_of(p), "kind": KIND_NAME[SP[p["sp"]]["kind"]],
                        "price": L["price"], "lid": L["lid"], "seller": db[sid].get("name", "?"), "stats": (c["hp"], c["atk"], c["spd"]),
                        "lines": bonus_lines(p), "mine": sid == str(self.user.id)})
        return out

    async def render(self):
        """→ (embed, file | None); chưa có tin hoặc lỗi vẽ thì embed chữ."""
        if HAS_PIL and self.rows:
            try:
                f = to_file(await asyncio.to_thread(PI.market_image, self.cards(), self.page + 1, self.pages, len(self.rows)), "cho.png")
                e = discord.Embed(title="🏪 CHỢ THÚ", color=0xe9c44f, description=f"Thuế bán **{MARKET_TAX:.0%}**. Rao tối đa {MAX_LISTINGS} thú, giá {short(PRICE_MIN)} – {short(PRICE_MAX)}.\n"
                                  "Chọn thú ở menu theo **số thứ tự** trên ảnh rồi bấm **Mua**.")
                e.set_image(url="attachment://cho.png")
                return e, f
            except Exception as ex:
                print(f"⚠️ Lỗi vẽ Chợ Thú: {ex}")
        return self.embed(), None

    async def show(self, interaction):
        self.prev.disabled, self.nxt.disabled = self.page == 0, self.page >= self.pages - 1
        await interaction.response.defer()
        e, f = await self.render()
        await interaction.edit_original_response(embed=e, attachments=[f] if f else [], view=self)

    @discord.ui.button(label="Trước", style=discord.ButtonStyle.secondary, emoji="◀", row=4)
    async def prev(self, interaction, button):
        self.page = max(0, self.page - 1)
        await self.show(interaction)

    @discord.ui.button(label="Sau", style=discord.ButtonStyle.secondary, emoji="▶", row=4)
    async def nxt(self, interaction, button):
        self.page = min(self.pages - 1, self.page + 1)
        await self.show(interaction)

    async def pick(self, interaction):
        self.lid = interaction.data["values"][0]
        await interaction.response.send_message("Đã chọn — bấm **Mua** để chốt." if self.lid != "-" else "Chưa có tin của người khác.", ephemeral=True)

    async def sell_now(self, interaction):
        await interaction.response.send_message(self.cog.do_sell_now(self.user.id, int(interaction.data["values"][0])), ephemeral=True)

    async def unlist(self, interaction):
        await interaction.response.send_message(self.cog.do_unlist(self.user.id, interaction.data["values"][0]), ephemeral=True)

    @discord.ui.button(label="Mua", style=discord.ButtonStyle.success, emoji="🛒", row=2)
    async def buy(self, interaction, button):
        if not self.lid or self.lid == "-":
            return await interaction.response.send_message("Chọn thú trước đã.", ephemeral=True)
        await interaction.response.send_message(self.cog.do_buy(self.user.id, self.lid), ephemeral=True)
        self.lid = None

    @discord.ui.button(label="Đăng bán thú của tôi", style=discord.ButtonStyle.primary, emoji="🏷️", row=2)
    async def sell(self, interaction, button):
        await interaction.response.send_modal(SellModal(self.cog))


def battle_head(res):
    head = {"a": "🏆 **THẮNG**", "b": "💀 **THUA**", "draw": "🤝 **HOÀ**"}[res["win"]]
    return f"{head} (còn bạn {res['pct_a']:.0%} • địch {res['pct_b']:.0%})"


def battle_text(res):
    return battle_head(res) + "\n" + "\n".join(res["log"])


VERDICT = {"a": ("THẮNG", (70, 190, 110)), "b": ("THUA", (226, 84, 84)), "draw": ("HÒA", (140, 150, 170))}


def fight_image(fight):
    """fight = (đội mình, đội địch, kết quả, nhãn) từ PetCog.run_fight → ảnh PIL."""
    fs, foes, res, label = fight
    word, col = VERDICT[res["win"]]
    return PI.battle_image(label, "Kết quả trận đấu", fs, foes, "ĐỘI CỦA BẠN", "ĐỐI THỦ",
                           verdict=(word, col, f"Còn lại: bạn {res['pct_a']:.0%} • địch {res['pct_b']:.0%}"))


STAT_PER_IMG = 10   # số thú mỗi ảnh bảng chỉ số (Discord cho tối đa 10 ảnh/tin; ta gửi ≤5)
LIVE_STEPS, LIVE_DELAY = 8, 1.3   # shortcut: trận dài gộp lại tối đa LIVE_STEPS lần sửa tin nhắn (Discord giới hạn tốc độ sửa); muốn mượt hơn thì tăng bước, giảm delay
KIND_EMO = {"cat": "🐱", "dog": "🐶", "bird": "🐦", "bunny": "🐰", "turtle": "🐢", "dragon": "🐉"}


def hp_bar(h, m, col):
    k = 0 if h <= 0 else min(10, max(1, int(10 * h / m + 0.999)))
    return col * k + "⬛" * (10 - k)


def team_text(fs, hps, col):
    return "\n".join(f"{KIND_EMO[SP[f['sp']]['kind']]} **{f['name']}** Lv{f['lv']}{' ☠️' if h <= 0 else ''}\n{hp_bar(h, f['max'], col)} {short(max(0, int(h)))}/{short(int(f['max']))}"
                     for f, h in zip(fs, hps))


def live_embed(label, fs, foes, hps, lines, head):
    e = discord.Embed(title=f"⚔️ {label}", color=0xe5484d, description=f"**{head}**\n" + "\n".join(lines))
    e.add_field(name="🟦 Đội của bạn", value=team_text(fs, hps[0], "🟩"), inline=True)
    e.add_field(name="🟥 Đối thủ", value=team_text(foes, hps[1], "🟥"), inline=True)
    return e


async def live_pic(label, fs, foes, hps, lines, head, tag):
    """→ (embed, file | None): ảnh hai đội với máu hiện tại + các đòn vừa đánh; không Pillow/lỗi vẽ thì dùng thanh máu chữ."""
    e = live_embed(label, fs, foes, hps, lines, head)
    if HAS_PIL:
        try:
            img = await asyncio.to_thread(PI.battle_image, label, "Trận đấu", [dict(f, hp=h) for f, h in zip(fs, hps[0])], [dict(f, hp=h) for f, h in zip(foes, hps[1])],
                                          "ĐỘI CỦA BẠN", "ĐỐI THỦ", verdict=("ĐANG ĐÁNH", (140, 150, 170), head))
            e.clear_fields()
            e.set_image(url=f"attachment://tran{tag}.png")
            return e, to_file(img, f"tran{tag}.png")
        except Exception as ex:
            print(f"⚠️ Lỗi vẽ trận đấu trực tiếp: {ex}")
    return e, None


async def play_fight(ctx, note, fight):
    """Diễn trận như owo: một tin nhắn có ẢNH hai đội tự đổi từng vòng (máu tụt) + các đòn vừa đánh, cuối cùng là ảnh kết quả. Phần thưởng đã ghi xong từ trước."""
    if not fight:
        return await ctx.send(note)
    fs, foes, res, label = fight
    snap, rl = res["snap"], res["rl"]
    n = len(rl)
    steps = sorted({round(i * n / LIVE_STEPS) for i in range(1, LIVE_STEPS + 1)}) if n > LIVE_STEPS else list(range(1, n + 1))
    try:
        e, f = await live_pic(label, fs, foes, snap[0], ["Hai đội lao vào nhau!"], "Chuẩn bị...", 0)
        msg = await ctx.send(embed=e, **({"file": f} if f else {}))
        prev = 0
        for k in steps:
            await asyncio.sleep(LIVE_DELAY)
            e, f = await live_pic(label, fs, foes, snap[k], [x for r in rl[prev:k] for x in r][-6:], f"Vòng {k}/{n}", k)
            prev = k
            await msg.edit(embed=e, attachments=[f] if f else [])
        await asyncio.sleep(LIVE_DELAY)
        f = await fight_file(fight)
        await msg.edit(content=note, embed=None, attachments=[f] if f else [])
    except discord.HTTPException:   # tin nhắn bị xoá/lỗi mạng giữa chừng: vẫn báo kết quả
        await ctx.send(note)


async def fight_file(fight):
    """→ File ảnh trận đấu, hoặc None (không Pillow / lỗi vẽ → vẫn còn nhật ký chữ)."""
    if fight and HAS_PIL:
        try:
            return to_file(await asyncio.to_thread(fight_image, fight), "tran.png")
        except Exception as ex:
            print(f"⚠️ Lỗi vẽ trận đấu: {ex}")
    return None


async def ach_render(u, got=""):
    """→ (embed, file | None). Có ảnh thì chữ chỉ còn dòng thưởng; không thì danh sách chữ cũ."""
    if HAS_PIL:
        try:
            f = to_file(await asyncio.to_thread(PI.achievement_image, achievements(u)), "thanhtuu.png")
            e = discord.Embed(title="🏅 THÀNH TỰU THÚ CƯNG", color=0xffc45a, description=(got + "\n\n" if got else "") + "_Đạt mốc là tự nhận thưởng khi gõ `!thanhtuu`._")
            e.set_image(url="attachment://thanhtuu.png")
            return e, f
        except Exception as ex:
            print(f"⚠️ Lỗi vẽ thành tựu: {ex}")
    return ach_embed(u, got), None


def bar10(v, mx):
    k = 10 if mx <= 0 else max(0, min(10, int(10 * v / mx)))
    return "█" * k + "░" * (10 - k)


def ach_embed(u, got=""):
    rows = [f"{'✅' if a['claimed'] else '🎁' if a['done'] else '🔒'} **{a['name']}** — {a['have']}/{a['goal']} • {short(a['gold'])} Vàng" + (f" + {a['acc']} phụ kiện" if a["acc"] else "")
            for a in achievements(u)]
    return discord.Embed(title="🏅 THÀNH TỰU THÚ CƯNG", color=0xffc45a, description=(got + "\n\n" if got else "") + "\n".join(rows)
                         + "\n\n_Đạt mốc là tự nhận thưởng khi gõ `!thanhtuu`._")


class ArenaView(ImageView):
    """Đấu Pet: chọn đội 3 thú, đánh ải, boss ngày. Kết quả hiện ngay trên màn."""
    IMG = "dau.png"

    def __init__(self, cog, user):
        super().__init__(cog, user)
        self.fight = None   # trận vừa đánh (để vẽ kết quả); None = vẽ màn chuẩn bị
        self.build()

    def build(self):
        self.clear_items()
        u = self.cog.prof(self.user.id)
        pets, team = u["pets"][:25], set(u["pet_team"])
        if pets:
            sel = Select(placeholder="Chọn đội hình (1–3 thú)", min_values=1, max_values=min(TEAM_MAX, len(pets)), row=0, options=[
                discord.SelectOption(label=f"#{p['id']} {pet_title(p)} • Cấp {p['lv']}"[:100], value=str(p["id"]), default=p["id"] in team) for p in pets])
            sel.callback = self.pick
            self.add_item(sel)
        for label, emoji, cb in ((f"Đánh ải {u['pet_stage'] + 1}", "🏰", self.stage), ("Boss ngày", "👹", self.boss)):
            b = Button(label=label, emoji=emoji, style=discord.ButtonStyle.danger, row=1)
            b.callback = cb
            self.add_item(b)

    def embed(self, img=False):
        """img=True: ảnh đã có đội hình + máu + boss nên bỏ danh sách thú bằng chữ."""
        u = self.cog.prof(self.user.id)
        a, pets = arena(u), team_pets(u)
        team = "" if img else "\n".join(f"`#{p['id']}` {pet_title(p)} Cấp {p['lv']} — ❤️ {short((c := combat_stats(p))['hp'])} ⚔️ {short(c['atk'])} 💨 {c['spd']}" for p in pets) or "_Chưa có đội — chọn ở menu bên dưới._"
        n = u["pet_stage"] + 1
        boss = daily_boss(today())
        body = (f"**Đội hình** (lực chiến {short(team_power(u))})\n{team + chr(10) if team else ''}{syn_text(pets)}\n\n"
                f"🏰 Ải kế: **{n}**" + (f" (thú địch cấp {3 + 2 * n})" if n <= STAGE_MAX else " — đã vượt hết") + f" • lượt hôm nay {STAGE_DAILY - a['stage']}/{STAGE_DAILY}\n"
                f"👹 Boss ngày: **{boss['name'][2:]}** • {'đã đánh' if a['boss'] else 'chưa đánh'}\n"
                f"🏅 Thắng PvP: {u['pet_wins']} • hôm nay còn {PVP_DAILY - a['pvp']} trận có thưởng • `!thachdau @người`")
        return discord.Embed(title="⚔️ ĐẤU PET", color=0xe5484d, description=self.head() + body)

    def image(self):
        """Sau trận: kết quả hai đội • chưa đánh: đội mình đối đầu thú địch ải kế + boss ngày."""
        if self.fight:
            return fight_image(self.fight)
        u = self.cog.prof(self.user.id)
        n, boss = u["pet_stage"] + 1, daily_boss(today())
        return PI.battle_image(f"Ải {n}" if n <= STAGE_MAX else f"Đã vượt hết {STAGE_MAX} ải", f"Lực chiến {short(team_power(u))} • lượt ải hôm nay còn {STAGE_DAILY - arena(u)['stage']}",
                               team_fighters(u), stage_enemies(n) if n <= STAGE_MAX else [], "ĐỘI CỦA BẠN", "THÚ ĐỊCH ẢI KẾ",
                               boss={"sp": boss["sp"], "name": boss["name"], "lv": BOSS_LV, "done": bool(arena(u)["boss"])})

    async def pick(self, interaction):
        self.fight = None
        await self.refresh(interaction, self.cog.do_set_team(self.user.id, [int(v) for v in interaction.data["values"]]))

    async def stage(self, interaction):
        n = self.cog.prof(self.user.id)["pet_stage"] + 1
        note, self.fight = self.cog.run_fight(self.user.id, f"Ải {n}", self.cog.do_stage)
        await self.refresh(interaction, note)

    async def boss(self, interaction):
        note, self.fight = self.cog.run_fight(self.user.id, "Boss ngày", self.cog.do_boss_day)
        await self.refresh(interaction, note)


class EventView(OwnedView):
    """Sự Kiện: Token, Trứng Sự Kiện, mốc tích lũy, Boss cộng đồng."""
    def embed(self):
        u, ev = self.cog.prof(self.user.id), self.cog.ev()
        if not ev:
            return discord.Embed(title="🎪 SỰ KIỆN", color=0xff7a59, description=self.head() + "Hiện không có sự kiện nào đang diễn ra.")
        bal, earned = tokens(u, ev)
        mx, total = boss_max_hp(ev["code"]), boss_total(self.cog.bot.db, ev["season"])
        b, sp = boss_state(u, ev), SP[event_species(ev["code"])]["name"]
        done = set(u["pet_evt_claimed"])
        ms = " • ".join(("✅" if f"{ev['season']}:{k}" in done else "🎁" if earned >= k else "🔒") + f" {k}" for k in EVENT_MILESTONES)
        body = (f"{ev['icon']} **{ev['name']}**" + (f" — còn {ev['left']} ngày" if ev["left"] is not None else " — bật thủ công") + "\n"
                f"🎟️ **{bal} Token** (đã kiếm {earned} trong mùa) — rơi khi thám hiểm thành công và `!santhu`\n"
                f"🥚 Trứng Sự Kiện **{EVENT_EGG_COST} Token**: 15% ra **{sp}**, còn lại Sử Thi 45 • Huyền Thoại 30 • Thần Thoại 10\n"
                f"🎯 Mốc Token: {ms}\n\n"
                f"👹 **Boss {sp}** — {short(min(total, mx))}/{short(mx)}\n`{bar10(total, mx)}` • bạn gây {short(b['dmg'])} • lượt hôm nay {BOSS_TURNS - b['n']}/{BOSS_TURNS}"
                + (" • rương" + (" ✅ đã nhận" if b["claimed"] else " 🎁 mở được!" if b["dmg"] > 0 else "") if total >= mx else ""))
        return discord.Embed(title="🎪 SỰ KIỆN THÚ CƯNG", color=0xff7a59, description=self.head() + body)

    @discord.ui.button(label="Mua Trứng Sự Kiện", style=discord.ButtonStyle.success, emoji="🥚", row=0)
    async def egg(self, interaction, button):
        await self.refresh(interaction, self.cog.do_buy_event_egg(self.user.id))

    @discord.ui.button(label="Nhận mốc", style=discord.ButtonStyle.primary, emoji="🎁", row=0)
    async def miles(self, interaction, button):
        await self.refresh(interaction, self.cog.do_event_milestones(self.user.id))

    @discord.ui.button(label="Đánh Boss", style=discord.ButtonStyle.danger, emoji="⚔️", row=1)
    async def boss(self, interaction, button):
        await self.refresh(interaction, self.cog.do_boss_event(self.user.id))

    @discord.ui.button(label="Mở rương", style=discord.ButtonStyle.secondary, emoji="🧰", row=1)
    async def chest(self, interaction, button):
        await self.refresh(interaction, self.cog.do_boss_chest(self.user.id))


async def setup(bot):
    await bot.add_cog(PetCog(bot))
