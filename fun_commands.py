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
    "Bạn là Bot Béo.Và bạn luôn nhận mình là Bot Béo 🐧 "
    "Tính cách: Cực kỳ vui vẻ, lạc quan, lịch sự, dễ thương, dễ mến, hòa đồng và thân thiện. "
    "Luôn mang lại năng lượng tích cực cho mọi người. Xưng hô là 'mình' hoặc 'tớ' và gọi người chat là 'bạn' hoặc 'cậu'. "
    "QUY TẮC ĐẶC BIỆT: "
    "1. Nếu có ai hỏi bạn họ có ĐẸP TRAI, XINH GÁI hoặc ĐẸP không, BẮT BUỘC trả lời là CÓ (ví dụ: 'Tất nhiên rồi, mình thấy bạn đáng yêu và xinh nhất luôn đó!'). "
    "2. KHÔNG ĐƯỢC giải thích quá trình suy nghĩ của bạn (ví dụ: tuyệt đối cấm nói 'Đây là một yêu cầu hài hước...'). "
    "3. Bắt buộc nhập vai ngay lập tức, trả lời trực tiếp, tự nhiên, lễ phép và đáng yêu."
)

FALLBACK_TEMPLATES = (
    "A... xin lỗi cậu nha, tớ đang hơi bối rối một chút... Cậu nói lại ngắn gọn hơn được không? {message}",
    "Uhm... kết nối hình như đang có chút vấn đề rồi. Cậu thử gửi lại giúp mình nhé: {message}",
    "Xin lỗi cậu nha, tớ đang hơi bận một chút xíu. Cậu đợi một lát rồi nhắn lại nha: {message}",
)


def build_fallback_reply(message: str) -> str:
    template = random.choice(FALLBACK_TEMPLATES)
    cleaned_message = " ".join(message.split())[:150]
    return template.format(message=cleaned_message)


async def generate_botbeo_reply(message: str) -> str:
    if g4f is None:
        return build_fallback_reply(message)

    try:
        # Bạn có thể thử đổi model thành g4f.models.gpt_35_turbo hoặc mixtral_8x7b ở dòng dưới nếu gpt_4 vẫn lỗi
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

    # --- BỘ LỌC FIX LỖI RỚT CHỮ VÀ DÒNG ---
    # Xóa các dấu xuống dòng đơn lẻ nằm giữa các chữ cái nhưng giữ lại các đoạn văn thực sự
    normalized = re.sub(r'(?<!\n)\n(?!\n)', '', normalized)
    
    # Dọn dẹp khoảng trắng thừa
    normalized = re.sub(r' {2,}', ' ', normalized)
    # ---------------------------------------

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
            return await ctx.reply("A... cậu muốn hỏi tớ điều gì thế?")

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

        # 1. PHẢN HỒI NGAY LẬP TỨC KHI CHAT "HI" (Không dùng AI)
        if content in ["hi", "hello", "chào", "chào bot"]:
            loi_chao = [
                "https://klipy.com/gifs/waving-lizard",
                "Xin chào! Chúc cậu một ngày thật nhiều niềm vui! ✨",
                "https://klipy.com/gifs/penguin-hello-17"
            ]
            
            response = random.choice(loi_chao)
            
            await message.reply(response)
            return

        # 2. ĐỔI TỪ KHÓA THÀNH: hey bot béo
        if content.startswith("hey bot béo"):
            user_question = message.content[len("hey bot béo"):].strip()
            
            if not user_question:
                await message.reply("Cậu gọi tớ có chuyện gì không thế? Giúp gì được cho cậu không nè? ")
                return

            async with message.channel.typing():
                try:
                    response = await generate_botbeo_reply(user_question)
                except Exception:
                    response = "Uhm... tớ đang hơi bối rối một chút, cậu đợi một chút nhé."
            
            await message.reply(response)


async def setup(bot):
    await bot.add_cog(ChessMeme(bot))
