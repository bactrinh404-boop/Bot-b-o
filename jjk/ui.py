"""Giao diện: embed bảng trận, view nút/select của lượt đấu, xung đột lãnh địa, chọn nhân vật."""
import asyncio
import io
import time

import discord
from discord.ui import Button, Select, View

from . import artgen, assets
from . import config as C
from . import store
from .battle import DOMAIN_KEY
from .characters import char_embed, status_str

TEAM_ICON = {0: "🟦", 1: "🟥"}


def bar(cur, mx, n=8):
    if mx <= 0:
        return "▱" * n
    k = 0 if cur <= 0 else max(1, round(cur / mx * n))
    return "▰" * k + "▱" * (n - k)


def mode_info(mode):
    return C.bal(f"modes.{mode}", {"name": mode, "emoji": "⚔️"})


def fighter_field(match, f, actor):
    tag = ""
    if match.mode in ("team", "boss"):
        tag = TEAM_ICON.get(f.team, "⬜") + " "
    if not f.alive:
        why = "đã rời" if f.left else ("AFK" if f.afk_out else "gục")
        return f"{tag}💀 {f.name}", f"~~{f.char['name']}~~ ({why})"
    mark = "▶️ " if actor is f else ""
    ai = "🤖" if f.is_ai and not f.is_boss else ""
    name = f"{mark}{tag}{f.char['emoji']} {ai}{f.name}"[:250]
    ce = "🔷 *Không chú lực*" if f.no_ce else f"🔷 {bar(f.ce, f.max_ce)} {int(f.ce)}/{f.max_ce}"
    st = status_str(f)
    dom = " ⛩️" if any(d["owner"] is f for d in match.domains) else ""
    return name, f"❤️ {bar(f.hp, f.max_hp)} {int(f.hp)}/{f.max_hp}{dom}\n{ce}" + (f"\n{st}" if st else "")


def board_embed(match, actor=None, deadline=None, recent=None, gif=None, boss_name=None, art=None):
    mi = mode_info(match.mode)
    color = C.color_int(actor.char) if actor else 0x2c3e50
    e = discord.Embed(title=f"{mi.get('emoji', '⚔️')} {mi['name']} — Vòng {match.round}", color=color)
    desc = []
    for d in match.domains:
        desc.append(f"{d['spec'].get('emoji', '🌌')} **{d['spec']['name']}** ({d['owner'].name}) — còn {d['turns']} lượt")
    if actor and deadline:
        desc.append(f"▶️ Lượt của **{actor.name}** — hết giờ <t:{int(deadline)}:R>")
    e.description = "\n".join(desc) or None
    if not art:  # có ảnh thẻ trận thì HP/CE đã nằm trong ảnh; không có ảnh thì dùng chữ như cũ
        for f in match.fighters:
            n, v = fighter_field(match, f, actor)
            e.add_field(name=n, value=v, inline=True)
    if recent:
        out, size = [], 0
        for line in reversed(recent):
            if size + len(line) + 1 > 950:
                break
            out.append(line)
            size += len(line) + 1
        e.add_field(name="📜 Diễn biến", value="\n".join(reversed(out)), inline=False)
    if actor:
        thumb = assets.char_thumb(actor.char["id"])
        if thumb:
            e.set_thumbnail(url=thumb)
    if gif and gif.startswith("https://"):
        e.set_image(url=gif)
        cr = assets.credit(gif)
    else:
        cr = None
        if art:
            e.set_image(url=f"attachment://{art}")
    e.set_footer(text=(cr + " • " if cr else "") + f"Người ngoài trận có thể xem • {C.bal('turn.seconds', 30)}s/lượt • bỏ {C.bal('turn.max_afk', 3)} lượt liên tiếp bị loại")
    return e


# ==========================================================
# LƯỢT ĐẤU
# ==========================================================
class MoveSelect(Select):
    def __init__(self, view):
        m = view.m
        opts = []
        for mv in m.moves_for(view.actor):
            ok, _ = m.can_use(view.actor, mv["id"])
            cdl = view.actor.cd.get(mv["id"], 0)
            desc = (f"{mv['cost']} CE • x{mv['power']}" if mv["power"] else f"{mv['cost']} CE") + \
                (f" • ⏳CD {cdl}" if cdl else (f" • CD {mv['cd']}" if mv["cd"] else "")) + \
                ("" if ok else " • ⛔") + f" — {mv['desc']}"
            opts.append(discord.SelectOption(label=mv["name"][:100], value=mv["id"], description=desc[:100], emoji=mv["emoji"]))
        super().__init__(placeholder="✨ Chiêu thức (tốn CE)...", options=opts[:25], row=1)

    async def callback(self, interaction):
        await self.view.pick_move(interaction, self.values[0])


class TargetSelect(Select):
    def __init__(self, view):
        opts = []
        for f in view.m.alive():
            ally = f.team == view.actor.team
            opts.append(discord.SelectOption(
                label=f.name[:100], value=f.uid, emoji="🤝" if ally else "🎯",
                description=f"{'Đồng đội' if ally else 'Kẻ địch'} • HP {int(f.hp)}/{f.max_hp}",
                default=(f.uid == view.target_id)))
        super().__init__(placeholder="🎯 Chọn mục tiêu...", options=opts[:25], row=2)

    async def callback(self, interaction):
        v = self.view
        if not await v.guard(interaction):
            return
        v.target_id = self.values[0]
        for o in self.options:
            o.default = o.value == v.target_id
        await interaction.response.edit_message(view=v)


class BattleView(View):
    def __init__(self, runner, actor):
        super().__init__(timeout=None)
        self.runner, self.actor, self.m = runner, actor, runner.match
        self.done = asyncio.Event()
        self.result = None
        self._claimed = False
        self._last = {}
        en = self.m.enemies_of(actor)
        self.target_id = en[0].uid if en else actor.uid
        ok, _ = self.m.can_domain(actor)
        self.btn_domain.disabled = not ok
        if actor.domain:
            self.btn_domain.label = f"Lãnh địa ({actor.domain.get('cost', 0)})"
        self.btn_recover.label = "Điều hơi thở" if actor.no_ce else "Hồi CE"
        self.add_item(MoveSelect(self))
        self.add_item(TargetSelect(self))

    def interrupt(self):
        if not self._claimed:
            self._claimed = True
            self.result = {"type": "refresh"}
            self.done.set()

    async def guard(self, interaction, need_turn=True):
        uid = str(interaction.user.id)
        f = self.m.by_uid(uid)
        if f is None or f.is_ai:
            await interaction.response.send_message("👁️ Bạn đang xem trận này (khán giả) — không thể bấm nút.", ephemeral=True)
            return None
        now = time.monotonic()
        if now - self._last.get(uid, 0) < C.bal("turn.button_gap", 0.8):
            await interaction.response.defer()
            return None
        self._last[uid] = now
        if not f.alive:
            await interaction.response.send_message("💀 Bạn đã bị loại khỏi trận.", ephemeral=True)
            return None
        if need_turn and f is not self.actor:
            await interaction.response.send_message(f"⏳ Chưa tới lượt bạn — đang là lượt của **{self.actor.name}**.", ephemeral=True)
            return None
        if need_turn and self._claimed:
            await interaction.response.send_message("✅ Lượt này đã được xử lý.", ephemeral=True)
            return None
        return f

    async def submit(self, interaction, action):
        if not await self.guard(interaction):
            return
        ok, msg = self.m.validate(self.actor, action)
        if not ok:
            return await interaction.response.send_message(f"⛔ {msg}", ephemeral=True)
        self._claimed = True
        self.result = action
        await interaction.response.defer()
        self.done.set()

    async def pick_move(self, interaction, mid):
        mv = self.m.find_move(self.actor, mid)
        if mv is None:
            return await interaction.response.send_message("⛔ Chiêu không tồn tại.", ephemeral=True)
        tgt = self.m.by_uid(self.target_id)
        want_ally = mv["type"] == "heal"
        if tgt is None or not tgt.alive or (tgt.team == self.actor.team) != want_ally:
            tgt = self.actor if want_ally else None
        await self.submit(interaction, {"type": "move", "move": mid, "target": tgt.uid if tgt else None})

    @discord.ui.button(label="Đánh thường", emoji="⚔️", style=discord.ButtonStyle.danger, row=0)
    async def btn_basic(self, interaction, button):
        tgt = self.m.by_uid(self.target_id)
        if tgt is None or not tgt.alive or tgt.team == self.actor.team:
            tgt = None  # engine sẽ chọn địch yếu nhất
        await self.submit(interaction, {"type": "basic", "target": tgt.uid if tgt else None})

    @discord.ui.button(label="Phòng thủ", emoji="🛡️", style=discord.ButtonStyle.primary, row=0)
    async def btn_defend(self, interaction, button):
        await self.submit(interaction, {"type": "defend"})

    @discord.ui.button(label="Hồi CE", emoji="🔷", style=discord.ButtonStyle.primary, row=0)
    async def btn_recover(self, interaction, button):
        await self.submit(interaction, {"type": "recover"})

    @discord.ui.button(label="Lãnh địa", emoji="🌌", style=discord.ButtonStyle.success, row=0)
    async def btn_domain(self, interaction, button):
        await self.submit(interaction, {"type": "domain"})

    @discord.ui.button(label="Rời trận", emoji="🚪", style=discord.ButtonStyle.secondary, row=0)
    async def btn_leave(self, interaction, button):
        f = await self.guard(interaction, need_turn=False)
        if f:
            await interaction.response.send_message("Rời trận giữa chừng sẽ **tính là thua**. Chắc chứ?",
                                                    view=ConfirmLeave(self.runner, f), ephemeral=True)


class ConfirmLeave(View):
    def __init__(self, runner, fighter):
        super().__init__(timeout=30)
        self.runner, self.f = runner, fighter

    @discord.ui.button(label="Rời trận", style=discord.ButtonStyle.danger)
    async def yes(self, interaction, button):
        await interaction.response.edit_message(content="🚪 Bạn đã rời trận.", view=None)
        self.runner.player_leave(self.f)

    @discord.ui.button(label="Ở lại", style=discord.ButtonStyle.secondary)
    async def no(self, interaction, button):
        await interaction.response.edit_message(content="👍 Tiếp tục chiến đấu!", view=None)


# ==========================================================
# XUNG ĐỘT LÃNH ĐỊA
# ==========================================================
class ClashButton(Button):
    def __init__(self, label, emoji, style, kind, row):
        super().__init__(label=label, emoji=emoji, style=style, row=row)
        self.kind = kind

    async def callback(self, interaction):
        await self.view.handle(interaction, self.kind)


class ClashView(View):
    def __init__(self, runner, contest, hmap):
        super().__init__(timeout=None)
        self.runner, self.m = runner, runner.match
        self.contest, self.hmap = contest, hmap
        self.inputs = {c.uid: {"stance": "normal", "mash": 0, "support": []} for c in contest}
        self._last = {}
        self.add_item(ClashButton("Dồn chú lực!", "⚡", discord.ButtonStyle.danger, "mash", 0))
        for key, st in C.bal("domain.stances", {}).items():
            if key != "normal":
                self.add_item(ClashButton(st["name"], st.get("emoji"), discord.ButtonStyle.primary, f"st:{key}", 0))
        if any(not self.m.by_uid(u).is_ai for u in hmap):
            self.add_item(ClashButton(f"Hỗ trợ lãnh địa (-{C.bal('domain.support_ce', 20)} CE)", "🤝", discord.ButtonStyle.success, "support", 1))

    async def handle(self, interaction, kind):
        uid = str(interaction.user.id)
        f = self.m.by_uid(uid)
        if f is None or f.is_ai or not f.alive:
            return await interaction.response.send_message("👁️ Chỉ người trong trận mới tham gia được.", ephemeral=True)
        if kind == "support":
            c = self.hmap.get(uid)
            if c is None:
                return await interaction.response.send_message("⛔ Bạn không thể hỗ trợ (cần là đồng đội của người tranh lãnh địa & đủ CE).", ephemeral=True)
            if uid in self.inputs[c.uid]["support"]:
                return await interaction.response.send_message("✅ Bạn đã góp CE rồi.", ephemeral=True)
            self.inputs[c.uid]["support"].append(uid)
            return await interaction.response.send_message(f"🤝 Bạn góp CE hỗ trợ **{c.name}**!", ephemeral=True)
        if uid not in self.inputs:
            return await interaction.response.send_message("⛔ Bạn không phải người tranh lãnh địa — hãy dùng nút Hỗ trợ.", ephemeral=True)
        if kind == "mash":
            now = time.monotonic()
            if now - self._last.get(uid, 0) >= C.bal("domain.mash_gap", 0.35):
                self._last[uid] = now
                self.inputs[uid]["mash"] = min(self.inputs[uid]["mash"] + 1, C.bal("domain.mash_cap", 20))
            return await interaction.response.defer()
        key = kind.split(":", 1)[1]
        self.inputs[uid]["stance"] = key
        st = C.bal(f"domain.stances.{key}", {})
        await interaction.response.send_message(f"{st.get('emoji', '')} Bạn chọn **{st.get('name', key)}**.", ephemeral=True)


def clash_embed(contest, view, deadline, final=None, art=None, gif=None):
    e = discord.Embed(title="⚡ XUNG ĐỘT LÃNH ĐỊA!", color=0xe91e63)
    e.description = (f"Các lãnh địa va chạm! Bấm **⚡ Dồn chú lực** liên tục, chọn thế (Tăng chú lực / Phản lãnh địa / Lãnh địa đơn giản), "
                     f"đồng đội có thể **🤝 hỗ trợ**.\nChốt kết quả <t:{int(deadline)}:R>")
    for c in contest:
        inp = view.inputs[c.uid]
        st = C.bal(f"domain.stances.{inp['stance']}", {"name": "—", "emoji": ""})
        e.add_field(name=f"{c.domain.get('emoji', '🌌')} {c.name}",
                    value=f"{c.domain['name']}\n⚡ {'█' * inp['mash']}{'░' * (C.bal('domain.mash_cap', 20) - inp['mash'])}\n"
                          f"{st.get('emoji', '')} {st['name']} • 🤝 {len(inp['support'])}", inline=False)
    if gif:
        e.set_image(url=gif)
    elif art:
        e.set_image(url=f"attachment://{art}")
    return e


# ==========================================================
# CHỌN NHÂN VẬT / MUA
# ==========================================================
async def char_payload(c, entry=None):
    """Embed + thẻ nhân vật tự vẽ (ảnh ngoài trong assets.json nếu có thì xuống thumbnail)."""
    e = char_embed(c, entry)
    res = await artgen.run(artgen.render_char, c, entry)
    if not res:
        return {"embed": e, "attachments": []}
    ext = assets.char_image(c["id"])
    if ext:
        e.set_thumbnail(url=ext)
    e.set_image(url=f"attachment://{res[0]}")
    return {"embed": e, "attachments": [discord.File(io.BytesIO(res[1]), filename=res[0])]}


class CharSelect(Select):
    def __init__(self, bot, user, selected=None):
        j = store.get(bot, user.id, user.name)
        opts = []
        for cid, c in C.CHARS.items():
            r = C.rarity(c)
            own = j["chars"].get(cid)
            d = f"{r['name']} • " + (f"Lv {own['level']}" + (" • ⭐ chính" if j["selected"] == cid else "") if own else f"🔒 {C.price(c):,} vàng")
            opts.append(discord.SelectOption(label=c["name"][:100], value=cid, description=d[:100], emoji=c["emoji"], default=(cid == selected)))
        super().__init__(placeholder="🧿 Chọn nhân vật để xem / đặt làm chính / mở khoá...", options=opts[:25])
        self.bot, self.user = bot, user

    async def callback(self, interaction):
        cid = self.values[0]
        await interaction.response.defer()
        p = await char_payload(C.CHARS[cid], store.get(self.bot, self.user.id)["chars"].get(cid))
        await interaction.edit_original_response(view=CharManageView(self.bot, self.user, cid), **p)


class CharManageView(View):
    def __init__(self, bot, user, selected=None):
        super().__init__(timeout=120)
        self.bot, self.user, self.cid = bot, user, selected
        self.add_item(CharSelect(bot, user, selected))
        j = store.get(bot, user.id)
        own = selected in j["chars"] if selected else False
        self.btn_main.disabled = not selected or not own or j["selected"] == selected
        self.btn_buy.disabled = not selected or own
        if selected and not own:
            self.btn_buy.label = f"Mở khoá ({C.price(C.CHARS[selected]):,} vàng)"

    async def interaction_check(self, interaction):
        if interaction.user.id != self.user.id:
            await interaction.response.send_message("Đây là bảng của người khác.", ephemeral=True)
            return False
        return True

    @discord.ui.button(label="Đặt làm nhân vật chính", emoji="⭐", style=discord.ButtonStyle.success, row=1)
    async def btn_main(self, interaction, button):
        j = store.get(self.bot, self.user.id)
        if self.cid in j["chars"]:
            j["selected"] = self.cid
            self.bot.save_local()
        await interaction.response.defer()
        p = await char_payload(C.CHARS[self.cid], j["chars"].get(self.cid))
        await interaction.edit_original_response(view=CharManageView(self.bot, self.user, self.cid), **p)

    @discord.ui.button(label="Mở khoá", emoji="💰", style=discord.ButtonStyle.primary, row=1)
    async def btn_buy(self, interaction, button):
        ok, msg = store.buy(self.bot, self.user.id, self.cid)
        j = store.get(self.bot, self.user.id)
        await interaction.response.defer()
        p = await char_payload(C.CHARS[self.cid], j["chars"].get(self.cid))
        await interaction.edit_original_response(view=CharManageView(self.bot, self.user, self.cid), **p)
        await interaction.followup.send(("✅ " if ok else "⛔ ") + msg, ephemeral=True)
