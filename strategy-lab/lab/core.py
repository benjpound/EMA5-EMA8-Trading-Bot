"""Strategy genomes, signals, backtest and metrics. Pure Python, no dependencies.

Conventions (identical to the web demo):
- A signal at bar i is computed from closes[0..i] only, and is held over bar i+1.
- Trades fill at the close of the signal bar. Fees are charged per unit of position change.
"""
import math
from collections import deque

FAMS = ["sma", "rsi", "don", "boll", "mom", "reg"]
FNAME = {"sma": "SMA cross", "rsi": "RSI reversion", "don": "Donchian breakout",
         "boll": "Bollinger reversion", "mom": "Momentum", "reg": "Regime switch"}
SPEC = {
    "sma": {"fast": (3, 40, 1), "slow": (20, 150, 1)},
    "rsi": {"n": (4, 21, 1), "lo": (15, 40, 1), "hi": (60, 85, 1)},
    "don": {"n": (10, 100, 1)},
    "boll": {"n": (10, 60, 1), "k": (1.2, 3, 0.1)},
    "mom": {"n": (5, 80, 1), "th": (0, 6, 0.1)},
    # regime switch: stormy when the Markov storm probability rises above hi, calm again below lo.
    # Calm: hold long. Storm: sm=0 cash, sm=1 buy RSI(2) dips below `dip`, sm=2 hold only above the 200-day average.
    "reg": {"lo": (0.1, 0.5, 0.05), "hi": (0.5, 0.9, 0.05), "dip": (5, 20, 1), "sm": (0, 2, 1)},
}


def clamp(v, a, b):
    return max(a, min(b, v))


def snap(v, spec):
    lo, hi, st = spec
    v = clamp(v, lo, hi)
    return int(round(v)) if st >= 1 else round(round(v / st) * st, 2)


def fix(g, rng):
    p = g["p"]
    if g["fam"] == "sma" and p["slow"] < p["fast"] + 5:
        p["slow"] = min(150, p["fast"] + 5 + rng.randint(0, 25))
    if g["fam"] == "reg" and p["hi"] < p["lo"] + 0.1:
        p["hi"] = min(0.9, p["lo"] + 0.1)
    if g["fam"] == "rsi" and p["hi"] < p["lo"] + 25:
        p["hi"] = p["lo"] + 25 + rng.randint(0, 5)
    for k in p:
        p[k] = snap(p[k], SPEC[g["fam"]][k])
    g["sl"] = round(clamp(g["sl"], 1, 8), 1)
    g["tp"] = 0 if g["tp"] == 0 else round(clamp(g["tp"], 3, 20), 1)
    g["short"] = bool(g["short"]) and g["fam"] != "reg"  # the regime switch is long or cash only
    g["tf"] = 1 if g.get("tf") else 0  # trend filter: long only above the 200-day average, short only below it
    g["vt"] = min((0, 8, 12, 16), key=lambda x: abs(x - float(g.get("vt", 0) or 0)))  # volatility target in % a year (0 = off)
    g["nf"] = max(-1, min(1, int(g.get("nf", 0) or 0)))  # news filter: 0 off, 1 trade only when news tone is up, -1 only when down
    return g


def genome_of(g):
    return {"fam": g["fam"], "p": dict(g["p"]), "sl": g["sl"], "tp": g["tp"],
            "short": g["short"], "sym": g["sym"], "nf": g.get("nf", 0), "tf": g.get("tf", 0), "vt": g.get("vt", 0)}


def rand_genome(fam, nsym, rng):
    p = {k: snap(lo + rng.random() * (hi - lo), (lo, hi, st)) for k, (lo, hi, st) in SPEC[fam].items()}
    return fix({"fam": fam, "p": p, "sl": 1 + rng.random() * 7,
                "tp": 0 if rng.random() < 0.4 else 3 + rng.random() * 17,
                "short": rng.random() < 0.55, "sym": rng.randrange(nsym),
                "tf": 1 if rng.random() < 0.4 else 0, "vt": rng.choice([0, 0, 8, 12, 16])}, rng)


def mutate(g, k, rng):
    c = genome_of(g)
    for key in c["p"]:
        if rng.random() < 0.6:
            c["p"][key] *= 1 + (rng.random() - 0.5) * 2 * k
    if rng.random() < 0.6:
        c["sl"] *= 1 + (rng.random() - 0.5) * 2 * k
    if c["tp"] > 0 and rng.random() < 0.5:
        c["tp"] *= 1 + (rng.random() - 0.5) * 2 * k
    return fix(c, rng)


def near(a, b):
    if a["fam"] != b["fam"] or a["sym"] != b["sym"] or a["short"] != b["short"] or a.get("nf", 0) != b.get("nf", 0) or a.get("tf", 0) != b.get("tf", 0) or a.get("vt", 0) != b.get("vt", 0):
        return False
    for k in a["p"]:
        x, y = a["p"][k], b["p"][k]
        if abs(x - y) > max(0.12 * max(abs(x), abs(y)), SPEC[a["fam"]][k][2]):
            return False
    return abs(a["sl"] - b["sl"]) < 1


def label(g, symbols):
    p = g["p"]
    base = {"sma": f"SMA {p.get('fast')}/{p.get('slow')}", "rsi": f"RSI {p.get('n')} {p.get('lo')}/{p.get('hi')}",
            "don": f"Donchian {p.get('n')}", "boll": f"Bollinger {p.get('n')} {p.get('k')}σ",
            "mom": f"Momentum {p.get('n')} >{p.get('th')}%",
            "reg": f"Regime {p.get('lo')}-{p.get('hi')} storm:" + {0: "cash", 1: f"RSI2<{p.get('dip')}", 2: "trend"}.get(p.get("sm"), "?")}[g["fam"]]
    nf = g.get("nf", 0)
    return (f"{base} · {symbols[g['sym']]}" + (" · trend filter" if g.get("tf") else "") + (f" · vol {g['vt']}%" if g.get("vt") else "")
            + (" · news up" if nf == 1 else " · news down" if nf == -1 else ""))


# ---------- indicators (all O(n)) ----------
def sma_(c, n):
    o = [math.nan] * len(c)
    s = 0.0
    for i, v in enumerate(c):
        s += v
        if i >= n:
            s -= c[i - n]
        if i >= n - 1:
            o[i] = s / n
    return o


def rstd_(c, n):
    o = [math.nan] * len(c)
    s = q = 0.0
    for i, v in enumerate(c):
        s += v
        q += v * v
        if i >= n:
            s -= c[i - n]
            q -= c[i - n] ** 2
        if i >= n - 1:
            m = s / n
            o[i] = math.sqrt(max(0.0, q / n - m * m))
    return o


def rsi_(c, n):
    o = [math.nan] * len(c)
    ag = al = 0.0
    for i in range(1, len(c)):
        d = c[i] - c[i - 1]
        u, l = (d if d > 0 else 0.0), (-d if d < 0 else 0.0)
        if i <= n:
            ag += u / n
            al += l / n
            if i == n:
                o[i] = 100.0 if al == 0 else 100 - 100 / (1 + ag / al)
        else:
            ag = (ag * (n - 1) + u) / n
            al = (al * (n - 1) + l) / n
            o[i] = 100.0 if al == 0 else 100 - 100 / (1 + ag / al)
    return o


def roll_extreme(c, n, is_max):
    """For each i >= n: max or min of c[i-n .. i-1] (excludes bar i)."""
    out = [math.nan] * len(c)
    dq = deque()
    for i in range(len(c)):
        if i >= n:
            while dq and dq[0] < i - n:
                dq.popleft()
            out[i] = c[dq[0]]
        while dq and ((c[dq[-1]] <= c[i]) if is_max else (c[dq[-1]] >= c[i])):
            dq.pop()
        dq.append(i)
    return out


def signals(g, c, regime=None):
    n, p, sh = len(c), g["p"], (-1 if g["short"] else 0)
    s = [0] * n
    pos = 0
    if g["fam"] == "reg":
        if regime is None:
            return s
        m200 = sma_(c, 200) if p["sm"] == 2 else None
        r2 = rsi_(c, 2) if p["sm"] == 1 else None
        storm = 0
        for i in range(n):
            pr = regime[i] if i < len(regime) else 0.0
            if storm == 0 and pr > p["hi"]:
                storm, pos = 1, 0
            elif storm == 1 and pr < p["lo"]:
                storm = 0
            if storm == 0:
                pos = 1
            elif p["sm"] == 1:
                v = r2[i]
                if not math.isnan(v):
                    if pos == 0 and v < p["dip"]:
                        pos = 1
                    elif pos == 1 and v > 70:
                        pos = 0
            elif p["sm"] == 2:
                pos = 1 if (not math.isnan(m200[i]) and c[i] > m200[i]) else 0
            else:
                pos = 0
            s[i] = pos
        return s
    if g["fam"] == "sma":
        f, l = sma_(c, p["fast"]), sma_(c, p["slow"])
        for i in range(n):
            s[i] = 0 if math.isnan(l[i]) else (1 if f[i] > l[i] else sh)
    elif g["fam"] == "rsi":
        r = rsi_(c, p["n"])
        for i in range(n):
            v = r[i]
            if not math.isnan(v):
                if pos == 0:
                    if v < p["lo"]:
                        pos = 1
                    elif v > p["hi"]:
                        pos = sh
                elif pos == 1 and v > 50:
                    pos = 0
                elif pos == -1 and v < 50:
                    pos = 0
            s[i] = pos
    elif g["fam"] == "don":
        hi, lo = roll_extreme(c, p["n"], True), roll_extreme(c, p["n"], False)
        for i in range(p["n"], n):
            mid = (hi[i] + lo[i]) / 2
            if c[i] > hi[i]:
                pos = 1
            elif c[i] < lo[i]:
                pos = sh
            elif pos == 1 and c[i] < mid:
                pos = 0
            elif pos == -1 and c[i] > mid:
                pos = 0
            s[i] = pos
    elif g["fam"] == "boll":
        m, d = sma_(c, p["n"]), rstd_(c, p["n"])
        for i in range(n):
            if math.isnan(m[i]) or d[i] < 1e-9:
                s[i] = 0
                continue
            z = (c[i] - m[i]) / d[i]
            if pos == 0:
                if z < -p["k"]:
                    pos = 1
                elif z > p["k"]:
                    pos = sh
            elif pos == 1 and z > 0:
                pos = 0
            elif pos == -1 and z < 0:
                pos = 0
            s[i] = pos
    elif g["fam"] == "mom":
        for i in range(p["n"], n):
            r = (c[i] / c[i - p["n"]] - 1) * 100
            s[i] = 1 if r > p["th"] else (sh if r < -p["th"] else 0)
    return s


def run(g, c, start, end, fee, news=None, regime=None):
    """Backtest bars [start, end). Returns dict with rets, eqs, trades and 'next' (position for bar `end`)."""
    c = c[:end]
    sig = signals(g, c, regime)
    if g.get("tf"):
        m200 = sma_(c, 200)
        for i in range(len(sig)):
            if math.isnan(m200[i]) or (sig[i] > 0 and c[i] <= m200[i]) or (sig[i] < 0 and c[i] >= m200[i]):
                sig[i] = 0
    vt = g.get("vt", 0) / 100
    scale = None
    if vt:  # size each day so the position's expected volatility is about vt a year (never more than 1.5x), using only past returns
        scale = [1.0] * len(c)
        w, s1, s2 = 20, 0.0, 0.0
        rr = [0.0] + [c[i] / c[i - 1] - 1 for i in range(1, len(c))]
        for i in range(len(c)):
            s1 += rr[i]
            s2 += rr[i] * rr[i]
            if i >= w:
                s1 -= rr[i - w]
                s2 -= rr[i - w] * rr[i - w]
            if i >= w - 1:
                var = max(s2 / w - (s1 / w) ** 2, 0.0)
                scale[i] = min(1.5, vt / (math.sqrt(var) * math.sqrt(252))) if var > 1e-12 else 1.0
    nf = g.get("nf", 0)
    if nf and news is not None:  # news filter: flat unless the (already lagged) tone z-score agrees
        for i in range(len(sig)):
            z = news[i] if i < len(news) else None
            if z is None or z * nf <= 0:
                sig[i] = 0
    sl, tp = g["sl"] / 100, g["tp"] / 100
    pos = blocked = 0
    pp = 0.0  # previous position including the volatility scale
    entry = 0.0
    eq = trade_eq = 1.0
    rets, eqs = [], []
    tr = {"n": 0, "w": 0, "gp": 0.0, "gl": 0.0}

    def close_trade():
        nonlocal trade_eq
        tr["n"] += 1
        if trade_eq > 1:
            tr["w"] += 1
            tr["gp"] += trade_eq - 1
        else:
            tr["gl"] += 1 - trade_eq
        trade_eq = 1.0

    for i in range(max(start, 1), end):
        t = sig[i - 1]
        if blocked != 0:
            if t != blocked:
                blocked = 0
            else:
                t = 0
        if t != pos:
            if pos != 0:
                close_trade()
            if t != 0:
                entry = c[i - 1]
        ts = t * (scale[i - 1] if scale else 1.0)
        r = ts * (c[i] / c[i - 1] - 1) - fee * abs(ts - pp)
        pp = ts
        pos = t
        eq *= 1 + r
        if pos != 0:
            trade_eq *= 1 + r
        rets.append(r)
        eqs.append(eq)
        if pos != 0:
            pnl = pos * (c[i] / entry - 1)
            if pnl <= -sl or (tp > 0 and pnl >= tp):
                blocked = pos
                close_trade()
                pos = 0
    nxt = sig[end - 1] if end >= 1 else 0
    if blocked != 0:
        nxt = 0 if nxt == blocked else nxt
    if pos != 0:
        close_trade()
    nxt = nxt * scale[end - 1] if (scale and end >= 1) else nxt
    return {"rets": rets, "eqs": eqs, "tr": tr, "next": round(nxt, 3) if scale else int(nxt)}


def metrics(r):
    n = len(r["rets"])
    if not n:
        return {"n": 0, "sharpe": 0.0, "ret": 0.0, "dd": 0.0, "trades": 0, "win": 0.0, "pf": 0.0}
    m = sum(r["rets"]) / n
    v = sum((x - m) ** 2 for x in r["rets"]) / max(1, n - 1)
    sd = math.sqrt(v)
    pk, dd = 1.0, 0.0
    for e in r["eqs"]:
        pk = max(pk, e)
        dd = max(dd, 1 - e / pk)
    t = r["tr"]
    pf = t["gp"] / t["gl"] if t["gl"] > 0 else (9.99 if t["gp"] > 0 else 0.0)
    return {"n": n, "sharpe": round(m / sd * math.sqrt(252), 3) if sd > 1e-9 else 0.0,
            "ret": round(r["eqs"][-1] - 1, 4), "dd": round(dd, 4), "trades": t["n"],
            "win": round(t["w"] / t["n"], 3) if t["n"] else 0.0, "pf": round(pf, 2)}
