"""Lãnh địa & xung đột lãnh địa (logic thuần)."""
from . import config as C
from .battle import DOMAIN_KEY, STATUS


def active_domain(match, f):
    return next((d for d in match.domains if d["owner"] is f), None)


def declare(match, f):
    """Trả tiền CE + đặt hồi chiêu. Trả về danh sách lãnh địa địch đang tồn tại (cần xung đột) hoặc []."""
    spec = f.domain
    f.ce -= spec.get("cost", 0)
    f.cd[DOMAIN_KEY] = spec["cd"] + 1
    match.say(f"{spec.get('emoji', '🌌')} **{f.name}** triển khai lãnh địa **{spec['name']}**!")
    return [d for d in match.domains if d["owner"].alive and d["team"] != f.team]


def activate(match, f):
    d = {"owner": f, "team": f.team, "turns": f.domain.get("duration", C.bal("domain.duration", 3)), "spec": f.domain}
    match.domains.append(d)
    _tick(match, d)


def _tick(match, d):
    o, spec = d["owner"], d["spec"]
    match.cur_fx = "domain"
    for t in match.enemies_of(o):
        if "counter_domain" in t.status:
            loss = C.bal("domain.counter_tick_ce_loss", 15)
            o.ce = max(0, o.ce - loss)
            match.say(f"🌀 **{t.name}** phản lãnh địa! **{o.name}** mất {loss} CE")
            match.raw_damage(o, max(1, match.pct(o, C.bal("domain.counter_tick_dmg_pct", 0.05))))
            continue
        immune = "simple_domain" in t.status or t.trait.get("domain_immune")
        mult = (0.5 if "simple_domain" in t.status else 1.0) * t.trait.get("domain_dmg_mult", 1.0)
        match.hit(o, t, spec.get("dmg", 1.0), sure=True, mult=mult)
        if t.alive:
            if immune:
                match.say(f"⚪ **{t.name}** miễn nhiễm hiệu ứng tất trúng")
            else:
                match._effects(o, t, spec.get("effects", []))
        if match.check_end():
            return
    se = spec.get("self_effects")
    if o.alive and se and match.rng.random() < spec.get("self_chance", 1.0):  # tự buff cho chủ lãnh địa (vd Hakari trúng Jackpot)
        for e in se:
            match.apply_status(o, o, e["status"], e.get("turns", 2))
        match.say(spec.get("self_msg", "✨ **{name}** được cường hoá!").format(name=o.name))
    d["turns"] -= 1
    if d["turns"] <= 0 and d in match.domains:
        match.domains.remove(d)
        match.say(f"🌌 Lãnh địa **{spec['name']}** của {o.name} tan biến")


def tick_all(match):
    for d in list(match.domains):
        if d not in match.domains:
            continue
        if not d["owner"].alive:
            match.domains.remove(d)
            continue
        _tick(match, d)
        if match.finished:
            return


def contestants(match, opener, opposing):
    return [opener] + [d["owner"] for d in opposing]


def helpers(match, contestant_list):
    """Đồng đội (không phải người tranh lãnh địa) có thể góp CE: {uid: contestant_chủ_đội}."""
    need = C.bal("domain.support_ce", 20)
    ids = {c.uid for c in contestant_list}
    out = {}
    for c in contestant_list:
        for a in match.allies_of(c):
            if a.uid not in ids and a.ce >= need and not a.no_ce:
                out[a.uid] = c
    return out


def resolve(match, opener, opposing, inputs):
    """inputs: {uid: {"stance": key, "mash": n, "support": [helper_uid,...]}}. Trả về list (fighter, strength, stance)."""
    cb = C.bal
    cs = contestants(match, opener, opposing)
    hp_map = helpers(match, cs)
    stances = cb("domain.stances", {})
    support_ce = cb("domain.support_ce", 20)
    results = []
    match.say("⚡ **XUNG ĐỘT LÃNH ĐỊA!**")
    for c in cs:
        inp = inputs.get(c.uid, {})
        sk = inp.get("stance", "normal")
        st = stances.get(sk) or stances.get("normal", {"power_mult": 1, "ce_cost_pct": 0, "loss_damage_mult": 1, "loss_ce_mult": 1})
        c.ce = max(0, c.ce - int(st["ce_cost_pct"] * c.max_ce))
        spec = c.domain
        base = (c.ce * cb("domain.clash_ce_weight", 0.35) + spec.get("power", 50)) * st["power_mult"]
        mash = min(inp.get("mash", 0), cb("domain.mash_cap", 20)) * cb("domain.mash_bonus", 1.2)
        sup = 0
        for hid in inp.get("support", []):
            h = match.by_uid(hid)
            if h and h.alive and hp_map.get(hid) is c and h.ce >= support_ce:
                h.ce -= support_ce
                sup += support_ce * cb("domain.support_ratio", 0.5)
        total = base + match.rng.uniform(0, cb("domain.clash_random", 8)) + mash + sup
        results.append((c, total, sk))
        match.say(f"{st.get('emoji', '')} {c.name}: **{total:.0f}** sức mạnh ({st['name']})")
    winner = max(results, key=lambda r: r[1])[0]
    match.say(f"🏆 **{winner.name}** thắng xung đột và giữ lãnh địa!")
    for c, _, sk in results:
        if c is winner:
            continue
        st = stances.get(sk) or stances["normal"]
        match.domains = [d for d in match.domains if d["owner"] is not c]
        dmg = max(1, match.pct(c, cb("domain.loss_damage_pct", 0.12)) * st["loss_damage_mult"])
        loss = int(c.ce * cb("domain.loss_ce_pct", 0.35) * st["loss_ce_mult"])
        c.ce = max(0, c.ce - loss)
        match.say(f"💢 Lãnh địa của **{c.name}** bị phá! Mất {int(dmg)} HP và {loss} CE")
        match.raw_damage(c, dmg)
        if st.get("counter_dmg_pct") and winner.alive:
            match.say(f"🌀 {c.name} phản đòn lên {winner.name}")
            match.raw_damage(winner, max(1, match.pct(winner, st["counter_dmg_pct"])))
    if winner is opener and winner.alive:
        activate(match, opener)
    match.check_end()
    return results


def ai_inputs(match, contestant_list, rng):
    out = {}
    for c in contestant_list:
        if c.is_ai:
            out[c.uid] = {"stance": rng.choice(["normal", "boost", "boost", "counter", "simple"]), "mash": rng.randint(5, 14)}
    return out
