"""Tests for buy-date and cost validation."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import app  # noqa: E402


class TradeValidationTests(unittest.TestCase):
    def test_accepts_a_real_session_and_price(self):
        result = app.api_market_validate_trade("AAPL", "2026-12-02", 350.0)
        self.assertTrue(result["valid"])
        self.assertLessEqual(result["low"], 350.0)
        self.assertGreaterEqual(result["high"], 350.0)

    def test_rejects_a_date_before_available_history(self):
        result = app.api_market_validate_trade("AAPL", "1990-01-02", 350.0)
        self.assertFalse(result["valid"])
        self.assertIn("first available session", result["reason"])

    def test_rejects_a_price_outside_the_daily_range(self):
        result = app.api_market_validate_trade("AAPL", "2026-12-02", 1.0)
        self.assertFalse(result["valid"])
        self.assertIn("outside", result["reason"])

    def test_rejects_a_non_trading_day(self):
        result = app.api_market_validate_trade("AAPL", "2026-11-28", 350.0)
        self.assertFalse(result["valid"])
        self.assertIn("not a trading session", result["reason"])


if __name__ == "__main__":
    unittest.main()
