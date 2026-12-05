"""
mine_game.py — Đào Vàng / Dò Mìn (bản có ẢNH pixel art + lệnh soi mỏ cho admin)

Lệnh người chơi:  !daovang <cược> [số_mìn]   (alias: !mine, !mines, !daomo)
Lệnh admin:       !soimo                 → soi mỏ của chính mình (nếu đang chơi) hoặc liệt kê các mỏ đang mở
                  !soimo @người_chơi      → soi bản đồ mìn của người đó
                  (kết quả gửi vào TIN NHẮN RIÊNG, tin lệnh tự xoá để không ai thấy)

Luật:  Lưới 4x5 = 20 ô, ẩn sẵn vài quả mìn. Mỗi ô an toàn đào được làm hệ số thưởng
       tăng lên (công bằng theo xác suất, nhà cái giữ 5%). Có thể bấm [Rút tiền] bất cứ lúc nào.
       Trúng mìn là mất cược. Đào hết ô an toàn = Thắng lớn tự động.
Tiền được trừ ngay lúc bắt đầu và hoàn trả khi kết thúc.

Ảnh vẽ kiểu pixel art bằng Pillow (pip install pillow): vẽ ở độ phân giải nhỏ rồi phóng to,
chữ số dùng font điểm ảnh tự định nghĩa → KHÔNG cần file font nào.
"""
import asyncio
import io
import math
import random

from game_hub import in_room
import discord
from discord.ext import commands
from discord.ui import View, Button
from PIL import Image

ROWS, COLS = 4, 5
TILES = ROWS * COLS
MIN_BET, MAX_BET = 10_000, 2_000_000
MIN_MINES, MAX_MINES, DEFAULT_MINES = 2, 10, 4
HOUSE_EDGE = 0.95
MAX_MULT = 100.0
COL_NAMES = "ABCDE"


def coord(idx):
    """0 → 'A1', 6 → 'B2' ... (cột chữ, hàng số)."""
    return f"{COL_NAMES[idx % COLS]}{idx // COLS + 1}"


def multiplier(safe_opened, mines):
    """Hệ số thưởng sau khi đã đào `safe_opened` ô an toàn."""
    m = HOUSE_EDGE
    for i in range(safe_opened):
        m *= (TILES - i) / (TILES - mines - i)
    return min(m, MAX_MULT)


def parse_bet(text, money):
    from xidach_game import parse_bet as _p  # dùng chung bộ đọc "50k / 1m / all"
    return _p(text, money)


# =====================================================================
# PHẦN VẼ ẢNH — pixel art: vẽ ở độ phân giải gốc nhỏ rồi phóng to x5
# =====================================================================
SCALE = 5
T, GAP = 20, 2                      # cạnh 1 ô & khe giữa các ô (đơn vị: điểm ảnh gốc)
POST, LAB, HUD_H, BOTTOM = 6, 9, 20, 24
GX, GY = POST + LAB, HUD_H + 10     # góc trên-trái của lưới
GRID_W = COLS * T + (COLS - 1) * GAP
GRID_H = ROWS * T + (ROWS - 1) * GAP
AW, AH = GX + GRID_W + 5 + POST, GY + GRID_H + BOTTOM
CART_W = 18


def _rgb(h):
    return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))


C = {k: _rgb(v) for k, v in {
    "k": "#1c1418",                                                     # viền chung
    "1": "#4a2a0a", "G": "#94600f", "O": "#c98a1c", "Y": "#efb63a",     # vàng cục
    "L": "#ffdc6a", "W": "#fff7d6",
    "b": "#2b2a36", "B": "#45445a", "n": "#9a99b3", "c": "#6d6a7d",     # bom
    "r": "#c9a26b", "p": "#ffd84a",
    "e1": "#fff4c2", "e2": "#ffcc33", "e3": "#ff8a1f", "e4": "#c4321b",  # vụ nổ
    "d0": "#1d1512", "d1": "#2b201b", "d2": "#342720", "d3": "#3f2f26",  # đất nền
    "ds1": "#47392f", "ds2": "#5a4a3f", "ds3": "#6e5c4e",
    "s_hi": "#b8afc2", "s_base": "#8d8499", "s_mid": "#7b7288",          # đá (ô chưa đào)
    "s_sh1": "#645b71", "s_sh2": "#4b4358", "s_crack": "#3a3345", "s_peb": "#a69db3",
    "h_deep": "#150e0c", "h_shade": "#201612", "h_base": "#2c2019",      # hố đã đào
    "h_lip": "#46352a", "h_speck": "#382a21",
    "x_deep": "#3b0d08", "x_base": "#6a1a10",                           # hố nổ
    "w_dark": "#3f2716", "w_mid": "#6b4426", "w_light": "#82532f",       # gỗ
    "w_hi": "#a8703f", "w_grain": "#55341c",
    "panel": "#211819", "panel_out": "#120c0e",                          # bảng số
    "t_cream": "#f2e2c4", "t_gold": "#ffcf4a", "t_red": "#ff6b57",       # chữ
    "t_green": "#8be07d", "t_label": "#c9a47a", "t_shadow": "#120c0e",
    "m_dark": "#3a3644", "m_mid": "#585363", "m_light": "#7f7a8c",       # xe goòng, ray
    "m_hi": "#aaa5b8", "tie": "#5a3920", "tie_dark": "#3f2716", "floor": "#171110",
    "peek": "#ff4a3a",                                                   # soi mỏ
}.items()}

_FONT_SRC = {
    "0": ".###. #...# #..## #.#.# ##..# #...# .###.",
    "1": "..#.. .##.. ..#.. ..#.. ..#.. ..#.. .###.",
    "2": ".###. #...# ....# ...#. ..#.. .#... #####",
    "3": "##### ...#. ..#.. ...#. ....# #...# .###.",
    "4": "...#. ..##. .#.#. #..#. ##### ...#. ...#.",
    "5": "##### #.... ####. ....# ....# #...# .###.",
    "6": "..##. .#... #.... ####. #...# #...# .###.",
    "7": "##### ....# ...#. ..#.. .#... .#... .#...",
    "8": ".###. #...# #...# .###. #...# #...# .###.",
    "9": ".###. #...# #...# .#### ....# ...#. .##..",
    "A": ".###. #...# #...# ##### #...# #...# #...#",
    "B": "####. #...# #...# ####. #...# #...# ####.",
    "C": ".###. #...# #.... #.... #.... #...# .###.",
    "D": "###.. #..#. #...# #...# #...# #..#. ###..",
    "E": "##### #.... #.... ####. #.... #.... #####",
    "x": "..... ..... #...# .#.#. ..#.. .#.#. #...#",
    "/": "....# ....# ...#. ..#.. .#... #.... #....",
    ".": ". . . . . . #",
    ",": ".. .. .. .. .. .# #.",
}
FONT = {k: v.split() for k, v in _FONT_SRC.items()}

NUGGET = """
.....1111....
...11LLYY11..
..1LWLYYYYO1.
.1LLLYYYYOOG1
.1LYYYYYOOOG1
1YYYYYOOOOGG1
1OYYYOOOOGG1.
.1OOOOGGGG1..
..11GGGG11...
....1111.....
""".split()

MINI_NUGGET = """
..1111..
.1LLYY1.
1LWYYYO1
1LYYYOO1
1YYOOOG1
.1OGGG1.
..1111..
""".split()

MINI_BOMB = """
......p.
.....r..
...kkr..
..kBbbk.
.kBnbbbk
.kbbbbbk
.kbbbbbk
..kbbbk.
...kkk..
""".split()

WHEEL = [".kk.", "knck", "kcck", ".kk."]


def _blit(px, sprite, x0, y0, remap=None):
    for dy, row in enumerate(sprite):
        for dx, ch in enumerate(row):
            if ch != ".":
                px[x0 + dx, y0 + dy] = C[remap.get(ch, ch) if remap else ch]


def _text_w(s):
    return sum(len(FONT[ch][0]) + 1 for ch in s if ch in FONT) - 1


def _text(px, x, y, s, col, shadow="t_shadow"):
    for color, off in ((shadow, 1), (col, 0)):
        if color is None:
            continue
        cx = x
        for ch in s:
            g = FONT.get(ch)
            if not g:
                continue
            for dy, row in enumerate(g):
                for dx, v in enumerate(row):
                    if v == "#":
                        px[cx + dx + off, y + dy + off] = C[color]
            cx += len(g[0]) + 1


# ---------- nền: vách đất + khung gỗ + đường ray (vẽ 1 lần rồi dùng lại) ----------
def _plank(px, x0, y0, w, h, rng, vertical):
    for y in range(h):
        for x in range(w):
            a, n = (x, w) if vertical else (y, h)
            c = "k" if a in (0, n - 1) else "w_hi" if a == 1 else "w_dark" if a == n - 2 else "w_mid"
            px[x0 + x, y0 + y] = C[c]
    length, across = (h, w) if vertical else (w, h)
    for _ in range(max(2, length // 5)):
        a = rng.randrange(2, across - 2)
        start = rng.randrange(0, length - 3)
        col = C["w_grain"] if rng.random() < 0.65 else C["w_light"]
        for i in range(rng.randrange(3, 11)):
            if start + i < length:
                px[(x0 + a, y0 + start + i) if vertical else (x0 + start + i, y0 + a)] = col


def _make_bg():
    img = Image.new("RGB", (AW, AH), C["d1"])
    px = img.load()
    rng = random.Random(2024)

    # vách đất: nhiễu thô 3 tông màu
    cell = 6
    g = [[rng.random() for _ in range(AW // cell + 2)] for _ in range(AH // cell + 2)]
    for y in range(AH):
        for x in range(AW):
            fx, fy = x / cell, y / cell
            x0, y0 = int(fx), int(fy)
            tx, ty = fx - x0, fy - y0
            v = (g[y0][x0] * (1 - tx) * (1 - ty) + g[y0][x0 + 1] * tx * (1 - ty)
                 + g[y0 + 1][x0] * (1 - tx) * ty + g[y0 + 1][x0 + 1] * tx * ty) + rng.uniform(-0.07, 0.07)
            px[x, y] = C["d1"] if v < 0.38 else C["d2"] if v < 0.66 else C["d3"]

    # sỏi lẫn trong đất
    for _ in range(55):
        w, h = rng.choice((2, 3, 3, 4)), rng.choice((2, 2, 3))
        x, y = rng.randrange(1, AW - w - 1), rng.randrange(1, AH - h - 1)
        round_ = w > 2 and h > 2
        for dy in range(h):
            for dx in range(w):
                if round_ and dx in (0, w - 1) and dy in (0, h - 1):
                    continue
                px[x + dx, y + dy] = C["ds1"] if dy == h - 1 else C["ds2"]
        px[x + (1 if w > 2 else 0), y] = C["ds3"]

    # đường ray + tà vẹt
    yr = AH - 6
    for x in range(POST, AW - POST):
        px[x, yr], px[x, yr + 1] = C["m_hi"], C["m_mid"]
        tie = (x - POST) % 8 in (2, 3, 4, 5)
        for y in range(yr + 2, AH):
            px[x, y] = C["tie" if y == yr + 2 else "tie_dark"] if tie and y < AH - 1 else C["floor"]

    # bóng đổ của khung gỗ lên vách
    for x in range(POST, AW - POST):
        px[x, HUD_H] = C["d0"]
    for y in range(HUD_H, yr):
        px[POST, y] = C["d0"]
        px[AW - POST - 1, y] = C["d0"]

    # cột chống 2 bên + xà ngang trên cùng
    _plank(px, 0, HUD_H - 1, POST, AH - HUD_H + 1, rng, vertical=True)
    _plank(px, AW - POST, HUD_H - 1, POST, AH - HUD_H + 1, rng, vertical=True)
    _plank(px, 0, 0, AW, HUD_H, rng, vertical=False)
    for nx in (2, AW - 4):                       # đinh đóng xà
        for ny in (5, 13):
            px[nx, ny], px[nx + 1, ny + 1] = C["m_hi"], C["k"]

    # khung bảng số (khoét lõm vào xà)
    x0, x1, y0, y1 = POST + 2, AW - POST - 3, 4, HUD_H - 5
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            px[x, y] = C["panel_out"] if y in (y0, y1) or x in (x0, x1) else C["panel"]
    for x in range(x0 + 1, x1 + 2):
        px[x, y1 + 1] = C["w_hi"]
    for y in range(y0 + 1, y1 + 2):
        px[x1 + 1, y] = C["w_hi"]
    return img


_BG = None


# ---------- từng loại ô ----------
STONE = {n: C["s_" + n] for n in ("hi", "base", "mid", "sh1", "sh2", "crack", "peb")}
STONE["out"] = C["k"]
STONE_DIM = {n: tuple(int(v * 0.6) for v in rgb) for n, rgb in STONE.items()}


def _tile_xy(idx):
    r, c = divmod(idx, COLS)
    return GX + c * (T + GAP), GY + r * (T + GAP)


def _block(px, x0, y0, idx, pal):
    """Khối đá chưa đào (nổi lên). Mỗi ô có vết nứt riêng, cố định theo idx."""
    for i in range(1, T + 1):                    # bóng đổ xuống vách
        px[x0 + i, y0 + T] = C["d0"]
        px[x0 + T, y0 + i] = C["d0"]
    for y in range(T):
        for x in range(T):
            if x in (0, T - 1) and y in (0, T - 1):
                continue
            if x in (0, T - 1) or y in (0, T - 1):
                c = "out"
            elif (y == 1 and x <= T - 3) or (x == 1 and y <= T - 3):
                c = "hi"
            elif y == T - 2 or x == T - 2:
                c = "sh2"
            elif (y == T - 3 and x >= 2) or (x == T - 3 and y >= 2):
                c = "sh1"
            else:
                c = "base"
            px[x0 + x, y0 + y] = pal[c]
    rng = random.Random(idx * 7919 + 13)
    for _ in range(rng.randint(3, 5)):           # mảng loang
        cx, cy = rng.randint(3, T - 7), rng.randint(3, T - 6)
        for dy in range(rng.randint(1, 3)):
            for dx in range(rng.randint(2, 4)):
                px[x0 + cx + dx, y0 + cy + dy] = pal["mid"]
    for _ in range(rng.randint(1, 2)):           # vết nứt
        cx, cy = rng.randint(4, T - 8), rng.randint(3, T - 9)
        step = rng.choice((-1, 1))
        for _ in range(rng.randint(3, 6)):
            px[x0 + cx, y0 + cy] = pal["crack"]
            px[x0 + cx + 1, y0 + cy] = pal["hi"] if px[x0 + cx + 1, y0 + cy] != pal["crack"] else pal["crack"]
            if rng.random() < 0.6:
                cx = min(T - 5, max(3, cx + step))
            cy += 1
    for _ in range(rng.randint(2, 4)):           # sạn nhỏ
        px[x0 + rng.randint(3, T - 5), y0 + rng.randint(3, T - 5)] = pal["peb"]


def _hole(px, x0, y0, boom=False):
    """Hố đã đào (lõm xuống)."""
    deep, shade, base, lip = (("x_deep", "x_deep", "x_base", "x_base") if boom
                              else ("h_deep", "h_shade", "h_base", "h_lip"))
    for y in range(T):
        for x in range(T):
            if x in (0, T - 1) and y in (0, T - 1):
                continue
            if x in (0, T - 1) or y in (0, T - 1):
                c = "k"
            elif x == 1 or y == 1:
                c = deep
            elif x == 2 or y == 2:
                c = shade
            elif x == T - 2 or y == T - 2:
                c = lip
            else:
                c = base
            px[x0 + x, y0 + y] = C[c]
    if not boom:
        rng = random.Random(x0 * 3 + y0)
        for _ in range(5):
            px[x0 + rng.randint(4, T - 4), y0 + rng.randint(4, T - 4)] = C["h_speck"]


def _bomb(px, cx, cy, r=5.5):
    for y in range(int(cy - r) - 1, int(cy + r) + 2):
        for x in range(int(cx - r) - 1, int(cx + r) + 2):
            dx, dy = x + 0.5 - cx, y + 0.5 - cy
            d = math.hypot(dx, dy)
            if d > r:
                continue
            px[x, y] = C["k"] if d > r - 1 else C["B"] if -(dx + dy) / (r * 1.414) > 0.2 else C["b"]
    hx, hy = int(cx - r * 0.45), int(cy - r * 0.45)
    px[hx, hy] = px[hx + 1, hy] = px[hx, hy + 1] = C["n"]
    top, ix = int(cy - r), int(cx)
    for x in range(ix - 1, ix + 2):
        px[x, top - 2] = C["k"]
        px[x, top - 1] = px[x, top] = C["c"]
    px[ix - 2, top - 1] = px[ix + 2, top - 1] = C["k"]
    px[ix + 1, top - 3] = px[ix + 2, top - 4] = C["r"]


def _explosion(px, x0, y0):
    cx, cy = x0 + T / 2, y0 + T / 2
    for y in range(y0 + 1, y0 + T - 1):
        for x in range(x0 + 1, x0 + T - 1):
            dx, dy = x + 0.5 - cx, y + 0.5 - cy
            d = math.hypot(dx, dy)
            R = 8.8 * (0.58 + 0.42 * abs(math.cos(4 * math.atan2(dy, dx) + 0.3)))
            if d <= R:
                t = d / R
                px[x, y] = C["e1" if t < 0.3 else "e2" if t < 0.55 else "e3" if t < 0.8 else "e4"]


def _cart(px, x0, fill):
    """Xe goòng chạy trên ray: càng đào nhiều xe càng chạy xa và chở càng nhiều vàng."""
    yr = AH - 6
    top = yr - 10
    h = round(fill * 5)
    if h:
        mid, half = x0 + CART_W / 2, (CART_W - 4) / 2
        for x in range(x0 + 2, x0 + CART_W - 2):
            f = (x + 0.5 - mid) / half
            ch = int(round(h * max(0.0, 1 - f * f) ** 0.5))
            for i in range(ch):
                px[x, top - 1 - i] = C["L" if i == ch - 1 else ("Y" if (x + i) % 3 else "O")]
            if ch >= 2 and x % 5 == 2:
                px[x, top - ch] = C["W"]
    for r in range(8):
        inset = (0, 0, 0, 1, 1, 1, 2, 2)[r]
        for x in range(inset, CART_W - inset):
            if r in (0, 7) or x in (inset, CART_W - 1 - inset):
                c = "k"
            elif r == 1:
                c = "m_hi"
            elif r == 2:
                c = "m_light"
            elif (x - 1) % 4 == 0:
                c = "m_dark"
            else:
                c = "m_mid"
            px[x0 + x, top + r] = C[c]
    px[x0 + 2, top + 4] = px[x0 + CART_W - 3, top + 4] = C["m_hi"]
    for wx in (3, CART_W - 7):
        _blit(px, WHEEL, x0 + wx, yr - 4, remap={"n": "m_hi", "c": "m_mid"})


def render_board(bet, mines, mine_set, revealed, state="play", boom_idx=None, payout=0, peek=False):
    """Vẽ ảnh mỏ. state: play / BOOM / CASH / CLEAR / TIMEOUT. peek=True: hiện mìn ẩn (admin)."""
    global _BG
    if _BG is None:
        _BG = _make_bg()
    img = _BG.copy()
    px = img.load()
    k = len(revealed)
    ended = state != "play"
    safe_total = TILES - mines

    # bảng số: mìn • số ô đã đào • hệ số
    if state == "BOOM":
        mult, mcol = "x0", "t_red"
    elif ended:
        mult, mcol = f"x{payout / bet:.2f}", "t_green"
    else:
        mult, mcol = f"x{(multiplier(k, mines) if k else 1.0):.2f}", "t_gold"
    x, ty, x1 = POST + 5, 6, AW - POST - 3
    _blit(px, MINI_BOMB, x, 5)
    x += 10
    _text(px, x, ty, str(mines), "t_cream", None)
    x += _text_w(str(mines)) + 7
    _blit(px, MINI_NUGGET, x, ty)
    x += 10
    _text(px, x, ty, f"{k}/{safe_total}", "t_cream", None)
    _text(px, x1 - 3 - _text_w(mult), ty, mult, mcol, None)

    # toạ độ
    for c in range(COLS):
        _text(px, GX + c * (T + GAP) + (T - 5) // 2, HUD_H + 2, COL_NAMES[c], "t_label")
    for r in range(ROWS):
        _text(px, POST + 2, GY + r * (T + GAP) + (T - 7) // 2, str(r + 1), "t_label")

    # các ô
    for idx in range(TILES):
        x0, y0 = _tile_xy(idx)
        if idx in revealed:
            _hole(px, x0, y0)
            _blit(px, NUGGET, x0 + 3, y0 + 6)
        elif ended and idx == boom_idx:
            _hole(px, x0, y0, boom=True)
            _explosion(px, x0, y0)
        elif ended and idx in mine_set:
            _hole(px, x0, y0)
            _bomb(px, x0 + 10, y0 + 11.5)
        else:
            _block(px, x0, y0, idx, STONE_DIM if ended else STONE)
            if peek and idx in mine_set:
                _bomb(px, x0 + 10, y0 + 11.5)
                for i in range(1, T - 1):
                    px[x0 + i, y0] = px[x0 + i, y0 + T - 1] = C["peek"]
                    px[x0, y0 + i] = px[x0 + T - 1, y0 + i] = C["peek"]

    # xe goòng (nổ mìn → xe trống)
    prog = k / safe_total
    _cart(px, GX + int((GRID_W - CART_W) * prog), 0 if state == "BOOM" else prog)

    out = img.resize((AW * SCALE, AH * SCALE), Image.NEAREST)
    buf = io.BytesIO()
    out.save(buf, "PNG", optimize=True)
    buf.seek(0)
    return buf


# =====================================================================
# GIAO DIỆN DISCORD
# =====================================================================
class Tile(Button):
    def __init__(self, idx):
        super().__init__(style=discord.ButtonStyle.secondary, label=coord(idx), row=idx // COLS)
        self.idx = idx

    async def callback(self, interaction: discord.Interaction):
        await self.view.reveal(interaction, self)


class MineView(View):
    def __init__(self, cog, ctx, profile, bet, mines):
        super().__init__(timeout=120)
        self.cog = cog
        self.bot = cog.bot
        self.user = ctx.author
        self.profile = profile
        self.bet = bet
        self.mines = mines
        self.mine_set = set(random.sample(range(TILES), mines))
        self.revealed = set()
        self.done = False
        self.message = None
        self.lock = asyncio.Lock()  # chặn bấm 2 nút cùng lúc gây lỗi trả tiền 2 lần

        self.tiles = []
        for i in range(TILES):
            t = Tile(i)
            self.tiles.append(t)
            self.add_item(t)
        self.cash = Button(label="Rút tiền", style=discord.ButtonStyle.success, emoji="💰", row=4, disabled=True)
        self.cash.callback = self.cash_out
        self.add_item(self.cash)

    # ---------- hiển thị ----------
    async def image_file(self, state="play", payout=0, boom_idx=None, peek=False):
        buf = await asyncio.to_thread(
            render_board, self.bet, self.mines, self.mine_set, set(self.revealed),
            state, boom_idx, payout, peek)
        return discord.File(buf, filename="mine.png")

    def embed(self, state="play", payout=0, boom=False):
        k = len(self.revealed)
        cur = multiplier(k, self.mines) if k else 1.0
        if state == "play":
            safe_left = TILES - self.mines - k
            p_safe = safe_left / (TILES - k) * 100
            e = discord.Embed(title="⛏️ ĐÀO VÀNG", color=0xf1c40f, description=(
                f"Cược **{self.bet:,}** • Rút ngay được **{int(self.bet * cur):,}**\n"
                f"Ô tiếp theo an toàn **{p_safe:.0f}%** • Nếu trúng lên **x{multiplier(k + 1, self.mines):.2f}**"))
        elif boom:
            e = discord.Embed(title="💥 TRÚNG MÌN!", color=0xe74c3c,
                              description=f"Bạn mất **{self.bet:,} Vàng**.\nSố dư: **{self.profile['money']:,} Vàng**")
        else:
            label = {"CASH": "🏆 RÚT TIỀN THÀNH CÔNG!", "CLEAR": "👑 ĐÀO SẠCH MỎ VÀNG!", "TIMEOUT": "⌛ HẾT GIỜ — TỰ ĐỘNG RÚT"}[state]
            net = payout - self.bet
            sign = "+" if net >= 0 else ""
            e = discord.Embed(title=label, color=0x2ecc71,
                              description=f"Nhận về **{payout:,} Vàng** (lời {sign}{net:,}) — hệ số **x{(payout / self.bet):.2f}**\n"
                                          f"Số dư: **{self.profile['money']:,} Vàng**")
        e.set_image(url="attachment://mine.png")
        e.set_footer(text=f"{self.user.display_name} • tự rút sau 2 phút không thao tác")
        return e

    async def interaction_check(self, interaction):
        if interaction.user.id != self.user.id:
            await interaction.response.send_message("❌ Đây không phải mỏ của bạn! Gõ `!daovang <cược>` để mở mỏ riêng.", ephemeral=True)
            return False
        return True

    # ---------- hành động ----------
    async def reveal(self, interaction, tile):
        async with self.lock:
            if self.done or tile.idx in self.revealed:
                return await interaction.response.defer()
            idx = tile.idx
            if idx in self.mine_set:
                return await self.end(interaction, "BOOM", boom_idx=idx)
            self.revealed.add(idx)
            tile.style = discord.ButtonStyle.success
            tile.label = None
            tile.emoji = "💰"
            tile.disabled = True
            if len(self.revealed) >= TILES - self.mines:
                return await self.end(interaction, "CLEAR")
            k = len(self.revealed)
            m = multiplier(k, self.mines)
            self.cash.disabled = False
            self.cash.label = f"Rút tiền  x{m:.2f}  ({int(self.bet * m):,})"
            f = await self.image_file()
            await interaction.response.edit_message(embed=self.embed(), view=self, attachments=[f])

    async def cash_out(self, interaction: discord.Interaction):
        async with self.lock:
            if self.done:
                return await interaction.response.defer()
            await self.end(interaction, "CASH")

    async def end(self, interaction, reason, boom_idx=None):
        self.done = True
        self.stop()
        self.cog.busy.discard(self.user.id)
        self.cog.games.pop(self.user.id, None)

        k = len(self.revealed)
        if reason == "BOOM":
            payout = 0
        elif k > 0:
            payout = int(self.bet * multiplier(k, self.mines))
        else:
            payout = self.bet  # chưa đào ô nào mà hết giờ → hoàn cược

        p = self.profile
        p["money"] += payout
        p["mine_games"] = p.get("mine_games", 0) + 1
        net = payout - self.bet
        if net > 0:
            p["mine_wins"] = p.get("mine_wins", 0) + 1
            p["mine_best"] = max(p.get("mine_best", 0), net)
        p["mine_profit"] = p.get("mine_profit", 0) + net
        self.bot.save_local()

        # lật toàn bộ bản đồ trên nút bấm
        for t in self.tiles:
            t.disabled = True
            if t.idx in self.mine_set:
                t.label = None
                if t.idx == boom_idx:
                    t.emoji, t.style = "💥", discord.ButtonStyle.danger
                else:
                    t.emoji, t.style = "💣", discord.ButtonStyle.secondary
            elif t.idx not in self.revealed:
                t.label, t.emoji = "·", None
        self.cash.disabled = True
        self.cash.label = "Kết thúc"

        embed = self.embed(reason, payout, boom=(reason == "BOOM"))
        try:
            f = await self.image_file(reason, payout, boom_idx)
            if interaction is not None:
                await interaction.response.edit_message(embed=embed, view=self, attachments=[f])
            elif self.message:
                await self.message.edit(embed=embed, view=self, attachments=[f])
        except discord.HTTPException as e:
            print(f"⚠️ Lỗi cập nhật Đào Vàng: {e}")

    async def on_timeout(self):
        async with self.lock:
            if not self.done:
                await self.end(None, "TIMEOUT")


class MineCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.busy = set()
        self.games = {}  # user_id -> MineView đang mở (dùng cho !soimo)

    def is_admin(self, user_id):
        return int(user_id) in getattr(self.bot, "admin_ids", [])

    @commands.command(name="daovang", aliases=["mine", "mines", "daomo"])
    @commands.cooldown(1, 4, commands.BucketType.user)
    @in_room
    async def daovang(self, ctx, bet: str = None, mines: int = DEFAULT_MINES):
        u = self.bot.get_profile(ctx.author.id)
        u["name"] = ctx.author.name

        if bet is None or bet.lower() in ("luat", "help", "huongdan"):
            demo = " • ".join(f"{m} mìn: x{multiplier(1, m):.2f}" for m in (2, 4, 7, 10))
            e = discord.Embed(title="⛏️ ĐÀO VÀNG — DÒ MÌN", color=0xf1c40f, description=(
                f"Gõ `!daovang <cược> [số_mìn]` — ví dụ `!daovang 50k 5`\n"
                f"Cược **{MIN_BET:,} – {MAX_BET:,}** Vàng • Số mìn **{MIN_MINES}–{MAX_MINES}** (mặc định {DEFAULT_MINES}) • Số dư: **{u['money']:,}**\n\n"
                f"• Lưới **{ROWS}x{COLS}** = {TILES} ô, toạ độ **A1 → E4**. Mỗi ô có vàng làm hệ số thưởng tăng.\n"
                "• Bấm **💰 Rút tiền** bất cứ lúc nào để chốt lời. Trúng 💣 là mất cược.\n"
                "• Càng nhiều mìn, hệ số tăng càng nhanh nhưng càng dễ nổ.\n"
                f"• Hệ số sau ô đầu tiên: {demo}\n"
                f"• Thống kê của bạn: **{u.get('mine_wins', 0)}/{u.get('mine_games', 0)}** ván thắng • lời lớn nhất **{u.get('mine_best', 0):,}**"))
            return await ctx.send(embed=e)

        if ctx.author.id in self.busy:
            return await ctx.send("⚠️ Bạn đang có một mỏ chưa đào xong!")
        amount = parse_bet(bet, u["money"])
        if amount is None or amount <= 0:
            return await ctx.send("❌ Số tiền cược không hợp lệ. Ví dụ: `!daovang 50k 5`")
        if bet.lower() in ("all", "allin", "tatca", "het"):
            amount = min(amount, MAX_BET)
        if amount < MIN_BET:
            return await ctx.send(f"❌ Cược tối thiểu là **{MIN_BET:,} Vàng**.")
        if amount > MAX_BET:
            return await ctx.send(f"❌ Cược tối đa là **{MAX_BET:,} Vàng**.")
        if not (MIN_MINES <= mines <= MAX_MINES):
            return await ctx.send(f"❌ Số mìn phải từ **{MIN_MINES}** đến **{MAX_MINES}**.")
        if amount > u["money"]:
            return await ctx.send(f"❌ Bạn chỉ có **{u['money']:,} Vàng**. Thử `!diemdanh` để nhận vàng mỗi ngày!")

        u["money"] -= amount
        self.bot.save_local()
        self.busy.add(ctx.author.id)
        view = MineView(self, ctx, u, amount, mines)
        try:
            f = await view.image_file()
            view.message = await ctx.send(embed=view.embed(), view=view, file=f)
            self.games[ctx.author.id] = view
        except Exception as e:
            self.busy.discard(ctx.author.id)
            self.games.pop(ctx.author.id, None)
            view.stop()
            u["money"] += amount
            self.bot.save_local()
            print(f"⚠️ Lỗi Đào Vàng: {e}")
            await ctx.send("⚠️ Có lỗi khi mở mỏ, đã hoàn lại tiền cược.")

    # ---------- ADMIN: soi mỏ ----------
    @commands.command(name="soimo", aliases=["soimin", "xemmin"])
    async def soimo(self, ctx, member: discord.Member = None):
        if not self.is_admin(ctx.author.id):
            return  # im lặng như các lệnh admin khác, người thường không biết lệnh tồn tại

        # xoá tin lệnh cho kín (cần quyền Manage Messages; không có thì bỏ qua)
        try:
            await ctx.message.delete()
        except (discord.Forbidden, discord.HTTPException):
            pass

        target_id = member.id if member else ctx.author.id
        view = self.games.get(target_id)

        if view is None:
            if member is not None:
                return await self._dm(ctx, f"🔍 **{member.display_name}** không có mỏ nào đang mở.")
            if not self.games:
                return await self._dm(ctx, "🔍 Hiện không có mỏ nào đang mở.")
            lines = [f"• **{v.user.display_name}** (`{uid}`) — cược {v.bet:,}, {v.mines} mìn, đã đào {len(v.revealed)}"
                     for uid, v in self.games.items()]
            return await self._dm(ctx, "⛏️ **Các mỏ đang mở** — gõ `!soimo @người_chơi` để soi:\n" + "\n".join(lines))

        mines_txt = ", ".join(coord(i) for i in sorted(view.mine_set))
        safe_left = [coord(i) for i in range(TILES) if i not in view.mine_set and i not in view.revealed]
        e = discord.Embed(title=f"🕵️ SOI MỎ — {view.user.display_name}", color=0xff4fd8, description=(
            f"Cược **{view.bet:,}** • **{view.mines}** mìn • đã đào **{len(view.revealed)}**\n"
            f"💣 **Mìn:** `{mines_txt}`\n"
            f"✅ **Ô an toàn còn lại:** `{', '.join(safe_left) or 'hết'}`"))
        e.set_image(url="attachment://mine.png")
        if view.message:
            e.add_field(name="Ván", value=f"[Tới tin nhắn]({view.message.jump_url})")
        f = await view.image_file(peek=True)
        await self._dm(ctx, embed=e, file=f)

    async def _dm(self, ctx, content=None, **kw):
        try:
            await ctx.author.send(content, **kw)
        except discord.Forbidden:
            # chặn DM → gửi tạm vào kênh và tự xoá sau 8 giây
            await ctx.send(content or "🔍 (mở DM để xem ảnh soi mỏ)", delete_after=8,
                           **{k: v for k, v in kw.items() if k == "embed"})


async def setup(bot):
    await bot.add_cog(MineCog(bot))
