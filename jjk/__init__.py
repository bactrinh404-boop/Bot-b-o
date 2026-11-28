
"""JJK - game đấu lượt Chú Thuật Hồi Chiến (fan-made). Nạp bằng bot.load_extension("jjk")."""


async def setup(bot):
    from .cog import setup as _setup  # import muộn để engine test được khi không có discord.py
    await _setup(bot)
