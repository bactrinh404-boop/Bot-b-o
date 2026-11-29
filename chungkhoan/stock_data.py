"""
stock_data.py — Dữ liệu & thông số cân bằng cho game Chứng Khoán Hư Cấu.
Muốn chỉnh độ khó/nhịp game chỉ cần sửa các hằng số ở đầu file này.
"""

# ==========================================
# THÔNG SỐ VÁN CHƠI
# ==========================================
START_CASH = 10_000        # vốn ban đầu (xu trong game, KHÔNG phải Vàng của bot)
ROUNDS = 10                # số vòng
ROUND_SECONDS = 90         # thời gian giao dịch mỗi vòng
LOBBY_SECONDS = 60         # thời gian sảnh chờ
MAX_PLAYERS = 12           # tối đa người + bot AI
MAX_AI = 3
IDLE_ROUNDS = 3            # 3 vòng liên tiếp không ai đặt lệnh/bấm xong -> tự huỷ ván
ROOM_KEEP_SECONDS = 120    # giữ phòng riêng thêm bao lâu sau khi kết thúc

FEE = 0.01                 # phí giao dịch 1% mỗi lệnh khớp
CAP = 0.40                 # tối đa 40% tài sản dồn vào 1 mã
SHORT_FROM = 3             # bán khống mở từ vòng này
BORROW_FEE = 0.01          # phí vay cổ phiếu khi đang bán khống (mỗi vòng, trên giá trị vị thế)

LAMBDA = 0.30              # hệ số tác động giao dịch lên giá
IMPACT_CAP = 0.18          # tác động giao dịch tối đa ±18%/vòng
LIQ_BASE = 2400            # thanh khoản cơ sở (xu) cho mỗi người chơi mỗi mã (nhân thêm hệ số riêng của mã)
REVERT = 0.22              # tốc độ giá bị kéo về "giá trị thật" mỗi vòng (bong bóng sẽ xì)
MAX_MOVE = 0.40            # giá không đổi quá ±40%/vòng

NEWS_REAL_RATE = 0.70      # 70% tin thật
NEWS_MAG = (0.07, 0.16)    # độ lớn tin công khai (đã nhân thêm hệ số theo độ biến động của mã)
SECRET_MAG = (0.09, 0.19)  # độ lớn mật báo
SHARK_KNOWS = 0.30         # xác suất bot Cá Mập biết tin thật/giả mỗi vòng (đã đo bằng mô phỏng)
EVENT_CHANCE = 0.35        # xác suất có sự kiện toàn thị trường (từ vòng 2)

# Chống cày Vàng: chơi ít người thật thì thưởng giảm; quá số ván/ngày thì chỉ còn thưởng tham gia
REWARD_SCALE = {1: 0.4, 2: 0.7}   # số người thật -> hệ số thưởng (>=3 người: 1.0)
DAILY_FULL_GAMES = 3              # số ván/ngày (giờ VN) được nhận thưởng đầy đủ
DAILY_OVER_RATE = 0.2             # các ván sau đó: nhận 20% thưởng

# Thưởng Vàng cho người thật (theo hạng chung cuộc, tính cả bot AI)
REWARD_RANK = {1: 300_000, 2: 180_000, 3: 100_000}
REWARD_PROFIT = 50_000     # các hạng còn lại nhưng có lãi
REWARD_PARTICIPATE = 20_000
REWARD_BEAT_ALL_AI = 60_000  # thưởng thêm nếu hạng cao hơn TẤT CẢ bot AI (khi có bot)

# ==========================================
# 6 CỔ PHIẾU HƯ CẤU
# ==========================================
STOCKS = {
    "PHO": dict(name="Phở Vàng Holdings", sector="Tiêu dùng", start=120.0, vol=0.025, div=0.008, liq=1.3,
                color=(230, 126, 34), blurb="Quán phở quốc dân. Ổn định, trả cổ tức đều."),
    "MEO": dict(name="Meo Meo Pet Care", sector="Tiêu dùng", start=85.0, vol=0.045, div=0.003, liq=0.9,
                color=(241, 196, 15), blurb="Đồ ăn & cát cho mèo. Cổ phiếu của hội sen."),
    "NET": dict(name="NetViet Telecom", sector="Công nghệ", start=150.0, vol=0.050, div=0.0, liq=1.2,
                color=(52, 152, 219), blurb="Nhà mạng lớn. Không cổ tức, nhạy với lãi suất."),
    "BEO": dict(name="Béo Entertainment", sector="Công nghệ", start=60.0, vol=0.085, div=0.0, liq=0.6,
                color=(155, 89, 182), blurb="Giải trí & meme. Biến động cực mạnh, dễ bị thổi giá."),
    "XNG": dict(name="Xăng Dầu Rồng Việt", sector="Năng lượng", start=95.0, vol=0.050, div=0.012, liq=1.0,
                color=(231, 76, 60), blurb="Dầu khí. Cổ tức cao, ăn theo giá dầu."),
    "BNK": dict(name="Ngân hàng Trà Đá", sector="Tài chính", start=110.0, vol=0.035, div=0.006, liq=1.1,
                color=(46, 204, 113), blurb="Ngân hàng của bác bán trà đá. Hưởng lợi khi lãi suất tăng."),
}
SYMS = list(STOCKS)

# ==========================================
# TIN TỨC (mỗi mã có tin tốt/xấu)
# ==========================================
NEWS = {
    "PHO": {
        "up": ["PHO mở thêm 50 chi nhánh trên toàn quốc",
               "PHO ra mắt phở bò Wagyu, khách xếp hàng dài ra tận vỉa hè",
               "PHO ký hợp đồng cung cấp nước dùng cho chuỗi siêu thị lớn"],
        "down": ["PHO bị tố dùng nước dùng pha bột ngọt quá tay",
                 "Giá thịt bò tăng vọt, biên lợi nhuận PHO co hẹp",
                 "PHO đóng cửa 12 chi nhánh làm ăn thua lỗ"],
    },
    "MEO": {
        "up": ["MEO ra mắt pate cá hồi 'cực phẩm', mèo mê mẩn bỏ cả ngủ",
               "Cơn sốt nuôi mèo lan khắp mạng xã hội, MEO cháy hàng",
               "MEO ký hợp đồng xuất khẩu sang Nhật Bản"],
        "down": ["Lô cát vệ sinh MEO bị thu hồi vì mùi lạ",
                 "Đối thủ tung đồ ăn cho mèo giá rẻ bằng nửa MEO",
                 "CEO MEO bị bắt gặp đang nuôi... chó"],
    },
    "NET": {
        "up": ["NET phủ sóng 5G toàn thành phố sớm hơn dự kiến",
               "NET ký thoả thuận cáp quang biển với đối tác quốc tế",
               "Lượng thuê bao NET tăng kỷ lục sau chiến dịch 'Lướt web thả ga'"],
        "down": ["NET sập mạng 6 tiếng, khách hàng đòi bồi thường",
                 "NET bị phạt vì quảng cáo tốc độ mạng không đúng thực tế",
                 "Đối thủ giảm cước 50%, NET chịu áp lực cạnh tranh"],
    },
    "BEO": {
        "up": ["Phim mới của BEO đạt một triệu lượt xem trong 1 ngày",
               "Bot Béo trở thành hiện tượng mạng, BEO tăng tốc lên sàn quốc tế",
               "BEO bán bản quyền gameshow sang 20 quốc gia"],
        "down": ["Nghệ sĩ hàng đầu của BEO bị 'bóc phốt' trên mạng",
                 "Bom tấn của BEO lỗ nặng ở phòng vé",
                 "BEO bị tố đạo nhái kịch bản show truyền hình"],
    },
    "XNG": {
        "up": ["XNG phát hiện mỏ dầu mới ngoài khơi Vũng Tàu",
               "XNG trúng thầu cung ứng nhiên liệu quốc gia",
               "XNG ký hợp đồng bán dầu dài hạn giá cao"],
        "down": ["Sự cố tràn dầu tại giàn khoan của XNG",
                 "XNG bị truy thu thuế 800 tỷ đồng",
                 "Nhà máy lọc dầu XNG phải ngừng hoạt động để sửa chữa"],
    },
    "BNK": {
        "up": ["BNK báo lợi nhuận quý cao kỷ lục",
               "BNK ra mắt app ngân hàng 'quẹt là xong', 1 triệu người tải trong 2 ngày",
               "BNK được cấp phép mở rộng sang thị trường Lào"],
        "down": ["BNK lộ nợ xấu tăng đột biến trong báo cáo nội bộ",
                 "App BNK lỗi, khách hàng 'mất' tiền suốt 5 phút",
                 "BNK bị thanh tra kiểm tra hoạt động cho vay"],
    },
}

# Mật báo (tin nội bộ chưa công bố — luôn là thật)
SECRET_UP = ["{s} sắp trúng một hợp đồng khổng lồ, chưa ai biết",
             "{s} sắp báo lãi vượt xa kỳ vọng của giới phân tích",
             "Một quỹ ngoại đang bí mật gom {s} để chuẩn bị thâu tóm"]
SECRET_DOWN = ["{s} sắp công bố khoản lỗ nặng đang bị giấu kín",
               "Ban lãnh đạo {s} đang âm thầm xả cổ phiếu cá nhân",
               "Thanh tra sắp ập vào kiểm tra {s}"]

# ==========================================
# SỰ KIỆN TOÀN THỊ TRƯỜNG
# effects: hiệu ứng theo ngành, "*" = các ngành còn lại
# liq: nhân thanh khoản (0.5 = lệnh gây biến động gấp đôi) | vol: nhân độ nhiễu | fee: nhân phí
# ==========================================
MARKET_EVENTS = [
    dict(name="🏦 Ngân hàng Nhà nước TĂNG lãi suất", desc="Công nghệ bị bán tháo, ngân hàng hưởng lợi.",
         effects={"Công nghệ": -0.06, "Tài chính": 0.04, "*": -0.01}),
    dict(name="🏦 Ngân hàng Nhà nước GIẢM lãi suất", desc="Tiền rẻ đổ vào công nghệ, ngân hàng giảm lợi nhuận.",
         effects={"Công nghệ": 0.05, "Tài chính": -0.03, "*": 0.02}),
    dict(name="🛢️ Giá dầu thế giới tăng vọt", desc="Năng lượng bứt phá, tiêu dùng chịu chi phí cao.",
         effects={"Năng lượng": 0.09, "Tiêu dùng": -0.03, "Công nghệ": -0.01, "*": 0.0}),
    dict(name="🛢️ Giá dầu lao dốc", desc="Năng lượng sụt mạnh, tiêu dùng nhẹ gánh.",
         effects={"Năng lượng": -0.09, "Tiêu dùng": 0.03, "*": 0.0}),
    dict(name="🛍️ Mùa mua sắm cuối năm", desc="Người tiêu dùng xả tiền, nhóm tiêu dùng bùng nổ.",
         effects={"Tiêu dùng": 0.07, "*": 0.01}),
    dict(name="💥 Bong bóng công nghệ xì hơi", desc="Dòng tiền tháo chạy khỏi nhóm công nghệ.",
         effects={"Công nghệ": -0.10, "*": 0.0}),
    dict(name="📉 Lo ngại suy thoái kinh tế", desc="Cả thị trường đỏ lửa, tài chính chịu nặng nhất.",
         effects={"Tài chính": -0.08, "*": -0.05}),
    dict(name="🎁 Chính phủ tung gói kích cầu", desc="Tiền đổ vào mọi ngành.",
         effects={"*": 0.04}),
    dict(name="😱 Thị trường hoảng loạn", desc="Thanh khoản cạn: mọi lệnh mua bán gây biến động GẤP ĐÔI, giá nhiễu mạnh hơn.",
         effects={"*": 0.0}, liq=0.5, vol=1.6),
    dict(name="🧾 Thuế giao dịch tạm thời", desc="Phí giao dịch tăng gấp đôi trong vòng này.",
         effects={"*": 0.0}, fee=2.0),
]


def event_effect(event, sector):
    if not event:
        return 0.0
    eff = event.get("effects", {})
    return eff.get(sector, eff.get("*", 0.0))
