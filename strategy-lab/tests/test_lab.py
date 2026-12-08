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
        self.assertTrue(-1.5 <= r["next"] <= 1.5)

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


class FakeChat:
    """Stands in for Claude: answers each debate task with plausible canned JSON, so the whole loop can be tested offline."""
    def __init__(self):
        self.calls = []

    def __call__(self, system, user):
        import json
        tag = user.split("]")[0].split("TASK:")[1]
        self.calls.append((tag, system[:40]))
        if tag == "propose":
            return json.dumps([
                {"fam": "sma", "p": {"fast": 10, "slow": 50}, "sl": 3, "tp": 0, "short": True, "sym": 0, "hypothesis": "trend following"},
                {"fam": "bogus", "p": {}, "sl": 3, "tp": 0, "short": False, "sym": 0, "hypothesis": "malformed on purpose"},
                {"fam": "boll", "p": {"n": 20, "k": 2.0}, "sl": 2, "tp": 6, "short": True, "sym": 1, "hypothesis": "mean reversion"},
                {"fam": "mom", "p": {"n": 40, "th": 2.0}, "sl": 4, "tp": 0, "short": False, "sym": 2, "hypothesis": "momentum"}])
        if tag == "critique":
            return json.dumps([{"i": 0, "verdict": "keep", "comment": "fine"}, {"i": 1, "verdict": "kill", "comment": "fragile"}, {"i": 2, "verdict": "revise", "comment": "costs", "fix": "wider band"}])
        if tag == "revise":
            return json.dumps([{"i": 1, "action": "revise", "reply": "widened", "idea": {"fam": "boll", "p": {"n": 25, "k": 2.4}, "sl": 2, "tp": 6, "short": True, "sym": 1, "hypothesis": "wider band"}}, {"i": 2, "action": "drop", "reply": "agree"}])
        if tag == "rule":
            return json.dumps({"approve": [0, 1], "reasons": {"0": "solid", "1": "improved"}, "agenda": "explore breakout families on SYM C"})
        if tag == "reflect":
            return json.dumps({"reflection": "I over-trusted training Sharpe."})
        if tag == "coach":
            return json.dumps({"quant": ["Prefer round parameters."], "trader": ["Flag whipsaw in ranges."], "skeptic": ["Demand holdout agreement."], "riskmgr": ["Cap one symbol."], "chair": ["Reject near-duplicates."]})
        return "{}"


class Debate(unittest.TestCase):
    def test_debate_loop(self):
        from lab import debate
        d = data.synthetic(SYMS, 1500, 5)
        S = labmod.new_state(SYMS, d["dates"], {})
        lab = labmod.Lab(S, d, {}, seed=1)
        lab.research(100)
        before = len(S["strategies"])
        chat = FakeChat()
        out = debate.run_session(lab, chat, {"debate_rounds": 2})
        self.assertIsNotNone(out)
        self.assertEqual(out["approved"], 2)  # the malformed idea never reaches the queue
        self.assertEqual(len(S["strategies"]) - before, 2)
        self.assertIn("breakout", S["agenda"])
        self.assertTrue(any(s["src"] == "researcher" and "Debate-approved" in s["journal"][0]["text"] for s in S["strategies"]))
        tags = [t for t, _ in chat.calls]
        self.assertEqual(tags.count("critique"), 6)  # 3 critics x 2 rounds (the dropped idea is not re-debated)
        # playbooks only grow after outcomes arrive
        S["lesson_n"] = 5
        debate.reflect(lab, chat)
        self.assertEqual(S["playbooks"]["quant"], ["Prefer round parameters."])
        debate.reflect(lab, chat)  # nothing new: no second set of calls
        self.assertEqual([t for t, _ in chat.calls].count("coach"), 1)
        # playbook is injected into the next prompt, and the report renders
        self.assertIn("Prefer round parameters.", debate.system_prompt(lab, "quant"))
        self.assertIn("approved", debate.render_markdown(S))

    def test_bad_llm_output_is_harmless(self):
        from lab import debate
        d = data.synthetic(SYMS, 1500, 5)
        S = labmod.new_state(SYMS, d["dates"], {})
        lab = labmod.Lab(S, d, {}, seed=1)
        self.assertIsNone(debate.run_session(lab, lambda s, u: "I refuse", {}))
        def boom(s, u):
            raise RuntimeError("down")
        self.assertIsNone(debate.run_session(lab, boom, {}))
        self.assertEqual(len(S["strategies"]), 0)


class CliChat(unittest.TestCase):
    def _fake_claude(self, script):
        import stat, tempfile
        d = tempfile.mkdtemp()
        p = os.path.join(d, "claude")
        open(p, "w").write("#!/bin/sh\n" + script + "\n")
        os.chmod(p, os.stat(p).st_mode | stat.S_IEXEC)
        return d

    def test_cli_chat_roundtrip_and_flags(self):
        from lab import llm
        d = self._fake_claude('echo "ARGS: $@" ; cat > /dev/null')
        old = os.environ["PATH"]
        os.environ["PATH"] = d + ":" + old
        os.environ["ANTHROPIC_API_KEY"] = "should-not-leak"
        try:
            out = llm.make_cli_chat("sonnet")("be a quant", "hello")
        finally:
            os.environ["PATH"] = old
            del os.environ["ANTHROPIC_API_KEY"]
        for flag in ("-p", "--model sonnet", "--system-prompt be a quant", "--tools", "--no-session-persistence"):
            self.assertIn(flag, out)

    def test_expired_login_stops_debates_fast(self):
        from lab import llm, debate
        d = self._fake_claude('echo "Failed to authenticate: this login reached its time limit. Run claude auth login" >&2; exit 1')
        old = os.environ["PATH"]
        os.environ["PATH"] = d + ":" + old
        try:
            chat = llm.make_cli_chat("sonnet")
            with self.assertRaises(llm.LoginNeeded):
                chat("s", "u")
            dd = data.synthetic(SYMS, 1500, 5)
            S = labmod.new_state(SYMS, dd["dates"], {})
            lab = labmod.Lab(S, dd, {}, seed=1)
            self.assertEqual(debate.run_session(lab, chat, {}), "LIMIT")  # stops asking instead of failing every turn
            self.assertFalse(S["meta"]["claude_ok"])
            self.assertIn("sign-in expired", S["logs"]["chair"][-1]["text"])
        finally:
            os.environ["PATH"] = old

    def test_usage_limit_stops_the_session(self):
        from lab import llm, debate
        d = self._fake_claude('echo "Claude usage limit reached. Resets at 5pm" >&2; exit 1')
        old = os.environ["PATH"]
        os.environ["PATH"] = d + ":" + old
        try:
            chat = llm.make_cli_chat("sonnet")
            dd = data.synthetic(SYMS, 1500, 5)
            S = labmod.new_state(SYMS, dd["dates"], {})
            lab = labmod.Lab(S, dd, {}, seed=1)
            self.assertEqual(debate.run_session(lab, chat, {}), "LIMIT")
            self.assertIn("limit_hit", S["meta"])
        finally:
            os.environ["PATH"] = old
