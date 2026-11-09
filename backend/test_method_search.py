"""Tests for the method-search signal/portfolio helpers."""

import unittest

import numpy as np

try:
    import method_search as search
except ImportError:
    from . import method_search as search


def fold(date: str, link: list[float], expected: list[float], momentum: list[float],
         forward: list[float]) -> dict:
    return {
        "date": date,
        "names": [f"N{i}" for i in range(len(forward))],
        "scores": {
            "future_link": link,
            "future_link_expected": expected,
            "momentum_126_skip21": momentum,
            "low_volatility": [-value for value in momentum],
            "low_downside_frequency": [-value for value in momentum],
            "resilience": list(momentum),
        },
        "forward_return": forward,
        "volatility": [0.01] * len(forward),
        "drawdown": [-0.01] * len(forward),
    }


class SplitTests(unittest.TestCase):
    def test_split_uses_calendar_boundaries(self):
        folds = [
            fold("2021-12-31", [1, 2, 3, 4], [1, 2, 3, 4], [4, 3, 2, 1], [1, 2, 3, 4]),
            fold("2022-01-03", [1, 2, 3, 4], [1, 2, 3, 4], [4, 3, 2, 1], [1, 2, 3, 4]),
            fold("2024-01-02", [1, 2, 3, 4], [1, 2, 3, 4], [4, 3, 2, 1], [1, 2, 3, 4]),
        ]
        parts = search.split_folds(folds)
        self.assertEqual(len(parts["development"]), 1)
        self.assertEqual(len(parts["validation"]), 1)
        self.assertEqual(len(parts["holdout"]), 1)


class SignalTests(unittest.TestCase):
    def test_candidates_include_residual_and_blends(self):
        sample = fold("2024-01-02", [1, 2, 3, 4], [1, 2, 3, 4], [1, 2, 3, 4], [1, 2, 3, 4])
        names = set(search.candidate_signals(sample))
        self.assertIn("future_link_expected_momentum_resid", names)
        self.assertIn("blend_fl_expected_0.5", names)
        self.assertEqual(len(names), 10 + len(search.BLEND_WEIGHTS))

    def test_residual_is_orthogonal_to_momentum(self):
        sample = fold("2024-01-02", [1, 4, 2, 8, 3], [1, 4, 2, 8, 3], [2, 8, 4, 16, 6], [0, 1, 0, 1, 0])
        residual = search.candidate_signals(sample)["future_link_expected_momentum_resid"]
        self.assertAlmostEqual(float(np.dot(residual, [2, 8, 4, 16, 6])), 0.0, places=6)


class PortfolioTests(unittest.TestCase):
    def test_first_fold_charges_full_turnover_and_then_holds(self):
        sample = [
            fold("2024-01-02", [4, 3, 2, 1], [4, 3, 2, 1], [1, 1, 1, 1], [0.1, 0.2, 0.3, 0.4]),
            fold("2024-02-02", [4, 3, 2, 1], [4, 3, 2, 1], [1, 1, 1, 1], [0.1, 0.2, 0.3, 0.4]),
        ]
        net, excess = search.portfolio_returns(sample, "future_link", top_n=2)
        self.assertAlmostEqual(net[0], 0.15 - 10 / 10000)
        self.assertAlmostEqual(net[1], 0.15)
        self.assertAlmostEqual(excess[1], 0.15 - np.mean([0.1, 0.2, 0.3, 0.4]))

    def test_identical_signal_has_zero_incremental(self):
        sample = [fold("2024-01-02", [4, 3, 2, 1], [4, 3, 2, 1], [4, 3, 2, 1], [0.1, 0.2, 0.3, 0.4])]
        result = search.incremental(sample, "future_link", top_n=2, seed=1)
        self.assertAlmostEqual(result["mean"], 0.0)


class AlphaTests(unittest.TestCase):
    def test_alpha_recovers_known_intercept(self):
        rng = np.random.default_rng(3)
        folds = []
        for _ in range(40):
            momentum = rng.normal(0, 1, 6).tolist()
            forward = rng.normal(0, 0.02, 6)
            folds.append(fold("2024-01-02", momentum, momentum, momentum, forward.tolist()))
        excess = [0.004 + rng.normal(0, 0.002) for _ in folds]
        result = search.factor_alpha(folds, excess, top_n=2)
        self.assertAlmostEqual(result["alpha"], 0.004, places=3)


if __name__ == "__main__":
    unittest.main()
