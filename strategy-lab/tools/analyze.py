import json, math, sys, glob, os
def stats(vals):
    r = [vals[i] / vals[i-1] - 1 for i in range(1, len(vals))]
    if len(r) < 20: return None
    m = sum(r)/len(r); sd = math.sqrt(sum((x-m)**2 for x in r)/(len(r)-1)) or 1e-9
    pk, dd = vals[0], 0
    for v in vals: pk = max(pk, v); dd = max(dd, 1 - v/pk)
    yrs = len(r)/252
    return {"cagr": (vals[-1]/vals[0])**(1/yrs)-1, "sharpe": m/sd*math.sqrt(252), "dd": dd, "tot": vals[-1]/vals[0]-1}
out = {}
for f in sorted(glob.glob(sys.argv[1] + "/s*_e*.json")):
    R = json.load(open(f)); S = R["state"]; key = (R["evolve"], R["seed"])
    book = [b[1] for b in S["book"]]
    live = [i for i in range(1, len(book)) if book[i] != book[i-1]]
    bk = stats(book[live[0]-1:]) if live else None
    sp = R["closes_sp"]; bh = stats(sp)
    st = {}
    for s in S["strategies"]: st[s["stage"]] = st.get(s["stage"], 0) + 1
    prom = [s for s in S["strategies"] if s["stage"] == "promoted"]
    allp = S["fam"]
    out[key] = {"trials": S["trials"], "stages": st, "src": S.get("src", {}), "prom_now": len(prom),
                "prom_total": sum(x["prom"] for x in S["fam"].values()), "ret_total": sum(x["ret"] for x in S["fam"].values()),
                "decay": sum(S["decay"])/len(S["decay"]) if S["decay"] else None,
                "book": bk, "bh": bh, "live_days": len(live), "weights": R["snaps"][-1]["weights"] if R["snaps"] else None,
                "maxgen": max((s["gen"] for s in S["strategies"]), default=0), "secs": R["secs"],
                "fresh": [round(s["fwd"]["sharpe"], 2) for s in prom], "train": [round(s["is"]["sharpe"], 2) for s in prom],
                "prom_src": {k: sum(1 for s in prom if s["src"] == k) for k in ("hunter", "evolver")},
                "gens": sorted(s["gen"] for s in prom)}
json.dump(out and {f"{k[0]}-{k[1]}": v for k, v in out.items()}, open(sys.argv[1] + "/summary.json", "w"), indent=1)
for k, v in sorted(out.items()):
    print(("EVOLVE" if k[0] else "RANDOM"), "seed", k[1], json.dumps({a: v[a] for a in ("trials", "stages", "prom_total", "ret_total", "decay", "maxgen", "live_days", "secs", "gens")}))
    print("   src:", json.dumps(v["src"]), " weights:", v["weights"])
    print("   book:", v["book"] and {a: round(b, 3) for a, b in v["book"].items()}, " buy&hold SP500:", {a: round(b, 3) for a, b in v["bh"].items()})
    print("   promoted-now train vs fresh Sharpe:", v["train"], v["fresh"])
