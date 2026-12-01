import unittest

import numpy as np

from siamese_ranker import SiameseRanker


class SiameseRankerTests(unittest.TestCase):
    def test_shared_encoder_learns_a_simple_pairwise_order(self):
        rng = np.random.default_rng(70)
        x = rng.uniform(-1, 1, size=(80, 4))
        y = 1.5 * x[:, 0] - 0.2 * x[:, 1] + rng.normal(0, 0.05, size=80)
        model = SiameseRanker(4, hidden=12, seed=8, learning_rate=0.01, weight_decay=0.0001)
        initial = model.predict(x)
        initial_corr = np.corrcoef(initial, y)[0, 1]
        model.fit_fold(x, y, seed=8, epochs=30, pairs_per_fold=1000, batch_size=256)
        fitted = model.predict(x)
        self.assertTrue(np.isfinite(fitted).all())
        self.assertGreater(np.corrcoef(fitted, y)[0, 1], initial_corr + 0.1)

    def test_deterministic_for_fixed_seed_and_pair_sample(self):
        rng = np.random.default_rng(71)
        x = rng.normal(size=(40, 3))
        y = x[:, 0] + rng.normal(0, 0.1, size=40)
        first = SiameseRanker(3, seed=12)
        second = SiameseRanker(3, seed=12)
        first.fit_fold(x, y, seed=99, epochs=3, pairs_per_fold=200)
        second.fit_fold(x, y, seed=99, epochs=3, pairs_per_fold=200)
        np.testing.assert_allclose(first.predict(x), second.predict(x))

    def test_equal_labels_do_not_produce_invalid_gradients(self):
        x = np.arange(60, dtype=float).reshape(20, 3)
        y = np.ones(20)
        model = SiameseRanker(3, seed=5)
        result = model.fit_fold(x, y, seed=5)
        self.assertEqual(result["pairs"], 0)
        self.assertTrue(np.isfinite(model.predict(x)).all())


if __name__ == "__main__":
    unittest.main()
