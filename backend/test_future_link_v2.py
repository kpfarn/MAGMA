"""Tests for the future-link v2 edge-weight and direct-bridge helpers."""

import unittest

import numpy as np
import pandas as pd

try:
    import future_link_v2 as v2
except ImportError:
    from . import future_link_v2 as v2


class RidgeTests(unittest.TestCase):
    def test_ridge_recovers_a_linear_weight_relationship(self):
        rng = np.random.default_rng(3)
        features = rng.normal(0.0, 1.0, (500, 4))
        target = 0.1 + features @ np.array([0.2, -0.1, 0.05, 0.0])
        model = v2.fit_ridge(features, target, alpha=0.0)
        prediction = v2.predict_ridge(model, features)
        np.testing.assert_allclose(prediction, target, atol=1e-8)

    def test_constant_fallback_handles_empty_targets(self):
        model = v2.fit_ridge(np.empty((0, 2)), np.empty(0))
        np.testing.assert_allclose(v2.predict_ridge(model, np.ones((3, 2))), 0.0)


class RegressionPairTests(unittest.TestCase):
    def test_retention_sampling_keeps_positives_and_caps_negatives(self):
        example = {
            "current_edge": np.array([True, True, True, False]),
            "next_weight": np.array([0.4, 0.0, 0.2, 0.0]),
            "features": np.arange(8, dtype=float).reshape(4, 2),
        }
        features, target = v2.regression_pairs([example], formation=False, seed=1)
        self.assertEqual(features.shape[1], 2)
        self.assertEqual(len(target), 3)
        self.assertTrue((target > 0).any())


class WeightedAdjacencyTests(unittest.TestCase):
    def test_predictions_are_non_negative_and_top_k_sparse(self):
        rng = np.random.default_rng(7)
        n = 6
        snapshot = {
            "names": [f"N{i}" for i in range(n)],
            "adjacency": np.zeros((n, n)),
            "pair_features": rng.normal(0, 1, (n, n, 5)),
        }
        snapshot["adjacency"][0, 1] = 0.3
        dense, sparse = v2.weighted_adjacency(
            snapshot, {"constant": 0.2}, {"constant": 0.1}, "ridge", top_k=2
        )
        self.assertEqual(dense.shape, (n, n))
        self.assertTrue((dense >= 0).all())
        self.assertTrue((sparse >= 0).all())
        self.assertTrue((np.count_nonzero(sparse, axis=1) <= 2).all())


class DirectFeatureTests(unittest.TestCase):
    def test_direct_features_are_finite(self):
        rng = np.random.default_rng(11)
        n = 6
        returns = pd.DataFrame(rng.normal(0, 0.01, (80, n)), columns=[f"N{i}" for i in range(n)])
        adjacency = np.zeros((n, n))
        adjacency[0, 1] = 0.2
        prediction = np.abs(rng.normal(0.05, 0.02, (n, n)))
        np.fill_diagonal(prediction, 0.0)
        features = v2.direct_features(
            {"names": list(returns.columns), "adjacency": adjacency}, returns, prediction, top_k=2
        )
        self.assertEqual(features.shape[0], n)
        self.assertTrue(np.isfinite(features).all())


class ZScoreTests(unittest.TestCase):
    def test_zscore_is_cross_sectional(self):
        values = np.array([[1.0, 10.0], [3.0, 30.0], [5.0, 50.0]])
        scaled = v2.zscore(values)
        np.testing.assert_allclose(scaled.mean(axis=0), 0.0, atol=1e-10)


if __name__ == "__main__":
    unittest.main()
