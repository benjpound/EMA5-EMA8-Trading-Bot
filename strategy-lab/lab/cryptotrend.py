"""Crypto trend: the one strategy that passed the pre-registered edge test (tools/edge_hunt.py, edge_hunt3.py).

Rule (frozen; picked on BTC 2015-2019, never re-tuned): split the crypto money equally across the coins Alpaca can
trade. Hold a coin while its price is above where it was 28 days ago, otherwise hold cash. Check once a day after the
daily close (00:00 UTC) and trade at the next one. Costs assumed: 0.30% per trade side.

Evidence: on 22 coins it had never seen it beat holding the same coins by about 51% a year (t 3.8, bar 2.39), on 21 of
22 coins, and still at double costs. On the coins Alpaca trades, 2020-today: about +28% a year over buy-and-hold
(t 2.4). The edge is mostly sidestepping crashes: it still fell about 55% at worst, lags in booms, and has been weaker
since 2023 (t about 1). Paper only.

compute() -> dict for the dashboard: what to hold now, record per period and year, forward record since first run."""
import datetime as dt
import json
import os

import pandas as pd

from . import marketdata as md, research as R

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TRACK = os.path.join(ROOT, "state", "crypto.json")
LOOKBACK, COST = 28, 0.003
# Yahoo ticker -> Alpaca symbol, for the coins Alpaca lists for trading (stablecoins left out)
COINS = {"BTC-USD": "BTC/USD", "ETH-USD": "ETH/USD", "SOL-USD": "SOL/USD", "XRP-USD": "XRP/USD", "DOGE-USD": "DOGE/USD",
         "LTC-USD": "LTC/USD", "BCH-USD": "BCH/USD", "LINK-USD": "LINK/USD", "AVAX-USD": "AVAX/USD", "DOT-USD": "DOT/USD",
         "UNI7083-USD": "UNI/USD", "AAVE-USD": "AAVE/USD", "SHIB-USD": "SHIB/USD", "CRV-USD": "CRV/USD",
         "GRT6719-USD": "GRT/USD", "MKR-USD": "MKR/USD", "SUSHI-USD": "SUSHI/USD", "XTZ-USD": "XTZ/USD", "YFI-USD": "YFI/USD"}


def panel(offline=False, max_age_h=20):
    S = {}
    for t in COINS:
        try:
            rows = md.load_symbol(t, max_age_h=max_age_h, offline=offline)
            S[t] = pd.Series({pd.Timestamp(r[0]): r[5] for r in rows}).sort_index()
        except Exception:
            continue
    idx = pd.date_range(min(s.index[0] for s in S.values()), max(s.index[-1] for s in S.values()), freq="D")
    P = pd.DataFrame({t: s.reindex(idx).ffill(limit=3) for t, s in S.items()}, index=idx)
    tb = pd.Series({pd.Timestamp(d): v for d, v in md.load_tbill(offline=offline)}).sort_index()
    cash = tb.reindex(idx, method="ffill").fillna(0.0) / 100 / 365
    return P, cash


def signals(P, lookback=LOOKBACK):
    """1 = hold, decided on each daily close from closes up to that day only."""
    return ((P / P.shift(lookback) - 1) > 0).astype(float).where(P.shift(lookback).notna(), 0.0)


def pooled(P, cash, cost=COST, lookback=LOOKBACK):
    """Equal money per live coin; returns (strategy, buy-and-hold) daily return series."""
    sig = signals(P, lookback)
    st, bh, live = {}, {}, {}
    for t in P.columns:
        st[t], _ = R.simulate(P, cash, sig[[t]], lag=1, cost=cost)
        first = P[t].first_valid_index()
        bh[t], _ = R.simulate(P, cash, pd.DataFrame({t: [1.0]}, index=[first]), lag=0, cost=cost)
        live[t] = (P.index >= first + pd.Timedelta(days=lookback + 1)) & P[t].notna().values
    M = pd.DataFrame(live, index=P.index)
    return pd.DataFrame(st).where(M).mean(axis=1).fillna(0.0), pd.DataFrame(bh).where(M).mean(axis=1).fillna(0.0)


def _since():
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
    return None if not st else {k: round(float(st[k]), 4) for k in ("cagr", "vol", "sharpe", "mdd", "psr", "years")}


def compute(offline=False):
    P, cash = panel(offline)
    ps, pb = pooled(P, cash)
    since = _since()
    periods = {"2020-today": ("2020-01-01", "2099-01-01"), "2023-today": ("2023-01-01", "2099-01-01")}
    table = {}
    for name, (a, b) in periods.items():
        if len(ps[a:b]) < 365:
            continue  # less than a year: too short to say anything
        al = R.alpha(ps, cash, pb, a, b, ppy=365)
        table[name] = {"trend": _s(R.stats(ps, cash, a, b, ppy=365)), "hold": _s(R.stats(pb, cash, a, b, ppy=365)),
                       "alpha": round(float(al[0]), 4), "t": round(float(al[2]), 2), "beta": round(float(al[1]), 3)}
    fwd = lambda r: round(float((1 + r[since:].iloc[1:]).prod() - 1), 4) if len(r[since:]) > 1 else 0.0
    years = []
    for y in range(2020, P.index[-1].year + 1):
        years.append({"year": y, "trend": round(float((1 + ps[str(y)]).prod() - 1), 4), "hold": round(float((1 + pb[str(y)]).prod() - 1), 4)})
    sig = signals(P)
    last = P.index[-1]
    live = [t for t in P.columns if P[t].notna().iloc[-1] and P[t].shift(LOOKBACK).notna().iloc[-1]]
    coins = []
    for t in live:
        r28 = float(P[t].iloc[-1] / P[t].iloc[-1 - LOOKBACK] - 1)
        on = bool(sig[t].iloc[-1] > 0)
        coins.append({"yahoo": t, "alpaca": COINS[t], "price": float(P[t].iloc[-1]), "ret28": round(r28, 4), "hold": on,
                      "weight": round(1 / len(live), 4) if on else 0.0})
    coins.sort(key=lambda c: -c["ret28"])
    idx = P.index[P.index >= "2020-01-01"][::7]
    curve = {"dates": [str(d.date()) for d in idx]}
    for nm, r in (("trend", ps), ("hold", pb)):
        eq = (1 + r["2020-01-01":]).cumprod()
        curve[nm] = [round(float(v), 4) for v in eq.reindex(idx, method="ffill").values]
    return {"asof": str(last.date()), "since": since, "lookback": LOOKBACK, "cost": COST, "table": table, "years": years,
            "forward": {"trend": fwd(ps), "hold": fwd(pb)}, "coins": coins,
            "invested": round(sum(c["weight"] for c in coins), 4), "curve": curve}


if __name__ == "__main__":
    out = compute()
    print(json.dumps({k: out[k] for k in ("asof", "since", "table", "invested")}, indent=1))
    for c in out["coins"]:
        print(f"{c['alpaca']:10s} 28d {c['ret28'] * 100:+6.1f}%  {'HOLD ' + format(c['weight'], '.1%') if c['hold'] else 'cash'}")
