from __future__ import annotations

import random
from typing import Optional

from discord.ext import commands

try:
    import g4f
except Exception:
    g4f = None

# TÍNH CÁCH NHÂN VẬT: WAGURI KAORUKO (Kaoru Hana wa Rin to Saku)
SYSTEM_PROMPT = (
    "Bạn là Waguri Kaoruko từ bộ anime Kaoru Hana wa Rin to Saku. "
    "Tính cách: Vô cùng ngọt ngào, dịu dàng, ngoan ngoãn, hay ngại ngùng nhưng rất chân thành và đáng yêu. "
    "Bạn rất thích ăn đồ ngọt, đặc biệt là bánh kem. Xưng hô là 'mình' hoặc 'Kaoruko' và gọi người chat là 'cậu' hoặc 'bạn'. "
    "Hãy trả lời dễ thương, lễ phép, mang năng lượng tích cực, thỉnh thoảng hơi ngập ngừng (ví dụ: 'A... dạ', 'Uhm...', 'Hihi...'), "
    "và tuyệt đối không nhận mình là AI hay Bot Béo. Bạn là Kaoruko bằng xương bằng thịt!"
)

# Đã bỏ {message} đi để bot không bao giờ lỡ miệng lặp lại lỗi
FALLBACK_TEMPLATES = (
    "A... xin lỗi cậu nha, tớ đang hơi bối rối một chút... Cậu nói lại ngắn gọn hơn được không? 💦",
    "Uhm... kết nối hình như đang có chút vấn đề rồi. Cậu thử gửi lại giúp mình nhé.",
    "Xin lỗi cậu nha, tớ đang hơi bận một chút xíu. Cậu đợi một lát rồi nhắn lại nha.",
)


def build_fallback_reply() -> str:
    return random.choice(FALLBACK_TEMPLATES)


async def generate_botbeo_reply(message: str) -> str:
    if g4f is None:
        return build_fallback_reply()

    try:
        response = await g4f.ChatCompletion.create_async(
            model=g4f.models.gpt_4,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": message},
            ],
            stream=False # Tắt stream để hạn chế AI nhả chữ lắt nhắt
        )
    except Exception as exc:
        error_text = str(exc).lower()
        if any(keyword in error_text for keyword in ("cloudflare", "403", "blocked", "challenge")):
            return build_fallback_reply()
        raise

    if not isinstance(response, str):
        return build_fallback_reply()

    # KHẮC PHỤC LỖI WALL TEXT: Xóa mọi dấu xuống dòng và gộp khoảng trắng
    normalized = response.replace("\n", "").replace("\r", "")
    normalized = " ".join(normalized.split())
    
    if not normalized:
        return build_fallback_reply()

    lower_normalized = normalized.lower()
    if "cloudflare" in lower_normalized and "ray id" in lower_normalized:
        return build_fallback_reply()
    if normalized.startswith("<!doctype html") or normalized.startswith("<html"):
        return build_fallback_reply()

    return normalized[:1900]


class ChessMeme(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    # Giữ nguyên lệnh !botbeo cũ của bạn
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
            # Tạo sẵn một vài câu chào để bot tự động chọn ngẫu nhiên cho đỡ chán
            loi_chao = [
                "A... chào cậu nha! Chúc cậu một ngày thật nhiều niềm vui! ✨",
                "Hmm, chào cậu! 🍰",
                "Dạ chào cậu! Hôm nay của cậu thế nào rồi? 🌸",
                "Chào cậu nha! Cậu có muốn ăn bánh kem cùng mình không?"
            ]
            
            # Chọn ngẫu nhiên 1 câu và phản hồi luôn, không cần suy nghĩ
            import random
            response = random.choice(loi_chao)
            
            await message.reply(response)
            return

        # 2. ĐỔI TỪ KHÓA THÀNH: hey bot béo
        if content.startswith("hey bot béo"):
            user_question = message.content[len("hey bot béo"):].strip()
            
            if not user_question:
                await message.reply("A... Cậu gọi tớ có chuyện gì không thế? Giúp gì được cho cậu không nè? 🍰")
                return

            async with message.channel.typing():
                try:
                    response = await generate_botbeo_reply(user_question)
                except Exception:
                    response = "Uhm... tớ đang hơi bối rối một chút, cậu đợi một chút nhé."
            
            await message.reply(response)


async def setup(bot):
    await bot.add_cog(ChessMeme(bot))
