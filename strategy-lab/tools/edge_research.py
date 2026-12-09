"""Edge research on real ETF history (Yahoo total-return prices, older index funds before each ETF launched).

Protocol, fixed before looking at results:
  * Design years 1990-2012. Every variant tried there is counted (for the Deflated Sharpe Ratio).
  * Each family's variant is picked on design years only, then run ONCE on 2013-today (the holdout).
  * Signals use closes up to day t; trades happen at the NEXT close (lag 1) unless the rule is a calendar rule
    known in advance (turn of month), which can trade at the close with a market-on-close order.
  * Costs 5 bp per side on every trade (3x also reported). Idle cash earns the 3-month T-bill rate.
    Short positions pay 0.5%/yr borrow; borrowing (leverage) costs T-bill + 1.5%.
  * Sharpe is on returns above the T-bill rate. "Edge" means: holdout Sharpe above zero with PSR >= 95%.

Run:  python tools/edge_research.py            (writes reports/edge_research.md)
"""
import math
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lab import edge, marketdata as md  # noqa: E402
from lab.research import *  # noqa: E402,F401,F403
from lab.research import DESIGN, HOLD, COST, SECTORS, MULTI, OTHER  # noqa: E402


TRIALS = []  # (family, variant, design sharpe) for every variant run on design years


def trial(fam, name, r, cash):
    s = stats(r, cash, *DESIGN)
    TRIALS.append((fam, name, s["sharpe"] if s else float("nan")))
    return s


# ---------------------------------------------------------------- strategies (each returns target weights)

def main():
    P, cash = load()
    out, fams, fam_rules = [], {}, {}

    def family(fam, variants):
        """variants: {name: (weights DataFrame, lag)}. Pick on design Sharpe, then run the holdout once."""
        best, res = None, {}
        for name, (W, lag) in variants.items():
            r, turn = simulate(P, cash, W, lag=lag)
            s = trial(fam, name, r, cash)
            res[name] = (r, turn, W, lag)
            if s and (best is None or s["sharpe"] > best[1]["sharpe"]):
                best = (name, s)
        name = best[0]
        r, turn, W, lag = res[name]
        h = stats(r, cash, *HOLD)
        r3, _ = simulate(P, cash, W, lag=lag, cost=COST * 3)
        h3 = stats(r3, cash, *HOLD)
        fam_rules[fam] = (W, lag)
        d3 = stats(r3, cash, *DESIGN)
        fams[fam] = {"pick": name, "design": best[1], "design3x": d3, "hold": h, "hold3x": h3, "r": r, "turn": turn, "W": W, "lag": lag,
                     "n_var": len(variants), "turn_yr": float(turn[HOLD[0]:].sum() / max(h["years"], 1))}

    # benchmarks (not counted as trials: nothing is chosen)
    bench = {}
    for name, wts in {"S&P 500 buy & hold": {"SPY": 1.0}, "60/40 stocks/bonds": {"SPY": 0.6, "IEF": 0.4}}.items():
        r, _ = simulate(P, cash, w_hold(P, wts), lag=0)
        bench[name] = (stats(r, cash, *DESIGN), stats(r, cash, *HOLD), r)

    family("Multi-asset trend", {f"{sg}{' vt10' if vt else ''}": (w_trend(P, cash, MULTI, sg, vt), 1)
                                 for sg in ("12m", "blend", "sma10") for vt in (None, 0.10)})
    family("Dual momentum", {"12m": (w_gem(P, cash), 1), "6m": (w_gem(P, cash, days=126), 1)})
    family("Risk parity + trend (SPY/TLT/GLD)", {f"{sg}": (w_trend(P, cash, ["SPY", "TLT", "GLD"], sg), 1) for sg in ("12m", "sma10")})
    family("Vol-managed S&P", {f"t{int(t * 100)} w{w}": (w_volman(P, target=t, win=w), 1) for t in (0.10, 0.15) for w in (21, 63)})
    family("Turn of month (S&P)", {f"-{b}..+{a}": (w_tom(P, before=b, after=a), 0) for b, a in ((1, 3), (2, 3), (1, 4))})
    family("RSI(2) pullbacks (S&P)", {f"<{e}": (w_rsi2(P, entry=e), 1) for e in (5, 10)})
    family("Sector momentum", {f"top{k}": (w_sector_mom(P, cash, top=k), 1) for k in (3, 4)})

    # statistical arbitrage: pick the 4 most cointegrated sector pairs on design years, trade them on the holdout
    cands = []
    for i, a in enumerate(SECTORS):
        for b in SECTORS[i + 1:]:
            beta, pv, _ = pairs_design(P, a, b, "1999-01-01", DESIGN[1])
            cands.append((pv, a, b, beta))
    cands.sort()
    pw = None
    for pv, a, b, beta in cands[:4]:
        W = w_pairs(P, a, b, beta) / 4
        pw = W if pw is None else pw.add(W, fill_value=0.0)
    pairs_names = ", ".join(f"{a}/{b}" for _, a, b, _ in cands[:4])
    TRIALS.extend(("Sector pairs", f"{a}/{b} adf", float("nan")) for _, a, b, _ in cands[4:])  # each pair screened counts
    family("Sector pairs (stat arb)", {"top4": (pw, 1)})

    on_d, in_d = overnight(*DESIGN)
    on_h, in_h = overnight(*HOLD)
    TRIALS.append(("Overnight", "close->open", float(on_d.mean() / on_d.std() * math.sqrt(252))))

    n_trials = len(TRIALS)
    L = ["# Edge research on real ETF history", "",
         f"Design years {DESIGN[0][:4]}-{DESIGN[1][:4]}, holdout {HOLD[0][:4]}-{str(P.index[-1].date())} (never used to choose anything).",
         f"Costs {COST * 1e4:.0f} bp per side, next-close execution, idle cash earns T-bills. Variants tried on design years: {n_trials}.", "",
         "## Benchmarks", ""]
    for name, (sd, sh, _) in bench.items():
        L += [f"- **{name}**  design: {fmt(sd)}", f"  - holdout: {fmt(sh)}"]
    L += ["", "## Families (variant chosen on design years only)", "",
          "| Family | Pick | Holdout %/yr | Sharpe | Worst drop | PSR | 3x costs Sharpe | Turnover/yr | Design Sharpe |",
          "|---|---|---|---|---|---|---|---|---|"]
    for fam, f in fams.items():
        h, h3 = f["hold"], f["hold3x"]
        L.append(f"| {fam} | {f['pick']} | {h['cagr'] * 100:+.1f}% | {h['sharpe']:+.2f} | {h['mdd'] * 100:.0f}% | {h['psr'] * 100:.0f}% | "
                 f"{h3['sharpe']:+.2f} | {f['turn_yr']:.1f}x | {f['design']['sharpe']:+.2f} |")
    on_ex = on_h.values - cash[on_h.index].values
    L += [f"| Overnight drift (S&P) | close->open, 1bp/side | {((1 + on_h).prod() ** (252 / len(on_h)) - 1) * 100:+.1f}% | "
          f"{on_ex.mean() / on_ex.std() * math.sqrt(252):+.2f} | | {edge.psr(list(on_ex)) * 100:.0f}% | | 504x | |"]
    L += ["", f"Pairs traded: {pairs_names} (most cointegrated on 1999-2012).", ""]
    fams["_bench"] = bench
    L += analyze(P, cash, fams, bench, n_trials)
    return P, cash, fams, L, n_trials


def analyze(P, cash, fams, bench, n_trials):
    mkt = bench["S&P 500 buy & hold"][2]
    names = [f for f in fams if not f.startswith("_")]
    L = ["## Does it add anything the S&P does not? (alpha against the S&P, Newey-West t)", "",
         "| Family | Design alpha | t | Holdout alpha | t | Beta (holdout) |", "|---|---|---|---|---|---|"]
    for f in names:
        ad, _, td = alpha(fams[f]["r"], cash, mkt, *DESIGN)
        ah, bh, th = alpha(fams[f]["r"], cash, mkt, *HOLD)
        fams[f]["alpha"] = (ad, td, ah, th, bh)
        L.append(f"| {f} | {ad * 100:+.1f}%/yr | {td:+.1f} | {ah * 100:+.1f}%/yr | {th:+.1f} | {bh:.2f} |")

    # Same rules, other markets, holdout years: the rules were never tuned on these
    L += ["", "## Same rule, other markets (holdout years, rule unchanged)", "",
          "| Rule | " + " | ".join(OTHER) + " |", "|---|" + "---|" * len(OTHER)]
    for f, fn in (("Vol-managed S&P", lambda s: w_volman(P, s, target=0.10, win=63)),
                  ("Turn of month (S&P)", lambda s: w_tom(P, s, before=2, after=3)),
                  ("RSI(2) pullbacks (S&P)", lambda s: w_rsi2(P, s, entry=10))):
        cells = []
        for s_ in OTHER:
            r, _ = simulate(P, cash, fn(s_), lag=fams[f]["lag"])
            st_ = stats(r, cash, *HOLD)
            bh_, _ = simulate(P, cash, w_hold(P, {s_: 1.0}), lag=0)
            a_, b_, t_ = alpha(r, cash, bh_, *HOLD)
            cells.append(f"Sharpe {st_['sharpe']:+.2f}, alpha {a_ * 100:+.1f}% (t {t_:+.1f})")
        L.append(f"| {f} | " + " | ".join(cells) + " |")

    # Correlations on the holdout
    L += ["", "## Correlation of daily returns (holdout)", ""]
    R = pd.DataFrame({f: fams[f]["r"] for f in names})[HOLD[0]:]
    R["S&P"] = mkt[HOLD[0]:]
    L += ["```", R.corr().round(2).to_string(), "```", ""]

    # Ensemble chosen by DESIGN-year rules only: design PSR >= 95% and still positive Sharpe at 3x costs
    keep = [f for f in names if fams[f]["design"]["psr"] >= 0.95 and fams[f]["design3x"]["sharpe"] > 0]
    vols = {f: fams[f]["r"][DESIGN[0]:DESIGN[1]].std() for f in keep}
    wts = {f: (1 / vols[f]) / sum(1 / v for v in vols.values()) for f in keep}
    ens = sum(fams[f]["r"] * wts[f] for f in keep)
    d, h = stats(ens, cash, *DESIGN), stats(ens, cash, *HOLD)
    a_, b_, t_ = alpha(ens, cash, mkt, *HOLD)
    sp = bench["S&P 500 buy & hold"][1]
    risk_matched = (h["sharpe"] * sp["vol"]) + float(cash[HOLD[0]:].mean() * 252)
    fams["_ensemble"] = {"keep": keep, "wts": wts, "r": ens, "design": d, "hold": h, "alpha": (a_, b_, t_)}
    L += ["## Combination picked by design-year rules", "",
          "Rule (set before the holdout): keep every family whose design-year PSR is at least 95% and whose Sharpe is still "
          "positive at 3x costs; weight them so each carries the same design-year risk.", ""]
    L += [f"- {f}: {wts[f] * 100:.0f}% of capital" for f in keep]
    L += ["", f"- Design: {fmt(d)}", f"- **Holdout: {fmt(h)}**",
          f"- Holdout alpha vs S&P {a_ * 100:+.1f}%/yr (t {t_:+.1f}), beta {b_:.2f}",
          f"- Deflated Sharpe on holdout (best of {len(names) + 1} families tried there): "
          f"{edge.dsr(list(h['ex']), len(names) + 1) * 100:.0f}%",
          f"- At the S&P's risk level ({sp['vol'] * 100:.0f}% vol) this Sharpe would earn about {risk_matched * 100:.1f}%/yr "
          f"(S&P: {sp['cagr'] * 100:.1f}%/yr) - needs leverage, shown only to compare like with like.", ""]
    return L


if __name__ == "__main__":
    P, cash, fams, L, n = main()
    txt = "\n".join(L)
    print(txt)
    os.makedirs("reports", exist_ok=True)
    open(os.path.join("reports", "edge_research.md"), "w").write(txt + "\n")
