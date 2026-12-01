"""Tests for the timed stock signal protocol."""

import unittest

import pandas as pd

try:
    import timed_stock_signal as ts
except ImportError:
    from . import timed_stock_signal as ts


class EpisodeTests(unittest.TestCase):
    def test_episodes_split_after_a_long_gap(self):
        dates = [
            pd.Timestamp("2020-01-02"),
            pd.Timestamp("2020-02-03"),
            pd.Timestamp("2020-07-01"),
            pd.Timestamp("2022-01-03"),
        ]
        self.assertEqual(ts._episode_ids(dates), [0, 0, 1, 2])

    def test_single_event(self):
        self.assertEqual(ts._episode_ids([pd.Timestamp("2020-01-02")]), [0])


class SpyReturnTests(unittest.TestCase):
    def test_entry_uses_the_entry_close(self):
        index = pd.date_range("2020-01-01", periods=5, freq="D")
        cross = pd.DataFrame({"SPY": [100.0, 101.0, 102.0, 103.0, 104.0]}, index=index)
        self.assertAlmostEqual(ts._spy_entry_return(cross, index[1], 2), 103.0 / 101.0 - 1)

    def test_missing_entry_returns_none(self):
        index = pd.date_range("2020-01-01", periods=3, freq="D")
        cross = pd.DataFrame({"SPY": [100.0, 101.0, 102.0]}, index=index)
        self.assertIsNone(ts._spy_entry_return(cross, pd.Timestamp("2021-01-01"), 1))


if __name__ == "__main__":
    unittest.main()
