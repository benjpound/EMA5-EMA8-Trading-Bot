"""The core portfolio: the strategy the research says to paper trade first.

Six sleeves, chosen by a rule fixed on 1991-2012 data (keep a family if its 1991-2012 PSR was at least 95% and it still
made money at 3x costs), each given the same 1991-2012 risk. It was then tested once on 2013-today, which it never saw.
Result on those unseen years: profitable with a small worst drop, but NOT better than simply holding the S&P 500.
So it is a steadier way to own markets, not a proven edge over them. Its record from the day the lab first tracks it
onwards (state/core.json) is the only fully clean test, so that is shown separately.

compute() -> dict for the dashboard: stats per period, curves, and what the portfolio would hold today."""
import datetime as dt
import json
import os

from . import research as R

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TRACK = os.path.join(ROOT, "state", "core.json")

# (name, share of capital, target-weights builder, trading lag in days). Shares were set by 1991-2012 risk.
CORE = [
    ("Multi-asset trend", 0.25, lambda P, c: R.w_trend(P, c, R.MULTI, "blend"), 1,
     "Stocks, bonds, gold, commodities and property: hold each one only while its own trend is up, smaller in jumpy ones."),
    ("Dual momentum", 0.13, lambda P, c: R.w_gem(P, c, days=126), 1,
     "If stocks beat T-bills over 6 months, hold the stronger of US or international stocks; otherwise bonds."),
    ("Risk parity + trend", 0.17, lambda P, c: R.w_trend(P, c, ["SPY", "TLT", "GLD"], "sma10"), 1,
     "S&P, long bonds and gold, weighted so each moves the portfolio equally, each held only above its 10-month average."),
    ("Vol-managed S&P", 0.13, lambda P, c: R.w_volman(P, target=0.10, win=63), 1,
     "Hold the S&P, but less of it when its last 3 months were volatile (aim for 10% yearly swings)."),
    ("RSI(2) pullbacks", 0.21, lambda P, c: R.w_rsi2(P, entry=10), 1,
     "Buy the S&P after a sharp 2-day dip while it is above its 200-day average; sell when it closes above the 5-day average."),
    ("Sector momentum", 0.11, lambda P, c: R.w_sector_mom(P, c, top=3), 1,
     "Hold the 3 strongest US sectors of the past year; bonds instead when the S&P's own trend is down."),
]


def _since():
    """The day the lab started tracking the core (set on first run). Everything after it is a true forward test."""
    try:
        with open(TRACK) as f:
            return json.load(f)["since"]
    except Exception:
        d = dt.date.today().isoformat()
        os.makedirs(os.path.dirname(TRACK), exist_ok=True)
        with open(TRACK, "w") as f:
            json.dump({"since": d}, f)
        return d


def _s(st):
    if not st:
        return None
    return {k: round(float(st[k]), 4) for k in ("cagr", "vol", "sharpe", "mdd", "psr", "pos_years", "years")} | {"from": st["from"]}


def compute(offline=False):
    P, cash = R.load(offline=offline)
    sleeves, total, hold = [], None, {}
    for name, share, build, lag, how in CORE:
        W = build(P, cash)
        r, turn = R.simulate(P, cash, W, lag=lag)
        total = r * share if total is None else total + r * share
        last = W.iloc[-1].fillna(0.0)
        for sym, w in last.items():
            if w > 1e-4:
                hold[sym] = hold.get(sym, 0.0) + float(w) * share
        sleeves.append({"name": name, "share": share, "how": how,
                        "now": {k: round(float(v), 3) for k, v in last.items() if v > 1e-4},
                        "hold": _s(R.stats(r, cash, *R.HOLD))})
    spy, _ = R.simulate(P, cash, R.w_hold(P, {"SPY": 1.0}), lag=0)
    bal, _ = R.simulate(P, cash, R.w_hold(P, {"SPY": 0.6, "IEF": 0.4}), lag=0)
    since = _since()
    periods = {"design": R.DESIGN, "holdout": R.HOLD, "forward": (since, "2099-01-01")}
    table = {}
    for nm, r in (("core", total), ("sp500", spy), ("6040", bal)):
        table[nm] = {p: _s(R.stats(r, cash, *ab)) for p, ab in periods.items()}
        fwd = r[since:]
        table[nm]["forward_return"] = round(float((1 + fwd.iloc[1:]).prod() - 1), 4) if len(fwd) > 1 else 0.0
    a, b, t = R.alpha(total, cash, spy, *R.HOLD)
    # weekly curves from 1991, each starting at 1
    idx = P.index[(P.index >= R.DESIGN[0])][::5]
    curves = {}
    for nm, r in (("core", total), ("sp500", spy), ("6040", bal)):
        eq = (1 + r[R.DESIGN[0]:]).cumprod()
        curves[nm] = [round(float(v), 4) for v in eq.reindex(idx, method="ffill").values]
    return {"asof": str(P.index[-1].date()), "since": since, "periods": {k: list(v) for k, v in periods.items()},
            "table": table, "alpha_holdout": {"alpha": round(float(a), 4), "beta": round(float(b), 3), "t": round(float(t), 2)},
            "hold": {k: round(v, 4) for k, v in sorted(hold.items(), key=lambda kv: -kv[1])},
            "cash": round(max(0.0, 1 - sum(hold.values())), 4), "sleeves": sleeves,
            "curve": {"dates": [str(d.date()) for d in idx], **curves}}


if __name__ == "__main__":
    out = compute()
    print(json.dumps({k: out[k] for k in ("asof", "since", "hold", "cash", "alpha_holdout")}, indent=1))
    for nm, row in out["table"].items():
        print(nm, {p: (v["cagr"], v["sharpe"], v["mdd"]) if isinstance(v, dict) else v for p, v in row.items()})
