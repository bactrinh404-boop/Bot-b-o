"""
stock_images.py — Ảnh cho game Chứng Khoán (Pillow), dùng bộ vẽ chung game_images.py.

Phong cách: BẢNG ĐIỆN sàn chứng khoán Việt Nam — nền tối phẳng, số liệu chữ đơn cách (mono),
màu theo trạng thái giá:  xanh lá = tăng • đỏ = giảm • vàng = đứng giá • tím = tăng mạnh • xanh lơ = giảm mạnh.
Mọi giá trị màu/cỡ chữ/khoảng cách nằm trong TOKENS bên dưới → muốn đổi giao diện chỉ sửa ở đây.
Mọi hàm là hàm đồng bộ → gọi bằng `await asyncio.to_thread(...)`. Không dùng emoji trong ảnh.
Muốn chữ đẹp hơn: bỏ DejaVuSansMono-Bold.ttf (hoặc font mono khác) vào assets/fonts/.
"""
import os
from functools import lru_cache

from game_images import HAS_PIL, Image, ImageDraw, ImageFont, T, fit_font, get_font, rounded, text_w
from .stock_data import ROUNDS, START_CASH, STOCKS, SYMS

# ==========================================
# TOKENS
# ==========================================
BG = (10, 13, 18)
PANEL = (18, 23, 31)
PANEL_ALT = (22, 28, 38)
LINE = (38, 47, 60)
TEXT = (236, 240, 245)
MUTED = (148, 160, 178)
UP = (0, 205, 115)
DOWN = (255, 82, 82)
REF = (255, 205, 50)       # vàng: đứng giá / điểm nhấn duy nhất của giao diện
CEIL = (205, 125, 255)     # tím: tăng mạnh
FLOOR = (70, 210, 235)     # xanh lơ: giảm mạnh
EVENT = (255, 150, 60)
BIG_MOVE = 0.08            # từ ±8% trở đi tính là "mạnh"

SP = {"xs": 4, "sm": 8, "md": 12, "lg": 16, "xl": 24, "xxl": 32}   # thang khoảng cách
FS = {"cap": 12, "small": 14, "body": 18, "num": 24, "title": 32}  # thang cỡ chữ
R = {"row": 6, "panel": 12, "pill": 99}                              # bo góc theo vai trò, không dùng một cỡ cho tất cả

PALETTE = [(52, 152, 219), (255, 99, 99), (46, 204, 113), (255, 205, 50), (175, 122, 255), (255, 150, 60),
           (26, 188, 156), (236, 240, 241), (253, 121, 168), (116, 185, 255), (255, 234, 167), (129, 236, 236)]

_MONO = [
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "fonts", "DejaVuSansMono-Bold.ttf"),
    "DejaVuSansMono-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
    "/usr/share/fonts/dejavu/DejaVuSansMono-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationMono-Bold.ttf",
    "C:\\Windows\\Fonts\\consolab.ttf",
    "/System/Library/Fonts/Menlo.ttc",
]


@lru_cache(maxsize=64)
def mono(size):
    """Font số liệu chữ đơn cách (các chữ số thẳng hàng). Không có thì dùng font chung."""
    for path in _MONO:
        try:
            return ImageFont.truetype(path, size)
        except Exception:
            continue
    return get_font(size)


def status_color(ch):
    if ch >= BIG_MOVE:
        return CEIL
    if ch > 0.0004:
        return UP
    if ch <= -BIG_MOVE:
        return FLOOR
    if ch < -0.0004:
        return DOWN
    return REF


def pl_color(x):
    """Lãi/lỗ cá nhân: chỉ xanh/đỏ/vàng (màu tím/xanh lơ dành riêng cho biến động giá)."""
    return UP if x > 0.0005 else DOWN if x < -0.0005 else REF


def _sp(x):
    """% có dấu, không bao giờ hiện -0.0%."""
    return f"{0.0 if abs(x * 100) < 0.05 else x * 100:+.1f}%"


def _tri(d, cx, cy, s, up, fill):
    if up:
        d.polygon([(cx, cy - s), (cx - s, cy + s * 0.8), (cx + s, cy + s * 0.8)], fill=fill)
    else:
        d.polygon([(cx, cy + s), (cx - s, cy - s * 0.8), (cx + s, cy - s * 0.8)], fill=fill)


def _spark(d, x, y, w, h, vals, color):
    vals = list(vals)[-11:]
    if len(vals) < 2:
        vals = [vals[0] if vals else 1] * 2
    lo, hi = min(vals), max(vals)
    span = (hi - lo) or max(1e-6, hi * 0.02)
    pts = [(x + i * w / (len(vals) - 1), y + h - (v - lo) / span * h) for i, v in enumerate(vals)]
    d.line(pts, fill=color, width=3, joint="curve")
    ex, ey = pts[-1]
    d.ellipse([ex - 4, ey - 4, ex + 4, ey + 4], fill=color)


def _index(prices):
    return sum(prices[s] / STOCKS[s]["start"] for s in SYMS) / len(SYMS) * 100


def _canvas(w, h):
    img = Image.new("RGB", (w, h), BG)
    return img, ImageDraw.Draw(img)


# ==========================================
# BẢNG ĐIỆN
# ==========================================
def board_image(rd, total, prices, prev, history, news_text="", event_name="", settling=False):
    if not HAS_PIL:
        return None
    W = 960
    pad = SP["xl"]
    head_h = 96
    event_h = 44 if event_name else 0
    news_h = 64 if news_text else 0
    row_h = 64
    H = head_h + event_h + news_h + 36 + 6 * row_h + 52
    img, d = _canvas(W, H)

    # --- đầu bảng: tên sàn, chỉ số, tiến độ vòng ---
    d.text((pad, SP["lg"]), T("Sàn chứng khoán hư cấu"), font=get_font(FS["title"]), fill=TEXT)
    idx, idx0 = _index(prices), _index(prev)
    ich = idx / idx0 - 1 if idx0 else 0
    ic = status_color(ich)
    d.text((pad, 62), T("Chỉ số HC"), font=get_font(FS["small"], False), fill=MUTED)
    d.text((pad + 92, 58), f"{idx:,.1f}", font=mono(FS["num"]), fill=ic)
    _tri(d, pad + 92 + 112, 72, 6, ich >= 0, ic)
    d.text((pad + 92 + 126, 58), f"{0.0 if abs(ich) < 0.00005 else ich * 100:+.2f}%", font=mono(FS["body"]), fill=ic)

    label = "Đang chốt giá" if settling else f"Vòng {rd}/{total}"
    d.text((W - pad, SP["lg"] + 2), T(label), font=get_font(FS["num"]), fill=REF, anchor="ra")
    seg_w, gap = 22, 4
    x0 = W - pad - total * seg_w - (total - 1) * gap
    for i in range(total):
        done = i < rd - (1 if not settling else 0) or (settling and i < rd)
        cur = i == rd - 1 and not settling
        fill = REF if cur else (LINE if not done else (110, 98, 40))
        rounded(d, [x0 + i * (seg_w + gap), 62, x0 + i * (seg_w + gap) + seg_w, 70], r=3, fill=fill)
    y = head_h

    # --- sự kiện toàn thị trường ---
    if event_name:
        rounded(d, [pad, y, W - pad, y + 36], r=R["panel"], fill=(40, 26, 14), outline=EVENT, width=2)
        txt = T("Sự kiện thị trường: " + event_name, 80)
        d.text((W // 2, y + 18), txt, font=fit_font(d, txt, FS["body"], W - 2 * pad - 24), fill=(255, 214, 170), anchor="mm")
        y += event_h

    # --- tin nóng (tag trạng thái nằm trong dải, không đặt nhãn phía trên) ---
    if news_text:
        rounded(d, [pad, y, W - pad, y + 54], r=R["panel"], fill=PANEL, outline=LINE, width=2)
        tag = T("Chưa kiểm chứng")
        tw = text_w(d, tag, get_font(FS["cap"])) + 2 * SP["md"]
        rounded(d, [W - pad - SP["md"] - tw, y + 14, W - pad - SP["md"], y + 40], r=R["pill"], outline=REF, width=2)
        d.text((W - pad - SP["md"] - tw / 2, y + 27), tag, font=get_font(FS["cap"]), fill=REF, anchor="mm")
        nt = T(news_text, 90)
        d.text((pad + SP["lg"], y + 27), nt, font=fit_font(d, nt, 21, W - 2 * pad - tw - 64), fill=TEXT, anchor="lm")
        y += news_h

    # --- tiêu đề cột ---
    cols = {"ma": pad + SP["sm"], "ten": pad + 112, "gia": 540, "tru": 560, "pct": 668, "xh": 764, "ct": W - pad}
    y += SP["sm"]
    for key, label, anchor in (("ma", "Mã", "la"), ("gia", "Giá", "ra"), ("tru", "+/-", "la"), ("pct", "%", "la"),
                               ("xh", "Xu hướng", "la"), ("ct", "Cổ tức", "ra")):
        d.text((cols[key], y), T(label), font=get_font(FS["cap"], False), fill=MUTED, anchor=anchor)
    y += 22
    d.line([(pad, y), (W - pad, y)], fill=LINE, width=1)

    # --- 6 dòng cổ phiếu ---
    for i, s in enumerate(SYMS):
        info = STOCKS[s]
        ry = y + 1 + i * row_h
        if i % 2:
            d.rectangle([pad, ry, W - pad, ry + row_h - 1], fill=PANEL_ALT)
        px, pv = prices[s], prev.get(s, prices[s])
        ch = px / pv - 1 if pv else 0
        col = status_color(ch)
        mid = ry + row_h // 2
        d.text((cols["ma"], mid), s, font=mono(30), fill=col, anchor="lm")
        d.text((cols["ten"], mid - 10), T(info["name"], 24), font=get_font(FS["small"], False), fill=TEXT, anchor="lm")
        d.text((cols["ten"], mid + 12), T(info["sector"]), font=get_font(FS["cap"], False), fill=MUTED, anchor="lm")
        d.text((cols["gia"], mid), f"{px:,.2f}", font=mono(30), fill=col, anchor="rm")
        d.text((cols["tru"], mid), f"{px - pv:+.2f}", font=mono(FS["body"]), fill=col, anchor="lm")
        if abs(ch) > 0.0004:
            _tri(d, cols["pct"] + 6, mid, 6, ch > 0, col)
        d.text((cols["pct"] + 18, mid), _sp(ch), font=mono(FS["body"]), fill=col, anchor="lm")
        _spark(d, cols["xh"], mid - 16, 112, 32, history[s], col)
        dv = info["div"]
        d.text((cols["ct"], mid), f"{dv * 100:.1f}%" if dv else "-", font=mono(FS["small"]),
               fill=UP if dv else MUTED, anchor="rm")
        d.line([(pad, ry + row_h - 1), (W - pad, ry + row_h - 1)], fill=LINE, width=1)

    # --- chú giải màu ---
    ly = y + 6 * row_h + SP["lg"] + 4
    lx = pad
    for col, label in ((CEIL, "Tăng mạnh (từ 8%)"), (UP, "Tăng"), (REF, "Đứng giá"), (DOWN, "Giảm"),
                       (FLOOR, "Giảm mạnh (từ 8%)")):
        d.rectangle([lx, ly + 3, lx + 10, ly + 13], fill=col)
        t = T(label)
        d.text((lx + 16, ly + 8), t, font=get_font(FS["cap"], False), fill=MUTED, anchor="lm")
        lx += 16 + text_w(d, t, get_font(FS["cap"], False)) + SP["xl"]
    return img


# ==========================================
# DANH MỤC CÁ NHÂN
# ==========================================
def portfolio_image(name, cash, free_cash, net, rank, n_players, rows, pending, rd, total):
    """rows: [(sym, 'LONG'|'SHORT', qty, avg_price, price, pl_pct, value)]"""
    if not HAS_PIL:
        return None
    W = 860
    pad = SP["xl"]
    H = 218 + max(1, len(rows)) * 48 + (44 if pending else 0) + SP["xl"]
    img, d = _canvas(W, H)

    nm = T(name, 24)
    d.text((pad, SP["lg"]), nm, font=fit_font(d, nm, FS["title"], 470), fill=TEXT)
    d.text((pad, 58), T(f"Vòng {rd}/{total} • hạng {rank}/{n_players}"), font=get_font(FS["small"], False), fill=MUTED)
    gain = net / START_CASH - 1
    gc = pl_color(gain)
    d.text((W - pad, SP["lg"]), f"{net:,.0f}", font=mono(40), fill=gc, anchor="ra")
    d.text((W - pad, 64), T("tổng tài sản (xu)"), font=get_font(FS["cap"], False), fill=MUTED, anchor="ra")
    rounded(d, [W - pad - 130, 86, W - pad, 114], r=R["pill"], outline=gc, width=2)
    d.text((W - pad - 65, 100), f"{_sp(gain)} vốn", font=mono(FS["small"]), fill=gc, anchor="mm")

    # 3 chỉ số tóm tắt: cột phân tách bằng vạch, không phải 3 thẻ giống nhau
    stocks_val = sum(r[6] for r in rows if r[1] == "LONG")
    y = 132
    d.line([(pad, y), (W - pad, y)], fill=LINE)
    cw = (W - 2 * pad) / 3
    for i, (lab, val) in enumerate((("Tiền mặt", cash), ("Khả dụng để mua", max(0, free_cash)), ("Cổ phiếu", stocks_val))):
        x = pad + i * cw + (SP["lg"] if i else 0)
        if i:
            d.line([(pad + i * cw, y + SP["md"]), (pad + i * cw, y + 60)], fill=LINE)
        d.text((x, y + SP["md"]), T(lab), font=get_font(FS["cap"], False), fill=MUTED)
        d.text((x, y + 32), f"{val:,.0f}", font=mono(FS["num"]), fill=TEXT)
    y += 72
    d.line([(pad, y), (W - pad, y)], fill=LINE)

    heads = ((pad + SP["sm"], "Mã", "la"), (190, "Hướng", "la"), (330, "SL", "ra"), (450, "Giá vốn", "ra"),
             (570, "Giá nay", "ra"), (680, "Lãi/lỗ", "ra"), (W - pad, "Giá trị", "ra"))
    y += SP["sm"]
    for x, lab, an in heads:
        d.text((x, y), T(lab), font=get_font(FS["cap"], False), fill=MUTED, anchor=an)
    y += 24
    if not rows:
        d.text((W // 2, y + 22), T("Chưa nắm giữ cổ phiếu nào."), font=get_font(FS["body"], False), fill=MUTED, anchor="mm")
        y += 48
    for i, (sym, side, q, avg, px, pl, val) in enumerate(rows):
        if i % 2:
            d.rectangle([pad, y, W - pad, y + 47], fill=PANEL_ALT)
        mid = y + 24
        c = pl_color(pl)
        d.text((pad + SP["sm"], mid), sym, font=mono(24), fill=c, anchor="lm")
        d.text((190, mid), T("Bán khống" if side == "SHORT" else "Nắm giữ"), font=get_font(FS["small"], False),
               fill=DOWN if side == "SHORT" else TEXT, anchor="lm")
        d.text((330, mid), f"{q:,}", font=mono(FS["body"]), fill=TEXT, anchor="rm")
        d.text((450, mid), f"{avg:,.2f}", font=mono(FS["small"]), fill=MUTED, anchor="rm")
        d.text((570, mid), f"{px:,.2f}", font=mono(FS["small"]), fill=TEXT, anchor="rm")
        d.text((680, mid), _sp(pl), font=mono(FS["body"]), fill=c, anchor="rm")
        d.text((W - pad, mid), f"{val:,.0f}", font=mono(FS["small"]), fill=TEXT, anchor="rm")
        y += 48
    if pending:
        txt = T("Lệnh chờ: " + " • ".join(pending), 110)
        d.text((pad, y + SP["md"]), txt, font=fit_font(d, txt, FS["small"], W - 2 * pad, bold=False), fill=REF)
    return img


# ==========================================
# BIỂU ĐỒ
# ==========================================
def line_chart(title, subtitle, xlabels, series, ylabel="", base=None):
    """series: [(tên, màu, [giá trị...])]. `base`: đường tham chiếu đứt nét."""
    if not HAS_PIL:
        return None
    W, H = 960, 540
    img, d = _canvas(W, H)
    pad = SP["xl"]
    d.text((pad, SP["lg"]), T(title), font=get_font(FS["title"] - 4), fill=TEXT)
    d.text((pad, 56), T(subtitle), font=get_font(FS["small"], False), fill=MUTED)
    L, Rr, Tp, B = 92, 250, 100, H - 56
    pw, ph = W - L - Rr, B - Tp
    vals = [v for _, _, vs in series for v in vs] + ([base] if base is not None else [])
    lo, hi = min(vals), max(vals)
    padv = (hi - lo) * 0.08 or max(1.0, hi * 0.02)
    lo, hi = lo - padv, hi + padv
    for i in range(5):
        gy = Tp + ph * i / 4
        d.line([(L, gy), (L + pw, gy)], fill=LINE)
        d.text((L - 14, gy), f"{hi - (hi - lo) * i / 4:,.0f}", font=mono(FS["cap"]), fill=MUTED, anchor="rm")
    n = max(len(xlabels), 2)
    for i, xl in enumerate(xlabels):
        d.text((L + pw * i / (n - 1), B + 22), str(xl), font=mono(FS["cap"]), fill=MUTED, anchor="mm")

    def ypos(v):
        return Tp + ph * (1 - (v - lo) / (hi - lo))
    if base is not None:
        by = ypos(base)
        for x in range(L, L + pw, 12):
            d.line([(x, by), (x + 6, by)], fill=MUTED)
    for name, col, vs in series:
        pts = [(L + pw * i / (n - 1), ypos(v)) for i, v in enumerate(vs)]
        if len(pts) >= 2:
            d.line(pts, fill=col, width=3, joint="curve")
        if pts:
            d.ellipse([pts[-1][0] - 4, pts[-1][1] - 4, pts[-1][0] + 4, pts[-1][1] + 4], fill=col)
    order = sorted(series, key=lambda s: s[2][-1] if s[2] else 0, reverse=True)
    for i, (name, col, vs) in enumerate(order[:12]):
        ly = Tp + i * 31
        d.rectangle([L + pw + 28, ly + 5, L + pw + 40, ly + 17], fill=col)
        nm = T(name, 14)
        d.text((L + pw + 50, ly + 2), nm, font=fit_font(d, nm, FS["small"], 110), fill=TEXT)
        d.text((L + pw + 50, ly + 18), f"{vs[-1]:,.0f}" if vs else "", font=mono(FS["cap"]), fill=MUTED)
    if ylabel:
        d.text((L, Tp - 24), T(ylabel), font=get_font(FS["cap"]), fill=MUTED)
    return img


def stock_chart(history):
    """Chỉ số quy đổi (=100 ở vòng đầu) của 6 mã."""
    xl = list(range(len(next(iter(history.values())))))
    series = [(s, STOCKS[s]["color"], [v / history[s][0] * 100 for v in history[s]]) for s in SYMS]
    return line_chart("Diễn biến giá cổ phiếu", "Quy đổi: 100 = giá ban đầu • trục ngang là số vòng", xl, series, base=100)


def networth_chart(players_hist):
    """players_hist: [(tên, [tài sản qua các vòng])]"""
    n = max(len(h) for _, h in players_hist)
    series = [(nm, PALETTE[i % len(PALETTE)], h) for i, (nm, h) in enumerate(players_hist)]
    return line_chart("Tài sản qua từng vòng", "Nét đứt là vốn ban đầu • trục ngang là số vòng", list(range(n)),
                      series, base=START_CASH)
