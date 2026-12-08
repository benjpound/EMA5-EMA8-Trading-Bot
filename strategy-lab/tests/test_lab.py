import os, random, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lab import core, data, lab as labmod
from lab.broker import targets, plan_orders

SYMS = ["A", "B", "C", "D"]


class T(unittest.TestCase):
    def test_no_lookahead(self):
        d = data.synthetic(SYMS, 700, 1)
        c = d["closes"]["A"]
        rng = random.Random(1)
        for fam in core.FAMS:
            for _ in range(5):
                g = core.rand_genome(fam, 4, rng)
                full = core.signals(g, c)
                for cut in (300, 450, 600):
                    self.assertEqual(full[:cut], core.signals(g, c[:cut]), (fam, cut))

    def test_next_matches_signal(self):
        d = data.synthetic(SYMS, 700, 2)
        g = core.rand_genome("sma", 4, random.Random(3))
        r = core.run(g, d["closes"]["A"], 100, 700, 0.0005)
        self.assertIn(r["next"], (-1, 0, 1))

    def test_pipeline_end_to_end(self):
        """Simulates the scheduled job: days pass, bars arrive, the lab advances, state survives a JSON round trip."""
        import json
        full = data.synthetic(SYMS, 1900, 5)
        view = lambda k: {"dates": full["dates"][:k], "closes": {s: full["closes"][s][:k] for s in SYMS}}
        S = labmod.new_state(SYMS, full["dates"][:1500], {})
        labmod.Lab(S, view(1500), {}, seed=1).research(400)
        self.assertGreater(S["trials"], 100)
        self.assertFalse(any(s["stage"] == "promoted" for s in S["strategies"]))  # nothing promoted without fresh bars
        for k in range(1501, 1900, 4):
            S = json.loads(json.dumps(S))  # what the job does between runs
            lab = labmod.Lab(S, view(k), {}, seed=k)
            lab.forward_update()
            lab.research(60)
        stages = {}
        for s in S["strategies"]:
            stages[s["stage"]] = stages.get(s["stage"], 0) + 1
        print("stages after 400 simulated days:", stages, "trials", S["trials"])
        for s in S["strategies"]:
            if s["stage"] == "promoted":
                self.assertGreaterEqual(s["fwd"]["n"], 40)

    def test_targets_and_orders(self):
        strat = [{"stage": "promoted", "next": 1, "sym": 0}, {"stage": "promoted", "next": 1, "sym": 0}, {"stage": "promoted", "next": -1, "sym": 1}, {"stage": "forward", "next": 1, "sym": 2}]
        t = targets(strat, SYMS, 100000, {"A": 100.0, "B": 50.0, "C": 10.0, "D": 10.0}, sleeve=0.05)
        self.assertEqual(t, {"A": 100, "B": -100, "C": 0, "D": 0})
        o = plan_orders(t, {"A": 40, "C": 5}, {"A": 100.0, "B": 50.0, "C": 10.0, "D": 10.0})
        self.assertIn(("A", 60, "buy"), o)
        self.assertIn(("B", 100, "sell"), o)

    def test_broker_refuses_live(self):
        from lab.broker import Broker
        b = Broker("k", "s")
        b._call = lambda *a, **k: {"account_number": "123456789"}
        with self.assertRaises(RuntimeError):
            b.account()


if __name__ == "__main__":
    unittest.main()
