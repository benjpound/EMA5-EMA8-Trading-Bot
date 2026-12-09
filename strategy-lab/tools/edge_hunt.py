"""Edge hunt, round 2. Pre-registered: the rules, the pass test and the candidate list below were written down
before any of these candidates was run. Each candidate's test window is run once.

PASS TEST (all four must hold, on the candidate's TEST window):
  P1  Alpha against the right buy-and-hold (the same market held all the time) with Newey-West t >= 2.0.
  P2  It survives multiple testing: |t| above the Bonferroni bar for every candidate ever tested on that window
      (5% two-sided). US window 2013-today: 11 earlier tests (round 1) + 5 here = 16, bar t >= 2.96.
      Crypto window 2020-today: 2 candidates, bar t >= 2.24.
  P3  It replicates: the same rule, unchanged, has positive alpha on at least 75% of the other markets listed.
      Where no independent market exists, alpha must be positive in both halves of the test window instead.
  P4  Alpha is still positive at 2x costs.
Costs: ETFs 5 bp per side, crypto 30 bp per side (Alpaca taker fee plus spread). Idle cash earns T-bills.
Trades happen at the next close (lag 1) unless the rule only uses a calendar known in advance (lag 0).

CANDIDATES (economic reason in brackets):
  H1 Crypto time-series momentum (Liu and Tsyvinski 2021) [slow-moving, retail-driven market]. Hold a coin only
     while its past L-day return is positive. L in {7, 14, 28, 56} picked on BTC 2015-2019. Test BTC 2020-today.
     Replicate on 15 other coins with data from 2017.
  H2 Crypto cross-sectional momentum (Liu, Tsyvinski and Wu 2022). Weekly: hold the 4 coins of a fixed 16-coin
     universe with the best past L-week return. L in {1, 2, 4} picked on 2018-2019. Test 2020-today against the
     equal-weight 16-coin market. Halves check.
  H3 Volatility term structure [hedgers overpay for VIX futures, which roll down in contango]. Hold SVXY only when
     VIX closes below VIX3M. Test 2013-today, alpha vs the S&P. Halves check.
  H4 Pension rebalancing (Harvey, Mazzoleni and Melone 2025) [balanced funds must buy what fell behind]. If stocks
     (SPY) trailed bonds (IEF) month-to-date with 5 trading days left, hold SPY over the month's last 4 days.
     Test 2013-today, halves check, and the 1991-2012 alpha must also be positive.
  H5 Pre-holiday (Ariel 1990) [positive mood and short covering before closures]. Hold SPY over the last trading
     day before each scheduled US market holiday. Test 2013-today, replicate on QQQ and IWM.
  H6 Halloween / sell in May (Bouman and Jacobsen 2002) [seasonal risk appetite]. Hold stocks November-April,
     T-bills May-October. Test SPY 2013-today, replicate on 12 country ETFs.
  H7 Leverage for the long run (Gayed and Bilello 2016) [volatility drag is smaller in calm uptrends]. Hold SSO (2x
     S&P) while the S&P is above its 200-day average, else T-bills. Test 2013-today, alpha vs the S&P.
     Replicate: QLD (2x Nasdaq) with a QQQ filter, UPRO (3x S&P), TQQQ (3x Nasdaq), each vs its own index.

Run:  python tools/edge_hunt.py   (writes reports/edge_hunt.md)
"""
import math
import os
import sys
from statistics import NormalDist

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lab import marketdata as md, research as R  # noqa: E402

US_TEST = ("2013-01-01", "2099-01-01")
US_DESIGN = ("1991-01-01", "2012-12-31")
C_DESIGN = ("2015-01-01", "2019-12-31")
C_TEST = ("2020-01-01", "2099-01-01")
N_US, N_C = 16, 2
BAR = {"us": NormalDist().inv_cdf(1 - 0.05 / (2 * N_US)), "crypto": NormalDist().inv_cdf(1 - 0.05 / (2 * N_C))}
COINS = ["BTC-USD", "ETH-USD", "XRP-USD", "LTC-USD", "BCH-USD", "ADA-USD", "XLM-USD", "EOS-USD", "TRX-USD", "DOGE-USD",
         "LINK-USD", "XMR-USD", "DASH-USD", "ETC-USD", "NEO-USD", "ZEC-USD"]
COUNTRIES = ["EFA", "EWJ", "EWG", "EWU", "EWC", "EWA", "EWL", "EWQ", "EWI", "EWP", "EWN", "EWD"]
CC, CE = 0.003, 0.0005
TRIALS = []
UNSCHEDULED = {"1994-04-27", "2001-09-11", "2001-09-12", "2001-09-13", "2001-09-14", "2004-06-11", "2007-01-02",
               "2012-10-29", "2012-10-30", "2018-12-05", "2025-01-09"}


def raw(sym):
    return pd.Series({pd.Timestamp(r[0]): r[5] for r in md.load_symbol(sym, offline=True)}).sort_index()


def us_panel():
    P, cash = R.load()
    for s in ["SSO", "QLD", "UPRO", "TQQQ", "SVXY", "^VIX", "^VIX3M"] + COUNTRIES:
        if s not in P:
            x = raw(s).reindex(P.index)
            P[s] = x.where(x.index >= x.first_valid_index()).ffill()
    return P, cash


def crypto_panel():
    idx = pd.date_range("2014-09-17", raw("BTC-USD").index[-1], freq="D")
    P = pd.DataFrame({c: raw(c).reindex(idx).ffill(limit=3) for c in COINS}, index=idx)
    tb = pd.Series({pd.Timestamp(d): v for d, v in md.load_tbill(offline=True)}).sort_index()
    cash = tb.reindex(idx, method="ffill").fillna(0.0) / 100 / 365
    return P, cash


def hold(P, sym):
    d = P[sym].first_valid_index()
    return pd.DataFrame({sym: [1.0]}, index=[d])


def judge(r, r2x, cash, bench, test, ppy, kind, reps=None, halves=False, design=None):
    s = R.stats(r, cash, *test, ppy=ppy)
    a, b, t = R.alpha(r, cash, bench, *test, ppy=ppy)
    a2, _, _ = R.alpha(r2x, cash, bench, *test, ppy=ppy)
    out = {"stats": s, "alpha": a, "beta": b, "t": t, "alpha2x": a2, "p1": t >= 2.0, "p2": t >= BAR[kind], "p4": a2 > 0}
    if reps is not None:
        pos = sum(1 for x in reps.values() if x[0] > 0)
        out["reps"], out["p3"] = reps, pos >= math.ceil(0.75 * len(reps))
    if halves:
        idx = r[test[0]:test[1]].index
        mid = idx[len(idx) // 2]
        h1 = R.alpha(r, cash, bench, str(idx[0].date()), str(mid.date()), ppy=ppy)
        h2 = R.alpha(r, cash, bench, str(mid.date()), str(idx[-1].date()), ppy=ppy)
        out["halves"] = (h1[0], h1[2], h2[0], h2[2])
        out["p3"] = out.get("p3", True) and h1[0] > 0 and h2[0] > 0
    if design is not None:
        out["design"] = design
    out["pass"] = out["p1"] and out["p2"] and out.get("p3", False) and out["p4"]
    return out


# ------------------------------------------------------------------ candidates

def h1(Pc, cc):
    def w(sym, L):
        p = Pc[sym]
        sig = ((p / p.shift(L) - 1) > 0).astype(float).where(p.shift(L).notna(), 0.0)
        return pd.DataFrame({sym: sig})
    best = None
    for L in (7, 14, 28, 56):
        r, _ = R.simulate(Pc, cc, w("BTC-USD", L), lag=1, cost=CC)
        s = R.stats(r, cc, *C_DESIGN, ppy=365)
        TRIALS.append(("H1", f"L={L}", s["sharpe"]))
        if best is None or s["sharpe"] > best[1]:
            best = (L, s["sharpe"])
    L = best[0]
    reps = {}
    for c in COINS[1:]:
        r, _ = R.simulate(Pc, cc, w(c, L), lag=1, cost=CC)
        bh, _ = R.simulate(Pc, cc, hold(Pc, c), lag=0, cost=CC)
        a, _, t = R.alpha(r, cc, bh, *C_TEST, ppy=365)
        reps[c] = (a, t)
    r, _ = R.simulate(Pc, cc, w("BTC-USD", L), lag=1, cost=CC)
    r2, _ = R.simulate(Pc, cc, w("BTC-USD", L), lag=1, cost=2 * CC)
    bh, _ = R.simulate(Pc, cc, hold(Pc, "BTC-USD"), lag=0, cost=CC)
    out = judge(r, r2, cc, bh, C_TEST, 365, "crypto", reps=reps)
    out.update(pick=f"{L}-day", bench_stats=R.stats(bh, cc, *C_TEST, ppy=365), r=r, bh=bh)
    return out


def h2(Pc, cc):
    def weights(L, top):
        rows, dates = [], Pc.index[7 * L + 1::7]
        for d in dates:
            i = Pc.index.get_loc(d)
            now, then = Pc.iloc[i], Pc.iloc[i - 7 * L]
            mom = (now / then - 1).dropna()
            if len(mom) < 8:
                rows.append({c: 0.0 for c in COINS})
                continue
            if top is None:
                pick = list(mom.index)
            else:
                pick = list(mom.sort_values(ascending=False).index[:top])
            rows.append({c: (1 / len(pick) if c in pick else 0.0) for c in COINS})
        return pd.DataFrame(rows, index=dates)
    ew, _ = R.simulate(Pc, cc, weights(1, None), lag=1, cost=0.0)
    best = None
    for L in (1, 2, 4):
        r, _ = R.simulate(Pc, cc, weights(L, 4), lag=1, cost=CC)
        a, _, t = R.alpha(r, cc, ew, "2018-01-01", C_DESIGN[1], ppy=365)
        TRIALS.append(("H2", f"L={L}w", t))
        if best is None or t > best[1]:
            best = (L, t)
    L = best[0]
    W = weights(L, 4)
    r, _ = R.simulate(Pc, cc, W, lag=1, cost=CC)
    r2, _ = R.simulate(Pc, cc, W, lag=1, cost=2 * CC)
    out = judge(r, r2, cc, ew, C_TEST, 365, "crypto", halves=True)
    out.update(pick=f"{L}-week", bench_stats=R.stats(ew, cc, *C_TEST, ppy=365), r=r, bh=ew)
    return out


def h3(P, cash, spy):
    sig = (P["^VIX"] < P["^VIX3M"]).astype(float).where(P["SVXY"].notna() & P["^VIX3M"].notna(), 0.0)
    W = pd.DataFrame({"SVXY": sig})
    r, _ = R.simulate(P, cash, W, lag=1, cost=CE)
    r2, _ = R.simulate(P, cash, W, lag=1, cost=2 * CE)
    out = judge(r, r2, cash, spy, US_TEST, 252, "us", halves=True)
    bh, _ = R.simulate(P, cash, hold(P, "SVXY"), lag=0)
    out["vs_svxy"] = R.alpha(r, cash, bh, *US_TEST)
    out.update(pick="VIX < VIX3M", bench_stats=R.stats(spy, cash, *US_TEST), r=r, bh=spy)
    return out


def h4(P, cash, spy):
    idx = P.index
    ym = pd.Series(idx.year * 12 + idx.month, index=idx)
    W = pd.Series(np.nan, index=idx)
    prev_last = None
    for m, days in ym.groupby(ym).groups.items():
        days = list(days)
        if prev_last is not None and len(days) >= 8:
            dec = days[-6]  # 5 trading days left after this close; traded at the next close, so held over the last 4
            diff = (P.at[dec, "SPY"] / P.at[prev_last, "SPY"] - 1) - (P.at[dec, "IEF"] / P.at[prev_last, "IEF"] - 1)
            if not math.isnan(diff):
                W[dec] = 1.0 if diff < 0 else 0.0
                W[days[-2]] = 0.0  # traded at the next close: the last day of the month
        prev_last = days[-1]
    W = pd.DataFrame({"SPY": W.dropna()})
    r, _ = R.simulate(P, cash, W, lag=1, cost=CE)
    r2, _ = R.simulate(P, cash, W, lag=1, cost=2 * CE)
    d = R.alpha(r, cash, spy, *US_DESIGN)
    out = judge(r, r2, cash, spy, US_TEST, 252, "us", halves=True, design=d)
    out["p3"] = out["p3"] and d[0] > 0
    out["pass"] = out["p1"] and out["p2"] and out["p3"] and out["p4"]
    out.update(pick="last 4 days when stocks trail bonds", bench_stats=R.stats(spy, cash, *US_TEST), r=r, bh=spy)
    return out


def holidays(idx):
    have = set(idx)
    missing = [d for d in pd.bdate_range(idx[0], idx[-1]) if d not in have and str(d.date()) not in UNSCHEDULED]
    return missing


def h5(P, cash, spy, sym="SPY", bench=None):
    idx = P.index
    pre = set()
    for h in holidays(idx):
        j = idx.searchsorted(h) - 1  # last trading day before the holiday
        if j >= 1:
            pre.add(j)
    w = np.zeros(len(idx))
    for j in pre:
        w[j - 1] = 1.0  # decide at the close before the pre-holiday day (calendar known), hold over the pre-holiday day
    W = pd.DataFrame({sym: w}, index=idx)
    r, _ = R.simulate(P, cash, W, lag=0, cost=CE)
    r2, _ = R.simulate(P, cash, W, lag=0, cost=2 * CE)
    return r, r2


def h6w(P, sym):
    nxt = np.append(P.index[1:].month.values, 0)
    on = np.isin(nxt, [11, 12, 1, 2, 3, 4]).astype(float)
    return pd.DataFrame({sym: on}, index=P.index)


def h7w(P, lev, base):
    sig = (P[base] > P[base].rolling(200).mean()).astype(float).where(P[lev].notna(), 0.0)
    return pd.DataFrame({lev: sig})


def main():
    P, cash = us_panel()
    spy, _ = R.simulate(P, cash, hold(P, "SPY"), lag=0)
    Pc, cc = crypto_panel()
    res = {}
    res["H1 Crypto trend (BTC)"] = h1(Pc, cc)
    res["H2 Crypto cross-sectional momentum"] = h2(Pc, cc)
    res["H3 Volatility term structure (SVXY)"] = h3(P, cash, spy)
    res["H4 Pension rebalancing"] = h4(P, cash, spy)

    r, r2 = h5(P, cash, spy)
    reps = {}
    for s in ("QQQ", "IWM"):
        rr, _ = h5(P, cash, spy, s)
        bh, _ = R.simulate(P, cash, hold(P, s), lag=0)
        a, _, t = R.alpha(rr, cash, bh, *US_TEST)
        reps[s] = (a, t)
    out = judge(r, r2, cash, spy, US_TEST, 252, "us", reps=reps)
    out.update(pick="day before holidays", bench_stats=R.stats(spy, cash, *US_TEST), r=r, bh=spy)
    res["H5 Pre-holiday"] = out

    W = h6w(P, "SPY")
    r, _ = R.simulate(P, cash, W, lag=0, cost=CE)
    r2, _ = R.simulate(P, cash, W, lag=0, cost=2 * CE)
    reps = {}
    for s in COUNTRIES:
        rr, _ = R.simulate(P, cash, h6w(P, s), lag=0, cost=CE)
        bh, _ = R.simulate(P, cash, hold(P, s), lag=0)
        a, _, t = R.alpha(rr, cash, bh, *US_TEST)
        reps[s] = (a, t)
    out = judge(r, r2, cash, spy, US_TEST, 252, "us", reps=reps)
    out["post_pub"] = R.alpha(r, cash, spy, "2003-01-01", "2099-01-01")
    out.update(pick="Nov-Apr", bench_stats=R.stats(spy, cash, *US_TEST), r=r, bh=spy)
    res["H6 Halloween"] = out

    r, _ = R.simulate(P, cash, h7w(P, "SSO", "SPY"), lag=1, cost=CE)
    r2, _ = R.simulate(P, cash, h7w(P, "SSO", "SPY"), lag=1, cost=2 * CE)
    reps = {}
    for lev, base in (("QLD", "QQQ"), ("UPRO", "SPY"), ("TQQQ", "QQQ")):
        rr, _ = R.simulate(P, cash, h7w(P, lev, base), lag=1, cost=CE)
        bh, _ = R.simulate(P, cash, hold(P, base), lag=0)
        a, _, t = R.alpha(rr, cash, bh, *US_TEST)
        reps[f"{lev} vs {base}"] = (a, t)
    out = judge(r, r2, cash, spy, US_TEST, 252, "us", reps=reps)
    out["post_pub"] = R.alpha(r, cash, spy, "2017-01-01", "2099-01-01")
    out.update(pick="SSO above 200-day", bench_stats=R.stats(spy, cash, *US_TEST), r=r, bh=spy)
    res["H7 Leveraged trend"] = out
    return res


def report(res):
    L = ["# Edge hunt, round 2 (pre-registered)", "",
         f"Pass = alpha t >= 2 (P1), above the multiple-testing bar (P2: US {BAR['us']:.2f}, crypto {BAR['crypto']:.2f}), "
         "replicates (P3), still positive at 2x costs (P4).", "",
         "| Candidate | Rule | Test per year | Sharpe | Worst drop | Benchmark per year | Alpha/yr | t | Beta | P1 | P2 | P3 | P4 | PASS |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    ok = lambda b: "✓" if b else "✗"
    for k, o in res.items():
        s, b = o["stats"], o["bench_stats"]
        L.append(f"| {k} | {o['pick']} | {s['cagr'] * 100:+.1f}% | {s['sharpe']:.2f} | {s['mdd'] * 100:.0f}% | {b['cagr'] * 100:+.1f}% | "
                 f"{o['alpha'] * 100:+.1f}% | {o['t']:+.2f} | {o['beta']:.2f} | {ok(o['p1'])} | {ok(o['p2'])} | {ok(o.get('p3', False))} | "
                 f"{ok(o['p4'])} | **{'PASS' if o['pass'] else 'fail'}** |")
    L.append("")
    for k, o in res.items():
        L.append(f"**{k}**")
        if "reps" in o:
            L.append("- Replication (alpha/yr, t): " + ", ".join(f"{m} {a * 100:+.1f}% ({t:+.1f})" for m, (a, t) in o["reps"].items()))
        if "halves" in o:
            h = o["halves"]
            L.append(f"- Halves: first {h[0] * 100:+.1f}%/yr (t {h[1]:+.1f}), second {h[2] * 100:+.1f}%/yr (t {h[3]:+.1f})")
        if "design" in o:
            L.append(f"- 1991-2012 alpha {o['design'][0] * 100:+.1f}%/yr (t {o['design'][2]:+.1f})")
        if "post_pub" in o:
            L.append(f"- Since publication: alpha {o['post_pub'][0] * 100:+.1f}%/yr (t {o['post_pub'][2]:+.1f})")
        if "vs_svxy" in o:
            L.append(f"- Against holding SVXY all the time: alpha {o['vs_svxy'][0] * 100:+.1f}%/yr (t {o['vs_svxy'][2]:+.1f})")
        L.append(f"- Alpha at 2x costs: {o['alpha2x'] * 100:+.1f}%/yr")
        L.append("")
    L.append("Design-period choices (counted trials): " + ", ".join(f"{a} {b}: {c:+.2f}" for a, b, c in TRIALS))
    return L


if __name__ == "__main__":
    res = main()
    txt = "\n".join(report(res))
    print(txt)
    os.makedirs("reports", exist_ok=True)
    open(os.path.join("reports", "edge_hunt.md"), "w").write(txt + "\n")
