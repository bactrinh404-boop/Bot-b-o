"""
game_hub.py — Trung tâm quản lý trò chơi (extension mới)

Lệnh:
  !trochoi            — Menu liệt kê toàn bộ trò chơi, bấm chọn để xem cách chơi (alias: !games, !danhsachgame)
  !huy                — Huỷ ván/sảnh chờ đang mở trong kênh (alias: !huytrochoi, !cancel)
                        Ai được huỷ: người mở ván, Admin bot, hoặc người có quyền Quản lý tin nhắn.

Quy tắc tự huỷ: sảnh chờ / ván nào 5 phút không ai thao tác sẽ tự đóng (IDLE_TIMEOUT).
"""
import asyncio
import time

import discord
from discord.ext import commands
from discord.ui import View, Select

IDLE_TIMEOUT = 300  # 5 phút không ai chơi → tự huỷ


class Session:
    """Một ván/sảnh chờ đang mở. `cancel_cb(reason)` là hàm async dọn dẹp riêng của từng game."""

    def __init__(self, key, game, channel_id, host_id, cancel_cb=None):
        self.key = key
        self.game = game
        self.channel_id = channel_id
        self.host_id = host_id
        self.cancel_cb = cancel_cb
        self.cancel_event = asyncio.Event()  # game đang chạy vòng lặp có thể chờ event này
        self.cancelled = False
        self.reason = None
        self.started = time.time()


class GameHub:
    def __init__(self):
        self.sessions = {}

    def register(self, key, game, channel_id, host_id, cancel_cb=None):
        s = Session(key, game, channel_id, host_id, cancel_cb)
        self.sessions[key] = s
        return s

    def get(self, key):
        return self.sessions.get(key)

    def unregister(self, key):
        s = self.sessions.pop(key, None)
        if s is not None and getattr(s, "room", None) is not None:
            asyncio.ensure_future(close_room(s.room))  # phòng riêng: khoá + lưu trữ sau ít phút

    def move(self, active_games, old_channel_id, room):
        """Chuyển ván từ kênh sảnh sang phòng riêng: !huy gõ trong phòng vẫn huỷ được, kênh sảnh được trả tự do."""
        s = self.sessions.pop(f"ch{old_channel_id}", None)
        if s is None or room.id == old_channel_id:
            if s is not None:
                self.sessions[s.key] = s
            return
        s.key, s.channel_id, s.room = f"ch{room.id}", room.id, room
        self.sessions[s.key] = s
        active_games.discard(old_channel_id)
        active_games.add(room.id)

    def in_channel(self, channel_id):
        return [s for s in self.sessions.values() if s.channel_id == channel_id]

    async def cancel(self, key, reason="admin"):
        """Đánh dấu huỷ + báo cho game. Trả về True nếu có ván để huỷ."""
        s = self.sessions.get(key)
        if s is None or s.cancelled:
            return False
        s.cancelled = True
        s.reason = reason
        s.cancel_event.set()
        if s.cancel_cb:
            try:
                await s.cancel_cb(reason)
            except Exception as e:
                print(f"⚠️ Lỗi khi huỷ {s.game}: {e}")
        return True


async def wait_or_cancel(session, event, timeout):
    """Chờ `event` (vd. mọi người đã chọn xong) nhưng thoát ngay nếu ván bị huỷ.
    Trả về: "done" | "timeout" | "cancel"."""
    ev_t = asyncio.ensure_future(event.wait())
    can_t = asyncio.ensure_future(session.cancel_event.wait()) if session else None
    waiters = {ev_t} | ({can_t} if can_t else set())
    try:
        done, _ = await asyncio.wait(waiters, timeout=timeout, return_when=asyncio.FIRST_COMPLETED)
    finally:
        for t in waiters:
            if not t.done():
                t.cancel()
    if can_t is not None and can_t in done:
        return "cancel"
    if ev_t in done:
        return "done"
    return "timeout"


async def wait_message_or_cancel(bot, session, check, timeout):
    """Chờ 1 tin nhắn thỏa `check`, thoát ngay nếu ván bị huỷ.
    Trả về (message | None, "ok" | "idle" | "cancel")."""
    msg_t = asyncio.ensure_future(bot.wait_for("message", check=check, timeout=timeout))
    can_t = asyncio.ensure_future(session.cancel_event.wait())
    try:
        done, _ = await asyncio.wait({msg_t, can_t}, return_when=asyncio.FIRST_COMPLETED)
    finally:
        for t in (msg_t, can_t):
            if not t.done():
                t.cancel()
    if can_t in done:
        return None, "cancel"
    try:
        return msg_t.result(), "ok"
    except asyncio.TimeoutError:
        return None, "idle"


# ==========================================
# PHÒNG RIÊNG (luồng riêng tư) cho mọi game
# ==========================================
async def make_room(channel, name, user_ids):
    """Tạo luồng riêng tư cho ván và thêm người chơi. Thiếu quyền → thử luồng công khai → cuối cùng dùng chính kênh cũ."""
    if not isinstance(channel, discord.TextChannel):  # đã ở trong luồng/DM thì không lồng thêm
        return channel
    # Luồng kế thừa quyền kênh cha: nếu @everyone bị tắt "Gửi tin trong luồng" thì người chơi vào được nhưng không chat được.
    # Kênh riêng có quyền gán thẳng cho từng người nên luôn chat được → thử trước, thiếu Manage Channels thì rơi xuống luồng.
    guild = channel.guild
    ow = {guild.default_role: discord.PermissionOverwrite(view_channel=False),
          guild.me: discord.PermissionOverwrite(view_channel=True, send_messages=True, embed_links=True,
                                                attach_files=True, read_message_history=True)}
    for uid in user_ids:
        m = guild.get_member(uid)
        if m is None:
            try:
                m = await guild.fetch_member(uid)
            except discord.HTTPException:
                continue
        ow[m] = discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True)
    try:
        return await guild.create_text_channel(name[:90], category=channel.category, overwrites=ow,
                                               reason="Phòng game riêng")
    except (discord.Forbidden, discord.HTTPException):
        pass
    for kind, extra in ((discord.ChannelType.private_thread, {"invitable": False}),
                        (discord.ChannelType.public_thread, {})):
        try:
            th = await channel.create_thread(name=name[:90], type=kind, auto_archive_duration=60,
                                             reason="Phòng game riêng", **extra)
        except (discord.Forbidden, discord.HTTPException):
            continue
        for uid in user_ids:
            try:
                await th.add_user(discord.Object(id=uid))
            except discord.HTTPException:
                pass
        return th
    return channel


async def close_room(room, delay=180):
    """Sau khi ván xong vài phút thì xoá phòng riêng (luồng). Không xoá được (thiếu quyền Manage Threads) thì khoá + lưu trữ."""
    await asyncio.sleep(delay)
    try:
        await room.delete(reason="Hết ván")
        return
    except discord.NotFound:
        return
    except discord.HTTPException:
        pass
    for kw in ({"archived": True, "locked": True}, {"archived": True}):
        try:
            await room.edit(**kw)
            return
        except discord.HTTPException:
            continue


async def enter_room(bot, channel, name, players):
    """Dùng lúc bấm Bắt đầu: mở phòng riêng cho các người chơi thật trong `players` (key = user id, bot AI có id âm/không phải số dương).
    Trả về (room, lời_nhắn) — lời nhắn rỗng nếu không tách được phòng."""
    ids = [k for k in players if isinstance(k, int) and k > 0]
    room = await make_room(channel, name, ids)
    if room.id == channel.id:
        return channel, ""
    bot.hub.move(bot.active_games, channel.id, room)
    return room, f"\n🚪 **Phòng riêng:** {room.mention} — vào đó để chơi!"


# ==========================================
# DANH SÁCH TRÒ CHƠI (dùng cho menu !trochoi)
# ==========================================
GAMES = {
    "daichien": ("⚔️", "Đại Chiến Thế Giới I", "!daichien", "3–9 người",
                 "Ma Sói thời chiến: 9 quốc gia, 6 chức vụ, Gián điệp nằm vùng, bỏ phiếu ban ngày."),
    "cuopnganhang": ("🏦", "Cướp Ngân Hàng", "!cuopnganhang", "1–8 người",
                     "8 mục tiêu (có Hầm Đen 6 sao, Hầm Thiên Hà 7 sao & Hầm Vĩnh Cửu 8 sao với Luật Hầm mỗi chặng), 5 chặng đột nhập (độ khó cao + hầm lớn có thêm chặng phụ → 6 chặng, Siêu Ác Mộng ở Hầm Vĩnh Cửu có tới 7 chặng, chặng 6/7 có thưởng vàng thêm), 29 chuyên môn (mua bằng Vàng hoặc làm nhiệm vụ), nhiều trang bị hỗ trợ, chọn ĐỘ KHÓ (Dễ → Siêu Ác Mộng), cú twist chia đều hay phản bội."),
    "duangua": ("🏇", "Đua Ngựa", "!duangua", "Nhiều người",
                "6 ngựa mỗi cuộc, mỗi con một tỉ lệ ăn. Sảnh cược mở 1 giờ, cược tối đa 100M/người, chơi game khác song song. Người thường mở 1 cuộc/2 giờ."),
    "xidach": ("🃏", "Xì Dách", "!xidach <cược>", "1 người",
               "Đấu bài với nhà cái, 21 điểm. Cược nhỏ nhất 10k."),
    "daovang": ("⛏️", "Đào Vàng", "!daovang <cược> [số mìn]", "1 người",
                "Lưới 4x5, đào ô an toàn để tăng hệ số, rút tiền bất cứ lúc nào."),
    "taixiu": ("🎲", "Tài Xỉu", "!taixiu <cược> <tai|xiu>", "1 người",
               "Lắc 3 xúc xắc: 11–17 là Tài, 4–10 là Xỉu. Ra bộ ba (bão) nhà cái ăn hết."),
    "quayhu": ("🎰", "Quay Hũ", "!quayhu <cược>", "1 người",
               "Quay 3 cuộn biểu tượng. Ba 7️⃣ trúng Jackpot x100!"),
    "doanso": ("🔢", "Đoán Số", "!doanso <cược>", "1 người",
               "Bot nghĩ một số từ 1–100, bạn có 6 lượt đoán. Đoán càng nhanh thưởng càng lớn."),
    "thucung": ("🐾", "Nuôi Thú Cưng & Thám Hiểm", "!thucung", "1 người (có chợ bán thú)",
                "Mua trứng → ấp thú (Thường → Thần Thoại) → cho ăn lên cấp (50, **+25 cấp mỗi ★**) → cử đi thám hiểm lấy vàng hoặc `!santhu`.\n"
                "Có thời tiết chung server, thú Giới Hạn, lai tạo, phụ kiện, nâng sao, chợ thú, nhiệm vụ, đội 3 thú đánh ải/boss/PvP và sự kiện theo mùa. "
                "Muốn kiếm đồ xịn: `!kiemdo`, kiếm thú xịn: `!kiempet` (hướng dẫn có ảnh); chuồng đầy có `!tui`. Bấm ▶ để xem các lệnh."),
    "phaan": ("🕵️", "Phá Án", "!phaan", "1–8 người",
              "Cả đội phe thiện điều tra 5 manh mối (mỗi vai đọc chính xác một loại), thảo luận rồi bỏ phiếu chọn thủ phạm. "
              "Càng nhiều người đoán trúng, thưởng càng cao."),
}


# Lệnh phụ của từng game (hiện thêm ở menu chi tiết + !trochoi). Thêm game mới có lệnh phụ chỉ cần thêm vào đây.
GAME_EXTRA = {
    "thucung": [
        ("!thucung", "mở chuồng: mua trứng, cho ăn, thám hiểm, nâng cấp, chợ  *(alias: !pet, !pets, !tc)*"),
        ("!chothu", "mở thẳng Chợ Thú — xem & mua thú người khác rao bán  *(alias: !petmarket, !chopet)*"),
        ("!banthu <số #> <giá>", "đăng bán nhanh, vd `!banthu 3 50m` (thuế chợ 5%)  *(alias: !sellpet)*"),
        ("!xem <số #> [@người]", "xem thẻ thú để khoe (có danh hiệu, thanh XP)  *(alias: !thexem, !petcard)*"),
        ("!santhu [số #]", "đi săn nhanh (hồi 30 giây): vàng + XP, có thể rơi Bánh Quy/phụ kiện/Trứng Bạc  *(alias: !hunt)*"),
        ("!mac <số #> <mã phụ kiện>", "mặc phụ kiện cho thú  *(alias: !wear)*"),
        ("!thao <số #> <hat|back|aura>", "tháo phụ kiện khỏi thú  *(alias: !unwear)*"),
        ("!nangsao <số #>", "hiến thú trùng loài để thêm ★ (+10% vàng, +25 cấp tối đa/sao)  *(alias: !starup)*"),
        ("!ghep [mã phụ kiện]", "ghép 3 món trùng thành bản ✦ (+30% chỉ số)  *(alias: !merge)*"),
        ("!nhiemvu", "nhiệm vụ ngày/tuần, xong được trả vàng  *(alias: !quest, !nv)*"),
        ("!bosuutap", "bộ sưu tập thú, nhận thưởng khi đủ bộ  *(alias: !zoo, !bst)*"),
        ("!toppet", "bảng xếp hạng thú cưng, gồm Lực chiến đội và Thắng PvP  *(alias: !xephangpet, !petrank)*"),
        ("!chiso [số #] [@người]", "không ghi số: bảng ảnh chỉ số TẤT CẢ thú (HP, ATK, DEF, SPD, chí mạng, né, vai trò); ghi số: thẻ chi tiết một thú  *(alias: !stats, !thongso)*"),
        ("!danhquai", "đánh quái ngẫu nhiên bằng đội hình (hồi 30 giây): thắng được vàng + XP cho cả đội, trận diễn ra từng vòng có ảnh trong chat, thắng liên tiếp có chuỗi 🔥 +10% vàng/trận  *(alias: !quai, !dq, !monster)*"),
        ("!daupet", "đội 3 thú: đánh ải (10 lượt/ngày), Boss ngày  *(alias: !arena, !dau)*"),
        ("!doihinh <số #> [số #] [số #]", "chọn đội 1–3 thú, thú đầu đứng tuyến đầu (xếp Rùa 🛡️ lên đầu); đủ 3 thú cùng hệ +15%, 3 hệ khác nhau +10%  *(alias: !team)*"),
        ("!thachdau @người", "đánh giao hữu với đội của người khác, không cược vàng, trận diễn ra từng vòng có ảnh trong chat  *(alias: !duel)*"),
        ("!thanhtuu", "thành tựu thú cưng, đạt mốc nhận vàng + phụ kiện  *(alias: !thanhtich, !ach)*"),
        ("!phukien", "cửa hàng phụ kiện cho thú  *(alias: !shopphukien, !petgear)*"),
        ("!kiemdo", "hướng dẫn kiếm đồ xịn có ảnh: nguồn đồ, món mạnh nhất, bản ✦, các bộ  *(alias: !dohay)*"),
        ("!kiempet", "hướng dẫn kiếm thú xịn có ảnh: trứng nào ra gì, Thần Thoại, Giới Hạn (vùng + thời tiết), sự kiện, mảnh  *(alias: !petxin)*"),
        ("!tui", "túi chứa thú (có ảnh): chuồng đầy thì thú mới tự vào đây  *(alias: !bag, !tuithu)*"),
        ("!cattui <số #> [số #...]", "cất thú từ chuồng vào túi  *(alias: !catthu)*"),
        ("!laytui <số #> [số #...]", "đưa thú từ túi ra chuồng  *(alias: !lamthu)*"),
    ],
}


def extra_lines(code):
    return "\n".join(f"• `{c}` — {d}" for c, d in GAME_EXTRA.get(code, []))


CMDS_PER_PAGE = 5   # số lệnh phụ mỗi trang của menu chi tiết


class PageView(View):
    """Nhiều embed, lật bằng ◀ ▶ (dùng cho hướng dẫn dài)."""
    def __init__(self, embeds):
        super().__init__(timeout=300)
        self.embeds, self.i = embeds, 0
        self.sync()

    def sync(self):
        self.back.disabled, self.fwd.disabled = self.i == 0, self.i == len(self.embeds) - 1
        self.embeds[self.i].set_footer(text=f"Trang {self.i + 1}/{len(self.embeds)}")

    async def go(self, interaction, step):
        self.i += step
        self.sync()
        await interaction.response.edit_message(embed=self.embeds[self.i], view=self)

    @discord.ui.button(label="◀ Trước", style=discord.ButtonStyle.secondary)
    async def back(self, interaction, button):
        await self.go(interaction, -1)

    @discord.ui.button(label="Sau ▶", style=discord.ButtonStyle.secondary)
    async def fwd(self, interaction, button):
        await self.go(interaction, 1)


class GameSelect(Select):
    def __init__(self):
        opts = [discord.SelectOption(label=name, value=code, emoji=emo, description=f"{cmd} • {who}"[:95])
                for code, (emo, name, cmd, who, _) in GAMES.items()]
        super().__init__(placeholder="🎮 Chọn một trò chơi để xem cách chơi...", options=opts)

    async def callback(self, interaction: discord.Interaction):
        emo, name, cmd, who, desc = GAMES[self.values[0]]
        first = discord.Embed(title=f"{emo} {name}", color=0x3498db, description=(
            f"{desc}\n\n**Lệnh mở game:** `{cmd}`\n**Số người:** {who}\n"
            f"**Huỷ giữa chừng:** `!huy` • Không ai chơi **5 phút** thì game tự đóng."))
        ex = [x for x in extra_lines(self.values[0]).split("\n") if x]
        embeds = [first] + [discord.Embed(title=f"{emo} {name} — lệnh", color=0x3498db, description="\n".join(ex[i:i + CMDS_PER_PAGE]))
                            for i in range(0, len(ex), CMDS_PER_PAGE)]
        if len(embeds) == 1:
            return await interaction.response.send_message(embed=first, ephemeral=True)
        view = PageView(embeds)
        await interaction.response.send_message(embed=embeds[0], view=view, ephemeral=True)


class GameMenuView(View):
    def __init__(self):
        super().__init__(timeout=120)
        self.add_item(GameSelect())


class HubCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.command(name="trochoi", aliases=["games", "danhsachgame", "gamelist"])
    async def trochoi(self, ctx):
        lines = []
        for code, (emo, name, cmd, who, _) in GAMES.items():
            lines.append(f"{emo} **{name}** — `{cmd}` *({who})*")
            if code in GAME_EXTRA:  # lệnh phụ gọn trên 1 dòng
                lines.append("　└ " + " • ".join(f"`{c.split()[0]}`" for c, _ in GAME_EXTRA[code][1:]))
        running = self.bot.hub.in_channel(ctx.channel.id)
        extra = ""
        if running:
            extra = "\n\n🔴 **Đang mở trong kênh này:** " + ", ".join(s.game for s in running) + " — gõ `!huy` để đóng."
        e = discord.Embed(title="🎮 DANH SÁCH TRÒ CHƠI", color=0x2ecc71,
                          description="\n".join(lines) + extra)
        e.set_footer(text="Chọn game ở menu để xem chi tiết • !huy để huỷ ván • !diemdanh nhận vàng mỗi ngày")
        await ctx.send(embed=e, view=GameMenuView())

    @commands.command(name="huy", aliases=["huytrochoi", "cancel", "dongvan"])
    async def huy(self, ctx):
        sessions = self.bot.hub.in_channel(ctx.channel.id)
        if not sessions:
            return await ctx.send("ℹ️ Kênh này không có ván hay sảnh chờ nào đang mở.")

        perms = ctx.channel.permissions_for(ctx.author)
        is_mod = ctx.author.id in self.bot.admin_ids or perms.manage_messages or perms.administrator
        allowed = [s for s in sessions if is_mod or s.host_id == ctx.author.id]
        if not allowed:
            return await ctx.send("⛔ Chỉ người mở ván, Admin hoặc người có quyền Quản lý tin nhắn mới được huỷ.")

        names = []
        for s in allowed:
            if await self.bot.hub.cancel(s.key, reason="host"):
                names.append(s.game)
        if names:
            await ctx.send(f"🛑 Đã huỷ: **{', '.join(names)}**.")
        else:
            await ctx.send("ℹ️ Ván này đang được huỷ rồi.")


# Game mới tự nạp ở đây để không phải sửa danh sách extension trong main.py
NEW_GAME_MODULES = ("pet_game", "phaan_game", "guide")


async def setup(bot):
    if not hasattr(bot, "hub"):
        bot.hub = GameHub()
    await bot.add_cog(HubCog(bot))
    for ext in NEW_GAME_MODULES:
        try:
            await bot.load_extension(ext)
            print(f"✅ Đã kích hoạt module: {ext}.py")
        except commands.ExtensionAlreadyLoaded:
            pass
        except Exception as e:
            print(f"⚠️ Lỗi khi load {ext}: {e}")
