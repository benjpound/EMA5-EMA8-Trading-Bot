"""Strategy Studio data: volume in the price cache, old caches still readable, and the /api/bars endpoint."""
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lab import marketdata as md, serve  # noqa: E402


def yahoo_json(volume):
    q = {"open": [10.0, 11.0, None], "high": [10.5, 11.5, 12.0], "low": [9.5, 10.5, 11.0], "close": [10.0, 11.0, 11.5]}
    if volume is not None:
        q["volume"] = volume
    return json.dumps({"chart": {"result": [{
        "timestamp": [1700000000, 1700086400, 1700172800],
        "meta": {"gmtoffset": 0},
        "indicators": {"quote": [q], "adjclose": [{"adjclose": [5.0, 5.5, 5.75]}]}}]}}).encode()


class TestVolume(unittest.TestCase):
    def test_fetch_reads_volume_and_missing_volume_is_zero(self):
        with mock.patch.object(md, "_get", return_value=yahoo_json([1000, None, 3000])):
            rows = md.fetch_yahoo("X")
        self.assertEqual(len(rows), 2)  # the bar with no open is dropped
        self.assertEqual(rows[0][6], 1000.0)
        self.assertEqual(rows[1][6], 0.0)
        with mock.patch.object(md, "_get", return_value=yahoo_json(None)):
            self.assertEqual([r[6] for r in md.fetch_yahoo("X")], [0.0, 0.0])

    def test_old_cache_without_volume_still_reads(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(md, "CACHE", d):
            with open(os.path.join(d, "OLD.csv"), "w") as f:
                f.write("date,open,high,low,close,adjclose\n2020-01-02,1,2,0.5,1.5,1.4\n")
            rows = md.load_symbol("OLD", offline=True)
            self.assertEqual(rows, [("2020-01-02", 1.0, 2.0, 0.5, 1.5, 1.4, 0.0)])
            # offline, need_volume cannot download, so it falls back to the cache
            self.assertEqual(md.load_symbol("OLD", offline=True, need_volume=True)[0][6], 0.0)

    def test_need_volume_refetches_an_old_cache_and_saves_volume(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(md, "CACHE", d):
            with open(os.path.join(d, "OLD.csv"), "w") as f:
                f.write("date,open,high,low,close,adjclose\n2020-01-02,1,2,0.5,1.5,1.4\n")
            fresh = [("2023-11-14", 10.0, 10.5, 9.5, 10.0, 5.0, 1000.0)]
            with mock.patch.object(md, "fetch_yahoo", return_value=fresh) as fy:
                self.assertEqual(md.load_symbol("OLD"), [("2020-01-02", 1.0, 2.0, 0.5, 1.5, 1.4, 0.0)])  # fresh enough
                fy.assert_not_called()
                self.assertEqual(md.load_symbol("OLD", need_volume=True), fresh)
                fy.assert_called_once()
            self.assertEqual(md.load_symbol("OLD", offline=True), fresh)  # saved with a volume column


class TestBars(unittest.TestCase):
    def test_rejects_odd_symbols(self):
        for bad in ["", "sp y", "../etc", "A" * 21, "SPY;rm", "%2e%2e"]:
            with self.assertRaises(ValueError, msg=bad):
                serve.bars(bad)

    def test_prices_are_adjusted_and_volume_kept(self):
        rows = [("2020-01-02", 100.0, 110.0, 90.0, 100.0, 50.0, 1e6), ("2020-01-03", 100.0, 104.0, 98.0, 102.0, 51.0, 0.0)]
        with mock.patch.object(md, "load_symbol", return_value=rows):
            b = serve.bars("spy")
        self.assertEqual(b["sym"], "SPY")
        self.assertEqual((b["o"][0], b["h"][0], b["l"][0], b["c"][0]), (50.0, 55.0, 45.0, 50.0))  # scaled by adj/close
        self.assertEqual(b["c"][1], 51.0)
        self.assertEqual(b["v"], [1000000, 0])
        self.assertFalse(b["has_volume"])  # volume on only half the days

    def test_unknown_symbol_is_a_clear_error(self):
        with mock.patch.object(md, "load_symbol", side_effect=[RuntimeError("404"), FileNotFoundError("x")]):
            with self.assertRaises(LookupError):
                serve.bars("NOPE")


if __name__ == "__main__":
    unittest.main()
