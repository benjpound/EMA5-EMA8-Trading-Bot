"""Round 5: is there a day-trading edge? Pre-registered; flat by every close, so nothing is held overnight.

This protocol was written and committed before any of its numbers were run (see git history).

Universe (13 ETFs, cheap to trade, no single-stock news risk): SPY QQQ IWM DIA XLB XLE XLF XLI XLK XLP XLU XLV XLY.
Costs: 3 bp (0.03%) per side, every entry and exit; the check doubles it. Each ETF gets the same money; the daily result is
the average over the ETFs with data that day (a day without a trade counts as 0).

Tier A, daily open and close prices (Yahoo, split- and dividend-adjusted), the signal is known at the open, enter at the
open, exit at the close. Test period 2013-01-01 to today; 1993-2012 must point the same way.
  A1 Gap fade. Gap = open vs yesterday's close. Gap below -0.5%: buy the open. Gap above +0.5%: short the open.
  A2 Yesterday's big move reverses. Yesterday's close-to-close move below -1%: buy the open. Above +1%: short the open.

Tier B, hourly bars (Yahoo regular hours, about 730 trading days from January 2024; 09:30 bar ... 15:30 bar). Only full
days (7 bars). Test period: all of it; each half must point the same way.
  B1 Intraday momentum (Gao, Han, Li and Zhou, 2018). The move from yesterday's close to 10:30 sets the side for the last
     half hour: up -> buy at 15:30, down -> short at 15:30, exit at the 16:00 close.
  B2 Opening-range breakout. Range = high and low of 09:30-10:30. The first hourly close above the range buys, below it
     shorts (checked at 11:30 ... 15:30), exit at the 16:00 close. At most one trade a day.
  B3 Session VWAP trend. After each hourly close from 10:30 to 15:30: long if the price is above the day's VWAP so far,
     short if below. Flat at the 16:00 close. Costs on every change.

Pass, for each rule: (1) average net daily result > 0 with Newey-West (5 lags) t >= 2.33 in the test period
(Bonferroni for 5 rules, one-sided 1%); (2) positive in the other period(s); (3) positive on at least 2/3 of the 13 ETFs
in the test period; (4) still positive at double costs. A rule that fails stays out of the lab.
Reported, not tested: results before costs, and the same rules run the opposite way.

Run: python tools/daytrade_research.py [--offline]   -> reports/daytrade_research.md"""
import argparse
import math
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lab import marketdata as md  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ETFS = ["SPY", "QQQ", "IWM", "DIA", "XLB", "XLE", "XLF", "XLI", "XLK", "XLP", "XLU", "XLV", "XLY"]
COST = 0.0003
TEST_A, BAR = "2013-01-01", 2.33


def nw_t(x, lags=5):
    x = np.asarray(x, float)
    n = len(x)
    if n < 30:
        return float("nan")
    e = x - x.mean()
    s = (e @ e) / n
    for k in range(1, lags + 1):
        s += 2 * (1 - k / (lags + 1)) * (e[k:] @ e[:-k]) / n
    return float(x.mean() / math.sqrt(s / n)) if s > 0 else float("nan")


# ------------------------------------------------------------------ Tier A: open -> close, 1993 to today
def daily(sym, offline):
    rows = md.load_symbol(sym, offline=offline)
    df = pd.DataFrame([r[:6] for r in rows], columns=["d", "o", "h", "l", "c", "adj"]).set_index("d")
    df.index = pd.to_datetime(df.index)
    f = df["adj"] / df["c"]
    return pd.DataFrame({"O": df["o"] * f, "C": df["adj"]})


def tier_a(offline, cost):
    """{rule: DataFrame (days x ETFs) of net daily results, NaN where the ETF has no data}."""
    out = {"A1": {}, "A2": {}}
    for s in ETFS:
        d = daily(s, offline)
        intra = d["C"] / d["O"] - 1
        gap = d["O"] / d["C"].shift(1) - 1
        prev = d["C"].shift(1) / d["C"].shift(2) - 1
        ok = gap.notna() & prev.notna() & intra.notna()
        pos1 = np.where(gap < -0.005, 1.0, np.where(gap > 0.005, -1.0, 0.0))
        pos2 = np.where(prev < -0.01, 1.0, np.where(prev > 0.01, -1.0, 0.0))
        for k, pos in (("A1", pos1), ("A2", pos2)):
            r = pd.Series(pos * intra.values - np.abs(pos) * 2 * cost, index=d.index)
            out[k][s] = r.where(ok)
    return {k: pd.DataFrame(v).sort_index() for k, v in out.items()}


# ------------------------------------------------------------------ Tier B: hourly bars
def hourly(sym, offline):
    rows = md.load_intraday(sym, "60m", offline=offline)
    df = pd.DataFrame(rows, columns=["t", "o", "h", "l", "c", "v"])
    df["day"], df["hm"] = df["t"].str[:10], df["t"].str[11:16]
    days, last = {}, {}
    for day, g in df.groupby("day", sort=True):
        last[day] = float(g["c"].iloc[-1])  # every trading day's close, half days included
        if list(g["hm"]) == ["09:30", "10:30", "11:30", "12:30", "13:30", "14:30", "15:30"]:
            days[day] = g[["o", "h", "l", "c", "v"]].values
    return days, last


def tier_b(offline, cost):
    out = {"B1": {}, "B2": {}, "B3": {}}
    for s in ETFS:
        D, last = hourly(s, offline)
        keys, all_days = sorted(D), sorted(last)
        r1, r2, r3 = {}, {}, {}
        for day in keys:
            b = D[day]
            o, h, l, c, v = b[:, 0], b[:, 1], b[:, 2], b[:, 3], b[:, 4]
            # B1: needs yesterday's close (the trading day just before, full or half day)
            j = all_days.index(day)
            if j > 0:
                prev_c = last[all_days[j - 1]]
                sig = c[0] / prev_c - 1
                p = 1.0 if sig > 0 else -1.0 if sig < 0 else 0.0
                r1[day] = p * (c[6] / o[6] - 1) - abs(p) * 2 * cost
            # B2: first hourly close outside the 09:30-10:30 range, held to the close
            res = 0.0
            for k in range(1, 6):
                p = 1.0 if c[k] > h[0] else -1.0 if c[k] < l[0] else 0.0
                if p:
                    res = p * (c[6] / c[k] - 1) - 2 * cost
                    break
            r2[day] = res
            # B3: side of the session VWAP after each hourly close, flat at the end
            tp = (h + l + c) / 3
            cv = np.cumsum(v)
            vw = np.where(cv > 0, np.cumsum(tp * v) / np.where(cv > 0, cv, 1), np.cumsum(tp) / np.arange(1, 8))
            pos = np.sign(c[:6] - vw[:6])
            gross = float((pos * (c[1:7] / c[:6] - 1)).sum())
            trades = abs(pos[0]) + np.abs(np.diff(pos)).sum() + abs(pos[-1])
            r3[day] = gross - trades * cost
        for k, r in (("B1", r1), ("B2", r2), ("B3", r3)):
            out[k][s] = pd.Series(r)
    res = {}
    for k, v in out.items():
        df = pd.DataFrame(v)
        df.index = pd.to_datetime(df.index)
        res[k] = df.sort_index()
    return res


# ------------------------------------------------------------------ evaluation
def summary(M, a=None, b=None):
    """M: days x ETFs. Pooled = average over ETFs with data that day."""
    X = M.loc[a:b] if (a or b) else M
    pooled = X.mean(axis=1, skipna=True).dropna()
    if len(pooled) < 30:
        return None
    eq = (1 + pooled).cumprod()
    traded = (X.fillna(0) != 0).sum().sum() / max(X.notna().sum().sum(), 1)
    per = X.mean()
    return {"days": len(pooled), "from": str(pooled.index[0].date()), "to": str(pooled.index[-1].date()),
            "mean_bp": pooled.mean() * 1e4, "t": nw_t(pooled.values), "yr": eq.iloc[-1] ** (252 / len(pooled)) - 1,
            "sharpe": pooled.mean() / pooled.std() * math.sqrt(252) if pooled.std() > 0 else 0.0,
            "mdd": float((1 - eq / eq.cummax()).max()), "traded": traded,
            "etf_pos": int((per > 0).sum()), "etf_n": int(per.notna().sum()), "per": per}


def row(name, s):
    if not s:
        return f"| {name} | – | – | – | – | – | – |"
    return (f"| {name} | {s['from'][:4]}-{s['to'][:4]} ({s['days']} days) | {s['mean_bp']:+.2f} bp | {s['t']:+.2f} | "
            f"{s['yr'] * 100:+.1f}% | {s['sharpe']:+.2f} | {s['mdd'] * 100:.0f}% | {s['etf_pos']}/{s['etf_n']} |")


NAMES = {"A1": "A1 Gap fade (open to close)", "A2": "A2 Yesterday's big move reverses (open to close)",
         "B1": "B1 Intraday momentum (last half hour)", "B2": "B2 Opening-range breakout (hourly)",
         "B3": "B3 Session VWAP trend (hourly)"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true")
    a = ap.parse_args()
    net, dbl, gross = {}, {}, {}
    for c, store in ((COST, net), (2 * COST, dbl), (0.0, gross)):
        store.update(tier_a(a.offline, c))
        store.update(tier_b(a.offline, c))
    out = ["# Round 5: day-trading rules (pre-registered)", "", __doc__.split("\n\n", 1)[1].split("Run:")[0].strip(), ""]
    hdr = "| | Period | Average day | t | Per year | Sharpe | Worst drop | ETFs positive |\n|---|---|---|---|---|---|---|---|"
    verdict = []
    for k in ("A1", "A2", "B1", "B2", "B3"):
        M = net[k]
        if k.startswith("A"):
            test, others = summary(M, TEST_A), [summary(M, None, "2012-12-31")]
            other_names = ["Design 1993-2012"]
        else:
            mid = M.index[len(M.index) // 2]
            test, others = summary(M), [summary(M, None, mid - pd.Timedelta(days=1)), summary(M, mid)]
            other_names = ["First half", "Second half"]
        s2 = summary(dbl[k], TEST_A) if k.startswith("A") else summary(dbl[k])
        sg = summary(gross[k], TEST_A) if k.startswith("A") else summary(gross[k])
        out += [f"\n## {NAMES[k]}\n", hdr, row("Test period, after costs", test)]
        out += [row(f"{n}, after costs", s) for n, s in zip(other_names, others)]
        out += [row("Test period, double costs", s2), row("Test period, before costs", sg)]
        if sg:
            opp = test["mean_bp"] - 2 * sg["mean_bp"]  # same trades the other way: -gross - costs
            out.append(f"\nTraded on {sg['traded']:.0%} of ETF-days. The opposite rule would average about {opp:+.2f} bp a day "
                       f"after costs. Per ETF (test period, after costs, bp a day): "
                       + ", ".join(f"{e} {v * 1e4:+.1f}" for e, v in test["per"].items() if v == v))
        ok = bool(test and test["t"] >= BAR and test["mean_bp"] > 0 and all(o and o["mean_bp"] > 0 for o in others)
                  and test["etf_pos"] >= math.ceil(2 / 3 * test["etf_n"]) and s2 and s2["mean_bp"] > 0)
        verdict.append(f"- **{NAMES[k]}: {'PASS' if ok else 'fail'}.** Test period {test['mean_bp']:+.2f} bp a day after costs "
                       f"(t {test['t']:+.2f}, bar {BAR}); " + "; ".join(f"{n.lower()} {o['mean_bp']:+.2f} bp" for n, o in zip(other_names, others) if o)
                       + f"; {test['etf_pos']}/{test['etf_n']} ETFs positive; double costs {s2['mean_bp']:+.2f} bp.")
    out += ["\n## Verdict\n"] + verdict
    txt = "\n".join(out) + "\n"
    with open(os.path.join(ROOT, "reports", "daytrade_research.md"), "w") as f:
        f.write(txt)
    print(txt)


if __name__ == "__main__":
    main()
