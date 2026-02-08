import discord
import os
import json
import random
import asyncio
from discord.ext import commands, tasks
from discord import app_commands
from dotenv import load_dotenv
from flask import Flask
from threading import Thread

# --- CẤU HÌNH & KHỞI TẠO ---
load_dotenv()
BACKUP_CHANNEL_ID = 1470039808112984136  # ID kênh backup của bạn
DATA_FILE = "data.json"

# --- PHẦN 1: KEEP ALIVE (FLASK) ---
app = Flask('')

@app.route('/')
def home():
    return "Ethereal Saga Online is Running!"

def run_flask():
    app.run(host='0.0.0.0', port=8080)

def keep_alive():
    t = Thread(target=run_flask)
    t.start()

# --- PHẦN 2: UTILS (TIỆN ÍCH) ---
def calc_damage(atk, target_def):
    # Công thức GDD 10.1
    mitigation = 100 / (100 + target_def)
    base_dmg = atk * mitigation
    variation = random.uniform(0.9, 1.1)
    return int(base_dmg * variation)

def get_exp_required(lvl):
    return int(100 * (lvl ** 1.5))

def get_race_bonus(race):
    bonuses = {
        "Human": {"str": 5, "int": 5, "agi": 5, "vit": 5, "exp_mult": 1.05},
        "Elf":   {"str": 3, "int": 10, "agi": 7, "vit": 3, "exp_mult": 1.0},
        "Orc":   {"str": 10, "int": 2, "agi": 3, "vit": 10, "exp_mult": 1.0},
        "Undead":{"str": 6, "int": 6, "agi": 4, "vit": 8, "exp_mult": 1.0}
    }
    return bonuses.get(race)

# --- PHẦN 3: DATABASE (CƠ SỞ DỮ LIỆU) ---
class GameDatabase:
    def __init__(self):
        self.players = {}

    def load_local(self):
        if os.path.exists(DATA_FILE):
            try:
                with open(DATA_FILE, "r", encoding="utf-8") as f:
                    self.players = json.load(f)
            except json.JSONDecodeError:
                self.players = {}
        else:
            self.players = {}

    def save_local(self):
        with open(DATA_FILE, "w", encoding="utf-8") as f:
            json.dump(self.players, f, indent=4, ensure_ascii=False)

    async def sync_from_discord(self, bot):
        channel = bot.get_channel(BACKUP_CHANNEL_ID)
        if not channel: 
            print("❌ Không tìm thấy kênh lưu trữ backup!")
            return
        
        async for message in channel.history(limit=10):
            if message.attachments:
                await message.attachments[0].save(DATA_FILE)
                self.load_local()
                print("✅ Dữ liệu đã được tải từ Discord!")
                return
        print("⚠️ Không có dữ liệu cũ trên Discord, khởi tạo mới.")

    async def sync_to_discord(self, bot):
        channel = bot.get_channel(BACKUP_CHANNEL_ID)
        if not channel: return
        self.save_local()
        # Gửi file lên Discord
        await channel.send(f"📦 Backup Auto-Save", file=discord.File(DATA_FILE))

# Khởi tạo đối tượng DB toàn cục để các class khác dùng chung
db = GameDatabase()

# --- PHẦN 4: COGS (CÁC TÍNH NĂNG) ---

# 4.1 CHARACTER COG
class RaceView(discord.ui.View):
    def __init__(self):
        super().__init__()

    @discord.ui.select(options=[
        discord.SelectOption(label="Human", description="+5% EXP"),
        discord.SelectOption(label="Elf", description="+INT & AGI"),
        discord.SelectOption(label="Orc", description="+STR & VIT"),
        discord.SelectOption(label="Undead", description="+HP Regen (Logic)")
    ])
    async def select_callback(self, interaction: discord.Interaction, select: discord.ui.Select):
        race = select.values[0]
        bonus = get_race_bonus(race)
        
        # Khởi tạo data người chơi
        db.players[str(interaction.user.id)] = {
            "name": interaction.user.name,
            "race": race, 
            "level": 1, 
            "exp": 0,
            "str": bonus['str'], 
            "int": bonus['int'], 
            "agi": bonus['agi'], 
            "vit": bonus['vit'],
            "hp": 100 + (bonus['vit'] * 10), 
            "max_hp": 100 + (bonus['vit'] * 10),
            "gold": 500, 
            "inventory": []
        }
        db.save_local()
        await interaction.response.edit_message(content=f"Chào mừng {race} gia nhập thế giới!", view=None)

class Character(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @app_commands.command(name="start", description="Khởi tạo hành trình Ethereal")
    async def start(self, interaction: discord.Interaction):
        if str(interaction.user.id) in db.players:
            return await interaction.response.send_message("Bạn đã thức tỉnh rồi!", ephemeral=True)
        
        view = RaceView()
        await interaction.response.send_message("Hãy chọn chủng tộc của bạn:", view=view, ephemeral=True)

    @app_commands.command(name="profile", description="Xem thông tin nhân vật")
    async def profile(self, interaction: discord.Interaction):
        pid = str(interaction.user.id)
        if pid not in db.players: 
            return await interaction.response.send_message("Dùng /start trước!", ephemeral=True)
        
        p = db.players[pid]
        embed = discord.Embed(title=f"📜 {p['name']}", color=discord.Color.blue())
        embed.add_field(name="Chủng tộc", value=p['race'])
        embed.add_field(name="Cấp độ", value=str(p['level']))
        embed.add_field(name="HP", value=f"{p['hp']}/{p['max_hp']}")
        embed.add_field(name="Chỉ số", value=f"⚔️ STR: {p['str']} | 🧠 INT: {p['int']}\n💨 AGI: {p['agi']} | ❤️ VIT: {p['vit']}", inline=False)
        await interaction.response.send_message(embed=embed)

# 4.2 ECONOMY COG
class Economy(commands.Cog):
    def __init__(self, bot): 
        self.bot = bot

    @app_commands.command(name="bal", description="Kiểm tra túi tiền")
    async def bal(self, interaction: discord.Interaction):
        pid = str(interaction.user.id)
        if pid not in db.players: 
            return await interaction.response.send_message("Chưa có túi! Dùng /start", ephemeral=True)
        await interaction.response.send_message(f"💰 Số vàng hiện có: **{db.players[pid]['gold']}**")

# 4.3 COMBAT COG
class BattleButtons(discord.ui.View):
    def __init__(self, player, monster): 
        super().__init__(timeout=60)
        self.player = player
        self.monster = monster

    @discord.ui.button(label="Tấn công", style=discord.ButtonStyle.danger)
    async def attack(self, btn_interaction: discord.Interaction, btn):
        # Lượt người
        p_dmg = calc_damage(self.player['str'] * 2, self.monster['def'])
        self.monster['hp'] -= p_dmg
        log = f"💥 Bạn gây {p_dmg} sát thương!"
        
        # Kiểm tra quái chết
        if self.monster['hp'] <= 0:
            gold = random.randint(20, 50)
            self.player['gold'] += gold
            db.save_local()
            return await btn_interaction.response.edit_message(
                content=f"🏆 CHIẾN THẮNG! Nhận {gold} vàng.", embed=None, view=None
            )
        
        # Lượt quái
        m_dmg = calc_damage(self.monster['atk'], self.player['vit'])
        self.player['hp'] -= m_dmg
        log += f"\n👾 Quái đánh trả {m_dmg} sát thương!"
        
        # Kiểm tra người chết
        if self.player['hp'] <= 0:
            self.player['hp'] = 10 # Cơ chế cứu tử (giữ lại 10 HP)
            db.save_local()
            return await btn_interaction.response.edit_message(
                content="💀 Bạn đã gục ngã! (Được hồi sinh về 10 HP)", embed=None, view=None
            )

        db.save_local()
        new_embed = discord.Embed(title="⚔️ ĐANG CHIẾN ĐẤU", description=log, color=discord.Color.red())
        new_embed.add_field(name="Người chơi", value=f"HP: {self.player['hp']}/{self.player['max_hp']}")
        new_embed.add_field(name="Quái vật", value=f"HP: {self.monster['hp']}")
        await btn_interaction.response.edit_message(embed=new_embed, view=self)

class Combat(commands.Cog):
    def __init__(self, bot): 
        self.bot = bot

    @app_commands.command(name="battle", description="Chiến đấu với quái vật")
    async def battle(self, interaction: discord.Interaction):
        pid = str(interaction.user.id)
        if pid not in db.players: 
            return await interaction.response.send_message("Chưa có nhân vật! Dùng /start", ephemeral=True)
        
        player = db.players[pid]
        if player['hp'] <= 10:
             return await interaction.response.send_message("Bạn quá yếu để chiến đấu! Hãy hồi máu trước (Feature in progress).", ephemeral=True)

        # Tạo quái vật scale theo level người chơi
        monster = {
            "name": "Hư Không Thú", 
            "hp": 50 + (player['level']*10), 
            "atk": 10 + player['level'], 
            "def": 5
        }
        
        embed = discord.Embed(title="⚔️ TRẬN CHIẾN BẮT ĐẦU", color=discord.Color.red())
        embed.add_field(name="Người chơi", value=f"HP: {player['hp']}/{player['max_hp']}")
        embed.add_field(name="Quái vật", value=f"HP: {monster['hp']}")
        
        # Truyền player và monster vào View để xử lý logic
        view = BattleButtons(player, monster)
        await interaction.response.send_message(embed=embed, view=view)

# --- PHẦN 5: BOT SETUP & MAIN ---
class EtherealBot(commands.Bot):
    def __init__(self):
        super().__init__(command_prefix="!", intents=discord.Intents.all())

    async def setup_hook(self):
        # Thay vì load_extension, ta add_cog trực tiếp
        await self.add_cog(Character(self))
        await self.add_cog(Economy(self))
        await self.add_cog(Combat(self))
        
        # Sync lệnh Slash Command
        await self.tree.sync()
        print("✅ Đã đồng bộ lệnh Slash Command!")

    async def on_ready(self):
        print(f"Logged in as {self.user}")
        # Load dữ liệu từ file local trước
        db.load_local()
        # Sau đó thử sync từ Discord Channel (nếu có backup)
        await db.sync_from_discord(self)
        
        # Bắt đầu vòng lặp auto-backup
        if not self.auto_backup.is_running():
            self.auto_backup.start()

    @tasks.loop(minutes=10)
    async def auto_backup(self):
        await db.sync_to_discord(self)

async def setup(bot):
    await bot.add_cog(Minigame(bot))
