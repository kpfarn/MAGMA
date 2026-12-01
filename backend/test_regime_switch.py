"""Tests for the fixed market-regime stock-selection rule."""

import unittest

import numpy as np
import pandas as pd

try:
    import regime_switch as strategy
except ImportError:
    from . import regime_switch as strategy


class RegimeSwitchTests(unittest.TestCase):
    def test_risk_on_uses_only_the_trailing_window(self):
        dates = pd.date_range("2024-01-01", periods=220, freq="B")
        close = pd.Series(np.r_[np.full(200, 100.0), np.full(20, 120.0)], index=dates)
        signal_date = dates[-1]
        self.assertTrue(strategy.risk_on(close, signal_date))
        self.assertIsNone(strategy.risk_on(close.iloc[:199], signal_date))

    def test_turnover_is_one_way_l1_difference_of_equal_weight_baskets(self):
        self.assertAlmostEqual(strategy.turnover(["A", "B"], None, top=2), 1.0)
        self.assertAlmostEqual(strategy.turnover(["A", "C"], ["A", "B"], top=2), 1.0)
        self.assertAlmostEqual(strategy.turnover(["A", "B"], ["A", "B"], top=2), 0.0)


if __name__ == "__main__":
    unittest.main()
