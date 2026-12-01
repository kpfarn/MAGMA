"""Tests for filing-date-safe SEC quality features."""

import unittest

import numpy as np

try:
    import sec_quality as quality
except ImportError:
    from . import sec_quality as quality


def fact(value, accession, end, filed, *, start=None, form="10-K"):
    row = {"val": value, "accn": accession, "end": end, "filed": filed, "form": form, "fy": int(end[:4])}
    if start is not None:
        row["start"] = start
    return row


class SECQualityTests(unittest.TestCase):
    def test_extracts_annual_records_with_filed_dates(self):
        raw = {
            "facts": {"us-gaap": {
                "Revenues": {"units": {"USD": [fact(1000, "acc1", "2024-12-31", "2025-02-10", start="2024-01-01")]}},
                "OperatingIncomeLoss": {"units": {"USD": [fact(100, "acc1", "2024-12-31", "2025-02-10", start="2024-01-01")]}},
                "NetIncomeLoss": {"units": {"USD": [fact(80, "acc1", "2024-12-31", "2025-02-10", start="2024-01-01")]}},
                "NetCashProvidedByUsedInOperatingActivities": {"units": {"USD": [fact(90, "acc1", "2024-12-31", "2025-02-10", start="2024-01-01")]}},
                "GrossProfit": {"units": {"USD": [fact(400, "acc1", "2024-12-31", "2025-02-10", start="2024-01-01")]}},
                "Assets": {"units": {"USD": [fact(2000, "acc1", "2024-12-31", "2025-02-10")]}},
            }}
        }
        records = quality.extract_annual_facts(raw)
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["filed"], "2025-02-10")
        self.assertEqual(records[0]["assets"], 2000)

    def test_fundamental_signal_does_not_use_a_future_filing(self):
        records = [{
            "end": "2024-12-31", "filed": "2025-02-10", "revenue": 1000,
            "operating_income": 100, "net_income": 80, "cashflow": 90,
            "gross_profit": 400, "assets": 2000,
        }]
        point = {"records": records}
        before = quality.fundamentals_asof(point, "2025-02-09")
        after = quality.fundamentals_asof(point, "2025-02-10")
        self.assertTrue(all(value is None for value in before.values()))
        self.assertAlmostEqual(after["roa"], 0.04)
        self.assertAlmostEqual(after["operating_margin"], 0.1)
        self.assertAlmostEqual(after["cashflow_assets"], 0.045)

    def test_quality_scores_are_finite_with_partial_coverage(self):
        companies = {
            "A": {"records": [{
                "end": "2024-12-31", "filed": "2025-02-10", "revenue": 100,
                "operating_income": 20, "net_income": 10, "cashflow": 15,
                "gross_profit": 40, "assets": 200,
            }]},
            "B": {"records": [{
                "end": "2024-12-31", "filed": "2025-02-10", "revenue": 200,
                "operating_income": 10, "net_income": 5, "cashflow": 8,
                "gross_profit": 30, "assets": 400,
            }]},
        }
        scores, diagnostics = quality.quality_scores(["A", "B", "C"], "2025-03-01", companies)
        self.assertEqual(scores.shape, (3,))
        self.assertTrue(np.isfinite(scores).all())
        self.assertEqual(diagnostics["covered_companies"], 2)
        self.assertEqual(scores[2], 0.0)


if __name__ == "__main__":
    unittest.main()
