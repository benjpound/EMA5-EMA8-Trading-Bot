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

    def test_next_run_is_after_the_daily_close(self):
        t = dt.datetime(2026, 12, 9, 13, 0, tzinfo=dt.timezone.utc)
        self.assertEqual(cb.next_run(t), dt.datetime(2026, 12, 10, 0, cb.RUN_AFTER_MIN, tzinfo=dt.timezone.utc))


if __name__ == "__main__":
    unittest.main()
