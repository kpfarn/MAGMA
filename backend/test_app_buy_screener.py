"""Tests for the buy-screener endpoint."""

import os
import sys
import unittest
from unittest.mock import patch

# Resolve backend/app.py even when the suite is run as backend.test_* from the
# repository root (a bare ``import app`` can otherwise pick up a namespace
# package).
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import app  # noqa: E402


class BuyScreenerEndpointTests(unittest.TestCase):
    def test_endpoint_reads_the_report(self):
        payload = {"protocol": "timed-buy-screener-v1", "current": {"state": "no_signal"}}
        with patch.object(app, "_demo_json", return_value=payload) as loader:
            result = app.api_buy_screener()
        loader.assert_called_once_with(
            "buy_screener.json",
            "buy_screener.json missing; run `make buy-screener`",
        )
        self.assertIs(result, payload)

    def test_api_index_lists_the_endpoint(self):
        self.assertEqual(app.api_index()["buy_screener"], "/api/buy-screener")


if __name__ == "__main__":
    unittest.main()
