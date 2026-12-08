"""Walk-forward replay of the whole lab over old real history (S&P 500, Nasdaq, WTI crude, 1999-2018).
Mimics the scheduled job: bars arrive one day at a time, the lab only ever sees the past.
Needs: pip install arch   (only for this experiment; it ships the price files)
  python3 tools/historical_run.py --seed 1 --evolve 1 --out /tmp/run.json
"""
import argparse, json, os, sys, time, warnings
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
warnings.filterwarnings("ignore")
from lab import lab as labmod


def load():
    from arch.data import sp500, nasdaq, wti
    a = sp500.load()["Adj Close"]; b = nasdaq.load()["Adj Close"]; c = wti.load()["DCOILWTICO"]
    raw = {"SP500": a, "NASDAQ": b, "WTI": c[c > 0]}
    common = sorted(set.intersection(*(set(map(lambda t: t.date().isoformat(), s.dropna().index)) for s in raw.values())))
    out = {k: {} for k in raw}
    for k, s in raw.items():
        for t, v in s.dropna().items():
            out[k][t.date().isoformat()] = float(v)
    return {"dates": common, "closes": {k: [out[k][d] for d in common] for k in raw}}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=1); ap.add_argument("--evolve", type=int, default=1)
    ap.add_argument("--start", type=int, default=2500); ap.add_argument("--batch", type=int, default=80)
    ap.add_argument("--every", type=int, default=5); ap.add_argument("--days", type=int, default=0)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    full = load(); syms = list(full["closes"]); N = len(full["dates"])
    view = lambda k: {"dates": full["dates"][:k], "closes": {s: full["closes"][s][:k] for s in syms}}
    cfg = {"evolve": bool(a.evolve), "fee_bps": 5}
    S = labmod.new_state(syms, full["dates"][:a.start], cfg)
    labmod.Lab(S, view(a.start), cfg, seed=a.seed).research(400)
    end = N if not a.days else min(N, a.start + a.days)
    t0 = time.time(); snaps = []
    for k in range(a.start + 1, end + 1):
        S = json.loads(json.dumps(S)) if k % 250 == 0 else S
        lab = labmod.Lab(S, view(k), cfg, seed=a.seed * 100003 + k)
        lab.forward_update()
        if k % a.every == 0:
            lab.research(a.batch)
        if k % 100 == 0:
            st = {}
            for s in S["strategies"]:
                st[s["stage"]] = st.get(s["stage"], 0) + 1
            snaps.append({"k": k, "date": full["dates"][k - 1], "trials": S["trials"], "stages": st, "weights": [round(x, 3) for x in lab.fam_weights()]})
    res = {"seed": a.seed, "evolve": a.evolve, "secs": round(time.time() - t0), "dates": [full["dates"][a.start - 1], full["dates"][end - 1]],
           "state": S, "snaps": snaps, "start": a.start, "closes_sp": full["closes"]["SP500"][a.start - 1:end], "dates_all": full["dates"][a.start - 1:end]}
    json.dump(res, open(a.out, "w"))
    print("done", res["secs"], "s", snaps[-1] if snaps else "")


main()
