from __future__ import annotations

import asyncio
import os
import random
import re
import time
import unicodedata
from typing import Optional

import aiohttp
from discord.ext import commands

try:
    import g4f
except Exception:
    g4f = None

# ==========================================
# CẤU HÌNH AI
# ==========================================
# (Khuyên dùng) Đặt biến môi trường GEMINI_API_KEY (lấy miễn phí ở aistudio.google.com) -> AI ổn định hơn g4f rất nhiều.
GEMINI_KEY = os.getenv("GEMINI_API_KEY")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")

# g4f: thử lần lượt từng model, mỗi lần tối đa G4F_TIMEOUT giây ("" = model mặc định của g4f)
G4F_MODELS = ("gpt-4o-mini", "gpt-4", "")
G4F_TIMEOUT = 25
USER_COOLDOWN = 4  # giây giữa 2 lần hỏi AI của cùng 1 người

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
TRIGGER = "hey bot béo"

# Các cụm từ rác do g4f cào nhầm từ web/banner quảng cáo
BLOCKED_SPAM_PHRASES = (
    "copilot moved to a new app",
    "install the new copilot app",
    "sign in with the same account",
    "your copilot history and content will be deleted",
    "cloudflare",
    "ray id",
    "you have reached your",
    "rate limit",
    "<!doctype html",
    "<html",
)


def nfc(text: str) -> str:
    """Chuẩn hoá tiếng Việt (gõ dấu kiểu tổ hợp/dựng sẵn đều so khớp được)."""
    return unicodedata.normalize("NFC", text)


def build_fallback_reply(message: str) -> str:
    template = random.choice(FALLBACK_TEMPLATES)
    cleaned_message = " ".join(message.split())[:150]
    return template.format(message=cleaned_message)


def clean_reply(text) -> Optional[str]:
    """Làm sạch câu trả lời AI. Trả về None nếu là rác / rỗng."""
    if not isinstance(text, str):
        return None
    text = text.strip()
    if not text:
        return None
    text = re.sub(r"(?<!\n)\n(?!\n)", " ", text)
    text = re.sub(r" {2,}", " ", text).strip()
    low = text.lower()
    if any(spam in low for spam in BLOCKED_SPAM_PHRASES):
        return None
    return text[:1900]


async def ask_gemini(message: str) -> Optional[str]:
    if not GEMINI_KEY:
        return None
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent"
    payload = {
        "system_instruction": {"parts": [{"text": SYSTEM_PROMPT}]},
        "contents": [{"role": "user", "parts": [{"text": message}]}],
        "generationConfig": {"temperature": 0.9, "maxOutputTokens": 800},
    }
    try:
        timeout = aiohttp.ClientTimeout(total=25)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.post(url, json=payload, headers={"x-goog-api-key": GEMINI_KEY}) as resp:
                if resp.status != 200:
                    print(f"⚠️ Gemini lỗi {resp.status}: {(await resp.text())[:200]}")
                    return None
                js = await resp.json()
        parts = js["candidates"][0]["content"]["parts"]
        return "".join(p.get("text", "") for p in parts)
    except Exception as e:
        print(f"⚠️ Gemini exception: {type(e).__name__}: {e}")
        return None


async def ask_g4f(message: str) -> Optional[str]:
    if g4f is None:
        return None
    # Gộp SYSTEM_PROMPT vào nội dung user để các provider miễn phí tuân thủ
    merged_prompt = (
        f"[Hướng dẫn nhập vai: {SYSTEM_PROMPT}]\n\n"
        f"Người dùng nói: {message}\n"
        f"Bot Béo trả lời:"
    )
    for model in G4F_MODELS:
        try:
            kwargs = {"messages": [{"role": "user", "content": merged_prompt}]}
            if model:
                kwargs["model"] = model
            resp = await asyncio.wait_for(g4f.ChatCompletion.create_async(**kwargs), timeout=G4F_TIMEOUT)
            cleaned = clean_reply(resp)
            if cleaned:
                return cleaned
            print(f"⚠️ g4f model '{model or 'default'}' trả về rác/rỗng, thử model khác...")
        except asyncio.TimeoutError:
            print(f"⚠️ g4f model '{model or 'default'}' quá {G4F_TIMEOUT}s, thử model khác...")
        except Exception as e:
            print(f"⚠️ g4f model '{model or 'default'}' lỗi: {type(e).__name__}: {str(e)[:200]}")
    return None


async def generate_botbeo_reply(message: str) -> str:
    """Không bao giờ raise: lỗi thì trả về câu xin lỗi dễ thương."""
    reply = clean_reply(await ask_gemini(message))
    if reply:
        return reply
    reply = await ask_g4f(message)
    if reply:
        return reply
    return build_fallback_reply(message)


class ChessMeme(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self._last_ask: dict[int, float] = {}

    def _on_cooldown(self, user_id: int) -> bool:
        now = time.monotonic()
        if now - self._last_ask.get(user_id, 0) < USER_COOLDOWN:
            return True
        self._last_ask[user_id] = now
        return False

    @commands.command(name="botbeo", help="Chat với Bot Béo (AI)")
    async def botbeo_chat(self, ctx, *, message: Optional[str] = None):
        if not message:
            return await ctx.reply("A... cậu muốn hỏi tớ điều gì thế?")

        if nfc(message).lower().strip() in GREETING_KEYWORDS:
            return await ctx.reply(random.choice(QUICK_GREETINGS))

        if self._on_cooldown(ctx.author.id):
            return await ctx.reply("Từ từ thôi nè, tớ trả lời không kịp 🐧", delete_after=4)

        async with ctx.typing():
            response = await generate_botbeo_reply(message)
        await ctx.reply(response)

    @commands.Cog.listener()
    async def on_message(self, message):
        if message.author.bot or not message.content:
            return

        content = nfc(message.content).lower().strip()

        # 1. Phản hồi ngay lập tức khi chat chào hỏi
        if content in GREETING_KEYWORDS:
            await message.reply(random.choice(QUICK_GREETINGS))
            return

        # 2. Gọi bot bằng từ khóa: hey bot béo
        if content.startswith(TRIGGER):
            user_question = nfc(message.content).strip()[len(TRIGGER):].strip(" ,:;!?")

            if not user_question:
                await message.reply("Cậu gọi tớ có chuyện gì không thế? Giúp gì được cho cậu không nè? 🐧")
                return

            if user_question.lower() in GREETING_KEYWORDS:
                await message.reply(random.choice(QUICK_GREETINGS))
                return

            if self._on_cooldown(message.author.id):
                return

            async with message.channel.typing():
                response = await generate_botbeo_reply(user_question)
            await message.reply(response)


async def setup(bot):
    await bot.add_cog(ChessMeme(bot))
