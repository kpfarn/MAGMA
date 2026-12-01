"""Tests for the coskew forward-ledger helpers."""

from __future__ import annotations

import unittest

import pandas as pd

try:
    import coskew_forward as cf
except ImportError:
    from . import coskew_forward as cf


class BasketReturnTests(unittest.TestCase):
    def test_compounds_equal_weight_basket(self):
        returns = pd.DataFrame({"A": [0.10, 0.00, 0.10], "B": [0.00, 0.10, 0.00]})
        value = cf._basket_return(returns, ["A", "B"], 0, 2)
        self.assertAlmostEqual(value, 0.10)

    def test_requires_full_horizon(self):
        returns = pd.DataFrame({"A": [0.10, 0.00], "B": [0.00, 0.10]})
        self.assertIsNone(cf._basket_return(returns, ["A", "B"], 0, 3))

    def test_missing_name_is_flat(self):
        returns = pd.DataFrame({"A": [0.10, 0.10], "B": [0.00, 0.00]})
        value = cf._basket_return(returns, ["A", "B"], 0, 2)
        self.assertAlmostEqual(value, (1.10 * 1.10 - 1.0 + 0.0) / 2.0)


class StateTests(unittest.TestCase):
    def test_state_switches_on_event_window(self):
        self.assertEqual(cf._state(pd.Series({"in_gsb_hold": True})), "gsb_rebound")
        self.assertEqual(cf._state(pd.Series({"in_gsb_hold": False})), "gap_coskew")


if __name__ == "__main__":
    unittest.main()
