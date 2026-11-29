"""Chứng Khoán Hư Cấu — nạp bằng bot.load_extension("chungkhoan")."""


async def setup(bot):
    from .stock_game import setup as _setup
    await _setup(bot)
