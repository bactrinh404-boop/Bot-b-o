# ==========================================
# DỮ LIỆU GAME ĐẠI CHIẾN THẾ GIỚI I (6 CHỨC VỤ MA SÓI)
# ==========================================

WWI_NATIONS = {
    # --- PHE HIỆP ƯỚC (ENTENTE) ---
    "anh": {
        "name": "Đế quốc Anh",
        "flag": "🇬🇧",
        "team": "Entente",
        "quote": "“Hải quân Hoàng gia đã khóa chặt biển Bắc. Mặt trời không bao giờ lặn trên đế chế này!”",
        "skill_name": "🚜 Xe tăng Mark I",
        "skill_desc": "Nghiền nát dây thép gai (bỏ qua chiến hào), gây 24 sát thương HP và -10 Sĩ khí địch.",
        "skill_code": "TANK_MARK1"
    },
    "phap": {
        "name": "Cộng hòa Pháp",
        "flag": "🇫🇷",
        "team": "Entente",
        "quote": "“Ils ne passeront pas! Chúng không thể bước qua xác chúng ta tại pháo đài Verdun!”",
        "skill_name": "🏰 Pháo đài Verdun",
        "skill_desc": "Hồi phục +18 HP, +12 Sĩ khí cho phe Hiệp Ước và phản 12 sát thương.",
        "skill_code": "VERDUN_WALL"
    },
    "nga": {
        "name": "Đế quốc Nga",
        "flag": "🇷🇺",
        "team": "Entente",
        "quote": "“Cơn lốc phương Đông đã thức giấc. Hàng triệu binh sĩ đang tiến thẳng về Berlin!”",
        "skill_name": "🌊 Chiến dịch Brusilov",
        "skill_desc": "Biển người xung kích gây 34 sát thương HP, nhưng phe mình tự hao tổn 10 HP.",
        "skill_code": "BRUSILOV_RUSH"
    },
    "y": {
        "name": "Vương quốc Ý",
        "flag": "🇮🇹",
        "team": "Entente",
        "quote": "“Từ dãy núi Alps tuyết phủ, lưỡi lê nước Ý sẽ đâm thẳng vào sườn đế chế Áo-Hung!”",
        "skill_name": "🏔️ Đột kích Alpini",
        "skill_desc": "Gây 18 sát thương HP và cướp trạng thái Tiếp tế (x2) từ 1 kẻ địch.",
        "skill_code": "ALPINI_RAID"
    },
    "my": {
        "name": "Hoa Kỳ",
        "flag": "🇺🇸",
        "team": "Entente",
        "quote": "“Over There! Quân đoàn viễn chinh Mỹ đã đổ bộ châu Âu để kết thúc cuộc chiến này!”",
        "skill_name": "🚢 Viện trợ Đại Tây Dương",
        "skill_desc": "Hồi +15 Sĩ khí và cấp Tiếp tế (x2 sát thương lượt sau) cho TOÀN BỘ đồng đội!",
        "skill_code": "US_LEND_LEASE"
    },

    # --- PHE LIÊN MINH TRUNG TÂM (CENTRAL POWERS) ---
    "duc": {
        "name": "Đế quốc Đức",
        "flag": "🇩🇪",
        "team": "Central",
        "quote": "“Kế hoạch Schlieffen khởi động! Trước khi lá vàng rơi, quân Đức sẽ ăn tối tại Paris!”",
        "skill_name": "☣️ Bão thép & Khí độc",
        "skill_desc": "Gây 22 sát thương HP, trừ 18 Sĩ khí địch và giảm 50% đòn xung phong của địch lượt này.",
        "skill_code": "GAS_STORM"
    },
    "aohung": {
        "name": "Đế quốc Áo-Hung",
        "flag": "🇦🇹",
        "team": "Central",
        "quote": "“Tiếng súng tại Sarajevo phải được trả giá bằng máu và sắt!”",
        "skill_name": "💣 Siêu pháo Skoda 305mm",
        "skill_desc": "San phẳng toàn bộ chiến hào phòng thủ của địch lượt này + gây 20 sát thương HP.",
        "skill_code": "SKODA_SIEGE"
    },
    "ottoman": {
        "name": "Đế quốc Ottoman",
        "flag": "🇹🇷",
        "team": "Central",
        "quote": "“Eo biển Dardanelles là mồ chôn của mọi hạm đội dám xâm phạm!”",
        "skill_name": "🛡️ Tử thủ Gallipoli",
        "skill_desc": "Chặn đứng 100% sát thương từ địch lượt này, hồi +10 Sĩ khí và phản 14 sát thương HP.",
        "skill_code": "GALLIPOLI_HOLD"
    },
    "bulgaria": {
        "name": "Vương quốc Bulgaria",
        "flag": "🇧🇬",
        "team": "Central",
        "quote": "“Con hổ vùng Balkan đã gầm vang, cắt đứt mọi tuyến huyết mạch của phe Hiệp Ước!”",
        "skill_name": "🗡️ Phục kích Balkan",
        "skill_desc": "Gây 18 sát thương HP (tăng lên 34 sát thương nếu phe địch dùng Tiếp tế hoặc Tuyệt chiêu).",
        "skill_code": "BALKAN_AMBUSH"
    }
}

# 6 Chức vụ riêng biệt (Cơ chế Ma Sói)
ROLES_INFO = {
    "GIAN_DIEP": {
        "name": "🕵️ Gián Điệp Hai Mang",
        "short": "Gián Điệp",
        "skill_title": "💣 Đặt bom phá hoại kho đạn",
        "desc": "Bạn là nội gián! Ngoài mặt thuộc phe quốc gia hiện tại, nhưng thực chất phục vụ phe đối địch. Ban đêm hãy dùng Kỹ năng Chức vụ để cho nổ tung kho đạn của phe vỏ bọc (-14 HP, -12 Sĩ khí) và đánh lạc hướng mọi người vào Ban Ngày!"
    },
    "TINH_BAO": {
        "name": "🔍 Cục Trưởng Tình Báo",
        "short": "Tình Báo",
        "skill_title": "📁 Soi hồ sơ tình nghi",
        "desc": "Bạn là người giữ chìa khóa mật mã! Ban đêm dùng Kỹ năng Chức vụ để điều tra 1 người chơi bất kỳ, qua đó biết chính xác họ là người Trung Thành hay Gián Điệp Hai Mang."
    },
    "CONG_BINH": {
        "name": "🛡️ Tư Lệnh Công Binh",
        "short": "Công Binh",
        "skill_title": "🚧 Tuần tra & Bảo vệ",
        "desc": "Ban đêm chọn bảo vệ 1 Tư lệnh: giúp người đó miễn nhiễm bị Trưởng Quân Y hạ độc. Nếu bạn bảo vệ trúng Gián Điệp đang đi đặt bom, quả bom sẽ bị tháo gỡ hoàn toàn!"
    },
    "QUAN_Y": {
        "name": "🏥 Trưởng Quân Y",
        "short": "Quân Y",
        "skill_title": "💉 Thuốc Cứu Viện & ☠️ Độc Dược",
        "desc": "Bạn sở hữu 2 bình thuốc dùng 1 lần cả trận vào Ban Đêm: [Thuốc Cứu Viện] hồi ngay +25 HP & +15 Sĩ khí cho phe nhà; [Độc Dược] hạ gục và loại 1 kẻ tình nghi khỏi vòng chiến!"
    },
    "BAN_TIA": {
        "name": "🔫 Sĩ Quan Bắn Tỉa",
        "short": "Bắn Tỉa",
        "skill_title": "🎯 Phát súng cuối cùng (Bị động)",
        "desc": "Bạn mang theo 1 viên đạn bạc duy nhất. Nếu bị Hội nghị Ban Ngày bỏ phiếu tống giam, trước khi vào ngục bạn được quyền bắn hạ và kéo theo 1 người chơi khác!"
    },
    "THONG_CHE": {
        "name": "🎖️ Thống Chế Xung Kích",
        "short": "Thống Chế",
        "skill_title": "⚔️ Hỏa lực áp đảo (Bị động)",
        "desc": "Chỉ huy mũi nhọn chủ lực của quân đội! Mọi đòn Xung phong và Pháo kích của bạn được tăng thêm +50% sát thương lên phòng tuyến địch."
    }
}

WAR_CHAPTERS = [
    (1, 2, "📅 NĂM 1914 — CHIẾN TRANH VẬN ĐỘNG", "“Những chuyến tàu chở đầy binh sĩ rời sân ga trong tiếng reo hò. Cả hai phe đều tin rằng họ sẽ trở về nhà trước lễ Giáng Sinh...”"),
    (3, 5, "📅 NĂM 1915–1916 — ĐỊA NGỤC CHIẾN HÀO", "“Giấc mộng chiến thắng chớp nhoáng sụp đổ. Hàng ngàn km chiến hào được đào sâu, pháo binh gầm vang suốt ngày đêm tại Verdun và Somme.”"),
    (6, 8, "📅 NĂM 1917 — BÓNG MA GIÁN ĐIỆP & KHÍ ĐỘC", "“Những bức điện mật bị đánh cắp, kho đạn bỗng nhiên phát nổ từ bên trong. Không ai còn dám tin tưởng hoàn toàn vào người đứng cạnh mình!”"),
    (9, 99, "📅 NĂM 1918 — TỔNG PHẢN CÔNG CUỐI CÙNG", "“Nguồn lực của các đế chế đã cạn kiệt. Đây là canh bạc tất tay cuối cùng để định đoạt vận mệnh nhân loại!”")
]

BATTLE_EVENTS = [
    {"name": "☀️ Bầu trời quang đãng", "desc": "Tầm nhìn tốt, các đơn vị tác chiến bình thường.", "code": "CLEAR"},
    {"name": "🌧️ Bùn lầy Passchendaele", "desc": "Mưa lớn biến mặt trận thành đầm lầy: Xung phong giảm 5 sát thương HP.", "code": "MUD"},
    {"name": "💣 Mưa pháo kích màn đêm", "desc": "Đạn pháo rơi như mưa: Cả 2 phe mất 4 HP và 4 Sĩ khí đầu lượt.", "code": "ARTILLERY"},
    {"name": "✈️ Trinh sát không quân", "desc": "Máy bay chỉ điểm tọa độ: Pháo kích và Xung phong được cộng +5 sát thương!", "code": "AIR_SUPPORT"},
    {"name": "🌫️ Sương mù dày đặc", "desc": "Tầm nhìn bằng 0: Chiến hào chỉ phản lại 5 sát thương thay vì 12.", "code": "FOG"},
    {"name": "📯 Khúc quân hành vang vọng", "desc": "Tinh thần chiến đấu dâng cao: Cả 2 phe được hồi +6 Sĩ khí đầu lượt.", "code": "ANTHEM"},
    {"name": "❄️ Bão tuyết mùa đông", "desc": "Giá rét cắt da: Cả 2 phe mất 3 Sĩ khí đầu lượt và Xung phong giảm 3 sát thương HP.", "code": "SNOW"},
    {"name": "🪂 Thả dù tiếp tế", "desc": "Máy bay thả hàng cứu trợ: Cả 2 phe được hồi +5 HP đầu lượt.", "code": "SUPPLY_DROP"},
]

OPENING_STORIES = [
    (
        "📜 **THÁNG 6 NĂM 1914 — TIẾNG SÚNG TẠI SARAJEVO**\n"
        "*“Một phát súng vang lên bên bờ sông Miljacka đã châm ngòi cho thùng thuốc súng châu Âu. "
        "Các bức điện tối mật được gửi đi trong đêm, đẩy nhân loại vào cuộc đại chiến khốc liệt nhất lịch sử...”*"
    ),
    (
        "📜 **MÙA THU NĂM 1914 — ÁNH ĐÈN CHÂU ÂU VỤT TẮT**\n"
        "*“Những ngọn đèn khắp châu Âu đang tắt dần; chúng ta sẽ không bao giờ thấy chúng sáng lại trong suốt cuộc đời mình. "
        "Hai khối liên minh quân sự khổng lồ chính thức bước vào cuộc chiến tổng lực!”*"
    )
]

GAME_RULES_TEXT = (
    "**1. MỤC TIÊU CHIẾN THẮNG:**\n"
    "• Hai phe **Hiệp Ước 🔵** và **Liên Minh Trung Tâm 🔴** đối đầu nhau.\n"
    "• Phe nào đưa **Phòng tuyến (HP)** HOẶC **Sĩ khí (Morale)** của phe địch về `0` trước sẽ thắng!\n\n"
    "**2. HỆ THỐNG 6 CHỨC VỤ RIÊNG BIỆT (CHUẨN MA SÓI):**\n"
    "• Mỗi người chơi bốc ngẫu nhiên 1 chức vụ riêng:\n"
    "  - 🕵️ **Gián Điệp Hai Mang:** Nằm vùng trong phe địch, ban đêm đặt bom phá hoại phe vỏ bọc.\n"
    "  - 🔍 **Cục Trưởng Tình Báo:** Ban đêm soi hồ sơ 1 người để tìm ra Gián điệp.\n"
    "  - 🛡️ **Tư Lệnh Công Binh:** Ban đêm bảo vệ 1 người khỏi độc dược và ngăn chặn bom phá hoại.\n"
    "  - 🏥 **Trưởng Quân Y:** Có 1 bình Cứu Viện (+25 HP) và 1 bình Độc Dược ám sát ban đêm.\n"
    "  - 🔫 **Sĩ Quan Bắn Tỉa:** Nếu bị bỏ phiếu tống giam ban ngày, được bắn kéo theo 1 người!\n"
    "  - 🎖️ **Thống Chế Xung Kích:** Sát thương Xung phong & Pháo kích tăng **+50%**.\n\n"
    "**3. CHU KỲ ĐÊM & NGÀY:**\n"
    "• 🌙 **Ban Đêm:** Bấm nút chọn hành động chiến đấu hoặc dùng **🌟 Kỹ năng Chức vụ**.\n"
    "• ☀️ **Ban Ngày:** Xem bản đồ chiến tuyến, đọc manh mối phá hoại và **Bỏ phiếu tống giam** kẻ nghi là Gián điệp!"
)

LORE_INTRO_TEXT = (
    "**🌍 BỐI CẢNH LỊCH SỬ NĂM 1914:**\n"
    "Thế giới chia rẽ sâu sắc thành hai khối liên minh quân sự đối đầu:\n"
    "• 🔵 **Phe Hiệp Ước (Entente):** Anh, Pháp, Nga, Ý, Mỹ.\n"
    "• 🔴 **Phe Liên Minh Trung Tâm (Central Powers):** Đức, Áo-Hung, Ottoman, Bulgaria.\n\n"
    "**🕵️ CUỘC CHIẾN TRONG BÓNG TỐI:**\n"
    "Trong Bộ Tổng Tham Mưu mỗi phe đều có sự phân công chặt chẽ từ Quân Y, Công Binh, Tình Báo đến Bắn Tỉa. Tuy nhiên, một kẻ phản bội đã trà trộn vào hàng ngũ để kích nổ kho đạn từ bên trong!"
)

TECH_TREE = {
    "phaobinh": {
        "name": "💣 Pháo Binh Hạng Nặng",
        "desc": "Tăng +2 sát thương mỗi cấp khi dùng lệnh Pháo kích.",
        "base_cost": 300000,
        "max_lvl": 5
    },
    "thietgiap": {
        "name": "🚜 Sư Đoàn Thiết Giáp",
        "desc": "Tăng +2 sát thương mỗi cấp khi dùng lệnh Xung phong.",
        "base_cost": 300000,
        "max_lvl": 5
    },
    "quany": {
        "name": "🏥 Quân Y Chiến Trường",
        "desc": "Tăng +2 HP hồi phục mỗi cấp khi dùng lệnh Tiếp tế.",
        "base_cost": 250000,
        "max_lvl": 5
    },
    "haucan": {
        "name": "🎖️ Bộ Tham Mưu Tuyên Truyền",
        "desc": "Tăng +3 Sĩ khí hồi phục mỗi cấp khi dùng lệnh Tiếp tế.",
        "base_cost": 250000,
        "max_lvl": 5
    }
}

TITLES = [
    (0, "🪖 Tân Binh Chiến Hào"),
    (1, "🎖️ Hạ Sĩ Xung Kích"),
    (3, "⚔️ Trung Úy Mặt Trận"),
    (6, "🦅 Đại Úy Không Quân"),
    (10, "🛡️ Thiếu Tá Pháo Binh"),
    (15, "🌟 Đại Tá Tham Mưu"),
    (25, "👑 Thống Chế Đế Chế"),
    (40, "🌍 Huyền Thoại Đại Chiến"),
]

def get_chapter_info(turn):
    for start, end, title, quote in WAR_CHAPTERS:
        if start <= turn <= end:
            return title, quote
    return WAR_CHAPTERS[-1][2], WAR_CHAPTERS[-1][3]
