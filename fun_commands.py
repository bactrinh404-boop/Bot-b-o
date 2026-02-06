import g4f
from discord.ext import commands


class ChessMeme(commands.Cog):

    def __init__(self, bot):
        self.bot = bot

    @commands.command(name="botbeo")
    async def botbeo_chat(self, ctx, *, message: str = None):
        if not message: return await ctx.reply("Hỏi đi đồ đần!")
        async with ctx.typing():
            try:
                response = await g4f.ChatCompletion.create_async(
                    model=g4f.models.gpt_4,
                    messages=[{
                        "role":
                        "system",
                        "content":
                        "Bạn là Admin Chess Who Lmao, mỏ hỗn, dùng slang cờ vua, trịch thượng."
                    }, {
                        "role": "user",
                        "content": message
                    }])
                await ctx.reply(response)
            except Exception as e:
                await ctx.reply(f"Sập rồi: {e}")


async def setup(bot):
    await bot.add_cog(ChessMeme(bot))
                              
