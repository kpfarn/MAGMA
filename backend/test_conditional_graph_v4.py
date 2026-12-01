"""Tests for the factor-residualized, stable conditional graph."""

import unittest

import numpy as np
import pandas as pd

try:
    import conditional_graph_v4 as v4
except ImportError:
    from . import conditional_graph_v4 as v4


class ConditionalGraphTests(unittest.TestCase):
    def test_factor_residualization_removes_rank_one_common_component(self):
        rng = np.random.default_rng(51)
        time_factor = rng.normal(size=100)
        loadings = rng.normal(size=8)
        returns = np.outer(time_factor, loadings)
        residual = v4.factor_residuals(returns, n_factors=1)
        np.testing.assert_allclose(residual, 0.0, atol=1e-12)

    def test_var_recovers_a_conditional_directional_link(self):
        rng = np.random.default_rng(52)
        returns = rng.normal(0.0, 0.01, size=(240, 8))
        returns[1:, 1] += 0.8 * returns[:-1, 0]
        coefficients = v4.fit_var_coefficients(returns, alpha=1.0, n_factors=0)
        self.assertGreater(coefficients[0, 1], 0.1)
        self.assertNotAlmostEqual(coefficients[1, 0], coefficients[0, 1], places=2)

    def test_adjacency_is_stable_sparse_and_uses_target_source_orientation(self):
        rng = np.random.default_rng(53)
        returns = rng.normal(0.0, 0.01, size=(240, 8))
        returns[1:, 1] += 0.8 * returns[:-1, 0]
        adjacency, diagnostics = v4.conditional_adjacency(
            returns, top_k=2, alpha=1.0, n_factors=0
        )
        self.assertGreater(adjacency[1, 0], 0.0)
        self.assertEqual(diagnostics["stable_edges"], int(np.count_nonzero(adjacency)))
        self.assertTrue((np.count_nonzero(adjacency, axis=1) <= 2).all())
        self.assertTrue(np.isfinite(adjacency).all())

    def test_node_features_keep_v3_baseline_column_layout(self):
        rng = np.random.default_rng(54)
        returns = pd.DataFrame(
            rng.normal(0.0, 0.01, size=(126, 8)),
            columns=[f"N{i}" for i in range(8)],
        )
        adjacency = np.zeros((8, 8))
        adjacency[1, 0] = 0.2
        features = v4.node_features(adjacency, returns)
        self.assertEqual(features.shape, (8, 14))
        self.assertTrue(np.isfinite(features).all())


if __name__ == "__main__":
    unittest.main()
