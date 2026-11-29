"""
an_bxh.py — Ẩn người chơi khỏi ảnh bảng xếp hạng (!bangxephang).

Cách làm tạm vì chưa có profile_cog.py: bọc hàm leaderboard_image, bỏ dòng có TÊN trùng hẳn với tên
đang lưu trong hồ sơ của ID bị ẩn. Người này vẫn chơi, vẫn giữ tiền/hồ sơ, chỉ không hiện trong bảng.
Thêm ID vào HIDDEN_BXH để ẩn thêm người.
"""
import sys

import game_images

HIDDEN_BXH = {907957927694979142}


def _wrap(orig, bot):
    def leaderboard_image(title, subtitle, rows):
        names = {str(bot.db.get(str(i), {}).get("name", "")).strip() for i in HIDDEN_BXH} - {""}
        return orig(title, subtitle, [r for r in rows if str(r[0]).strip() not in names])
    leaderboard_image._an_bxh = True
    return leaderboard_image


async def setup(bot):
    done = []
    for mod in (game_images, sys.modules.get("profile_cog")):  # profile_cog đã nạp trước file này
        fn = getattr(mod, "leaderboard_image", None) if mod else None
        if fn and not getattr(fn, "_an_bxh", False):
            mod.leaderboard_image = _wrap(fn, bot)
            done.append(mod.__name__)
    print(f"✅ an_bxh: đã bọc leaderboard_image trong {done}" if done else "⚠️ an_bxh: không tìm thấy hàm để bọc")
