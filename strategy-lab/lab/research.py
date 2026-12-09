"""Multi-asset strategy building blocks, tested on real ETF history (see tools/edge_research.py for the study).

simulate() trades target weights with next-close execution, costs, T-bill interest on idle cash and borrow costs;
stats() and alpha() measure the result. The w_* functions are the strategy families. Paper research only."""
import math

import numpy as np
import pandas as pd

from . import edge, marketdata as md

DESIGN = ("1991-01-01", "2012-12-31")
HOLD = ("2013-01-01", "2099-01-01")
COST = 0.0005
SECTORS = ["XLB", "XLE", "XLF", "XLI", "XLK", "XLP", "XLU", "XLV", "XLY"]
MULTI = ["SPY", "EFA", "EEM", "TLT", "IEF", "GLD", "DBC", "VNQ"]
ALL = ["SPY", "QQQ", "IWM", "EFA", "EEM", "TLT", "IEF", "GLD", "DBC", "VNQ", "SHY"] + SECTORS
OTHER = ["QQQ", "IWM", "EFA", "EEM"]


def load(offline=True):
    d = md.panel(ALL, start="1988-01-01", offline=offline)
    P = pd.DataFrame(d["closes"], index=pd.to_datetime(d["dates"])).astype(float)
    cash = pd.Series(d["cash"], index=P.index)
    return P, cash


def month_ends(idx):
    s = pd.Series(idx, index=idx)
    return list(s.groupby([idx.year, idx.month]).last())


def simulate(P, cash, W, lag=1, cost=COST, borrow=0.015, short_fee=0.005, min_trade=0.02):
    """Daily portfolio returns. W: DataFrame of target weights indexed by decision dates (rest of capital in cash).
    A decision at the close of day i is traded at the close of day i+lag, then earns from day i+lag+1 on."""
    R = P.pct_change().fillna(0.0)
    cols = list(W.columns)
    Rv = R[cols].values
    c = cash.values
    pos = {P.index.get_loc(d) + lag: W.loc[d].fillna(0.0).values for d in W.index}
    n, w = len(P), np.zeros(len(cols))
    out, turn = np.zeros(n), np.zeros(n)
    if 0 in pos:  # a decision on the very first day is traded at that close
        w = pos[0].copy()
        turn[0] = np.abs(w).sum()
        out[0] = -turn[0] * cost
    for t in range(1, n):
        cw = 1.0 - w.sum()
        cr = c[t] if cw >= 0 else c[t] + borrow / 252
        r = float(w @ Rv[t]) + cw * cr - short_fee / 252 * float(-w[w < 0].sum())
        w = w * (1 + Rv[t]) / (1 + r)
        if t in pos:
            tgt = pos[t]
            dw = np.abs(tgt - w).sum()
            if dw > min_trade:
                r = (1 + r) * (1 - dw * cost) - 1
                turn[t] = dw
                w = tgt.copy()
        out[t] = r
    return pd.Series(out, P.index), pd.Series(turn, P.index)


def stats(r, cash, a, b, ppy=252):
    x, c = r[a:b], cash[a:b]
    x = x[x.index >= x.ne(0).idxmax()] if x.ne(0).any() else x  # start when the strategy starts
    c = c[x.index]
    yrs = len(x) / ppy
    if yrs < 1:
        return None
    eq = (1 + x).cumprod()
    ex = (x - c).values
    sd = ex.std()
    yearly = (1 + x).groupby(x.index.year).prod() - 1
    return {"cagr": eq.iloc[-1] ** (1 / yrs) - 1, "vol": x.std() * math.sqrt(ppy),
            "sharpe": ex.mean() / sd * math.sqrt(ppy) if sd > 0 else 0.0,
            "mdd": float((1 - eq / eq.cummax()).max()), "t": ex.mean() / sd * math.sqrt(len(ex)) if sd > 0 else 0.0,
            "psr": edge.psr(list(ex), 0.0), "ex": ex, "years": yrs, "pos_years": float((yearly > 0).mean()),
            "from": str(x.index[0].date())}


def w_hold(P, weights, monthly=True):
    dates = month_ends(P.index) if monthly else [P.index[0]]
    rows = []
    for d in dates:
        avail = {k: v for k, v in weights.items() if not math.isnan(P.at[d, k])}
        tot = sum(avail.values()) or 1
        rows.append({k: avail.get(k, 0) / tot * sum(weights.values()) for k in weights})
    return pd.DataFrame(rows, index=dates)


def excess_mom(P, cash, d, sym, days):
    i = P.index.get_loc(d)
    if i < days or math.isnan(P[sym].iloc[i - days]):
        return None
    cr = float(np.prod(1 + cash.values[i - days + 1:i + 1]) - 1)
    return P[sym].iloc[i] / P[sym].iloc[i - days] - 1 - cr


def w_trend(P, cash, assets, signal="12m", vt=None, gross=1.0, volwin=63):
    """Time-series momentum across asset classes: hold an asset only while its own trend is up, size by 1/vol."""
    R = P[assets].pct_change()
    rows, dates = [], month_ends(P.index)
    for d in dates:
        i = P.index.get_loc(d)
        sig, vol = {}, {}
        for a in assets:
            if i < 260 or math.isnan(P[a].iloc[i - 252]):
                continue
            if signal == "12m":
                s = 1.0 if excess_mom(P, cash, d, a, 252) > 0 else 0.0
            elif signal == "blend":
                s = np.mean([1.0 if excess_mom(P, cash, d, a, k) > 0 else 0.0 for k in (21, 63, 126, 252)])
            else:  # price above its 10-month (210-day) average
                s = 1.0 if P[a].iloc[i] > P[a].iloc[i - 209:i + 1].mean() else 0.0
            sig[a] = s
            vol[a] = R[a].iloc[i - volwin + 1:i + 1].std() * math.sqrt(252)
        if not sig:
            rows.append({a: 0.0 for a in assets})
            continue
        inv = {a: 1 / max(vol[a], 0.02) for a in sig}
        tot = sum(inv.values())
        w = {a: sig[a] * inv[a] / tot for a in sig}
        if vt:
            live = [a for a in w if w[a] > 0]
            if live:
                cov = R[live].iloc[i - volwin + 1:i + 1].cov().values * 252
                wv = np.array([w[a] for a in live])
                pv = math.sqrt(max(wv @ cov @ wv, 1e-8))
                k = min(vt / pv, gross / max(wv.sum(), 1e-9))
                w = {a: w[a] * k for a in w}
        rows.append({a: w.get(a, 0.0) for a in assets})
    return pd.DataFrame(rows, index=dates)


def w_gem(P, cash, risky=("SPY", "EFA"), safe="IEF", days=252):
    """Dual momentum: if stocks beat T-bills over 12 months, hold the stronger of US / international, else bonds."""
    rows, dates = [], month_ends(P.index)
    cols = list(risky) + [safe]
    for d in dates:
        m = {a: excess_mom(P, cash, d, a, days) for a in risky}
        if any(v is None for v in m.values()):
            rows.append({a: 0.0 for a in cols})
            continue
        best = max(m, key=m.get)
        pick = best if m["SPY"] > 0 else safe
        rows.append({a: 1.0 if a == pick else 0.0 for a in cols})
    return pd.DataFrame(rows, index=dates)


def w_volman(P, sym="SPY", target=0.12, win=21, cap=1.0):
    """Volatility-managed equity: hold less when recent volatility is high (Moreira and Muir 2017)."""
    vol = P[sym].pct_change().rolling(win).std() * math.sqrt(252)
    w = (target / vol).clip(upper=cap).fillna(0.0)
    return pd.DataFrame({sym: w})


def w_tom(P, sym="SPY", before=1, after=3):
    """Turn of the month: hold over the last `before` trading days of a month and the first `after` of the next."""
    idx = P.index
    ym = pd.Series(idx.year * 12 + idx.month, index=idx)
    pos_in_m = ym.groupby(ym).cumcount().values + 1
    left = ym.groupby(ym).transform("size").values - pos_in_m + 1  # 1 = last trading day
    hold = (pos_in_m <= after) | (left <= before)
    # decide at close of day t whether to hold over day t+1 (calendar is known in advance: lag 0)
    nxt = np.append(hold[1:], False)
    return pd.DataFrame({sym: nxt.astype(float)}, index=idx)


def rsi(p, n=2):
    d = p.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + up / dn.replace(0, np.nan))


def w_rsi2(P, sym="SPY", entry=10, exit_ma=5, trend=200):
    """Short-term pullbacks in an uptrend (Connors): buy when RSI(2) < entry above the 200-day average, sell above the 5-day."""
    p = P[sym]
    r2, ma_t, ma_x = rsi(p, 2), p.rolling(trend).mean(), p.rolling(exit_ma).mean()
    on, out = False, []
    for v, pt, mt, mx in zip(r2.values, p.values, ma_t.values, ma_x.values):
        if not on and v < entry and pt > mt:
            on = True
        elif on and pt > mx:
            on = False
        out.append(1.0 if on else 0.0)
    return pd.DataFrame({sym: out}, index=P.index)


def w_sector_mom(P, cash, top=3, days=252, skip=21, filt=True):
    """Hold the strongest sectors over the last year (skipping the last month); bonds when the S&P trend is down."""
    rows, dates = [], month_ends(P.index)
    cols = SECTORS + ["IEF"]
    for d in dates:
        i = P.index.get_loc(d)
        if i < days + skip:
            rows.append({a: 0.0 for a in cols})
            continue
        mom = {s: P[s].iloc[i - skip] / P[s].iloc[i - days] - 1 for s in SECTORS if not math.isnan(P[s].iloc[i - days])}
        if len(mom) < top:
            rows.append({a: 0.0 for a in cols})
            continue
        if filt and excess_mom(P, cash, d, "SPY", 252) < 0:
            rows.append({a: (1.0 if a == "IEF" else 0.0) for a in cols})
            continue
        best = sorted(mom, key=mom.get, reverse=True)[:top]
        rows.append({a: (1.0 / top if a in best else 0.0) for a in cols})
    return pd.DataFrame(rows, index=dates)


def pairs_design(P, a, b, a0, a1):
    la, lb = np.log(P[a][a0:a1]), np.log(P[b][a0:a1])
    beta = float(np.polyfit(lb, la, 1)[0])
    sp = la - beta * lb
    from statsmodels.tsa.stattools import adfuller
    return beta, float(adfuller(sp.values, maxlag=10, result_object=False)[1]), sp


def w_pairs(P, a, b, beta, z_in=2.0, win=60):
    """Spread trade: short the rich leg, buy the cheap one when their price ratio is far from its 60-day average."""
    sp = np.log(P[a]) - beta * np.log(P[b])
    z = (sp - sp.rolling(win).mean()) / sp.rolling(win).std()
    st, rows = 0, []
    for v in z.values:
        if st == 0 and v > z_in:
            st = -1
        elif st == 0 and v < -z_in:
            st = 1
        elif st != 0 and (st * v >= 0 or abs(v) > 4):
            st = 0
        rows.append({a: 0.5 * st, b: -0.5 * st})
    return pd.DataFrame(rows, index=P.index).fillna(0.0)


def overnight(a0, a1, sym="SPY", cost=0.0001):
    """Buy at the close, sell at the next open, every day. Uses raw open/close prices."""
    rows = md.load_symbol(sym, offline=True)
    df = pd.DataFrame([r[:6] for r in rows], columns=["d", "o", "h", "l", "c", "adj"]).set_index("d")
    df.index = pd.to_datetime(df.index)
    on = (df["o"] / df["c"].shift(1) - 1 - 2 * cost)
    intra = df["c"] / df["o"] - 1
    return on[a0:a1], intra[a0:a1]


# ---------------------------------------------------------------- run everything

def fmt(s):
    if not s:
        return "n/a"
    return (f"{s['cagr'] * 100:+5.1f}%/yr  Sharpe {s['sharpe']:+.2f}  worst drop {s['mdd'] * 100:4.1f}%  "
            f"t {s['t']:+.1f}  PSR {s['psr'] * 100:3.0f}%  up-years {s['pos_years'] * 100:3.0f}%")


def alpha(r, cash, mkt, a, b, ppy=252):
    """Return above T-bills that the market (S&P) exposure does not explain: annual alpha, beta, t-stat (Newey-West, 5 lags)."""
    y = (r - cash)[a:b].values
    x = (mkt - cash)[a:b].values
    X = np.column_stack([np.ones_like(x), x])
    coef, *_ = np.linalg.lstsq(X, y, rcond=None)
    e = y - X @ coef
    n = len(y)
    XtX_inv = np.linalg.inv(X.T @ X)
    S = (X * e[:, None]).T @ (X * e[:, None])
    for lag in range(1, 6):
        g = (X[lag:] * e[lag:, None]).T @ (X[:-lag] * e[:-lag, None])
        S += (1 - lag / 6) * (g + g.T)
    se = np.sqrt(np.diag(XtX_inv @ S @ XtX_inv))
    return coef[0] * ppy, coef[1], coef[0] / se[0]
