"""Strategy tester behind the city's "Test a strategy" panel: one strategy through every gate the lab uses, on the
real 1999-2018 history (S&P 500, Nasdaq, WTI), plus the statistics that say whether the edge is likely to be real.

Periods: training 1999-2005, holdout 2005-2008 (never used to choose anything in the lab), and 2009-2018 "later years".
If YOU tune settings while looking at the later years, they stop being out-of-sample: the trials counter is there to
charge for that, through the Deflated Sharpe Ratio."""
import json
import math
import random

from . import core, data as datamod, edge, lab as labmod

_CACHE = {}


def _lab():
    if "lab" not in _CACHE:
        full = datamod.history()
        syms = list(full["closes"])
        S = labmod.new_state(syms, full["dates"][:2500], {})
        _CACHE["lab"] = labmod.Lab(S, full, {}, seed=7)
    return _CACHE["lab"]


def _curve(eqs, k=300):
    step = max(1, len(eqs) // k)
    return [round(e, 4) for e in eqs[::step]]


def evaluate(q):
    """q: {fam, p:{...}, sym, sl, tp, short, tf, vt, fee_bps, trials}. Returns a JSON-able dict."""
    L = _lab()
    fam = q.get("fam", "sma")
    if fam not in core.FAMS:
        raise ValueError("unknown family")
    p = {k: float((q.get("p") or {}).get(k, (a + b) / 2)) for k, (a, b, st) in core.SPEC[fam].items()}
    g = core.fix({"fam": fam, "p": p, "sl": float(q.get("sl", 8)), "tp": float(q.get("tp", 0)), "short": bool(q.get("short")),
                  "sym": max(0, min(len(L.symbols) - 1, int(q.get("sym", 0)))), "tf": int(bool(q.get("tf"))), "vt": q.get("vt", 0)},
                 random.Random(1))
    fee = float(q.get("fee_bps", 5)) / 10000
    trials = max(1, int(q.get("trials", 1)))
    n = len(L.dates)
    c = L.c[g["sym"]]
    per = {"Training 1999-2005": (L.warm, L.train_end), "Holdout 2005-2008": (L.train_end, L.hold_end), "Later years 2009-2018": (L.hold_end, n)}
    res = {"label": core.label(g, L.symbols), "genome": g, "periods": []}
    for name, (a, b) in per.items():
        m = core.metrics(L.ev(g, a, b, fee))
        bh = [c[i] / c[i - 1] - 1 for i in range(a, b)]
        eq, e = [], 1.0
        for x in bh:
            e *= 1 + x
            eq.append(e)
        mb = core.metrics({"rets": bh, "eqs": eq, "tr": {"n": 1, "w": int(e > 1), "gp": max(0, e - 1), "gl": max(0, 1 - e)}})
        yrs = (b - a) / 252
        m["cagr"] = (1 + m["ret"]) ** (1 / yrs) - 1 if m["ret"] > -1 else -1
        mb["cagr"] = (1 + mb["ret"]) ** (1 / yrs) - 1
        res["periods"].append({"name": name, "s": m, "bh": mb})
    # the lab's gates
    full = L.ev(g, L.warm, L.hold_end, fee)
    rets = full["rets"]
    k = 4
    step = len(rets) // k
    wf = sum(1 for i in range(k) if math.prod(1 + x for x in rets[i * step:(i + 1) * step if i < k - 1 else len(rets)]) > 1)
    rng = random.Random(3)
    blocks = [rets[i:i + 5] for i in range(0, len(rets), 5)]
    dds = []
    for _ in range(100):
        rng.shuffle(blocks)
        e = pk = 1.0
        d = 0.0
        for bl in blocks:
            for x in bl:
                e *= 1 + x
                pk = max(pk, e)
                d = max(d, 1 - e / pk)
        dds.append(d)
    mc = sorted(dds)[94]
    jit = sorted(core.metrics(L.ev(core.mutate(g, 0.15, rng), L.warm, L.train_end, fee))["sharpe"] for _ in range(8))
    jmed = (jit[3] + jit[4]) / 2
    hc = core.metrics(L.ev(g, L.warm, L.train_end, fee * 3))
    tr = res["periods"][0]["s"]
    ho = res["periods"][1]["s"]
    oos = L.ev(g, L.train_end, n, fee)["rets"]  # everything after training
    res["checks"] = [
        {"name": "Backtest (training)", "ok": tr["sharpe"] > 0.5 and tr["trades"] >= 15, "detail": f"Sharpe {tr['sharpe']:.2f}, {tr['trades']} trades"},
        {"name": "Out-of-sample (holdout)", "ok": ho["sharpe"] >= 0.25 and ho["ret"] > 0, "detail": f"Sharpe {ho['sharpe']:.2f}, return {ho['ret']:.1%}"},
        {"name": "Walk-forward", "ok": wf >= 3, "detail": f"profitable in {wf} of {k} windows"},
        {"name": "Monte Carlo", "ok": mc <= 0.40, "detail": f"bad-luck drawdown {mc:.0%} (95th percentile)"},
        {"name": "Neighbouring settings", "ok": jmed >= max(0.3, 0.5 * tr["sharpe"]), "detail": f"median Sharpe {jmed:.2f} when nudged ±15%"},
        {"name": "Triple costs", "ok": hc["sharpe"] > 0 and hc["ret"] > 0, "detail": f"Sharpe {hc['sharpe']:.2f} at {3 * fee * 1e4:.0f} bps"},
    ]
    p_real = edge.psr(oos)
    p_defl = edge.dsr(oos, trials)
    mtr = edge.min_track_record(oos)
    res["edge"] = {"psr": round(p_real, 3), "dsr": round(p_defl, 3), "trials": trials, "bars": len(oos),
                   "min_track_bars": mtr, "verdict": ("likely real" if p_defl >= 0.95 else "possible, not proven" if p_defl >= 0.75 else "not distinguishable from luck")}
    res["curve"] = {"s": _curve(L.ev(g, L.warm, n, fee)["eqs"]), "bh": _curve([c[i] / c[L.warm - 1] for i in range(L.warm, n)]),
                    "marks": [round((L.train_end - L.warm) / (n - L.warm), 4), round((L.hold_end - L.warm) / (n - L.warm), 4)]}
    res["symbols"] = L.symbols
    return res


if __name__ == "__main__":
    print(json.dumps(evaluate({"fam": "reg", "p": {"lo": 0.3, "hi": 0.7, "dip": 10, "sm": 1}, "sym": 0, "trials": 30}), indent=1)[:3000])
