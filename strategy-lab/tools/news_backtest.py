"""Does the news indicator help, and how fast do we need the data?  python tools/news_backtest.py [--csv file] [--alpaca]

For each of many random strategies: pick the best news setting (off / trade-when-tone-up / trade-when-tone-down) on the
TRAINING years only, then score it on the held-out years it never saw, against the same strategy with no news filter.
Repeated for several data delays (how many bars after publication the headline becomes usable).
With no data source it uses synthetic prices and synthetic headlines that only partly anticipate moves: a self-test
that proves the plumbing can exploit real information and loses it when the data arrives late. It says nothing about real news."""
import argparse
import os
import random
import statistics
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lab import core, data as datamod, news  # noqa: E402


def sharpe(g, c, a, b, z):
    return core.metrics(core.run(g, c, a, b, 0.0005, news=z))["sharpe"]


def experiment(dates, closes, items, delays, n=300, seed=1):
    rng = random.Random(seed)
    c = closes
    N = len(c)
    tr_end, warm = int(N * 0.6), 120
    out = {}
    genomes = [core.rand_genome(rng.choice(core.FAMS), 1, rng) for _ in range(n)]
    for d in delays:
        z = news.daily_series(items, dates, delay=d)
        base, filt, chosen = [], [], 0
        for g in genomes:
            g0 = dict(g, nf=0)
            best, bs = 0, sharpe(g0, c, warm, tr_end, None)
            for nf in (1, -1):
                s = sharpe(dict(g, nf=nf), c, warm, tr_end, z)
                if s > bs + 0.1:  # needs a clear training gain before the filter is switched on
                    best, bs = nf, s
            chosen += best != 0
            base.append(sharpe(g0, c, tr_end, N, None))
            filt.append(sharpe(dict(g, nf=best), c, tr_end, N, z))
        diff = [f - b for f, b in zip(filt, base)]
        out[d] = {"no_news": statistics.fmean(base), "with_news": statistics.fmean(filt), "gain": statistics.fmean(diff),
                  "median_gain": statistics.median(diff), "filter_on": chosen / n}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", help="date,score file (daily tone)")
    ap.add_argument("--delays", default="0,1,2,3,5")
    ap.add_argument("--n", type=int, default=300)
    ap.add_argument("--seed", type=int, default=1)
    a = ap.parse_args()
    delays = [int(x) for x in a.delays.split(",")]
    if a.csv:
        d = datamod.history()
        items = news.load_csv(a.csv)
        dates, closes, label = d["dates"], d["closes"]["SP500"], "history prices + your news file"
    else:
        d = datamod.synthetic(["SPY"], 2500, a.seed)
        dates, closes = d["dates"], d["closes"]["SPY"]
        items = news.synthetic(dates, closes, random.Random(a.seed))
        label = "SYNTHETIC self-test (prices and headlines are made up)"
    print(f"Data: {label}; {len(dates)} bars; {len(items)} headlines; {a.n} random strategies")
    print(f"{'delay':>6} {'no news':>9} {'with news':>10} {'gain':>8} {'median gain':>12} {'filter used':>12}")
    for dl, r in experiment(dates, closes, items, delays, a.n, a.seed).items():
        print(f"{dl:>6} {r['no_news']:>9.2f} {r['with_news']:>10.2f} {r['gain']:>+8.2f} {r['median_gain']:>+12.2f} {r['filter_on']:>11.0%}")
    print("Sharpe is on the held-out last 40% of bars. 'delay' = bars between publication and when we can use the headline.")


if __name__ == "__main__":
    main()
