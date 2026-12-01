import unittest

import numpy as np
import pandas as pd

import sec_pead_eval as pead


class PostFilingReactionTests(unittest.TestCase):
    def test_uses_first_session_after_filing_and_market_adjusts(self):
        dates = pd.to_datetime(["2024-05-01", "2024-05-02", "2024-05-03", "2024-05-06"])
        stock = pd.DataFrame({"A": [0.0, 0.03, 0.01, -0.02]}, index=dates)
        market = pd.Series([0.0, 0.01, 0.005, -0.01], index=dates)
        company = {"records": [
            {"end": "2023-03-31", "filed": "2023-05-01", "revenue": 100, "net_income": 10,
             "assets": 100, "operating_income": 10},
            {"end": "2024-03-31", "filed": "2024-05-01", "revenue": 110, "net_income": 12,
             "assets": 105, "operating_income": 12},
        ]}
        value, response_date = pead.post_filing_reaction(company, "A", "2024-05-06", stock, market)
        self.assertAlmostEqual(value, 0.02)
        self.assertEqual(response_date, "2024-05-02")

    def test_same_day_reaction_is_unavailable(self):
        dates = pd.to_datetime(["2024-05-01", "2024-05-02", "2024-05-03"])
        stock = pd.DataFrame({"A": [0.0, 0.03, 0.01]}, index=dates)
        market = pd.Series([0.0, 0.01, 0.005], index=dates)
        company = {"records": [
            {"end": "2023-03-31", "filed": "2023-05-01", "revenue": 100, "net_income": 10},
            {"end": "2024-03-31", "filed": "2024-05-01", "revenue": 110, "net_income": 12},
        ]}
        value, response_date = pead.post_filing_reaction(company, "A", "2024-05-02", stock, market)
        self.assertTrue(np.isnan(value))
        self.assertIsNone(response_date)


if __name__ == "__main__":
    unittest.main()
