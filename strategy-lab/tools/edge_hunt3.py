"""Edge hunt, round 3: the crypto trend rule from round 2, frozen, on coins it has never seen.

Pre-registered before these coins were downloaded:
  Rule (frozen from round 2, picked on BTC 2015-2019): hold a coin while its past 28-day return is above zero, else
  T-bills. Decided on the daily close, traded at the next close, 30 bp per side.
  Sample: coins from a fixed list whose Yahoo history starts 2019-06-01 or later and spans at least 3 years.
  Coins that later collapsed stay in.
  PASS: (a) pooled alpha of the equal-weight coin sleeves against equal-weight buy-and-hold of the same coins with
  Newey-West t >= 2.39 (Bonferroni over the 3 crypto tests so far), (b) positive alpha on at least 75% of coins,
  (c) pooled alpha still positive at 2x costs, (d) positive in both halves of the window.

Run:  python tools/edge_hunt3.py   (writes reports/edge_hunt3.md)
"""
import math
import os
import sys
from statistics import NormalDist

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lab import marketdata as md, research as R  # noqa: E402

LIST = ("SOL AVAX DOT MATIC POL28321 ATOM UNI7083 AAVE NEAR FIL ALGO ICP SHIB HBAR VET XTZ GRT6719 SAND MANA AXS FTM EGLD "
        "THETA KSM CRV COMP MKR SNX SUSHI YFI CAKE RUNE LUNA1 LUNC BNB").split()
L, CC = 28, 0.003
BAR = NormalDist().inv_cdf(1 - 0.05 / (2 * 3))


def coins():
    out = {}
    for t in LIST:
        try:
            rows = md.load_symbol(f"{t}-USD", offline=True)
        except Exception:
            continue
        s = pd.Series({pd.Timestamp(r[0]): r[5] for r in rows}).sort_index()
        if s.index[0] >= pd.Timestamp("2019-06-01") and (s.index[-1] - s.index[0]).days >= 3 * 365:
            out[t] = s
    return out


def run(cost=CC):
    cs = coins()
    idx = pd.date_range(min(s.index[0] for s in cs.values()), max(s.index[-1] for s in cs.values()), freq="D")
    P = pd.DataFrame({t: s.reindex(idx).ffill(limit=3) for t, s in cs.items()}, index=idx)
    tb = pd.Series({pd.Timestamp(d): v for d, v in md.load_tbill(offline=True)}).sort_index()
    cash = tb.reindex(idx, method="ffill").fillna(0.0) / 100 / 365
    strat, bh, live = {}, {}, {}
    for t in cs:
        p = P[t]
        sig = ((p / p.shift(L) - 1) > 0).astype(float).where(p.shift(L).notna(), 0.0)
        strat[t], _ = R.simulate(P, cash, pd.DataFrame({t: sig}), lag=1, cost=cost)
        first = p.first_valid_index()
        bh[t], _ = R.simulate(P, cash, pd.DataFrame({t: [1.0]}, index=[first]), lag=0, cost=cost)
        live[t] = (idx >= first + pd.Timedelta(days=L + 1)) & p.notna().values
    S, B, M = pd.DataFrame(strat), pd.DataFrame(bh), pd.DataFrame(live, index=idx)
    pooled_s, pooled_b = S.where(M).mean(axis=1).fillna(0.0), B.where(M).mean(axis=1).fillna(0.0)
    return cs, S, B, M, pooled_s, pooled_b, cash


def main():
    cs, S, B, M, ps, pb, cash = run()
    start = str(M.any(axis=1).idxmax().date())
    test = (start, "2099-01-01")
    a, b, t = R.alpha(ps, cash, pb, *test, ppy=365)
    per = {}
    for c in cs:
        d0 = str(M[c].idxmax().date())
        per[c] = R.alpha(S[c], cash, B[c], d0, "2099-01-01", ppy=365)
    pos = sum(1 for x in per.values() if x[0] > 0)
    _, _, _, _, ps2, pb2, _ = run(cost=2 * CC)
    a2, _, t2 = R.alpha(ps2, cash, pb2, *test, ppy=365)
    idx = ps[start:].index
    mid = str(idx[len(idx) // 2].date())
    h1 = R.alpha(ps, cash, pb, start, mid, ppy=365)
    h2 = R.alpha(ps, cash, pb, mid, "2099-01-01", ppy=365)
    s_s, s_b = R.stats(ps, cash, *test, ppy=365), R.stats(pb, cash, *test, ppy=365)
    ok = {"a": t >= BAR, "b": pos >= math.ceil(0.75 * len(per)), "c": a2 > 0, "d": h1[0] > 0 and h2[0] > 0}
    Lr = ["# Edge hunt, round 3: frozen crypto trend rule on unseen coins", "",
          f"Coins ({len(cs)}): " + ", ".join(cs), f"Window {start} to {str(idx[-1].date())}.", "",
          f"- Trend sleeves: {s_s['cagr'] * 100:+.1f}%/yr, Sharpe {s_s['sharpe']:.2f}, worst drop {s_s['mdd'] * 100:.0f}%",
          f"- Buy and hold: {s_b['cagr'] * 100:+.1f}%/yr, Sharpe {s_b['sharpe']:.2f}, worst drop {s_b['mdd'] * 100:.0f}%",
          f"- (a) pooled alpha {a * 100:+.1f}%/yr, t {t:+.2f}, beta {b:.2f} (bar {BAR:.2f}): {'PASS' if ok['a'] else 'fail'}",
          f"- (b) coins with positive alpha: {pos}/{len(per)}: {'PASS' if ok['b'] else 'fail'}",
          f"- (c) pooled alpha at 2x costs {a2 * 100:+.1f}%/yr (t {t2:+.2f}): {'PASS' if ok['c'] else 'fail'}",
          f"- (d) halves: {h1[0] * 100:+.1f}%/yr (t {h1[2]:+.1f}), {h2[0] * 100:+.1f}%/yr (t {h2[2]:+.1f}): {'PASS' if ok['d'] else 'fail'}",
          f"- **Overall: {'PASS' if all(ok.values()) else 'fail'}**", "",
          "| Coin | Alpha/yr | t |", "|---|---|---|"]
    Lr += [f"| {c} | {x[0] * 100:+.1f}% | {x[2]:+.2f} |" for c, x in sorted(per.items(), key=lambda kv: -kv[1][2])]
    return Lr, all(ok.values())


if __name__ == "__main__":
    Lr, passed = main()
    txt = "\n".join(Lr)
    print(txt)
    open(os.path.join("reports", "edge_hunt3.md"), "w").write(txt + "\n")
