"""Tests for the portfolio stock universe endpoint."""

import os
import sys
import unittest

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import app  # noqa: E402


ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
MEMBERSHIP = os.path.join(ROOT, "data", "panel", "membership_all.csv")


class MarketUniverseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not os.path.exists(MEMBERSHIP):
            raise unittest.SkipTest("run `make panel` first")

    def test_every_suggested_ticker_is_a_current_member(self):
        payload = app.api_market_universe()
        latest = pd.read_csv(MEMBERSHIP, index_col=0, parse_dates=True).iloc[-1]
        current = {str(ticker) for ticker, member in latest.items() if bool(member)}
        self.assertTrue(payload["tickers"])
        self.assertLessEqual(set(payload["tickers"]), current)
        self.assertEqual(set(payload["names"]), set(payload["tickers"]))
        self.assertTrue(payload["names"]["AAPL"])

    def test_suggestions_are_not_the_historical_cache(self):
        payload = app.api_market_universe()
        self.assertNotIn("MON", payload["tickers"])
        self.assertIn("AAPL", payload["tickers"])


if __name__ == "__main__":
    unittest.main()
