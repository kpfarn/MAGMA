"""Tests for the coskew-vs-existing comparison helpers."""

from __future__ import annotations

import unittest

try:
    import coskew_vs_existing as cve
except ImportError:
    from . import coskew_vs_existing as cve


def _row(strategy: str, date: str, grid: int, excess: float, regime: str = "off",
         in_hold: bool = False) -> dict:
    return {
        "grid": grid,
        "date": date,
        "strategy": strategy,
        "fraction": 1.0,
        "basket_return": 0.01 + excess,
        "ew_return": 0.01,
        "spy_return": 0.01,
        "gross_excess_ew": excess,
        "excess_ew": excess,
        "hit": float(excess > 0),
        "regime": regime,
        "in_gsb_hold": in_hold,
    }


def _records() -> list[dict]:
    rows = []
    for strategy, value, extra in (
        ("rebound10", 0.02, {}),
        ("coskew_low", 0.04, {}),
        ("random10", -0.01, {}),
        ("ew", -0.002, {}),
    ):
        rows.append(_row(strategy, "2020-01-01", 100, value, "gsb", True))
        rows.append(_row(strategy, "2020-01-02", 105, value - 0.03, "off", False))
    return rows


class SeriesTests(unittest.TestCase):
    def test_existing_uses_rebound_in_hold_and_cash_outside(self):
        series = cve.build_series(_records())
        self.assertTrue(series["existing_gsb_hold"]["2020-01-01"]["active"])
        self.assertAlmostEqual(series["existing_gsb_hold"]["2020-01-01"]["excess_ew"], 0.02)
        self.assertFalse(series["existing_gsb_hold"]["2020-01-02"]["active"])
        self.assertEqual(series["existing_gsb_hold"]["2020-01-02"]["excess_ew"], 0.0)

    def test_coskew_gap_uses_rebound_in_hold_and_coskew_outside(self):
        series = cve.build_series(_records())
        self.assertAlmostEqual(series["coskew_gap_hold"]["2020-01-01"]["excess_ew"], 0.02)
        self.assertAlmostEqual(series["coskew_gap_hold"]["2020-01-02"]["excess_ew"], 0.01)

    def test_coskew_at_event_does_not_use_rebound(self):
        series = cve.build_series(_records())
        self.assertAlmostEqual(series["coskew_at_gsb_hold"]["2020-01-01"]["excess_ew"], 0.04)
        self.assertFalse(series["coskew_at_gsb_hold"]["2020-01-02"]["active"])


if __name__ == "__main__":
    unittest.main()
