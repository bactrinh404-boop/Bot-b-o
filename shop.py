"""
shop.py — Cửa hàng bot (extension mới)

Lệnh:
  !cuahang (alias: !shop)        — Mở cửa hàng, chọn món ở menu để mua.
  !check [mã]                    — Không có mã: xem các đơn của bạn (kèm mã). Có mã: xem chi tiết đơn đó.
                                   Admin xem được mọi mã và gõ  !check <mã> xong  để đánh dấu đã giao.
  !logshop [số] [@người|ID] [cho] — (Admin) Nhật ký mua hàng. Thêm "cho" để chỉ xem đơn đang chờ xử lý.

Mọi đơn đều có MÃ dạng SH-XXXXXX và được ghi vào shop_orders.json.
  • Món "Tác động" (cấm bot / mute, chọn 1–60 phút, giá tính theo phút): bot áp dụng NGAY, đơn ghi là đã xử lý.
  • Món Gradient / Custom Name / Custom Role: bot chỉ thu tiền + ghi yêu cầu → Admin cấp thủ công theo mã.
    Hạn thuê tính từ lúc mua.
"""
import asyncio
import json
import os
import random
import re
import time
from datetime import datetime, timedelta, timezone

import discord
from discord.ext import commands
from discord.ui import Modal, Select, TextInput, View

UserSelect = getattr(discord.ui, "UserSelect", None)  # discord.py < 2.1 không có → dùng ô nhập ID

from game_images import HAS_PIL, ImageDraw, T, coin, fit_font, get_font, gradient, mix, rounded, shadow_text, text_w, to_file

ORDERS_FILE = "shop_orders.json"
VN_TZ = timezone(timedelta(hours=7))
CODE_CHARS = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # bỏ I, O, 0, 1 cho khỏi nhầm
M, B = 1_000_000, 1_000_000_000

# kind: "order" = người mua nhập yêu cầu, Admin cấp • "target" = chọn người, bot tự áp dụng
ITEMS = {
    "gradient": dict(group="perm", name="Gradient", price=10 * B, kind="order", days=None,
                     desc="Tên gradient 2 màu, dùng vĩnh viễn", ask="Hai màu (vd: #ff0066 #6600ff)"),
    "name": dict(group="perm", name="Custom Name", price=3_000_000_000, kind="order", days=None,
                 desc="Tên hiển thị tuỳ chỉnh, vĩnh viễn", ask="Tên bạn muốn dùng"),
    "r_gradient": dict(group="rent", name="Gradient (8 ngày)", price=1_000 * M, kind="order", days=8,
                       desc="Thuê gradient 2 màu trong 8 ngày", ask="Hai màu (vd: #ff0066 #6600ff)"),
    "r_name": dict(group="rent", name="Custom Name (1 tuần)", price=300 * M, kind="order", days=7,
                   desc="Thuê tên tuỳ chỉnh trong 7 ngày", ask="Tên bạn muốn dùng"),
    "r_role": dict(group="rent", name="Custom Role (1 tuần)", price=500 * M, kind="order", days=7,
                   desc="Thuê role riêng trong 7 ngày", ask="Tên role + màu (vd: Vua #ffcc00)"),
    "ban": dict(group="act", name="Cấm chơi bot", price=100 * M, kind="target", days=None,
                desc="Giá theo phút • Người bị chọn không dùng được bot"),
    "mute": dict(group="act", name="Mute người khác", price=None, kind="target", days=None,  # None = giá vô cực, không ai mua được
                 desc="Giá vô cực • Người bị chọn không chat được"),
}
SECTIONS = (("perm", "VĨNH VIỄN", (241, 196, 15)), ("rent", "CHO THUÊ", (26, 188, 156)),
            ("act", "TÁC ĐỘNG NGƯỜI KHÁC", (231, 76, 60)))
GROUP_COLOR = {g: c for g, _, c in SECTIONS}
MUTED = (150, 165, 190)


MINUTES = (1, 5, 10, 30, 60)  # thời gian chọn được cho món tác động; giá = giá/phút x số phút


def price_text(it):
    if it["price"] is None:
        return "Vô cực"
    return vnd(it["price"]) + ("/phút" if it["kind"] == "target" else "")


def vnd(v):
    return f"{v / B:g} tỷ" if v >= B else f"{v / M:g} triệu"


def shop_image():
    """Bảng giá: 3 nhóm, mỗi món một thẻ có vạch màu bên trái và nhãn giá bên phải."""
    if not HAS_PIL:
        return None
    W, RH, SH = 820, 64, 46
    H = 104 + len(SECTIONS) * SH + len(ITEMS) * RH + 20
    img = gradient(W, H, (12, 16, 28), (20, 26, 44))
    d = ImageDraw.Draw(img)
    d.rectangle([28, 24, 33, 62], fill=(241, 196, 15))
    shadow_text(d, (46, 20), T("CỬA HÀNG"), get_font(34), (255, 255, 255))
    d.text((W - 28, 42), T("Mỗi đơn có MÃ • !check để xem"), font=get_font(15, False), fill=MUTED, anchor="rm")
    y = 92
    for g, title, col in SECTIONS:
        d.text((28, y + 14), T(title), font=get_font(14), fill=col)
        d.line([(28 + text_w(d, T(title), get_font(14)) + 14, y + 22), (W - 28, y + 22)], fill=mix((20, 26, 44), col, 0.35), width=1)
        y += SH
        for it in (i for i in ITEMS.values() if i["group"] == g):
            rounded(d, [20, y, W - 20, y + RH - 8], r=12, fill=mix((24, 30, 48), col, 0.07), outline=(46, 56, 80))
            rounded(d, [20, y, 28, y + RH - 8], r=4, fill=col)
            nm = T(it["name"])
            d.text((46, y + 10), nm, font=fit_font(d, nm, 20, 360), fill=(244, 247, 252))
            ds = T(it["desc"])
            d.text((46, y + 34), ds, font=fit_font(d, ds, 13, 430, False), fill=MUTED)
            pr = T(price_text(it))
            pw = int(text_w(d, pr, get_font(20))) + 62
            rounded(d, [W - 36 - pw, y + 8, W - 36, y + RH - 16], r=20, fill=(46, 38, 12), outline=mix((46, 38, 12), col, 0.5))
            coin(d, W - 36 - pw + 26, y + 28, 8)
            d.text((W - 54, y + 28), pr, font=get_font(20), fill=(255, 224, 120), anchor="rm")
            y += RH
    return img


def short_time(ts):
    return datetime.fromtimestamp(ts, VN_TZ).strftime("%d/%m %H:%M")


async def _draw(fn, *a):
    if not HAS_PIL:
        return None
    try:
        return await asyncio.to_thread(fn, *a)
    except Exception as e:
        print(f"⚠️ Lỗi vẽ ảnh cửa hàng: {e}")
        return None


def receipt_embed(o, title="🧾 ĐƠN HÀNG"):
    done = o["status"] == "done"
    e = discord.Embed(title=title, color=0x2ecc71 if done else 0xf39c12)
    e.add_field(name="Mã đơn", value=f"`{o['code']}`", inline=True)
    e.add_field(name="Sản phẩm", value=o["item"], inline=True)
    e.add_field(name="Giá", value=f"{o['price']:,} Vàng", inline=True)
    e.add_field(name="Người mua", value=f"<@{o['uid']}> • <t:{int(o['ts'])}:f>", inline=False)
    if o.get("expires"):
        gone = "đã hết hạn" if o["expires"] < time.time() else "còn dùng được"
        e.add_field(name="Hạn dùng", value=f"<t:{int(o['expires'])}:f> (<t:{int(o['expires'])}:R>) • {gone}", inline=False)
    elif ITEMS.get(o["key"], {}).get("group") == "perm":
        e.add_field(name="Hạn dùng", value="Vĩnh viễn", inline=False)
    if o.get("detail"):
        e.add_field(name="Yêu cầu / mục tiêu", value=discord.utils.escape_markdown(o["detail"])[:500], inline=False)
    e.add_field(name="Trạng thái", inline=False,
                value="✅ Đã xử lý" + (f" bởi {o['done_by']}" if o.get("done_by") else "") if done else "⏳ Chờ Admin cấp quyền lợi")
    return e


class OrderModal(Modal):
    """Món cần Admin cấp: người mua ghi yêu cầu (tên, màu...). Bấm Gửi = bị trừ tiền."""

    def __init__(self, cog, key):
        item = ITEMS[key]
        super().__init__(title=f"{item['name']} — {vnd(item['price'])}"[:45])
        self.cog, self.key = cog, key
        self.detail = TextInput(label=item["ask"][:45], max_length=100,
                                placeholder=f"Bấm Gửi = trừ {item['price']:,} Vàng")
        self.add_item(self.detail)

    async def on_submit(self, it: discord.Interaction):
        o, err = await self.cog.purchase(it, self.key, detail=str(self.detail.value).strip())
        if err:
            return await it.response.send_message(err, ephemeral=True)
        await it.response.send_message("✅ **Mua thành công!** Đưa mã này cho Admin để nhận quyền lợi.",
                                       embed=receipt_embed(o, "🧾 MUA THÀNH CÔNG"), ephemeral=True)


class TargetModal(Modal):
    """Dự phòng khi discord.py cũ: nhập ID hoặc @mention của người bị tác động. Bấm Gửi = bị trừ tiền."""

    def __init__(self, cog, key):
        item = ITEMS[key]
        super().__init__(title=f"{item['name']} — {price_text(item)}"[:45])
        self.cog, self.key = cog, key
        self.who = TextInput(label="ID hoặc @mention người bị chọn", max_length=40)
        self.mins = TextInput(label=f"Số phút ({MINUTES[0]}–{MINUTES[-1]})", max_length=3, default=str(MINUTES[0]),
                              placeholder=f"Bấm Gửi = trừ {item['price']:,} Vàng x số phút")
        self.add_item(self.who)
        self.add_item(self.mins)

    async def on_submit(self, it: discord.Interaction):
        m = re.search(r"\d{15,20}", str(self.who.value))
        t = it.guild.get_member(int(m.group())) if m and it.guild else None
        if t is None:
            return await it.response.send_message("❌ Không thấy người này trong server.", ephemeral=True)
        mins = str(self.mins.value).strip()
        if not mins.isdigit() or not MINUTES[0] <= int(mins) <= MINUTES[-1]:
            return await it.response.send_message(f"❌ Số phút phải từ {MINUTES[0]} đến {MINUTES[-1]}.", ephemeral=True)
        await it.response.defer(ephemeral=True)
        o, err = await self.cog.purchase(it, self.key, target=t, minutes=int(mins))
        if err:
            return await it.followup.send(err, ephemeral=True)
        await it.followup.send("✅ **Đã áp dụng ngay!**", embed=receipt_embed(o, "🧾 MUA THÀNH CÔNG"), ephemeral=True)


if UserSelect is not None:
    class TargetView(View):
        """Món tác động: chọn người + thời gian rồi bấm Xác nhận (món đắt, tránh bấm nhầm)."""

        def __init__(self, cog, key, uid):
            super().__init__(timeout=120)
            self.cog, self.key, self.uid, self.target, self.minutes = cog, key, uid, None, MINUTES[0]

        def summary(self):
            item = ITEMS[self.key]
            who = f"**{self.target.display_name}**" if self.target else "*(chưa chọn người)*"
            return (f"**{item['name']}** → {who} • **{self.minutes} phút**\n"
                    f"Xác nhận sẽ trừ **{item['price'] * self.minutes:,}** Vàng.")

        @discord.ui.select(cls=UserSelect, placeholder="👤 Chọn người bị tác động...", min_values=1, max_values=1)
        async def pick(self, it: discord.Interaction, select: UserSelect):
            if it.user.id != self.uid:
                return await it.response.send_message("⛔ Menu này không phải của bạn.", ephemeral=True)
            v = select.values[0]
            self.target = (it.guild.get_member(v.id) if it.guild else None) or v
            self.confirm.disabled = False
            await it.response.edit_message(content=self.summary(), view=self)

        @discord.ui.select(placeholder="⏱ Chọn thời gian (mặc định 1 phút)", options=[
            discord.SelectOption(label=f"{m} phút", value=str(m), default=m == MINUTES[0]) for m in MINUTES])
        async def pick_time(self, it: discord.Interaction, select: Select):
            if it.user.id != self.uid:
                return await it.response.send_message("⛔ Menu này không phải của bạn.", ephemeral=True)
            self.minutes = int(select.values[0])
            for o in select.options:
                o.default = o.value == select.values[0]
            await it.response.edit_message(content=self.summary(), view=self)

        @discord.ui.button(label="Xác nhận mua", style=discord.ButtonStyle.danger, emoji="💸", disabled=True)
        async def confirm(self, it: discord.Interaction, _b):
            if it.user.id != self.uid:
                return await it.response.send_message("⛔ Menu này không phải của bạn.", ephemeral=True)
            self.stop()
            await it.response.defer()
            o, err = await self.cog.purchase(it, self.key, target=self.target, minutes=self.minutes)
            if err:
                return await it.edit_original_response(content=err, embed=None, view=None)
            await it.edit_original_response(content="✅ **Đã áp dụng ngay!**", embed=receipt_embed(o, "🧾 MUA THÀNH CÔNG"), view=None)


class ItemSelect(Select):
    def __init__(self, cog):
        self.cog = cog
        super().__init__(placeholder="🛒 Chọn món muốn mua...", options=[
            discord.SelectOption(label=f"{i['name']} — {price_text(i)}"[:100], value=k,
                                 description=i["desc"][:100]) for k, i in ITEMS.items()])

    async def callback(self, it: discord.Interaction):
        key = self.values[0]
        item = ITEMS[key]
        if item["price"] is None:
            return await it.response.send_message(f"♾️ **{item['name']}** có giá **vô cực** — không ai đủ tiền mua.", ephemeral=True)
        ad = self.cog.bot.get_cog("AdminTools")
        if ad and ad.is_banned(it.user.id):
            return await it.response.send_message("🚫 Bạn đang bị cấm dùng bot.", ephemeral=True)
        if item["kind"] == "order":
            return await it.response.send_modal(OrderModal(self.cog, key))
        if UserSelect is None:
            return await it.response.send_modal(TargetModal(self.cog, key))
        u = self.cog.bot.get_profile(it.user.id)
        await it.response.send_message(
            f"**{item['name']}** — {item['price']:,} Vàng/phút (ví bạn: {u['money']:,}).\nChọn người + thời gian rồi bấm xác nhận:",
            view=TargetView(self.cog, key, it.user.id), ephemeral=True)


class ShopView(View):
    def __init__(self, cog):
        super().__init__(timeout=600)
        self.add_item(ItemSelect(cog))


class Shop(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.orders = []
        if os.path.exists(ORDERS_FILE):
            try:
                with open(ORDERS_FILE, "r", encoding="utf-8") as f:
                    self.orders = json.load(f)
            except Exception as e:
                print(f"⚠️ Lỗi đọc {ORDERS_FILE}: {e}")

    def _save(self):
        try:
            tmp = ORDERS_FILE + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.orders, f, ensure_ascii=False, indent=1)
            os.replace(tmp, ORDERS_FILE)
        except Exception as e:
            print(f"⚠️ Lỗi ghi {ORDERS_FILE}: {e}")

    def _new_code(self):
        used = {o["code"] for o in self.orders}
        while True:
            c = "SH-" + "".join(random.choices(CODE_CHARS, k=6))
            if c not in used:
                return c

    def _target_error(self, it, key, t, ad):
        if t.id == it.user.id:
            return "❌ Không thể tự nhắm vào chính mình."
        if t.bot:
            return "❌ Không thể nhắm vào bot."
        if t.id in self.bot.admin_ids:
            return "❌ Không thể nhắm vào Admin của bot."
        if key == "ban":
            if ad is None:
                return "❌ Module quản trị chưa chạy nên chưa dùng được món này."
            if ad.get_ban(t.id):
                return "❌ Người này đang bị cấm dùng bot rồi."
        else:
            if not isinstance(t, discord.Member):
                return "❌ Người này không ở trong server."
            if t.guild_permissions.administrator:
                return "❌ Không mute được người có quyền Administrator."
            if t.is_timed_out():
                return "❌ Người này đang bị mute rồi."
        return None

    async def purchase(self, it, key, detail="", target=None, minutes=1):
        """Trừ tiền → (áp dụng nếu là món tác động) → ghi đơn. Trả (đơn, None) hoặc (None, lỗi)."""
        bot, item = self.bot, ITEMS[key]
        if item["price"] is None:
            return None, f"♾️ **{item['name']}** có giá vô cực — không ai đủ tiền mua."
        ad = bot.get_cog("AdminTools")
        if ad and ad.is_banned(it.user.id):
            return None, "🚫 Bạn đang bị cấm dùng bot."
        u = bot.get_profile(it.user.id)
        u["name"] = it.user.name
        mins = minutes if target is not None else 1
        if not MINUTES[0] <= mins <= MINUTES[-1]:
            return None, f"❌ Thời gian phải từ {MINUTES[0]} đến {MINUTES[-1]} phút."
        price = item["price"] * mins
        if u["money"] < price:
            return None, f"❌ Không đủ Vàng — cần **{price:,}**, bạn có **{u['money']:,}** (thiếu {price - u['money']:,})."
        if target is not None:
            err = self._target_error(it, key, target, ad)
            if err:
                return None, err
        code = self._new_code()
        u["money"] -= price  # trừ trước khi await → không thể mua trùng bằng cách bấm nhanh
        now = time.time()
        if key == "ban":
            at = datetime.now(timezone.utc)
            ad.bans[str(target.id)] = {"until": (at + timedelta(minutes=mins)).isoformat(), "at": at.isoformat(),
                                       "reason": f"Bị {it.user.name} mua lệnh cấm ở cửa hàng ({code})",
                                       "by": it.user.id, "name": str(target)}
            ad._save_bans()
        elif key == "mute":
            try:
                await target.timeout(timedelta(minutes=mins), reason=f"Cửa hàng bot {code} — {it.user.name}")
            except (discord.Forbidden, discord.HTTPException):
                u["money"] += price
                return None, ("❌ Bot không mute được người này (role cao hơn bot hoặc bot thiếu quyền "
                              "Moderate Members). Đã hoàn tiền.")
        o = dict(code=code, uid=it.user.id, name=it.user.name, key=key, item=f"{item['name']} {mins} phút" if target is not None else item["name"], price=price,
                 detail=detail or (f"{target.name} ({target.id})" if target else ""), ts=now,
                 expires=now + item["days"] * 86400 if item["days"] else None,
                 status="done" if target else "pending")
        self.orders.append(o)
        self._save()
        bot.save_local()
        return o, None

    @commands.command(name="cuahang", aliases=["shop"])
    @commands.guild_only()
    async def cuahang(self, ctx):
        e = discord.Embed(title="🛒 CỬA HÀNG", color=0xf1c40f, description=(
            "Chọn món ở menu bên dưới để mua. Mỗi đơn có **mã** `SH-XXXXXX`:\n"
            "• Gradient / Custom Name / Custom Role → Admin cấp theo mã, gõ `!check` xem mã của bạn.\n"
            "• Cấm chơi bot / Mute → áp dụng ngay lập tức."))
        e.set_footer(text="Menu hết hạn sau 10 phút — gõ lại !cuahang nếu cần")
        img = await _draw(shop_image)
        if img is not None:
            e.set_image(url="attachment://cuahang.png")
            return await ctx.send(embed=e, file=to_file(img, "cuahang.png"), view=ShopView(self))
        e.description += "\n\n" + "\n".join(f"**{i['name']}** — {price_text(i)}: {i['desc']}" for i in ITEMS.values())
        await ctx.send(embed=e, view=ShopView(self))

    @commands.command(name="check", aliases=["kiemtramua", "madon"])
    async def check(self, ctx, code: str = None, action: str = ""):
        is_admin = ctx.author.id in self.bot.admin_ids
        if code is None:
            mine = [o for o in self.orders if o["uid"] == ctx.author.id][-10:][::-1]
            if not mine:
                return await ctx.send("🛒 Bạn chưa mua gì. Gõ `!cuahang` để xem cửa hàng.")
            lines = [f"`{o['code']}` • **{o['item']}** • {short_time(o['ts'])} • "
                     f"{'✅ đã xử lý' if o['status'] == 'done' else '⏳ chờ xử lý'}" for o in mine]
            return await ctx.send(embed=discord.Embed(title="🎫 ĐƠN CỦA BẠN", color=0xf1c40f, description="\n".join(lines)
                                                      + "\n\nGõ `!check <mã>` để xem chi tiết."))
        c = code.strip().upper()
        c = c if c.startswith("SH-") else "SH-" + c
        o = next((x for x in self.orders if x["code"] == c), None)
        if o is None or (o["uid"] != ctx.author.id and not is_admin):
            return await ctx.send("❌ Không tìm thấy mã này (hoặc đây không phải đơn của bạn).")
        if action.lower() in ("xong", "done", "ok") and is_admin:
            if o["status"] == "done":
                return await ctx.send("ℹ️ Đơn này đã được đánh dấu xử lý rồi.")
            o["status"], o["done_by"], o["done_at"] = "done", ctx.author.name, time.time()
            self._save()
        await ctx.send(embed=receipt_embed(o), allowed_mentions=discord.AllowedMentions.none())

    @commands.command(name="logshop", aliases=["lichsushop"])
    @commands.check(lambda ctx: ctx.author.id in ctx.bot.admin_ids)
    async def logshop(self, ctx, *args: str):
        target_id, limit, only_pending = None, 10, False
        for a in args:
            if a.lower() in ("cho", "pending"):
                only_pending = True
            elif a.isdigit() and len(a) <= 3:
                limit = int(a)
            elif (m := re.search(r"\d{15,20}", a)):
                target_id = int(m.group())
        limit = max(1, min(limit, 200))
        rows = [o for o in self.orders if (target_id is None or o["uid"] == target_id)
                and (not only_pending or o["status"] == "pending")][-limit:][::-1]
        if not rows:
            return await ctx.send("📭 Chưa có đơn nào khớp.")
        lines = [f"`{short_time(o['ts'])}` `{o['code']}` **{discord.utils.escape_markdown(o['name'])}** • {o['item']} • "
                 f"{vnd(o['price'])} • {'✅' if o['status'] == 'done' else '⏳ chờ'}"
                 + (f"\n   ↳ {discord.utils.escape_markdown(o['detail'])[:120]}" if o.get("detail") else "") for o in rows]
        kw = {}
        if len(rows) > 15:
            txt = "\n".join(f"[{short_time(o['ts'])}] {o['code']} {o['name']} ({o['uid']}) • {o['item']} • {o['price']:,} • "
                            f"{o['status']} • {o.get('detail', '')}" for o in rows)
            import io
            kw["file"] = discord.File(io.BytesIO(txt.encode("utf-8")), filename="log_shop.txt")
        total = sum(o["price"] for o in rows)
        e = discord.Embed(title="🧾 NHẬT KÝ CỬA HÀNG", color=0xf1c40f, description="\n".join(lines[:15])[:4000])
        e.set_footer(text=f"{len(rows)} đơn • tổng {total:,} Vàng • !check <mã> xong để đánh dấu đã giao")
        await ctx.send(embed=e, allowed_mentions=discord.AllowedMentions.none(), **kw)


async def setup(bot):
    cog = Shop(bot)
    for c in cog.get_commands():  # alias trùng lệnh của module khác sẽ làm cả cog không nạp được → bỏ alias trùng
        c.aliases = [a for a in c.aliases if a not in bot.all_commands]
    await bot.add_cog(cog)
    print(f"✅ shop: đã nạp {len(ITEMS)} món • lệnh !cuahang !check !logshop (UserSelect: {'có' if UserSelect else 'không, dùng ô nhập ID'})")
