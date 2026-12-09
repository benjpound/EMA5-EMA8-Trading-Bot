"""Round 4: can tuning beat the frozen crypto trend rule? Walk-forward optimisation, pre-registered.

This protocol was written and committed before any of its numbers were run (see git history).

Universe: the 19 coins Alpaca trades (lab/cryptotrend.COINS), daily Yahoo bars with volume.
Check universe: every other coin in the price cache, same protocol.
Execution exactly as in the passed test: decide on the daily close, trade at the next close (lag 1), 0.30% per side,
idle cash earns T-bills, equal money per coin. A coin joins once it has 200 days of history, so every setting starts
on the same day. Fractional positions drift with prices and are rebalanced when 5 points off target (or to zero).

Settings (56) = 28 signals x 2 sizings.
  signals: momentum L in {7,10,14,21,28,42,56,84,112} (price above its level L days ago);
           price above EMA N, N in {10,20,30,50,100,200};
           EMA f above EMA s for (5,20),(10,30),(10,50),(20,50),(20,100),(50,200);
           price above rolling VWAP N (typical price, volume weighted), N in {10,20,30,50,100};
           ens5 = average of momentum 14,21,28,42,56;  mix = average of momentum 28, price>EMA 50, EMA 20>100,
           price>VWAP 30.
  sizing:  full; vol target = signal x min(1, 60% / realised 30-day volatility).

Candidates, each compared with the frozen 28-day rule on the same out-of-sample days, 2018-01-01 to today:
  C1 walk-forward, expanding: every 1 January pick the setting with the best Sharpe on all data before that day,
     trade it for that year.
  C2 walk-forward, rolling: the same, picking on the 3 years before.
  C3 ens5, fixed (no tuning).  C4 28-day + vol target, fixed.  C5 ens5 + vol target, fixed.
Pass (adopt in the bot): alpha over the frozen rule (regress the candidate's excess returns on the frozen rule's,
  Newey-West 5 lags) with t >= 2.33 (Bonferroni for 5 candidates, one-sided 1%), positive in both halves
  (2018-2021 and 2022-today), and positive on the check universe. Otherwise the frozen rule stays.
Reported but not tested: the best setting in hindsight (how much tuning flatters a backtest), and each candidate's
Sharpe, return, worst drop, and alpha over buy-and-hold.

Run: python tools/optimise_crypto.py [--offline]   -> reports/optimise_crypto.md"""
import argparse
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lab import cryptotrend as ct, marketdata as md, research as R  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WARM, COST, THR, VT = 200, 0.003, 0.05, 0.60
OOS, HALF = "2018-01-01", "2022-01-01"
PPY = 365


# ------------------------------------------------------------------ data
def load(tickers, offline=False):
    C, H, L, V = {}, {}, {}, {}
    for t in tickers:
        try:
            rows = md.load_symbol(t, offline=offline, need_volume=not offline)
        except Exception as e:
            print(f"  skip {t}: {e}")
            continue
        idx = pd.to_datetime([r[0] for r in rows])
        f = np.array([r[5] / r[4] for r in rows])
        C[t] = pd.Series([r[5] for r in rows], idx)
        H[t] = pd.Series(np.array([r[2] for r in rows]) * f, idx)
        L[t] = pd.Series(np.array([r[3] for r in rows]) * f, idx)
        V[t] = pd.Series([r[6] for r in rows], idx)
    idx = pd.date_range(min(s.index[0] for s in C.values()), max(s.index[-1] for s in C.values()), freq="D")
    fr = lambda d: pd.DataFrame({t: s[~s.index.duplicated()].reindex(idx).ffill(limit=3) for t, s in d.items()}, index=idx)
    P, Hh, Ll = fr(C), fr(H), fr(L)
    Vv = pd.DataFrame({t: s[~s.index.duplicated()].reindex(idx) for t, s in V.items()}, index=idx).fillna(0.0)
    tb = pd.Series({pd.Timestamp(d): v for d, v in md.load_tbill(offline=offline)}).sort_index()
    cash = tb.reindex(idx, method="ffill").fillna(0.0) / 100 / PPY
    return P, Hh, Ll, Vv, cash


# ------------------------------------------------------------------ signals (each uses closes up to that day only)
def ema(P, n):
    return P.ewm(span=n, adjust=False, min_periods=n).mean()


def vwap(P, H, L, V, n):
    tp = (H + L + P) / 3
    num, den = (tp * V).rolling(n, min_periods=n).sum(), V.rolling(n, min_periods=n).sum()
    return (num / den).where(den > 0, tp.rolling(n, min_periods=n).mean())


def signals(P, H, L, V):
    gt = lambda a, b: (a > b).astype(float).where(a.notna() & b.notna(), 0.0)
    mom = lambda n: gt(P, P.shift(n))
    S = {}
    for n in (7, 10, 14, 21, 28, 42, 56, 84, 112):
        S[f"mom{n}"] = mom(n)
    for n in (10, 20, 30, 50, 100, 200):
        S[f"px>ema{n}"] = gt(P, ema(P, n))
    for f, s in ((5, 20), (10, 30), (10, 50), (20, 50), (20, 100), (50, 200)):
        S[f"ema{f}>{s}"] = gt(ema(P, f), ema(P, s))
    for n in (10, 20, 30, 50, 100):
        S[f"px>vwap{n}"] = gt(P, vwap(P, H, L, V, n))
    S["ens5"] = sum(S[f"mom{n}"] for n in (14, 21, 28, 42, 56)) / 5
    S["mix"] = (S["mom28"] + S["px>ema50"] + S["ema20>100"] + S["px>vwap30"]) / 4
    vol = P.pct_change().rolling(30, min_periods=30).std() * np.sqrt(PPY)
    scale = (VT / vol).clip(upper=1.0).fillna(0.0)
    out = {}
    for k, s in S.items():
        out[k] = s
        out[k + "+vt"] = s * scale
    return out


# ------------------------------------------------------------------ simulator
def live_mask(P, warm=WARM):
    first = P.apply(lambda s: s.first_valid_index())
    days = np.arange(len(P))[:, None] - np.array([P.index.get_loc(first[t]) for t in P.columns])[None, :]
    return (days >= warm) & P.notna().values


def sim(P, cash, targets, live, tlive=None):
    """targets: list of T x N arrays (decided on each close). Returns list of pooled daily returns (equal money per live
    coin). A decision on close t is traded on close t+1 and earns from day t+2, as research.simulate(lag=1).
    tlive: days whose decisions count (default: the live days)."""
    Rm = P.pct_change().fillna(0.0).values
    T, N = Rm.shape
    K = len(targets)
    tg = np.concatenate([np.where(live if tlive is None else tlive, x, 0.0) for x in targets], axis=1)
    Rk, Lk = np.tile(Rm, K), np.tile(live, K)
    c = cash.values
    w = np.zeros(N * K)
    out = np.zeros((T, N * K))
    for t in range(1, T):
        r = w * Rk[t] + (1 - w) * c[t]
        g = 1 + r
        w = np.where(g > 0, w * (1 + Rk[t]) / np.where(g > 0, g, 1), 0.0)
        tgt = tg[t - 1]
        dw = np.abs(tgt - w)
        trade = (dw > THR) | ((tgt == 0) & (w != 0)) | ((tgt == 1) & (w != 1) & (dw > 1e-9))
        r = np.where(trade, (1 + r) * (1 - dw * COST) - 1, r)
        w = np.where(trade, tgt, w)
        out[t] = r
    res = []
    for k in range(K):
        blk, lv = out[:, k * N:(k + 1) * N], Lk[:, k * N:(k + 1) * N]
        n = lv.sum(1)
        res.append(pd.Series(np.where(n > 0, (blk * lv).sum(1) / np.maximum(n, 1), 0.0), P.index))
    return res


def sharpe(r, cash, a, b):
    x = (r - cash)[a:b]
    x = x[x.index >= r[a:b].ne(0).idxmax()] if r[a:b].ne(0).any() else x
    return float(x.mean() / x.std() * np.sqrt(PPY)) if len(x) > 30 and x.std() > 0 else -9.0


def walk_forward(P, cash, sigs, names, rets, live, lookback_years=None):
    """Each 1 January from OOS on, pick the best-Sharpe setting on the data before it; stitch the picks' targets."""
    years = range(pd.Timestamp(OOS).year, P.index[-1].year + 1)
    tgt = np.zeros(P.shape)
    picks = []
    for y in years:
        end = pd.Timestamp(f"{y}-01-01") - pd.Timedelta(days=1)
        start = P.index[0] if lookback_years is None else pd.Timestamp(f"{y - lookback_years}-01-01")
        sc = {k: sharpe(rets[k], cash, start, end) for k in names}
        best = max(sc, key=sc.get)
        days = int(((r := rets[best][start:end]) != 0).sum())
        picks.append((y, best, sc[best], days))
        rows = (P.index.year == y)
        tgt[rows] = sigs[best].values[rows]
    return sim(P, cash, [tgt], live)[0], picks


# ------------------------------------------------------------------ report
def line(nm, r, cash, base, bh, a, b):
    s = R.stats(r, cash, a, b, ppy=PPY)
    al = R.alpha(r, cash, base, a, b, ppy=PPY) if base is not None else (np.nan, np.nan, np.nan)
    ah = R.alpha(r, cash, bh, a, b, ppy=PPY)
    return s, al, (f"| {nm} | {s['cagr'] * 100:+.1f}% | {s['sharpe']:.2f} | {s['mdd'] * 100:.0f}% | "
                   + (f"{al[0] * 100:+.1f}% (t {al[2]:.2f})" if base is not None else "–") + f" | {ah[0] * 100:+.1f}% (t {ah[2]:.2f}) |")


def study(tickers, label, offline, out, validate=False):
    P, H, L, V, cash = load(tickers, offline)
    out.append(f"\n## {label}: {P.shape[1]} coins, {P.index[0].date()} to {P.index[-1].date()}\n")
    have_vol = [t for t in P.columns if (V[t] > 0).mean() > 0.5]
    out.append(f"Volume data on {len(have_vol)} of {P.shape[1]} coins (VWAP falls back to a plain average without it).\n")
    if validate:
        # this simulator must match the one the edge passed with (cryptotrend.pooled) on the frozen rule. The original
        # also acts on the signal from the day before a coin joins, so allow that here for the comparison.
        lv, lv0 = live_mask(P, warm=ct.LOOKBACK + 1), live_mask(P, warm=ct.LOOKBACK)
        sig = ct.signals(P).values
        per = np.column_stack([sim(P.iloc[:, [j]], cash, [sig[:, [j]]], lv0[:, [j]])[0].values for j in range(P.shape[1])])
        n = lv.sum(1)
        mine = pd.Series(np.where(n > 0, (per * lv).sum(1) / np.maximum(n, 1), 0.0), P.index)
        ref, _ = ct.pooled(P, cash)
        d = (mine - ref).abs()
        out.append(f"Simulator check against cryptotrend.pooled, the code the edge passed with (frozen rule, every day "
                   f"since 2014): largest daily difference {d.max():.1e}.\n")
    live = live_mask(P)
    sigs = signals(P, H, L, V)
    names = list(sigs)
    rets = dict(zip(names, sim(P, cash, [sigs[k].values for k in names], live)))
    bh = sim(P, cash, [np.ones(P.shape)], live)[0]
    base = rets["mom28"]
    c1, p1 = walk_forward(P, cash, sigs, names, rets, live)
    c2, p2 = walk_forward(P, cash, sigs, names, rets, live, lookback_years=3)
    end = P.index[-1]
    hind = max(names, key=lambda k: sharpe(rets[k], cash, OOS, end))
    rows = [("Frozen 28-day rule (today's bot)", base), ("C1 walk-forward, expanding", c1), ("C2 walk-forward, rolling 3y", c2),
            ("C3 ens5 (fixed)", rets["ens5"]), ("C4 28-day + vol target (fixed)", rets["mom28+vt"]),
            ("C5 ens5 + vol target (fixed)", rets["ens5+vt"]), (f"Best in hindsight: {hind} (not a real option)", rets[hind]),
            ("Buy and hold, equal money", bh)]
    res = {}
    for a, b, title in ((OOS, end, f"Out of sample {OOS[:4]}-today"), (OOS, pd.Timestamp(HALF) - pd.Timedelta(days=1), "First half 2018-2021"),
                        (HALF, end, "Second half 2022-today")):
        out.append(f"\n### {title}\n\n| | Return/yr | Sharpe | Worst drop | Alpha vs frozen rule | Alpha vs buy & hold |\n|---|---|---|---|---|---|")
        for nm, r in rows:
            s, al, txt = line(nm, r, cash, None if r is base else base, bh, a, b)
            out.append(txt)
            res.setdefault(nm, []).append(al)
    out.append("\n### Walk-forward picks (setting, its Sharpe on the data before)\n\n| Year | C1 expanding | C2 rolling 3y |\n|---|---|---|")
    pk = lambda k, s, d: f"{k} ({s:.2f})" if d >= 365 else f"{k} (picked on under a year of data)"
    for (y, k1, s1, d1), (_, k2, s2, d2) in zip(p1, p2):
        out.append(f"| {y} | {pk(k1, s1, d1)} | {pk(k2, s2, d2)} |")
    sh = sorted(((sharpe(rets[k], cash, OOS, end), k) for k in names), reverse=True)
    out.append(f"\n### All 56 settings, Sharpe {OOS[:4]}-today (frozen rule: {sharpe(base, cash, OOS, end):.2f}, "
               f"buy & hold: {sharpe(bh, cash, OOS, end):.2f})\n")
    out.append(", ".join(f"{k} {v:.2f}" for v, k in sh))
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true")
    a = ap.parse_args()
    out = ["# Round 4: walk-forward optimisation of the crypto trend rule", "", __doc__.split("\n\n", 1)[1].split("Run:")[0].strip()]
    main_res = study(list(ct.COINS), "Main universe (the 19 coins Alpaca trades)", a.offline, out, validate=True)
    others = sorted(f[:-4] for f in os.listdir(os.path.join(ROOT, "data", "cache")) if f.endswith("-USD.csv") and f[:-4] not in ct.COINS)
    chk_res = study(others, "Check universe (other cached coins)", a.offline, out)
    out.append("\n## Verdict\n")
    for nm in ("C1 walk-forward, expanding", "C2 walk-forward, rolling 3y", "C3 ens5 (fixed)", "C4 28-day + vol target (fixed)", "C5 ens5 + vol target (fixed)"):
        (al, _, t), h1, h2 = main_res[nm]
        ck = chk_res[nm][0]
        ok = t >= 2.33 and h1[0] > 0 and h2[0] > 0 and ck[0] > 0
        out.append(f"- **{nm}: {'PASS' if ok else 'fail'}.** Alpha over the frozen rule {al * 100:+.1f}%/yr (t {t:.2f}, bar 2.33); "
                   f"halves {h1[0] * 100:+.1f}% / {h2[0] * 100:+.1f}%; check universe {ck[0] * 100:+.1f}% (t {ck[2]:.2f}).")
    txt = "\n".join(out) + "\n"
    with open(os.path.join(ROOT, "reports", "optimise_crypto.md"), "w") as f:
        f.write(txt)
    print(txt)


if __name__ == "__main__":
    main()
