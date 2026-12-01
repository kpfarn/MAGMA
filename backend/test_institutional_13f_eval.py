import unittest

import pandas as pd

import institutional_13f_eval as evaluator
from institutional_13f import connect


class InstitutionalSnapshotTests(unittest.TestCase):
    def test_snapshot_is_filing_date_safe_and_uses_mature_report_quarter(self):
        db = connect(":memory:")
        with db:
            db.executemany("INSERT INTO holdings VALUES (?, ?, ?, ?, ?, ?)", [
                ("2024-03-31", "2024-05-10", "0000000001", 100, 1000, 5),
                ("2024-06-30", "2024-08-10", "0000000001", 120, 1300, 6),
                ("2024-09-30", "2024-11-10", "0000000001", 140, 1600, 7),
            ])
        current, previous, current_holdings, previous_holdings = evaluator.holdings_snapshot(db, "2024-10-01")
        self.assertEqual(current, "2024-06-30")
        self.assertEqual(previous, "2024-03-31")
        self.assertEqual(current_holdings["0000000001"], (120.0, 1300.0, 6))
        self.assertEqual(previous_holdings["0000000001"], (100.0, 1000.0, 5))
        db.close()

    def test_price_adjusted_value_flow_removes_market_return(self):
        prices = pd.DataFrame({"A": [10.0, 20.0]}, index=pd.to_datetime(["2024-03-31", "2024-06-30"]))
        score = evaluator.ownership_scores(
            ["A"], {"A": "0000000001"},
            {"0000000001": (200.0, 200.0, 2)},
            {"0000000001": (100.0, 100.0, 1)},
            "2024-06-30", "2024-03-31",
            evaluator._prices_at_or_before(prices, "2024-06-30"),
            evaluator._prices_at_or_before(prices, "2024-03-31"),
        )
        self.assertAlmostEqual(score["institutional_value_flow"][0], 0.0)
        self.assertAlmostEqual(score["manager_breadth_change"][0], 1.0)


if __name__ == "__main__":
    unittest.main()
