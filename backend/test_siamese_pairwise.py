import unittest

import numpy as np

from siamese_pairwise import PairwiseSiamese


def _cycle_data(seed: int, per_class: int) -> tuple[np.ndarray, np.ndarray]:
    rng = np.random.default_rng(seed)
    labels = np.repeat(np.arange(3), per_class)
    features = np.zeros((len(labels), 7))
    features[np.arange(len(labels)), labels] = 1.0
    features[:, 3:] = rng.normal(size=(len(labels), 4))
    return features, labels


def _cycle_pairs(labels: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    groups = [np.flatnonzero(labels == group) for group in range(3)]
    pairs = []
    for winner, loser in ((0, 1), (1, 2), (2, 0)):
        left, right = np.meshgrid(groups[winner], groups[loser], indexing="ij")
        pairs.append((left.ravel(), right.ravel()))
    return np.concatenate([row[0] for row in pairs]), np.concatenate([row[1] for row in pairs])


class PairwiseSiameseTests(unittest.TestCase):
    def test_preference_reverses_when_pair_order_is_swapped(self):
        rng = np.random.default_rng(4)
        left, right = rng.normal(size=(30, 5)), rng.normal(size=(30, 5))
        model = PairwiseSiamese(5, seed=9)
        forward = model.predict_pairs(left, right)
        reverse = model.predict_pairs(right, left)
        np.testing.assert_allclose(forward, -reverse, atol=1e-12)

    def test_learns_heldout_cyclic_preferences(self):
        train_x, train_y = _cycle_data(13, per_class=50)
        test_x, test_y = _cycle_data(113, per_class=20)
        winners, losers = _cycle_pairs(train_y)
        test_winners, test_losers = _cycle_pairs(test_y)
        model = PairwiseSiamese(7, embedding=8, hidden=12, seed=13,
                                learning_rate=0.003, weight_decay=0.0001)
        for epoch in range(10):
            model.fit_pairs(train_x, winners, losers, seed=13 + epoch,
                            epochs=1, pairs_per_epoch=4096, batch_size=256)
        accuracy = np.mean(model.predict_pairs(test_x[test_winners], test_x[test_losers]) > 0)
        self.assertGreater(accuracy, 0.95)

    def test_one_step_gradient_follows_finite_difference(self):
        x = np.asarray([[0.2, -0.4, 0.3], [0.7, 0.1, -0.2]])
        winners, losers = np.asarray([0]), np.asarray([1])
        model = PairwiseSiamese(3, embedding=2, hidden=3, seed=2,
                                learning_rate=0.0001, weight_decay=0.0)
        key, index = "E", (0, 0)
        original = model.params[key][index]
        epsilon = 1e-6
        model.params[key][index] = original + epsilon
        plus = np.logaddexp(0, -model.predict_pairs(x[winners], x[losers])[0])
        model.params[key][index] = original - epsilon
        minus = np.logaddexp(0, -model.predict_pairs(x[winners], x[losers])[0])
        model.params[key][index] = original
        finite_difference = (plus - minus) / (2 * epsilon)
        model._batch_update(x, winners, losers)
        update = model.params[key][index] - original
        self.assertLess(finite_difference * update, 0)  # Adam's descent step is opposite the gradient.


if __name__ == "__main__":
    unittest.main()
