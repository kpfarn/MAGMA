"""Small shared-encoder Siamese ranker trained with pairwise returns."""

from __future__ import annotations

import numpy as np


class SiameseRanker:
    """A shared one-hidden-layer encoder with logistic pairwise ranking loss."""

    def __init__(self, n_features: int, *, hidden: int = 16, seed: int = 20261110,
                 learning_rate: float = 0.003, weight_decay: float = 0.001):
        rng = np.random.default_rng(seed)
        self.params = {
            "W1": rng.normal(0, np.sqrt(2.0 / n_features), size=(n_features, hidden)),
            "b1": np.zeros(hidden),
            "W2": rng.normal(0, np.sqrt(1.0 / hidden), size=(hidden, 1)),
            "b2": np.zeros(1),
        }
        self.moments = {key: np.zeros_like(value) for key, value in self.params.items()}
        self.variances = {key: np.zeros_like(value) for key, value in self.params.items()}
        self.learning_rate = learning_rate
        self.weight_decay = weight_decay
        self.step = 0

    def _encode(self, x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        x = np.asarray(x, dtype=float)
        hidden = np.tanh(x @ self.params["W1"] + self.params["b1"])
        score = (hidden @ self.params["W2"] + self.params["b2"]).ravel()
        return hidden, score

    def predict(self, features: np.ndarray) -> np.ndarray:
        return self._encode(features)[1]

    def _batch_update(self, x: np.ndarray, winners: np.ndarray, losers: np.ndarray) -> float:
        hidden, score = self._encode(x)
        difference = score[winners] - score[losers]
        # d/d(diff) softplus(-diff) = -sigmoid(-diff)
        grad_difference = -1.0 / (1.0 + np.exp(np.clip(difference, -40.0, 40.0)))
        grad_score = np.zeros(len(score), dtype=float)
        np.add.at(grad_score, winners, grad_difference / len(winners))
        np.add.at(grad_score, losers, -grad_difference / len(losers))

        grad = {}
        grad["W2"] = hidden.T @ grad_score[:, None] + self.weight_decay * self.params["W2"]
        grad["b2"] = np.asarray([grad_score.sum()])
        grad_hidden = (grad_score[:, None] @ self.params["W2"].T) * (1.0 - hidden * hidden)
        grad["W1"] = x.T @ grad_hidden + self.weight_decay * self.params["W1"]
        grad["b1"] = grad_hidden.sum(axis=0)

        self.step += 1
        beta1, beta2, eps = 0.9, 0.999, 1e-8
        for key, value in grad.items():
            self.moments[key] = beta1 * self.moments[key] + (1.0 - beta1) * value
            self.variances[key] = beta2 * self.variances[key] + (1.0 - beta2) * value * value
            mhat = self.moments[key] / (1.0 - beta1**self.step)
            vhat = self.variances[key] / (1.0 - beta2**self.step)
            self.params[key] -= self.learning_rate * mhat / (np.sqrt(vhat) + eps)
        return float(np.mean(np.logaddexp(0.0, -difference)))

    def fit_fold(self, features: np.ndarray, returns: np.ndarray, *, seed: int,
                 epochs: int = 4, pairs_per_fold: int = 512, batch_size: int = 256) -> dict:
        """Online update on one completed fold; caller predicts before fitting it."""
        x = np.asarray(features, dtype=float)
        y = np.asarray(returns, dtype=float)
        n = len(y)
        if x.ndim != 2 or x.shape[0] != n:
            raise ValueError("features and returns must have the same row count")
        i, j = np.triu_indices(n, k=1)
        valid = np.isfinite(y[i]) & np.isfinite(y[j]) & (y[i] != y[j])
        i, j = i[valid], j[valid]
        if len(i) == 0:
            return {"pairs": 0, "loss": None}
        wins_i = np.where(y[i] > y[j], i, j)
        loses_j = np.where(y[i] > y[j], j, i)
        rng = np.random.default_rng(seed)
        take = min(pairs_per_fold, len(wins_i))
        chosen = rng.choice(len(wins_i), size=take, replace=False)
        winners, losers = wins_i[chosen], loses_j[chosen]
        losses = []
        for _ in range(epochs):
            order = rng.permutation(take)
            for start in range(0, take, batch_size):
                batch = order[start : start + batch_size]
                losses.append(self._batch_update(x, winners[batch], losers[batch]))
        return {"pairs": int(take), "loss": float(np.mean(losses)) if losses else None}
