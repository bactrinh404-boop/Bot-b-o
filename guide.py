"""
guide.py — Cẩm nang !huongdan có TRANG cho từng mục (thay menu cũ chỉ có 1 embed rất dài).

  !huongdan            — Mục lục + menu chọn mục, bấm ◀ ▶ lật trang, 🏠 về mục lục
  !huongdan <mục>      — Nhảy thẳng vào mục, ví dụ !huongdan thucung (gõ sai thì bot gợi ý)

Muốn thêm/sửa hướng dẫn: chỉ sửa SECTIONS bên dưới. Mỗi mục là một hàm trả về danh sách trang [(tiêu_đề, nội_dung)].
Số liệu lấy thẳng từ code game (mục tiêu, nhân vật, mức cược...) nên không bị lệch khi game đổi.
"""
import discord
from discord.ext import commands
from discord.ui import Button, Select, View

LIMIT = 3300       # ký tự tối đa mỗi trang (embed cho phép 4096)
COLOR = 0x00a8ff


# ==========================================
# TIỆN ÍCH TẠO TRANG
# ==========================================
def split_text(text, title, limit=LIMIT):
    """Cắt văn bản dài theo dòng thành nhiều trang."""
    out, cur = [], ""
    for line in text.split("\n"):
        if cur and len(cur) + len(line) + 1 > limit:
            out.append((title, cur.strip()))
            cur = ""
        cur += line + "\n"
    if cur.strip():
        out.append((title, cur.strip()))
    return out


def pages_from_embed(e, title):
    """Gộp mô tả + các field của một embed có sẵn thành các trang vừa khổ."""
    pages, cur = [], (e.description or "") + "\n\n"
    for f in e.fields:
        chunk = f"**{f.name}**\n{f.value}\n\n"
        if len(cur) + len(chunk) > LIMIT and cur.strip():
            pages.append((title, cur.strip()))
            cur = ""
        cur += chunk
    if cur.strip():
        pages.append((title, cur.strip()))
    return pages


def gold(n):
    return f"{n:,}"


# ==========================================
# NỘI DUNG CÁC MỤC
# ==========================================
def p_batdau():
    return [
        ("Làm quen nhanh", (
            "**💰 Vàng** là tiền chung của mọi game: thắng thì có, cược thua thì mất.\n\n"
            "• **`!diemdanh`** (`!dd`) — nhận vàng mỗi ngày. Điểm danh liên tiếp để tăng **chuỗi 🔥**, ngày thứ 7 thưởng lớn; bỏ một ngày là chuỗi về 1.\n"
            "• **`!hoso [@người]`** — thẻ hồ sơ dạng ảnh: quân hàm, ví vàng, thống kê.\n"
            "• **`!bangxephang`** — bảng xếp hạng dạng ảnh, đổi mục bằng menu.\n"
            "• **`!chuyentien @người <số>`** — chuyển vàng, nhập gọn như `50k`, `1m`.\n"
            "• **`!cuahang`** — cửa hàng của bot.\n"
            "• **`!trochoi`** — danh sách mọi game, bấm chọn để xem cách chơi nhanh.\n\n"
            "**Cách nhập tiền cược:** `10k` = 10.000 • `1m` = 1.000.000 • `all` = tất cả (tới mức tối đa của game).")),
        ("Phòng riêng cho mọi game", (
            "Để nhiều ván chạy song song mà không làm kênh chung bị trôi, bot mở **phòng riêng** (luồng riêng tư) cho từng ván:\n\n"
            "**👥 Game nhiều người** (Cướp Ngân Hàng, Đại Chiến TG I, Phá Án, Chú Thuật Hồi Chiến, Chứng Khoán)\n"
            "→ Sảnh chờ ở kênh chung. Chủ phòng bấm **Bắt đầu**, bot mở phòng riêng và tự thêm người chơi vào. Kênh chung được trả tự do để mở ván khác.\n\n"
            "**🙋 Game 1 người** (Xì Dách, Đào Vàng, Tài Xỉu, Quay Hũ, Đoán Số)\n"
            "→ Không tách phòng, chơi thẳng tại kênh bạn gõ lệnh.\n\n"
            "**🏇 Đua Ngựa** là sảnh cược chung cả kênh nên không tách phòng. **🐾 Thú cưng** là lệnh quản lý cá nhân nên dùng ở kênh nào cũng được.\n\n"
            "**Quản lý phòng**\n"
            "• `!huy` gõ ngay trong phòng để huỷ ván (người mở, Admin hoặc người có quyền Quản lý tin nhắn).\n"
            "• Không ai thao tác **5 phút** thì ván tự đóng.\n"
            "• Ván kết thúc khoảng **3 phút** sau, phòng tự khoá và lưu trữ.\n"
            "• Nếu bot thiếu quyền tạo luồng riêng tư, game vẫn chơi ngay tại kênh hiện tại như trước.")),
    ]


def p_cuop():
    from heist_game import HEIST_ROLES, HEIST_TARGETS, build_heist_guide_embed
    intro = (
        "Gõ **`!cuopnganhang`** (`!heist`, `!cuop`) để lập băng cướp **1–8 người**, có thể thêm **Bot AI**.\n\n"
        f"🎯 **{len(HEIST_TARGETS)} mục tiêu** từ Ngân Hàng Trung Ương tới Hầm Đen, Hầm Thiên Hà, Hầm Vĩnh Cửu (quỹ rất lớn).\n"
        f"🎭 **{len(HEIST_ROLES)} chuyên môn**, mỗi người một kỹ năng bị động + **1 tuyệt chiêu** dùng trong trận. Mua bằng Vàng hoặc làm nhiệm vụ để mở khoá.\n"
        "🎚️ **Độ khó** từ Dễ tới Siêu Ác Mộng: càng khó thưởng càng cao, cần thêm người.\n"
        "🪖 **Chặng đột nhập:** thường 5 chặng, hầm lớn có thêm chặng phụ (6–7 chặng) và **thưởng vàng riêng ở chặng cuối**; vài hầm có **Luật Hầm** mỗi chặng.\n"
        "🧰 **Trang bị hỗ trợ** mua trước giờ G: phá sóng, áo giáp, máy khoan, trực thăng...\n"
        "🤝 **Cú twist cuối trận:** cả nhóm bí mật chọn **Chia Đều** (thưởng đồng đội) hay **Ôm Tiền Bỏ Trốn**.\n\n"
        "**Lệnh phụ:** `!dokhocuop` xem độ khó • `!nhanvatcuop` xem nhân vật & mục tiêu • `!huy` huỷ sảnh/ván.\n"
        "Các trang sau là danh sách chi tiết: độ khó, mục tiêu, chuyên môn.")
    return [("Tổng quan", intro)] + pages_from_embed(build_heist_guide_embed(), "Chi tiết")


def p_daichien():
    from ww1_data import GAME_RULES_TEXT, LORE_INTRO_TEXT, TECH_TREE, WWI_NATIONS
    pages = [("Tổng quan", (
        "Gõ **`!daichien`** (`!ww1`, `!choi`) để mở sảnh **3–9 người** (thêm Bot AI nếu thiếu). Mỗi người bốc một **quốc gia**, "
        "hai phe đánh nhau theo kiểu **Ma Sói thời chiến** có đêm/ngày và bỏ phiếu.\n\n"
        "• `!quocgia` — xem 9 cường quốc • `!nangcap` — nâng công nghệ quân sự bằng vàng • `!huy` — huỷ ván.\n"
        "Các trang sau: luật & 6 chức vụ, bối cảnh, 9 quốc gia, cây công nghệ."))]
    pages += split_text(GAME_RULES_TEXT, "Luật & 6 chức vụ")
    pages += split_text(LORE_INTRO_TEXT, "Bối cảnh 1914")
    for team, name in (("Entente", "🔵 Phe Hiệp Ước"), ("Central", "🔴 Phe Liên Minh Trung Tâm")):
        body = "\n".join(f"{v['flag']} **{v['name']}** — *{v['skill_name']}*: {v['skill_desc']}" for v in WWI_NATIONS.values() if v["team"] == team)
        pages += split_text(body, name)
    tech = "Dùng Vàng thưởng sau mỗi trận để nâng cấp vĩnh viễn qua **`!nangcap`**:\n\n" + "\n".join(
        f"• **{v['name']}** (tối đa Lv{v['max_lvl']}, giá gốc {gold(v['base_cost'])}/cấp): {v['desc']}" for v in TECH_TREE.values())
    return pages + [("Cây công nghệ", tech)]


def p_phaan():
    from phaan_game import rules_embed
    intro = ("Gõ **`!phaan`** (`!pa`, `!vuan`) để mở sảnh **1–8 người**: cả đội cùng điều tra một vụ án, "
             "mỗi vai chỉ đọc chính xác **một loại** manh mối nên phải chia sẻ và ghép lại.\n\n"
             "Không ai thao tác **5 phút** thì ván tự đóng • `!huy` huỷ giữa chừng.")
    return [("Tổng quan", intro)] + pages_from_embed(rules_embed(), "Luật chi tiết")


def p_nhanh():
    xmin, xmax, mmin, mmax, cmin, cmax = 10_000, 15_000_000, 10_000, 2_000_000, 10_000, 10_000_000
    try:  # lấy mức cược thật từ code game
        import casino_games as cg, mine_game as mg, xidach_game as xg
        xmin, xmax, mmin, mmax, cmin, cmax = xg.MIN_BET, xg.MAX_BET, mg.MIN_BET, mg.MAX_BET, cg.MIN_BET, cg.MAX_BET
    except Exception:
        pass
    try:
        from casino_games import GUESS_MAX, GUESS_MULT, SLOT_TRIPLE
        slots = " • ".join(f"{s}{s}{s} x{m}" for s, m in SLOT_TRIPLE.items())
        guess = " • ".join(f"lượt {k}: x{m:g}" for k, m in GUESS_MULT.items())
    except Exception:
        slots, guess, GUESS_MAX = "", "", 6
    return [
        ("🃏 Xì Dách", (
            f"`!xidach <cược>` (`!xd`, `!bj`) — ví dụ `!xd 50k`, `!xd all`. Cược **{gold(xmin)} – {gold(xmax)}**.\n\n"
            "• **Xì Bàng** (2 Át) thắng **x3** • **Xì Dách** (Át + 10/J/Q/K) và **Ngũ Linh** (5 lá ≤ 21) thắng **x2**.\n"
            "• Còn lại so điểm gần 21, trên 21 là **Quắc**. Nhà cái rút tới khi đủ **17**. Bằng điểm thì hoà.\n"
            "• Nút **Gấp đôi** chỉ ở lượt đầu: x2 cược, rút đúng 1 lá.")),
        ("⛏️ Đào Vàng", (
            f"`!daovang <cược> [số mìn]` (`!mine`) — ví dụ `!daovang 50k 5`. Cược **{gold(mmin)} – {gold(mmax)}**.\n\n"
            "• Lưới **4×5 = 20 ô**, giấu 2–10 quả mìn. Mỗi ô an toàn làm hệ số thưởng tăng.\n"
            "• Bấm **💰 Rút tiền** bất cứ lúc nào để chốt lời; trúng 💣 là mất cược.\n"
            "• Nhiều mìn thì hệ số lên nhanh nhưng dễ nổ. Đào sạch ô an toàn là thắng lớn tự động.")),
        ("🎲 Tài Xỉu", (
            f"`!taixiu <cược> <tai|xiu>` (`!tx`). Cược **{gold(cmin)} – {gold(cmax)}**.\n\n"
            "• Lắc 3 xúc xắc: tổng **11–17 là Tài**, **4–10 là Xỉu**, thắng nhận **x2**.\n"
            "• Ra **bộ ba** (3 mặt giống nhau, bão) thì nhà cái ăn cả hai cửa.")),
        ("🎰 Quay Hũ", (
            f"`!quayhu <cược>` (`!slot`). Cược **{gold(cmin)} – {gold(cmax)}**.\n\n"
            f"• Quay 3 cuộn. Ba biểu tượng giống nhau trả thưởng: {slots}\n"
            "• Đúng 2 quả 🍒 thì hoàn cược. Ba 7️⃣ là **Jackpot**.")),
        ("🔢 Đoán Số", (
            f"`!doanso <cược>` (`!ds`). Cược **{gold(cmin)} – {gold(cmax)}**.\n\n"
            f"• Bot nghĩ một số **1–100**, bạn có **{GUESS_MAX} lượt**, gõ số vào phòng để đoán.\n"
            f"• Đoán càng sớm thưởng càng lớn: {guess}\n"
            "• `!huy` hoặc im lặng **5 phút**: chưa đoán lượt nào thì hoàn cược, đã đoán rồi thì mất cược.")),
    ]


def p_duangua():
    from horse_race import BET_SECONDS, CREATE_COOLDOWN, MAX_TOTAL, MIN_BET
    return [("Cách chơi", (
        "Gõ **`!duangua`** (`!horse`, `!dua`) để mở một cuộc đua **6 ngựa**, mỗi con một đặc điểm và một **tỉ lệ ăn** riêng "
        "(ngựa mạnh ăn ít, ngựa yếu ăn nhiều).\n\n"
        f"• **Sảnh cược mở {BET_SECONDS // 3600} giờ**, chủ cuộc bấm **Chạy ngay** để chạy sớm. Cược **{gold(MIN_BET)} – {gold(MAX_TOTAL)}**/người.\n"
        "• Ngựa bạn chọn về nhất thì nhận theo tỉ lệ ăn; cược trượt thì mất tiền cược.\n"
        "• Giữa cuộc đua có thể xảy ra **sự kiện bất ngờ** làm đảo kết quả.\n"
        "• Chủ cuộc đua hưởng **5%** tổng tiền cược thua.\n"
        f"• Admin mở không giới hạn; người thường mở **1 cuộc mỗi {CREATE_COOLDOWN // 3600} giờ**.\n"
        "• Trong lúc chờ bạn vẫn chơi game khác song song. `!huy` huỷ sảnh và **hoàn tiền toàn bộ**."))]


def p_thucung():
    return [
        ("Cơ bản", (
            "**Vòng đời:** mua trứng → ấp (3 phút – 2 giờ) → nở thú (Thường → Thần Thoại, thêm 2 hạng **Giới Hạn** không rơi từ trứng) → "
            "cho ăn lên cấp → cử đi **thám hiểm 1 phút – 12 giờ** lấy vàng, hoặc **săn thú** nhanh mỗi 30 giây.\n\n"
            "• **Cấp tối đa 50** ở ★1, **+25 cấp cho mỗi ★ thêm** (★5 = cấp 150).\n"
            "• Thú hiếm + cấp cao + đồ nâng cấp = nhiều vàng hơn. Thú có **hệ** (Mèo, Chó, Chim, Thỏ, Rùa, Rồng): đi vùng hợp hệ được **+10% vàng**.\n"
            "• 🎁 Mỗi ngày **1 trứng miễn phí**. Nhận liên tiếp để tăng chuỗi 🔥, ngày thứ 7 ra **Trứng Bạc**.\n"
            "• 🏅 Lv 10 / 20 / 30 đổi **danh hiệu** và **thức tỉnh** (viền thẻ đổi màu, +5% vàng thám hiểm mỗi mốc).\n"
            "• Tiến độ ấp/thám hiểm tính theo thời gian thật, bot khởi động lại không mất.\n"
            "• 🎞️ Nở trứng, săn thú, triệu hồi, lai tạo, nâng sao, thú hiếm đều có **hoạt ảnh GIF**.\n\n"
            "**Bắt đầu:** gõ `!thucung` (`!pet`, `!tc`) để mở chuồng.")),
        ("Bảng lệnh", (
            "• **`!thucung`** — mở chuồng: mua trứng, cho ăn, thám hiểm, nâng cấp, chợ\n"
            "• **`!santhu [số #]`** (`!hunt`) — săn nhanh, hồi **30 giây**: vàng + XP, có thể nhặt Bánh Quy, phụ kiện, Trứng Bạc. Bỏ trống số # thì dùng thú cấp cao nhất đang rảnh\n"
            "• **`!chothu`** — Chợ Thú, xem & mua thú người khác rao\n"
            "• **`!banthu <số #> <giá>`** — đăng bán nhanh (thuế chợ 5%, tối đa 5 tin)\n"
            "• **`!xem <số #> [@người]`** — thẻ thú để khoe\n"
            "• **`!mac <số #> <mã>`** / **`!thao <số #> <hat|back|aura>`** — mặc/tháo phụ kiện\n"
            "• **`!nangsao <số #>`** — hiến thú trùng loài để thêm ★ (+10% vàng mỗi sao, tối đa ★5)\n"
            "• **`!ghep [mã]`** — ghép **3 món trùng** thành bản ✦ mạnh hơn 30% (phí 50% giá món)\n"
            "• **`!chiso`** — bảng ảnh chỉ số **tất cả thú** (chuồng + túi, xếp theo lực chiến) • **`!chiso <số #> [@người]`** — thẻ chi tiết một thú • **`!chiso @người`** — thú của họ\n"
            "• **`!danhquai`** (`!quai`, `!dq`) — đánh quái ngẫu nhiên bằng đội hình, hồi **30 giây**: thắng được vàng + XP, trận diễn ra từng vòng có ảnh ngay trong chat, thắng liên tiếp được **chuỗi 🔥 +10% vàng/trận**\n"
            "• **`!doihinh <#> [#] [#]`** — xếp đội 1–3 thú (thú đầu đứng tuyến đầu) • **`!daupet`** — đánh ải, Boss ngày\n"
            "• **`!thachdau @người`** — giao hữu với đội người khác, trận diễn ra từng vòng ngay trong chat\n"
            "• **`!bosuutap`** — bộ sưu tập, thưởng khi đủ loài của một hạng\n"
            "• **`!toppet`** — bảng xếp hạng • **`!nhiemvu`** — nhiệm vụ ngày/tuần trả vàng ngay\n"
            "• **`!phukien`** — cửa hàng phụ kiện\n"
            "• **`!kiemdo`** — hướng dẫn kiếm đồ xịn có ảnh: nguồn đồ, món mạnh nhất, bản ✦, các bộ")),
        ("Chiến đấu & chỉ số", (
            "**Chỉ số mỗi thú** (xem bằng `!chiso`): ❤️ **HP** máu • ⚔️ **ATK** sức đánh • 🛡️ **DEF** phòng thủ (giảm sát thương nhận) • "
            "💨 **SPD** tốc độ (nhanh đánh trước) • 💥 **Chí mạng** (đòn ×1,5) • 🌀 **Né** (tránh hẳn một đòn).\n"
            "Chỉ số tăng theo cấp, độ hiếm, ★, Shiny và phụ kiện (Mũ → ATK, Lưng → HP + DEF, Hào quang → SPD); mỗi loài lệch nhẹ ±8%.\n\n"
            "**Vai trò theo hệ — để build đội:**\n"
            "• 🛡️ **Rùa — Tanker:** HP + DEF cao nhất, đánh yếu. Xếp **đứng đầu** để gánh đòn.\n"
            "• 🗡️ **Mèo — Sát thủ:** ATK + chí mạng cao, mỏng máu.\n"
            "• 🐉 **Rồng — Bá chủ:** ATK cao, đủ máu và giáp.\n"
            "• 🪽 **Chim — Tốc độ:** nhanh nhất, né khá, giáp mỏng.\n"
            "• 🌀 **Thỏ — Né tránh:** né nhiều nhất, sức đánh vừa.\n"
            "• ⚔️ **Chó — Chiến binh:** cân bằng.\n\n"
            "**Xếp đội:** địch luôn đánh thú **đứng đầu** còn sống trước, nên `!doihinh <Rùa> <Mèo> <Chim>` thường tốt hơn xếp ngược. "
            "Đủ 3 thú cùng hệ +15% ATK/HP/DEF, 3 hệ khác nhau +10%.\n\n"
            "**Nơi đánh:** `!danhquai` (quái ngẫu nhiên, cấp quanh đội của bạn, hạng ngẫu nhiên) • `!daupet` (60 ải, Boss ngày) • `!thachdau @người`. "
            "Thắng được XP cho cả đội, đánh quái và ải còn được vàng.")),
        ("Thời tiết & thú hiếm", (
            "• 🌦️ Thời tiết **chung cả server**, đổi mỗi **3 giờ** (nắng, mưa, sương mù, tuyết, bão, sao băng, cầu vồng, nguyệt thực). "
            "Mỗi loại **+vàng** một vùng và **−15%** một vùng khác.\n"
            "• 🐾 **Thú hoang:** thám hiểm thành công đôi khi gặp thú hoang và nhận luôn; chuyến càng dài càng dễ gặp.\n"
            "• ✨ **Thú Giới Hạn:** chỉ gặp ở **đúng vùng + đúng thời tiết**, số lượng có hạn mỗi mùa (30 ngày) toàn server. "
            "Cầu vồng / nguyệt thực mới có hạng **Giới Hạn VIP**.\n"
            "• ⛈️ 🌠 🌈 🌘 **Điểm sự kiện** chỉ mở khi đúng thời tiết và thu vé 20%.\n"
            "• 🔮 **Linh hồn:** thám hiểm/săn rơi **mảnh linh hồn**; đủ mảnh + trả phí là **triệu hồi chắc chắn**.\n"
            "• 🧬 **Lai tạo:** ghép 2 thú cùng hạng (Thường/Hiếm/Sử Thi) ra thú mới, có thể lên hạng; hai con trùng loài dễ lên hạng hơn.")),
        ("Trang bị & đồ nâng cấp", (
            "**👑 Trang bị:** 3 ô (mũ, lưng, hào quang) thêm chỉ số giảm rủi ro, tăng gặp thú hoang, tăng rơi đồ. Mặc đủ **bộ 3 món** có thêm chỉ số bộ.\n\n"
            "**🔧 Đồ nâng cấp:**\n"
            "• 🎒 Balo — thêm vàng\n• 🧭 La Bàn — đi nhanh hơn\n• 🍀 Bùa May Mắn — giảm rủi ro\n• 🏠 Mở Rộng Chuồng — thêm 2 chỗ nuôi\n\n"
            "💡 Muốn biết món nào mạnh nhất và kiếm ở đâu: gõ **`!kiemdo`**.")),
    ]


def p_jjk():
    from jjk.cog import help_embed
    pages = pages_from_embed(help_embed(), "Chú Thuật Hồi Chiến")
    pages.append(("Mẹo phòng đấu", (
        "• Trận mở trong **phòng riêng** của những người đấu. Bấm **Bắt đầu** là bot tự thêm mọi người vào.\n"
        "• Khi có người **chat**, bảng trận tự **được đẩy xuống cuối** phòng để bạn không phải lướt tìm nút bấm.\n"
        "• Hết giờ lượt là bỏ lượt; **3 lượt liên tiếp** bị loại.\n"
        "• Muốn xem thẻ nhân vật & GIF lãnh địa: `!jjk anh <id>`.")))
    return pages


def p_chungkhoan():
    from chungkhoan.stock_game import RULES_TEXT
    pages = [("Tổng quan", (
        "Gõ **`!chungkhoan`** (`!ck`, `!stock`) để mở sảnh chờ; `!bxhck` xem cao thủ; `!chungkhoan luat` xem luật nhanh.\n"
        "Ván chạy trong **phòng riêng** nhiều vòng, đoán tin thật/giả và mật báo để kiếm lời."))]
    return pages + split_text(RULES_TEXT, "Luật chi tiết")


def p_lenh():
    return [
        ("Game nhiều người", (
            "`!cuopnganhang` (`!heist`) • `!dokhocuop` • `!nhanvatcuop`\n"
            "`!daichien` (`!ww1`) • `!quocgia` • `!nangcap`\n"
            "`!phaan` • `!jjk` (`!jjk huongdan`, `!jjk hoso`, `!jjk bxh`, `!jjk anh <id>`)\n"
            "`!chungkhoan` (`!ck`) • `!bxhck` • `!duangua`\n"
            "`!huy` — huỷ ván/sảnh đang mở (gõ ngay trong phòng của ván)")),
        ("Game 1 người", (
            "`!xidach <cược>` • `!daovang <cược> [mìn]` • `!taixiu <cược> <tai|xiu>`\n"
            "`!quayhu <cược>` • `!doanso <cược>`\n"
            "Mỗi lệnh bỏ trống cược hoặc gõ `luat` sẽ hiện luật.")),
        ("Thú cưng", (
            "`!thucung` • `!santhu [#]` • `!chothu` • `!banthu <#> <giá>` • `!xem <#>` • `!chiso <#>`\n"
            "`!danhquai` • `!doihinh` • `!daupet` • `!thachdau @người`\n"
            "`!mac` • `!thao` • `!ghep` • `!nangsao <#>` • `!bosuutap` • `!toppet`\n"
            "`!nhiemvu` • `!phukien` • `!kiemdo`")),
        ("Tiện ích", (
            "`!diemdanh` • `!hoso [@người]` • `!bangxephang` • `!chuyentien @người <số>`\n"
            "`!cuahang` • `!check` • `!trochoi` • `!tonghoplenh` (kèm file .txt) • `!huongdan [mục]`")),
    ]


# code: (emoji, tên, mô tả ngắn cho menu, hàm trả về trang, các tên gõ tắt cho !huongdan <mục>)
SECTIONS = {
    "batdau":     ("🚪", "Bắt đầu & Phòng riêng", "Vàng, điểm danh, cách phòng riêng hoạt động", p_batdau, ("phong", "start", "phongrieng")),
    "cuop":       ("🏦", "Cướp Ngân Hàng", "Mục tiêu, chuyên môn, độ khó, twist", p_cuop, ("cuopnganhang", "heist")),
    "daichien":   ("⚔️", "Đại Chiến Thế Giới I", "Luật Ma Sói, 9 quốc gia, công nghệ", p_daichien, ("ww1", "quocgia", "congnghe")),
    "phaan":      ("🕵️", "Phá Án", "Điều tra 5 manh mối, bỏ phiếu thủ phạm", p_phaan, ("detective",)),
    "jjk":        ("🌌", "Chú Thuật Hồi Chiến", "Đấu theo lượt, lãnh địa, boss co-op", p_jjk, ("chuthuat",)),
    "chungkhoan": ("📈", "Chứng Khoán Hư Cấu", "Tin thật/giả, mật báo, bán khống", p_chungkhoan, ("ck", "stock")),
    "nhanh":      ("🎰", "Game cược nhanh", "Xì Dách, Đào Vàng, Tài Xỉu, Quay Hũ, Đoán Số", p_nhanh, ("xidach", "daovang", "taixiu", "quayhu", "doanso", "casino")),
    "duangua":    ("🏇", "Đua Ngựa", "Sảnh cược chung, 6 ngựa mỗi cuộc", p_duangua, ("horse",)),
    "thucung":    ("🐾", "Thú Cưng & Thám Hiểm", "Trứng, săn thú, thời tiết, trang bị", p_thucung, ("pet", "tc")),
    "lenh":       ("📜", "Tất cả lệnh", "Bảng lệnh gom theo nhóm", p_lenh, ("lenh", "commands")),
}


def find_section(word):
    w = (word or "").strip().lower()
    if not w:
        return None
    for code, (_, name, _, _, alias) in SECTIONS.items():
        if w == code or w in alias or w == name.lower():
            return code
    for code in SECTIONS:
        if code.startswith(w):
            return code
    return None


def load_pages(code):
    """Dựng trang của một mục; lỗi (thiếu module...) thì báo gọn thay vì làm hỏng cẩm nang."""
    try:
        pages = SECTIONS[code][3]()
        if pages:
            return pages
    except Exception as e:
        print(f"⚠️ Guide '{code}' lỗi: {type(e).__name__}: {e}")
    return [("Chưa tải được", "Mục này đang tạm lỗi, báo Admin giúp nhé. Bạn có thể xem luật nhanh bằng `!trochoi`.")]


def index_embed():
    lines = [f"{emo} **{name}** — {desc}\n　`!huongdan {code}`" for code, (emo, name, desc, _, _) in SECTIONS.items()]
    e = discord.Embed(title="📖 CẨM NANG BOT MINIGAME", color=COLOR,
                      description="Chọn mục ở menu bên dưới (mỗi mục chia thành nhiều trang, lật bằng **◀ ▶**).\n\n" + "\n".join(lines))
    e.set_footer(text="🏠 Mục lục • Game nhiều người mở trong phòng riêng, xem mục 🚪 để biết cách")
    return e


# ==========================================
# GIAO DIỆN
# ==========================================
class SectionSelect(Select):
    def __init__(self):
        opts = [discord.SelectOption(label=name, value=code, emoji=emo, description=desc[:95]) for code, (emo, name, desc, _, _) in SECTIONS.items()]
        super().__init__(placeholder="🔻 Chọn mục muốn xem...", options=opts, row=0)

    async def callback(self, interaction):
        await self.view.open(interaction, self.values[0])


class GuideView(View):
    def __init__(self, owner_id, code=None):
        super().__init__(timeout=300)
        self.owner_id, self.code, self.pages, self.i = owner_id, None, [], 0
        self.add_item(SectionSelect())
        if code:
            self.set_section(code)
        self.sync()

    def set_section(self, code):
        self.code, self.pages, self.i = code, load_pages(code), 0

    def embed(self):
        if not self.code:
            return index_embed()
        emo, name = SECTIONS[self.code][:2]
        title, body = self.pages[self.i]
        e = discord.Embed(title=f"{emo} {name} — {title}", description=body, color=COLOR)
        e.set_footer(text=f"Trang {self.i + 1}/{len(self.pages)} • 🏠 Mục lục • !huongdan {self.code}")
        return e

    def sync(self):
        at_index = not self.code
        self.back.disabled = at_index or self.i == 0
        self.fwd.disabled = at_index or self.i >= len(self.pages) - 1
        self.home.disabled = at_index

    async def interaction_check(self, interaction):
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message("📖 Đây là cẩm nang của người khác — gõ `!huongdan` để mở bản của bạn nhé.", ephemeral=True)
            return False
        return True

    async def show(self, interaction):
        self.sync()
        await interaction.response.edit_message(embed=self.embed(), view=self)

    async def open(self, interaction, code):
        self.set_section(code)
        await self.show(interaction)

    @discord.ui.button(label="◀ Trước", style=discord.ButtonStyle.secondary, row=1)
    async def back(self, interaction, button):
        self.i = max(0, self.i - 1)
        await self.show(interaction)

    @discord.ui.button(label="🏠 Mục lục", style=discord.ButtonStyle.primary, row=1)
    async def home(self, interaction, button):
        self.code, self.pages, self.i = None, [], 0
        await self.show(interaction)

    @discord.ui.button(label="Sau ▶", style=discord.ButtonStyle.secondary, row=1)
    async def fwd(self, interaction, button):
        self.i = min(len(self.pages) - 1, self.i + 1)
        await self.show(interaction)

    async def on_timeout(self):
        for c in self.children:
            c.disabled = True
        msg = getattr(self, "message", None)
        if msg:
            try:
                await msg.edit(view=self)
            except discord.HTTPException:
                pass


class GuideCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.command(name="huongdan", aliases=["help", "luat", "camnang", "hd"])
    async def huongdan(self, ctx, *, muc: str = None):
        code = find_section(muc) if muc else None
        if muc and not code:
            names = ", ".join(f"`{c}`" for c in SECTIONS)
            return await ctx.send(f"❓ Không có mục **{muc[:30]}**. Các mục: {names}")
        view = GuideView(ctx.author.id, code)
        view.message = await ctx.send(embed=view.embed(), view=view)


async def setup(bot):
    await bot.add_cog(GuideCog(bot))
