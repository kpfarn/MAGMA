import unittest

import numpy as np

import portfolio_stress as stress


class PathStatsTests(unittest.TestCase):
    def test_tail_statistics_use_worst_tenth(self):
        values = [-0.10, -0.05, -0.02, 0.01, 0.02, 0.03, 0.04, 0.05, 0.06, 0.07]
        result = stress.path_stats(values)
        self.assertEqual(result["n"], 10)
        self.assertAlmostEqual(result["var_10"], -0.055)
        self.assertAlmostEqual(result["expected_shortfall_10"], -0.10)
        self.assertAlmostEqual(result["worst_month"], -0.10)

    def test_zero_returns_have_zero_drawdown(self):
        result = stress.path_stats([0.0, 0.0, 0.0])
        self.assertEqual(result["max_drawdown"], 0.0)
        self.assertEqual(result["expected_shortfall_10"], 0.0)


class PairedComparisonTests(unittest.TestCase):
    def test_identical_series_have_zero_observed_difference(self):
        values = np.linspace(-0.08, 0.09, 48).tolist()
        result = stress.paired_tail_comparison(values, values, seed=9, samples=100)
        self.assertAlmostEqual(result["mean_monthly_difference"], 0.0)
        self.assertAlmostEqual(result["expected_shortfall_10_difference"], 0.0)
        np.testing.assert_allclose(result["mean_difference_ci95"], [0.0, 0.0])

    def test_rejects_unpaired_series(self):
        with self.assertRaises(ValueError):
            stress.paired_tail_comparison([0.1], [0.1, 0.2], seed=1)


class CohortRobustnessTests(unittest.TestCase):
    def test_compares_only_shared_dates_and_keeps_costs_separate(self):
        reports = {}
        for cohort in ("100 names", "200 names"):
            records = []
            for index in range(12):
                baseline = 0.01 * (index - 5)
                models = {}
                for model, adjustment in (
                    ("momentum_126_skip21", 0.0),
                    ("future_link_expected", 0.002),
                    ("low_volatility", -0.001),
                    ("low_downside_frequency", 0.001),
                ):
                    models[model] = {"net_top_return": {
                        "10": baseline + adjustment,
                        "25": baseline + adjustment - 0.001,
                    }}
                records.append({"date": f"2020-{index + 1:02d}-01", "models": models})
            reports[cohort] = {"records": records}
        result = stress.evaluate_cohorts(reports, bootstrap_samples=100)
        self.assertEqual(result["100 names"]["folds"], 12)
        section = result["100 names"]["splits"]["all"]
        self.assertEqual(section["models"]["momentum_126_skip21"]["10"]["n"], 12)
        self.assertAlmostEqual(
            section["paired_vs_momentum"]["future_link_expected"]["10"]["mean_monthly_difference"],
            0.002,
        )
        self.assertAlmostEqual(
            section["models"]["momentum_126_skip21"]["25"]["mean_monthly"],
            section["models"]["momentum_126_skip21"]["10"]["mean_monthly"] - 0.001,
        )


if __name__ == "__main__":
    unittest.main()
