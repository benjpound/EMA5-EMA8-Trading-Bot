"""The core portfolio's rules must only use prices up to the day they decide, and the simulator must trade a day later."""
import os
import sys
import unittest

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lab import coreport, research as R  # noqa: E402


def fake_panel(n=900, seed=3):
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2001-01-01", periods=n)
    cols = sorted(set(R.ALL))
    P = pd.DataFrame(100 * np.exp(np.cumsum(rng.normal(0.0003, 0.012, (n, len(cols))), axis=0)), index=idx, columns=cols)
    P.loc[idx[:300], "DBC"] = np.nan  # one asset starts late, like the real DBC
    cash = pd.Series(0.02 / 252, index=idx)
    return P, cash


class Research(unittest.TestCase):
    def test_core_sleeves_do_not_look_ahead(self):
        P, cash = fake_panel()
        for name, _, build, _, _ in coreport.CORE:
            full = build(P, cash).fillna(0.0)
            for cut in (500, 650, 800):
                part = build(P.iloc[:cut], cash.iloc[:cut]).fillna(0.0)
                common = [d for d in part.index if d in full.index and d < P.index[cut - 1]]
                self.assertTrue(len(common) > 5, name)
                pd.testing.assert_frame_equal(part.loc[common], full.loc[common, part.columns], check_names=False, obj=f"{name} cut {cut}")

    def test_simulate_trades_after_the_decision(self):
        P, cash = fake_panel(60)
        d = P.index[10]
        W = pd.DataFrame({"SPY": [1.0]}, index=[d])
        r, turn = R.simulate(P, cash, W, lag=1, cost=0.001)
        spy = P["SPY"].pct_change()
        self.assertAlmostEqual(r.iloc[11], (1 + cash.iloc[11]) * (1 - 0.001) - 1, places=12)  # bought at close of day 11, pays cost
        self.assertEqual(turn.iloc[11], 1.0)
        self.assertAlmostEqual(r.iloc[12], spy.iloc[12], places=10)  # first day exposed to the price move
        self.assertAlmostEqual(r.iloc[5], cash.iloc[5], places=12)  # before: only T-bill interest

    def test_first_day_decision_is_traded(self):
        P, cash = fake_panel(50)
        r, turn = R.simulate(P, cash, pd.DataFrame({"SPY": [1.0]}, index=[P.index[0]]), lag=0, cost=0.0)
        self.assertEqual(turn.iloc[0], 1.0)
        self.assertAlmostEqual((1 + r).prod(), P["SPY"].iloc[-1] / P["SPY"].iloc[0], places=9)

    def test_buy_and_hold_matches_the_index(self):
        P, cash = fake_panel(400)
        W = R.w_hold(P, {"SPY": 1.0})
        r, _ = R.simulate(P, cash, W, lag=0)
        k = P.index.get_loc(W.index[0])  # first month end: bought at that close, T-bills before it, 5 bp to buy
        want = (1 + cash.iloc[1:k + 1]).prod() * (1 - R.COST) * P["SPY"].iloc[-1] / P["SPY"].iloc[k]
        self.assertAlmostEqual((1 + r.iloc[1:]).prod(), want, places=9)


if __name__ == "__main__":
    unittest.main()


class Crypto(unittest.TestCase):
    def fake(self, n=500, seed=4):
        rng = np.random.default_rng(seed)
        idx = pd.date_range("2020-01-01", periods=n, freq="D")
        P = pd.DataFrame(np.exp(np.cumsum(rng.normal(0.001, 0.04, (n, 3)), axis=0)), index=idx, columns=["BTC-USD", "ETH-USD", "SOL-USD"])
        P.loc[idx[:120], "SOL-USD"] = np.nan  # a coin that lists later
        return P, pd.Series(0.03 / 365, index=idx)

    def test_signal_uses_only_past_prices(self):
        from lab import cryptotrend as ct
        P, _ = self.fake()
        full = ct.signals(P)
        for cut in (100, 200, 400):
            pd.testing.assert_frame_equal(ct.signals(P.iloc[:cut]), full.iloc[:cut])

    def test_compute_offline_holdings_add_up(self):
        import tempfile
        from lab import cryptotrend as ct
        P, cash = self.fake(n=1600)
        old_panel, old_track, old_coins = ct.panel, ct.TRACK, ct.COINS
        ct.panel = lambda offline=False: (P, cash)
        ct.TRACK = os.path.join(tempfile.mkdtemp(), "crypto.json")
        ct.COINS = {"BTC-USD": "BTC/USD", "ETH-USD": "ETH/USD", "SOL-USD": "SOL/USD"}
        try:
            out = ct.compute()
        finally:
            ct.panel, ct.TRACK, ct.COINS = old_panel, old_track, old_coins
        held = [c for c in out["coins"] if c["hold"]]
        self.assertAlmostEqual(out["invested"], len(held) / 3, places=3)
        for c in out["coins"]:
            self.assertEqual(c["hold"], c["ret28"] > 0)
        self.assertIn("2020-today", out["table"])
