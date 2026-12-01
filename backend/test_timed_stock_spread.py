"""Tests for the training-free PageRank spread pipeline."""

import unittest

import pandas as pd

try:
    import timed_stock_spread as ts
except ImportError:
    from . import timed_stock_spread as ts


class LedgerGuardTests(unittest.TestCase):
    def test_no_backfill_before_creation(self):
        ledger = {
            "created_at": "2030-01-01T00:00:00+00:00",
            "signals": [],
        }
        appended = ts._append_signals(
            ledger,
            [pd.Timestamp("2020-01-02"), pd.Timestamp("2020-02-03")],
            prices=pd.DataFrame(), members=pd.DataFrame(),
            logret=pd.DataFrame(), dollar_volume=pd.DataFrame(),
        )
        self.assertEqual(appended, [])
        self.assertEqual(ledger["signals"], [])

    def test_spy_entry_return(self):
        index = pd.date_range("2020-01-01", periods=5, freq="D")
        cross = pd.DataFrame({"SPY": [100.0, 101.0, 102.0, 103.0, 104.0]}, index=index)
        self.assertAlmostEqual(
            ts._spy_entry_return(cross, index[1], horizon=2), 103.0 / 101.0 - 1
        )


if __name__ == "__main__":
    unittest.main()
