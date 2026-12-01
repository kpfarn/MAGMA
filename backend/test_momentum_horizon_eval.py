import unittest

import numpy as np
import pandas as pd

import momentum_horizon_eval as horizons


class MomentumSignalTests(unittest.TestCase):
    def test_signal_ends_at_skip_boundary_and_ignores_recent_returns(self):
        values = np.arange(1.0, 15.0).reshape(-1, 1) / 1000
        frame = pd.DataFrame(values, columns=["A"])
        score = horizons.momentum_signal(frame, ["A"], position=13, lookback=10, skip=3)
        expected = values[13 - 10 + 1 : 13 - 3 + 1].sum()
        self.assertAlmostEqual(score[0], float(expected))
        changed = frame.copy()
        changed.iloc[-3:] = 100.0
        changed_score = horizons.momentum_signal(changed, ["A"], position=13, lookback=10, skip=3)
        np.testing.assert_allclose(score, changed_score)

    def test_insufficient_history_is_missing(self):
        frame = pd.DataFrame({"A": np.zeros(40)})
        score = horizons.momentum_signal(frame, ["A"], position=10, lookback=21, skip=5)
        self.assertTrue(np.isnan(score[0]))

    def test_52_week_high_score_is_current_close_over_trailing_high(self):
        close = pd.DataFrame({"A": [8.0, 10.0, 9.0, 9.5]})
        score = horizons.high_signal(close, ["A"], position=3, lookback=4)
        self.assertAlmostEqual(score[0], 0.95)


class PortfolioReturnTests(unittest.TestCase):
    def test_identical_scores_produce_same_costed_returns(self):
        names = [f"S{i}" for i in range(40)]
        base = np.arange(40, dtype=float)
        fold = {
            "date": "2020-01-01",
            "names": names,
            "eligible_indices": np.arange(40),
            "scores": {model: base.copy() for model in horizons.MODELS},
            "forward_return": np.linspace(-0.1, 0.1, 40),
        }
        result = horizons.portfolio_returns([fold])
        for model in horizons.MODELS:
            self.assertEqual(result["returns"][model]["10"], result["returns"]["momentum_126_skip21"]["10"])
        self.assertAlmostEqual(
            result["returns"]["momentum_126_skip21"]["10"][0],
            np.mean(np.linspace(-0.1, 0.1, 40)[20:]) - 0.001,
        )


if __name__ == "__main__":
    unittest.main()
