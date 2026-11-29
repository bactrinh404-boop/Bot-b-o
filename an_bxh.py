"""
an_bxh.py — Ẩn người chơi khỏi ảnh bảng xếp hạng (!bangxephang).

Cách làm tạm vì chưa có profile_cog.py: bọc hàm leaderboard_image, bỏ dòng có TÊN trùng với người bị ẩn
(tên trong hồ sơ, tên Discord hoặc tên hiển thị trong server). Người này vẫn chơi, vẫn giữ tiền/hồ sơ.
Thêm ID vào HIDDEN_BXH để ẩn thêm người.

  !anbxh   (Admin) — kiểm tra: đã bọc được hàm nào và đang ẩn những tên nào.
"""
import sys

import game_images
from discord.ext import commands

HIDDEN_BXH = {907957927694979142}


def hidden_names(bot):
    names = set()
    for i in HIDDEN_BXH:
        names.add(str(bot.db.get(str(i), {}).get("name", "")))
        u = bot.get_user(i)
        if u:
            names |= {u.name, u.display_name, str(u.global_name or "")}
        for g in bot.guilds:
            m = g.get_member(i)
            if m:
                names.add(m.display_name)
    return {n.strip() for n in names} - {""}


def _wrap(orig, bot):
    def leaderboard_image(title, subtitle, rows):
        names = hidden_names(bot)
        return orig(title, subtitle, [r for r in rows if str(r[0]).strip() not in names])
    leaderboard_image._an_bxh = True
    return leaderboard_image


class AnBxh(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.command(name="anbxh")
    async def anbxh(self, ctx):
        if ctx.author.id not in self.bot.admin_ids:
            return
        wrapped = getattr(self.bot, "an_bxh_wrapped", [])
        await ctx.send(f"Đã bọc: {wrapped or 'KHÔNG có (chưa ẩn được)'}\nĐang ẩn các tên: {sorted(hidden_names(self.bot)) or 'chưa có'}")


async def setup(bot):
    done = []
    for mod in (game_images, sys.modules.get("profile_cog")):  # profile_cog đã nạp trước file này
        fn = getattr(mod, "leaderboard_image", None) if mod else None
        if fn and not getattr(fn, "_an_bxh", False):
            mod.leaderboard_image = _wrap(fn, bot)
            done.append(mod.__name__)
    bot.an_bxh_wrapped = done
    await bot.add_cog(AnBxh(bot))
    print(f"✅ an_bxh: đã bọc leaderboard_image trong {done}" if done else "⚠️ an_bxh: không tìm thấy hàm để bọc")
