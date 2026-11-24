import discord
from discord.ext import commands
from discord.ui import View, Select, Button
import random
import asyncio
import sys
from collections import defaultdict

# Kết nối trực tiếp với dữ liệu & hàm lưu của file main
main_mod = sys.modules.get("__main__")
ACTIVE_GAMES = getattr(main_mod, "ACTIVE_GAMES", set())

def update_player_money(user_id: int, username: str, amount: int) -> int:
    if main_mod and hasattr(main_mod, "get_user"):
        u = main_mod.get_user(user_id)
        u["name"] = username
        u["money"] = max(0, u.get("money", 0) + amount)
        return u["money"]
    return 0

async def sync_database():
    if main_mod and hasattr(main_mod, "save_system"):
        await main_mod.save_system()

# ==========================================
# [1] DỮ LIỆU VAI TRÒ & KỊCH BẢN CƯỚP NGÂN HÀNG
# ==========================================
HEIST_ROLES = {
    "HACKER": {
        "name": "💻 Hacker Mũ Đen",
        "desc": "Tăng +35% tỷ lệ thành công khi chọn phương án công nghệ, phá khóa điện tử, tắt camera."
    },
    "BOMBER": {
        "name": "💣 Chuyên Gia Chất Nổ",
        "desc": "Tăng +35% tỷ lệ thành công khi dùng mìn phá tường, khoan nhiệt, mở đường máu."
    },
    "GUNNER": {
        "name": "🔫 Tay Súng Chủ Lực",
        "desc": "Tăng +35% tỷ lệ thành công khi trấn áp bảo vệ, đấu súng với đặc nhiệm SWAT."
    },
    "DRIVER": {
        "name": "🚗 Quái Xế Tẩu Thoát",
        "desc": "Tăng +35% tỷ lệ thành công ở chặng truy đuổi cuối cùng và giảm 1 mức báo động."
    }
}

# Các chặng tình huống ngẫu nhiên (Mỗi trận sẽ bốc 4 chặng nối tiếp nhau)
HEIST_STAGES = [
    # CHẶNG 1: ĐỘT NHẬP
    [
        {
            "title": "CHẶNG 1: ĐỘT NHẬP SẢNH CHÍNH",
            "story": "Cả băng đã áp sát **Ngân Hàng Trung Ương** lúc nửa đêm. Trước mặt là 2 bảo vệ gác cổng và hệ thống camera hồng ngoại quét liên tục.",
            "options": [
                {"id": "A", "label": "Hack tắt toàn bộ camera", "emoji": "💻", "role": "HACKER", "base_rate": 65, "loot": 120000, "heat": 0, "ok": "Camera tắt ngấm trong 30 giây, cả đội lẻn vào sảnh không một tiếng động!", "fail": "Tường lửa phản công! Chuông báo động hú inh ỏi!"},
                {"id": "B", "label": "Đánh thuốc mê lính gác", "emoji": "🥷", "role": "DRIVER", "base_rate": 60, "loot": 100000, "heat": 1, "ok": "Hai tên bảo vệ gục xuống êm ru, thu được thẻ từ thang máy!", "fail": "Một tên bảo vệ kịp bấm nút báo động khẩn cấp dưới bàn!"},
                {"id": "C", "label": "Xông thẳng vào khống chế", "emoji": "🔫", "role": "GUNNER", "base_rate": 70, "loot": 150000, "heat": 2, "ok": "Tiếng súng thị uy khiến toàn bộ nhân viên nằm rạp xuống sàn!", "fail": "Bảo vệ nổ súng chống trả quyết liệt khiến đội hình rối loạn!"}
            ]
        },
        {
            "title": "CHẶNG 1: ĐƯỜNG HẦM CỐNG NGẦM",
            "story": "Cả nhóm tiếp cận ngân hàng từ đường cống ngầm ngay bên dưới phòng giao dịch. Bức tường bê tông cốt thép dày 40cm đang chắn lối.",
            "options": [
                {"id": "A", "label": "Đặt mìn định hướng phá tường", "emoji": "💣", "role": "BOMBER", "base_rate": 70, "loot": 140000, "heat": 1, "ok": "Một tiếng nổ trầm đục, mảng tường đổ sập mở lối thẳng vào khu kỹ thuật!", "fail": "Thuốc nổ quá liều làm rung chuyển cả tòa nhà, còi báo động vang lên!"},
                {"id": "B", "label": "Dò đường ống thông gió", "emoji": "💻", "role": "HACKER", "base_rate": 65, "loot": 110000, "heat": 0, "ok": "Theo bản đồ số trên máy tính bảng, cả nhóm chui lọt vào hành lang trong!", "fail": "Cảm biến chuyển động trong ống thông gió phát hiện thân nhiệt!"},
                {"id": "C", "label": "Cắt khóa cửa thoát hiểm", "emoji": "🔫", "role": "GUNNER", "base_rate": 60, "loot": 120000, "heat": 1, "ok": "Cửa bật mở, cả nhóm nhanh chóng khóa trái lối ra vào!", "fail": "Đụng độ ngay đội tuần tra đêm tại cầu thang bộ!"}
            ]
        }
    ],
    # CHẶNG 2: PHÁ KÉT SẮT
    [
        {
            "title": "CHẶNG 2: CỬA HẦM KÉT SẮT KIM CƯƠNG",
            "story": "Cánh cửa thép hợp kim nặng 10 tấn hiện ra trước mắt. Bên trong là hàng chục thỏi vàng ròng và tiền mặt.",
            "options": [
                {"id": "A", "label": "Giải mã khóa điện tử 12 lớp", "emoji": "💻", "role": "HACKER", "base_rate": 60, "loot": 250000, "heat": 0, "ok": "Màn hình hiện chữ ACCESS GRANTED! Cánh cửa két từ từ hé mở!", "fail": "Nhập sai mật khẩu 3 lần, hệ thống tự động khóa cứng và gọi cảnh sát!"},
                {"id": "B", "label": "Dùng mũi khoan nhiệt siêu tốc", "emoji": "💣", "role": "BOMBER", "base_rate": 65, "loot": 220000, "heat": 1, "ok": "Tia lửa bắn tung tóe, ổ khóa thép nóng chảy hoàn toàn!", "fail": "Khói từ mũi khoan kích hoạt hệ thống phun nước và báo cháy toàn tòa nhà!"},
                {"id": "C", "label": "Bắt giám đốc mở két", "emoji": "🔫", "role": "GUNNER", "base_rate": 55, "loot": 280000, "heat": 2, "ok": "Giám đốc run rẩy vặn mã số mở toang kho vàng!", "fail": "Ông giám đốc cố tình nhập mã báo động im lặng!"}
            ]
        }
    ],
    # CHẶNG 3: VÒNG VÂY CẢNH SÁT
    [
        {
            "title": "CHẶNG 3: ĐẶC NHIỆM SWAT BAO VÂY!",
            "story": "Hàng chục xe cảnh sát hú còi vây kín bên ngoài! Lực lượng SWAT đang chuẩn bị thả lựu đạn choáng và xông vào sảnh!",
            "options": [
                {"id": "A", "label": "Nã đạn yểm trợ mở đường máu", "emoji": "🔫", "role": "GUNNER", "base_rate": 65, "loot": 180000, "heat": 1, "ok": "Hỏa lực áp đảo đẩy lùi mũi tiến công của SWAT, cả đội ôm túi tiền rút ra bãi xe!", "fail": "Hỏa lực địch quá mạnh, cả nhóm bị ghìm chân và rơi mất một túi tiền!"},
                {"id": "B", "label": "Kích nổ bom khói & đánh lạc hướng", "emoji": "💣", "role": "BOMBER", "base_rate": 70, "loot": 160000, "heat": 0, "ok": "Khói mù mịt bao trùm sảnh chính, SWAT bắn nhầm vào hình nộm trong khi băng cướp chuồn êm!", "fail": "Quạt thông gió thổi bay màn khói quá nhanh, đội hình bị lộ diện!"},
                {"id": "C", "label": "Hack loa phát thanh giả lệnh rút quân", "emoji": "💻", "role": "HACKER", "base_rate": 55, "loot": 200000, "heat": 0, "ok": "Tần số bộ đàm cảnh sát bị nhiễu loạn, cả nhóm ung dung đi ra cửa sau!", "fail": "Chỉ huy SWAT phát hiện bộ đàm bị hack và ra lệnh tổng tấn công!"}
            ]
        }
    ],
    # CHẶNG 4: TẨU THOÁT CAO TỐC
    [
        {
            "title": "CHẶNG 4: RƯỢT ĐUỔI TRÊN CAO TỐC",
            "story": "Cả băng đã lên xe tẩu thoát với những bao tải đầy ắp Vàng! Phía sau là 5 xe tuần tra và trực thăng bám sát!",
            "options": [
                {"id": "A", "label": "Đánh lái lạng lách vào hẻm cụt", "emoji": "🚗", "role": "DRIVER", "base_rate": 70, "loot": 200000, "heat": 0, "ok": "Pha drift cháy lốp cắt đuôi hoàn hảo toàn bộ đoàn xe cảnh sát!", "fail": "Xe va quẹt vào dải phân cách làm nổ lốp trước!"},
                {"id": "B", "label": "Rải đinh & mìn khói chặn đường", "emoji": "💣", "role": "BOMBER", "base_rate": 65, "loot": 180000, "heat": 1, "ok": "Ba xe cảnh sát dính đinh xoay ngang chặn kín cả con đường!", "fail": "Xe cảnh sát né được chướng ngại vật và ép sát đuôi xe!"},
                {"id": "C", "label": "Tắt đèn pha chui vào hầm tàu điện", "emoji": "💻", "role": "HACKER", "base_rate": 60, "loot": 190000, "heat": 0, "ok": "Hệ thống đèn tín hiệu giao thông chuyển đỏ đồng loạt, trực thăng mất dấu hoàn toàn!", "fail": "Camera hầm tàu điện ghi lại biển số xe!"}
            ]
        }
    ]
]

# ==========================================
# [2] GIAO DIỆN SẢNH CHỜ BĂNG CƯỚP (LOBBY)
# ==========================================
class HeistRoleSelect(Select):
    def __init__(self, lobby):
        self.lobby = lobby
        options = [
            discord.SelectOption(label=info["name"], value=code, description=info["desc"][:70])
            for code, info in HEIST_ROLES.items()
        ]
        super().__init__(placeholder="🎭 Chọn chuyên môn của bạn trong băng cướp...", min_values=1, max_values=1, options=options, row=0)

    async def callback(self, interaction: discord.Interaction):
        uid = interaction.user.id
        if uid not in self.lobby.players:
            return await interaction.response.send_message("⚠️ Hãy bấm **🎭 Gia nhập băng** trước khi chọn vai trò!", ephemeral=True)

        role_code = self.values[0]
        self.lobby.players[uid]["role"] = role_code
        r = HEIST_ROLES[role_code]
        await interaction.response.send_message(f"✅ Bạn đã nhận vai trò **{r['name']}**!\n└ *{r['desc']}*", ephemeral=True)
        await self.lobby.update_embed(interaction)

class HeistLobbyView(View):
    def __init__(self, host, channel_id):
        super().__init__(timeout=180)
        self.host = host
        self.channel_id = channel_id
        self.players = {}
        self.started = False
        self.ai_count = 0
        self.add_item(HeistRoleSelect(self))

    async def update_embed(self, interaction):
        lines = []
        for pid, p in self.players.items():
            role_name = HEIST_ROLES[p["role"]]["name"]
            tag = f"🤖 **{p['name']}**" if p["is_ai"] else p["user"].mention
            lines.append(f"• {tag} — {role_name}")

        embed = discord.Embed(
            title="🏦 PHI VỤ THẾ KỶ: CƯỚP NGÂN HÀNG TRUNG ƯƠNG",
            description=(
                f"👑 **Trùm băng cướp:** {self.host.mention}\n"
                f"💰 **Mục tiêu:** Kho dự trữ **1,000,000+ Vàng**\n"
                f"📋 **Luật chơi:** Cả đội cùng vượt qua **4 chặng rẽ nhánh**. Ở mỗi chặng, mọi người bỏ phiếu chọn phương án hành động. "
                f"Nếu có thành viên đúng **Chuyên môn**, tỷ lệ thành công tăng **+35%**!\n\n"
                f"👥 **Thành viên tham gia ({len(self.players)}/8):**\n"
                + ("\n".join(lines) if lines else "*Chưa có ai gia nhập... Bấm nút bên dưới ngay!*")
            ),
            color=0xe74c3c
        )
        embed.set_footer(text="Có thể chơi solo (tự thêm đồng bọn AI) hoặc rủ tối đa 8 người cùng chia tiền!")
        try:
            await interaction.message.edit(embed=embed, view=self)
        except:
            pass

    @discord.ui.button(label="Gia nhập băng", style=discord.ButtonStyle.success, emoji="🎭", row=1)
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
            "busted": False
        }
        await interaction.response.send_message(
            f"🥷 Chào mừng **{user.name}**! Vai trò mặc định của bạn là **{HEIST_ROLES[default_role]['name']}** (có thể đổi ở menu trên).",
            ephemeral=True
        )
        await self.update_embed(interaction)

    @discord.ui.button(label="+ Đồng bọn AI", style=discord.ButtonStyle.secondary, emoji="🤖", row=1)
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
            "busted": False
        }
        await interaction.response.send_message(f"🤖 Đã thêm **Đặc vụ AI #{self.ai_count}** ({HEIST_ROLES[role_code]['name']})!", ephemeral=True)
        await self.update_embed(interaction)

    @discord.ui.button(label="Rút lui", style=discord.ButtonStyle.secondary, emoji="🚪", row=1)
    async def leave_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        uid = interaction.user.id
        if uid not in self.players:
            return await interaction.response.send_message("Bạn chưa tham gia phi vụ này.", ephemeral=True)
        del self.players[uid]
        await interaction.response.send_message("🚪 Bạn đã rút khỏi băng cướp.", ephemeral=True)
        await self.update_embed(interaction)

    @discord.ui.button(label="Bắt đầu Phi Vụ!", style=discord.ButtonStyle.danger, emoji="🔥", row=1)
    async def start_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.host.id:
            return await interaction.response.send_message("⛔ Chỉ Trùm băng cướp mới được phát lệnh hành động!", ephemeral=True)
        if len(self.players) < 1:
            return await interaction.response.send_message("⚠️ Cần ít nhất **1 người** bấm **Gia nhập băng** trước khi bắt đầu!", ephemeral=True)

        self.started = True
        self.stop()
        await interaction.response.edit_message(content="🚨 **ĐEO MẶT NẠ VÀO! XE ĐÃ ĐỖ TRƯỚC CỬA NGÂN HÀNG...**", embed=None, view=None)
        await run_bank_heist(interaction.channel, self.players)

    async def on_timeout(self):
        if not self.started:
            ACTIVE_GAMES.discard(self.channel_id)

# ==========================================
# [3] NÚT BỎ PHIẾU HÀNH ĐỘNG MỖI CHẶNG
# ==========================================
class StageVoteButton(Button):
    def __init__(self, opt, players, votes, all_voted_event):
        self.opt = opt
        self.players = players
        self.votes = votes
        self.all_voted_event = all_voted_event
        role_short = HEIST_ROLES[opt["role"]]["name"].split(" ", 1)[1]
        super().__init__(
            label=f"{opt['id']}. {opt['label']} [{role_short}]",
            style=discord.ButtonStyle.primary,
            emoji=opt["emoji"]
        )

    async def callback(self, interaction: discord.Interaction):
        uid = interaction.user.id
        if uid not in self.players:
            return await interaction.response.send_message("❌ Bạn chỉ là người qua đường, không thuộc băng cướp!", ephemeral=True)
        if self.players[uid]["busted"]:
            return await interaction.response.send_message("⛓️ Bạn đã bị cảnh sát còng tay rồi, không thể bỏ phiếu!", ephemeral=True)

        self.votes[uid] = self.opt["id"]
        await interaction.response.send_message(f"🗳️ Bạn đã chọn phương án **{self.opt['id']}. {self.opt['label']}**!", ephemeral=True)

        alive_humans = [pid for pid, p in self.players.items() if not p["is_ai"] and not p["busted"]]
        if all(pid in self.votes for pid in alive_humans):
            self.all_voted_event.set()

class StageVoteView(View):
    def __init__(self, options, players, votes, all_voted_event):
        super().__init__(timeout=20)
        for opt in options:
            self.add_item(StageVoteButton(opt, players, votes, all_voted_event))

# ==========================================
# [4] VÒNG LẶP XỬ LÝ PHI VỤ CƯỚP NGÂN HÀNG
# ==========================================
async def run_bank_heist(channel, players):
    try:
        total_loot = 100000  # Quỹ khởi điểm
        heat = 0             # Mức truy nã tối đa 5 sao
        max_heat = 5

        for stage_pool in HEIST_STAGES:
            alive_players = [p for p in players.values() if not p["busted"]]
            if not alive_players or heat >= max_heat:
                break

            stage = random.choice(stage_pool)
            votes = {}
            all_voted = asyncio.Event()

            # Hiển thị trạng thái đội hình & độ truy nã
            stars = "⭐" * heat + "☆" * (max_heat - heat)
            crew_status = []
            for p in players.values():
                r_name = HEIST_ROLES[p["role"]]["name"]
                if p["busted"]:
                    crew_status.append(f"⛓️ ~~{p['name']}~~ *(Đã bị bắt)*")
                else:
                    crew_status.append(f"🎭 **{p['name']}** — {r_name}")

            opt_desc = "\n".join([
                f"**{o['emoji']} Phương án {o['id']}: {o['label']}**\n└ Chuyên môn phù hợp: *{HEIST_ROLES[o['role']]['name']}* (+35% tỷ lệ thành công)"
                for o in stage["options"]
            ])

            embed = discord.Embed(
                title=f"🚨 {stage['title']} (20 GIÂY BỎ PHIẾU)",
                description=(
                    f"*{stage['story']}*\n\n"
                    f"💰 **Chiến lợi phẩm đang ôm:** `{total_loot:,} Vàng`\n"
                    f"🚔 **Mức độ truy nã:** {stars} (`{heat}/{max_heat}`)\n\n"
                    f"**📋 Lựa chọn hành động:**\n{opt_desc}\n\n"
                    f"**👥 Đội hình hiện tại:**\n" + "\n".join(crew_status)
                ),
                color=0xf39c12
            )
            embed.set_footer(text="Bấm nút bên dưới để chốt phương án! Số đông sẽ quyết định.")

            view = StageVoteView(stage["options"], players, votes, all_voted)
            msg = await channel.send(embed=embed, view=view)

            try:
                await asyncio.wait_for(all_voted.wait(), timeout=20.0)
            except asyncio.TimeoutError:
                pass

            try:
                await msg.edit(view=None)
            except:
                pass

            # AI tự bỏ phiếu
            for pid, p in players.items():
                if not p["busted"] and p["is_ai"]:
                    matching = [o["id"] for o in stage["options"] if o["role"] == p["role"]]
                    votes[pid] = matching[0] if matching else random.choice([o["id"] for o in stage["options"]])

            # Tổng hợp phiếu bầu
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

            # Tính tỷ lệ thành công (Cơ bản + 35% nếu có chuyên gia sống sót)
            has_specialist = any(not p["busted"] and p["role"] == chosen_opt["role"] for p in players.values())
            success_rate = min(95, chosen_opt["base_rate"] + (35 if has_specialist else 0))
            roll = random.randint(1, 100)

            bonus_text = f" *(Có {HEIST_ROLES[chosen_opt['role']]['name']} hỗ trợ: Tỷ lệ {success_rate}%)*" if has_specialist else f" *(Tỷ lệ thành công: {success_rate}%)*"

            if roll <= success_rate:
                # THÀNH CÔNG
                gained = chosen_opt["loot"] + random.randint(10000, 50000)
                total_loot += gained
                heat = min(max_heat, heat + chosen_opt["heat"])
                res_embed = discord.Embed(
                    title=f"✅ THÀNH CÔNG! — Chọn Phương Án {chosen_opt['id']}",
                    description=(
                        f"👉 **Hành động:** {chosen_opt['emoji']} **{chosen_opt['label']}**{bonus_text}\n"
                        f"🎬 **Diễn biến:** {chosen_opt['ok']}\n\n"
                        f"💵 **Thu thêm:** `+{gained:,} Vàng` (Tổng túi tiền: **{total_loot:,} Vàng**)\n"
                        f"🚔 **Truy nã hiện tại:** {'⭐' * heat + '☆' * (max_heat - heat)}"
                    ),
                    color=0x2ecc71
                )
                await channel.send(embed=res_embed)
            else:
                # THẤT BẠI -> TĂNG TRUY NÃ & CÓ NGUY CƠ 1 NGƯỜI BỊ TÓM
                heat = min(max_heat, heat + 2)
                lost_loot = min(total_loot // 3, 80000)
                total_loot = max(0, total_loot - lost_loot)

                victim_text = ""
                alive_now = [p for p in players.values() if not p["busted"]]
                if alive_now and random.random() < 0.55:
                    unlucky = random.choice(alive_now)
                    unlucky["busted"] = True
                    victim_text = f"\n⛓️ **BIẾN CỐ:** **{unlucky['name']}** bị cảnh sát bao vây và còng tay tại chỗ!"

                res_embed = discord.Embed(
                    title=f"💥 SỰ CỐ NGHIÊM TRỌNG! — Chọn Phương Án {chosen_opt['id']}",
                    description=(
                        f"👉 **Hành động:** {chosen_opt['emoji']} **{chosen_opt['label']}**{bonus_text}\n"
                        f"🎬 **Diễn biến:** {chosen_opt['fail']}{victim_text}\n\n"
                        f"💸 **Thiệt hại:** Rơi mất `-{lost_loot:,} Vàng` khi tháo chạy!\n"
                        f"🚔 **Truy nã tăng vọt:** {'⭐' * heat + '☆' * (max_heat - heat)}"
                    ),
                    color=0xe74c3c
                )
                await channel.send(embed=res_embed)

            await asyncio.sleep(4)

        # ==========================================
        # [5] TỔNG KẾT & CHIA TIỀN VÀO TÀI KHOẢN
        # ==========================================
        survivors = [p for p in players.values() if not p["busted"]]
        busted_list = [p for p in players.values() if p["busted"]]

        if survivors and heat < max_heat:
            # Nếu có Quái Xế sống sót, thưởng thêm 15% tiền tẩu thoát an toàn
            if any(p["role"] == "DRIVER" for p in survivors):
                total_loot = int(total_loot * 1.15)

            share = total_loot // len(survivors)
            lines = []
            for p in survivors:
                if p["is_ai"]:
                    lines.append(f"🤖 **{p['name']}** ({HEIST_ROLES[p['role']]['name']}): Chia phần `{share:,} Vàng`")
                else:
                    new_bal = update_player_money(p["user"].id, p["user"].name, share)
                    lines.append(f"💰 **{p['user'].name}** ({HEIST_ROLES[p['role']]['name']}): **+{share:,} Vàng** *(Số dư: {new_bal:,})*")

            for p in busted_list:
                lines.append(f"⛓️ ~~{p['name']}~~: Đang ngồi khám (0 Vàng)")

            await sync_database()

            end_embed = discord.Embed(
                title="🏆 PHI VỤ THÀNH CÔNG RỰC RỠ — TẨU THOÁT AN TOÀN!",
                description=(
                    f"Chiếc xe chở đầy vàng lao vút vào màn đêm, bỏ lại tiếng còi hú phía sau!\n"
                    f"💎 **Tổng chiến lợi phẩm:** `{total_loot:,} Vàng` (Chia đều cho **{len(survivors)}** người thoát được)\n\n"
                    f"**🎁 BẢNG CHIA TIỀN:**\n" + "\n".join(lines)
                ),
                color=0xf1c40f
            )
            await channel.send(embed=end_embed)
        else:
            # Thất bại toàn tập
            for p in players.values():
                if not p["is_ai"]:
                    update_player_money(p["user"].id, p["user"].name, 15000) # Tiền an ủi
            await sync_database()

            reason = "Mức độ truy nã đạt tối đa 5/5 ⭐, trực thăng và xe bọc thép khóa chặt mọi ngả đường!" if heat >= max_heat else "Toàn bộ thành viên băng cướp đều đã bị còng tay!"
            end_embed = discord.Embed(
                title="🚔 PHI VỤ THẤT BẠI — TOÀN BỘ BĂNG CƯỚP SA LƯỚI!",
                description=(
                    f"{reason}\n"
                    f"Toàn bộ số vàng bị tịch thu hoàn trả ngân hàng.\n\n"
                    f"*(Mỗi người chơi nhận được `15,000 Vàng` tiền bảo lãnh tại ngoại)*"
                ),
                color=0x95a5a6
            )
            await channel.send(embed=end_embed)

    finally:
        ACTIVE_GAMES.discard(channel.id)

# ==========================================
# [6] LỆNH GỌI GAME TRONG DISCORD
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
        embed = discord.Embed(
            title="🏦 PHI VỤ THẾ KỶ: CƯỚP NGÂN HÀNG TRUNG ƯƠNG",
            description=(
                f"👑 **Trùm băng cướp:** {ctx.author.mention}\n"
                f"💰 **Mục tiêu:** Kho dự trữ **1,000,000+ Vàng**\n"
                f"📋 **Luật chơi:** Cả đội cùng vượt qua **4 chặng rẽ nhánh**. Ở mỗi chặng, mọi người bỏ phiếu chọn phương án hành động. "
                f"Nếu có thành viên đúng **Chuyên môn**, tỷ lệ thành công tăng **+35%**!\n\n"
                f"👥 **Thành viên tham gia (0/8):**\n*Bấm nút **Gia nhập băng** bên dưới để đeo mặt nạ!*"
            ),
            color=0xe74c3c
        )
        embed.set_footer(text="Có thể chơi solo (tự thêm đồng bọn AI) hoặc rủ tối đa 8 người cùng chia tiền!")
        await ctx.send(embed=embed, view=lobby)

async def setup(bot):
    await bot.add_cog(BankHeistCog(bot))
