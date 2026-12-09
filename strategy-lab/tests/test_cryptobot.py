"""The crypto paper bot: paper-only guards, the daily plan, once-per-close, and never using today's forming bar."""
import datetime as dt
import os
import sys
import tempfile
import unittest

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lab import cryptobot as cb, cryptotrend as ct  # noqa: E402


class FakeAlpaca:
    def __init__(self, held=None, number="PA123", tradable=None):
        self.held = dict(held or {})
        self.number, self._tradable = number, tradable
        self.sent, self._orders = [], {}

    def account(self):
        if not self.number.startswith("PA"):
            raise RuntimeError("This is not a paper account (its number does not start with PA). Refusing to trade.")
        return {"account_number": self.number, "cash": "100000", "non_marginable_buying_power": "100000"}

    def tradable(self):
        return self._tradable if self._tradable is not None else set(ct.COINS.values())

    def positions(self):
        return {s: {"qty": q, "value": q * 100.0} for s, q in self.held.items()}

    def buy(self, symbol, notional, tag):
        oid = f"o{len(self.sent)}"
        self.sent.append(("buy", symbol, notional))
        self._orders[oid] = {"status": "filled", "filled_qty": notional / 100.0, "filled_avg_price": 100.0}
        self.held[symbol] = self.held.get(symbol, 0) + notional / 100.0
        return {"id": oid, "status": "accepted"}

    def sell(self, symbol, qty, tag):
        oid = f"o{len(self.sent)}"
        self.sent.append(("trim", symbol, qty))
        self.held[symbol] -= qty
        self._orders[oid] = {"status": "filled", "filled_qty": qty, "filled_avg_price": 100.0}
        return {"id": oid, "status": "accepted"}

    def close(self, symbol):
        oid = f"o{len(self.sent)}"
        self.sent.append(("sell", symbol, None))
        q = self.held.pop(symbol)
        self._orders[oid] = {"status": "filled", "filled_qty": q, "filled_avg_price": 100.0}
        return {"id": oid, "status": "accepted"}

    def order(self, oid):
        return self._orders[oid]


def fake_panel(up=("BTC-USD", "SOL-USD"), down=("ETH-USD",), end="2026-12-10"):
    idx = pd.date_range(end=end, periods=80, freq="D")
    cols = {}
    for t in up:
        cols[t] = np.linspace(50, 100, 80)
    for t in down:
        cols[t] = np.linspace(100, 50, 80)
    P = pd.DataFrame(cols, index=idx)
    return lambda: (P, pd.Series(0.0001, index=idx))


def wild_panel():
    """BTC rises smoothly, SOL rises but swings 8% a day, ETH falls."""
    idx = pd.date_range(end="2026-12-10", periods=80, freq="D")
    zig = np.array([1.08 if i % 2 else 0.92 for i in range(80)])
    P = pd.DataFrame({"BTC-USD": np.linspace(50, 100, 80), "SOL-USD": np.linspace(50, 100, 80) * zig,
                      "ETH-USD": np.linspace(100, 50, 80)}, index=idx)
    return lambda: (P, pd.Series(0.0001, index=idx))


class Bot(unittest.TestCase):
    def setUp(self):
        self.old = cb.STATE, ct.COINS
        cb.STATE = os.path.join(tempfile.mkdtemp(), "cryptobot.json")
        ct.COINS = {"BTC-USD": "BTC/USD", "ETH-USD": "ETH/USD", "SOL-USD": "SOL/USD"}

    def tearDown(self):
        cb.STATE, ct.COINS = self.old

    def test_paper_endpoint_only(self):
        self.assertTrue(cb.BASE.startswith("https://paper-api.alpaca.markets"))

    def test_refuses_live_account(self):
        with self.assertRaises(RuntimeError):
            cb.run_once(FakeAlpaca(number="123LIVE"), 9000, panel=fake_panel(), today=dt.date(2026, 12, 10), log=lambda m: None)

    def test_daily_plan_buys_on_sells_off_keeps_held(self):
        api = FakeAlpaca(held={"ETH/USD": 10.0, "SOL/USD": 10.0})  # ETH turned off, SOL still on
        S, orders = cb.run_once(api, 9000, panel=fake_panel(), today=dt.date(2026, 12, 10), log=lambda m: None)
        self.assertIn(("sell", "ETH/USD", None), api.sent)
        buys = [x for x in api.sent if x[0] == "buy"]
        self.assertEqual([b[1] for b in buys], ["BTC/USD"])  # SOL already held: left alone
        self.assertAlmostEqual(buys[0][2], (9000 + 2000) / 3, places=2)  # equal share of the sleeve's value
        self.assertEqual(S["last_signal_date"], "2026-12-09")  # the forming 12-10 bar is never used

    def test_once_per_close(self):
        api = FakeAlpaca()
        cb.run_once(api, 9000, panel=fake_panel(), today=dt.date(2026, 12, 10), log=lambda m: None)
        n = len(api.sent)
        cb.run_once(api, 9000, panel=fake_panel(), today=dt.date(2026, 12, 10), log=lambda m: None)
        self.assertEqual(len(api.sent), n)

    def test_untradable_coins_are_skipped(self):
        api = FakeAlpaca(tradable={"SOL/USD"})
        cb.run_once(api, 9000, panel=fake_panel(), today=dt.date(2026, 12, 10), log=lambda m: None)
        self.assertEqual([x[1] for x in api.sent], ["SOL/USD"])

    def test_dry_run_sends_nothing_and_saves_nothing(self):
        S, orders = cb.run_once(None, 9000, dry=True, panel=fake_panel(), today=dt.date(2026, 12, 10), log=lambda m: None)
        self.assertEqual(sorted(o["coin"] for o in orders), ["BTC/USD", "SOL/USD"])
        self.assertFalse(os.path.exists(cb.STATE))

    def test_sleeve_cash_follows_fills(self):
        api = FakeAlpaca()
        S, _ = cb.run_once(api, 9000, panel=fake_panel(), today=dt.date(2026, 12, 10), log=lambda m: None)
        self.assertAlmostEqual(S["cash"], 9000 - 2 * 3000, places=2)
        self.assertAlmostEqual(S["snapshots"][-1]["nav"], 9000, places=2)

    def test_vol_target_is_off_by_default(self):
        import json
        with open(os.path.join(cb.ROOT, "config.json")) as f:
            self.assertEqual(json.load(f).get("crypto_vol_target"), 0)
        api = FakeAlpaca()
        cb.run_once(api, 9000, panel=wild_panel(), today=dt.date(2026, 12, 10), log=lambda m: None)
        self.assertEqual(sorted(api.sent), [("buy", "BTC/USD", 3000.0), ("buy", "SOL/USD", 3000.0)])  # full shares

    def test_vol_target_buys_less_of_wild_coins(self):
        _, sig = cb.latest_signals(dt.date(2026, 12, 10), wild_panel())
        self.assertGreater(sig["SOL/USD"][2], 2.0)  # about 290% a year
        self.assertLess(sig["BTC/USD"][2], 0.6)
        api = FakeAlpaca()
        cb.run_once(api, 9000, panel=wild_panel(), today=dt.date(2026, 12, 10), log=lambda m: None, vt=0.6)
        buys = {s: n for side, s, n in api.sent if side == "buy"}
        self.assertEqual(buys["BTC/USD"], 3000.0)
        self.assertAlmostEqual(buys["SOL/USD"], 3000 * 0.6 / sig["SOL/USD"][2], places=1)
        self.assertNotIn("ETH/USD", buys)

    def test_vol_target_trims_and_tops_up_past_the_threshold_only(self):
        sig = {"BTC/USD": (True, 0.1, 0.3), "SOL/USD": (True, 0.1, 1.2), "ETH/USD": (False, -0.1, 0.5)}
        coins = set(sig)
        held = {"BTC/USD": {"qty": 20, "value": 2000.0}, "SOL/USD": {"qty": 30, "value": 3000.0}, "ETH/USD": {"qty": 5, "value": 500.0}}
        sells, buys, _, trims = cb.plan(sig, coins, held, 9000, vt=0.6)
        self.assertEqual(sells, ["ETH/USD"])  # turned off: sold in full, as before
        self.assertEqual(buys, [("BTC/USD", 1000.0)])  # BTC: target 3000, holds 2000
        self.assertEqual(len(trims), 1)  # SOL: target 3000 x 0.5 = 1500, holds 3000 -> sell half
        self.assertEqual(trims[0][0], "SOL/USD")
        self.assertAlmostEqual(trims[0][1], 0.5)
        held["BTC/USD"]["value"], held["SOL/USD"]["value"] = 2900.0, 1600.0  # within 5% of the 3000 share: leave alone
        _, buys, _, trims = cb.plan(sig, coins, held, 9000, vt=0.6)
        self.assertEqual((buys, trims), ([], []))
        _, buys, _, trims = cb.plan(sig, coins, held, 9000)  # vol target off: held coins are never resized
        self.assertEqual((buys, trims), ([], []))

    def test_trim_orders_reach_alpaca_and_cash_follows(self):
        api = FakeAlpaca(held={"SOL/USD": 30.0})
        S, orders = cb.run_once(api, 9000, panel=wild_panel(), today=dt.date(2026, 12, 10), log=lambda m: None, vt=0.6)
        kinds = sorted(k for k, _, _ in api.sent)
        self.assertIn("trim", kinds)
        self.assertNotIn("sell", kinds)
        self.assertAlmostEqual(S["snapshots"][-1]["nav"], 9000 + 3000, places=2)

    def test_next_run_is_after_the_daily_close(self):
        t = dt.datetime(2026, 12, 9, 13, 0, tzinfo=dt.timezone.utc)
        self.assertEqual(cb.next_run(t), dt.datetime(2026, 12, 10, 0, cb.RUN_AFTER_MIN, tzinfo=dt.timezone.utc))


if __name__ == "__main__":
    unittest.main()
