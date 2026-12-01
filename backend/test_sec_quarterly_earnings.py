import unittest

import numpy as np

import sec_quarterly_earnings as quarterly


def record(end, filed, revenue, net_income, assets=100.0, operating=10.0):
    return {
        "end": end, "filed": filed, "revenue": revenue,
        "net_income": net_income, "assets": assets,
        "operating_income": operating,
    }


class QuarterlyFactParsingTests(unittest.TestCase):
    def test_only_direct_quarter_flows_are_kept(self):
        def item(start, end, value, *, form="10-Q"):
            return {"start": start, "end": end, "filed": "2025-05-01", "form": form,
                    "accn": "a1", "val": value, "fp": "Q2", "fy": 2025}
        payload = {"facts": {"us-gaap": {
            "RevenueFromContractWithCustomerExcludingAssessedTax": {"units": {"USD": [
                item("2025-04-01", "2025-06-30", 20),
                item("2025-01-01", "2025-06-30", 42),
            ]}},
            "NetIncomeLoss": {"units": {"USD": [
                item("2025-04-01", "2025-06-30", 4),
            ]}},
            "Assets": {"units": {"USD": [
                {"end": "2025-06-30", "filed": "2025-05-01", "form": "10-Q",
                 "accn": "a1", "val": 80},
            ]}},
        }}}
        rows = quarterly.extract_quarterly_facts(payload)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["revenue"], 20)
        self.assertEqual(rows[0]["net_income"], 4)
        self.assertEqual(rows[0]["assets"], 80)


class PointInTimeFeatureTests(unittest.TestCase):
    def test_same_day_filing_is_excluded(self):
        company = {"records": [
            record("2024-03-31", "2024-05-01", 20, 3),
            record("2025-03-31", "2025-05-01", 25, 4),
        ]}
        self.assertEqual(quarterly.quarterly_history_asof(company, "2025-05-01"), [])

    def test_quarter_yoy_joins_same_season_and_computes_roa_change(self):
        history = [
            record("2023-03-31", "2023-05-01", 20, 4, 100, 2),
            record("2024-03-31", "2024-05-01", 24, 6, 120, 3),
        ]
        result = quarterly.quarter_yoy(history)
        self.assertEqual(len(result), 1)
        self.assertAlmostEqual(result[0]["revenue_yoy"], 0.2)
        self.assertAlmostEqual(result[0]["earnings_roa_change"], 0.01)
        self.assertAlmostEqual(result[0]["margin_change"], 0.025)

    def test_standardized_earnings_feature_uses_past_surprise_scale(self):
        history = []
        ends = ["2019-03-31", "2020-03-31", "2021-03-31", "2022-03-31", "2023-03-31", "2024-03-31"]
        incomes = [5, 7, 6, 8, 5, 10]
        for index, (end, income) in enumerate(zip(ends, incomes)):
            history.append(record(end, f"{int(end[:4])}-05-01", 100 + index, income, 100))
        company = {"records": history}
        features = quarterly.signal_features(company, "2024-06-01")
        self.assertTrue(np.isfinite(features["standardized_earnings_change"]))
        self.assertTrue(np.isfinite(features["revenue_growth_acceleration"]))


if __name__ == "__main__":
    unittest.main()
