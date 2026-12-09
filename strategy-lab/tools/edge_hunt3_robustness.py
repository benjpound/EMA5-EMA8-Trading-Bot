"""Robustness checks for the round-3 crypto trend result (run after the pass, so these are checks, not the test).
Universes: the 2017 top-16 coins (picked by size before the test), the new coins skipping each one's first year,
9 coins never tested, the coins Alpaca can trade, and lookbacks from 14 to 56 days.
Run:  python tools/edge_hunt3_robustness.py"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pandas as pd
from lab import marketdata as md, research as R
OLD = ["BTC-USD","ETH-USD","XRP-USD","LTC-USD","BCH-USD","ADA-USD","XLM-USD","EOS-USD","TRX-USD","DOGE-USD","LINK-USD","XMR-USD","DASH-USD","ETC-USD","NEO-USD","ZEC-USD"]
NEW = [f"{t}-USD" for t in "SOL AVAX DOT POL28321 UNI7083 AAVE NEAR ALGO ICP SHIB HBAR GRT6719 SAND AXS EGLD KSM CRV SUSHI YFI CAKE RUNE LUNC".split()]
OTHER = [f"{t}-USD" for t in "ATOM FIL VET XTZ MANA THETA MKR SNX BNB".split()]
ALPACA = [f"{t}-USD" for t in "AAVE AVAX BCH BTC CRV DOGE DOT ETH GRT6719 LINK LTC MKR SHIB SOL SUSHI UNI7083 XRP XTZ YFI".split()]
def series(t): return pd.Series({pd.Timestamp(r[0]): r[5] for r in md.load_symbol(t, offline=True)}).sort_index()
ALLC = sorted(set(OLD + NEW + OTHER))
S = {t: series(t) for t in ALLC}
idx = pd.date_range("2014-09-17", max(s.index[-1] for s in S.values()), freq="D")
P = pd.DataFrame({t: s.reindex(idx).ffill(limit=3) for t, s in S.items()}, index=idx)
tb = pd.Series({pd.Timestamp(d): v for d, v in md.load_tbill(offline=True)}).sort_index()
cash = tb.reindex(idx, method="ffill").fillna(0.0) / 100 / 365
def sleeves(L=28, cost=0.003):
    st, bh = {}, {}
    for t in ALLC:
        p = P[t]; sig = ((p / p.shift(L) - 1) > 0).astype(float).where(p.shift(L).notna(), 0.0)
        st[t], _ = R.simulate(P, cash, pd.DataFrame({t: sig}), lag=1, cost=cost)
        bh[t], _ = R.simulate(P, cash, pd.DataFrame({t: [1.0]}, index=[p.first_valid_index()]), lag=0, cost=cost)
    return pd.DataFrame(st), pd.DataFrame(bh)
ST, BH = sleeves()
def pooled(coins, start, skip_days=29, label=""):
    M = pd.DataFrame({t: (idx >= max(pd.Timestamp(start), P[t].first_valid_index() + pd.Timedelta(days=skip_days))) & P[t].notna().values for t in coins}, index=idx)
    ps, pb = ST[coins].where(M).mean(axis=1).fillna(0.0), BH[coins].where(M).mean(axis=1).fillna(0.0)
    s0 = str(M.any(axis=1).idxmax().date())
    a, b, tt = R.alpha(ps, cash, pb, s0, "2099-01-01", ppy=365)
    ss, sb = R.stats(ps, cash, s0, "2099-01-01", ppy=365), R.stats(pb, cash, s0, "2099-01-01", ppy=365)
    yrs = {}
    for y in range(max(2015, int(s0[:4])), 2027):
        if ps[str(y)].abs().sum() > 0:
            yrs[y] = (round(((1+ps[str(y)]).prod()-1)*100), round(((1+pb[str(y)]).prod()-1)*100))
    print(f"{label:52s} n={len(coins):2d} from {s0}: trend {ss['cagr']*100:+6.1f}%/yr dd {ss['mdd']*100:3.0f}% | B&H {sb['cagr']*100:+6.1f}%/yr dd {sb['mdd']*100:3.0f}% | alpha {a*100:+5.1f}% t {tt:+.2f} beta {b:.2f}")
    return yrs
pooled(OLD, "2020-01-01", label="Old top-16 (2017 listing), 2020-today")
pooled(OLD, "2018-01-01", label="Old top-16, 2018-today")
pooled(NEW, "2019-01-01", skip_days=365, label="New 22, skipping each coin's first year")
pooled(OTHER, "2019-01-01", label="9 other coins (never tested), all dates")
pooled(OTHER, "2020-01-01", label="9 other coins, 2020-today")
y = pooled(ALPACA, "2020-01-01", label="Alpaca-tradable 19, 2020-today")
pooled(ALPACA, "2023-01-01", label="Alpaca-tradable 19, 2023-today")
pooled(ALLC, "2020-01-01", label="All 47 coins, 2020-today")
print("Alpaca-19 by year (trend %, buy&hold %):", y)
for L in (14, 21, 28, 42, 56):
    ST, BH = sleeves(L)
    pooled(ALPACA, "2020-01-01", label=f"Alpaca-19 2020+, lookback {L}d (sensitivity)")
