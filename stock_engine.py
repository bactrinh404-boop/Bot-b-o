"""
stock_engine.py — Lõi game Chứng Khoán (KHÔNG phụ thuộc discord) + lưu SQLite.

• Game  : toàn bộ trạng thái 1 ván (giá, tin, mật báo, người chơi, lệnh chờ...)
• Store : lưu/khôi phục ván bằng SQLite → bot restart không mất ván
Công thức giá:
    giá_mới = giá_cũ × (1 + tin_tức + sự_kiện + tác_động_giao_dịch + nhiễu), rồi bị kéo nhẹ về "giá trị thật"
    tác_động_giao_dịch = LAMBDA × (tổng_mua − tổng_bán) / thanh_khoản_của_mã
"""
import copy
import json
import math
import random
import sqlite3
import time

from .stock_data import *  # noqa: F401,F403

SIDE_VN = {"BUY": "MUA", "SELL": "BÁN", "SHORT": "BÁN KHỐNG", "COVER": "MUA LẠI"}
AI_KINDS = {
    "sheep": ("🐑", "Cừu Con", "Đu theo đám đông & tin nóng"),
    "shark": ("🦈", "Cá Mập", "Hay có tin nội bộ (nhưng không phải lúc nào cũng đúng)"),
    "bear": ("🐻", "Gấu Xám", "Ngược dòng: bán khi giá nóng, mua khi giá rơi"),
}


def clamp(x, lo, hi):
    return max(lo, min(hi, x))


def pct(x, signed=True):
    return f"{x * 100:+.1f}%" if signed else f"{x * 100:.1f}%"


class Player:
    def __init__(self, uid, name, is_ai=False, kind=""):
        self.uid = uid
        self.name = name
        self.is_ai = is_ai
        self.kind = kind
        self.cash = START_CASH
        self.longs = {}    # sym -> {"q": số cp, "c": tổng vốn đã bỏ ra (gồm phí)}
        self.shorts = {}   # sym -> {"q": số cp vay bán, "c": tổng tiền thu về khi bán khống}
        self.orders = []   # [[side, sym, qty], ...]
        self.ready = is_ai
        self.tips_got = 0
        self.rumor_round = 0
        self.bankrupt = False
        self.fees = 0
        self.last_exec = []
        self.nw_hist = [START_CASH]

    def to_dict(self):
        return {k: v for k, v in self.__dict__.items()}

    @classmethod
    def from_dict(cls, d):
        p = cls(d["uid"], d["name"], d.get("is_ai", False), d.get("kind", ""))
        p.__dict__.update(d)
        return p


class Game:
    def __init__(self, guild_id=0, lobby_channel_id=0, host_id=0):
        self.id = None
        self.guild_id = guild_id
        self.lobby_channel_id = lobby_channel_id
        self.room_id = None
        self.room_kind = "same"        # channel | thread | same
        self.host_id = host_id
        self.phase = "lobby"           # lobby | trading | done | cancelled
        self.round = 0
        self.players = {}
        self.prices = {s: d["start"] for s, d in STOCKS.items()}
        self.prev = dict(self.prices)
        self.fair = dict(self.prices)
        self.history = {s: [d["start"]] for s, d in STOCKS.items()}
        self.news = None
        self.secret = None
        self.event = None
        self.tips = {}                 # uid(str) -> {"type","text"}
        self.recap = None              # kết quả vòng vừa chốt
        self.deadline = 0.0
        self.board_msg_id = None
        self.lobby_msg_id = None
        self.idle_rounds = 0
        self.settled = False           # vòng hiện tại đã chốt giá chưa (để khôi phục sau restart)
        self.rumor_log = []
        self.log = []
        self.created = time.time()
        self.rng = random.Random()

    # ---------- (de)serialize ----------
    STATE_KEYS = ("round", "phase", "prices", "prev", "fair", "history", "news", "secret", "event", "tips",
                  "recap", "deadline", "board_msg_id", "lobby_msg_id", "idle_rounds", "rumor_log", "log", "created", "settled")

    def to_state(self):
        return {k: getattr(self, k) for k in self.STATE_KEYS}

    def load_state(self, st):
        for k in self.STATE_KEYS:
            if k in st:
                setattr(self, k, st[k])

    # ---------- tính toán tài sản ----------
    def locked(self, p):
        return sum(v["c"] for v in p.shorts.values())

    def net_worth(self, p, prices=None):
        prices = prices or self.prices
        nw = p.cash
        nw += sum(v["q"] * prices[s] for s, v in p.longs.items())
        nw -= sum(v["q"] * prices[s] for s, v in p.shorts.items())
        return max(0.0, nw)

    def stock_value(self, p, prices=None):
        prices = prices or self.prices
        return sum(v["q"] * prices[s] for s, v in p.longs.items())

    def fee_rate(self):
        return FEE * ((self.event or {}).get("fee", 1.0))

    def n_traders(self):
        return max(4, len(self.players))

    def liquidity(self, sym):
        mult = (self.event or {}).get("liq", 1.0)
        return STOCKS[sym]["liq"] * LIQ_BASE * self.n_traders() * mult

    def humans(self):
        return [p for p in self.players.values() if not p.is_ai]

    # ==========================================
    # BẮT ĐẦU VÒNG: tin tức, sự kiện, mật báo
    # ==========================================
    def start_round(self, seconds=ROUND_SECONDS):
        rng = self.rng
        self.round += 1
        self.phase = "trading"
        self.settled = False
        self.deadline = time.time() + seconds
        for p in self.players.values():
            p.ready = p.is_ai
            p.orders = []
            p.last_exec = []

        # sự kiện toàn thị trường
        self.event = None
        if self.round >= 2 and rng.random() < EVENT_CHANCE:
            self.event = copy.deepcopy(rng.choice(MARKET_EVENTS))

        # tin công khai (70% thật / 30% giả)
        last = self.news["sym"] if self.news else None
        sym = rng.choice([s for s in SYMS if s != last])
        direction = 1 if rng.random() < 0.52 else -1
        vol = STOCKS[sym]["vol"]
        mag = rng.uniform(*NEWS_MAG) * clamp((vol / 0.04) ** 0.5, 0.8, 1.35)
        self.news = {
            "sym": sym, "dir": direction, "mag": round(mag, 4),
            "real": rng.random() < NEWS_REAL_RATE,
            "text": rng.choice(NEWS[sym]["up" if direction > 0 else "down"]),
        }

        # mật báo cho 1–2 người thật
        self.secret = None
        self.tips = {}
        humans = self.humans()
        if humans:
            k = min(len(humans), rng.choice([1, 2]) if len(humans) >= 3 else 1)
            pool = list(humans)
            chosen = []
            for _ in range(k):
                weights = [1 / (1 + p.tips_got) for p in pool]
                pick = rng.choices(pool, weights=weights)[0]
                pool.remove(pick)
                chosen.append(pick)
            kinds = {p.uid: rng.choice(["verify", "secret"]) for p in chosen}
            if "secret" in kinds.values():
                ssym = rng.choice([s for s in SYMS if s != sym])
                sdir = rng.choice([1, -1])
                smag = round(rng.uniform(*SECRET_MAG), 4)
                stext = rng.choice(SECRET_UP if sdir > 0 else SECRET_DOWN).format(s=ssym)
                self.secret = {"sym": ssym, "dir": sdir, "mag": smag, "text": stext}
            for p in chosen:
                p.tips_got += 1
                if kinds[p.uid] == "verify":
                    verdict = "✅ THẬT" if self.news["real"] else "❌ GIẢ (tin đồn nhảm)"
                    txt = f"Nguồn tin nội bộ xác nhận: bản tin “{self.news['text']}” là **{verdict}**."
                else:
                    s = self.secret
                    word = "TĂNG" if s["dir"] > 0 else "GIẢM"
                    txt = (f"Mật báo chưa công bố: *{s['text']}*.\n"
                           f"Dự báo vòng này **{s['sym']} sẽ {word} khoảng {s['mag'] * 100:.0f}%**.")
                self.tips[str(p.uid)] = {"type": kinds[p.uid], "text": txt}

    # ==========================================
    # ĐẶT LỆNH
    # ==========================================
    def _pending(self, p, sym, sides):
        return sum(q for s, y, q in p.orders if y == sym and s in sides)

    def max_qty(self, p, side, sym):
        price = self.prices[sym]
        nw = self.net_worth(p)
        hl = p.longs.get(sym, {}).get("q", 0)
        hs = p.shorts.get(sym, {}).get("q", 0)
        if side == "SELL":
            return max(0, hl - self._pending(p, sym, ("SELL",)))
        if side == "COVER":
            return max(0, hs - self._pending(p, sym, ("COVER",)))
        room_val = CAP * nw - (hl + hs) * price - self._pending(p, sym, ("BUY", "SHORT")) * price
        room = int(math.floor(room_val / price)) if room_val > 0 else 0
        if side == "SHORT":
            if self.round < SHORT_FROM or hl > 0:
                return 0
            return max(0, room)
        # BUY
        if hs > 0:
            return 0
        fr = FEE * 1.0
        free = p.cash - self.locked(p)
        for s, y, q in p.orders:
            px = self.prices[y]
            if s == "SELL":
                free += q * px * (1 - fr)
            elif s == "COVER":
                free -= q * px * (1 + fr)
            elif s == "BUY":
                free -= q * px * (1 + fr)
        by_cash = int(math.floor(free / (price * (1 + self.fee_rate()) * 1.02))) if free > 0 else 0
        return max(0, min(room, by_cash))

    def why_zero(self, p, side, sym):
        hl = p.longs.get(sym, {}).get("q", 0)
        hs = p.shorts.get(sym, {}).get("q", 0)
        if side == "SELL":
            return f"Bạn không có (hoặc đã đặt bán hết) cổ phiếu {sym}."
        if side == "COVER":
            return f"Bạn không đang bán khống {sym} (hoặc đã đặt mua lại hết)."
        if side == "SHORT":
            if self.round < SHORT_FROM:
                return f"Bán khống mở khoá từ **vòng {SHORT_FROM}**."
            if hl > 0:
                return f"Bạn đang giữ {sym} — hãy bán hết trước khi bán khống."
        if side == "BUY" and hs > 0:
            return f"Bạn đang bán khống {sym} — hãy dùng **Mua lại** để đóng vị thế trước."
        return (f"Không thể thêm {sym}: chạm giới hạn **{int(CAP * 100)}% tài sản/mã** "
                f"hoặc không đủ tiền khả dụng.")

    def queue_order(self, p, side, sym, qty_text):
        """Trả về (ok, thông_báo)."""
        sym = sym.upper().strip()
        if sym not in STOCKS:
            return False, "Mã cổ phiếu không hợp lệ."
        if side in ("SHORT", "COVER") and self.round < SHORT_FROM:
            return False, f"Bán khống mở khoá từ **vòng {SHORT_FROM}**."
        mx = self.max_qty(p, side, sym)
        t = str(qty_text).strip().lower().replace(",", "").replace(".", "")
        try:
            if t in ("max", "all", "het", "tatca", "tất cả", "hết"):
                q = mx
            elif t.endswith("%"):
                q = int(mx * clamp(int(t[:-1]) / 100, 0, 1))
            else:
                q = int(t)
        except ValueError:
            return False, "Số lượng không hợp lệ. Nhập số nguyên, `50%` hoặc `max`."
        if q <= 0:
            return False, self.why_zero(p, side, sym) if mx <= 0 else "Số lượng phải lớn hơn 0."
        note = ""
        if q > mx:
            q = mx
            note = f"\n⚠️ Đã tự giảm xuống **{mx}** (giới hạn tiền/40% tài sản/số đang giữ)."
        for o in p.orders:
            if o[0] == side and o[1] == sym:
                o[2] += q
                break
        else:
            p.orders.append([side, sym, q])
        est = q * self.prices[sym]
        return True, (f"✅ Đã ghi lệnh **{SIDE_VN[side]} {q} {sym}** (≈ {est:,.0f} xu theo giá hiện tại).\n"
                      f"Lệnh khớp lúc **chốt giá**, giá khớp có thể lệch do trượt giá.{note}")

    # ==========================================
    # KHỚP LỆNH
    # ==========================================
    def _execute(self, p, orders, price_map, nw_est):
        """Khớp danh sách lệnh của 1 người ở bảng giá `price_map`. Trả về [(side,sym,q,giá)]."""
        fr = self.fee_rate()
        done = []
        order_rank = {"SELL": 0, "COVER": 0, "BUY": 1, "SHORT": 1}
        for side, sym, qty in sorted(orders, key=lambda o: order_rank[o[0]]):
            px = price_map[sym]
            hl = p.longs.get(sym, {}).get("q", 0)
            hs = p.shorts.get(sym, {}).get("q", 0)
            q = 0
            if side == "SELL":
                q = min(qty, hl)
                if q > 0:
                    pos = p.longs[sym]
                    gross = q * px
                    fee = gross * fr
                    p.cash += gross - fee
                    p.fees += fee
                    pos["c"] *= (hl - q) / hl
                    pos["q"] = hl - q
                    if pos["q"] <= 0:
                        del p.longs[sym]
            elif side == "COVER":
                q = min(qty, hs)
                afford = int(math.floor(p.cash / (px * (1 + fr)))) if p.cash > 0 else 0
                q = min(q, afford)
                if q > 0:
                    pos = p.shorts[sym]
                    pay = q * px
                    fee = pay * fr
                    p.cash -= pay + fee
                    p.fees += fee
                    pos["c"] *= (hs - q) / hs
                    pos["q"] = hs - q
                    if pos["q"] <= 0:
                        del p.shorts[sym]
            elif side == "BUY":
                if hs > 0:
                    continue
                free = p.cash - self.locked(p)
                by_cash = int(math.floor(free / (px * (1 + fr)))) if free > 0 else 0
                room = int(math.floor((CAP * nw_est - hl * px) / px))
                q = max(0, min(qty, by_cash, room))
                if q > 0:
                    cost = q * px
                    fee = cost * fr
                    p.cash -= cost + fee
                    p.fees += fee
                    pos = p.longs.setdefault(sym, {"q": 0, "c": 0.0})
                    pos["q"] += q
                    pos["c"] += cost + fee
            elif side == "SHORT":
                if hl > 0 or self.round < SHORT_FROM:
                    continue
                room = int(math.floor((CAP * nw_est - hs * px) / px))
                q = max(0, min(qty, room))
                if q > 0:
                    proceeds = q * px
                    fee = proceeds * fr
                    p.cash += proceeds - fee
                    p.fees += fee
                    pos = p.shorts.setdefault(sym, {"q": 0, "c": 0.0})
                    pos["q"] += q
                    pos["c"] += proceeds
            if q > 0:
                done.append((side, sym, q, px))
        return done

    def settle(self):
        """Chốt giá vòng hiện tại. Trả về report (dict JSON-được) và cập nhật toàn bộ trạng thái."""
        rng = self.rng
        P0 = dict(self.prices)
        nw0 = {uid: self.net_worth(p, P0) for uid, p in self.players.items()}

        for p in self.players.values():
            if p.is_ai:
                self.ai_decide(p)

        # 1) khớp thử ở giá đầu vòng để biết dòng tiền ròng của từng mã
        flow = {s: 0.0 for s in SYMS}
        for uid, p in self.players.items():
            ex = self._execute(copy.deepcopy(p), p.orders, P0, nw0[uid])
            for side, sym, q, _ in ex:
                flow[sym] += (1 if side in ("BUY", "COVER") else -1) * q * P0[sym]
        impact = {s: clamp(LAMBDA * flow[s] / self.liquidity(s), -IMPACT_CAP, IMPACT_CAP) for s in SYMS}
        fill = {s: round(P0[s] * (1 + 0.5 * impact[s]), 4) for s in SYMS}  # trượt giá: khớp ở giữa đường

        # 2) khớp thật
        for uid, p in self.players.items():
            ex = self._execute(p, p.orders, fill, nw0[uid])
            p.last_exec = [f"{SIDE_VN[sd]} {q} {sy} @ {px:,.2f}" for sd, sy, q, px in ex]
            p.orders = []

        # 3) giá mới
        fund = {s: 0.0 for s in SYMS}
        news_hit = None
        if self.news and self.news["real"]:
            news_hit = self.news["dir"] * self.news["mag"]
            fund[self.news["sym"]] += news_hit
        secret_hit = None
        if self.secret:
            secret_hit = self.secret["dir"] * self.secret["mag"]
            fund[self.secret["sym"]] += secret_hit
        for s in SYMS:
            fund[s] += event_effect(self.event, STOCKS[s]["sector"])

        newp = {}
        for s in SYMS:
            vol = STOCKS[s]["vol"] * (self.event or {}).get("vol", 1.0)
            noise = clamp(rng.gauss(0, vol), -2.5 * vol, 2.5 * vol)
            fair_new = self.fair[s] * (1 + fund[s]) * (1 + rng.gauss(0, 0.004))
            p1 = P0[s] * (1 + fund[s] + impact[s] + noise)
            p1 += REVERT * (fair_new - p1)
            p1 = clamp(p1, P0[s] * (1 - MAX_MOVE), P0[s] * (1 + MAX_MOVE))
            newp[s] = round(max(1.0, p1), 2)
            self.fair[s] = fair_new

        # 4) cổ tức & phí vay cổ phiếu
        divs = {s: round(newp[s] * STOCKS[s]["div"], 3) for s in SYMS if STOCKS[s]["div"] > 0}
        bankrupt = []
        for p in self.players.values():
            for s, v in p.longs.items():
                p.cash += v["q"] * divs.get(s, 0)
            for s, v in p.shorts.items():
                p.cash -= v["q"] * divs.get(s, 0)
                p.cash -= v["q"] * newp[s] * BORROW_FEE
            if self.net_worth(p, newp) <= 0 and (p.longs or p.shorts or p.cash <= 0):
                p.cash, p.longs, p.shorts = 0, {}, {}
                if not p.bankrupt:
                    bankrupt.append(p.name)
                p.bankrupt = True

        old_rank = {uid: i for i, (uid, _) in enumerate(self.standings(P0))}
        self.prev = P0
        self.prices = newp
        for s in SYMS:
            self.history[s].append(newp[s])
        for p in self.players.values():
            p.nw_hist.append(round(self.net_worth(p, newp)))
        st = self.standings()
        news_snapshot = dict(self.news) if self.news else None
        self.recap = {
            "round": self.round, "old": P0, "new": newp,
            "flow": {s: round(flow[s]) for s in SYMS}, "impact": impact,
            "news": news_snapshot, "news_hit": news_hit,
            "secret": dict(self.secret) if self.secret else None,
            "event": {k: self.event[k] for k in ("name", "desc")} if self.event else None,
            "divs": divs, "bankrupt": bankrupt,
            "standings": [[uid, round(nw)] for uid, nw in st],
            "rank_move": {str(uid): old_rank.get(uid, i) - i for i, (uid, _) in enumerate(st)},
        }
        self.log.append(self._log_line())
        self.settled = True
        return self.recap

    def _log_line(self):
        r = self.recap
        ch = " | ".join(f"{s} {pct(r['new'][s] / r['old'][s] - 1)}" for s in SYMS)
        news = r["news"]
        n = ""
        if news:
            n = f"Tin: {news['text']} -> {'THẬT' if news['real'] else 'GIẢ'}; "
        return f"=== VÒNG {r['round']} === {n}{ch}"

    def standings(self, prices=None):
        prices = prices or self.prices
        return sorted(((uid, self.net_worth(p, prices)) for uid, p in self.players.items()),
                      key=lambda x: x[1], reverse=True)

    # ==========================================
    # BOT AI
    # ==========================================
    def ai_decide(self, p):
        rng = self.rng
        nw = self.net_worth(p)
        px = self.prices

        def q_of(frac, sym):
            return int(nw * frac / px[sym])

        def buy(sym, frac):
            q = q_of(frac, sym)
            if q > 0:
                self.queue_order(p, "BUY", sym, str(q))

        def short(sym, frac):
            q = q_of(frac, sym)
            if q > 0 and self.round >= SHORT_FROM:
                self.queue_order(p, "SHORT", sym, str(q))

        def sell_all(sym):
            if p.longs.get(sym, {}).get("q", 0) > 0:
                self.queue_order(p, "SELL", sym, "max")

        def cover_all(sym):
            if p.shorts.get(sym, {}).get("q", 0) > 0:
                self.queue_order(p, "COVER", sym, "max")

        news = self.news
        chg = {s: self.prices[s] / self.prev[s] - 1 for s in SYMS}
        if p.kind == "shark":
            if rng.random() < SHARK_KNOWS:
                if news:
                    s = news["sym"]
                    if news["real"] and news["dir"] > 0:
                        cover_all(s); buy(s, 0.22)
                    elif news["real"]:
                        sell_all(s); short(s, 0.15)
                    elif news["dir"] > 0:
                        sell_all(s); short(s, 0.15)
                    else:
                        cover_all(s); buy(s, 0.12)
                if self.secret:
                    s = self.secret["sym"]
                    if self.secret["dir"] > 0:
                        cover_all(s); buy(s, 0.18)
                    else:
                        sell_all(s); short(s, 0.15)
            elif rng.random() < 0.5:
                buy(rng.choice(SYMS), 0.08)
        elif p.kind == "sheep":
            top = max(chg, key=chg.get)
            worst = min(chg, key=chg.get)
            if news and rng.random() < 0.65:
                if news["dir"] > 0:
                    buy(news["sym"], 0.18)
                else:
                    sell_all(news["sym"])
            elif chg[top] > 0.03:
                buy(top, 0.18)
            elif not p.orders and rng.random() < 0.4:
                buy(rng.choice(SYMS), 0.10)
            if chg[worst] < -0.05:
                sell_all(worst)
        else:  # bear
            for s, c in chg.items():
                if c > 0.08:
                    if p.longs.get(s):
                        sell_all(s)
                    else:
                        short(s, 0.12)
                elif c < -0.08:
                    cover_all(s)
                    buy(s, 0.14)
            if not p.orders and rng.random() < 0.35:
                buy(rng.choice(["PHO", "BNK", "XNG"]), 0.10)


# ==========================================
# LƯU TRỮ SQLITE
# ==========================================
class Store:
    def __init__(self, path="stock_game.db"):
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS games(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            guild_id INTEGER, lobby_channel_id INTEGER, room_id INTEGER, room_kind TEXT,
            host_id INTEGER, phase TEXT, round INTEGER, state TEXT, updated REAL);
        CREATE TABLE IF NOT EXISTS players(
            game_id INTEGER, uid INTEGER, data TEXT, PRIMARY KEY(game_id, uid));
        CREATE TABLE IF NOT EXISTS results(
            game_id INTEGER, uid INTEGER, name TEXT, is_ai INTEGER, final_nw REAL,
            rank INTEGER, reward INTEGER, ended REAL);
        """)
        self.db.commit()

    def save_game(self, g):
        state = json.dumps(g.to_state(), ensure_ascii=False)
        args = (g.guild_id, g.lobby_channel_id, g.room_id, g.room_kind, g.host_id, g.phase, g.round, state, time.time())
        if g.id is None:
            cur = self.db.execute(
                "INSERT INTO games(guild_id,lobby_channel_id,room_id,room_kind,host_id,phase,round,state,updated) "
                "VALUES(?,?,?,?,?,?,?,?,?)", args)
            g.id = cur.lastrowid
        else:
            self.db.execute(
                "UPDATE games SET guild_id=?,lobby_channel_id=?,room_id=?,room_kind=?,host_id=?,phase=?,round=?,"
                "state=?,updated=? WHERE id=?", args + (g.id,))
        self.db.commit()

    def save_player(self, g, p):
        if g.id is None:
            self.save_game(g)
        self.db.execute("INSERT OR REPLACE INTO players(game_id,uid,data) VALUES(?,?,?)",
                        (g.id, p.uid, json.dumps(p.to_dict(), ensure_ascii=False)))
        self.db.commit()

    def remove_player(self, g, uid):
        self.db.execute("DELETE FROM players WHERE game_id=? AND uid=?", (g.id, uid))
        self.db.commit()

    def save_all(self, g):
        self.save_game(g)
        for p in g.players.values():
            self.db.execute("INSERT OR REPLACE INTO players(game_id,uid,data) VALUES(?,?,?)",
                            (g.id, p.uid, json.dumps(p.to_dict(), ensure_ascii=False)))
        self.db.commit()

    def save_results(self, g, rows):
        """rows: [(uid, name, is_ai, final_nw, rank, reward)]"""
        now = time.time()
        self.db.executemany("INSERT INTO results VALUES(?,?,?,?,?,?,?,?)",
                            [(g.id, *r, now) for r in rows])
        self.db.commit()

    def load_active(self):
        out = []
        for row in self.db.execute(
                "SELECT id,guild_id,lobby_channel_id,room_id,room_kind,host_id,phase,round,state FROM games "
                "WHERE phase IN ('lobby','trading')").fetchall():
            gid, guild, lobby, room, kind, host, phase, rnd, state = row
            g = Game(guild, lobby, host)
            g.id, g.room_id, g.room_kind = gid, room, kind
            g.load_state(json.loads(state))
            g.phase, g.round = phase, rnd
            for (data,) in self.db.execute("SELECT data FROM players WHERE game_id=?", (gid,)).fetchall():
                p = Player.from_dict(json.loads(data))
                g.players[p.uid] = p
            out.append(g)
        return out

    def prune(self, keep_days=14):
        cutoff = time.time() - keep_days * 86400
        ids = [r[0] for r in self.db.execute(
            "SELECT id FROM games WHERE phase IN ('done','cancelled') AND updated<?", (cutoff,)).fetchall()]
        for i in ids:
            self.db.execute("DELETE FROM players WHERE game_id=?", (i,))
            self.db.execute("DELETE FROM games WHERE id=?", (i,))
        self.db.commit()
