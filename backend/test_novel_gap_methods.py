"""Lightweight tests for the novel gap-method research helpers."""

from __future__ import annotations

import unittest

try:
    import novel_gap_methods as ngm
except ImportError:
    from . import novel_gap_methods as ngm


def _row(date: str, strategy: str, excess: float, regime: str = "off", in_hold: bool = False) -> dict:
    return {
        "grid": int(date.replace("-", "")),
        "date": date,
        "strategy": strategy,
        "fraction": 1.0,
        "basket_return": excess,
        "ew_return": 0.0,
        "spy_return": 0.0,
        "gross_excess_ew": excess,
        "excess_ew": excess,
        "hit": float(excess > 0),
        "regime": regime,
        "in_gsb_hold": in_hold,
    }


class CombineTests(unittest.TestCase):
    def test_uses_rebound_in_gsb_and_idea_off(self):
        records = [
            _row("2020-01-01", "rebound10", 0.10, "gsb"),
            _row("2020-01-01", "idea", -0.10, "gsb"),
            _row("2020-01-02", "rebound10", -0.10, "off"),
            _row("2020-01-02", "idea", 0.05, "off"),
        ]
        combined = ngm._combine(records, "idea", use_hold=False, name="combo")
        by_date = {row["date"]: row["excess_ew"] for row in combined}
        self.assertEqual(by_date["2020-01-01"], 0.10)
        self.assertEqual(by_date["2020-01-02"], 0.05)
        self.assertEqual({row["strategy"] for row in combined}, {"combo"})

    def test_hold_uses_rebound_only_in_window(self):
        records = [
            _row("2020-01-01", "rebound10", 0.10, "off", True),
            _row("2020-01-01", "idea", -0.10, "off", True),
            _row("2020-01-02", "rebound10", -0.10, "off", False),
            _row("2020-01-02", "idea", 0.05, "off", False),
        ]
        combined = ngm._combine(records, "idea", use_hold=True, name="combo")
        by_date = {row["date"]: row["excess_ew"] for row in combined}
        self.assertEqual(by_date["2020-01-01"], 0.10)
        self.assertEqual(by_date["2020-01-02"], 0.05)


class SummaryTests(unittest.TestCase):
    def test_active_coverage_and_splits(self):
        records = [
            _row("2019-01-01", "idea", 0.10),
            _row("2019-01-02", "idea", -0.05),
        ]
        summary = ngm._summary(records, "idea")
        self.assertEqual(summary["entries"], 2)
        self.assertEqual(summary["coverage"], 1.0)
        self.assertEqual(summary["all_mean_pct"], 2.5)

    def test_paired_maps_mean_and_sign(self):
        a = {"d1": 0.02, "d2": 0.01, "d3": 0.03}
        b = {"d1": 0.00, "d2": 0.02, "d3": 0.01}
        values, result = ngm._paired_maps(a, b)
        self.assertEqual(len(values), 3)
        self.assertEqual(result["mean_pct"], 1.0)


if __name__ == "__main__":
    unittest.main()
