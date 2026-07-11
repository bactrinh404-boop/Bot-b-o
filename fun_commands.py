from __future__ import annotations

import random
from typing import Optional

import discord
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

# Mẫu câu dự phòng khi AI lỗi (Đã bỏ {message} để tránh lặp lại prompt)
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
            stream=False # Tắt stream để hạn chế AI nhả chữ lắt nhắt gây lỗi
        )
    except Exception as exc:
        error_text = str(exc).lower()
        if any(keyword in error_text for keyword in ("cloudflare", "403", "blocked", "challenge")):
            return build_fallback_reply()
        return build_fallback_reply()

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
        # TẠO DANH SÁCH ĐEN LƯU TRỮ TRONG BỘ NHỚ
        self.blocked_users = set()

    # LỆNH ĐỂ BLOCK
    @commands.command(name="block")
    @commands.has_permissions(administrator=True)
    async def block_user(self, ctx, member: discord.Member):
        if member.id == ctx.author.id:
            return await ctx.reply("A... cậu không thể tự block chính mình được đâu nha!")
        if member.bot:
            return await ctx.reply("Không cần block bot đâu ạ!")
        
        self.blocked_users.add(member.id)
        await ctx.reply(f"Đã đưa {member.mention} vào danh sách đen. Từ giờ Kaoruko sẽ bơ người này luôn! 🛑")

    # LỆNH ĐỂ GỠ BLOCK
    @commands.command(name="unblock")
    @commands.has_permissions(administrator=True)
    async def unblock_user(self, ctx, member: discord.Member):
        if member.id in self.blocked_users:
            self.blocked_users.remove(member.id)
            await ctx.reply(f"Đã gỡ {member.mention} khỏi danh sách đen. Kaoruko sẽ lại nói chuyện với người này! ✅")
        else:
            await ctx.reply(f"A... {member.mention} hiện không có trong danh sách đen đâu ạ!")

    # Lệnh !botbeo trò chuyện
    @commands.command(name="botbeo")
    async def botbeo_chat(self, ctx, *, message: Optional[str] = None):
        # Bơ người trong danh sách đen
        if ctx.author.id in self.blocked_users:
            return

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
        # 1. Bỏ qua tin nhắn của chính bot
        if message.author == self.bot.user:
            return

        # 2. KIỂM TRA BLACKLIST: Nếu người nhắn nằm trong danh sách đen -> Thoát luôn (Bơ)
        if message.author.id in self.blocked_users:
            return

        content = message.content.lower().strip()

        # 3. PHẢN HỒI NGAY LẬP TỨC KHI CHAT "HI" (Không dùng AI)
        if content in ["hi", "hello", "chào", "chào bot"]:
            loi_chao = [
                "A... chào cậu nha! Chúc cậu một ngày thật nhiều niềm vui! ✨",
                "Hmm, chào cậu! 🍰",
                "Dạ chào cậu! Hôm nay của cậu thế nào rồi? 🌸",
                "Chào cậu nha! Cậu có muốn ăn bánh kem cùng mình không?"
            ]
            import random
            response = random.choice(loi_chao)
            await message.reply(response)
            return

        # 4. GỌI BOT BẰNG TỪ KHÓA: "hey bot béo"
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
