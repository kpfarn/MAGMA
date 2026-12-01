import unittest

import numpy as np

import sec_earnings_acceleration as earnings


def annual(end, filed, revenue, operating, net, assets):
    return {
        "end": end,
        "filed": filed,
        "revenue": revenue,
        "operating_income": operating,
        "net_income": net,
        "assets": assets,
    }


class FilingAvailabilityTests(unittest.TestCase):
    def test_same_day_and_future_filings_are_not_available(self):
        company = {"records": [
            annual("2022-12-31", "2023-02-01", 100, 10, 5, 50),
            annual("2023-12-31", "2024-03-01", 120, 15, 7, 60),
            annual("2024-12-31", "2025-03-01", 130, 20, 9, 70),
            annual("2025-12-31", "2026-03-01", 150, 25, 11, 80),
        ]}
        history = earnings.annual_history_asof(company, "2025-03-01")
        self.assertEqual([row["end"] for row in history], ["2022-12-31", "2023-12-31"])

    def test_latest_amendment_is_used_only_after_filing(self):
        company = {"records": [
            annual("2023-12-31", "2024-03-01", 120, 15, 7, 60),
            annual("2023-12-31", "2024-04-01", 125, 16, 8, 62),
            annual("2024-12-31", "2025-03-01", 130, 20, 9, 70),
        ]}
        before = earnings.annual_history_asof(company, "2024-03-20")
        after = earnings.annual_history_asof(company, "2024-04-10")
        self.assertEqual(before[-1]["revenue"], 120)
        self.assertEqual(after[-1]["revenue"], 125)

    def test_stale_latest_filing_makes_company_unavailable(self):
        company = {"records": [annual("2020-12-31", "2021-03-01", 100, 10, 5, 50)]}
        self.assertEqual(earnings.annual_history_asof(company, "2023-01-01"), [])


class EarningsFeatureTests(unittest.TestCase):
    def test_acceleration_features_use_three_filed_annual_observations(self):
        company = {"records": [
            annual("2021-12-31", "2022-03-01", 100, 10, 5, 50),
            annual("2022-12-31", "2023-03-01", 120, 12, 6, 60),
            annual("2023-12-31", "2024-03-01", 150, 22.5, 12, 75),
        ]}
        features = earnings.acceleration_features(company, "2024-06-01")
        expected = (150 / 120 - 1) - (120 / 100 - 1)
        self.assertAlmostEqual(features["revenue_growth_acceleration"], expected)
        self.assertAlmostEqual(features["operating_margin_change"], 22.5 / 150 - 12 / 120)
        self.assertAlmostEqual(features["roa_change"], 12 / 75 - 6 / 60)

    def test_insufficient_history_returns_missing_not_zero(self):
        company = {"records": [annual("2023-12-31", "2024-03-01", 120, 12, 6, 60)]}
        features = earnings.acceleration_features(company, "2024-06-01")
        self.assertTrue(all(np.isnan(value) for value in features.values()))


if __name__ == "__main__":
    unittest.main()
