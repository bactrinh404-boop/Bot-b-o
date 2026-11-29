"""
stock_game.py — Chứng Khoán Hư Cấu (extension cho bot)

Lệnh:
  !chungkhoan        — Mở sảnh chờ (alias: !ck, !stock, !cophieu)
  !chungkhoan luat   — Xem luật chơi
  !chungkhoan bxh    — Bảng xếp hạng cao thủ chứng khoán (alias riêng: !bxhck)
  !huy               — (đã có trong game_hub) huỷ ván/sảnh chờ ở kênh này

Cách hoạt động:
  • Sảnh chờ 60 giây, bấm "Tham gia" (chủ phòng có thể thêm Bot AI hoặc bắt đầu sớm).
  • Khi bắt đầu, bot TẠO PHÒNG RIÊNG (kênh riêng tư → nếu thiếu quyền thì luồng riêng tư → nếu vẫn thiếu thì chơi ngay tại kênh).
  • Mỗi vòng chỉ có MỘT tin nhắn bảng giá, được sửa liên tục (ảnh + embed + nút bấm).
  • Trạng thái ván & tài sản người chơi lưu bằng SQLite (stock_game.db) → bot restart vẫn chơi tiếp được.
Quyền bot cần: Manage Channels (để tạo phòng riêng), Send Messages, Embed Links, Attach Files.
"""
import asyncio
import re
import time
import traceback
import unicodedata
from datetime import datetime, timedelta, timezone

import discord
from discord.ext import commands
from discord.ui import Button, Modal, Select, TextInput, View

from game_hub import wait_or_cancel
from game_images import HAS_PIL, leaderboard_image, text_file, to_file
from .stock_data import *  # noqa: F401,F403
from .stock_engine import AI_KINDS, SIDE_VN, Game, Player, Store, pct
from . import stock_images as si

VN_TZ = timezone(timedelta(hours=7))
MEDALS = ["🥇", "🥈", "🥉"]
NO_PING = discord.AllowedMentions.none()

RULES_TEXT = (
    f"**🎯 Mục tiêu:** Sau vòng {ROUNDS}, ai có **tổng tài sản** (tiền + cổ phiếu − nợ bán khống) cao nhất sẽ thắng. "
    f"Mỗi người bắt đầu với **{START_CASH:,} xu** (xu trong game, cuối ván đổi thành thưởng Vàng).\n\n"
    "**🔁 Mỗi vòng:**\n"
    f"1️⃣ **Tin nóng** — khoảng **{int(NEWS_REAL_RATE * 100)}% tin thật, {100 - int(NEWS_REAL_RATE * 100)}% tin đồn giả**.\n"
    "2️⃣ **Mật báo** — bot nhắn riêng 1–2 người một tin chưa công bố (luôn ĐÚNG với người nhận). "
    "Giữ kín để kiếm lời, hay tung ra kênh chung (nói thật hoặc bịa) để dụ người khác — tuỳ bạn!\n"
    f"3️⃣ **Giao dịch {ROUND_SECONDS}s** — bấm 🟢 Mua / 🔴 Bán / 🔻 Bán khống / 🔺 Mua lại. Lệnh khớp lúc chốt giá.\n"
    "4️⃣ **Chốt giá** — công bố giá mới, tin thật hay giả, bảng xếp hạng.\n\n"
    "**📐 Giá thay đổi thế nào:**\n"
    "`giá mới = giá cũ × (1 + tin thật + sự kiện + tác động giao dịch + nhiễu)`\n"
    "Nhiều người cùng mua một mã thì giá bị **đẩy lên** — nhưng giá luôn bị kéo dần về **giá trị thật**, "
    "nên bong bóng sẽ xì và ai theo muộn sẽ ôm lỗ. Bắt tay thổi giá rồi bán tháo… là có thể, nhưng đừng là người cuối cùng!\n\n"
    "**⚖️ Quy tắc:**\n"
    f"• Phí giao dịch **{int(FEE * 100)}%** mỗi lệnh khớp.\n"
    f"• Tối đa **{int(CAP * 100)}% tài sản** dồn vào một mã (mua hoặc bán khống).\n"
    f"• **Bán khống** mở từ **vòng {SHORT_FROM}** (phí vay {int(BORROW_FEE * 100)}%/vòng; tiền bán khống bị khoá, không dùng để mua).\n"
    "• **Cổ tức**: PHO, XNG, BNK, MEO trả tiền mỗi vòng cho người đang giữ (người bán khống phải trả).\n"
    "• **Sự kiện toàn thị trường** (lãi suất, giá dầu, hoảng loạn...) có thể xuất hiện từ vòng 2.\n"
    "• 📢 **Tung tin ẩn danh**: mỗi vòng 1 lần, nhưng cuối ván bot công bố ai đã nói gì!\n\n"
    "**🤖 Bot AI:** 🐑 Cừu Con (đu đám đông) • 🦈 Cá Mập (hay có tin nội bộ) • 🐻 Gấu Xám (ngược dòng).\n\n"
    f"**🎁 Thưởng Vàng:** Hạng 1 **{REWARD_RANK[1]:,}** • Hạng 2 **{REWARD_RANK[2]:,}** • Hạng 3 **{REWARD_RANK[3]:,}** • "
    f"còn lại **{REWARD_PROFIT:,}** nếu có lãi / **{REWARD_PARTICIPATE:,}** nếu tham gia • "
    f"+**{REWARD_BEAT_ALL_AI:,}** nếu hạng cao hơn TẤT CẢ bot AI.\n"
    f"*Chơi 1–2 người thật: thưởng ×{REWARD_SCALE[1]:g}/×{REWARD_SCALE[2]:g}. Quá {DAILY_FULL_GAMES} ván/ngày (giờ VN): chỉ nhận {int(DAILY_OVER_RATE * 100)}%.*"
)


def rules_embed():
    return discord.Embed(title="📈 LUẬT CHƠI: CHỨNG KHOÁN HƯ CẤU", description=RULES_TEXT, color=0x3498db)


async def draw(fn, *args, **kwargs):
    """Vẽ ảnh ở luồng riêng. Lỗi/không có Pillow → None (game tự dùng embed chữ)."""
    if not HAS_PIL:
        return None
    try:
        return await asyncio.to_thread(fn, *args, **kwargs)
    except Exception as e:
        print(f"⚠️ Lỗi vẽ ảnh chứng khoán: {e}")
        return None


def slugify(s):
    s = unicodedata.normalize("NFD", s.replace("đ", "d").replace("Đ", "D"))
    s = "".join(c for c in s if unicodedata.category(c) != "Mn").lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")[:20] or "phong"


class StockRoom:
    """Runtime của 1 ván: nối engine (Game) với Discord."""

    def __init__(self, cog, game, lobby_ch):
        self.cog = cog
        self.bot = cog.bot
        self.store = cog.store
        self.g = game
        self.lobby_ch = lobby_ch
        self.room_ch = lobby_ch
        self.key = f"ch{lobby_ch.id}"
        self.session = None
        self.start_event = asyncio.Event()
        self.ready_event = asyncio.Event()
        self.lobby_msg = None
        self.board_msg = None
        self.view = None
        self.accepting = False
        self.lobby_deadline = 0
        self.cancel_reason = None

    # ---------- tiện ích ----------
    def banned(self, uid):
        try:
            c = self.bot.get_cog("AdminTools")
            return bool(c and c.is_banned(uid))
        except Exception:
            return False

    def label(self, p):
        if p.is_ai:
            return f"{AI_KINDS[p.kind][0]} {p.name} (AI)"
        return f"<@{p.uid}>"

    def plain(self, p):
        return f"{p.name} (AI)" if p.is_ai else p.name

    def pending_text(self, p):
        if not p.orders:
            return ""
        return "📝 Lệnh chờ: " + " • ".join(f"{SIDE_VN[s]} {q} {y}" for s, y, q in p.orders)

    def all_ready(self):
        hs = self.g.humans()
        return bool(hs) and all(p.ready for p in hs)

    def add_ai(self):
        g = self.g
        used = {p.kind for p in g.players.values() if p.is_ai}
        kind = next((k for k in AI_KINDS if k not in used), None)
        if kind is None or len(g.players) >= MAX_PLAYERS:
            return None
        uid = -1
        while uid in g.players:
            uid -= 1
        p = Player(uid, AI_KINDS[kind][1], True, kind)
        g.players[uid] = p
        self.store.save_player(g, p)
        return p

    # ---------- đăng ký với game_hub (!huy) ----------
    async def cancel_cb(self, reason):
        self.cancel_reason = reason

    async def _cancel_main(self, reason):
        await self.bot.hub.cancel(self.key, reason)

    def _register(self):
        if self.session is None:
            self.session = self.bot.hub.register(self.key, "Chứng Khoán", self.lobby_ch.id, self.g.host_id, self.cancel_cb)
        self.bot.active_games.add(self.lobby_ch.id)

    def _register_room(self):
        if self.room_ch.id != self.lobby_ch.id:
            self.bot.hub.register(f"ch{self.room_ch.id}", "Chứng Khoán", self.room_ch.id, self.g.host_id, self._cancel_main)
            self.bot.active_games.add(self.room_ch.id)

    async def _cleanup(self):
        self.bot.hub.unregister(self.key)
        self.bot.active_games.discard(self.lobby_ch.id)
        if self.room_ch.id != self.lobby_ch.id:
            self.bot.hub.unregister(f"ch{self.room_ch.id}")
            self.bot.active_games.discard(self.room_ch.id)
        self.cog.detach(self)
        if self.view:
            self.view.stop()

    async def _delayed_room_close(self, delay):
        await asyncio.sleep(delay)
        g = self.g
        try:
            if g.room_kind == "channel":
                await self.room_ch.delete(reason="Hết ván chứng khoán")
            elif g.room_kind == "thread":
                await self.room_ch.edit(archived=True, locked=True)
        except Exception as e:
            print(f"⚠️ Không đóng được phòng chứng khoán: {e}")

    # ==========================================
    # SẢNH CHỜ
    # ==========================================
    def lobby_embed(self):
        g = self.g
        lines = [f"• {self.label(p)}" + (f" — *{AI_KINDS[p.kind][2]}*" if p.is_ai else "") for p in g.players.values()]
        e = discord.Embed(title="📈 SẢNH CHỜ: CHỨNG KHOÁN HƯ CẤU", color=0x2ecc71, description=(
            f"Bạn nhận **{START_CASH:,} xu** và **{ROUNDS} vòng** để làm giàu trên sàn gồm 6 cổ phiếu hư cấu "
            f"(PHO, MEO, NET, BEO, XNG, BNK).\nTin tức thật giả lẫn lộn, mật báo riêng, bán khống, thổi giá... "
            f"ai tỉnh táo nhất sẽ thắng!\n\n"
            f"👑 **Chủ phòng:** <@{g.host_id}>\n"
            f"⏳ **Tự bắt đầu:** <t:{int(self.lobby_deadline)}:R>\n"
            f"🔒 Khi bắt đầu, bot sẽ tạo **phòng riêng** chỉ người chơi mới thấy.\n\n"
            f"👥 **Người chơi ({len(g.players)}/{MAX_PLAYERS}):**\n" + "\n".join(lines)))
        e.set_footer(text="Bấm Tham gia • Chủ phòng: + Bot AI / Bắt đầu ngay • !huy để huỷ")
        return e

    async def _lobby(self):
        g = self.g
        self.lobby_deadline = time.time() + LOBBY_SECONDS
        view = LobbyView(self)
        self.lobby_msg = await self.lobby_ch.send(embed=self.lobby_embed(), view=view)
        g.lobby_msg_id = self.lobby_msg.id
        self.store.save_game(g)
        res = "timeout"
        while True:
            left = self.lobby_deadline - time.time()
            if left <= 0:
                break
            res = await wait_or_cancel(self.session, self.start_event, min(15, left))
            if res in ("done", "cancel"):
                break
        view.stop()
        if res == "cancel":
            await self._end_cancel("🛑 **Sảnh chờ Chứng Khoán đã bị huỷ.**", lobby_only=True)
            return
        if not g.humans():
            await self._end_cancel("⌛ Sảnh chờ đã đóng vì không còn người chơi.", lobby_only=True)
            return
        while len(g.players) < 3 and len(g.players) < MAX_PLAYERS:
            if not self.add_ai():
                break
        g.phase = "trading"
        self.store.save_all(g)

    async def _end_cancel(self, text, lobby_only=False):
        g = self.g
        g.phase = "cancelled"
        self.store.save_game(g)
        try:
            if self.lobby_msg:
                await self.lobby_msg.edit(content=text, embed=None, view=None)
        except discord.HTTPException:
            pass
        if not lobby_only:
            await self.room_ch.send(text)
            if self.room_ch.id != self.lobby_ch.id:
                await self.lobby_ch.send(text)

    # ==========================================
    # TẠO PHÒNG RIÊNG
    # ==========================================
    async def _make_room(self):
        g, ch = self.g, self.lobby_ch
        guild = ch.guild
        members = []
        for uid in g.players:
            if uid > 0:
                m = guild.get_member(uid)
                if m is None:
                    try:
                        m = await guild.fetch_member(uid)
                    except discord.HTTPException:
                        m = None
                if m:
                    members.append(m)
        host_name = g.players[g.host_id].name if g.host_id in g.players else "phong"
        parent = getattr(ch, "parent", None) or ch
        try:
            ow = {
                guild.default_role: discord.PermissionOverwrite(view_channel=False),
                guild.me: discord.PermissionOverwrite(view_channel=True, send_messages=True, embed_links=True,
                                                      attach_files=True, read_message_history=True, manage_channels=True),
            }
            for m in members:
                ow[m] = discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True)
            room = await guild.create_text_channel(
                f"chung-khoan-{slugify(host_name)}", category=getattr(parent, "category", None), overwrites=ow,
                topic="Phòng chơi Chứng Khoán Hư Cấu — tự xoá sau khi kết thúc.", reason="Phòng chứng khoán riêng")
            g.room_id, g.room_kind, self.room_ch = room.id, "channel", room
            return
        except (discord.Forbidden, discord.HTTPException) as e:
            print(f"ℹ️ Không tạo được kênh riêng ({e}), thử luồng riêng tư...")
        try:
            if isinstance(parent, discord.TextChannel):
                th = await parent.create_thread(name=f"chung-khoan-{slugify(host_name)}",
                                                type=discord.ChannelType.private_thread, invitable=False,
                                                auto_archive_duration=60)
                for m in members:
                    try:
                        await th.add_user(m)
                    except discord.HTTPException:
                        pass
                g.room_id, g.room_kind, self.room_ch = th.id, "thread", th
                return
        except (discord.Forbidden, discord.HTTPException) as e:
            print(f"ℹ️ Không tạo được luồng riêng tư ({e}), chơi tại kênh hiện tại.")
        g.room_id, g.room_kind, self.room_ch = ch.id, "same", ch

    # ==========================================
    # LUỒNG CHÍNH
    # ==========================================
    async def run(self):
        g = self.g
        self._register()
        try:
            await self._lobby()
            if g.phase != "trading":
                return
            await self._make_room()
            self.store.save_all(g)
            self._register_room()
            self.cog.attach(self)
            await self._announce_start()
            await self._game(resume=False)
        except Exception:
            traceback.print_exc()
            await self._crash()
        finally:
            await self._cleanup()

    async def resume(self):
        g = self.g
        self._register()
        self._register_room()
        self.cog.attach(self)
        try:
            await self.room_ch.send("♻️ **Bot vừa khởi động lại — ván chứng khoán được khôi phục!** Mọi tài sản và lệnh chờ đều còn nguyên.")
            await self._game(resume=True)
        except Exception:
            traceback.print_exc()
            await self._crash()
        finally:
            await self._cleanup()

    async def _crash(self):
        g = self.g
        g.phase = "cancelled"
        try:
            self.store.save_game(g)
            await self.room_ch.send("⚠️ Có lỗi bất ngờ nên ván chứng khoán phải dừng. Không tính thắng/thua.")
            asyncio.create_task(self._delayed_room_close(30))
        except Exception:
            pass

    async def _announce_start(self):
        g = self.g
        humans = " ".join(f"<@{p.uid}>" for p in g.humans())
        e = discord.Embed(title="🔔 PHIÊN GIAO DỊCH BẮT ĐẦU!", color=0xf1c40f, description=(
            f"Chào mừng đến **sàn chứng khoán hư cấu**! Mỗi người có **{START_CASH:,} xu**, thi đấu **{ROUNDS} vòng**.\n"
            f"💬 Phòng này là nơi để **bàn mưu, dụ dỗ, tung tin đồn**. Tin nhắn của bạn ai cũng thấy — "
            f"hãy cẩn thận ai nói thật, ai nói dối!\n\n" + RULES_TEXT[:1500] + "…"))
        e.set_footer(text="Bấm ❓ Luật trong bảng giá để xem đầy đủ • !huy để huỷ ván")
        await self.room_ch.send(content=humans, embed=e, allowed_mentions=discord.AllowedMentions(users=True))
        if self.room_ch.id != self.lobby_ch.id:
            try:
                await self.lobby_msg.edit(content=f"🔒 **Ván Chứng Khoán đã bắt đầu tại {self.room_ch.mention}!** "
                                                  f"Kết quả sẽ được đăng ở đây khi kết thúc.", embed=None, view=None)
            except discord.HTTPException:
                pass
        else:
            try:
                await self.lobby_msg.edit(content="📈 **Ván Chứng Khoán đang diễn ra!**", embed=None, view=None)
            except discord.HTTPException:
                pass
        await asyncio.sleep(4)

    async def _game(self, resume):
        g = self.g
        need_round = not (resume and not g.settled)
        report = None
        while True:
            if need_round:
                if g.round >= ROUNDS:
                    break
                g.start_round(ROUND_SECONDS)
                self.ready_event.clear()
                self.store.save_all(g)
            need_round = True
            if resume and g.deadline <= time.time():
                g.deadline = time.time() + 20  # khôi phục sau restart: cho thêm 20s để mọi người kịp vào lại
            self.accepting = True
            await self._render_round()
            res = await self._wait_round()
            self.accepting = False
            if res == "cancel":
                await self._abort(self.session.reason if self.session else "host")
                return
            active = any(p.orders or p.ready for p in g.humans())
            g.idle_rounds = 0 if active else g.idle_rounds + 1
            if g.idle_rounds >= IDLE_ROUNDS:
                await self._abort("idle")
                return
            report = g.settle()
            self.store.save_all(g)
            if g.round >= ROUNDS:
                break
        await self._finish()

    async def _abort(self, reason):
        why = {"idle": f"⌛ **Ván chứng khoán bị huỷ vì {IDLE_ROUNDS} vòng liên tiếp không ai giao dịch.**",
               "host": "🛑 **Ván chứng khoán đã bị huỷ theo lệnh `!huy`.** Không tính thắng/thua."}.get(
            reason, "🛑 **Ván chứng khoán đã bị huỷ.**")
        g = self.g
        g.phase = "cancelled"
        self.store.save_game(g)
        if self.view:
            self.view.stop()
        try:
            if self.board_msg:
                await self.board_msg.edit(view=None)
        except discord.HTTPException:
            pass
        await self.room_ch.send(why)
        if self.room_ch.id != self.lobby_ch.id:
            await self.lobby_ch.send(why)
            asyncio.create_task(self._delayed_room_close(20))

    # ==========================================
    # BẢNG GIÁ (MỘT EMBED DUY NHẤT, SỬA LIÊN TỤC)
    # ==========================================
    def _recap_field(self):
        r = self.g.recap
        if not r:
            return None
        lines = []
        nw = r["news"]
        if nw:
            if nw["real"]:
                lines.append(f"📰 “{nw['text']}” → ✅ **THẬT** ({nw['sym']} {pct(nw['dir'] * nw['mag'])})")
            else:
                lines.append(f"📰 “{nw['text']}” → ❌ **TIN GIẢ!** Ai tin theo là dính bẫy")
        if r["secret"]:
            s = r["secret"]
            lines.append(f"🔓 Mật báo giải mã: *{s['text']}* → có thật! ({s['sym']} {pct(s['dir'] * s['mag'])})")
        if r["event"]:
            lines.append(f"🌐 Sự kiện: {r['event']['name']}")
        ch = [f"{s} {pct(r['new'][s] / r['old'][s] - 1):>7}" for s in SYMS]
        lines.append("```\n" + "\n".join("   ".join(ch[i:i + 3]) for i in range(0, 6, 3)) + "\n```")
        sym = max(SYMS, key=lambda s: abs(r["flow"][s]))
        if abs(r["flow"][sym]) >= 500:
            way = "mua ròng" if r["flow"][sym] > 0 else "bán ròng"
            lines.append(f"💸 Dòng tiền mạnh nhất: **{sym}** {way} {abs(r['flow'][sym]):,} xu "
                         f"(tác động giá {pct(r['impact'][sym])})")
        if r["divs"]:
            lines.append("💰 Cổ tức đã chia: " + ", ".join(f"{s} {v:,.2f}/cp" for s, v in r["divs"].items()))
        if r["bankrupt"]:
            lines.append("☠️ **Phá sản:** " + ", ".join(r["bankrupt"]))
        return f"📊 KẾT QUẢ VÒNG {r['round']}", "\n".join(lines)[:1020]

    def _top_lines(self, n=5):
        g = self.g
        rm = (g.recap or {}).get("rank_move", {})
        out = []
        for i, (uid, nw) in enumerate(g.standings()[:n]):
            p = g.players[uid]
            mv = rm.get(str(uid), 0)
            arrow = " 🔼" if mv > 0 else " 🔽" if mv < 0 else ""
            out.append(f"{MEDALS[i] if i < 3 else f'`#{i + 1}`'} {self.label(p)} — **{nw:,.0f}** xu{arrow}")
        return "\n".join(out)

    def _sig(self):
        hs = self.g.humans()
        return (sum(p.ready for p in hs), sum(bool(p.orders) for p in hs))

    def _round_embed(self, has_img):
        g = self.g
        e = discord.Embed(title=f"📈 VÒNG {g.round}/{ROUNDS} — ĐANG GIAO DỊCH", color=0x2ecc71)
        if g.news:
            e.add_field(name="📰 TIN NÓNG (chưa kiểm chứng)",
                        value=f"**{g.news['text']}**\n*~{100 - int(NEWS_REAL_RATE * 100)}% tin là tin đồn giả. Đừng tin tất cả!*",
                        inline=False)
        if g.event:
            e.add_field(name=f"🌐 SỰ KIỆN: {g.event['name']}", value=g.event["desc"], inline=False)
        if g.tips:
            e.add_field(name="📬 MẬT BÁO", inline=False,
                        value=f"Bot vừa gửi **{len(g.tips)} mật báo riêng**. Bấm **📬 Hộp thư mật** để xem — "
                              f"ai nhận thì tự quyết giữ kín hay tung tin (thật hay bịa)!")
        rf = self._recap_field()
        if rf:
            e.add_field(name=rf[0], value=rf[1], inline=False)
        if not has_img:
            e.add_field(name="💹 BẢNG GIÁ", inline=False, value="```\n" + "\n".join(
                f"{s} {g.prices[s]:>8,.2f} {pct(g.prices[s] / g.prev[s] - 1):>7}" for s in SYMS) + "\n```")
        e.add_field(name="🏆 XẾP HẠNG TÀI SẢN", value=self._top_lines(), inline=False)
        sr, so = self._sig()
        n = len(g.humans())
        e.add_field(name="⏱️ CHỐT GIÁ", inline=False, value=(
            f"<t:{int(g.deadline)}:R> • ✅ Xong lượt: **{sr}/{n}** • 📝 Đã đặt lệnh: **{so}/{n}**\n"
            + (f"🔒 Bán khống mở khoá từ vòng {SHORT_FROM}." if g.round < SHORT_FROM else "🔻 Bán khống đã mở.")))
        e.set_footer(text=f"Phí {int(g.fee_rate() * 100)}% • tối đa {int(CAP * 100)}% tài sản/mã • "
                          f"Mọi người bấm ✅ Xong lượt là chốt giá sớm")
        if has_img:
            e.set_image(url="attachment://san_giao_dich.png")
        return e

    async def _render_round(self):
        g = self.g
        img = await draw(si.board_image, g.round, ROUNDS, g.prices, g.prev, g.history,
                         g.news["text"] if g.news else "", g.event["name"] if g.event else "")
        embed = self._round_embed(img is not None)
        if self.view:
            self.view.stop()
        self.view = RoundView(self)
        file = to_file(img, "san_giao_dich.png") if img is not None else None
        sent = False
        if self.board_msg is not None:
            try:
                await self.board_msg.edit(embed=embed, attachments=[file] if file else [], view=self.view)
                sent = True
            except discord.HTTPException:
                self.board_msg = None
                file = to_file(img, "san_giao_dich.png") if img is not None else None
        if not sent:
            kw = {"embed": embed, "view": self.view}
            if file:
                kw["file"] = file
            self.board_msg = await self.room_ch.send(**kw)
        g.board_msg_id = self.board_msg.id
        self.store.save_game(g)
        if g.round > 1:
            try:
                await self.room_ch.send(f"🔔 **Vòng {g.round}** đã mở! [Nhảy tới bảng giá]({self.board_msg.jump_url})",
                                        delete_after=20)
            except discord.HTTPException:
                pass

    async def _wait_round(self):
        g = self.g
        last = self._sig()
        while True:
            left = g.deadline - time.time()
            if left <= 0:
                return "timeout"
            res = await wait_or_cancel(self.session, self.ready_event, min(8, left))
            if res in ("done", "cancel"):
                return res
            sig = self._sig()
            if sig != last:
                last = sig
                try:
                    await self.board_msg.edit(embed=self._round_embed(HAS_PIL and bool(self.board_msg.attachments)))
                except discord.HTTPException:
                    pass

    def _awards(self):
        """Danh hiệu vui cuối ván, tính từ lịch sử tài sản của người chơi thật."""
        hs = [p for p in self.g.humans() if len(p.nw_hist) > 2]
        if not hs:
            return ""
        def moves(p):
            return [(b / a - 1 if a else 0, i + 1) for i, (a, b) in enumerate(zip(p.nw_hist, p.nw_hist[1:]))]
        best = max(((m, r, p) for p in hs for m, r in moves(p)), key=lambda x: x[0])
        worst = min(((m, r, p) for p in hs for m, r in moves(p)), key=lambda x: x[0])
        out = []
        if best[0] > 0.01:
            out.append(f"🏄 **Vua lướt sóng:** <@{best[2].uid}> lãi {best[0] * 100:.1f}% trong riêng vòng {best[1]}")
        if worst[0] < -0.01:
            out.append(f"🪂 **Rơi tự do:** <@{worst[2].uid}> mất {abs(worst[0]) * 100:.1f}% trong riêng vòng {worst[1]}")
        talk = {}
        for _, uid, _ in self.g.rumor_log:
            talk[uid] = talk.get(uid, 0) + 1
        if talk:
            uid, n = max(talk.items(), key=lambda x: x[1])
            if n >= 2:
                out.append(f"🗣️ **Ông trùm tin đồn:** <@{uid}> tung {n} tin đồn")
        thin = min(hs, key=lambda p: sum(abs(m) for m, _ in moves(p)))
        out.append(f"🐢 **Đầu tư an toàn nhất:** <@{thin.uid}>")
        return "\n".join(out)

    # ==========================================
    # KẾT THÚC & THƯỞNG
    # ==========================================
    async def _finish(self):
        g = self.g
        g.phase = "done"
        if self.view:
            self.view.stop()
        try:
            if self.board_msg:
                await self.board_msg.edit(view=None)
        except discord.HTTPException:
            pass

        st = g.standings()
        rank_of = {uid: i + 1 for i, (uid, _) in enumerate(st)}
        ai_ranks = [rank_of[uid] for uid in g.players if g.players[uid].is_ai]
        best_ai = min(ai_ranks) if ai_ranks else None
        rows, db_rows, reward_lines = [], [], []
        scale = REWARD_SCALE.get(len(g.humans()), 1.0)
        today = datetime.now(VN_TZ).date().isoformat()
        top_nw = max(nw for _, nw in st) or 1
        for uid, nw in st:
            p = g.players[uid]
            rk = rank_of[uid]
            reward = 0
            if not p.is_ai:
                base = REWARD_RANK.get(rk) or (REWARD_PROFIT if nw > START_CASH else REWARD_PARTICIPATE)
                if best_ai is not None and rk < best_ai:
                    base += REWARD_BEAT_ALL_AI
                u = self.bot.get_profile(uid)
                if u.get("stock_day") != today:
                    u["stock_day"], u["stock_day_n"] = today, 0
                u["stock_day_n"] += 1
                over = u["stock_day_n"] > DAILY_FULL_GAMES
                reward = int(base * scale * (DAILY_OVER_RATE if over else 1) // 1000 * 1000)
                notes = []
                if scale < 1:
                    notes.append(f"ít người nên thưởng ×{scale:g}")
                if over:
                    notes.append(f"quá {DAILY_FULL_GAMES} ván hôm nay nên chỉ nhận {int(DAILY_OVER_RATE * 100)}%")
                extra = f" *({'; '.join(notes)})*" if notes else ""
                u["name"] = p.name
                u["money"] += reward
                u["stock_games"] = u.get("stock_games", 0) + 1
                u["stock_wins"] = u.get("stock_wins", 0) + (1 if rk == 1 else 0)
                u["stock_best"] = max(u.get("stock_best", 0), int(nw))
                u["stock_gold"] = u.get("stock_gold", 0) + reward
                reward_lines.append(f"{MEDALS[rk - 1] if rk <= 3 else f'`#{rk}`'} <@{uid}> — **{nw:,.0f}** xu "
                                    f"({(nw / START_CASH - 1) * 100:+.1f}%) → **+{reward:,} Vàng**{extra}")
            else:
                reward_lines.append(f"{MEDALS[rk - 1] if rk <= 3 else f'`#{rk}`'} {self.label(p)} — **{nw:,.0f}** xu "
                                    f"({(nw / START_CASH - 1) * 100:+.1f}%)")
            rows.append((self.plain(p), f"{nw:,.0f}", nw / top_nw, f"{(nw / START_CASH - 1) * 100:+.1f}% so với vốn"
                         + (f" • +{reward:,} Vàng" if reward else "")))
            db_rows.append((uid, p.name, int(p.is_ai), nw, rk, reward))
        self.store.save_results(g, db_rows)
        self.store.save_game(g)
        await self.bot.save_system()

        winner = g.players[st[0][0]]
        embed = discord.Embed(title="🏁 KẾT THÚC PHIÊN GIAO DỊCH", color=0xf1c40f, description=(
            f"👑 **Quán quân:** {self.label(winner)} với **{st[0][1]:,.0f} xu**!\n\n"
            f"**🎁 BẢNG PHONG THƯỞNG:**\n" + "\n".join(reward_lines)))
        aw = self._awards()
        if aw:
            embed.add_field(name="🏅 DANH HIỆU", value=aw, inline=False)
        if g.rumor_log:
            rl = [f"• Vòng {r}: <@{uid}> — “{t[:90]}”" for r, uid, t in g.rumor_log[:10]]
            embed.add_field(name="🕵️ AI ĐÃ TUNG TIN ĐỒN ẨN DANH?", value="\n".join(rl)[:1000], inline=False)
        if g.room_kind != "same":
            embed.set_footer(text=f"Phòng riêng sẽ tự đóng sau {ROOM_KEEP_SECONDS // 60} phút.")

        lb_img = await draw(leaderboard_image, "KẾT QUẢ CHỨNG KHOÁN", f"Tổng tài sản sau vòng {g.round} • vốn đầu {START_CASH:,} xu", rows)
        nw_img = await draw(si.networth_chart, [(self.plain(g.players[uid]), g.players[uid].nw_hist) for uid, _ in st])
        log_lines = [f"CHỨNG KHOÁN HƯ CẤU — {time.strftime('%d/%m/%Y %H:%M')}"] + g.log
        if g.rumor_log:
            log_lines.append("\nTIN ĐỒN ẨN DANH:")
            log_lines += [f"Vòng {r}: {g.players[uid].name if uid in g.players else uid}: {t}" for r, uid, t in g.rumor_log]
        log_lines.append("\nKẾT QUẢ:")
        log_lines += [f"#{rank_of[uid]} {self.plain(g.players[uid])}: {nw:,.0f} xu" for uid, nw in st]

        targets = [self.room_ch] + ([self.lobby_ch] if self.room_ch.id != self.lobby_ch.id else [])
        for ch in targets:
            e = embed.copy()
            kw = {}
            if lb_img is not None:
                e.set_image(url="attachment://ket_qua_chung_khoan.png")
                kw["file"] = to_file(lb_img, "ket_qua_chung_khoan.png")
            await ch.send(embed=e, allowed_mentions=NO_PING, **kw)
            if nw_img is not None:
                await ch.send(file=to_file(nw_img, "tai_san_qua_cac_vong.png"))
            await ch.send("📎 **Nhật ký phiên giao dịch** (file .txt):", file=text_file(log_lines, "nhat_ky_chung_khoan.txt"))
        if g.room_kind != "same":
            asyncio.create_task(self._delayed_room_close(ROOM_KEEP_SECONDS))


# ==========================================
# GIAO DIỆN: SẢNH CHỜ
# ==========================================
class LobbyView(View):
    def __init__(self, room):
        super().__init__(timeout=LOBBY_SECONDS + 120)
        self.room = room

    async def _refresh(self, interaction):
        await interaction.response.edit_message(embed=self.room.lobby_embed(), view=self)

    @discord.ui.button(label="Tham gia", style=discord.ButtonStyle.success, emoji="📈", row=0)
    async def join(self, interaction: discord.Interaction, button: Button):
        r, g = self.room, self.room.g
        uid = interaction.user.id
        if g.phase != "lobby":
            return await interaction.response.send_message("⚠️ Ván đã bắt đầu!", ephemeral=True)
        if uid in g.players:
            return await interaction.response.send_message("⚠️ Bạn đã có tên trong sảnh rồi!", ephemeral=True)
        if r.banned(uid):
            return await interaction.response.send_message("⛔ Bạn đang bị cấm dùng bot.", ephemeral=True)
        if len(g.players) >= MAX_PLAYERS:
            return await interaction.response.send_message("❌ Sảnh đã đầy!", ephemeral=True)
        if r.cog.user_room.get(uid) not in (None, r):
            return await interaction.response.send_message("⚠️ Bạn đang ở trong một ván chứng khoán khác!", ephemeral=True)
        p = Player(uid, interaction.user.display_name)
        g.players[uid] = p
        r.store.save_player(g, p)
        await self._refresh(interaction)

    @discord.ui.button(label="Rời sảnh", style=discord.ButtonStyle.secondary, emoji="🚪", row=0)
    async def leave(self, interaction: discord.Interaction, button: Button):
        r, g = self.room, self.room.g
        uid = interaction.user.id
        if uid not in g.players:
            return await interaction.response.send_message("Bạn chưa tham gia sảnh này.", ephemeral=True)
        if uid == g.host_id:
            return await interaction.response.send_message("⛔ Chủ phòng không thể rời — dùng `!huy` để huỷ sảnh.", ephemeral=True)
        del g.players[uid]
        r.store.remove_player(g, uid)
        await self._refresh(interaction)

    @discord.ui.button(label="+ Bot AI", style=discord.ButtonStyle.secondary, emoji="🤖", row=0)
    async def add_ai(self, interaction: discord.Interaction, button: Button):
        r, g = self.room, self.room.g
        if interaction.user.id != g.host_id:
            return await interaction.response.send_message("⛔ Chỉ chủ phòng mới thêm được Bot AI!", ephemeral=True)
        if g.phase != "lobby":
            return await interaction.response.send_message("⚠️ Ván đã bắt đầu!", ephemeral=True)
        if sum(p.is_ai for p in g.players.values()) >= MAX_AI or not r.add_ai():
            return await interaction.response.send_message("❌ Đã đủ Bot AI hoặc sảnh đầy.", ephemeral=True)
        await self._refresh(interaction)

    @discord.ui.button(label="Bắt đầu ngay", style=discord.ButtonStyle.danger, emoji="🔥", row=0)
    async def start(self, interaction: discord.Interaction, button: Button):
        if interaction.user.id != self.room.g.host_id:
            return await interaction.response.send_message("⛔ Chỉ chủ phòng mới được bắt đầu sớm!", ephemeral=True)
        await interaction.response.send_message("🔥 Đang mở phòng riêng...", ephemeral=True)
        self.room.start_event.set()

    @discord.ui.button(label="Luật chơi", style=discord.ButtonStyle.primary, emoji="📖", row=1)
    async def rules(self, interaction: discord.Interaction, button: Button):
        await interaction.response.send_message(embed=rules_embed(), ephemeral=True)


# ==========================================
# GIAO DIỆN: GIAO DỊCH
# ==========================================
class QtyModal(Modal):
    def __init__(self, room, side, sym):
        g = room.g
        super().__init__(title=f"{SIDE_VN[side]} {sym} — giá {g.prices[sym]:,.2f}"[:45])
        self.room, self.side, self.sym = room, side, sym
        self.qty = TextInput(label="Số lượng cổ phiếu (VD: 25 · 50% · max)", placeholder="Nhập số, 50% hoặc max",
                             max_length=9, required=True)
        self.add_item(self.qty)

    async def on_submit(self, interaction: discord.Interaction):
        r, g = self.room, self.room.g
        p = g.players.get(interaction.user.id)
        if p is None or p.is_ai:
            return await interaction.response.send_message("❌ Bạn không có trong ván này.", ephemeral=True)
        if not r.accepting or time.time() > g.deadline + 1:
            return await interaction.response.send_message("⏰ Đã chốt giá, lệnh không được ghi nhận.", ephemeral=True)
        ok, msg = g.queue_order(p, self.side, self.sym, self.qty.value)
        if ok:
            r.store.save_player(g, p)
        await interaction.response.send_message(msg + "\n" + r.pending_text(p), ephemeral=True)


class SymbolPick(Select):
    def __init__(self, room, side, options):
        super().__init__(placeholder=f"Chọn mã để {SIDE_VN[side]}...", options=options)
        self.room, self.side = room, side

    async def callback(self, interaction: discord.Interaction):
        await interaction.response.send_modal(QtyModal(self.room, self.side, self.values[0]))


class RumorModal(Modal, title="Tung tin ẩn danh (lộ mặt cuối ván)"):
    text = TextInput(label="Nội dung tin đồn (thật hay bịa tuỳ bạn)", style=discord.TextStyle.paragraph,
                     max_length=140, required=True, placeholder="VD: Nghe nói BEO sắp bị điều tra...")

    def __init__(self, room):
        super().__init__()
        self.room = room

    async def on_submit(self, interaction: discord.Interaction):
        r, g = self.room, self.room.g
        p = g.players.get(interaction.user.id)
        if p is None or p.is_ai:
            return await interaction.response.send_message("❌ Bạn không có trong ván này.", ephemeral=True)
        if not r.accepting:
            return await interaction.response.send_message("⏰ Đã chốt giá rồi.", ephemeral=True)
        if p.rumor_round == g.round:
            return await interaction.response.send_message("⚠️ Mỗi vòng bạn chỉ được tung 1 tin đồn.", ephemeral=True)
        p.rumor_round = g.round
        txt = " ".join(self.text.value.split())
        g.rumor_log.append([g.round, p.uid, txt])
        r.store.save_player(g, p)
        r.store.save_game(g)
        e = discord.Embed(title="🗣️ TIN ĐỒN ẨN DANH", description=f"“{txt}”", color=0x95a5a6)
        e.set_footer(text="Không rõ thật hay giả — tự chịu trách nhiệm khi giao dịch!")
        await r.room_ch.send(embed=e, allowed_mentions=NO_PING)
        await interaction.response.send_message("📢 Đã đăng ẩn danh. (Cuối ván bot sẽ công bố ai đã nói gì!)", ephemeral=True)


class RoundView(View):
    def __init__(self, room):
        super().__init__(timeout=ROUND_SECONDS + 180)
        self.room = room
        locked = room.g.round < SHORT_FROM
        self.short_btn.disabled = locked
        self.cover_btn.disabled = locked

    async def _get(self, interaction):
        g = self.room.g
        p = g.players.get(interaction.user.id)
        if p is None or p.is_ai:
            await interaction.response.send_message("❌ Bạn không phải người chơi của ván này!", ephemeral=True)
            return None
        return p

    async def _order(self, interaction, side):
        r, g = self.room, self.room.g
        p = await self._get(interaction)
        if p is None:
            return
        if not r.accepting or time.time() > g.deadline + 1:
            return await interaction.response.send_message("⏰ Đang chốt giá, chờ vòng sau nhé!", ephemeral=True)
        opts = []
        for s in SYMS:
            mx = g.max_qty(p, side, s)
            if side in ("SELL", "COVER") and mx <= 0:
                continue
            chg = g.prices[s] / g.prev[s] - 1
            opts.append(discord.SelectOption(
                label=f"{s} — {STOCKS[s]['name']}", value=s,
                description=f"Giá {g.prices[s]:,.2f} • {pct(chg)} • tối đa {mx} cp"[:100]))
        if not opts:
            what = "cổ phiếu để bán" if side == "SELL" else "vị thế bán khống để mua lại"
            return await interaction.response.send_message(f"ℹ️ Bạn không có {what}.", ephemeral=True)
        v = View(timeout=60)
        v.add_item(SymbolPick(r, side, opts))
        await interaction.response.send_message(f"**{SIDE_VN[side]}** — chọn mã:", view=v, ephemeral=True)

    @discord.ui.button(label="Mua", style=discord.ButtonStyle.success, emoji="🟢", row=0)
    async def buy_btn(self, interaction: discord.Interaction, button: Button):
        await self._order(interaction, "BUY")

    @discord.ui.button(label="Bán", style=discord.ButtonStyle.danger, emoji="🔴", row=0)
    async def sell_btn(self, interaction: discord.Interaction, button: Button):
        await self._order(interaction, "SELL")

    @discord.ui.button(label="Bán khống", style=discord.ButtonStyle.secondary, emoji="🔻", row=0)
    async def short_btn(self, interaction: discord.Interaction, button: Button):
        await self._order(interaction, "SHORT")

    @discord.ui.button(label="Mua lại", style=discord.ButtonStyle.secondary, emoji="🔺", row=0)
    async def cover_btn(self, interaction: discord.Interaction, button: Button):
        await self._order(interaction, "COVER")

    @discord.ui.button(label="Danh mục", style=discord.ButtonStyle.primary, emoji="💼", row=1)
    async def portfolio_btn(self, interaction: discord.Interaction, button: Button):
        r, g = self.room, self.room.g
        p = await self._get(interaction)
        if p is None:
            return
        await interaction.response.defer(ephemeral=True)
        px = g.prices
        net = g.net_worth(p)
        rank = [uid for uid, _ in g.standings()].index(p.uid) + 1
        rows = []
        for s, v in p.longs.items():
            avg = v["c"] / v["q"]
            rows.append((s, "LONG", v["q"], avg, px[s], (px[s] - avg) / avg, v["q"] * px[s]))
        for s, v in p.shorts.items():
            avg = v["c"] / v["q"]
            rows.append((s, "SHORT", v["q"], avg, px[s], (avg - px[s]) / avg, v["q"] * px[s]))
        pend = [f"{SIDE_VN[a]} {q} {y}" for a, y, q in p.orders]
        free = max(0, p.cash - g.locked(p))
        img = await draw(si.portfolio_image, p.name, p.cash, free, net, rank, len(g.players), rows, pend, g.round, ROUNDS)
        last = ("\n✅ **Lệnh đã khớp vòng trước:** " + " • ".join(p.last_exec)) if p.last_exec else ""
        if img is not None:
            await interaction.followup.send(content=(r.pending_text(p) + last).strip() or None,
                                            file=to_file(img, "danh_muc.png"), ephemeral=True)
        else:
            e = discord.Embed(title=f"💼 DANH MỤC — Hạng {rank}/{len(g.players)}", color=0x3498db,
                              description=f"💰 Tiền mặt: **{p.cash:,.0f}** • Khả dụng: **{free:,.0f}** • Tổng tài sản: **{net:,.0f}**")
            for s, side, q, avg, price, pl, val in rows:
                e.add_field(name=f"{s} {'(KHỐNG)' if side == 'SHORT' else ''}",
                            value=f"{q} cp • vốn {avg:,.2f} • nay {price:,.2f} • {pct(pl)}", inline=False)
            await interaction.followup.send(embed=e, content=(r.pending_text(p) + last).strip() or None, ephemeral=True)

    @discord.ui.button(label="Hộp thư mật", style=discord.ButtonStyle.primary, emoji="📬", row=1)
    async def mail_btn(self, interaction: discord.Interaction, button: Button):
        g = self.room.g
        p = await self._get(interaction)
        if p is None:
            return
        tip = g.tips.get(str(p.uid))
        if tip:
            e = discord.Embed(title=f"📬 MẬT BÁO VÒNG {g.round}", description=tip["text"], color=0x9b59b6)
            e.set_footer(text="Chỉ mình bạn thấy. Giữ kín để kiếm lời, hay tung tin ở phòng chung — tuỳ bạn!")
            await interaction.response.send_message(embed=e, ephemeral=True)
        else:
            await interaction.response.send_message("📭 Vòng này bạn không nhận được thư mật nào.", ephemeral=True)

    @discord.ui.button(label="Tung tin ẩn danh", style=discord.ButtonStyle.secondary, emoji="📢", row=1)
    async def rumor_btn(self, interaction: discord.Interaction, button: Button):
        p = await self._get(interaction)
        if p is None:
            return
        if not self.room.accepting:
            return await interaction.response.send_message("⏰ Đang chốt giá.", ephemeral=True)
        await interaction.response.send_modal(RumorModal(self.room))

    @discord.ui.button(label="Biểu đồ", style=discord.ButtonStyle.secondary, emoji="📈", row=1)
    async def chart_btn(self, interaction: discord.Interaction, button: Button):
        g = self.room.g
        await interaction.response.defer(ephemeral=True)
        img = await draw(si.stock_chart, g.history)
        if img is not None:
            await interaction.followup.send(file=to_file(img, "bieu_do.png"), ephemeral=True)
        else:
            await interaction.followup.send("```\n" + "\n".join(
                f"{s}: " + " → ".join(f"{v:,.1f}" for v in g.history[s][-6:]) for s in SYMS) + "\n```", ephemeral=True)

    @discord.ui.button(label="Xong lượt", style=discord.ButtonStyle.success, emoji="✅", row=2)
    async def ready_btn(self, interaction: discord.Interaction, button: Button):
        r, g = self.room, self.room.g
        p = await self._get(interaction)
        if p is None:
            return
        if not r.accepting:
            return await interaction.response.send_message("⏰ Đang chốt giá.", ephemeral=True)
        p.ready = True
        r.store.save_player(g, p)
        await interaction.response.send_message("✅ Đã chốt lượt. Khi **mọi người** cùng bấm Xong, giá sẽ được chốt sớm.", ephemeral=True)
        if r.all_ready():
            r.ready_event.set()

    @discord.ui.button(label="Xoá lệnh", style=discord.ButtonStyle.secondary, emoji="🧹", row=2)
    async def clear_btn(self, interaction: discord.Interaction, button: Button):
        r, g = self.room, self.room.g
        p = await self._get(interaction)
        if p is None:
            return
        if not r.accepting:
            return await interaction.response.send_message("⏰ Đang chốt giá.", ephemeral=True)
        p.orders = []
        p.ready = False
        r.store.save_player(g, p)
        await interaction.response.send_message("🧹 Đã xoá toàn bộ lệnh chờ của bạn.", ephemeral=True)

    @discord.ui.button(label="Xếp hạng", style=discord.ButtonStyle.secondary, emoji="🏆", row=2)
    async def rank_btn(self, interaction: discord.Interaction, button: Button):
        g = self.room.g
        await interaction.response.defer(ephemeral=True)
        st = g.standings()
        top = st[0][1] or 1
        rows = [(self.room.plain(g.players[uid]), f"{nw:,.0f}", nw / top, f"{(nw / START_CASH - 1) * 100:+.1f}% so với vốn")
                for uid, nw in st]
        img = await draw(leaderboard_image, "XẾP HẠNG TÀI SẢN", f"Sau vòng {max(0, g.round - 1)}/{ROUNDS}", rows)
        if img is not None:
            await interaction.followup.send(file=to_file(img, "xep_hang.png"), ephemeral=True)
        else:
            await interaction.followup.send(self.room._top_lines(12), ephemeral=True)

    @discord.ui.button(label="Luật", style=discord.ButtonStyle.secondary, emoji="❓", row=2)
    async def rules_btn(self, interaction: discord.Interaction, button: Button):
        await interaction.response.send_message(embed=rules_embed(), ephemeral=True)


# ==========================================
# COG
# ==========================================
class StockCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.store = Store("stock_game.db")
        self.store.prune()
        self.rooms = {}        # lobby_channel_id -> StockRoom
        self.user_room = {}    # uid -> StockRoom
        self._resumed = False

    def attach(self, room):
        self.rooms[room.lobby_ch.id] = room
        for uid in room.g.players:
            if uid > 0:
                self.user_room[uid] = room

    def detach(self, room):
        self.rooms.pop(room.lobby_ch.id, None)
        for uid in [u for u, r in self.user_room.items() if r is room]:
            self.user_room.pop(uid, None)

    async def _fetch_channel(self, cid):
        if not cid:
            return None
        ch = self.bot.get_channel(cid)
        if ch is None:
            try:
                ch = await self.bot.fetch_channel(cid)
            except discord.HTTPException:
                return None
        if isinstance(ch, discord.Thread) and ch.archived:
            try:
                await ch.edit(archived=False)
            except discord.HTTPException:
                pass
        return ch

    @commands.Cog.listener()
    async def on_ready(self):
        if self._resumed:
            return
        self._resumed = True
        asyncio.create_task(self._resume_all())

    async def _resume_all(self):
        await asyncio.sleep(3)
        for g in self.store.load_active():
            try:
                lobby = await self._fetch_channel(g.lobby_channel_id)
                if g.phase == "lobby" or lobby is None or time.time() - g.created > 6 * 3600:
                    g.phase = "cancelled"
                    self.store.save_game(g)
                    if lobby and g.phase == "cancelled":
                        try:
                            await lobby.send("🛑 Một sảnh/ván Chứng Khoán đã bị đóng vì bot khởi động lại.", delete_after=30)
                        except discord.HTTPException:
                            pass
                    continue
                room_ch = await self._fetch_channel(g.room_id) or None
                if room_ch is None:
                    g.phase = "cancelled"
                    self.store.save_game(g)
                    continue
                r = StockRoom(self, g, lobby)
                r.room_ch = room_ch
                asyncio.create_task(r.resume())
                print(f"♻️ Khôi phục ván chứng khoán #{g.id} (vòng {g.round})")
            except Exception:
                traceback.print_exc()

    @commands.command(name="chungkhoan", aliases=["ck", "stock", "cophieu"])
    @commands.guild_only()
    async def chungkhoan(self, ctx, sub: str = None):
        sub = (sub or "").lower()
        if sub in ("luat", "huongdan", "help", "rule", "rules"):
            return await ctx.send(embed=rules_embed())
        if sub in ("bxh", "top", "xephang"):
            return await self._leaderboard(ctx)
        if ctx.channel.id in self.bot.active_games:
            return await ctx.send("⚠️ Kênh này đang có một trò chơi khác diễn ra!")
        try:
            ac = self.bot.get_cog("AdminTools")
            if ac and ac.is_banned(ctx.author.id):
                return
        except Exception:
            pass
        if ctx.author.id in self.user_room:
            return await ctx.send("⚠️ Bạn đang ở trong một ván chứng khoán khác!")
        g = Game(ctx.guild.id, ctx.channel.id, ctx.author.id)
        g.players[ctx.author.id] = Player(ctx.author.id, ctx.author.display_name)
        self.bot.active_games.add(ctx.channel.id)
        room = StockRoom(self, g, ctx.channel)
        self.rooms[ctx.channel.id] = room
        self.user_room[ctx.author.id] = room
        asyncio.create_task(room.run())

    @commands.command(name="bxhck", aliases=["topck"])
    async def bxhck(self, ctx):
        await self._leaderboard(ctx)

    async def _leaderboard(self, ctx):
        data = self.bot.db
        ranked = [u for u in data.values() if u.get("stock_games", 0) > 0]
        ranked.sort(key=lambda u: (u.get("stock_wins", 0), u.get("stock_best", 0)), reverse=True)
        ranked = ranked[:10]
        top = max([u.get("stock_wins", 0) for u in ranked] or [1]) or 1
        rows = [(u.get("name", "Người chơi"), f"{u.get('stock_wins', 0)} hạng nhất", u.get("stock_wins", 0) / top,
                 f"{u.get('stock_games', 0)} ván • kỷ lục {u.get('stock_best', 0):,} xu • {u.get('stock_gold', 0):,} Vàng")
                for u in ranked]
        img = await draw(leaderboard_image, "CAO THỦ CHỨNG KHOÁN", "Xếp theo số ván về nhất", rows)
        e = discord.Embed(title="🏆 CAO THỦ CHỨNG KHOÁN", color=0xffd700)
        if img is not None:
            e.set_image(url="attachment://bxh_chung_khoan.png")
            return await ctx.send(embed=e, file=to_file(img, "bxh_chung_khoan.png"))
        e.description = "\n".join(f"`#{i + 1}` **{n}** — {v} • {s}" for i, (n, v, _, s) in enumerate(rows)) or "Chưa có dữ liệu."
        await ctx.send(embed=e)


async def setup(bot):
    try:  # tự thêm game vào menu !trochoi, không cần sửa game_hub.py
        import game_hub
        game_hub.GAMES.setdefault("chungkhoan", (
            "📈", "Chứng Khoán Hư Cấu", "!chungkhoan", "1–12 người",
            "6 cổ phiếu hư cấu, tin thật/giả, mật báo, bán khống, thổi giá. Phòng riêng, 10 vòng."))
    except Exception:
        pass
    await bot.add_cog(StockCog(bot))
