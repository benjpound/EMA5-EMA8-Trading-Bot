"""The agent pipeline: Hunter, Evolver, Researcher (Claude), Backtester, Critic, Risk Officer,
Forward Tester and Archivist. All state lives in one JSON-serialisable dict so a scheduled job
can load it, advance it, and save it.
"""
import math
import random
import threading
import time
from . import core
from .core import FAMS, FNAME, SPEC, label, near

AGENTS = ["scout", "hunter", "evolver", "researcher", "backtester", "critic", "risk", "forward", "brain", "quant", "trader", "skeptic", "riskmgr", "chair", "coach"]
DEFAULTS = {"fee_bps": 5, "fwd_bars": 120, "max_forward": 10, "max_promoted": 12, "research_batch": 250,
            "min_train_trades": 15, "evolve": True, "gate_sharpe": 0.5, "critic_oos_sharpe": 0.25, "stale_graveyard": 300}


def new_state(symbols, dates, cfg):
    n = len(dates)
    t_end = int(n * 0.65)
    h_end = n  # holdout runs from train end to the last bar available at start
    return {
        "meta": {"symbols": symbols, "created": dates[-1], "train_end": dates[t_end - 1], "hold_end": dates[h_end - 1],
                 "last_date": dates[-1]},
        "strategies": [], "next_id": 1, "trials": 0,
        "fam": {f: {"tried": 0, "is_pass": 0, "crit": 0, "prom": 0, "ret": 0, "is_sum": 0.0, "fwd_sum": 0.0, "fwd_n": 0} for f in FAMS},
        "reasons": {}, "lessons": [], "graveyard": [], "decay": [], "book": [], "logs": {a: [] for a in AGENTS},
        "runs": 0, "elite": [],
    }


class Lab:
    def __init__(self, state, data, cfg, seed):
        self.S, self.cfg = state, {**DEFAULTS, **cfg}
        self.dates, self.closes = data["dates"], data["closes"]
        self.symbols = state["meta"]["symbols"]
        self.c = [self.closes[s] for s in self.symbols]
        self.idx = {d: i for i, d in enumerate(self.dates)}
        m = state["meta"]
        self.train_end = self.idx[m["train_end"]] + 1
        self.hold_end = self.idx[m["hold_end"]] + 1
        self.warm = max(30, min(120, self.train_end // 6))
        self.fee = self.cfg["fee_bps"] / 10000
        self.rng = random.Random(seed)
        self.today = self.dates[-1]
        self.by_id = {s["id"]: s for s in state["strategies"]}
        self.news = data.get("news")
        for f in FAMS:  # states created before a family existed
            state["fam"].setdefault(f, {"tried": 0, "is_pass": 0, "crit": 0, "prom": 0, "ret": 0, "is_sum": 0.0, "fwd_sum": 0.0, "fwd_n": 0})
        self._regime = {}  # {symbol: z-series aligned to dates} or None
        self._rc = {}  # cached return series of active strategies for the portfolio check (one Lab per bar set)
        self.lock = threading.RLock()
        self.save = None  # set by the runner: a function that writes the state file, so the UI sees work live
        self._saved_at = 0.0

    # ---------- helpers ----------
    def log(self, agent, text, kind="info"):
        with self.lock:
            L = self.S["logs"].setdefault(agent, [])
            L.append({"d": self.today, "text": text, "kind": kind, "t": round(time.time(), 1)})
            del L[:-150]
        self.maybe_save()

    def activity(self, agent, text):
        """What this agent is doing right now (text=None when it stops). Shown live in the city."""
        with self.lock:
            self.S.setdefault("act", {})[agent] = {"text": text, "t": round(time.time(), 1)}
        self.maybe_save()

    def maybe_save(self, every=2.0):
        if self.save and time.time() - self._saved_at > every:
            self._saved_at = time.time()
            try:
                with self.lock:
                    self.save()
            except Exception:
                pass

    def lab_label(self, s):
        return label(s, self.symbols)

    def ev(self, g, start, end, fee=None):
        nw = self.news.get(self.symbols[g["sym"]]) if (self.news and g.get("nf")) else None
        rg = self.regime(g["sym"]) if g["fam"] == "reg" else None
        return core.run(g, self.c[g["sym"]], start, end, self.fee if fee is None else fee, news=nw, regime=rg)

    def regime(self, k):
        """Storm probability for symbol k: Markov model fitted on the training bars only, filtered forward."""
        if k not in self._regime:
            from . import regime as regmod
            self._regime[k] = regmod.storm_prob(self.c[k], self.train_end, key=self.symbols[k])
        return self._regime[k]

    def hurdle(self):
        # Gate to reach the Critic. Deliberately modest: luck at the training stage is handled by the holdout,
        # jitter, cost and forward tests, not by an ever-rising training bar (which stops evolution on real data).
        return min(0.8, self.cfg["gate_sharpe"] + 0.05 * math.log(1 + self.S["trials"] / 1000))

    def add_elite(self, s):
        """Keep the 40 best training results (passed or not) as the breeding population."""
        E = self.S.setdefault("elite", [])
        g = core.genome_of(s)
        if any(near(g, e["g"]) for e in E):
            return
        E.append({"g": g, "sh": s["is"]["sharpe"], "gen": s["gen"], "id": s["id"]})
        E.sort(key=lambda e: -e["sh"])
        del E[40:]

    def active(self):
        return [s for s in self.S["strategies"] if s["stage"] in ("forward", "promoted")]

    def fam_weights(self):
        if not self.cfg["evolve"]:
            return [1 / len(FAMS)] * len(FAMS)
        w = []
        for f in FAMS:
            x = self.S["fam"][f]
            succ = x["crit"] + 2 * x["prom"] - 0.5 * x["ret"]
            w.append(0.3 + (succ + 1) / (x["tried"] + 5) * 10)
        t = sum(w)
        return [0.12 + 0.4 * v / t for v in w]

    def pick_fam(self):
        w = self.fam_weights()
        r = self.rng.random() * sum(w)
        for f, v in zip(FAMS, w):
            r -= v
            if r <= 0:
                return f
        return FAMS[0]

    def in_graveyard(self, g):
        S = self.S
        dead = [self.by_id[i] for i in S["graveyard"] if i in self.by_id]
        live = [s for s in S["strategies"] if s["stage"] != "rejected"]
        recent_rej = [s for s in S["strategies"] if s["stage"] == "rejected"][-200:]
        return any(near(g, b) for b in dead + live + recent_rej)

    def bump(self, s, key):
        d = self.S.setdefault("src", {}).setdefault(s["src"], {"tried": 0, "is_pass": 0, "crit": 0, "fwd": 0, "prom": 0, "ret": 0})
        d[key] += 1

    def journal(self, s, text):
        s["journal"].append({"d": self.today, "text": text})
        del s["journal"][:-12]

    def add(self, g, src, parent, note):
        S = self.S
        s = {**g, "id": f"S-{S['next_id']:04d}", "gen": (parent["gen"] + 1) if parent else 1,
             "parent": parent["id"] if parent else None, "src": src, "stage": "queued", "journal": [],
             "born": self.today}
        S["next_id"] += 1
        S["strategies"].append(s)
        self.by_id[s["id"]] = s
        self.journal(s, f"Proposed by {src}: {note}")
        self.log(src, f"{s['id']} {self.lab_label(s)} · {note}")
        return s

    def reject(self, s, by, why, short):
        s["stage"], s["by"], s["why"] = "rejected", by, why
        s["failed_at"] = s.get("gate", 0) + 1  # the station (1-9) that turned it away
        self.S["reasons"][short] = self.S["reasons"].get(short, 0) + 1
        self.journal(s, f"Rejected by {by}: {why}")

    # ---------- proposers ----------
    def pool(self):
        return [s for s in self.S["strategies"] if s.get("passed_is") and s["stage"] not in ("retired", "queued")]

    @staticmethod
    def score(s):
        v = 1.5 if s["stage"] == "promoted" else 0.0
        v += s["oos"]["sharpe"] if s.get("oos") else s["is"]["sharpe"] * 0.5
        if s.get("fwd") and s["fwd"]["n"] > 10:
            v += s["fwd"]["sharpe"]
        return v

    def hunter(self):
        fam = self.pick_fam()
        g = core.rand_genome(fam, len(self.symbols), self.rng)
        if self.news and self.rng.random() < 0.5:
            g["nf"] = self.rng.choice([1, -1])
        if self.in_graveyard(g):
            return
        w = self.fam_weights()
        self.add(g, "hunter", None, f"fresh {FNAME[fam]} idea (family odds {w[FAMS.index(fam)] / sum(w):.0%})")

    def evolver(self):
        E = self.S.get("elite", [])
        if len(E) < 2:
            return self.hunter()
        best = None
        for _ in range(3):
            c = self.rng.choice(E)
            if best is None or c["sh"] > best["sh"]:
                best = c
        mates = [x for x in E if x is not best and x["g"]["fam"] == best["g"]["fam"] and x["g"]["sym"] == best["g"]["sym"]]
        if mates and self.rng.random() < 0.25:
            m = self.rng.choice(mates)
            child = core.genome_of(best["g"])
            for k in child["p"]:
                child["p"][k] = (best["g"]["p"][k] + m["g"]["p"][k]) / 2
            child["sl"] = (best["g"]["sl"] + m["g"]["sl"]) / 2
            core.fix(child, self.rng)
            note = f"crossed {best['id']} with {m['id']}"
        else:
            child = core.mutate(best["g"], 0.25, self.rng)
            note = f"mutated {best['id']} (gen {best['gen']}, training Sharpe {best['sh']:.2f})"
        if self.news and self.rng.random() < 0.15:
            child["nf"] = self.rng.choice([0, 1, -1])
            note += " (news filter " + {0: "off", 1: "up", -1: "down"}[child["nf"]] + ")"
        if self.in_graveyard(child):
            return
        self.add(child, "evolver", best, note)

    def validate_idea(self, o):
        """Turn an untrusted idea dict (from an LLM) into a clean genome, or None."""
        try:
            fam = o["fam"]
            if fam not in FAMS:
                return None
            p = {k: float(o["p"][k]) for k in SPEC[fam]}
            return core.fix({"fam": fam, "p": p, "sl": float(o.get("sl", 3)), "tp": max(0.0, float(o.get("tp", 0))),
                             "short": bool(o.get("short", False)), "tf": int(bool(o.get("tf"))), "vt": o.get("vt", 0), "nf": int(o.get("nf", 0) or 0) if self.news else 0,
                             "sym": int(clamp_int(o.get("sym", 0), 0, len(self.symbols) - 1))}, self.rng)
        except Exception:
            return None

    def submit_ideas(self, ideas, src="researcher", note_fn=None):
        """Queue validated ideas from an LLM agent. note_fn(i, idea) -> journal note."""
        added = skipped = 0
        for i, o in enumerate(ideas[:5]):
            g = self.validate_idea(o)
            if g is None or self.in_graveyard(g):
                skipped += 1
                continue
            note = note_fn(i, o) if note_fn else "Claude hypothesis: " + str(o.get("hypothesis", "no reason given"))[:160]
            self.add(g, src, None, note)
            added += 1
        self.log(src, f"Submitted {added} hypotheses, discarded {skipped}.", "ok" if added else "bad")
        return added

    # ---------- evaluators ----------
    def backtest(self, s):
        s["gate"] = 1
        self.activity("backtester", f"running {s['id']} ({self.lab_label(s)}) on training data")
        f = self.S["fam"][s["fam"]]
        f["tried"] += 1
        self.bump(s, "tried")
        self.S["trials"] += 1
        m = core.metrics(self.ev(s, self.warm, self.train_end))
        s["is"] = m
        if m["trades"] >= self.cfg["min_train_trades"] and m["sharpe"] > 0:
            self.add_elite(s)
        h = self.hurdle()
        if m["trades"] < self.cfg["min_train_trades"]:
            return self.reject(s, "backtester", f"only {m['trades']} trades on training data", "too few trades")
        if m["sharpe"] < h or m["ret"] <= 0:
            return self.reject(s, "backtester", f"training Sharpe {m['sharpe']:.2f} below hurdle {h:.2f}", "below Sharpe hurdle")
        s["passed_is"] = True
        s["gate"] = 2
        f["is_pass"] += 1
        self.bump(s, "is_pass")
        s["stage"] = "tested"
        self.journal(s, f"Training: Sharpe {m['sharpe']:.2f}, return {m['ret']:.1%}, DD {m['dd']:.1%}, {m['trades']} trades.")
        self.log("backtester", f"{s['id']} passed training: Sharpe {m['sharpe']:.2f}, {m['trades']} trades.", "ok")

    def critic(self, s):
        self.activity("critic", f"trying to break {s['id']} ({self.lab_label(s)}): holdout, walk-forward, Monte Carlo, nudges, costs")
        oos = core.metrics(self.ev(s, self.train_end, self.hold_end))
        s["oos"] = oos
        if oos["trades"] < 4 or oos["ret"] <= 0 or oos["sharpe"] < self.cfg["critic_oos_sharpe"]:
            self.log("critic", f"{s['id']} holdout: Sharpe {oos['sharpe']:.2f} vs {s['is']['sharpe']:.2f} in training. FAIL", "bad")
            return self.reject(s, "critic", f"holdout Sharpe {oos['sharpe']:.2f}, return {oos['ret']:.1%}, {oos['trades']} trades", "failed holdout")
        s["gate"] = 3
        # walk-forward: it has to keep working as the window moves forward (4 consecutive slices, train + holdout)
        full = self.ev(s, self.warm, self.hold_end)
        rets, k = full["rets"], 4
        step = len(rets) // k
        slices = [rets[i * step:(i + 1) * step if i < k - 1 else len(rets)] for i in range(k)]
        pos = sum(1 for sl in slices if sl and math.prod(1 + x for x in sl) > 1)
        s["wf"] = pos
        if pos < 3:
            self.log("critic", f"{s['id']} walk-forward: profitable in only {pos} of {k} windows. FAIL", "bad")
            return self.reject(s, "critic", f"walk-forward: profitable in only {pos} of {k} windows", "failed walk-forward")
        s["gate"] = 4
        # Monte Carlo: shuffle the daily returns (in 5-day blocks) and look at how deep the drawdown can get
        blocks = [rets[i:i + 5] for i in range(0, len(rets), 5)]
        dds = []
        for _ in range(60):
            self.rng.shuffle(blocks)
            e = pk = 1.0
            d = 0.0
            for b in blocks:
                for x in b:
                    e *= 1 + x
                    pk = max(pk, e)
                    d = max(d, 1 - e / pk)
            dds.append(d)
        dds.sort()
        mc = dds[int(len(dds) * 0.95) - 1]
        s["mc_dd"] = round(mc, 3)
        if mc > 0.40:
            self.log("critic", f"{s['id']} Monte Carlo: bad-luck drawdown {mc:.0%}. FAIL", "bad")
            return self.reject(s, "critic", f"Monte Carlo: 95th percentile drawdown {mc:.0%}", "Monte Carlo drawdown")
        s["gate"] = 5
        v = sorted(core.metrics(self.ev(core.mutate(s, 0.15, self.rng), self.warm, self.train_end))["sharpe"] for _ in range(6))
        med = (v[2] + v[3]) / 2
        s["jitter"] = round(med, 3)
        if med < max(0.3, 0.5 * s["is"]["sharpe"]):
            self.log("critic", f"{s['id']} jitter: median Sharpe {med:.2f} vs {s['is']['sharpe']:.2f}. FAIL", "bad")
            return self.reject(s, "critic", f"±15% parameter jitter drops median Sharpe to {med:.2f}", "fragile to parameters")
        s["gate"] = 6
        hc = core.metrics(self.ev(s, self.warm, self.train_end, self.fee * 3))
        if hc["sharpe"] <= 0 or hc["ret"] <= 0:
            self.log("critic", f"{s['id']} 3x costs: Sharpe {hc['sharpe']:.2f}. FAIL", "bad")
            return self.reject(s, "critic", f"at 3x costs Sharpe falls to {hc['sharpe']:.2f}", "dies under costs")
        s["stage"] = "challenged"
        s["gate"] = 7
        self.S["fam"][s["fam"]]["crit"] += 1
        self.bump(s, "crit")
        self.journal(s, f"Survived the Critic: holdout {oos['sharpe']:.2f}, jitter {med:.2f}, costs {hc['sharpe']:.2f}.")
        self.log("critic", f"{s['id']} survived all three challenges.", "ok")

    def portfolio_fit(self, s, act):
        """The portfolio question: does this make the book better? Returns a reason to refuse, or None.
        (1) Over training and holdout it must be close to uncorrelated with the strategies already running.
        (2) Against simply holding its own symbol it must add something: a better Sharpe in a 50/50 blend, or a
            positive Sharpe with less than half the drawdown. A strategy that only dilutes returns is refused."""
        try:
            a, b = self.warm, self.hold_end
            r = self.ev(s, a, b)["rets"]
            c = self.c[s["sym"]]
            bh = [c[i] / c[i - 1] - 1 for i in range(max(a, 1), b)]
            if len(r) != len(bh) or len(r) < 100:
                return None
            def sh(x):
                m = sum(x) / len(x)
                v = sum((y - m) ** 2 for y in x) / max(1, len(x) - 1)
                return m / math.sqrt(v) * math.sqrt(252) if v > 1e-14 else 0.0
            def dd(x):
                e = pk = 1.0
                d = 0.0
                for y in x:
                    e *= 1 + y
                    pk = max(pk, e)
                    d = max(d, 1 - e / pk)
                return d
            def corr(x, y):
                mx, my = sum(x) / len(x), sum(y) / len(y)
                sx = math.sqrt(sum((p - mx) ** 2 for p in x))
                sy = math.sqrt(sum((q - my) ** 2 for q in y))
                return sum((p - mx) * (q - my) for p, q in zip(x, y)) / (sx * sy) if sx > 0 and sy > 0 else 0.0
            for o in act:
                key = (o["id"], a, b)
                if key not in self._rc:
                    self._rc[key] = self.ev(o, a, b)["rets"]
                ro = self._rc[key]
                if len(ro) == len(r) and abs(corr(r, ro)) > 0.85:
                    return f"returns {corr(r, ro):+.2f} correlated with {o['id']}"
            blend = [0.5 * x + 0.5 * y for x, y in zip(r, bh)]
            if sh(blend) >= sh(bh) or (sh(r) > 0.3 and dd(r) < 0.5 * dd(bh)):
                return None
            return f"50/50 blend with holding {self.symbols[s['sym']]} gives Sharpe {sh(blend):.2f} vs {sh(bh):.2f}, drawdown {dd(r):.0%} vs {dd(bh):.0%}"
        except Exception:
            return None

    def risk(self, s):
        self.activity("risk", f"portfolio check on {s['id']} ({self.lab_label(s)}): crowding and drawdown")
        act = self.active()
        dup = next((a for a in act if near(s, a)), None)
        if dup:
            self.log("risk", f"{s['id']} crowds {dup['id']}.", "bad")
            return self.reject(s, "risk", f"crowded: near-identical to {dup['id']}", "crowding")
        why = self.portfolio_fit(s, act)
        if why:
            self.log("risk", f"{s['id']} does not improve the portfolio: {why}.", "bad")
            return self.reject(s, "risk", f"does not improve the portfolio: {why}", "adds nothing to the portfolio")
        if s["is"]["dd"] > 0.30 or s["oos"]["dd"] > 0.20:
            self.log("risk", f"{s['id']} drawdown too deep.", "bad")
            return self.reject(s, "risk", f"drawdown too deep ({s['is']['dd']:.1%} / {s['oos']['dd']:.1%})", "drawdown too deep")
        if len([a for a in act if a["stage"] == "forward"]) >= self.cfg["max_forward"]:
            return  # wait for capacity
        s["stage"] = "forward"
        s["gate"] = 8
        s["entry_date"] = self.today
        s["fwd_from"] = len(self.dates)  # first bar that did not exist yet
        self.S["fam"][s["fam"]]["fwd"] = self.S["fam"][s["fam"]].get("fwd", 0) + 1
        self.bump(s, "fwd")
        self.journal(s, f"Approved. True forward test starts after {self.today}.")
        self.log("risk", f"{s['id']} approved for forward test.", "ok")

    def lesson(self, text):
        self.S["lesson_n"] = self.S.get("lesson_n", 0) + 1
        self.S["lessons"].append({"d": self.today, "text": text})
        del self.S["lessons"][:-200]
        self.log("brain", text, "lesson")

    def retire(self, s, why):
        self.log("forward", f"{s['id']} {self.lab_label(s)} retired: {why}.", "bad")
        was_fwd = s["stage"] == "forward"
        s["stage"] = "retired"
        self.S["graveyard"].append(s["id"])
        f = self.S["fam"][s["fam"]]
        f["ret"] += 1
        self.bump(s, "ret")
        fw = s.get("fwd") or {"sharpe": 0.0}
        if was_fwd:
            f["is_sum"] += s["is"]["sharpe"]
            f["fwd_sum"] += fw["sharpe"]
            f["fwd_n"] += 1
            self.S["decay"].append(round(s["is"]["sharpe"] - fw["sharpe"], 3))
        self.journal(s, f"Retired: {why}")
        over = s["is"]["sharpe"] - fw["sharpe"]
        self.lesson(f"{s['id']} {self.lab_label(s)} retired. Sharpe {s['is']['sharpe']:.2f} training, "
                    f"{s['oos']['sharpe']:.2f} holdout, {fw['sharpe']:.2f} on fresh bars. {why}."
                    + (" Likely overfit; avoid this neighbourhood." if over > 1 else ""))

    def forward_update(self):
        """Advance every forward/promoted strategy over the real bars that arrived since it entered."""
        n = len(self.dates)
        # the promoted book records one entry per NEW bar, so runs that skip bars (a weekend, or a replay stepping 10 bars) lose nothing
        last_i = self.idx.get(self.S["book"][-1][0], n - 2) if self.S["book"] else n - 2
        k = n - 1 - last_i
        sums, cnts = [0.0] * max(k, 0), [0] * max(k, 0)
        self.activity("forward", f"paper trading {len([x for x in self.S['strategies'] if x['stage'] in ('forward', 'promoted')])} strategies on the bars up to {self.today}")
        for s in self.S["strategies"]:
            if s["stage"] not in ("forward", "promoted"):
                continue
            r = self.ev(s, s["fwd_from"], n)
            m = core.metrics(r)
            s["fwd"], s["next"] = m, r["next"]
            eq = r["eqs"]
            step = max(1, len(eq) // 300)
            s["curve"] = [round(e, 4) for e in eq[::step]] + ([round(eq[-1], 4)] if eq and (len(eq) - 1) % step else [])
            if not m["n"]:
                continue
            if s["stage"] == "promoted":
                rr = r["rets"][-k:] if k > 0 else []
                for j, x in enumerate(rr):
                    sums[k - len(rr) + j] += x
                    cnts[k - len(rr) + j] += 1
            if s["stage"] == "forward":
                if m["n"] >= 10 and m["dd"] > 0.12:
                    self.retire(s, f"drawdown breach {m['dd']:.1%} after {m['n']} fresh bars")
                elif m["n"] >= self.cfg["fwd_bars"] and m["trades"] < 3:
                    # not enough trades to judge: keep watching, up to 3x the normal paper test
                    if m["n"] >= 3 * self.cfg["fwd_bars"]:
                        self.retire(s, f"hardly traded on fresh bars ({m['trades']} trades in {m['n']} bars), so it cannot be judged")
                elif m["n"] >= self.cfg["fwd_bars"]:
                    if m["ret"] > 0 and m["sharpe"] > 0.3 and len([a for a in self.active() if a["stage"] == "promoted"]) < self.cfg["max_promoted"]:
                        s["stage"] = "promoted"
                        s["gate"] = 9
                        f = self.S["fam"][s["fam"]]
                        f["prom"] += 1
                        self.bump(s, "prom")
                        f["is_sum"] += s["is"]["sharpe"]
                        f["fwd_sum"] += m["sharpe"]
                        f["fwd_n"] += 1
                        self.S["decay"].append(round(s["is"]["sharpe"] - m["sharpe"], 3))
                        self.journal(s, f"Promoted after {m['n']} real fresh bars: Sharpe {m['sharpe']:.2f}, return {m['ret']:.1%}.")
                        self.log("forward", f"{s['id']} {self.lab_label(s)} passed {m['n']} paper bars (Sharpe {m['sharpe']:.2f}, return {m['ret']:.1%}). Promoted to the vault.", "ok")
                        self.lesson(f"{s['id']} {self.lab_label(s)} promoted: Sharpe {s['is']['sharpe']:.2f} training, {m['sharpe']:.2f} on {m['n']} real fresh bars.")
                    elif m["ret"] <= 0 or m["sharpe"] <= 0.3:
                        self.retire(s, f"failed forward test (Sharpe {m['sharpe']:.2f}, return {m['ret']:.1%} over {m['n']} bars)")
            elif m["dd"] > 0.2 or (m["n"] >= 150 and m["sharpe"] < 0):
                self.retire(s, f"decayed live (drawdown {m['dd']:.1%}, Sharpe {m['sharpe']:.2f})")
        last = self.S["book"][-1][1] if self.S["book"] else 1.0
        for j in range(max(k, 0)):
            last *= 1 + (sums[j] / cnts[j] if cnts[j] else 0.0)
            self.S["book"].append([self.dates[n - k + j], round(last, 5)])
        del self.S["book"][:-3000]

    # ---------- one research cycle ----------
    def research(self, batch):
        S = self.S
        for _ in range(batch):
            if len([s for s in S["strategies"] if s["stage"] == "queued"]) < 4:
                (self.evolver() if self.cfg['evolve'] and len(self.S.get('elite', [])) >= 2 and self.rng.random() < 0.6 else self.hunter())
            for stage, fn in (("queued", self.backtest), ("tested", self.critic), ("challenged", self.risk)):
                s = next((x for x in S["strategies"] if x["stage"] == stage), None)
                if s:
                    fn(s)
        # keep the file small: only the most recent rejected strategies keep their detail
        rej = [s for s in S["strategies"] if s["stage"] == "rejected"]
        drop = set(id(s) for s in rej[:-self.cfg["stale_graveyard"]])
        if drop:
            S["strategies"] = [s for s in S["strategies"] if id(s) not in drop]
            self.by_id = {s["id"]: s for s in S["strategies"]}

    def review(self):
        S = self.S
        top = sorted(S["reasons"].items(), key=lambda kv: -kv[1])[:1]
        dec = sum(S["decay"]) / len(S["decay"]) if S["decay"] else None
        self.log("brain", f"Review {self.today}: {S['trials']} backtests, "
                 f"{len([s for s in S['strategies'] if s['stage'] == 'promoted'])} promoted, "
                 f"{len([s for s in S['strategies'] if s['stage'] == 'forward'])} in forward test."
                 + (f" Top killer: {top[0][0]} ({top[0][1]})." if top else "")
                 + (f" Backtests overstated real Sharpe by {dec:.2f} on average." if dec is not None else ""), "lesson")

    def researcher_prompt(self):
        S = self.S
        fams = "\n".join(f'- "{f}" ({FNAME[f]}): params ' + ", ".join(f"{k} in [{a},{b}]{' integer' if st >= 1 else ''}" for k, (a, b, st) in SPEC[f].items()) for f in FAMS)
        st = "\n".join(f"{f}: tried {x['tried']}, passed training {x['is_pass']}, survived critic {x['crit']}, promoted {x['prom']}, retired {x['ret']}" for f, x in S["fam"].items())
        lessons = "\n".join("- " + x["text"] for x in S["lessons"][-10:]) or "(none yet)"
        reasons = "; ".join(f"{k}: {v}" for k, v in sorted(S["reasons"].items(), key=lambda kv: -kv[1])[:5]) or "(none yet)"
        prom = "; ".join(f"{self.lab_label(s)} (train {s['is']['sharpe']:.2f}, fresh {s['fwd']['sharpe']:.2f})" for s in S["strategies"] if s["stage"] == "promoted" and s.get("fwd"))[:900] or "(none yet)"
        dead = "; ".join(self.lab_label(self.by_id[i]) for i in S["graveyard"][-8:] if i in self.by_id) or "(none yet)"
        return f"""You are the Researcher on an automated paper-trading strategy lab running on real daily ETF prices. Propose 3 to 5 new candidate strategies as hypotheses. Each will be backtested, attacked by a Critic (hidden holdout, parameter jitter, 3x costs), risk-checked and forward-tested on genuinely new bars like every other idea. You get no special treatment, so prefer ideas with a reason to work over lucky parameters.

Symbols by index: {", ".join(f"{i}={n}" for i, n in enumerate(self.symbols))}.
Strategy families:
{fams}
Each candidate also has: sl (stop loss percent 1 to 8), tp (take profit percent 3 to 20, or 0 for none), short (true to also short), sym (symbol index).

Results so far by family:
{st}
Most common rejection reasons: {reasons}
Promoted so far: {prom}
Recently retired (do not repeat these neighbourhoods): {dead}
Recent lessons from the Archivist:
{lessons}

Return ONLY a JSON array, no prose. Each element: {{"fam":string,"p":{{exactly the family's params}},"sl":number,"tp":number,"short":boolean,"sym":integer,"hypothesis":string of at most 150 characters grounded in the results above}}."""


def clamp_int(v, a, b):
    return max(a, min(b, int(round(float(v)))))
