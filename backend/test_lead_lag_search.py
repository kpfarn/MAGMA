"""Tests for the lead-lag matrix orientation and graph helpers."""

from __future__ import annotations

import unittest

import numpy as np
import pandas as pd

try:
    import graph_variants as gv
    import lead_lag_search as lls
except ImportError:
    from . import graph_variants as gv
    from . import lead_lag_search as lls


class LeadMatrixTests(unittest.TestCase):
    def test_pair_direction(self):
        rng = np.random.default_rng(7)
        x = rng.normal(size=200)
        leader = pd.DataFrame({"x": x})
        follower = pd.DataFrame({"x": np.roll(x, 1)})
        follower.iloc[0, 0] = 0.0
        lead, strength = lls.lead_matrix_pair(leader, follower, 1)
        self.assertEqual(lead.shape, (1, 1))
        self.assertGreater(lead[0, 0], 0.9)

    def test_sparse_graph_orientation(self):
        lead = np.zeros((2, 2))
        strength = np.zeros((2, 2))
        lead[0, 1] = 0.8
        strength[0, 1] = 10.0
        adjacency = gv.sparse_graph(lead, strength, None, top_k=1, margin=0.05, min_t=2.5)
        self.assertGreater(adjacency[1, 0], 0.0)
        self.assertEqual(adjacency[0, 1], 0.0)

    def test_conditional_shapes(self):
        rng = np.random.default_rng(11)
        frame = pd.DataFrame(rng.normal(size=(150, 6)), columns=list("abcdef"))
        for mode in ("downside", "tail"):
            lead, strength = lls.lead_matrix_conditional(frame, 2, mode)
            self.assertEqual(lead.shape, (6, 6))
            self.assertEqual(strength.shape, (6, 6))


class PowerVectorTests(unittest.TestCase):
    def test_normalised_and_finite(self):
        matrix = np.array([[0.0, 2.0], [1.0, 0.0]])
        vector = lls._power_vector(matrix)
        self.assertEqual(vector.shape, (2,))
        self.assertTrue(np.isfinite(vector).all())
        self.assertGreater(vector.sum(), 0.0)


if __name__ == "__main__":
    unittest.main()
