"""Tests for the point-in-time sector ETF exposure graph."""

import unittest

import numpy as np
import pandas as pd

try:
    import sector_etf_graph as sector
except ImportError:
    from . import sector_etf_graph as sector


class SectorETFGraphTests(unittest.TestCase):
    def test_sector_exposure_features_are_finite_and_keep_control_layout(self):
        rng = np.random.default_rng(71)
        index = pd.date_range("2024-01-01", periods=126, freq="B")
        spy = rng.normal(0.0002, 0.008, len(index))
        xlf = rng.normal(0.0003, 0.012, len(index))
        xlk = rng.normal(0.0004, 0.014, len(index))
        factors = pd.DataFrame({"SPY": spy, "XLF": xlf, "XLK": xlk}, index=index)
        stocks = pd.DataFrame({
            "BANK_A": 0.9 * spy + 0.8 * xlf + rng.normal(0, 0.003, len(index)),
            "BANK_B": 0.8 * spy + 0.7 * xlf + rng.normal(0, 0.003, len(index)),
            "TECH_A": 1.1 * spy + 0.9 * xlk + rng.normal(0, 0.003, len(index)),
            "TECH_B": 1.0 * spy + 0.8 * xlk + rng.normal(0, 0.003, len(index)),
        }, index=index)

        features, diagnostics = sector.sector_graph_features(stocks, factors)

        self.assertEqual(features.shape, (4, 14))
        self.assertTrue(np.isfinite(features).all())
        self.assertIn("SPY", diagnostics["available_etfs"])
        self.assertGreater(diagnostics["stable_peer_edges"], 0)

    def test_missing_sector_etf_is_omitted_without_breaking_feature_shape(self):
        rng = np.random.default_rng(72)
        index = pd.date_range("2024-01-01", periods=126, freq="B")
        factors = pd.DataFrame({"SPY": rng.normal(0, 0.01, 126)}, index=index)
        stocks = pd.DataFrame(rng.normal(0, 0.01, (126, 5)), index=index)
        features, diagnostics = sector.sector_graph_features(stocks, factors)
        self.assertEqual(features.shape, (5, 14))
        self.assertEqual(diagnostics["sector_etfs"], [])
        self.assertTrue(np.isfinite(features).all())


if __name__ == "__main__":
    unittest.main()
