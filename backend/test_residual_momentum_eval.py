import unittest

import numpy as np
import pandas as pd

import residual_momentum_eval as residual


class ResidualMomentumTests(unittest.TestCase):
    def test_positive_stock_specific_returns_rank_above_factor_followers(self):
        rng = np.random.default_rng(30)
        rows, n_names = 800, 40
        factor_values = rng.normal(0, 0.01, size=(rows, 2))
        stock_values = factor_values @ np.array([[1.2] * n_names, [-0.4] * n_names])
        stock_values += rng.normal(0, 0.0001, size=stock_values.shape)
        position = 700
        score_start = position - residual.SKIP - residual.MOMENTUM_WINDOW + 1
        score_stop = position - residual.SKIP + 1
        stock_values[score_start:score_stop, :10] += 0.001
        dates = pd.date_range("2020-01-01", periods=rows)
        stocks = pd.DataFrame(stock_values, index=dates, columns=[f"S{i}" for i in range(n_names)])
        factors = pd.DataFrame(factor_values, index=dates)
        scores = residual.residual_momentum_scores(stocks, factors, list(stocks.columns), position)
        self.assertGreater(float(np.mean(scores[:10])), float(np.mean(scores[10:])))

    def test_signal_ignores_returns_after_its_lock_date_and_skipped_month(self):
        rng = np.random.default_rng(31)
        rows, n_names = 800, 40
        dates = pd.date_range("2020-01-01", periods=rows)
        stocks = pd.DataFrame(rng.normal(0, 0.01, (rows, n_names)), index=dates)
        factors = pd.DataFrame(rng.normal(0, 0.01, (rows, 2)), index=dates)
        position = 700
        original = residual.residual_momentum_scores(stocks, factors, list(stocks.columns), position)
        changed = stocks.copy()
        changed.iloc[position - residual.SKIP + 1 :] = 100.0
        updated = residual.residual_momentum_scores(changed, factors, list(stocks.columns), position)
        np.testing.assert_allclose(original, updated, equal_nan=True)

    def test_insufficient_history_is_missing(self):
        dates = pd.date_range("2020-01-01", periods=100)
        stocks = pd.DataFrame(np.ones((100, 40)), index=dates)
        factors = pd.DataFrame(np.ones((100, 2)), index=dates)
        scores = residual.residual_momentum_scores(stocks, factors, list(stocks.columns), 90)
        self.assertTrue(np.isnan(scores).all())


if __name__ == "__main__":
    unittest.main()
