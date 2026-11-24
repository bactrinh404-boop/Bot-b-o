import discord
from discord.ext import commands
from discord.ui import View, Select, Button
import random
import asyncio
import sys
from collections import defaultdict

# Kết nối trực tiếp với hệ thống dữ liệu & ACTIVE_GAMES của file main
main_mod = sys.modules.get("__main__")
ACTIVE_GAMES = getattr(main_mod, "ACTIVE_GAMES", set())

def get_user_wallet(user_id: int, username: str) -> int:
    if main_mod and hasattr(main_mod, "get_user"):
        u = main_mod.get_user(user_id)
        u["name"] = username
        return u.get("money", 0)
    return 0

def update_player_stats(user_id: int, username: str, money_delta: int, won: bool = False) -> int:
    if main_mod and hasattr(main_mod, "get_user"):
        u = main_mod.get_user(user_id)
        u["name"] = username
        u["money"] = max(0, u.get("money", 0) + money_delta)
        if won:
            u["heist_wins"] = u.get("heist_wins", 0) + 1
        return u["money"]
    return 0

async def sync_database():
    if main_mod and hasattr(main_mod, "save_system"):
        await main_mod.save_system()

# ==========================================
# [1] 3 ĐỊA ĐIỂM PHI VỤ (MỤC TIÊU KHÁC NHAU)
# ==========================================
HEIST_LOCATIONS = {
    "BANK": {
        "name": "🏦 Ngân Hàng Trung Ương",
        "base_loot": 150000,
        "loot_mult": 1.0,
        "heat_start": 0,
        "desc": "Mục tiêu kinh điển với kho dự trữ vàng khổng lồ. Độ khó cân bằng."
    },
    "MUSEUM": {
        "name": "💎 Bảo Tàng Kim Cương Hoàng Gia",
        "base_loot": 220000,
        "loot_mult": 1.25,
        "heat_start": 1,
        "desc": "Cảm biến laser dày đặc! Thưởng +25% Vàng, khởi đầu với 1⭐ truy nã."
    },
    "CASINO": {
        "name": "🎰 Siêu Sòng Bạc Ngầm Las Vegas",
        "base_loot": 300000,
        "loot_mult": 1.5,
        "heat_start": 1,
        "desc": "Lính đánh thuê canh gác tận răng! Thưởng +50% Vàng, rủi ro cao."
    }
}

# ==========================================
# [2] 8 NHÂN VẬT CHUYÊN BIỆT + TUYỆT CHIÊU RIÊNG
# ==========================================
HEIST_ROLES = {
    "HACKER": {
        "name": "💻 Hacker Mũ Đen",
        "passive": "+35% tỷ lệ thành công ở các pha công nghệ, hack camera & khóa số.",
        "skill_name": "⚡ Tắt Nguồn Toàn Cục",
        "skill_desc": "Đảm bảo 100% thành công cho chặng hiện tại nếu chọn phương án Công nghệ!"
    },
    "BOMBER": {
        "name": "💣 Chuyên Gia Chất Nổ",
        "passive": "+35% tỷ lệ thành công ở các pha đặt mìn, khoan nhiệt & phá tường.",
        "skill_name": "⚡ Thuốc Nổ C4 Siêu Cấp",
        "skill_desc": "Kích nổ kho phụ, cướp ngay +180,000 Vàng vào quỹ đội!"
    },
    "GUNNER": {
        "name": "🔫 Tay Súng Chủ Lực",
        "passive": "+35% tỷ lệ thành công khi trấn áp bảo vệ & đọ súng với SWAT.",
        "skill_name": "⚡ Mưa Đạn Yểm Trợ",
        "skill_desc": "Bảo vệ toàn đội: Không ai bị cảnh sát bắt & giảm 70% sát thương HP lượt này!"
    },
    "DRIVER": {
        "name": "🚗 Quái Xế Tẩu Thoát",
        "passive": "+35% tỷ lệ thành công chặng tẩu thoát & tăng +15% tổng tiền cuối trận.",
        "skill_name": "⚡ Bẻ Lái Cắt Đuôi",
        "skill_desc": "Xóa bỏ ngay lập tức 2⭐ truy nã của cả băng!"
    },
    "THIEF": {
        "name": "🥷 Siêu Trộm Bóng Đêm",
        "passive": "+35% tỷ lệ thành công khi hành động lén lút, bẻ khóa cơ & né cảm biến.",
        "skill_name": "⚡ Bàn Tay Ma Thuật",
        "skill_desc": "Nhân đôi (x2) toàn bộ số Vàng kiếm được trong chặng này!"
    },
    "DISGUISE": {
        "name": "🎭 Bậc Thầy Ngụy Trang",
        "passive": "Giảm 1⭐ truy nã mỗi khi cả đội vượt chặng thành công.",
        "skill_name": "⚡ Giả Dạng Thanh Tra",
        "skill_desc": "Đánh lừa vòng vây: Ngăn chặn toàn bộ truy nã tăng thêm & chặn bắt giữ lượt này!"
    },
    "MEDIC": {
        "name": "🏥 Bác Sĩ Chiến Trường",
        "passive": "Tăng +25 HP tối đa cho cả băng cướp ngay khi vào trận.",
        "skill_name": "⚡ Cấp Cứu & Giải Cứu",
        "skill_desc": "Hồi ngay +40 HP cho băng và giải cứu 1 đồng đội vừa bị còng tay!"
    },
    "MASTERMIND": {
        "name": "🧠 Ông Trùm Mưu Lược",
        "passive": "Tăng +12% tỷ lệ thành công cho MỌI phương án của cả đội.",
        "skill_name": "⚡ Kế Hoạch Dự Phòng",
        "skill_desc": "Nếu chặng này thất bại, lập tức lật ngược thế cờ thành THÀNH CÔNG!"
    }
}

# ==========================================
# [3] TRANG BỊ CHIẾN THUẬT MANG THEO
# ==========================================
HEIST_GADGETS = {
    "NONE": {
        "name": "🎒 Balo Tiêu Chuẩn (Miễn phí)",
        "cost": 0,
        "desc": "Trang bị cơ bản, không tốn Vàng."
    },
    "VEST": {
        "name": "🦺 Áo Giáp Kevlar (25,000 Vàng)",
        "cost": 25000,
        "desc": "Giảm 50% sát thương HP cả băng phải chịu khi gặp sự cố."
    },
    "JAMMER": {
        "name": "📡 Máy Phá Sóng Radar (35,000 Vàng)",
        "cost": 35000,
        "desc": "Tự động chặn 1 lần tăng Sao Truy Nã đầu tiên trong trận."
    },
    "DUFFEL": {
        "name": "💰 Túi Chứa Vàng Cỡ Đại (45,000 Vàng)",
        "cost": 45000,
        "desc": "Tăng +25% phần tiền chia cá nhân của bạn nếu tẩu thoát thành công."
    }
}

# ==========================================
# [4] KỊCH BẢN 5 CHẶNG RẼ NHÁNH ĐA DẠNG
# ==========================================
HEIST_STAGES = [
    # CHẶNG 1: TIẾP CẬN & XÂM NHẬP
    [
        {
            "title": "CHẶNG 1: ĐỘT NHẬP CỔNG CHÍNH",
            "story": "Màn đêm buông xuống. Trước mặt cả băng là đội tuần tra vũ trang và hệ thống camera hồng ngoại quét 360 độ.",
            "options": [
                {"id": "A", "label": "Hack chiếm quyền điều khiển camera", "emoji": "💻", "roles": ["HACKER"], "base_rate": 62, "loot": 130000, "heat": 0, "hp_loss": 15, "ok": "Màn hình phòng bảo vệ hiển thị hình ảnh lặp giả, cả nhóm bước vào như chốn không người!", "fail": "Hệ thống phát hiện xâm nhập lạ, còi báo động hú vang khắp khu phố!"},
                {"id": "B", "label": "Đóng giả nhân viên bảo trì ca đêm", "emoji": "🎭", "roles": ["DISGUISE", "THIEF"], "base_rate": 60, "loot": 120000, "heat": 0, "hp_loss": 15, "ok": "Thẻ nhân viên giả qua mặt trót lọt trạm kiểm soát đầu tiên!", "fail": "Trưởng ca bảo vệ nhận ra khuôn mặt lạ và rút bộ đàm gọi chi viện!"},
                {"id": "C", "label": "Tập kích chớp nhoáng khống chế lính gác", "emoji": "🔫", "roles": ["GUNNER"], "base_rate": 68, "loot": 160000, "heat": 1, "hp_loss": 20, "ok": "Toàn bộ lính gác bị trói gọn trong phòng kỹ thuật trước khi kịp phản ứng!", "fail": "Đấu súng nổ ra ngay sảnh chính, kính vỡ tan tành!"}
            ]
        },
        {
            "title": "CHẶNG 1: ĐƯỜNG CỐNG NGẦM BÍ MẬT",
            "story": "Cả đội tiếp cận từ đường hầm ngầm bên dưới tòa nhà. Một bức tường bê tông cốt thép dày 50cm đang chặn đứng lối vào.",
            "options": [
                {"id": "A", "label": "Đặt mìn định hướng phá sập tường", "emoji": "💣", "roles": ["BOMBER"], "base_rate": 68, "loot": 160000, "heat": 1, "hp_loss": 20, "ok": "Tiếng nổ được triệt âm hoàn hảo, mở ra lối đi thẳng vào tầng hầm!", "fail": "Sức ép vụ nổ làm sập trần hầm khiến cả đội bị thương nhẹ và lộ vị trí!"},
                {"id": "B", "label": "Leo qua trục thang máy & ống thông gió", "emoji": "🥷", "roles": ["THIEF"], "base_rate": 64, "loot": 140000, "heat": 0, "hp_loss": 15, "ok": "Cả nhóm đu dây êm ái xuống hành lang tầng B2 không một tiếng động!", "fail": "Cảm biến trọng lực phát hiện chuyển động bất thường!"}
            ]
        }
    ],
    # CHẶNG 2: VƯỢT HỆ THỐNG AN NINH
    [
        {
            "title": "CHẶNG 2: HÀNH LANG LASER & CON TIN",
            "story": "Hàng trăm tia laser đỏ chằng chịt quét ngang hành lang dẫn vào kho chính. Phía góc phòng có 3 nhân viên trực đêm đang hoảng loạn.",
            "options": [
                {"id": "A", "label": "Nhào lộn né laser & vô hiệu hóa cầu dao", "emoji": "🥷", "roles": ["THIEF"], "base_rate": 60, "loot": 180000, "heat": 0, "hp_loss": 20, "ok": "Những bước di chuyển như bóng ma vượt qua ma trận laser và ngắt nguồn điện!", "fail": "Chạm vào tia hồng ngoại! Cửa sập thép hạ xuống và khí cay phun ra!"},
                {"id": "B", "label": "Viết mã độc làm mù cảm biến nhiệt", "emoji": "💻", "roles": ["HACKER"], "base_rate": 64, "loot": 170000, "heat": 0, "hp_loss": 15, "ok": "Toàn bộ lưới laser tắt phụt trong 45 giây đủ để cả băng đi qua!", "fail": "Mạch dự phòng tự kích hoạt báo động khẩn cấp tới đồn cảnh sát!"},
                {"id": "C", "label": "Trấn áp con tin & bắt quản lý dẫn đường", "emoji": "🔫", "roles": ["GUNNER", "DISGUISE"], "base_rate": 65, "loot": 200000, "heat": 1, "hp_loss": 20, "ok": "Quản lý run rẩy quẹt thẻ từ mở thông toàn bộ cửa an ninh!", "fail": "Một nhân viên lén bấm nút báo động dưới gầm bàn!"}
            ]
        }
    ],
    # CHẶNG 3: PHÁ KÉT SẮT TRUNG TÂM
    [
        {
            "title": "CHẶNG 3: CỬA HẦM KHO BÁU CHÍNH",
            "story": "Cánh cửa hợp kim Titan nặng 15 tấn hiện ra. Bên trong là núi vàng thỏi, kim cương và hàng chục vali tiền mặt!",
            "options": [
                {"id": "A", "label": "Dùng mũi khoan nhiệt & thuốc nổ phá bản lề", "emoji": "💣", "roles": ["BOMBER"], "base_rate": 64, "loot": 320000, "heat": 1, "hp_loss": 25, "ok": "Cánh cửa thép nóng chảy đổ rầm xuống! Kho báu khổng lồ đã nằm trong tầm tay!", "fail": "Hệ thống phun bọt chống cháy kích hoạt làm hỏng một phần tiền mặt!"},
                {"id": "B", "label": "Bẻ khóa cơ học kết hợp giải mã sinh trắc học", "emoji": "🥷", "roles": ["THIEF", "HACKER"], "base_rate": 58, "loot": 360000, "heat": 0, "hp_loss": 20, "ok": "Tiếng 'Cạch' vang lên êm ái — cửa hầm mở toang không một vết xước!", "fail": "Khóa chống trộm tự động phóng điện và khóa trái cửa trong 2 phút!"},
                {"id": "C", "label": "Dùng sóng siêu âm phá vỡ cấu trúc ổ khóa", "emoji": "🧠", "roles": ["MASTERMIND", "HACKER"], "base_rate": 60, "loot": 340000, "heat": 0, "hp_loss": 20, "ok": "Chốt khóa bên trong tự động bung ra theo tính toán hoàn hảo!", "fail": "Tần số sóng làm vỡ kính cảm biến áp suất trong hầm!"}
            ]
        }
    ],
    # CHẶNG 4: ĐỘT PHÁ VÒNG VÂY SWAT
    [
        {
            "title": "CHẶNG 4: ĐẶC NHIỆM SWAT ĐỔ BỘ!",
            "story": "Còi hụ vang trời! Hàng chục xe bọc thép bao vây tòa nhà. Đội đặc nhiệm SWAT đang thả dây từ nóc nhà xuống sảnh chính!",
            "options": [
                {"id": "A", "label": "Nã hỏa lực áp đảo mở đường máu ra bãi xe", "emoji": "🔫", "roles": ["GUNNER"], "base_rate": 62, "loot": 200000, "heat": 1, "hp_loss": 30, "ok": "Hỏa lực dữ dội ghìm đầu đội hình SWAT, cả băng ôm túi vàng lao ra cửa sau!", "fail": "Đạn bắn trả xối xả khiến cả băng thương vong nặng và rơi mất một túi vàng!"},
                {"id": "B", "label": "Kích nổ bom khói & giả dạng con tin chạy loạn", "emoji": "🎭", "roles": ["DISGUISE", "BOMBER"], "base_rate": 66, "loot": 180000, "heat": 0, "hp_loss": 20, "ok": "Trong làn khói mù mịt, cả nhóm trà trộn vào đám đông chạy thoát ngoạn mục!", "fail": "Chó nghiệp vụ đánh hơi ra mùi thuốc súng trên người cả đội!"},
                {"id": "C", "label": "Cứu chữa thương binh & rút qua đường hầm bí mật", "emoji": "🏥", "roles": ["MEDIC", "MASTERMIND"], "base_rate": 64, "loot": 170000, "heat": 0, "hp_loss": 15, "ok": "Cả đội giữ vững đội hình, băng bó vết thương và rút lui an toàn!", "fail": "Lối hầm bí mật bị sập một nửa khiến cả đội phải vất vả bò ra ngoài!"}
            ]
        }
    ],
    # CHẶNG 5: TẨU THOÁT CAO TỐC
    [
        {
            "title": "CHẶNG 5: RƯỢT ĐUỔI SINH TỬ TRÊN CAO TỐC",
            "story": "Cả băng đã chất đầy vàng lên xe! Phía sau là 8 xe tuần tra, trực thăng đèn pha và rào chắn đinh của cảnh sát!",
            "options": [
                {"id": "A", "label": "Drift cháy lốp xuyên qua khe hẹp rào chắn", "emoji": "🚗", "roles": ["DRIVER"], "base_rate": 68, "loot": 240000, "heat": 0, "hp_loss": 25, "ok": "Pha bẻ lái không tưởng hất văng 3 xe cảnh sát và cắt đuôi hoàn toàn trực thăng!", "fail": "Xe tông mạnh vào dải phân cách bốc khói nghi ngút!"},
                {"id": "B", "label": "Rải mìn khói & bắn nổ lốp xe truy đuổi", "emoji": "💣", "roles": ["BOMBER", "GUNNER"], "base_rate": 62, "loot": 220000, "heat": 1, "hp_loss": 25, "ok": "Mặt đường mù mịt khói lửa, đoàn xe cảnh sát đâm liên hoàn vào nhau!", "fail": "Xạ thủ trên trực thăng bắn trúng bình xăng phụ của xe!"},
                {"id": "C", "label": "Hack toàn bộ đèn giao thông & cầu nâng thành phố", "emoji": "💻", "roles": ["HACKER", "DRIVER"], "base_rate": 64, "loot": 230000, "heat": 0, "hp_loss": 20, "ok": "Cây cầu xoay bất ngờ nâng lên ngay sau đuôi xe, nhốt toàn bộ cảnh sát ở bờ bên kia!", "fail": "Hệ thống tự động khôi phục khiến xe suýt lao xuống sông!"}
            ]
        }
    ]
]

# ==========================================
# [5] GIAO DIỆN SẢNH CHỜ NÂNG CẤP (LOBBY)
# ==========================================
class LocationSelect(Select):
    def __init__(self, lobby):
        self.lobby = lobby
        options = [
            discord.SelectOption(label=info["name"], value=code, description=info["desc"][:80])
            for code, info in HEIST_LOCATIONS.items()
        ]
        super().__init__(placeholder="🗺️ [Chủ phòng] Chọn mục tiêu phi vụ...", min_values=1, max_values=1, options=options, row=0)

    async def callback(self, interaction: discord.Interaction):
        if interaction.user.id != self.lobby.host.id:
            return await interaction.response.send_message("⛔ Chỉ Trùm băng cướp mới được chọn địa điểm!", ephemeral=True)
        self.lobby.location_code = self.values[0]
        loc = HEIST_LOCATIONS[self.values[0]]
        await interaction.response.send_message(f"🗺️ Đã chốt mục tiêu: **{loc['name']}**!", ephemeral=True)
        await self.lobby.update_embed(interaction)

class HeistRoleSelect(Select):
    def __init__(self, lobby):
        self.lobby = lobby
        options = [
            discord.SelectOption(label=info["name"], value=code, description=info["passive"][:80])
            for code, info in HEIST_ROLES.items()
        ]
        super().__init__(placeholder="🎭 Chọn Nhân Vật của bạn (8 Chuyên môn)...", min_values=1, max_values=1, options=options, row=1)

    async def callback(self, interaction: discord.Interaction):
        uid = interaction.user.id
        if uid not in self.lobby.players:
            return await interaction.response.send_message("⚠️ Hãy bấm **🎭 Gia nhập băng** trước!", ephemeral=True)

        role_code = self.values[0]
        self.lobby.players[uid]["role"] = role_code
        r = HEIST_ROLES[role_code]
        await interaction.response.send_message(
            f"✅ Bạn đã chọn **{r['name']}**!\n"
            f"• **Bị động:** {r['passive']}\n"
            f"• **Tuyệt chiêu (1 lần/trận):** {r['skill_name']} — *{r['skill_desc']}*",
            ephemeral=True
        )
        await self.lobby.update_embed(interaction)

class GadgetSelect(Select):
    def __init__(self, lobby):
        self.lobby = lobby
        options = [
            discord.SelectOption(label=info["name"], value=code, description=info["desc"][:80])
            for code, info in HEIST_GADGETS.items()
        ]
        super().__init__(placeholder="🎒 Chọn Trang Bị mang theo...", min_values=1, max_values=1, options=options, row=2)

    async def callback(self, interaction: discord.Interaction):
        uid = interaction.user.id
        if uid not in self.lobby.players:
            return await interaction.response.send_message("⚠️ Hãy bấm **🎭 Gia nhập băng** trước!", ephemeral=True)

        g_code = self.values[0]
        g = HEIST_GADGETS[g_code]
        wallet = get_user_wallet(uid, interaction.user.name)
        if wallet < g["cost"]:
            return await interaction.response.send_message(f"❌ Bạn không đủ **{g['cost']:,} Vàng** (Hiện có: {wallet:,} Vàng)!", ephemeral=True)

        self.lobby.players[uid]["gadget"] = g_code
        await interaction.response.send_message(f"🎒 Đã trang bị **{g['name']}** (Sẽ trừ tiền khi bắt đầu trận)!", ephemeral=True)
        await self.lobby.update_embed(interaction)

class HeistLobbyView(View):
    def __init__(self, host, channel_id):
        super().__init__(timeout=240)
        self.host = host
        self.channel_id = channel_id
        self.location_code = "BANK"
        self.players = {}
        self.started = False
        self.ai_count = 0
        self.add_item(LocationSelect(self))
        self.add_item(HeistRoleSelect(self))
        self.add_item(GadgetSelect(self))

    async def update_embed(self, interaction):
        loc = HEIST_LOCATIONS[self.location_code]
        lines = []
        for pid, p in self.players.items():
            role_name = HEIST_ROLES[p["role"]]["name"]
            gadget_icon = HEIST_GADGETS[p["gadget"]]["name"].split(" ")[0]
            tag = f"🤖 **{p['name']}**" if p["is_ai"] else p["user"].mention
            lines.append(f"• {tag} — {role_name} | {gadget_icon}")

        embed = discord.Embed(
            title=f"🚨 SẢNH CHỜ PHI VỤ: {loc['name'].upper()}",
            description=(
                f"👑 **Trùm băng cướp:** {self.host.mention}\n"
                f"🗺️ **Mục tiêu:** **{loc['name']}** — *{loc['desc']}*\n"
                f"⚡ **Tính năng mới:** 8 Nhân vật có Tuyệt chiêu chủ động, Trang bị chiến thuật, Thanh Máu Băng Cướp & **Cú Twist Chia/Cướp** cuối trận!\n\n"
                f"👥 **Đội hình tham gia ({len(self.players)}/8):**\n"
                + ("\n".join(lines) if lines else "*Chưa có ai gia nhập... Hãy bấm **Gia nhập băng** bên dưới!*")
            ),
            color=0xe74c3c
        )
        embed.set_footer(text="Chọn Nhân vật & Trang bị ở các thanh menu trên trước khi Trùm băng bấm Bắt đầu!")
        try:
            await interaction.message.edit(embed=embed, view=self)
        except:
            pass

    @discord.ui.button(label="Gia nhập băng", style=discord.ButtonStyle.success, emoji="🎭", row=3)
    async def join_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        user = interaction.user
        if user.id in self.players:
            return await interaction.response.send_message("⚠️ Bạn đã có tên trong băng cướp rồi!", ephemeral=True)
        if len(self.players) >= 8:
            return await interaction.response.send_message("❌ Băng cướp đã đủ 8 người!", ephemeral=True)

        default_role = random.choice(list(HEIST_ROLES.keys()))
        self.players[user.id] = {
            "user": user,
            "name": user.name,
            "is_ai": False,
            "role": default_role,
            "gadget": "NONE",
            "busted": False,
            "skill_used": False,
            "betrayed": False
        }
        r = HEIST_ROLES[default_role]
        await interaction.response.send_message(
            f"🥷 Chào mừng **{user.name}**! Nhân vật mặc định: **{r['name']}**.\n"
            f"Bạn có thể đổi nhân vật hoặc mua trang bị ở menu phía trên!",
            ephemeral=True
        )
        await self.update_embed(interaction)

    @discord.ui.button(label="+ Đồng bọn AI", style=discord.ButtonStyle.secondary, emoji="🤖", row=3)
    async def add_ai_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.host.id:
            return await interaction.response.send_message("⛔ Chỉ Trùm băng cướp mới được gọi thêm AI!", ephemeral=True)
        if len(self.players) >= 8:
            return await interaction.response.send_message("❌ Đã đủ 8 người!", ephemeral=True)

        self.ai_count += 1
        ai_id = -self.ai_count
        role_code = list(HEIST_ROLES.keys())[(self.ai_count - 1) % len(HEIST_ROLES)]
        self.players[ai_id] = {
            "user": None,
            "name": f"Đặc vụ AI #{self.ai_count}",
            "is_ai": True,
            "role": role_code,
            "gadget": "NONE",
            "busted": False,
            "skill_used": False,
            "betrayed": False
        }
        await interaction.response.send_message(f"🤖 Đã thêm **Đặc vụ AI #{self.ai_count}** ({HEIST_ROLES[role_code]['name']})!", ephemeral=True)
        await self.update_embed(interaction)

    @discord.ui.button(label="Rút lui", style=discord.ButtonStyle.secondary, emoji="🚪", row=3)
    async def leave_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        uid = interaction.user.id
        if uid not in self.players:
            return await interaction.response.send_message("Bạn chưa tham gia phi vụ này.", ephemeral=True)
        del self.players[uid]
        await interaction.response.send_message("🚪 Bạn đã rút khỏi băng cướp.", ephemeral=True)
        await self.update_embed(interaction)

    @discord.ui.button(label="Bảng Nhân Vật", style=discord.ButtonStyle.primary, emoji="📖", row=3)
    async def roles_info_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        lines = [f"**{v['name']}**\n└ *Bị động:* {v['passive']}\n└ *{v['skill_name']}:* {v['skill_desc']}" for v in HEIST_ROLES.values()]
        embed = discord.Embed(title="🎭 DANH SÁCH 8 NHÂN VẬT & TUYỆT CHIÊU", description="\n\n".join(lines), color=0x9b59b6)
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @discord.ui.button(label="Bắt đầu Phi Vụ!", style=discord.ButtonStyle.danger, emoji="🔥", row=3)
    async def start_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.host.id:
            return await interaction.response.send_message("⛔ Chỉ Trùm băng cướp mới được phát lệnh hành động!", ephemeral=True)
        if len(self.players) < 1:
            return await interaction.response.send_message("⚠️ Cần ít nhất **1 người** bấm **Gia nhập băng**!", ephemeral=True)

        # Trừ tiền trang bị của người chơi thật
        for pid, p in self.players.items():
            if not p["is_ai"]:
                cost = HEIST_GADGETS[p["gadget"]]["cost"]
                if cost > 0:
                    wallet = get_user_wallet(pid, p["name"])
                    if wallet >= cost:
                        update_player_stats(pid, p["name"], -cost, won=False)
                    else:
                        p["gadget"] = "NONE"

        self.started = True
        self.stop()
        loc = HEIST_LOCATIONS[self.location_code]
        await interaction.response.edit_message(content=f"🚨 **ĐEO MẶT NẠ VÀO! XE ĐÃ ÁP SÁT {loc['name'].upper()}...**", embed=None, view=None)
        await run_bank_heist(interaction.channel, self.players, self.location_code)

    async def on_timeout(self):
        if not self.started:
            ACTIVE_GAMES.discard(self.channel_id)

# ==========================================
# [6] NÚT BỎ PHIẾU & TUYỆT CHIÊU TRONG CHẶNG
# ==========================================
class StageVoteButton(Button):
    def __init__(self, opt, players, votes, all_voted_event):
        self.opt = opt
        self.players = players
        self.votes = votes
        self.all_voted_event = all_voted_event
        super().__init__(
            label=f"{opt['id']}. {opt['label'][:45]}",
            style=discord.ButtonStyle.primary,
            emoji=opt["emoji"],
            row=0
        )

    async def callback(self, interaction: discord.Interaction):
        uid = interaction.user.id
        if uid not in self.players:
            return await interaction.response.send_message("❌ Bạn không thuộc băng cướp này!", ephemeral=True)
        if self.players[uid]["busted"]:
            return await interaction.response.send_message("⛓️ Bạn đã bị cảnh sát còng tay rồi (hãy chờ Bác Sĩ giải cứu)!", ephemeral=True)

        self.votes[uid] = self.opt["id"]
        await interaction.response.send_message(f"🗳️ Bạn đã chọn phương án **{self.opt['id']}. {self.opt['label']}**!", ephemeral=True)

        alive_humans = [pid for pid, p in self.players.items() if not p["is_ai"] and not p["busted"]]
        if all(pid in self.votes for pid in alive_humans):
            self.all_voted_event.set()

class StageActionView(View):
    def __init__(self, options, players, votes, all_voted_event, state):
        super().__init__(timeout=22)
        self.players = players
        self.state = state
        for opt in options:
            self.add_item(StageVoteButton(opt, players, votes, all_voted_event))

    @discord.ui.button(label="Kích hoạt Tuyệt Chiêu Riêng", style=discord.ButtonStyle.success, emoji="🌟", row=1)
    async def active_skill_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        uid = interaction.user.id
        if uid not in self.players:
            return await interaction.response.send_message("❌ Bạn không tham gia phi vụ này!", ephemeral=True)
        p = self.players[uid]
        if p["busted"]:
            return await interaction.response.send_message("⛓️ Bạn đang bị còng tay, không thể dùng tuyệt chiêu!", ephemeral=True)
        if p["skill_used"]:
            return await interaction.response.send_message("⏳ Bạn đã dùng hết tuyệt chiêu duy nhất của mình trong phi vụ này rồi!", ephemeral=True)

        p["skill_used"] = True
        role = p["role"]
        r_info = HEIST_ROLES[role]
        self.state["active_skills"].add(role)

        extra_msg = ""
        if role == "BOMBER":
            self.state["loot"] += 180000
            extra_msg = "Thu ngay **+180,000 Vàng** từ kho phụ!"
        elif role == "DRIVER":
            self.state["heat"] = max(0, self.state["heat"] - 2)
            extra_msg = f"Cắt đuôi cảnh sát, giảm 2⭐ truy nã (Còn **{self.state['heat']}/5⭐**)!"
        elif role == "MEDIC":
            self.state["hp"] = min(self.state["max_hp"], self.state["hp"] + 40)
            busted_mates = [m for m in self.players.values() if m["busted"]]
            if busted_mates:
                rescued = busted_mates[0]
                rescued["busted"] = False
                extra_msg = f"Hồi **+40 HP** cho cả băng và **giải cứu thành công {rescued['name']}** khỏi còng tay!"
            else:
                extra_msg = f"Hồi **+40 HP** cho cả băng (HP hiện tại: **{self.state['hp']}**)!"
        else:
            extra_msg = r_info["skill_desc"]

        await interaction.response.send_message(f"⚡ Đã kích hoạt **{r_info['skill_name']}**!", ephemeral=True)
        await interaction.channel.send(f"🌟 **TUYỆT CHIÊU KÍCH HOẠT!** **{p['name']}** ({r_info['name']}) tung **{r_info['skill_name']}**: *{extra_msg}*")

    @discord.ui.button(label="Hồ sơ của tôi", style=discord.ButtonStyle.secondary, emoji="🪪", row=1)
    async def my_info_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        uid = interaction.user.id
        if uid not in self.players:
            return await interaction.response.send_message("❌ Bạn không thuộc băng cướp này!", ephemeral=True)
        p = self.players[uid]
        r = HEIST_ROLES[p["role"]]
        g = HEIST_GADGETS[p["gadget"]]
        status_sk = "Đã dùng ❌" if p["skill_used"] else "Sẵn sàng ✅"
        await interaction.response.send_message(
            f"🪪 **Nhân vật:** {r['name']}\n"
            f"🎒 **Trang bị:** {g['name']}\n"
            f"🌟 **Tuyệt chiêu ({status_sk}):** {r['skill_name']} — *{r['skill_desc']}*",
            ephemeral=True
        )

# ==========================================
# [7] CÚ TWIST CUỐI TRẬN: CHIA ĐỀU HAY PHẢN BỘI?
# ==========================================
class BetrayalTwistView(View):
    def __init__(self, human_survivors, choices, all_done_event):
        super().__init__(timeout=18)
        self.human_survivors = human_survivors
        self.choices = choices
        self.all_done_event = all_done_event

    async def record(self, interaction: discord.Interaction, decision: str):
        uid = interaction.user.id
        if uid not in self.human_survivors:
            return await interaction.response.send_message("❌ Bạn không có mặt trên xe tẩu thoát!", ephemeral=True)

        self.choices[uid] = decision
        label = "🤝 Chia Đều Chiến Lợi Phẩm" if decision == "SHARE" else "🐍 Ôm Tiền Phản Bội Đồng Đội"
        await interaction.response.send_message(f"🤫 Bạn đã bí mật chọn: **{label}**!", ephemeral=True)

        if all(pid in self.choices for pid in self.human_survivors):
            self.all_done_event.set()

    @discord.ui.button(label="Chia Đều (+20% Thưởng Đồng Đội)", style=discord.ButtonStyle.success, emoji="🤝")
    async def share_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.record(interaction, "SHARE")

    @discord.ui.button(label="Ôm Tiền Bỏ Trốn (Cướp +40% Quỹ)", style=discord.ButtonStyle.danger, emoji="🐍")
    async def steal_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.record(interaction, "STEAL")

# ==========================================
# [8] VÒNG LẶP XỬ LÝ PHI VỤ CHÍNH
# ==========================================
async def run_bank_heist(channel, players, location_code):
    try:
        loc = HEIST_LOCATIONS[location_code]
        has_medic = any(p["role"] == "MEDIC" for p in players.values())
        max_hp = 125 if has_medic else 100

        state = {
            "loot": loc["base_loot"],
            "heat": loc["heat_start"],
            "max_heat": 5,
            "hp": max_hp,
            "max_hp": max_hp,
            "jammer_charges": sum(1 for p in players.values() if p["gadget"] == "JAMMER"),
            "vest_count": sum(1 for p in players.values() if p["gadget"] == "VEST"),
            "active_skills": set()
        }

        for stage_pool in HEIST_STAGES:
            alive_players = [p for p in players.values() if not p["busted"]]
            if not alive_players or state["heat"] >= state["max_heat"] or state["hp"] <= 0:
                break

            state["active_skills"].clear()
            stage = random.choice(stage_pool)
            votes = {}
            all_voted = asyncio.Event()

            stars = "⭐" * state["heat"] + "☆" * (state["max_heat"] - state["heat"])
            hp_bar = f"❤️ `{state['hp']}/{state['max_hp']} HP`"

            crew_status = []
            for p in players.values():
                r_name = HEIST_ROLES[p["role"]]["name"]
                if p["busted"]:
                    crew_status.append(f"⛓️ ~~{p['name']}~~ *(Bị còng tay)*")
                else:
                    sk = "🌟" if not p["skill_used"] else "▫️"
                    crew_status.append(f"{sk} **{p['name']}** — {r_name}")

            opt_desc = "\n".join([
                f"**{o['emoji']} Phương án {o['id']}: {o['label']}**\n└ Chuyên môn phù hợp: *{', '.join([HEIST_ROLES[r]['name'] for r in o['roles']])}* (+35%)"
                for o in stage["options"]
            ])

            embed = discord.Embed(
                title=f"🚨 {stage['title']} (22 GIÂY BỎ PHIẾU)",
                description=(
                    f"*{stage['story']}*\n\n"
                    f"💰 **Quỹ chiến lợi phẩm:** `{state['loot']:,} Vàng`  |  {hp_bar}\n"
                    f"🚔 **Mức độ truy nã:** {stars} (`{state['heat']}/{state['max_heat']}`)\n\n"
                    f"**📋 Lựa chọn hành động:**\n{opt_desc}\n\n"
                    f"**👥 Đội hình hiện tại (🌟 = Còn tuyệt chiêu):**\n" + "\n".join(crew_status)
                ),
                color=0xf39c12
            )
            embed.set_footer(text="Bấm chọn phương án hành động hoặc kích hoạt [🌟 Tuyệt Chiêu Riêng] bất cứ lúc nào!")

            view = StageActionView(stage["options"], players, votes, all_voted, state)
            msg = await channel.send(embed=embed, view=view)

            try:
                await asyncio.wait_for(all_voted.wait(), timeout=22.0)
            except asyncio.TimeoutError:
                pass

            try:
                await msg.edit(view=None)
            except:
                pass

            # AI tự bỏ phiếu thông minh theo chuyên môn
            for pid, p in players.items():
                if not p["busted"] and p["is_ai"]:
                    matching = [o["id"] for o in stage["options"] if p["role"] in o["roles"]]
                    votes[pid] = matching[0] if matching else random.choice([o["id"] for o in stage["options"]])

            tally = defaultdict(int)
            for v in votes.values():
                tally[v] += 1

            if tally:
                max_v = max(tally.values())
                top_ids = [oid for oid, cnt in tally.items() if cnt == max_v]
                chosen_id = random.choice(top_ids)
            else:
                chosen_id = random.choice([o["id"] for o in stage["options"]])

            chosen_opt = next(o for o in stage["options"] if o["id"] == chosen_id)
            alive_now = [p for p in players.values() if not p["busted"]]

            # Tính tỷ lệ thành công
            has_spec = any(p["role"] in chosen_opt["roles"] for p in alive_now)
            has_mastermind = any(p["role"] == "MASTERMIND" for p in alive_now)
            success_rate = chosen_opt["base_rate"] + (35 if has_spec else 0) + (12 if has_mastermind else 0)
            success_rate = min(96, success_rate)

            # Kiểm tra tuyệt chiêu Hacker (Tự động thắng nếu chọn phương án có HACKER)
            if "HACKER" in state["active_skills"] and "HACKER" in chosen_opt["roles"]:
                success_rate = 100

            roll = random.randint(1, 100)
            is_success = (roll <= success_rate)

            # Kiểm tra tuyệt chiêu Ông Trùm (Lật ngược thất bại -> thành công)
            twist_note = ""
            if not is_success and "MASTERMIND" in state["active_skills"]:
                is_success = True
                twist_note = "\n🧠 **KẾ HOẠCH DỰ PHÒNG:** Ông Trùm Mưu Lược đã tính trước tình huống này và lật ngược thế cờ!"

            if is_success:
                gained = int((chosen_opt["loot"] + random.randint(15000, 60000)) * loc["loot_mult"])
                if "THIEF" in state["active_skills"]:
                    gained *= 2
                    twist_note += "\n🥷 **BÀN TAY MA THUẬT:** Siêu Trộm nhân đôi (x2) tiền thưởng chặng này!"

                state["loot"] += gained

                # Tính sao truy nã
                heat_gain = chosen_opt["heat"]
                if "DISGUISE" in state["active_skills"]:
                    heat_gain = 0
                elif heat_gain > 0 and state["jammer_charges"] > 0:
                    state["jammer_charges"] -= 1
                    heat_gain = 0
                    twist_note += "\n📡 **MÁY PHÁ SÓNG:** Đã chặn đứng tín hiệu báo động của cảnh sát!"

                state["heat"] = min(state["max_heat"], state["heat"] + heat_gain)

                # Bị động của Bậc Thầy Ngụy Trang: giảm 1 sao khi thành công
                if any(p["role"] == "DISGUISE" for p in alive_now) and state["heat"] > 0 and random.random() < 0.6:
                    state["heat"] -= 1
                    twist_note += "\n🎭 **NGỤY TRANG ĐÁNH LẠC HƯỚNG:** Cảnh sát mất dấu, giảm 1⭐ truy nã!"

                res_embed = discord.Embed(
                    title=f"✅ THÀNH CÔNG! (Tỷ lệ: {success_rate}%) — Phương Án {chosen_opt['id']}",
                    description=(
                        f"👉 **Hành động:** {chosen_opt['emoji']} **{chosen_opt['label']}**\n"
                        f"🎬 **Diễn biến:** {chosen_opt['ok']}{twist_note}\n\n"
                        f"💵 **Thu thêm:** `+{gained:,} Vàng` (Tổng quỹ: **{state['loot']:,} Vàng**)\n"
                        f"❤️ **Máu băng:** `{state['hp']}/{state['max_hp']} HP`  |  🚔 **Truy nã:** {'⭐' * state['heat'] + '☆' * (state['max_heat'] - state['heat'])}"
                    ),
                    color=0x2ecc71
                )
                await channel.send(embed=res_embed)
            else:
                # THẤT BẠI
                hp_dmg = chosen_opt["hp_loss"]
                if state["vest_count"] > 0:
                    hp_dmg = int(hp_dmg * 0.5)
                    twist_note += "\n🦺 **ÁO GIÁP KEVLAR:** Giảm 50% sát thương cho cả băng!"
                if "GUNNER" in state["active_skills"]:
                    hp_dmg = int(hp_dmg * 0.3)
                    twist_note += "\n🔫 **MƯA ĐẠN YỂM TRỢ:** Tay Súng Chủ Lực che chắn cho toàn đội!"

                state["hp"] = max(0, state["hp"] - hp_dmg)

                heat_add = 2
                if "DISGUISE" in state["active_skills"]:
                    heat_add = 0
                elif state["jammer_charges"] > 0:
                    state["jammer_charges"] -= 1
                    heat_add = 1
                    twist_note += "\n📡 **MÁY PHÁ SÓNG:** Giảm bớt mức độ báo động!"

                state["heat"] = min(state["max_heat"], state["heat"] + heat_add)
                lost_loot = min(state["loot"] // 4, 90000)
                state["loot"] = max(0, state["loot"] - lost_loot)

                # Xác suất 1 người bị còng tay (trừ khi có Gunner hoặc Disguise bật chiêu)
                protected_from_bust = ("GUNNER" in state["active_skills"]) or ("DISGUISE" in state["active_skills"])
                if alive_now and not protected_from_bust and random.random() < 0.5:
                    unlucky = random.choice(alive_now)
                    unlucky["busted"] = True
                    twist_note += f"\n⛓️ **BIẾN CỐ:** **{unlucky['name']}** bị cảnh sát bao vây và còng tay tại chỗ!"

                res_embed = discord.Embed(
                    title=f"💥 SỰ CỐ NGHIÊM TRỌNG! (Tỷ lệ: {success_rate}%) — Phương Án {chosen_opt['id']}",
                    description=(
                        f"👉 **Hành động:** {chosen_opt['emoji']} **{chosen_opt['label']}**\n"
                        f"🎬 **Diễn biến:** {chosen_opt['fail']}{twist_note}\n\n"
                        f"💔 **Thiệt hại:** `-{hp_dmg} HP` & rơi mất `-{lost_loot:,} Vàng`!\n"
                        f"❤️ **Máu băng:** `{state['hp']}/{state['max_hp']} HP`  |  🚔 **Truy nã:** {'⭐' * state['heat'] + '☆' * (state['max_heat'] - state['heat'])}"
                    ),
                    color=0xe74c3c
                )
                await channel.send(embed=res_embed)

            await asyncio.sleep(4)

        # ==========================================
        # [9] TỔNG KẾT & CÚ TWIST CHIA HAY CƯỚP
        # ==========================================
        survivors = [p for p in players.values() if not p["busted"]]
        busted_list = [p for p in players.values() if p["busted"]]

        if survivors and state["heat"] < state["max_heat"] and state["hp"] > 0:
            # Thưởng bị động của Quái Xế nếu còn sống
            if any(p["role"] == "DRIVER" for p in survivors):
                state["loot"] = int(state["loot"] * 1.15)

            human_survivors = {pid: p for pid, p in players.items() if not p["is_ai"] and not p["busted"]}
            twist_summary = ""
            stealers = []

            # Nếu có từ 2 người chơi thật trở lên sống sót -> Mở màn đấu tâm lý Chia hay Cướp!
            if len(human_survivors) >= 2:
                choices = {}
                all_done = asyncio.Event()
                twist_view = BetrayalTwistView(human_survivors, choices, all_done)
                twist_embed = discord.Embed(
                    title="🐍 GIỜ PHÚT QUYẾT ĐỊNH TRÊN XE TẨU THOÁT (18 GIÂY)",
                    description=(
                        f"Xe đã thoát khỏi vòng vây cảnh sát với **`{state['loot']:,} Vàng`**!\n"
                        f"Các thành viên sống sót hãy bí mật chọn:\n"
                        f"• **🤝 Chia Đều:** Nếu tất cả cùng chia, quỹ thưởng tăng thêm **+20%**!\n"
                        f"• **🐍 Ôm Tiền Bỏ Trốn:** Nếu chỉ mình bạn phản bội, bạn cướp thêm **+40%** quỹ của cả nhóm. Nhưng nếu có từ **2 kẻ phản bội trở lên**, cả đám đánh nhau làm rơi mất **50% số vàng**!"
                    ),
                    color=0x9b59b6
                )
                t_msg = await channel.send(embed=twist_embed, view=twist_view)
                try:
                    await asyncio.wait_for(all_done.wait(), timeout=18.0)
                except asyncio.TimeoutError:
                    pass
                try:
                    await t_msg.edit(view=None)
                except:
                    pass

                stealers = [pid for pid in human_survivors if choices.get(pid) == "STEAL"]
                if len(stealers) == 0:
                    state["loot"] = int(state["loot"] * 1.20)
                    twist_summary = "🤝 **TÌNH ANH EM BỀN CHẶT!** Tất cả đều chọn Chia Đều — Quỹ thưởng được cộng thêm **+20%**!\n\n"
                elif len(stealers) == 1:
                    thief_p = human_survivors[stealers[0]]
                    stolen_cut = int(state["loot"] * 0.40)
                    state["loot"] -= stolen_cut
                    thief_p["stolen_bonus"] = stolen_cut
                    twist_summary = f"🐍 **CÚ LỪA NGOẠN MỤC!** **{thief_p['name']}** đã rút súng khống chế đồng bọn và ôm riêng **`{stolen_cut:,} Vàng`** trước khi chia!\n\n"
                else:
                    lost_fight = int(state["loot"] * 0.50)
                    state["loot"] -= lost_fight
                    names = ", ".join([human_survivors[pid]["name"] for pid in stealers])
                    twist_summary = f"💥 **HỖN CHIẾN TRÊN XE!** **{names}** cùng lúc phản bội khiến cửa xe bung mở, rơi mất **`{lost_fight:,} Vàng`** xuống đường!\n\n"

            base_share = state["loot"] // len(survivors)
            lines = []
            for p in survivors:
                if p["is_ai"]:
                    lines.append(f"🤖 **{p['name']}** ({HEIST_ROLES[p['role']]['name']}): `{base_share:,} Vàng`")
                else:
                    uid = p["user"].id
                    personal = base_share + p.get("stolen_bonus", 0)
                    if p["gadget"] == "DUFFEL":
                        personal = int(personal * 1.25)
                    new_bal = update_player_stats(uid, p["user"].name, personal, won=True)
                    tag_extra = " 🐍" if uid in stealers else (" 💰[Túi Đại]" if p["gadget"] == "DUFFEL" else "")
                    lines.append(f"🏆 **{p['user'].name}**{tag_extra} ({HEIST_ROLES[p['role']]['name']}): **+{personal:,} Vàng** *(Ví: {new_bal:,})*")

            for p in busted_list:
                lines.append(f"⛓️ ~~{p['name']}~~: Đang ngồi khám (0 Vàng)")

            await sync_database()

            end_embed = discord.Embed(
                title=f"🏆 PHI VỤ {loc['name'].upper()} THÀNH CÔNG RỰC RỠ!",
                description=(
                    f"{twist_summary}"
                    f"**🎁 BẢNG CHIA CHIẾN LỢI PHẨM:**\n" + "\n".join(lines)
                ),
                color=0xf1c40f
            )
            await channel.send(embed=end_embed)
        else:
            for p in players.values():
                if not p["is_ai"]:
                    update_player_stats(p["user"].id, p["user"].name, 15000, won=False)
            await sync_database()

            if state["hp"] <= 0:
                reason = "Toàn bộ thành viên băng cướp đã gục ngã vì thương tích quá nặng!"
            elif state["heat"] >= state["max_heat"]:
                reason = "Mức độ truy nã đạt 5/5 ⭐, trực thăng và xe bọc thép khóa chặt mọi ngả đường!"
            else:
                reason = "Tất cả thành viên băng cướp đều đã bị còng tay!"

            end_embed = discord.Embed(
                title="🚔 PHI VỤ THẤT BẠI — TOÀN BỘ BĂNG CƯỚP SA LƯỚI!",
                description=(
                    f"{reason}\n"
                    f"Toàn bộ số vàng bị tịch thu hoàn trả.\n\n"
                    f"*(Mỗi người chơi nhận được `15,000 Vàng` tiền bảo lãnh tại ngoại)*"
                ),
                color=0x95a5a6
            )
            await channel.send(embed=end_embed)

    finally:
        ACTIVE_GAMES.discard(channel.id)

# ==========================================
# [10] LỆNH GỌI GAME TRONG DISCORD
# ==========================================
class BankHeistCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.command(aliases=["heist", "cuop", "bangcuop"])
    async def cuopnganhang(self, ctx):
        if ctx.channel.id in ACTIVE_GAMES:
            return await ctx.send("⚠️ Kênh này đang có một trò chơi khác diễn ra, hãy chờ kết thúc nhé!")

        ACTIVE_GAMES.add(ctx.channel.id)
        lobby = HeistLobbyView(ctx.author, ctx.channel.id)
        loc = HEIST_LOCATIONS["BANK"]
        embed = discord.Embed(
            title=f"🚨 SẢNH CHỜ PHI VỤ: {loc['name'].upper()}",
            description=(
                f"👑 **Trùm băng cướp:** {ctx.author.mention}\n"
                f"🗺️ **Mục tiêu:** **{loc['name']}** — *{loc['desc']}*\n"
                f"⚡ **Tính năng mới:** 8 Nhân vật có Tuyệt chiêu chủ động, Trang bị chiến thuật, Thanh Máu Băng Cướp & **Cú Twist Chia/Cướp** cuối trận!\n\n"
                f"👥 **Đội hình tham gia (0/8):**\n*Bấm nút **Gia nhập băng** bên dưới để đeo mặt nạ!*"
            ),
            color=0xe74c3c
        )
        embed.set_footer(text="Chọn Mục tiêu, Nhân vật & Trang bị ở các thanh menu trên trước khi bắt đầu!")
        await ctx.send(embed=embed, view=lobby)

async def setup(bot):
    await bot.add_cog(BankHeistCog(bot))
