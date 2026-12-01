import unittest

import insider_signal_eval as model


class InsiderFeatureTests(unittest.TestCase):
    def test_filing_date_is_strict_and_5b1_plans_are_excluded(self):
        events = [
            {"cik": "1", "filing_date": "2025-01-01", "code": "P", "value": 1000,
             "accession": "p1", "plan_10b5_1": False},
            {"cik": "1", "filing_date": "2025-01-15", "code": "S", "value": 400,
             "accession": "s1", "plan_10b5_1": False},
            {"cik": "1", "filing_date": "2025-01-20", "code": "P", "value": 9000,
             "accession": "same-day", "plan_10b5_1": False},
            {"cik": "1", "filing_date": "2025-01-10", "code": "P", "value": 5000,
             "accession": "plan", "plan_10b5_1": True},
        ]
        result = model.insider_features(model.index_events(events), "1", "2025-01-20", 1000)
        self.assertAlmostEqual(result["buy_flow_adv"], 1000 / 63000)
        self.assertAlmostEqual(result["net_flow_adv"], 600 / 63000)
        self.assertEqual(result["net_filing_count"], 0.0)

    def test_no_activity_scores_are_neutral(self):
        result = model.insider_features({}, "1", "2025-01-20", 1000)
        self.assertEqual(result, {name: 0.0 for name in model.SIGNALS})


if __name__ == "__main__":
    unittest.main()
