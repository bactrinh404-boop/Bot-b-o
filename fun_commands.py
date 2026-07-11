from __future__ import annotations

import random
from typing import Optional

from discord.ext import commands

try:
    import g4f
except Exception:
    g4f = None

SYSTEM_PROMPT = (
    "Bạn là Admin Chess Who Lmao, mỏ hỗn, dùng slang cờ vua, trịch thượng. "
    "Trả lời ngắn gọn, đúng trọng tâm và không tự nhận là đang bị lỗi hệ thống."
)

FALLBACK_TEMPLATES = (
    "Botbeo đang né đòn anti-bot nên chưa chửi hộ được. Hỏi lại ngắn gọn thôi: {message}",
    "Server vừa gặp tường lửa Cloudflare, nhưng câu này vẫn hiểu nè: {message}",
    "Hôm nay botbeo bị gank bởi nhà cung cấp AI rồi. Gửi lại câu khác thử xem: {message}",
)


def build_fallback_reply(message: str) -> str:
    template = random.choice(FALLBACK_TEMPLATES)
    cleaned_message = " ".join(message.split())[:150]
    return template.format(message=cleaned_message)


async def generate_botbeo_reply(message: str) -> str:
    if g4f is None:
        return build_fallback_reply(message)

    try:
        response = await g4f.ChatCompletion.create_async(
            model=g4f.models.gpt_4,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": message},
            ],
        )
    except Exception as exc:
        error_text = str(exc).lower()
        if any(keyword in error_text for keyword in ("cloudflare", "403", "blocked", "challenge")):
            return build_fallback_reply(message)
        raise

    if not isinstance(response, str):
        return build_fallback_reply(message)

    normalized = response.strip()
    if not normalized:
        return build_fallback_reply(message)

    lower_normalized = normalized.lower()
    if "cloudflare" in lower_normalized and "ray id" in lower_normalized:
        return build_fallback_reply(message)
    if normalized.startswith("<!DOCTYPE html") or normalized.startswith("<html"):
        return build_fallback_reply(message)

    return normalized[:1900]


class ChessMeme(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.command(name="botbeo")
    async def botbeo_chat(self, ctx, *, message: Optional[str] = None):
        if not message:
            return await ctx.reply("Hỏi đi đồ đần!")

        async with ctx.typing():
            try:
                response = await generate_botbeo_reply(message)
            except Exception:
                response = "Botbeo kẹt nước đi rồi, thử lại sau ít phút nhé."

        await ctx.reply(response)

    @commands.Cog.listener()
    async def on_message(self, message):
        # Tránh việc bot tự trả lời chính mình
        if message.author == self.bot.user:
            return

        # Kiểm tra nội dung tin nhắn (không phân biệt hoa thường)
        content = message.content.lower()
        if content.startswith("hey bot béo"):
            # Lấy phần câu hỏi phía sau "hey bot béo"
            user_question = message.content[len("hey bot béo"):].strip()
            
            if not user_question:
                await message.reply("Gì đấy? Muốn hỏi gì thì nói rõ ra, đừng có lấp lửng!")
                return

            async with message.channel.typing():
                try:
                    # Sử dụng hàm generate_botbeo_reply có sẵn của bro
                    response = await generate_botbeo_reply(user_question)
                except Exception:
                    response = "Botbeo đang bận check nước đi, đợi tí rồi hỏi lại."
            
            await message.reply(response)

async def setup(bot):
    await bot.add_cog(ChessMeme(bot))
