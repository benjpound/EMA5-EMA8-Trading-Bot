"""Round 6: does the crypto trend rule work on other crash-prone assets? Pre-registered.

This protocol was written and committed before any of its numbers were run (see git history).

Why: the crypto edge comes from stepping aside before crashes. Han, Yang and Zhou (2013, JFQA) found moving-average
timing pays most on the most volatile assets. So test the same idea, untuned, on other volatile assets Alpaca trades.

Universes (fixed now, before looking at any result):
  U1 volatile sector, theme and country ETFs: XBI SMH KRE XME GDX GDXJ TAN URA LIT EWZ TUR XOP OIH ITB IBB FXI ARKK KWEB
  U2 3x leveraged ETFs: TQQQ UPRO SOXL TNA FAS ERX LABU NUGT TECL CURE DRN YINN EDC UDOW FNGU
Rules:
  T1 the frozen crypto rule on U1: hold while the price is above where it was 28 days ago, else T-bills.
  T2 the frozen crypto rule on U2.
  T3 Han-Yang-Zhou: hold while the price is above its 10-day average, else T-bills, on U1 and U2 together.
Execution as in every earlier round: decide on the close, trade at the next close, 0.05% per side, idle cash earns
T-bills, equal money per asset. An asset joins once its signal exists. Delisted funds are missing (survivors only);
that hurts trend rules, whose job is to dodge the crashes that close funds.

Test period 2013-01-01 to today. Pass, for each rule: alpha over holding the same assets (equal money; Newey-West 5 lags)
with t >= 2.39 (Bonferroni for 3 rules, as in round 3); alpha positive on at least 2/3 of the assets; positive in
both halves (2013-2019 and 2020-today); still positive at double costs. 2006-2012 is reported where data exists.
Reported, not tested: the same rule on SPY and QQQ for contrast, and how the passing rule would mix with the crypto rule.

Run: python tools/edge_hunt6.py [--offline]   -> reports/edge_hunt6.md"""
import argparse
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lab import cryptotrend as ct, marketdata as md, research as R  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
U1 = "XBI SMH KRE XME GDX GDXJ TAN URA LIT EWZ TUR XOP OIH ITB IBB FXI ARKK KWEB".split()
U2 = "TQQQ UPRO SOXL TNA FAS ERX LABU NUGT TECL CURE DRN YINN EDC UDOW FNGU".split()
COST, BAR, TEST, MID = 0.0005, 2.39, "2013-01-01", "2020-01-01"


def panel(symbols, offline):
    S = {}
    for t in symbols:
        try:
            rows = md.load_symbol(t, offline=offline)
            S[t] = pd.Series({pd.Timestamp(r[0]): r[5] for r in rows}).sort_index()
        except Exception as e:
            print(f"  skip {t}: {e}")
    spy = pd.Series({pd.Timestamp(r[0]): r[5] for r in md.load_symbol("SPY", offline=offline)}).sort_index()
    idx = spy.index[spy.index >= min(s.index[0] for s in S.values())]
    P = pd.DataFrame({t: s[~s.index.duplicated()].reindex(idx).ffill(limit=3).where(idx >= s.index[0]) for t, s in S.items()}, index=idx)
    tb = pd.Series({pd.Timestamp(d): v for d, v in md.load_tbill(offline=offline)}).sort_index()
    cash = tb.reindex(idx, method="ffill").fillna(0.0) / 100 / 252
    return P, cash


def sig_mom(P, n=28):
    return ct.signals(P, n)


def sig_ma(P, n=10):
    ma = P.rolling(n, min_periods=n).mean()
    return (P > ma).astype(float).where(ma.notna(), 0.0)


def pooled(P, cash, sig, cost, warm):
    """Equal money per live asset, as cryptotrend.pooled: (strategy, hold, {asset: (strategy, hold)})."""
    st, bh, live = {}, {}, {}
    for t in P.columns:
        st[t], _ = R.simulate(P, cash, sig[[t]], lag=1, cost=cost)
        first = P[t].first_valid_index()
        bh[t], _ = R.simulate(P, cash, pd.DataFrame({t: [1.0]}, index=[first]), lag=0, cost=cost)
        live[t] = (P.index >= P.index[min(P.index.get_loc(first) + warm, len(P) - 1)]) & P[t].notna().values
    M = pd.DataFrame(live, index=P.index)
    S, B = pd.DataFrame(st).where(M), pd.DataFrame(bh).where(M)
    return S.mean(axis=1).fillna(0.0), B.mean(axis=1).fillna(0.0), S, B


def fmt_stats(s):
    return f"{s['cagr'] * 100:+.1f}%/yr, Sharpe {s['sharpe']:.2f}, worst drop {s['mdd'] * 100:.0f}%" if s else "–"


def evaluate(name, P, cash, sig, warm, out):
    ps, pb, S, B = pooled(P, cash, sig, COST, warm)
    ps2, pb2, _, _ = pooled(P, cash, sig, 2 * COST, warm)
    end = P.index[-1]
    al = R.alpha(ps, cash, pb, TEST, end)
    h1 = R.alpha(ps, cash, pb, TEST, pd.Timestamp(MID) - pd.Timedelta(days=1))
    h2 = R.alpha(ps, cash, pb, MID, end)
    al2 = R.alpha(ps2, cash, pb2, TEST, end)
    per = {}
    for t in P.columns:
        x, y = S[t].dropna(), B[t].dropna()
        x, y = x[x.index >= TEST], y[y.index >= TEST]
        if len(x) > 252:
            per[t] = R.alpha(x, cash.reindex(x.index), y, x.index[0], x.index[-1])[0]
    npos = sum(1 for v in per.values() if v > 0)
    ok = al[2] >= BAR and npos >= np.ceil(2 / 3 * len(per)) and h1[0] > 0 and h2[0] > 0 and al2[0] > 0
    out.append(f"\n## {name}\n")
    out.append(f"- **Test period 2013-today:** rule {fmt_stats(R.stats(ps, cash, TEST, end))}; "
               f"holding the same assets {fmt_stats(R.stats(pb, cash, TEST, end))}.")
    out.append(f"- **Alpha over holding:** {al[0] * 100:+.1f}%/yr, t {al[2]:.2f} (bar {BAR}), beta {al[1]:.2f}.")
    out.append(f"- **Halves:** 2013-2019 {h1[0] * 100:+.1f}%/yr (t {h1[2]:.2f}); 2020-today {h2[0] * 100:+.1f}%/yr (t {h2[2]:.2f}).")
    out.append(f"- **Double costs:** alpha {al2[0] * 100:+.1f}%/yr (t {al2[2]:.2f}).")
    out.append(f"- **Assets with positive alpha:** {npos}/{len(per)}: " + ", ".join(f"{t} {v * 100:+.0f}%" for t, v in sorted(per.items(), key=lambda kv: -kv[1])))
    if ps[:TEST].ne(0).any():
        try:
            d = R.alpha(ps, cash, pb, ps.ne(0).idxmax(), pd.Timestamp(TEST) - pd.Timedelta(days=1))
            out.append(f"- **Before 2013 (where data exists):** alpha {d[0] * 100:+.1f}%/yr (t {d[2]:.2f}).")
        except Exception:
            pass
    out.append(f"- **Verdict: {'PASS' if ok else 'fail'}.**")
    return ok, ps, pb, al


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true")
    a = ap.parse_args()
    out = ["# Round 6: the crypto trend rule on other crash-prone assets (pre-registered)", "",
           __doc__.split("\n\n", 1)[1].split("Run:")[0].strip()]
    P1, c1 = panel(U1, a.offline)
    P2, c2 = panel(U2, a.offline)
    P12, c12 = panel(U1 + U2, a.offline)
    res = {}
    res["T1"] = evaluate("T1: frozen 28-day rule on volatile sector, theme and country ETFs", P1, c1, sig_mom(P1), 29, out)
    res["T2"] = evaluate("T2: frozen 28-day rule on 3x leveraged ETFs", P2, c2, sig_mom(P2), 29, out)
    res["T3"] = evaluate("T3: price above its 10-day average, both universes", P12, c12, sig_ma(P12), 10, out)
    out.append("\n## For contrast (not tested): the 28-day rule on calmer markets\n")
    for sym in ("SPY", "QQQ"):
        P, c = panel([sym], a.offline)
        ps, pb, _, _ = pooled(P, c, sig_mom(P), COST, 29)
        al = R.alpha(ps, c, pb, TEST, P.index[-1])
        out.append(f"- {sym}: rule {fmt_stats(R.stats(ps, c, TEST, P.index[-1]))}; holding {fmt_stats(R.stats(pb, c, TEST, P.index[-1]))}; "
                   f"alpha {al[0] * 100:+.1f}%/yr (t {al[2]:.2f}).")
    passed = [k for k, v in res.items() if v[0]]
    if passed:
        out.append("\n## Mixed with the crypto rule (not tested; for sizing only)\n")
        Pc, cc = ct.panel(offline=a.offline)
        cs, cb_, = ct.pooled(Pc, cc)
        for k in passed:
            ps = res[k][1]
            j = pd.concat([ps, cs], axis=1, keys=["new", "crypto"]).dropna()
            j = j[j.index >= "2020-01-01"]
            j = j[(j["new"] != 0) | (j["crypto"] != 0)]
            corr = j.corr().iloc[0, 1]
            out.append(f"- {k}: correlation of daily results with the crypto rule since 2020: {corr:.2f}.")
    out.append("\n## Verdict\n")
    for k, (ok, _, _, al) in res.items():
        out.append(f"- **{k}: {'PASS' if ok else 'fail'}** (alpha {al[0] * 100:+.1f}%/yr, t {al[2]:.2f}).")
    txt = "\n".join(out) + "\n"
    with open(os.path.join(ROOT, "reports", "edge_hunt6.md"), "w") as f:
        f.write(txt)
    print(txt)


if __name__ == "__main__":
    main()
