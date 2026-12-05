"""Cog JJK: menu !jjk (nút bấm), lệnh phụ, bảng xếp hạng, dọn dẹp."""
import asyncio
import io

import discord
from discord.ext import commands
from discord.ui import Button, View

from . import artgen, assets
from . import config as C
from . import store
from .characters import profile_embed
from .lobby import Lobby
from .ui import CharManageView

README_NOTE = "Fan-made, phi lợi nhuận, không liên kết với chủ sở hữu bản quyền Jujutsu Kaisen."


def help_embed():
    """Cẩm nang Chú Thuật Hồi Chiến (dùng cho !jjk huongdan và mục JJK trong !huongdan)."""
    e = discord.Embed(title="🌌 HƯỚNG DẪN CHÚ THUẬT HỒI CHIẾN", color=0x8e44ad, description=(
        "Gõ **`!jjk`** để mở menu nút bấm: Tạo phòng • Tham gia • Chọn nhân vật • Đấu với AI • BXH • Hồ sơ.\n\n"
        "**Chế độ:** Tự do (2–8 người) • 1v1 • Đấu đội 2v2/3v3/4v4 • Boss co-op (Sukuna, Mahito, Jogo). Chủ phòng bấm **Thêm Bot** để lấp chỗ trống.\n\n"
        "**Mỗi lượt (60s):** ⚔️ Đánh thường • ✨ Chiêu thức • 🛡️ Phòng thủ • 🔋 Hồi CE • 🌌 Lãnh địa. Hết giờ là bỏ lượt, 3 lượt liên tiếp bị loại.\n\n"
        "**Lãnh địa:** tốn nhiều CE, kéo dài 3 lượt, đánh tất trúng mọi kẻ địch. Chống bằng **Lãnh Địa Đơn Giản** hoặc **Phản Lãnh Địa**. "
        "Hai bên cùng mở lãnh địa thì có **xung đột**: bấm ⚡ Dồn chú lực, người mạnh nhất giữ lãnh địa.\n\n"
        "**Thưởng:** thắng/thua nhận vàng và điểm xếp hạng. Đấu một mình với AI chỉ nhận thưởng giảm và không tính điểm."))
    e.add_field(name="Lệnh", inline=False, value=(
        "`!jjk` — menu • `!jjk hoso [@người]` — hồ sơ • `!jjk bxh` — xếp hạng\n"
        "`!jjk anh <id>` — xem thẻ + GIF lãnh địa (vd `!jjk anh hakari`)\n"
        "`!jjk huongdan` — cẩm nang này • `!huy` — huỷ phòng/trận trong kênh"))
    e.set_footer(text=README_NOTE)
    return e


class MenuView(View):
    def __init__(self, cog):
        super().__init__(timeout=180)
        self.cog = cog

    @discord.ui.button(label="Tạo phòng", emoji="🏯", style=discord.ButtonStyle.success, row=0)
    async def create(self, interaction, button):
        await self.cog.create_lobby(interaction)

    @discord.ui.button(label="Tham gia phòng", emoji="➕", style=discord.ButtonStyle.primary, row=0)
    async def join(self, interaction, button):
        L = self.cog.lobbies.get(interaction.channel_id)
        if not L or L.closed:
            return await interaction.response.send_message("ℹ️ Kênh này chưa có phòng chờ. Bấm **Tạo phòng** nhé!", ephemeral=True)
        err = L.add_player(interaction.user)
        if err:
            return await interaction.response.send_message(f"⛔ {err}", ephemeral=True)
        await interaction.response.send_message(f"✅ Đã vào phòng! ({L.total()}/{L.cap()})", ephemeral=True)
        await L.refresh()

    @discord.ui.button(label="Chọn nhân vật", emoji="🧿", style=discord.ButtonStyle.primary, row=0)
    async def chars(self, interaction, button):
        j = store.get(self.cog.bot, interaction.user.id, interaction.user.name)
        e = discord.Embed(title="🧿 Nhân vật của bạn", color=0x8e44ad,
                          description=f"Đã sở hữu **{len(j['chars'])}/{len(C.CHARS)}**. Chọn một nhân vật để xem, đặt làm chính hoặc mở khoá bằng vàng.")
        await interaction.response.send_message(embed=e, view=CharManageView(self.cog.bot, interaction.user), ephemeral=True)

    @discord.ui.button(label="Đấu với AI", emoji="🤖", style=discord.ButtonStyle.danger, row=1)
    async def vs_ai(self, interaction, button):
        await self.cog.create_lobby(interaction, vs_ai=True)

    @discord.ui.button(label="Bảng xếp hạng", emoji="🏆", style=discord.ButtonStyle.secondary, row=1)
    async def lb(self, interaction, button):
        await interaction.response.send_message(embed=self.cog.leaderboard(), ephemeral=True)

    @discord.ui.button(label="Hồ sơ", emoji="📘", style=discord.ButtonStyle.secondary, row=1)
    async def prof(self, interaction, button):
        await interaction.response.send_message(embed=profile_embed(self.cog.bot, interaction.user), ephemeral=True)


class JJKCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.lobbies = {}   # channel_id -> Lobby
        self.runners = {}   # channel_id -> MatchRunner
        self.busy = set()   # user id (str) đang ở phòng/trận
        self.tasks = set()

    def spawn(self, coro):
        t = asyncio.ensure_future(coro)
        self.tasks.add(t)
        t.add_done_callback(self.tasks.discard)
        return t

    async def cog_unload(self):
        for t in list(self.tasks):
            t.cancel()

    def channel_busy(self, channel_id):
        return channel_id in self.bot.active_games or self.bot.hub.get(f"ch{channel_id}") is not None

    async def create_lobby(self, interaction, vs_ai=False):
        ch, user = interaction.channel, interaction.user
        if self.channel_busy(ch.id):
            return await interaction.response.send_message("⛔ Kênh này đang có game/phòng khác. Dùng `!huy` hoặc chọn kênh khác.", ephemeral=True)
        if str(user.id) in self.busy:
            return await interaction.response.send_message("⛔ Bạn đang ở phòng/trận khác.", ephemeral=True)
        await interaction.response.defer()
        L = Lobby(self, ch, user)
        L.register()
        err = L.add_player(user)
        if err:
            await L.cancel_cb("host")
            return await interaction.followup.send(f"⛔ {err}", ephemeral=True)
        if vs_ai:
            L.mode = "duel"
            L.add_ai()
        try:
            await L.post()
        except discord.HTTPException:
            L.release()
            return await interaction.followup.send("⛔ Bot không gửi được tin nhắn ở kênh này.", ephemeral=True)
        if vs_ai:
            err = await L.start()
            if err:
                await interaction.followup.send(f"⛔ {err}", ephemeral=True)
        else:
            self.spawn(L.watch())

    def leaderboard(self):
        rows = sorted(((u.get("name", "?"), u["jjk"]) for u in self.bot.db.values() if isinstance(u.get("jjk"), dict) and u["jjk"].get("games", 0) > 0),
                      key=lambda r: (r[1].get("points", 0), r[1].get("wins", 0)), reverse=True)[:10]
        medals = ["🥇", "🥈", "🥉"]
        txt = "\n".join(f"{medals[i] if i < 3 else f'#{i + 1}'} **{n}** — ⭐ {j['points']} • {j['wins']}W/{j['losses']}L" for i, (n, j) in enumerate(rows))
        return discord.Embed(title="🏆 BXH CHÚ THUẬT HỒI CHIẾN", description=txt or "Chưa có dữ liệu.", color=0xf1c40f)

    # ---------- lệnh ----------
    @commands.group(name="jjk", aliases=["chuthuat", "jujutsu"], invoke_without_command=True)
    async def jjk(self, ctx):
        e = discord.Embed(title="🌌 CHÚ THUẬT HỒI CHIẾN", color=0x8e44ad, description=(
            "Đấu theo lượt nhiều người: **Tự do • Đội • Boss co-op • 1v1**, có **lãnh địa** và **xung đột lãnh địa**!\n\n"
            "🏯 **Tạo phòng** — mở phòng chờ (2–8 người)\n➕ **Tham gia phòng** — vào phòng của kênh này\n"
            "🧿 **Chọn nhân vật** — xem, đặt chính, mở khoá\n🤖 **Đấu với AI** — đấu 1v1 ngay với Bot\n"
            "🏆 **Bảng xếp hạng** • 📘 **Hồ sơ**"))
        e.set_footer(text=README_NOTE)
        await ctx.send(embed=e, view=MenuView(self))

    @jjk.command(name="huongdan", aliases=["hd", "help", "luat"])
    async def huongdan(self, ctx):
        await ctx.send(embed=help_embed())

    @jjk.command(name="hoso")
    async def hoso(self, ctx, member: discord.Member = None):
        await ctx.send(embed=profile_embed(self.bot, member or ctx.author))

    @jjk.command(name="bxh", aliases=["top"])
    async def bxh(self, ctx):
        await ctx.send(embed=self.leaderboard())

    @jjk.command(name="reload", aliases=["taicauhinh"])
    async def reload(self, ctx):
        if ctx.author.id not in self.bot.admin_ids:
            return await ctx.send("⛔ Chỉ Admin bot.")
        ok, msg = C.load()
        await ctx.send(("✅ Đã nạp lại cấu hình JJK: " if ok else "⚠️ Lỗi cấu hình, giữ bản cũ: ") + msg)

    @jjk.command(name="anh", aliases=["xem", "preview"])
    async def anh(self, ctx, char_id: str = None):
        """Xem thẻ nhân vật + GIF lãnh địa tự vẽ: !jjk anh gojo"""
        if not char_id or char_id not in {**C.CHARS, **C.BOSSES}:
            ids = ", ".join(f"`{i}`" for i in C.CHARS)
            return await ctx.send(f"Dùng: `!jjk anh <id>`. Các id: {ids}")
        c = C.CHARS.get(char_id) or C.BOSSES[char_id]
        card = await artgen.run(artgen.render_char, c, None)
        files = [discord.File(io.BytesIO(card[1]), filename=card[0])] if card else []
        if c.get("domain"):
            try:
                av = await ctx.author.display_avatar.replace(size=256, format="png").read()
            except Exception:
                av = None

            class _F:  # chỉ cần vài thuộc tính để vẽ GIF lãnh địa
                char, domain, name, avatar = c, c["domain"], ctx.author.display_name, av
            g = await artgen.run(artgen.domain_cached, artgen.snap_domain(_F))
            if g:
                files.append(discord.File(io.BytesIO(g[1]), filename=g[0]))
        if not files:
            return await ctx.send("⚠️ Không vẽ được ảnh (xem log bot / cài Pillow).")
        await ctx.send(f"🖼️ **{c['name']}**", files=files)

    _KIND_HELP = "`lanhdia` (GIF lãnh địa) • `chieu` (GIF chiêu) • `anh` (ảnh to) • `thumb` (ảnh nhỏ)"

    @jjk.command(name="setgif", aliases=["themgif"])
    async def setgif(self, ctx, kind: str = None, key: str = None, link: str = None):
        """Admin: !jjk setgif lanhdia hakari https://klipy.com/gifs/hakari-hakari-kinji"""
        if ctx.author.id not in self.bot.admin_ids:
            return await ctx.send("⛔ Chỉ Admin bot.")
        if not (kind and key and link):
            return await ctx.send(f"Dùng: `!jjk setgif <loại> <id> <link>`\nLoại: {self._KIND_HELP}\nLink: GIF trực tiếp (https) hoặc trang `klipy.com/gifs/...` (cần `KLIPY_API_KEY`).")
        ok, msg = assets.set_asset(kind.lower(), key, link)
        await ctx.send(("✅ " if ok else "⛔ ") + msg)

    @jjk.command(name="xoagif", aliases=["delgif"])
    async def xoagif(self, ctx, kind: str = None, key: str = None):
        """Admin: gỡ link ảnh/GIF: !jjk xoagif lanhdia hakari"""
        if ctx.author.id not in self.bot.admin_ids:
            return await ctx.send("⛔ Chỉ Admin bot.")
        if not (kind and key):
            return await ctx.send(f"Dùng: `!jjk xoagif <loại> <id>`\nLoại: {self._KIND_HELP}")
        ok, msg = assets.del_asset(kind.lower(), key)
        await ctx.send(("✅ " if ok else "⛔ ") + msg)

    @commands.Cog.listener()
    async def on_message(self, message):
        if message.author.bot:
            return
        r = self.runners.get(message.channel.id)
        if r:
            r.note_chat()

    @commands.Cog.listener()
    async def on_member_remove(self, member):
        uid = str(member.id)
        for r in list(self.runners.values()):
            f = r.match.by_uid(uid)
            if f and f.alive:
                r.player_leave(f)
        for L in list(self.lobbies.values()):
            if uid in L.players and uid != L.host_id:
                L.players.pop(uid, None)
                self.busy.discard(uid)
                await L.refresh()


async def setup(bot):
    await bot.add_cog(JJKCog(bot))
