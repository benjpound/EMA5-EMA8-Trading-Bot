"""Honest scoreboard for a finished history replay:  python tools/book_vs_market.py state/state.json
Compares the promoted book (equal weight, simulated, only fresh bars) with simply holding the S&P 500 over the same dates."""
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lab import data as datamod  # noqa: E402


def stats(eq, dates):
    r = [eq[i] / eq[i - 1] - 1 for i in range(1, len(eq))]
    m = sum(r) / len(r)
    sd = math.sqrt(sum((x - m) ** 2 for x in r) / max(1, len(r) - 1))
    pk = dd = 1.0
    dd = 0.0
    for e in eq:
        pk = max(pk, e)
        dd = max(dd, 1 - e / pk)
    yrs = len(r) / 252
    return {"cagr": eq[-1] ** (1 / yrs) - 1, "sharpe": m / sd * math.sqrt(252) if sd else 0, "maxdd": dd, "total": eq[-1] - 1, "years": yrs}


S = json.load(open(sys.argv[1] if len(sys.argv) > 1 else "state/state.json"))
full = datamod.history()
book = {d: v for d, v in S["book"]}
dates = [d for d in full["dates"] if d in book]
bk = [book[d] / book[dates[0]] for d in dates]
spx = full["closes"]["SP500"]
ix = {d: spx[i] for i, d in enumerate(full["dates"])}
bh = [ix[d] / ix[dates[0]] for d in dates]
print(f"Fresh-bar period {dates[0]} to {dates[-1]}")
for name, eq in (("Promoted book", bk), ("Buy and hold S&P 500", bh)):
    s = stats(eq, dates)
    print(f"{name:24s} CAGR {s['cagr']:+.1%}  Sharpe {s['sharpe']:.2f}  max drawdown {s['maxdd']:.1%}  total {s['total']:+.1%}")
# the portfolio question: does adding the book to an index holding help?
rb = [bk[i] / bk[i - 1] - 1 for i in range(1, len(bk))]
rh = [bh[i] / bh[i - 1] - 1 for i in range(1, len(bh))]
for w in (0.2, 0.5):
    eq, e = [1.0], 1.0
    for x, y in zip(rb, rh):
        e *= 1 + w * x + (1 - w) * y
        eq.append(e)
    st = stats(eq, dates)
    print(f"{int((1 - w) * 100)}% S&P + {int(w * 100)}% book{'':8s} CAGR {st['cagr']:+.1%}  Sharpe {st['sharpe']:.2f}  max drawdown {st['maxdd']:.1%}  total {st['total']:+.1%}")
prom = [s for s in S["strategies"] if s["stage"] == "promoted"]
print(f"{len(prom)} promoted now; fresh-bar Sharpe of each:", sorted(round(s['fwd']['sharpe'], 2) for s in prom if s.get('fwd')))
print("Ever promoted:", sum(x["prom"] for x in S["fam"].values()), "| retired:", sum(x["ret"] for x in S["fam"].values()), "| backtests:", S["trials"])
