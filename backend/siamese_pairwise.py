"""A shared item encoder with an antisymmetric, pair-conditioned comparator."""

from __future__ import annotations

import numpy as np


class PairwiseSiamese:
    """Compare two items using shared embeddings and nonlinear interactions.

    The comparator is explicitly antisymmetric: swapping its two inputs negates
    the logit. Unlike a scalar RankNet, it can represent context-dependent and
    cyclic preferences that cannot be expressed by one score per item.
    """

    def __init__(self, n_features: int, *, embedding: int = 12, hidden: int = 16,
                 seed: int = 20261110, learning_rate: float = 0.002,
                 weight_decay: float = 0.001):
        rng = np.random.default_rng(seed)
        self.params = {
            "E": rng.normal(0, np.sqrt(2.0 / n_features), (n_features, embedding)),
            "eb": np.zeros(embedding),
            "C1": rng.normal(0, np.sqrt(2.0 / (3 * embedding)), (3 * embedding, hidden)),
            "cb1": np.zeros(hidden),
            "C2": rng.normal(0, np.sqrt(1.0 / hidden), (hidden, 1)),
            "cb2": np.zeros(1),
        }
        self.moments = {k: np.zeros_like(v) for k, v in self.params.items()}
        self.variances = {k: np.zeros_like(v) for k, v in self.params.items()}
        self.learning_rate = learning_rate
        self.weight_decay = weight_decay
        self.step = 0

    def _encode(self, x: np.ndarray) -> np.ndarray:
        return np.tanh(np.asarray(x, dtype=float) @ self.params["E"] + self.params["eb"])

    def _compare_encoded(self, left: np.ndarray, right: np.ndarray) -> tuple[np.ndarray, dict]:
        difference = left - right
        absolute = np.abs(difference)
        product = left * right
        forward = np.concatenate((difference, absolute, product), axis=1)
        reverse = np.concatenate((-difference, absolute, product), axis=1)
        hidden_f = np.tanh(forward @ self.params["C1"] + self.params["cb1"])
        hidden_r = np.tanh(reverse @ self.params["C1"] + self.params["cb1"])
        g_forward = (hidden_f @ self.params["C2"] + self.params["cb2"]).ravel()
        g_reverse = (hidden_r @ self.params["C2"] + self.params["cb2"]).ravel()
        return 0.5 * (g_forward - g_reverse), {
            "left": left, "right": right, "difference": difference,
            "hidden_f": hidden_f, "hidden_r": hidden_r,
            "forward": forward, "reverse": reverse,
        }

    def predict_pairs(self, left: np.ndarray, right: np.ndarray) -> np.ndarray:
        return self._compare_encoded(self._encode(left), self._encode(right))[0]

    def _batch_update(self, x: np.ndarray, winners: np.ndarray, losers: np.ndarray) -> float:
        left_x, right_x = x[winners], x[losers]
        left, right = self._encode(left_x), self._encode(right_x)
        logits, cache = self._compare_encoded(left, right)
        grad_logit = -1.0 / (1.0 + np.exp(np.clip(logits, -40.0, 40.0)))

        grad = {key: np.zeros_like(value) for key, value in self.params.items()}
        grad_q = []
        for suffix, hidden_key, input_key, scale in (
            ("f", "hidden_f", "forward", 0.5),
            ("r", "hidden_r", "reverse", -0.5),
        ):
            upstream = (grad_logit * scale)[:, None]
            hidden = cache[hidden_key]
            grad[f"C2_{suffix}"] = hidden.T @ upstream
            grad[f"cb2_{suffix}"] = upstream.sum(axis=0)
            grad_hidden = (upstream @ self.params["C2"].T) * (1.0 - hidden * hidden)
            grad[f"C1_{suffix}"] = cache[input_key].T @ grad_hidden
            grad[f"cb1_{suffix}"] = grad_hidden.sum(axis=0)
            grad_q.append(grad_hidden @ self.params["C1"].T)

        # Merge gradients from the two comparator orientations.
        for key in ("C1", "cb1", "C2", "cb2"):
            grad[key] = sum(grad.pop(f"{key}_{suffix}") for suffix in ("f", "r"))
        grad["C1"] /= len(winners)
        grad["C2"] /= len(winners)
        grad["cb1"] /= len(winners)
        grad["cb2"] /= len(winners)

        qf, qr = grad_q
        width = left.shape[1]
        sign = np.sign(cache["difference"])
        grad_left = (
            qf[:, :width] - qr[:, :width]
            + (qf[:, width:2 * width] + qr[:, width:2 * width]) * sign
            + (qf[:, 2 * width:] + qr[:, 2 * width:]) * right
        )
        grad_right = (
            -qf[:, :width] + qr[:, :width]
            - (qf[:, width:2 * width] + qr[:, width:2 * width]) * sign
            + (qf[:, 2 * width:] + qr[:, 2 * width:]) * left
        )
        grad_left *= 1.0 - left * left
        grad_right *= 1.0 - right * right
        grad["E"] = (left_x.T @ grad_left + right_x.T @ grad_right) / len(winners)
        grad["eb"] = (grad_left + grad_right).sum(axis=0) / len(winners)

        for key in ("E", "C1", "C2"):
            grad[key] += self.weight_decay * self.params[key]
        self.step += 1
        beta1, beta2, eps = 0.9, 0.999, 1e-8
        for key, value in grad.items():
            self.moments[key] = beta1 * self.moments[key] + (1.0 - beta1) * value
            self.variances[key] = beta2 * self.variances[key] + (1.0 - beta2) * value * value
            mhat = self.moments[key] / (1.0 - beta1**self.step)
            vhat = self.variances[key] / (1.0 - beta2**self.step)
            self.params[key] -= self.learning_rate * mhat / (np.sqrt(vhat) + eps)
        return float(np.mean(np.logaddexp(0.0, -logits)))

    def fit_pairs(self, features: np.ndarray, winners: np.ndarray, losers: np.ndarray, *,
                  seed: int, epochs: int = 4, pairs_per_epoch: int = 1024,
                  batch_size: int = 256) -> dict:
        x = np.asarray(features, dtype=float)
        winners, losers = np.asarray(winners, dtype=int), np.asarray(losers, dtype=int)
        if x.ndim != 2 or len(winners) != len(losers):
            raise ValueError("expected a feature matrix and equally sized pair-index arrays")
        if len(winners) == 0:
            return {"pairs": 0, "loss": None}
        rng = np.random.default_rng(seed)
        take = min(pairs_per_epoch, len(winners))
        chosen = rng.choice(len(winners), size=take, replace=False)
        losses = []
        for _ in range(epochs):
            order = rng.permutation(chosen)
            for start in range(0, take, batch_size):
                batch = order[start:start + batch_size]
                losses.append(self._batch_update(x, winners[batch], losers[batch]))
        return {"pairs": int(take), "loss": float(np.mean(losses)) if losses else None}

    def fit_fold(self, features: np.ndarray, returns: np.ndarray, *, seed: int,
                 epochs: int = 4, pairs_per_fold: int = 512, batch_size: int = 256) -> dict:
        y = np.asarray(returns, dtype=float)
        i, j = np.triu_indices(len(y), k=1)
        valid = np.isfinite(y[i]) & np.isfinite(y[j]) & (y[i] != y[j])
        i, j = i[valid], j[valid]
        winners = np.where(y[i] > y[j], i, j)
        losers = np.where(y[i] > y[j], j, i)
        return self.fit_pairs(features, winners, losers, seed=seed, epochs=epochs,
                              pairs_per_epoch=pairs_per_fold, batch_size=batch_size)
