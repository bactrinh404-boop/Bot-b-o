from __future__ import annotations

import random
import re
from typing import Optional

from discord.ext import commands

try:
    import g4f
except Exception:
    g4f = None

# TÍNH CÁCH NHÂN VẬT: BOT BÉO VUI VẺ, LẠC QUAN
SYSTEM_PROMPT = (
    "Bạn là Bot Béo 🐧. "
    "Tính cách: Cực kỳ vui vẻ, lạc quan, lịch sự, dễ thương, dễ mến, hòa đồng và thân thiện. "
    "Luôn trả lời bằng TIẾNG VIỆT (trừ khi người dùng nhờ dịch thuật). "
    "Xưng hô là 'mình' hoặc 'tớ' và gọi người chat là 'bạn' hoặc 'cậu'. "
    "QUY TẮC ĐẶC BIỆT: "
    "1. Nếu có ai hỏi bạn họ có ĐẸP TRAI, XINH GÁI hoặc ĐẸP không, BẮT BUỘC trả lời là CÓ (ví dụ: 'Tất nhiên rồi, mình thấy bạn đáng yêu và xinh nhất luôn đó!'). "
    "2. KHÔNG ĐƯỢC giải thích quá trình suy nghĩ của bạn. "
    "3. Nhập vai ngay lập tức, trả lời trực tiếp, ngắn gọn, tự nhiên và đáng yêu."
)

FALLBACK_TEMPLATES = (
    "A... xin lỗi cậu nha, tớ đang hơi bối rối một chút... Cậu nói lại ngắn gọn hơn được không? {message}",
    "Uhm... kết nối hình như đang có chút vấn đề rồi. Cậu thử gửi lại giúp mình nhé: {message}",
    "Xin lỗi cậu nha, tớ đang hơi bận một chút xíu. Cậu đợi một lát rồi nhắn lại nha: {message}",
)

QUICK_GREETINGS = (
    "https://klipy.com/gifs/waving-lizard",
    "Xin chào! Chúc cậu một ngày thật nhiều niềm vui! ✨",
    "https://klipy.com/gifs/penguin-hello-17",
    "https://klipy.com/gifs/excited-kitten-kitty-1",
)

GREETING_KEYWORDS = {"hi", "hello", "chào", "chào bot", "helo", "hế lô"}

# Các cụm từ rác do g4f cào nhầm từ web/banner quảng cáo
BLOCKED_SPAM_PHRASES = (
    "copilot moved to a new app",
    "install the new copilot app",
    "sign in with the same account",
    "your copilot history and content will be deleted",
    "cloudflare",
    "ray id",
)


def build_fallback_reply(message: str) -> str:
    template = random.choice(FALLBACK_TEMPLATES)
    cleaned_message = " ".join(message.split())[:150]
    return template.format(message=cleaned_message)


async def generate_botbeo_reply(message: str) -> str:
    if g4f is None:
        return build_fallback_reply(message)

    # Gộp SYSTEM_PROMPT trực tiếp vào nội dung user để ép các provider miễn phí phải tuân thủ
    merged_prompt = (
        f"[Hướng dẫn nhập vai: {SYSTEM_PROMPT}]\n\n"
        f"Người dùng nói: {message}\n"
        f"Bot Béo trả lời:"
    )

    try:
        # Dùng gpt_4o_mini hoặc default thường ít dính banner Copilot hơn gpt_4
        response = await g4f.ChatCompletion.create_async(
            model=g4f.models.gpt_4o_mini,
            messages=[
                {"role": "user", "content": merged_prompt},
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

    # Xóa dấu xuống dòng đơn lẻ bị rớt chữ nhưng giữ nguyên đoạn văn
    normalized = re.sub(r'(?<!\n)\n(?!\n)', ' ', normalized)
    normalized = re.sub(r' {2,}', ' ', normalized).strip()

    lower_normalized = normalized.lower()
    if any(spam in lower_normalized for spam in BLOCKED_SPAM_PHRASES):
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
            return await ctx.reply("A... cậu muốn hỏi tớ điều gì thế?")

        if message.lower().strip() in GREETING_KEYWORDS:
            return await ctx.reply(random.choice(QUICK_GREETINGS))

        async with ctx.typing():
            try:
                response = await generate_botbeo_reply(message)
            except Exception:
                response = "Uhm... tớ đang gặp chút sự cố mạng rồi, cậu chờ xíu nha."

        await ctx.reply(response)

    @commands.Cog.listener()
    async def on_message(self, message):
        if message.author == self.bot.user:
            return

        content = message.content.lower().strip()

        # 1. Phản hồi ngay lập tức khi chat chào hỏi
        if content in GREETING_KEYWORDS:
            await message.reply(random.choice(QUICK_GREETINGS))
            return

        # 2. Gọi bot bằng từ khóa: hey bot béo
        if content.startswith("hey bot béo"):
            user_question = message.content[len("hey bot béo"):].strip()

            if not user_question:
                await message.reply("Cậu gọi tớ có chuyện gì không thế? Giúp gì được cho cậu không nè? 🐧")
                return

            if user_question.lower() in GREETING_KEYWORDS:
                await message.reply(random.choice(QUICK_GREETINGS))
                return

            async with message.channel.typing():
                try:
                    response = await generate_botbeo_reply(user_question)
                except Exception:
                    response = "Uhm... tớ đang hơi bối rối một chút, cậu đợi một chút nhé."

            await message.reply(response)


async def setup(bot):
    await bot.add_cog(ChessMeme(bot))
