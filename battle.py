"""Engine chiến đấu thuần logic (không phụ thuộc discord) -> dễ test & cân bằng."""
import random

from . import config as C

STATUS = {
    "stun": ("💫", "Choáng"), "burn": ("🔥", "Bỏng"), "bleed": ("🩸", "Chảy máu"),
    "def_down": ("🔻", "Giảm thủ"), "weaken": ("📉", "Giảm công"), "def_up": ("🛡️", "Tăng thủ"),
    "atk_up": ("⚔️", "Tăng công"), "regen": ("🌿", "Hồi máu"),
    "simple_domain": ("⚪", "LĐ đơn giản"), "counter_domain": ("🌀", "Phản LĐ"),
}
BUFFS = ("atk_up", "def_up", "regen", "simple_domain", "counter_domain")
DOMAIN_KEY = "__domain"


def universal_moves():
    return list(C.bal("universal_moves", []))


class Fighter:
    def __init__(self, uid, name, char, team, level=1, is_ai=False, is_boss=False, hp_mult=1.0):
        self.uid, self.name, self.char, self.team = str(uid), name, char, team
        self.level, self.is_ai, self.is_boss = level, is_ai, is_boss
        m = 1 + C.bal("levels.stat_per_level", 0.02) * (level - 1)
        self.max_hp = max(1, int(char["hp"] * m * hp_mult))
        self.hp = self.max_hp
        self.max_ce = int(char.get("ce", 0))
        self.ce = self.max_ce
        self.atk, self.df, self.spd = char["atk"] * m, char["def"] * m, char["spd"]
        self.trait = char.get("trait") or {}
        self.moves = char["moves"]
        self.domain = char.get("domain")
        self.cd, self.status = {}, {}
        self.defending = False
        self.alive = True
        self.left = False
        self.afk = 0
        self.afk_out = False
        self.stun_immune = 0
        self.revived = False
        self.skip = False
        self.dealt = 0
        self.avatar = None  # bytes ảnh đại diện người chơi (lobby gán lúc vào trận)

    @property
    def no_ce(self):
        return bool(self.trait.get("no_ce")) or self.max_ce <= 0

    def e_atk(self):
        v = self.atk
        if "atk_up" in self.status:
            v *= C.bal("combat.atk_up_mult", 1.3)
        if "weaken" in self.status:
            v *= C.bal("combat.weaken_mult", 0.75)
        return v

    def e_def(self):
        v = self.df
        if "def_up" in self.status:
            v *= C.bal("combat.def_up_mult", 1.3)
        if "def_down" in self.status:
            v *= C.bal("combat.def_down_mult", 0.7)
        return v


class Match:
    def __init__(self, fighters, mode, rng=None):
        self.fighters, self.mode = fighters, mode
        self.rng = rng or random.Random()
        self.round = 0
        self.domains = []          # {"owner","team","turns","spec"}
        self.log = []
        self.events = []           # sự kiện để vẽ hiệu ứng ảnh/GIF: {"type","src","tgt","dmg","crit","fx"}
        self.cur_fx = "hit"
        self.finished = False
        self.winner = None         # team thắng (None = hoà)
        self.reason = ""

    # ---------- truy vấn ----------
    def say(self, s):
        self.log.append(s)

    def by_uid(self, uid):
        uid = str(uid)
        return next((f for f in self.fighters if f.uid == uid), None)

    def alive(self):
        return [f for f in self.fighters if f.alive]

    def enemies_of(self, f):
        return [x for x in self.fighters if x.alive and x.team != f.team]

    def allies_of(self, f):
        return [x for x in self.fighters if x.alive and x.team == f.team]

    def order(self):
        return sorted(self.alive(), key=lambda f: f.spd + self.rng.random() * 2, reverse=True)

    def check_end(self):
        if self.finished:
            return True
        teams = {f.team for f in self.alive()}
        if len(teams) <= 1:
            self.finished = True
            self.winner = next(iter(teams)) if teams else None
            return True
        return False

    # ---------- trạng thái / sát thương ----------
    def apply_status(self, src, tgt, name, turns, chance=1.0):
        if not tgt.alive or self.rng.random() > chance:
            return False
        if name == "stun":
            if tgt.stun_immune > 0 or self.rng.random() < tgt.trait.get("stun_resist", 0):
                return False
        t = turns + (1 if tgt is src else 0)
        tgt.status[name] = max(tgt.status.get(name, 0), t)
        return True

    def dispel(self, tgt):
        for s in BUFFS:
            tgt.status.pop(s, None)

    def _kill_or_revive(self, f):
        if f.hp > 0:
            return
        r = f.trait.get("revive_pct")
        if r and not f.revived:
            f.revived = True
            f.hp = max(1, int(f.max_hp * r))
            self.say(f"🔄 **{f.name}** {f.trait.get('revive_msg', 'biến đổi linh hồn, hồi sinh')} với {f.hp} HP!")
            return
        f.hp, f.alive = 0, False
        self.say(f"💀 **{f.name}** đã gục ngã!")
        self.domains = [d for d in self.domains if d["owner"] is not f]

    def raw_damage(self, f, dmg):
        f.hp -= max(0, int(dmg))
        self._kill_or_revive(f)

    def pct(self, f, pct):
        """Sát thương/hồi theo % HP tối đa, boss bị giảm để không quá mạnh."""
        v = f.max_hp * pct
        return v * C.bal("combat.boss_pct_mult", 0.25) if f.is_boss else v

    def hit(self, src, tgt, power, *, sure=False, ignore_def=0.0, crit_bonus=0.0, acc=1.0, mult=1.0):
        cb = C.bal
        if not sure:
            dodge = cb("combat.base_dodge", 0.05) + tgt.trait.get("dodge", 0) + \
                max(0, tgt.spd - src.spd) * cb("combat.dodge_per_spd", 0.004)
            dodge = min(dodge, cb("combat.max_dodge", 0.35))
            if self.rng.random() > acc * (1 - dodge):
                self.say(f"💨 **{tgt.name}** né được đòn của {src.name}!")
                self.events.append({"type": "miss", "src": src.uid, "tgt": tgt.uid, "fx": self.cur_fx})
                return 0
            if self.rng.random() < tgt.trait.get("negate_chance", 0):
                self.say(f"♾️ **{tgt.name}** vô hiệu hoá đòn đánh ({tgt.trait.get('name', 'kháng')})!")
                self.events.append({"type": "miss", "src": src.uid, "tgt": tgt.uid, "fx": self.cur_fx})
                return 0
        pierce = min(0.8, src.trait.get("def_pierce", 0) + ignore_def)
        d = tgt.e_def() * (1 - pierce)
        raw = src.e_atk() * power * (1 + self.rng.uniform(-1, 1) * cb("combat.variance", 0.1))
        dmg = raw * 100 / (100 + d * cb("combat.defense_scale", 4))
        crit = False
        if not sure and self.rng.random() < cb("combat.base_crit", 0.08) + src.trait.get("crit", 0) + crit_bonus:
            dmg *= cb("combat.crit_mult", 1.5)
            crit = True
        if tgt.defending and not sure:
            dmg *= 1 - cb("combat.defend_reduction", 0.5)
        dmg *= 1 - tgt.trait.get("dmg_reduction", 0)
        dmg = max(1, int(dmg * mult))
        src.dealt += dmg
        self.events.append({"type": "hit", "src": src.uid, "tgt": tgt.uid, "dmg": dmg, "crit": crit, "fx": self.cur_fx})
        self.say(f"{'💥 **CHÍ MẠNG!** ' if crit else '🗡️ '}**{tgt.name}** nhận **{dmg}** sát thương" +
                 (" (tất trúng)" if sure else ""))
        self.raw_damage(tgt, dmg)
        return dmg

    # ---------- đầu/cuối lượt ----------
    def new_round(self):
        self.round += 1
        from .domain import tick_all
        tick_all(self)

    def begin_turn(self, f):
        cb = C.bal
        f.skip = False
        f.defending = False
        for k in list(f.cd):
            f.cd[k] -= 1
            if f.cd[k] <= 0:
                del f.cd[k]
        for st, key in (("burn", "burn_pct"), ("bleed", "bleed_pct")):
            if f.alive and st in f.status:
                dmg = max(cb("combat.bleed_min", 3), int(self.pct(f, cb(f"combat.{key}", 0.05))))
                self.say(f"{STATUS[st][0]} **{f.name}** chịu {dmg} sát thương {STATUS[st][1].lower()}")
                self.raw_damage(f, dmg)
        if f.alive and "regen" in f.status:
            self.heal(f, self.pct(f, cb("combat.regen_pct", 0.05)))
        if f.alive and f.trait.get("hp_regen_pct"):
            self.heal(f, self.pct(f, f.trait["hp_regen_pct"]), quiet=True)
        if f.alive and not f.no_ce:
            f.ce = min(f.max_ce, f.ce + cb("combat.ce_regen", 8) + f.trait.get("ce_regen_bonus", 0))
        if f.alive and "stun" in f.status:
            del f.status["stun"]
            f.skip = True
            f.stun_immune = cb("combat.stun_immune_rounds", 1) + 1
            self.say(f"💫 **{f.name}** bị choáng, mất lượt!")
        self.check_end()

    def end_turn(self, f):
        for s in list(f.status):
            f.status[s] -= 1
            if f.status[s] <= 0:
                del f.status[s]
        f.stun_immune = max(0, f.stun_immune - 1)
        self.check_end()

    def heal(self, f, amt, quiet=False):
        amt = int(min(amt, f.max_hp - f.hp))
        if amt > 0:
            f.hp += amt
            if not quiet:
                self.events.append({"type": "heal", "src": f.uid, "tgt": f.uid, "dmg": amt, "fx": "heal"})
            if not quiet:
                self.say(f"💚 **{f.name}** hồi {amt} HP")

    # ---------- hành động ----------
    def moves_for(self, f):
        return f.moves + ([] if f.no_ce or f.is_boss else universal_moves())

    def find_move(self, f, mid):
        return next((m for m in self.moves_for(f) if m["id"] == mid), None)

    def can_use(self, f, mid):
        m = self.find_move(f, mid)
        if not m:
            return False, "Chiêu không tồn tại."
        if f.cd.get(m["id"], 0) > 0:
            return False, f"**{m['name']}** còn hồi chiêu {f.cd[m['id']]} lượt."
        if f.ce < m["cost"]:
            return False, f"Không đủ CE cho **{m['name']}** (cần {m['cost']}, có {int(f.ce)})."
        if m["type"] in ("single", "aoe") and not self.enemies_of(f):
            return False, "Không có mục tiêu."
        return True, ""

    def can_domain(self, f):
        d = f.domain
        if not d:
            return False, "Nhân vật này không có lãnh địa."
        if f.cd.get(DOMAIN_KEY, 0) > 0:
            return False, f"Lãnh địa còn hồi chiêu {f.cd[DOMAIN_KEY]} lượt."
        if f.ce < d.get("cost", 0):
            return False, f"Không đủ CE mở lãnh địa (cần {d.get('cost', 0)}, có {int(f.ce)})."
        if not self.enemies_of(f):
            return False, "Không có kẻ địch."
        return True, ""

    def validate(self, f, a):
        t = a.get("type")
        if t == "move":
            return self.can_use(f, a.get("move"))
        if t == "domain":
            return self.can_domain(f)
        if t == "recover" and f.no_ce is False and f.ce >= f.max_ce:
            return False, "CE đã đầy."
        if t == "basic" and not self.enemies_of(f):
            return False, "Không có mục tiêu."
        return (True, "") if t in ("basic", "defend", "recover", "pass", "move", "domain") else (False, "Hành động lạ.")

    def pick(self, f, tid, want):
        pool = self.enemies_of(f) if want == "enemy" else self.allies_of(f)
        t = next((x for x in pool if x.uid == str(tid)), None)
        if t:
            return t
        if want == "enemy":
            return min(pool, key=lambda x: x.hp / x.max_hp) if pool else None
        return f

    def _effects(self, src, tgt, effects):
        for e in effects:
            ch = e.get("chance", 1.0) + (src.trait.get("burn_bonus", 0) if e["status"] == "burn" else 0)
            if self.apply_status(src, tgt, e["status"], e.get("turns", 2), ch):
                ic, nm = STATUS.get(e["status"], ("✨", e["status"]))
                self.say(f"{ic} **{tgt.name}** dính hiệu ứng **{nm}**")

    def execute(self, f, a):
        """Thực thi hành động (trừ 'domain' do UI điều phối). Trả về None."""
        t = a.get("type")
        cb = C.bal
        self.cur_fx = "hit"
        if t == "basic":
            tgt = self.pick(f, a.get("target"), "enemy")
            self.say(f"👊 **{f.name}** đánh thường **{tgt.name}**")
            self.hit(f, tgt, cb("combat.basic_power", 1.0))
            if not f.no_ce:
                f.ce = min(f.max_ce, f.ce + cb("combat.basic_ce_gain", 4))
        elif t == "defend":
            f.defending = True
            if not f.no_ce:
                f.ce = min(f.max_ce, f.ce + cb("combat.defend_ce_gain", 6))
            self.say(f"🛡️ **{f.name}** phòng thủ (giảm 50% sát thương lượt tới)")
        elif t == "recover":
            if f.no_ce:
                self.say(f"🧘 **{f.name}** điều hoà hơi thở")
                self.heal(f, f.max_hp * cb("combat.no_ce_recover_hp_pct", 0.06))
            else:
                f.ce = min(f.max_ce, f.ce + cb("combat.recover_ce", 28))
                self.say(f"🔷 **{f.name}** tập trung hồi chú lực (+{cb('combat.recover_ce', 28)} CE)")
        elif t == "move":
            self._move(f, self.find_move(f, a["move"]), a.get("target"))
        elif t == "pass":
            self.say(f"⏱️ **{f.name}** bỏ lượt")
        self.check_end()

    def _move(self, f, m, tid):
        f.ce -= m["cost"]
        if m["cd"] > 0:
            f.cd[m["id"]] = m["cd"] + 1
        self.say(f"{m['emoji']} **{f.name}** dùng **{m['name']}**!")
        if m.get("self_damage_pct"):
            self.say(f"🗣️ **{f.name}** chịu phản phệ")
            self.raw_damage(f, max(1, f.max_hp * m["self_damage_pct"]))
            if not f.alive:
                return
        typ = m["type"]
        self.cur_fx = m.get("fx") or {"single": "slash", "aoe": "blast", "heal": "heal"}.get(typ, "hit")
        if typ in ("single", "aoe"):
            targets = [self.pick(f, tid, "enemy")] if typ == "single" else self.enemies_of(f)
            for t in targets:
                if not t or not t.alive:
                    continue
                if m.get("dispel"):
                    self.dispel(t)
                    self.say(f"🔱 Buff của **{t.name}** bị xoá")
                d = self.hit(f, t, m["power"], ignore_def=m.get("ignore_def", 0), crit_bonus=m.get("crit_bonus", 0),
                             acc=m.get("acc", 1.0))
                if d > 0 and t.alive:
                    self._effects(f, t, m["effects"])
        elif typ == "heal":
            t = self.pick(f, tid, "ally")
            self.heal(t, self.pct(t, m.get("heal_pct", 0.2)) if not t.is_boss else t.max_hp * m.get("heal_pct", 0.2) * C.bal("combat.boss_pct_mult", 0.25))
        elif typ == "buff_team":
            for a in self.allies_of(f):
                for b in m.get("buff", []):
                    self.apply_status(f, a, b["status"], b.get("turns", 2))
            self.say("✨ Cả đội được cường hoá!")
        elif typ == "self":
            if m.get("heal_pct"):
                self.heal(f, self.pct(f, m["heal_pct"]))
            for b in m.get("buff", []):
                self.apply_status(f, f, b["status"], b.get("turns", 2))
                self.say(f"{STATUS.get(b['status'], ('✨',''))[0]} **{f.name}** nhận **{STATUS.get(b['status'], ('', b['status']))[1]}**")

    # ---------- AI ----------
    def ai_action(self, f):
        rng = self.rng
        enemies = self.enemies_of(f)
        if not enemies:
            return {"type": "defend"}
        tgt = min(enemies, key=lambda e: e.hp / e.max_hp) if rng.random() < 0.65 else rng.choice(enemies)
        ok, _ = self.can_domain(f)
        if ok and rng.random() < (0.85 if f.is_boss else 0.6):
            return {"type": "domain"}
        hp = f.hp / f.max_hp
        usable = [m for m in self.moves_for(f) if self.can_use(f, m["id"])[0]]
        # phòng chống lãnh địa địch
        if any(d["team"] != f.team for d in self.domains):
            for m in usable:
                if m["id"] in ("simple_domain", "counter_domain") and rng.random() < 0.5 and not any(s in f.status for s in ("simple_domain", "counter_domain")):
                    return {"type": "move", "move": m["id"]}
        usable = [m for m in usable if m["id"] not in ("simple_domain", "counter_domain")]
        heals = [m for m in usable if m["type"] == "heal" or (m["type"] == "self" and m.get("heal_pct"))]
        allies = self.allies_of(f)
        if heals and (hp < 0.45 or any(a.hp / a.max_hp < 0.4 for a in allies)):
            m = heals[0]
            weak = min(allies, key=lambda a: a.hp / a.max_hp)
            return {"type": "move", "move": m["id"], "target": weak.uid}
        if hp < 0.25 and rng.random() < 0.3:
            return {"type": "defend"}
        buffs = [m for m in usable if m["type"] in ("buff_team", "self") and not m.get("heal_pct")
                 and not any(b["status"] in f.status for b in m.get("buff", []))]
        if buffs and rng.random() < 0.4:
            return {"type": "move", "move": rng.choice(buffs)["id"]}
        atk = [m for m in usable if m["type"] in ("single", "aoe")]
        if len(enemies) >= 2:
            aoe = [m for m in atk if m["type"] == "aoe"]
            if aoe and rng.random() < 0.6:
                atk = aoe
        if atk:
            def score(m):
                v = m["power"] * (len(enemies) if m["type"] == "aoe" else 1)
                for e in m.get("effects", []):
                    if e["status"] == "stun" and (tgt.stun_immune or "stun" in tgt.status):
                        continue
                    v += e.get("chance", 1) * 0.5
                return v
            atk.sort(key=score, reverse=True)
            m = atk[0] if rng.random() < 0.7 else rng.choice(atk)
            return {"type": "move", "move": m["id"], "target": tgt.uid}
        if not f.no_ce and f.ce < f.max_ce * 0.25 and rng.random() < 0.5:
            return {"type": "recover"}
        return {"type": "basic", "target": tgt.uid}

    def leave(self, f, reason="left"):
        if not f.alive:
            return
        f.alive, f.hp = False, 0
        if reason == "left":
            f.left = True
            self.say(f"🚪 **{f.name}** đã rời trận (tính là thua)")
        else:
            f.afk_out = True
            self.say(f"💤 **{f.name}** bị loại vì bỏ {C.bal('turn.max_afk', 3)} lượt liên tiếp")
        self.domains = [d for d in self.domains if d["owner"] is not f]
        self.check_end()
