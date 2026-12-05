"""Phòng chờ (lobby) + bộ điều phối trận (MatchRunner). Mỗi kênh một phòng/trận, chạy độc lập."""
import asyncio
import io
import random
import time

import discord
from discord.ui import Button, Select, View

from game_hub import make_room, wait_or_cancel

from . import artgen, assets, domain, store, ui
from . import config as C
from .battle import Match
from .characters import make_fighter

TEAM_NAME = {0: "🟦 Đội Xanh", 1: "🟥 Đội Đỏ"}


class RunAbort(Exception):
    pass


KEEP = object()  # edit(): giữ nguyên tệp đính kèm hiện có (không xoá, không thay)


def _files(files):
    return [discord.File(io.BytesIO(b), filename=n) for n, b in (files or [])]


def assign_teams(entries):
    n = len(entries)
    cap = n // 2
    t = [[], []]
    for e in entries:
        if e["team"] in (0, 1) and len(t[e["team"]]) < cap:
            t[e["team"]].append(e)
    placed = {id(x) for side in t for x in side}
    rest = [e for e in entries if id(e) not in placed]
    random.shuffle(rest)
    for e in rest:
        t[0 if len(t[0]) <= len(t[1]) else 1].append(e)
    for i, side in enumerate(t):
        for e in side:
            e["team_final"] = i


# ==========================================================
# LOBBY
# ==========================================================
class Lobby:
    def __init__(self, cog, channel, host):
        self.cog, self.bot, self.channel = cog, cog.bot, channel
        self.host_id = str(host.id)
        self.host_name = host.display_name
        self.mode = "ffa"
        self.boss = next(iter(C.BOSSES), None)
        self.players = {}   # uid -> {"name","char","team","user"}
        self.ais = []       # {"uid","name","char","team"}
        self.message = None
        self.last = time.time()
        self.closed = False
        self.started = False
        self.session = None
        self.key = f"ch{channel.id}"
        self._ai_n = 0

    # ---------- tiện ích ----------
    def touch(self):
        self.last = time.time()

    def total(self):
        return len(self.players) + len(self.ais)

    def cap(self):
        return min(C.bal("lobby.max_players", 8), C.bal(f"modes.{self.mode}.max", 8))

    def taken(self):
        return {p["char"] for p in self.players.values()} | {a["char"] for a in self.ais}

    def free_char(self, owned):
        if C.bal("same_character", True):
            return None
        return [c for c in owned if c not in self.taken()]

    def add_player(self, user):
        uid = str(user.id)
        if uid in self.players:
            return "Bạn đã ở trong phòng."
        if uid in self.cog.busy:
            return "Bạn đang ở phòng/trận khác."
        if self.total() >= self.cap():
            return f"Phòng đã đủ {self.cap()} người."
        j = store.get(self.bot, user.id, user.name)
        cid = j["selected"]
        free = self.free_char(list(j["chars"]))
        if free is not None:
            if not free:
                return "Mọi nhân vật bạn có đều bị chọn rồi (phòng bắt buộc nhân vật khác nhau)."
            if cid in self.taken():
                cid = free[0]
        self.players[uid] = {"name": user.display_name, "char": cid, "team": None, "user": user}
        self.cog.busy.add(uid)
        self.touch()
        return None

    def add_ai(self):
        if self.total() >= self.cap():
            return f"Phòng đã đủ {self.cap()} người."
        pool = list(C.CHARS)
        if not C.bal("same_character", True):
            pool = [c for c in pool if c not in self.taken()]
            if not pool:
                return "Hết nhân vật khác nhau cho Bot."
        self._ai_n += 1
        cid = random.choice(pool)
        self.ais.append({"uid": f"ai{self._ai_n}", "name": f"Bot {self._ai_n}", "char": cid, "team": None})
        self.touch()
        return None

    # ---------- hiển thị ----------
    def embed(self):
        mi = C.bal(f"modes.{self.mode}", {"name": self.mode, "emoji": "⚔️", "desc": ""})
        e = discord.Embed(title=f"🏯 PHÒNG CHỜ CHÚ THUẬT — {mi['emoji']} {mi['name']}", color=0x8e44ad)
        e.description = f"{mi.get('desc', '')}\nChủ phòng: **{self.host_name}** • Tối đa **{self.cap()}** người."
        lines = []
        for uid, p in self.players.items():
            c = C.CHARS[p["char"]]
            team = ""
            if self.mode == "team":
                team = f" — {TEAM_NAME.get(p['team'], '🎲 Tự động')}"
            crown = "👑 " if uid == self.host_id else "👤 "
            lvl = store.get(self.bot, uid)["chars"].get(p["char"], {}).get("level", 1)
            lines.append(f"{crown}**{p['name']}** — {c['emoji']} {c['name']} (Lv {lvl}){team}")
        for a in self.ais:
            c = C.CHARS[a["char"]]
            team = f" — {TEAM_NAME.get(a['team'], '🎲 Tự động')}" if self.mode == "team" else ""
            lines.append(f"🤖 **{a['name']}** — {c['emoji']} {c['name']}{team}")
        e.add_field(name=f"Người chơi ({self.total()}/{self.cap()})", value="\n".join(lines) or "—", inline=False)
        if self.mode == "boss" and self.boss:
            b = C.BOSSES[self.boss]
            e.add_field(name="👹 Boss", value=f"{b['emoji']} **{b['name']}**", inline=False)
        mn = C.bal(f"modes.{self.mode}.min", 2)
        e.set_footer(text=f"Cần tối thiểu {mn} người • Phòng tự huỷ sau {C.bal('lobby.idle_seconds', 300) // 60} phút không hoạt động")
        return e

    def view(self):
        return LobbyView(self)

    async def refresh(self):
        if self.closed or not self.message:
            return
        try:
            await self.message.edit(embed=self.embed(), view=self.view())
        except discord.NotFound:
            self.message = await self.channel.send(embed=self.embed(), view=self.view())
        except discord.HTTPException as e:
            print(f"⚠️ JJK lobby refresh: {e}")

    async def post(self):
        self.message = await self.channel.send(embed=self.embed(), view=self.view())

    # ---------- vòng đời ----------
    def register(self):
        self.session = self.cog.bot.hub.register(self.key, "Chú Thuật Hồi Chiến", self.channel.id, int(self.host_id), self.cancel_cb)
        self.cog.bot.active_games.add(self.channel.id)
        self.cog.lobbies[self.channel.id] = self

    def release(self, keep_hub=False):
        self.closed = True
        self.cog.lobbies.pop(self.channel.id, None)
        for uid in list(self.players):
            self.cog.busy.discard(uid)
        if not keep_hub:
            self.cog.bot.hub.unregister(self.key)
            self.cog.bot.active_games.discard(self.channel.id)

    async def cancel_cb(self, reason="host"):
        if self.closed or self.started:
            return
        self.release()
        txt = {"idle": "🕒 Phòng bị huỷ vì không bắt đầu / không ai thao tác trong 5 phút.",
               "host": "🛑 Phòng đã bị huỷ.", "admin": "🛑 Phòng bị Admin huỷ."}.get(reason, "🛑 Phòng đã bị huỷ.")
        try:
            if self.message:
                await self.message.edit(embed=discord.Embed(title="🏯 Phòng Chú Thuật", description=txt, color=0x7f8c8d), view=None)
            if reason == "idle":
                await self.channel.send(txt)
        except discord.HTTPException:
            pass

    async def watch(self):
        idle = C.bal("lobby.idle_seconds", 300)
        while not self.closed and not self.started:
            await asyncio.sleep(10)
            if time.time() - self.last >= idle:
                await self.cog.bot.hub.cancel(self.key, "idle")
                if not self.closed:
                    await self.cancel_cb("idle")
                return

    def problems(self):
        mi = C.bal(f"modes.{self.mode}", {})
        n = self.total()
        if n < mi.get("min", 2):
            return f"Cần ít nhất {mi.get('min', 2)} người (bấm ➕ Thêm Bot để chơi một mình)."
        if self.mode == "team" and n % 2:
            return "Đấu đội cần số người chẵn (4, 6 hoặc 8)."
        if self.mode == "duel" and n != 2:
            return "Đấu 1v1 cần đúng 2 người."
        if self.mode == "boss" and not self.boss:
            return "Chưa có boss nào trong characters.json."
        return None

    async def _avatars(self):
        """Tải avatar (PNG 256px) của mọi người chơi song song; lỗi/chậm thì người đó dùng ký hiệu nhân vật."""
        async def one(uid, p):
            try:
                return uid, await asyncio.wait_for(p["user"].display_avatar.replace(size=256, format="png").read(), 4)
            except Exception:
                return uid, None
        return dict(await asyncio.gather(*(one(u, p) for u, p in self.players.items())))

    async def start(self):
        err = self.problems()
        if err:
            return err
        self.started = True
        entries = [{"uid": u, "name": p["name"], "char": p["char"], "team": p["team"], "ai": False} for u, p in self.players.items()]
        entries += [{"uid": a["uid"], "name": a["name"], "char": a["char"], "team": a["team"], "ai": True} for a in self.ais]
        humans_lv = [store.get(self.bot, e["uid"])["chars"].get(e["char"], {}).get("level", 1) for e in entries if not e["ai"]]
        ai_lv = max(1, round(sum(humans_lv) / len(humans_lv))) if humans_lv else 1
        avatars = await self._avatars() if artgen.enabled() else {}
        fighters = []
        if self.mode == "team":
            assign_teams(entries)
        for i, e in enumerate(entries):
            lv = ai_lv if e["ai"] else store.get(self.bot, e["uid"])["chars"].get(e["char"], {}).get("level", 1)
            team = e["team_final"] if self.mode == "team" else (0 if self.mode == "boss" else i)
            fighters.append(make_fighter(e["uid"], e["name"], e["char"], team, lv, is_ai=e["ai"]))
            fighters[-1].avatar = avatars.get(e["uid"])
        if self.mode == "boss":
            b = C.BOSSES[self.boss]
            hm = C.bal("boss.hp_base", 0.25) + C.bal("boss.hp_per_player", 0.2) * len(entries)
            fighters.append(make_fighter("boss", b["name"], self.boss, 1, 1, is_ai=True, boss=True, hp_mult=hm))
        match = Match(fighters, self.mode)
        humans = list(self.players)
        self.release(keep_hub=True)
        channel, message = self.channel, self.message
        room = await make_room(channel, "chu-thuat-hoi-chien", [int(u) for u in humans])
        if room.id != channel.id:
            try:  # bảng trận nằm trong phòng riêng; tin sảnh chỉ còn lối dẫn vào
                message = await room.send(embed=discord.Embed(title="🔔 Chuẩn bị trận đấu...", color=0x8e44ad))
                await self.message.edit(embed=discord.Embed(title="🏯 Phòng Chú Thuật", color=0x8e44ad,
                                                            description=f"▶️ Trận đã bắt đầu tại {room.mention}"), view=None)
                self.bot.hub.move(self.bot.active_games, channel.id, room)
                channel = room
            except discord.HTTPException:
                message = self.message
        runner = MatchRunner(self.cog, channel, message, match, self.session, humans)
        self.cog.runners[channel.id] = runner
        self.session.cancel_cb = runner.cancel_cb
        for u in humans:
            self.cog.busy.add(u)
        self.cog.spawn(runner.run())
        return None


class LobbyView(View):
    def __init__(self, lobby):
        super().__init__(timeout=None)
        self.lobby = lobby
        self.add_item(ModeSelect(lobby))
        if lobby.mode == "team":
            self.add_item(TeamSelect())
        elif lobby.mode == "boss":
            self.add_item(BossSelect(lobby))

    async def _done(self, interaction, msg=None):
        self.lobby.touch()
        await interaction.response.edit_message(embed=self.lobby.embed(), view=self.lobby.view())
        self.stop()
        if msg:
            await interaction.followup.send(msg, ephemeral=True)

    @discord.ui.button(label="Tham gia", emoji="➕", style=discord.ButtonStyle.success, row=0)
    async def join(self, interaction, button):
        err = self.lobby.add_player(interaction.user)
        if err:
            return await interaction.response.send_message(f"⛔ {err}", ephemeral=True)
        await self._done(interaction)

    @discord.ui.button(label="Rời phòng", emoji="🚪", style=discord.ButtonStyle.secondary, row=0)
    async def leave(self, interaction, button):
        uid = str(interaction.user.id)
        L = self.lobby
        if uid not in L.players:
            return await interaction.response.send_message("Bạn không ở trong phòng.", ephemeral=True)
        if uid == L.host_id:
            await interaction.response.defer()
            await self.lobby.cog.bot.hub.cancel(L.key, "host")
            return
        L.players.pop(uid)
        L.cog.busy.discard(uid)
        await self._done(interaction)

    @discord.ui.button(label="Đổi nhân vật", emoji="🧿", style=discord.ButtonStyle.primary, row=0)
    async def pick(self, interaction, button):
        uid = str(interaction.user.id)
        if uid not in self.lobby.players:
            return await interaction.response.send_message("Hãy bấm **Tham gia** trước.", ephemeral=True)
        v = View(timeout=60)
        v.add_item(LobbyCharSelect(self.lobby, interaction.user))
        await interaction.response.send_message("Chọn nhân vật cho trận này:", view=v, ephemeral=True)

    @discord.ui.button(label="Thêm Bot", emoji="🤖", style=discord.ButtonStyle.secondary, row=0)
    async def addbot(self, interaction, button):
        if str(interaction.user.id) != self.lobby.host_id:
            return await interaction.response.send_message("⛔ Chỉ chủ phòng thêm Bot.", ephemeral=True)
        err = self.lobby.add_ai()
        if err:
            return await interaction.response.send_message(f"⛔ {err}", ephemeral=True)
        await self._done(interaction)

    @discord.ui.button(label="Bắt đầu", emoji="▶️", style=discord.ButtonStyle.danger, row=0)
    async def start(self, interaction, button):
        if str(interaction.user.id) != self.lobby.host_id:
            return await interaction.response.send_message("⛔ Chỉ chủ phòng bấm Bắt đầu.", ephemeral=True)
        err = self.lobby.problems()
        if err:
            return await interaction.response.send_message(f"⛔ {err}", ephemeral=True)
        await interaction.response.defer()
        err = await self.lobby.start()
        if err:
            await interaction.followup.send(f"⛔ {err}", ephemeral=True)
        self.stop()

    @discord.ui.button(label="Huỷ phòng", emoji="🛑", style=discord.ButtonStyle.secondary, row=3)
    async def cancel(self, interaction, button):
        L = self.lobby
        perms = interaction.channel.permissions_for(interaction.user)
        ok = str(interaction.user.id) == L.host_id or interaction.user.id in L.cog.bot.admin_ids or perms.manage_messages
        if not ok:
            return await interaction.response.send_message("⛔ Chỉ chủ phòng / Admin được huỷ.", ephemeral=True)
        await interaction.response.defer()
        await L.cog.bot.hub.cancel(L.key, "host")


class ModeSelect(Select):
    def __init__(self, lobby):
        opts = [discord.SelectOption(label=m["name"], value=k, emoji=m.get("emoji"), description=m.get("desc", "")[:100], default=(k == lobby.mode))
                for k, m in C.bal("modes", {}).items()]
        super().__init__(placeholder="🎮 Chế độ chơi (chủ phòng)...", options=opts, row=1)

    async def callback(self, interaction):
        L = self.view.lobby
        if str(interaction.user.id) != L.host_id:
            return await interaction.response.send_message("⛔ Chỉ chủ phòng đổi chế độ.", ephemeral=True)
        new = self.values[0]
        mx = min(C.bal("lobby.max_players", 8), C.bal(f"modes.{new}.max", 8))
        if L.total() > mx:
            return await interaction.response.send_message(f"⛔ Chế độ này tối đa {mx} người, phòng đang có {L.total()}.", ephemeral=True)
        L.mode = new
        await self.view._done(interaction)


class TeamSelect(Select):
    def __init__(self):
        opts = [discord.SelectOption(label="Đội Xanh", value="0", emoji="🟦"), discord.SelectOption(label="Đội Đỏ", value="1", emoji="🟥"),
                discord.SelectOption(label="Tự động", value="auto", emoji="🎲")]
        super().__init__(placeholder="🛡️ Chọn đội của bạn...", options=opts, row=2)

    async def callback(self, interaction):
        L = self.view.lobby
        p = L.players.get(str(interaction.user.id))
        if not p:
            return await interaction.response.send_message("Hãy bấm **Tham gia** trước.", ephemeral=True)
        p["team"] = None if self.values[0] == "auto" else int(self.values[0])
        await self.view._done(interaction)


class BossSelect(Select):
    def __init__(self, lobby):
        opts = [discord.SelectOption(label=b["name"][:100], value=k, emoji=b["emoji"], default=(k == lobby.boss)) for k, b in C.BOSSES.items()]
        super().__init__(placeholder="👹 Chọn Boss (chủ phòng)...", options=opts[:25], row=2)

    async def callback(self, interaction):
        L = self.view.lobby
        if str(interaction.user.id) != L.host_id:
            return await interaction.response.send_message("⛔ Chỉ chủ phòng chọn boss.", ephemeral=True)
        L.boss = self.values[0]
        await self.view._done(interaction)


class LobbyCharSelect(Select):
    def __init__(self, lobby, user):
        j = store.get(lobby.bot, user.id)
        opts = [discord.SelectOption(label=C.CHARS[c]["name"], value=c, emoji=C.CHARS[c]["emoji"], description=f"Lv {v['level']}",
                                     default=(lobby.players[str(user.id)]["char"] == c))
                for c, v in j["chars"].items() if c in C.CHARS]
        super().__init__(placeholder="Nhân vật sở hữu...", options=opts[:25])
        self.lobby = lobby

    async def callback(self, interaction):
        uid = str(interaction.user.id)
        L, cid = self.lobby, self.values[0]
        p = L.players.get(uid)
        if not p or L.closed or L.started:
            return await interaction.response.edit_message(content="Phòng không còn hoạt động.", view=None)
        if not C.bal("same_character", True) and cid in L.taken() and p["char"] != cid:
            return await interaction.response.send_message("⛔ Nhân vật này đã có người chọn.", ephemeral=True)
        p["char"] = cid
        L.touch()
        await interaction.response.edit_message(content=f"✅ Đã chọn **{C.CHARS[cid]['name']}**.", view=None)
        await L.refresh()


# ==========================================================
# ĐIỀU PHỐI TRẬN
# ==========================================================
class MatchRunner:
    def __init__(self, cog, channel, message, match, session, humans):
        self.cog, self.bot, self.channel, self.message = cog, cog.bot, channel, message
        self.match, self.session, self.humans = match, session, humans
        self.cancelled = False
        self.reason = None
        self.view = None
        self.recent = []
        self.gif = None
        self.last_edit = 0.0
        self.last_action = time.time()
        self.file_fail = 0
        self._lk = asyncio.Lock()   # edit và bump không chạy chồng nhau
        self._cur = None            # (embed, view, files) của bảng đang hiện, để gửi lại khi bump
        self._bump_task = None
        try:  # không có quyền Đính kèm tệp -> dùng giao diện chữ
            self.no_files = not channel.permissions_for(channel.guild.me).attach_files
        except Exception:
            self.no_files = False

    # ---------- hạ tầng ----------
    async def cancel_cb(self, reason="host"):
        self.cancelled = True
        self.reason = reason
        if self.view:
            self.view.interrupt()

    def player_leave(self, f):
        self.match.leave(f, "left")
        self.last_action = time.time()
        if self.view:
            self.view.interrupt()

    async def edit(self, embed, view=None, files=None):
        """files: None = xoá tệp cũ • KEEP = giữ nguyên • [(tên, bytes), ...] = thay bằng tệp mới."""
        async with self._lk:
            await self._edit(embed, view, files)
            self._cur = (embed, view, self._cur[2] if (files is KEEP and self._cur) else (None if files is KEEP else files))

    def note_chat(self):
        """Có người chat trong phòng: đưa bảng trận xuống cuối để khỏi bị trôi (gom nhiều tin chat thành một lần)."""
        if self._bump_task is None and self._cur and not self.cancelled:
            self._bump_task = self.cog.spawn(self._bump())

    async def _bump(self):
        try:
            await asyncio.sleep(C.bal("turn.bump_delay", 2.5))
            async with self._lk:
                if self.cancelled or not self._cur or self.channel.last_message_id == self.message.id:
                    return
                embed, view, files = self._cur
                if view is not None and view.is_finished():
                    view = None
                old = self.message
                try:
                    self.message = await self.channel.send(embed=embed, view=view, files=[] if self.no_files else _files(files))
                except discord.HTTPException as e:
                    print(f"⚠️ JJK bump lỗi: {e}")
                    return
                self.last_edit = time.monotonic()
                try:
                    await old.delete()
                except discord.HTTPException:
                    pass
        finally:
            self._bump_task = None

    async def _edit(self, embed, view=None, files=None):
        gap = C.bal("turn.edit_gap", 1.2)
        wait = gap - (time.monotonic() - self.last_edit)
        if wait > 0:
            await asyncio.sleep(wait)
        if self.no_files and files is not KEEP:
            files = None
        for attempt in (0, 1):
            kw = {} if files is KEEP else {"attachments": _files(files)}
            try:
                await self.message.edit(embed=embed, view=view, **kw)
                break
            except discord.NotFound:  # tin nhắn bị xoá -> gửi cái mới
                try:
                    self.message = await self.channel.send(embed=embed, view=view, files=[] if files is KEEP else _files(files))
                except (discord.Forbidden, discord.NotFound):
                    raise RunAbort("channel")
                break
            except discord.Forbidden:
                if files and files is not KEEP and attempt == 0:  # có thể thiếu quyền đính kèm: thử lại không ảnh
                    self.no_files = True
                    files = None
                    continue
                raise RunAbort("forbidden")
            except discord.HTTPException as e:
                print(f"⚠️ JJK edit lỗi: {e}")
                if files and files is not KEEP and attempt == 0:  # ảnh quá nặng/lỗi -> thử lại không ảnh
                    self.file_fail += 1
                    if self.file_fail >= 2:
                        self.no_files = True
                    files = None
                    continue
                break
        self.last_edit = time.monotonic()

    async def show(self, actor=None, view=None, deadline=None, secs=None):
        """Vẽ + gửi bảng trận. Có `secs` -> đồng hồ lượt chỉ bắt đầu sau khi vẽ xong ảnh (không ăn vào thời gian của người chơi). Trả về deadline."""
        m = self.match
        if m.log:
            self.recent.extend(m.log)
            self.recent = self.recent[-14:]
            m.log.clear()
        events = list(m.events)
        m.events.clear()
        art, files = None, None
        if not self.gif and not self.no_files:
            res = await artgen.run(artgen.render_arena, artgen.snap_match(m, actor, events), True)
            if res:
                art, files = res[0], [res]
        if secs:
            deadline = time.time() + secs
        await self.edit(ui.board_embed(m, actor, deadline, self.recent, self.gif, art=art), view, files)
        self.gif = None
        return deadline

    # ---------- vòng lặp ----------
    async def run(self):
        m = self.match
        try:
            self.recent = ["🔔 Trận đấu bắt đầu!"]
            if C.bal("images.domain_cutscene", True) and not self.no_files:
                self.cog.spawn(self._prewarm())
            await self.show()
            await asyncio.sleep(2)
            idle = C.bal("lobby.idle_seconds", 300)
            while not m.finished and not self.cancelled:
                if m.round >= C.bal("turn.max_rounds", 60):
                    break
                if time.time() - self.last_action > idle:
                    self.cancelled, self.reason = True, "idle"
                    break
                m.new_round()
                if m.log:
                    await self.show()
                for f in m.order():
                    if m.finished or self.cancelled:
                        break
                    if not f.alive:
                        continue
                    m.begin_turn(f)
                    if not m.finished and f.alive and not f.skip:
                        await self.take_turn(f)
                    if f.alive:
                        m.end_turn(f)
                    if m.log or m.finished:
                        await self.show(None)
                        if f.is_ai and not m.finished:
                            await asyncio.sleep(C.bal("turn.ai_pause", 1.4))
            await self.finish()
        except RunAbort:
            print("⚠️ JJK: trận dừng vì không gửi được tin nhắn.")
        except asyncio.CancelledError:
            raise
        except Exception as e:
            print(f"⚠️ JJK lỗi trận: {type(e).__name__}: {e}")
            try:
                await self.channel.send("⚠️ Trận đấu gặp lỗi và đã bị đóng. Không ai bị trừ/nhận thưởng.")
            except discord.HTTPException:
                pass
        finally:
            self.cog.runners.pop(self.channel.id, None)
            self.bot.hub.unregister(f"ch{self.channel.id}")
            self.bot.active_games.discard(self.channel.id)
            for u in self.humans:
                self.cog.busy.discard(u)

    async def take_turn(self, f):
        m = self.match
        if f.is_ai:
            return await self.perform(f, m.ai_action(f))
        secs = C.bal("turn.seconds", 15)
        deadline = None
        while True:
            view = ui.BattleView(self, f)
            self.view = view
            deadline = await self.show(f, view, deadline, secs if deadline is None else None)
            status = await wait_or_cancel(self.session, view.done, max(1, deadline - time.time() + 1.0))
            self.view = None
            if status == "cancel" or self.cancelled:
                self.cancelled = True
                return
            if status == "timeout":
                f.afk += 1
                m.say(f"⏱️ **{f.name}** hết giờ, bỏ lượt ({f.afk}/{C.bal('turn.max_afk', 3)})")
                if f.afk >= C.bal("turn.max_afk", 3):
                    m.leave(f, "afk")
                return
            r = view.result
            if r.get("type") == "refresh":
                if not f.alive or m.finished or self.cancelled:
                    return
                continue
            f.afk = 0
            self.last_action = time.time()
            return await self.perform(f, r)

    async def perform(self, f, a):
        m = self.match
        if a["type"] == "domain":
            return await self.do_domain(f)
        if a["type"] == "move":
            mv = m.find_move(f, a["move"])
            if mv:
                self.gif = await assets.move_gif(mv)
        m.execute(f, a)

    async def _prewarm(self):
        """Vẽ sẵn GIF lãnh địa (chạy nền, lần lượt) để lúc mở lãnh địa hiện ngay."""
        try:
            doms = [f for f in self.match.fighters if f.domain]
            for f in doms:
                g = None
                try:
                    g = await asyncio.wait_for(assets.domain_gif(f.char), 6)  # nạp sẵn link GIF vào cache
                except Exception:
                    pass
                if not g:  # không có GIF thật -> mới tốn CPU vẽ ảnh dự phòng
                    await artgen.run(artgen.domain_cached, artgen.snap_domain(f))
                    await asyncio.sleep(0.3)
            if len(doms) > 1:
                try:
                    await asyncio.wait_for(assets.clash_gif([f.char for f in doms]), 6)
                except Exception:
                    pass
        except asyncio.CancelledError:
            raise
        except Exception:
            pass

    # ---------- lãnh địa ----------
    async def cinematic(self, f):
        spec = f.domain
        col = discord.Color(C.color_int(f.char))
        ext_task = asyncio.ensure_future(assets.domain_gif(f.char))  # GIF thật (Klipy/link)
        gif = None
        try:  # đã nạp sẵn lúc đầu trận nên thường có ngay; chờ tối đa 2.5s
            gif = await asyncio.wait_for(asyncio.shield(ext_task), 2.5)
        except Exception:
            pass
        art = None
        if not gif and C.bal("images.domain_cutscene", True) and not self.no_files:
            art = await artgen.run(artgen.domain_cached, artgen.snap_domain(f))
        if art:
            e = discord.Embed(title="🌌 MỞ RỘNG LÃNH ĐỊA", description=f"{f.char['emoji']} **{f.name}** chắp tay kết ấn...", color=col)
            e.set_image(url=f"attachment://{art[0]}")
            await self.edit(e, None, [art])
            await asyncio.sleep(3.6)
        elif gif:
            await self.edit(discord.Embed(title="🌌 MỞ RỘNG LÃNH ĐỊA", description=f"{f.char['emoji']} **{f.name}** chắp tay kết ấn...", color=col))
            await asyncio.sleep(1.0)
        else:
            steps = [f"{f.char['emoji']} **{f.name}** chắp tay kết ấn...",
                     f"{f.char['emoji']} **{f.name}** chắp tay kết ấn...\n\n🌑 **D O M A I N**",
                     f"{f.char['emoji']} **{f.name}** chắp tay kết ấn...\n\n🌑 **D O M A I N**\n🌌 **E X P A N S I O N . . .**"]
            for s_ in steps:
                await self.edit(discord.Embed(title="🌌 MỞ RỘNG LÃNH ĐỊA", description=s_, color=col))
                await asyncio.sleep(1.1)
        if not gif:
            try:
                gif = await asyncio.wait_for(ext_task, 5)
            except Exception:
                ext_task.cancel()
        if gif and gif.startswith("https://"):
            kj = spec.get("kanji")
            e = discord.Embed(title=f"{spec.get('emoji', '🌌')} 「{kj or spec['name']}」" + (f" — {spec['name']}" if kj else ""),
                              description=f"**{f.name}** — {spec.get('desc', '')}", color=col)
            e.set_image(url=gif)
            cr = assets.credit(gif)
            if cr:
                e.set_footer(text=cr)
            await self.edit(e)
            await asyncio.sleep(2.4)
        elif art:
            await asyncio.sleep(1.2)  # để khung cuối (tên lãnh địa) nằm lại một chút
        else:
            e = discord.Embed(title=f"{spec.get('emoji', '🌌')} 「{spec['name']}」", description=f"**{f.name}** — {spec.get('desc', '')}", color=col)
            await self.edit(e)
            await asyncio.sleep(2.2)

    async def do_domain(self, f):
        m = self.match
        opposing = domain.declare(m, f)
        await self.cinematic(f)
        if not opposing:
            return domain.activate(m, f)
        cs = domain.contestants(m, f, opposing)
        hmap = domain.helpers(m, cs)
        inputs = domain.ai_inputs(m, cs, m.rng)
        humans = [c for c in cs if not c.is_ai] + [m.by_uid(u) for u in hmap if not m.by_uid(u).is_ai]
        if humans:
            view = ui.ClashView(self, cs, hmap)
            secs = C.bal("domain.clash_seconds", 10)
            deadline = time.time() + secs
            art = None
            try:  # GIF riêng của cặp (vd Gojo vs Sukuna), nếu có; tối đa 3s
                cgif = await asyncio.wait_for(assets.clash_gif([c.char for c in cs]), 3)
            except Exception:
                cgif = None
            if not cgif and not self.no_files:
                art = await artgen.run(artgen.render_clash, [{"name": c.name, "color": c.char.get("color"), "domain": c.domain["name"]} for c in cs])
            await self.edit(ui.clash_embed(cs, view, deadline, art=art[0] if art else None, gif=cgif), view, [art] if art else None)
            for _ in range(3):
                if await self._sleep_cancel(secs / 3):
                    break
                await self.edit(ui.clash_embed(cs, view, deadline, art=art[0] if art else None, gif=cgif), view, KEEP if art else None)
            for uid, inp in view.inputs.items():
                c = m.by_uid(uid)
                base = inputs.setdefault(uid, {})
                if not c.is_ai:
                    base["stance"], base["mash"] = inp["stance"], inp["mash"]
                base["support"] = list(inp["support"])
            view.stop()
        for hid, c in hmap.items():  # đồng đội AI tự góp CE
            h = m.by_uid(hid)
            if h.is_ai and m.rng.random() < 0.5:
                inputs.setdefault(c.uid, {}).setdefault("support", []).append(hid)
        domain.resolve(m, f, opposing, inputs)

    async def _sleep_cancel(self, secs):
        try:
            await asyncio.wait_for(self.session.cancel_event.wait(), secs)
            return True
        except asyncio.TimeoutError:
            return self.cancelled

    # ---------- kết thúc & thưởng ----------
    def reward(self):
        m = self.match
        lv = C.bal
        humans = [f for f in m.fighters if not f.is_ai]
        solo = len(humans) < 2
        scale = 0 if m.round < lv("levels.min_rounds", 3) else (lv("levels.solo_mult", 0.4) if solo else 1.0)
        out = []
        for f in humans:
            won = m.winner is not None and f.team == m.winner and not f.left and not f.afk_out
            j = store.get(self.bot, f.uid)
            u = self.bot.get_profile(f.uid)
            ent = j["chars"].setdefault(f.char["id"], {"level": 1, "xp": 0})
            xp = int((lv("levels.xp_win", 60) if won else lv("levels.xp_loss", 25)) * scale)
            gold = int((lv("levels.gold_win", 30000) if won else lv("levels.gold_loss", 8000)) * scale)
            pts = 0
            if not solo and scale and m.winner is not None:
                pts = lv("levels.points_win", 25) if won else lv("levels.points_loss", -8)
            ups = store.add_xp(ent, xp)
            u["money"] += gold
            j["games"] += 1
            j["wins" if won else "losses"] += 1
            if won and m.mode == "boss":
                j["boss_wins"] += 1
            j["points"] = max(0, j["points"] + pts)
            tag = "🏆" if won else ("🤝" if m.winner is None else "💔")
            out.append(f"{tag} **{f.name}** — +{xp} XP{f' (⬆️ Lv {ent['level']})' if ups else ''}, +{gold:,} vàng" + (f", {pts:+d} điểm" if pts else ""))
        return out, solo, scale

    async def finish(self):
        m = self.match
        if self.cancelled:
            txt = {"idle": "🕒 Trận bị huỷ vì 5 phút không ai thao tác.", "admin": "🛑 Trận bị Admin huỷ."}.get(self.reason, "🛑 Trận đã bị huỷ.")
            return await self.edit(discord.Embed(title="Chú Thuật Hồi Chiến", description=txt + "\nKhông tính thắng/thua.", color=0x7f8c8d))
        lines, solo, scale = self.reward()
        if m.winner is None:
            title, col = "🤝 HOÀ — HẾT SỐ VÒNG", 0x95a5a6
            who = "Không bên nào gục hoàn toàn."
        else:
            names = [f.name for f in m.fighters if f.team == m.winner and f.alive] or [f.name for f in m.fighters if f.team == m.winner]
            title, col = "🏆 TRẬN ĐẤU KẾT THÚC", 0xf1c40f
            who = ("Phe người chơi chiến thắng Boss!\n" if m.mode == "boss" and m.winner == 0 else "Boss chiến thắng!\n" if m.mode == "boss" else "") + \
                  "Thắng: **" + ", ".join(names) + "**"
        e = discord.Embed(title=title, description=f"{who}\nSố vòng: {m.round}", color=col)
        if lines:
            e.add_field(name="Phần thưởng", value="\n".join(lines)[:1024], inline=False)
        if solo or not scale:
            e.set_footer(text="Đấu một mình / trận quá ngắn: thưởng giảm hoặc không tính điểm xếp hạng.")
        self.recent.extend(m.log)
        files = None
        if not self.no_files:
            if m.winner is None:
                kind, ttl = "draw", "HOÀ"
            elif m.mode == "boss":
                kind, ttl = ("win", "CHIẾN THẮNG") if m.winner == 0 else ("lose", "THẤT BẠI")
            else:
                kind, ttl = "win", "CHIẾN THẮNG"
            show = [f for f in m.fighters if m.winner is not None and f.team == m.winner and (m.mode != "boss" or not f.is_boss)]
            show = [f for f in show if f.alive] or show or ([] if m.winner is not None else m.alive())
            if m.mode == "boss" and m.winner != 0:
                show = [f for f in m.fighters if f.is_boss]
            sub = (("Thắng: " + ", ".join(f.name for f in show) + "  •  ") if kind != "draw" else "Hết số vòng  •  ") + f"Số vòng: {m.round}"
            res = await artgen.run(artgen.render_result, [artgen.snap_fighter(f) for f in show], kind, ttl, sub, m.mode)
            if res:
                e.set_image(url=f"attachment://{res[0]}")
                files = [res]
        await self.edit(e, None, files)
        try:
            await self.bot.save_system()
        except Exception as ex:
            print(f"⚠️ JJK lưu dữ liệu lỗi: {ex}")
            self.bot.save_local()
