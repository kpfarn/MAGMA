import unittest

import numpy as np

import sec_investment_signals as signals


def annual(end, filed, *, assets, net, cashflow):
    return {"end": end, "filed": filed, "assets": assets, "net_income": net, "cashflow": cashflow}


class SECInvestmentSignalTests(unittest.TestCase):
    def test_asset_growth_and_accrual_scores(self):
        company = {"records": [
            annual("2022-12-31", "2023-03-01", assets=100, net=10, cashflow=13),
            annual("2023-12-31", "2024-03-01", assets=110, net=10, cashflow=14),
        ]}
        result = signals.filing_signals(company, "2024-04-01")
        self.assertAlmostEqual(result["low_asset_growth"], -0.1)
        self.assertAlmostEqual(result["low_accruals"], 4 / 105)

    def test_same_day_filing_is_not_used(self):
        company = {"records": [
            annual("2022-12-31", "2023-03-01", assets=100, net=10, cashflow=13),
            annual("2023-12-31", "2024-04-01", assets=110, net=10, cashflow=14),
        ]}
        result = signals.filing_signals(company, "2024-04-01")
        self.assertTrue(np.isnan(result["low_asset_growth"]))
        self.assertTrue(np.isnan(result["low_accruals"]))

    def test_missing_assets_remain_missing(self):
        company = {"records": [annual("2023-12-31", "2024-03-01", assets=None, net=10, cashflow=14)]}
        result = signals.filing_signals(company, "2024-04-01")
        self.assertTrue(all(np.isnan(value) for value in result.values()))


if __name__ == "__main__":
    unittest.main()
