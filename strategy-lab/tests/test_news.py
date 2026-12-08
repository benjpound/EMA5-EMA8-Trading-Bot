import json, os, random, sys, tempfile, time, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lab import core, data, lab as labmod, news

SYMS = ["A", "B"]
RSS = b"""<rss><channel><item><title>Stocks surge as Fed signals easing</title><guid>g1</guid><pubDate>%s</pubDate></item>
<item><title>Bank warns of recession fears</title><guid>g2</guid><pubDate>%s</pubDate></item></channel></rss>"""


class N(unittest.TestCase):
    def test_score_sign(self):
        self.assertGreater(news.score("Stocks surge to record on strong profit growth"), 0)
        self.assertLess(news.score("Markets plunge as recession fears and bankruptcy warn"), 0)
        self.assertEqual(news.score("Company holds annual meeting"), 0)

    def test_scrape_measures_delay_and_dedups(self):
        import email.utils
        now = time.time()
        xml = RSS % (email.utils.formatdate(now - 600).encode(), email.utils.formatdate(now - 1800).encode())
        p = os.path.join(tempfile.mkdtemp(), "a.jsonl")
        r = news.collect(p, feeds=[("t", "x")], fetch=lambda u: xml)
        self.assertEqual(r["new"], 2)
        self.assertTrue(500 < r["median_delay_s"] < 1300, r)
        self.assertEqual(news.collect(p, feeds=[("t", "x")], fetch=lambda u: xml)["new"], 0)
        self.assertEqual(len(news.load_archive(p)), 2)
        self.assertEqual(news.collect(p, feeds=[("bad", "x")], fetch=lambda u: 1 / 0)["errors"], ["bad: ZeroDivisionError"])

    def test_series_is_causal_and_delay_shifts(self):
        d = data.synthetic(["A"], 400, 3)
        dates, c = d["dates"], d["closes"]["A"]
        items = news.synthetic(dates, c, random.Random(1))
        z = news.daily_series(items, dates, delay=1)
        cut = 300
        z2 = news.daily_series([r for r in items if r["pub"] < __import__("datetime").datetime.fromisoformat(dates[cut]).replace(tzinfo=__import__("datetime").timezone.utc).timestamp()], dates, delay=1)
        self.assertEqual(z[:cut], z2[:cut])  # headlines published later cannot change earlier readings
        z0 = news.daily_series(items, dates, delay=0)
        self.assertEqual(z[1:], z0[:-1])  # one bar of delay is a one-bar shift

    def test_news_filter_only_trades_when_tone_agrees(self):
        d = data.synthetic(["A"], 500, 4)
        c = d["closes"]["A"]
        g = core.fix({"fam": "sma", "p": {"fast": 10, "slow": 30}, "sl": 8, "tp": 0, "short": False, "sym": 0, "nf": 1}, random.Random(0))
        off = [None] * 500
        self.assertEqual(core.run(g, c, 50, 500, 0.0, news=off)["tr"]["n"], 0)  # no reading, no trade
        on = [1.0] * 500
        self.assertEqual(core.run(g, c, 50, 500, 0.0, news=on)["rets"], core.run(dict(g, nf=0), c, 50, 500, 0.0)["rets"])
        self.assertEqual(core.run(dict(g, nf=-1), c, 50, 500, 0.0, news=on)["tr"]["n"], 0)

    def test_lab_pipeline_with_news(self):
        full = data.synthetic(SYMS, 1500, 6)
        items = news.synthetic(full["dates"], full["closes"]["A"], random.Random(2))
        full["news"] = news.build(items, full["dates"], SYMS, 1)
        S = labmod.new_state(SYMS, full["dates"], {})
        lab = labmod.Lab(S, full, {}, seed=1)
        lab.research(250)
        S = json.loads(json.dumps(S))
        self.assertTrue(any(s.get("nf") for s in S["strategies"]))  # the hunter does try news filters
        self.assertTrue(any(" · news" in lab.lab_label(s) for s in S["strategies"] if s.get("nf")))


if __name__ == "__main__":
    unittest.main()


class R(unittest.TestCase):
    def test_regime_probability_is_causal(self):
        try:
            import statsmodels  # noqa: F401
        except ImportError:
            self.skipTest("statsmodels not installed")
        from lab import regime
        d = data.synthetic(["A"], 1200, 9)
        c = d["closes"]["A"]
        full = regime.storm_prob(c, 700, key="t")
        part = regime.storm_prob(c[:1000], 700, key="t")
        for a, b in zip(full[:1000], part):
            self.assertAlmostEqual(a, b, places=9)  # later prices never change an earlier reading
        g = core.fix({"fam": "reg", "p": {"lo": 0.3, "hi": 0.7, "dip": 10, "sm": 1}, "sl": 8, "tp": 0, "short": True, "sym": 0}, random.Random(0))
        self.assertFalse(g["short"])
        r = core.run(g, c, 300, 1200, 0.0005, regime=full)
        self.assertGreater(r["tr"]["n"], 0)
