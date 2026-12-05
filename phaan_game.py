"""
phaan_game.py — 🕵️ Phá Án (cả nhóm, chơi phe thiện)

Lệnh:  !phaan (pa, vuan)  — mở sảnh chờ, 1–8 người

Mỗi vụ án được SINH NGẪU NHIÊN: 4–7 nghi phạm, mỗi người có 5 thuộc tính (nhóm máu, cỡ giày, chiều cao,
bộ phận, lý do). Có 5 MANH MỐI, mỗi manh mối nói về 1 thuộc tính của HUNG THỦ.
 • Điều tra đúng chuyên môn của vai mình → kết quả CHÍNH XÁC; điều tra manh mối khác → chỉ SƠ BỘ (một trong hai giá trị).
 • Mỗi người chỉ có vài lượt điều tra → phải chia nhau, rồi 📢 chia sẻ phát hiện, thảo luận, bỏ phiếu chọn thủ phạm.
 • Vai nào không ai nhận sẽ có Cố vấn AI (chỉ báo cáo, không bỏ phiếu, không nhận thưởng).
Thưởng: mỗi người đoán ĐÚNG nhận base theo độ khó × (1 + 0,2 mỗi đồng đội đoán trúng thêm, tối đa x2),
         +25% nếu cả đội kết luận đúng (từ 2 người). Tối đa 6 vụ có thưởng/ngày/người (chống cày).
Dùng chung khung sảnh chờ của Cướp Ngân Hàng: !huy huỷ ván, 5 phút không ai bấm sảnh tự đóng.
"""
import asyncio
import random
import re
import time

import discord
from discord.ext import commands
from discord.ui import View, Select, Button

from game_hub import IDLE_TIMEOUT, wait_or_cancel, enter_room
from game_images import HAS_PIL, text_file, to_file
import phaan_images as PI

DAILY_CAP = 6

DIFFS = {  # tên, số nghi phạm, tối đa số thuộc tính một người vô tội trùng hung thủ, mỗi thuộc tính phải có người trùng, thưởng gốc, bớt lượt, giây điều tra
    "easy": {"name": "🟢 Dễ", "n": 4, "max_match": 2, "shared": False, "base": 600_000, "acts": 0, "secs": 100},
    "normal": {"name": "🟡 Thường", "n": 5, "max_match": 3, "shared": True, "base": 1_200_000, "acts": 0, "secs": 90},
    "hard": {"name": "🟠 Khó", "n": 6, "max_match": 3, "shared": True, "base": 2_500_000, "acts": 0, "secs": 80},
    "hell": {"name": "🔴 Địa Ngục", "n": 7, "max_match": 4, "shared": True, "base": 5_000_000, "acts": -1, "secs": 70},
}

# cat = chuyên môn đọc chính xác 1 loại manh mối
ROLES = {
    "PHAPY": {"name": "🔬 Pháp Y", "cat": "PHAPY", "desc": "Đọc CHÍNH XÁC manh mối Pháp Y (mẫu sinh học)."},
    "HIENTRUONG": {"name": "🔍 Thám Tử Hiện Trường", "cat": "HIENTRUONG", "desc": "Đọc CHÍNH XÁC manh mối Hiện Trường (dấu giày)."},
    "KYTHUAT": {"name": "💻 Kỹ Thuật Viên", "cat": "KYTHUAT", "desc": "Đọc CHÍNH XÁC manh mối Kỹ Thuật (thẻ từ, camera)."},
    "THAMVAN": {"name": "🗣️ Thẩm Vấn Viên", "cat": "THAMVAN", "desc": "Đọc CHÍNH XÁC manh mối Thẩm Vấn (lời khai)."},
    "HOSO": {"name": "📁 Chuyên Gia Hồ Sơ", "cat": "HOSO", "desc": "Đọc CHÍNH XÁC manh mối Hồ Sơ (động cơ)."},
    "CHIEF": {"name": "🎖️ Đội Trưởng", "cat": None, "desc": "+1 lượt điều tra (sơ bộ). Khi hòa phiếu, phiếu của bạn quyết định."},
    "JOURNALIST": {"name": "📰 Phóng Viên", "cat": None, "desc": "1 lần/vụ: nút Tin nội bộ loại một nghi phạm vô tội, công bố cho cả đội."},
    "ROOKIE": {"name": "🎓 Thực Tập Sinh", "cat": None, "desc": "+2 lượt điều tra nhưng chỉ đọc được kết quả sơ bộ."},
}
SPECIALISTS = [c for c, r in ROLES.items() if r["cat"]]

THEMES = [
    ("Vụ Án Biệt Thự Hồ Tây", "Biệt thự ven hồ, đêm mưa", "Ông Lâm, chủ biệt thự", ["Nhà bếp", "Quản gia", "Vườn", "Lái xe"]),
    ("Vụ Án Chuyến Tàu Đêm", "Toa giường nằm tuyến Bắc – Nam", "Bà Hạnh, nhà sưu tầm tranh", ["Soát vé", "Toa ăn", "Hành lý", "Buồng lái"]),
    ("Vụ Án Phòng Thí Nghiệm", "Viện nghiên cứu sau giờ làm", "Giáo sư Khải, trưởng nhóm", ["Hóa học", "Sinh học", "An ninh", "Hành chính"]),
    ("Vụ Án Nhà Hát Lớn", "Hậu trường đêm công diễn", "Nghệ sĩ Diệp, ngôi sao sân khấu", ["Diễn viên", "Đạo cụ", "Âm thanh", "Quản lý"]),
    ("Vụ Án Du Thuyền Vịnh Xanh", "Du thuyền neo giữa vịnh", "Ông Đạt, chủ du thuyền", ["Thuyền viên", "Nhà hàng", "Spa", "Kỹ thuật"]),
    ("Vụ Án Quán Cà Phê Cổ", "Quán đóng cửa lúc nửa đêm", "Chú Tư, chủ quán", ["Pha chế", "Phục vụ", "Kho", "Thu ngân"]),
]
NAMES = ["Trần Văn Hùng", "Lê Thị Mai", "Phạm Quốc Bảo", "Nguyễn Thu Hà", "Đặng Minh Khoa", "Vũ Ngọc Lan", "Hoàng Gia Huy",
         "Bùi Thanh Tâm", "Đỗ Khánh Linh", "Ngô Đức Anh", "Dương Mỹ Duyên", "Lý Hải Nam", "Phan Bích Ngọc", "Võ Tuấn Kiệt",
         "Mai Thùy Dung", "Tạ Quang Vinh", "Trịnh Phương Thảo", "Lâm Gia Bảo", "Hồ Yến Nhi", "Cao Minh Tuấn"]
VALUES = {"blood": ["A", "AB", "B", "O"], "shoe": ["38", "40", "42", "44"],
          "height": ["dưới 1m60", "1m60–1m70", "1m70–1m80", "trên 1m80"],
          "motive": ["tiền bạc", "ghen tuông", "trả thù", "giấu bí mật"]}
ATTRS = ["blood", "shoe", "dept", "height", "motive"]
# (mã, nhãn, tiêu đề, thuộc tính, câu CHÍNH XÁC, câu SƠ BỘ)
CLUES = [
    ("PHAPY", "Pháp Y", "Mẫu sinh học", "blood", "Dưới móng tay nạn nhân có máu của hung thủ: **nhóm {v}**.",
     "Chỉ xét nghiệm sơ bộ được: máu hung thủ thuộc **nhóm {a} hoặc {b}**."),
    ("HIENTRUONG", "Hiện Trường", "Dấu giày", "shoe", "Dấu giày dính bùn cạnh thi thể là **cỡ {v}**.",
     "Dấu giày bị nhòe, chỉ đoán được **cỡ {a} hoặc {b}**."),
    ("KYTHUAT", "Kỹ Thuật", "Nhật ký thẻ từ", "dept", "Nhật ký thẻ từ: kẻ gian quẹt thẻ của bộ phận **{v}**.",
     "Dữ liệu thẻ từ bị nhiễu: kẻ gian thuộc bộ phận **{a} hoặc {b}**."),
    ("THAMVAN", "Thẩm Vấn", "Lời khai nhân chứng", "height", "Nhân chứng khai chắc chắn: hung thủ **cao {v}**.",
     "Nhân chứng chỉ thấy thoáng qua: hung thủ **cao {a} hoặc {b}**."),
    ("HOSO", "Hồ Sơ", "Hồ sơ động cơ", "motive", "Hồ sơ vụ án: động cơ đáng tin nhất là **{v}**.",
     "Hồ sơ còn mơ hồ: động cơ là **{a} hoặc {b}**."),
]


# ==========================================
# SINH VỤ ÁN (logic thuần)
# ==========================================
def make_case(diff_code, rng=random):
    dfc = DIFFS[diff_code]
    title, scene, victim, depts = rng.choice(THEMES)
    values = dict(VALUES, dept=depts)
    names = rng.sample(NAMES, dfc["n"])
    for attempt in range(2000):
        sus = [{k: rng.choice(values[k]) for k in ATTRS} for _ in range(dfc["n"])]
        c = rng.randrange(dfc["n"])
        cul, others = sus[c], [s for i, s in enumerate(sus) if i != c]
        matches = [sum(s[k] == cul[k] for k in ATTRS) for s in others]
        if max(matches) > min(dfc["max_match"], 4):
            continue
        if dfc["shared"] and attempt < 1500 and any(all(s[k] != cul[k] for s in others) for k in ATTRS):
            continue
        break
    for s, n in zip(sus, names):
        s["name"] = n
    clues = []
    for code, label, ctitle, attr, full, partial in CLUES:
        vals = values[attr]
        grp = vals[:2] if cul[attr] in vals[:2] else vals[2:]
        clues.append({"cat": code, "label": label, "title": ctitle, "attr": attr,
                      "full": full.format(v=cul[attr]), "partial": partial.format(a=grp[0], b=grp[1])})
    return {"title": title, "scene": scene, "victim": victim, "sus": sus, "culprit": c, "clues": clues, "diff": diff_code}


def acts_for(role, humans, diff_code):
    base = {1: 5, 2: 3, 3: 3}.get(humans, 2) + DIFFS[diff_code]["acts"]
    return max(1, base + (1 if role == "CHIEF" else 0) + (2 if role == "ROOKIE" else 0))


def reward(base, n_correct, humans, verdict_ok):
    mult = min(2.0, 1 + 0.2 * (n_correct - 1)) + (0.25 if verdict_ok and humans >= 2 else 0)
    return int(base * mult)


def verdict(votes, chief_vote=None, rng=random):
    """votes: {uid: chỉ_số_nghi_phạm}. Hòa → phiếu Đội Trưởng nếu nằm trong nhóm hòa, không thì ngẫu nhiên."""
    tally = {}
    for v in votes.values():
        tally[v] = tally.get(v, 0) + 1
    top = max(tally.values())
    tied = [i for i, n in tally.items() if n == top]
    if len(tied) == 1:
        return tied[0], tally
    return (chief_vote if chief_vote in tied else rng.choice(tied)), tally


def day_key():
    return int((time.time() + 7 * 3600) // 86400)


def plain(s):
    return re.sub(r"[*_`~]", "", s)


def sus_label(case, i):
    return f"{chr(65 + i)}. {case['sus'][i]['name']}"


# ==========================================
# SẢNH CHỜ
# ==========================================
class RoleSelect(Select):
    def __init__(self, lobby):
        self.lobby = lobby
        opts = [discord.SelectOption(label="🎲 Vai ngẫu nhiên", value="RANDOM", description="Hệ thống tự chia vai")]
        opts += [discord.SelectOption(label=r["name"], value=c, description=r["desc"][:100]) for c, r in ROLES.items()]
        super().__init__(placeholder="🎭 Chọn vai của bạn trong đội điều tra...", options=opts, row=0)

    async def callback(self, interaction):
        lb, uid = self.lobby, interaction.user.id
        if lb.started:
            return await interaction.response.send_message("⚠️ Vụ án đã bắt đầu!", ephemeral=True)
        if uid not in lb.players:
            return await interaction.response.send_message("⚠️ Bấm **Tham gia** trước khi chọn vai!", ephemeral=True)
        c = self.values[0]
        if c == "RANDOM":
            lb.players[uid]["pref"] = None
            await interaction.response.send_message("🎲 Bạn nhận vai ngẫu nhiên.", ephemeral=True)
        else:
            if any(pid != uid and p["pref"] == c for pid, p in lb.players.items()):
                return await interaction.response.send_message(f"❌ **{ROLES[c]['name']}** đã có người chọn rồi!", ephemeral=True)
            lb.players[uid]["pref"] = c
            await interaction.response.send_message(f"✅ Bạn là **{ROLES[c]['name']}** — {ROLES[c]['desc']}", ephemeral=True)
        await lb.refresh(interaction)


class PhaAnLobby(View):
    def __init__(self, bot, host, channel_id):
        super().__init__(timeout=IDLE_TIMEOUT)
        self.bot, self.host, self.channel_id = bot, host, channel_id
        self.players, self.started, self.message = {}, False, None
        self.diff_code = "normal"
        self.add_item(RoleSelect(self))
        self.diff_btn.label = f"Độ khó: {DIFFS[self.diff_code]['name']}"

    def build_embed(self):
        d = DIFFS[self.diff_code]
        lines = [f"• {p['user'].mention} — **{ROLES[p['pref']]['name'] if p['pref'] else '🎲 *Ngẫu nhiên*'}**" for p in self.players.values()]
        e = discord.Embed(title="🕵️ SẢNH CHỜ: PHÁ ÁN", color=0x4aa3ff, description=(
            f"Cả đội là **phe thiện**: điều tra 5 manh mối, thảo luận rồi chọn thủ phạm.\n"
            f"🎚️ **Độ khó:** {d['name']} — {d['n']} nghi phạm • thưởng gốc **{d['base']:,}** Vàng/người đoán đúng\n"
            f"👑 **Chủ phòng:** {self.host.mention}\n"
            f"👥 **Đội điều tra ({len(self.players)}/8):**\n" + ("\n".join(lines) or "*Chưa có ai — bấm **Tham gia**!*")))
        e.set_footer(text="1–8 người • vai nào bỏ trống sẽ có Cố vấn AI • đoán đúng càng nhiều người, thưởng càng cao • !huy để huỷ")
        return e

    async def refresh(self, interaction):
        try:
            await interaction.message.edit(embed=self.build_embed(), view=self)
        except Exception:
            pass

    async def cancel_cb(self, reason):
        if self.started:
            return
        self.started = True
        self.stop()
        self.bot.active_games.discard(self.channel_id)
        self.bot.hub.unregister(f"ch{self.channel_id}")
        if self.message:
            try:
                await self.message.edit(content="🛑 **Sảnh chờ Phá Án đã bị huỷ.**", embed=None, view=None)
            except Exception:
                pass

    async def on_timeout(self):
        if not self.started:
            self.started = True
            self.bot.active_games.discard(self.channel_id)
            self.bot.hub.unregister(f"ch{self.channel_id}")
            if self.message:
                try:
                    await self.message.edit(content="⌛ **Sảnh chờ Phá Án đã tự đóng: 5 phút không ai thao tác.**", view=None)
                except Exception:
                    pass

    @discord.ui.button(label="Tham gia", style=discord.ButtonStyle.success, emoji="🕵️", row=1)
    async def join_btn(self, interaction, button):
        if self.started:
            return await interaction.response.send_message("⚠️ Vụ án đã bắt đầu!", ephemeral=True)
        u = interaction.user
        if u.id in self.players:
            return await interaction.response.send_message("⚠️ Bạn đã ở trong đội rồi!", ephemeral=True)
        if len(self.players) >= 8:
            return await interaction.response.send_message("❌ Đội đã đủ 8 người!", ephemeral=True)
        self.players[u.id] = {"user": u, "name": u.name, "pref": None, "role": None, "acts": 0, "done": False,
                              "notes": [], "seen": set(), "shared": 0, "ready": False, "vote": None, "skill": False}
        await interaction.response.send_message("🕵️ Đã vào đội! Chọn vai ở menu trên (hoặc để ngẫu nhiên).", ephemeral=True)
        await self.refresh(interaction)

    @discord.ui.button(label="Rời đội", style=discord.ButtonStyle.secondary, emoji="🚪", row=1)
    async def leave_btn(self, interaction, button):
        if self.started or interaction.user.id not in self.players:
            return await interaction.response.send_message("Bạn không ở trong sảnh này.", ephemeral=True)
        del self.players[interaction.user.id]
        await interaction.response.send_message("🚪 Bạn đã rời đội.", ephemeral=True)
        await self.refresh(interaction)

    @discord.ui.button(label="Độ khó", style=discord.ButtonStyle.secondary, emoji="🎚️", row=1)
    async def diff_btn(self, interaction, button):
        if self.started:
            return await interaction.response.send_message("⚠️ Vụ án đã bắt đầu!", ephemeral=True)
        if interaction.user.id != self.host.id:
            return await interaction.response.send_message("⛔ Chỉ chủ phòng được đổi độ khó!", ephemeral=True)
        codes = list(DIFFS)
        self.diff_code = codes[(codes.index(self.diff_code) + 1) % len(codes)]
        button.label = f"Độ khó: {DIFFS[self.diff_code]['name']}"
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    @discord.ui.button(label="Mở hồ sơ vụ án!", style=discord.ButtonStyle.danger, emoji="🔥", row=1)
    async def start_btn(self, interaction, button):
        if self.started:
            return await interaction.response.send_message("⚠️ Vụ án đang khởi động!", ephemeral=True)
        if interaction.user.id != self.host.id:
            return await interaction.response.send_message("⛔ Chỉ chủ phòng được bắt đầu!", ephemeral=True)
        if not self.players:
            return await interaction.response.send_message("⚠️ Cần ít nhất 1 người bấm **Tham gia**.", ephemeral=True)
        self.started = True
        self.stop()
        used = set()
        for p in self.players.values():
            if p["pref"] and p["pref"] not in used:
                p["role"] = p["pref"]
                used.add(p["pref"])
        for p in self.players.values():
            if not p["role"]:
                p["role"] = random.choice([r for r in ROLES if r not in used])
                used.add(p["role"])
        advisors = [r for r in SPECIALISTS if r not in used]
        await interaction.response.edit_message(content="🕵️ **ĐANG MỞ HỒ SƠ VỤ ÁN...**", embed=None, view=None)
        room, note = await enter_room(self.bot, interaction.channel, "pha-an", self.players)  # sau khi đã phản hồi: tạo phòng có thể mất vài giây
        if note:
            await interaction.edit_original_response(content="🕵️ **ĐANG MỞ HỒ SƠ VỤ ÁN...**" + note)
        await run_case(self.bot, room, self.players, advisors, self.diff_code)

    @discord.ui.button(label="Luật chơi", style=discord.ButtonStyle.primary, emoji="📖", row=2)
    async def rules_btn(self, interaction, button):
        await interaction.response.send_message(embed=rules_embed(), ephemeral=True)


def rules_embed():
    e = discord.Embed(title="📖 LUẬT PHÁ ÁN", color=0x4aa3ff, description=(
        "**Mục tiêu:** cả đội tìm ra hung thủ trong số các nghi phạm.\n\n"
        "1️⃣ **Điều tra:** mỗi người có vài lượt, mỗi lượt chọn 1 trong 5 manh mối. Manh mối đúng **chuyên môn của vai bạn** cho kết quả "
        "**chính xác**; manh mối khác chỉ cho kết quả **sơ bộ** (một trong hai giá trị). Kết quả chỉ mình bạn thấy.\n"
        "2️⃣ **Thảo luận:** bấm **📢 Chia sẻ phát hiện** để đăng lên bảng chung, rồi đối chiếu với hồ sơ nghi phạm "
        "(chiều cao, cỡ giày, nhóm máu, bộ phận, lý do).\n"
        "3️⃣ **Bỏ phiếu:** mỗi người chọn thủ phạm. Đa số phiếu là kết luận của đội; hòa thì phiếu Đội Trưởng quyết định.\n\n"
        "**Thưởng:** mỗi người đoán đúng nhận thưởng gốc × (1 + 0,2 mỗi đồng đội đoán trúng thêm, tối đa x2); "
        "cả đội kết luận đúng (từ 2 người) cộng thêm 25%. Tối đa **6 vụ có thưởng/ngày**.\n\n"
        "**Vai:** " + " • ".join(r["name"] for r in ROLES.values())))
    return e


# ==========================================
# VÒNG CHƠI
# ==========================================
class Game:
    """Trạng thái một vụ án đang chạy."""
    def __init__(self, bot, channel, players, advisors, diff_code):
        self.bot, self.channel, self.players, self.advisors = bot, channel, players, advisors
        self.diff_code, self.diff = diff_code, DIFFS[diff_code]
        self.case = make_case(diff_code)
        self.found = {}
        self.eliminated = set()
        self.humans = len(players)
        for p in players.values():
            p["acts"] = acts_for(p["role"], self.humans, diff_code)

    def all(self, key):
        return all(p[key] for p in self.players.values())

    async def board_file(self):
        if not HAS_PIL:
            return None
        try:
            return to_file(await asyncio.to_thread(PI.case_board, self.case, self.found), "bang_chung_cu.png")
        except Exception as ex:
            print(f"⚠️ Lỗi vẽ bảng chứng cứ: {ex}")
            return None

    def sus_text(self):
        return "\n".join(f"**{chr(65 + i)}. {s['name']}** — {s['dept']} • cao {s['height']} • giày {s['shoe']} • máu {s['blood']} • lý do: {s['motive']}"
                         for i, s in enumerate(self.case["sus"]))

    def role_text(self, p):
        r = ROLES[p["role"]]
        return f"**{r['name']}** — {r['desc']}\nBạn còn **{p['acts']}** lượt điều tra."


class InvestigateView(View):
    def __init__(self, g, ev):
        super().__init__(timeout=g.diff["secs"] + 5)
        self.g, self.ev = g, ev
        for k, c in enumerate(g.case["clues"]):
            b = Button(label=f"{k + 1}. {c['label']}", style=discord.ButtonStyle.primary, row=0)
            b.callback = self.make_cb(k)
            self.add_item(b)

    def check_done(self):
        if self.g.all("done"):
            self.ev.set()

    def make_cb(self, k):
        async def cb(interaction):
            g = self.g
            p = g.players.get(interaction.user.id)
            if p is None:
                return await interaction.response.send_message("❌ Bạn không thuộc đội điều tra này.", ephemeral=True)
            c = g.case["clues"][k]
            if p["acts"] <= 0:
                return await interaction.response.send_message("⛔ Bạn đã hết lượt điều tra.", ephemeral=True)
            if k in p["seen"]:
                return await interaction.response.send_message("ℹ️ Bạn đã điều tra manh mối này rồi — xem lại ở **Sổ ghi chép**.", ephemeral=True)
            exact = ROLES[p["role"]]["cat"] == c["cat"]
            p["acts"] -= 1
            p["seen"].add(k)
            g.found[k] = True
            text = c["full"] if exact else c["partial"]
            p["notes"].append(f"{k + 1}. {c['label']} — {'CHÍNH XÁC' if exact else 'sơ bộ'}: {text}")
            if p["acts"] == 0:
                p["done"] = True
            e = discord.Embed(title=f"{'🔬 Kết quả CHÍNH XÁC' if exact else '📝 Kết quả sơ bộ'} — manh mối {k + 1}: {c['title']}",
                              description=text, color=0x40c8be if exact else 0x95a5a6)
            e.set_footer(text=f"Còn {p['acts']} lượt • chỉ mình bạn thấy — hãy chia sẻ ở bước thảo luận")
            await interaction.response.send_message(embed=e, ephemeral=True)
            self.check_done()
        return cb

    @discord.ui.button(label="Vai của tôi", style=discord.ButtonStyle.secondary, emoji="🪪", row=1)
    async def my_role(self, interaction, button):
        p = self.g.players.get(interaction.user.id)
        await interaction.response.send_message(self.g.role_text(p) if p else "❌ Bạn không thuộc đội này.", ephemeral=True)

    @discord.ui.button(label="Sổ ghi chép", style=discord.ButtonStyle.secondary, emoji="📒", row=1)
    async def notes(self, interaction, button):
        p = self.g.players.get(interaction.user.id)
        await interaction.response.send_message(("\n".join(p["notes"]) if p and p["notes"] else "Chưa có ghi chép nào."), ephemeral=True)

    @discord.ui.button(label="Tin nội bộ", style=discord.ButtonStyle.secondary, emoji="📰", row=1)
    async def insider(self, interaction, button):
        g = self.g
        p = g.players.get(interaction.user.id)
        if not p or p["role"] != "JOURNALIST":
            return await interaction.response.send_message("📰 Chỉ **Phóng Viên** dùng được nút này.", ephemeral=True)
        if p["skill"]:
            return await interaction.response.send_message("📰 Bạn đã dùng Tin nội bộ rồi.", ephemeral=True)
        pool = [i for i in range(len(g.case["sus"])) if i != g.case["culprit"] and i not in g.eliminated]
        if not pool:
            return await interaction.response.send_message("Không còn ai để loại.", ephemeral=True)
        p["skill"] = True
        i = random.choice(pool)
        g.eliminated.add(i)
        await interaction.response.send_message(f"📰 **Tin nội bộ từ {p['user'].mention}:** {sus_label(g.case, i)} **không phải hung thủ**.")

    @discord.ui.button(label="Xong", style=discord.ButtonStyle.success, emoji="✅", row=1)
    async def finish(self, interaction, button):
        p = self.g.players.get(interaction.user.id)
        if not p:
            return await interaction.response.send_message("❌ Bạn không thuộc đội này.", ephemeral=True)
        p["done"] = True
        await interaction.response.send_message("✅ Đã chốt phần điều tra của bạn.", ephemeral=True)
        self.check_done()


class DiscussView(View):
    def __init__(self, g, ev, secs):
        super().__init__(timeout=secs + 5)
        self.g, self.ev = g, ev

    @discord.ui.button(label="Chia sẻ phát hiện", style=discord.ButtonStyle.primary, emoji="📢", row=0)
    async def share(self, interaction, button):
        p = self.g.players.get(interaction.user.id)
        if not p:
            return await interaction.response.send_message("❌ Bạn không thuộc đội này.", ephemeral=True)
        new = p["notes"][p["shared"]:]
        if not new:
            return await interaction.response.send_message("ℹ️ Bạn không có phát hiện mới để chia sẻ.", ephemeral=True)
        p["shared"] = len(p["notes"])
        await interaction.response.send_message(f"📢 **{p['user'].display_name}** ({ROLES[p['role']]['name']}) báo cáo:\n" + "\n".join(new))

    @discord.ui.button(label="Hồ sơ nghi phạm", style=discord.ButtonStyle.secondary, emoji="🗂️", row=0)
    async def sus(self, interaction, button):
        await interaction.response.send_message(self.g.sus_text(), ephemeral=True)

    @discord.ui.button(label="Sẵn sàng bỏ phiếu", style=discord.ButtonStyle.success, emoji="🗳️", row=0)
    async def ready(self, interaction, button):
        p = self.g.players.get(interaction.user.id)
        if not p:
            return await interaction.response.send_message("❌ Bạn không thuộc đội này.", ephemeral=True)
        p["ready"] = True
        await interaction.response.send_message("🗳️ Bạn đã sẵn sàng bỏ phiếu.", ephemeral=True)
        if self.g.all("ready"):
            self.ev.set()


class VoteSelect(Select):
    def __init__(self, g, ev):
        self.g, self.ev = g, ev
        super().__init__(placeholder="🗳️ Chọn thủ phạm...", options=[
            discord.SelectOption(label=f"{sus_label(g.case, i)}{' (đã loại)' if i in g.eliminated else ''}"[:100], value=str(i),
                                 description=f"{s['dept']} • cao {s['height']} • giày {s['shoe']} • máu {s['blood']} • {s['motive']}"[:100])
            for i, s in enumerate(g.case["sus"])])

    async def callback(self, interaction):
        p = self.g.players.get(interaction.user.id)
        if not p:
            return await interaction.response.send_message("❌ Bạn không thuộc đội này.", ephemeral=True)
        p["vote"] = int(self.values[0])
        await interaction.response.send_message(f"🗳️ Bạn bỏ phiếu cho **{sus_label(self.g.case, p['vote'])}** (đổi ý được đến hết giờ).", ephemeral=True)
        if all(q["vote"] is not None for q in self.g.players.values()):
            self.ev.set()


async def abort_case(channel, reason):
    why = {"idle": "⌛ **Vụ án bị huỷ vì không ai thao tác.**", "host": "🛑 **Vụ án đã bị huỷ theo lệnh `!huy`.**"}
    await channel.send(why.get(reason, "🛑 **Vụ án đã bị huỷ.**") + " Không tính thưởng.")


async def run_case(bot, channel, players, advisors, diff_code):
    session = bot.hub.get(f"ch{channel.id}")
    try:
        g = Game(bot, channel, players, advisors, diff_code)
        case = g.case
        # --- Mở đầu ---
        intro = discord.Embed(title=f"🕵️ {case['title'].upper()}", color=0x4aa3ff, description=(
            f"📍 {case['scene']}\n💀 **Nạn nhân:** {case['victim']}\n🎚️ **Độ khó:** {g.diff['name']}\n\n"
            f"**Hồ sơ nghi phạm:**\n{g.sus_text()}\n\n"
            f"**Đội điều tra:** " + ", ".join(f"{p['user'].mention} ({ROLES[p['role']]['name']})" for p in players.values())
            + (f"\n🤖 **Cố vấn AI:** {', '.join(ROLES[a]['name'] for a in advisors)}" if advisors else "")))
        f = await g.board_file()
        if f:
            intro.set_image(url="attachment://bang_chung_cu.png")
        await channel.send(embed=intro, **({"file": f} if f else {}))
        await asyncio.sleep(4)

        # --- Pha 1: điều tra ---
        ev = asyncio.Event()
        view = InvestigateView(g, ev)
        msg = await channel.send(embed=discord.Embed(
            title="🔎 PHA 1 — ĐIỀU TRA", color=0x40c8be, description=(
                f"Bấm số manh mối để điều tra (**{g.diff['secs']} giây**). Điều tra đúng chuyên môn → kết quả **chính xác**, ngược lại chỉ **sơ bộ**.\n"
                "Bấm **🪪 Vai của tôi** để xem vai và số lượt còn lại.")), view=view)
        res = await wait_or_cancel(session, ev, g.diff["secs"])
        try:
            await msg.edit(view=None)
        except Exception:
            pass
        if res == "cancel":
            return await abort_case(channel, session.reason)
        if not any(p["seen"] for p in players.values()):
            return await abort_case(channel, "idle")

        # --- Cố vấn AI báo cáo ---
        reports = []
        for a in advisors:
            k = next(i for i, c in enumerate(case["clues"]) if c["cat"] == ROLES[a]["cat"])
            exact = random.random() < 0.6
            g.found[k] = True
            reports.append(f"🤖 **{ROLES[a]['name']} (AI)** — manh mối {k + 1}: {case['clues'][k]['full' if exact else 'partial']}"
                           f"{'' if exact else ' *(chưa chắc chắn)*'}")

        # --- Pha 2: thảo luận ---
        secs = 75
        ev2 = asyncio.Event()
        dview = DiscussView(g, ev2, secs)
        e2 = discord.Embed(title="💬 PHA 2 — THẢO LUẬN", color=0xffb84c, description=(
            f"Có **{secs} giây**. Bấm **📢 Chia sẻ phát hiện** để đăng kết quả của bạn lên bảng, rồi cùng đối chiếu hồ sơ nghi phạm.\n\n"
            f"{g.sus_text()}" + ("\n\n**Báo cáo của cố vấn:**\n" + "\n".join(reports) if reports else "")))
        f2 = await g.board_file()
        if f2:
            e2.set_image(url="attachment://bang_chung_cu.png")
        msg2 = await channel.send(embed=e2, view=dview, **({"file": f2} if f2 else {}))
        res = await wait_or_cancel(session, ev2, secs)
        try:
            await msg2.edit(view=None)
        except Exception:
            pass
        if res == "cancel":
            return await abort_case(channel, session.reason)

        # --- Pha 3: bỏ phiếu ---
        ev3 = asyncio.Event()
        vview = View(timeout=70)
        vview.add_item(VoteSelect(g, ev3))
        msg3 = await channel.send(embed=discord.Embed(title="🗳️ PHA 3 — BỎ PHIẾU", color=0xe74c3c,
                                  description="Mỗi người chọn **một** thủ phạm (60 giây). Đa số phiếu là kết luận của đội."), view=vview)
        res = await wait_or_cancel(session, ev3, 60)
        try:
            await msg3.edit(view=None)
        except Exception:
            pass
        if res == "cancel":
            return await abort_case(channel, session.reason)
        votes = {uid: p["vote"] for uid, p in players.items() if p["vote"] is not None}
        if not votes:
            return await abort_case(channel, "idle")

        # --- Kết án ---
        chief = next((p["vote"] for p in players.values() if p["role"] == "CHIEF"), None)
        pick, tally = verdict(votes, chief)
        v_ok = pick == case["culprit"]
        correct = [p for p in players.values() if p["vote"] == case["culprit"]]
        base = g.diff["base"]
        pay = reward(base, len(correct), g.humans, v_ok) if correct else 0
        cul = case["sus"][case["culprit"]]
        lines, winners = [], []
        for uid, p in players.items():
            u = bot.get_profile(uid)
            u["name"] = p["user"].name
            u["phaan_games"] = u.get("phaan_games", 0) + 1
            tag = f"{p['user'].mention} [{ROLES[p['role']]['name']}]"
            if p["vote"] is None:
                lines.append(f"💤 {tag}: không bỏ phiếu")
            elif p["vote"] != case["culprit"]:
                lines.append(f"❌ {tag}: đoán **{sus_label(case, p['vote'])}**")
            else:
                if u.get("phaan_day") != day_key():
                    u["phaan_day"], u["phaan_cnt"] = day_key(), 0
                if u["phaan_cnt"] < DAILY_CAP:
                    u["phaan_cnt"] += 1
                    u["money"] += pay
                    u["phaan_gold"] = u.get("phaan_gold", 0) + pay
                    bot.money_src[uid] = (f"Phá Án · {case['title']} · {g.diff['name']}", time.time())
                    lines.append(f"✅ {tag}: đoán đúng **+{pay:,} Vàng**")
                else:
                    lines.append(f"✅ {tag}: đoán đúng (đã hết {DAILY_CAP} vụ có thưởng hôm nay)")
                u["phaan_wins"] = u.get("phaan_wins", 0) + 1
                winners.append(p["user"].name)
        await bot.save_system()

        title = "🎉 VỤ ÁN ĐƯỢC GIẢI QUYẾT!" if v_ok else "🚨 KẾT LUẬN SAI — HUNG THỦ SA LƯỚI?"
        e = discord.Embed(title=title, color=0x2ecc71 if v_ok else 0xe74c3c, description=(
            f"Hung thủ là **{sus_label(case, case['culprit'])}** ({cul['dept']}, máu {cul['blood']}, giày {cul['shoe']}, "
            f"cao {cul['height']}, lý do: {cul['motive']}).\n"
            f"Kết luận của đội: **{sus_label(case, pick)}** ({tally.get(pick, 0)} phiếu)"
            + (f" • đoán trúng **{len(correct)}/{g.humans}** người → thưởng **x{pay / base:.2f}**" if correct else " • không ai đoán trúng")
            + "\n\n" + "\n".join(lines)))
        votes_list = [tally.get(i, 0) for i in range(len(case["sus"]))]
        fimg = None
        if HAS_PIL:
            try:
                fimg = to_file(await asyncio.to_thread(PI.case_closed, case, votes_list), "ket_an.png")
                e.set_image(url="attachment://ket_an.png")
            except Exception as ex:
                print(f"⚠️ Lỗi vẽ ảnh kết án: {ex}")
        e.set_footer(text=f"Tối đa {DAILY_CAP} vụ có thưởng mỗi ngày • gõ !phaan để mở vụ mới")
        await channel.send(embed=e, **({"file": fimg} if fimg else {}))

        log = [f"{case['title']} | {case['scene']} | Nạn nhân: {case['victim']} | Độ khó: {plain(g.diff['name'])}", "", "NGHI PHẠM:"]
        log += [plain(f"{chr(65 + i)}. {s['name']} — {s['dept']}, cao {s['height']}, giày {s['shoe']}, máu {s['blood']}, lý do {s['motive']}")
                for i, s in enumerate(case["sus"])]
        log += ["", "MANH MỐI CHÍNH XÁC:"] + [plain(f"{i + 1}. {c['label']}: {c['full']}") for i, c in enumerate(case["clues"])]
        log += ["", f"HUNG THỦ: {sus_label(case, case['culprit'])}", ""]
        for p in players.values():
            log.append(plain(f"{p['name']} [{ROLES[p['role']]['name']}] bỏ phiếu: {sus_label(case, p['vote']) if p['vote'] is not None else '-'}"))
            log += ["   " + plain(n) for n in p["notes"]]
        await channel.send("📎 **Hồ sơ vụ án** (file .txt):", file=text_file(log, "ho_so_vu_an.txt"))

        hall = bot.get_channel(bot.channel_rare)
        if hall and v_ok and winners:
            await hall.send(embed=discord.Embed(title="🕵️ BẢNG VÀNG THÁM TỬ", color=0xf1c40f,
                            description=f"**{case['title']}** • {g.diff['name']}\n**Đội phá án:** {', '.join(winners)}"))
    finally:
        bot.active_games.discard(channel.id)
        bot.hub.unregister(f"ch{channel.id}")


class PhaAnCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.command(name="phaan", aliases=["pa", "vuan", "detective"])
    async def phaan(self, ctx):
        if ctx.channel.id in self.bot.active_games:
            return await ctx.send("⚠️ Kênh này đang có một trò chơi khác diễn ra!")
        self.bot.active_games.add(ctx.channel.id)
        lobby = PhaAnLobby(self.bot, ctx.author, ctx.channel.id)
        self.bot.hub.register(f"ch{ctx.channel.id}", "Phá Án", ctx.channel.id, ctx.author.id, lobby.cancel_cb)
        lobby.message = await ctx.send(embed=lobby.build_embed(), view=lobby)


async def setup(bot):
    await bot.add_cog(PhaAnCog(bot))
