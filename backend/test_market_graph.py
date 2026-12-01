"""Tests for the cross-asset graph stress buy signal."""

import unittest

import numpy as np
import pandas as pd

try:
    import market_graph as mg
except ImportError:
    from . import market_graph as mg


class CorrelationFeatureTests(unittest.TestCase):
    def test_independent_assets_have_low_absorption(self):
        rng = np.random.default_rng(11)
        returns = pd.DataFrame(rng.normal(0.0, 1.0, (800, 4)))
        absorption, average = mg._correlation_features(returns)
        self.assertAlmostEqual(absorption, 1 / 4, delta=0.06)
        self.assertLess(abs(average), 0.10)

    def test_perfectly_common_factor_has_high_absorption(self):
        rng = np.random.default_rng(12)
        common = rng.normal(0.0, 1.0, 800)
        returns = pd.DataFrame(
            {f"A{i}": common + 0.05 * rng.normal(0.0, 1.0, 800) for i in range(4)}
        )
        absorption, average = mg._correlation_features(returns)
        self.assertGreater(absorption, 0.95)
        self.assertGreater(average, 0.95)

    def test_identical_assets_have_unit_absorption(self):
        rng = np.random.default_rng(13)
        common = rng.normal(0.0, 1.0, 500)
        returns = pd.DataFrame({name: common for name in "ABCD"})
        absorption, _ = mg._correlation_features(returns)
        self.assertAlmostEqual(absorption, 1.0, places=8)


class LookaheadTests(unittest.TestCase):
    def test_graph_stress_at_t_does_not_use_future_prices(self):
        rng = np.random.default_rng(21)
        dates = pd.date_range("2020-01-01", periods=260, freq="B")
        prices = pd.DataFrame(
            {
                name: 100 * np.exp(np.cumsum(rng.normal(0.0, 0.01, len(dates))))
                for name in ("A", "B", "C")
            },
            index=dates,
        )
        before = mg.graph_stress(prices, assets=("A", "B", "C"), window=30)
        changed = prices.copy()
        changed.iloc[200:] *= 1.5
        after = mg.graph_stress(changed, assets=("A", "B", "C"), window=30)
        cutoff = dates[200]
        pd.testing.assert_series_equal(
            before.loc[:cutoff, "absorption"],
            after.loc[:cutoff, "absorption"],
            check_names=False,
        )


class SignalRuleTests(unittest.TestCase):
    def _prices(self, n=60):
        dates = pd.date_range("2024-01-01", periods=n, freq="B")
        close = pd.Series(100.0 + np.arange(n, dtype=float), index=dates)
        return pd.DataFrame({"SPY": close, "VIX": 0.0}, index=dates)

    def test_crossing_keeps_first_day_of_a_stress_run(self):
        prices = self._prices()
        stress = pd.Series(0.0, index=prices.index)
        stress.iloc[10:21] = 1.0
        frame = mg.apply_signal_rules(
            prices, stress, prices["VIX"], stress_pct=0.9, vix_threshold=999.0, ma_window=5
        )
        self.assertEqual(int(frame["signal"].sum()), 1)
        self.assertTrue(bool(frame["signal"].iloc[10]))

    def test_dedup_drops_a_second_crossing_inside_the_window(self):
        prices = self._prices()
        stress = pd.Series(0.0, index=prices.index)
        stress.iloc[10:21] = 1.0
        stress.iloc[30:41] = 1.0
        tight = mg.apply_signal_rules(
            prices, stress, prices["VIX"], stress_pct=0.9, vix_threshold=999.0,
            ma_window=5, dedup_days=5,
        )
        wide = mg.apply_signal_rules(
            prices, stress, prices["VIX"], stress_pct=0.9, vix_threshold=999.0,
            ma_window=5, dedup_days=35,
        )
        self.assertEqual(int(tight["signal"].sum()), 2)
        self.assertEqual(int(wide["signal"].sum()), 1)

    def test_no_dedup_keeps_every_fresh_crossing(self):
        prices = self._prices()
        stress = pd.Series(0.0, index=prices.index)
        stress.iloc[10:21] = 1.0
        stress.iloc[30:41] = 1.0
        frame = mg.apply_signal_rules(
            prices, stress, prices["VIX"], stress_pct=0.9, vix_threshold=999.0,
            ma_window=5, dedup_days=0,
        )
        self.assertEqual(int(frame["signal"].sum()), 2)
        self.assertTrue(bool(frame["signal"].iloc[10]))
        self.assertTrue(bool(frame["signal"].iloc[30]))

    def test_v2_config_has_no_dedup_and_separate_artifacts(self):
        self.assertEqual(mg.DEFAULT["dedup_days"], 0)
        self.assertEqual(mg.PROTOCOL, "cross-asset-graph-stress-buy-v2")
        self.assertTrue(mg.FORWARD_PATH.endswith("market_graph_buy_v2_forward.json"))
        self.assertNotEqual(mg.FORWARD_PATH, mg.V1_LEDGER)

    def test_vix_channel_can_trigger_without_graph_stress(self):
        prices = self._prices()
        stress = pd.Series(0.0, index=prices.index)
        prices.loc[prices.index[10], "VIX"] = 35.0
        frame = mg.apply_signal_rules(
            prices, stress, prices["VIX"], stress_pct=1.1, vix_threshold=30.0, ma_window=5
        )
        self.assertTrue(bool(frame["signal"].iloc[10]))


class EventStudyTests(unittest.TestCase):
    def test_entry_is_next_session_and_return_uses_entry_price(self):
        dates = pd.date_range("2024-01-01", periods=20, freq="B")
        close = pd.Series(100.0 + np.arange(20, dtype=float), index=dates)
        prices = pd.DataFrame({"SPY": close, "VIX": 0.0}, index=dates)
        signal = pd.DataFrame(False, index=dates, columns=["signal"])
        signal.iloc[2, 0] = True
        events = mg.event_table(signal, prices, horizons=(2,), lag=1, dedup_days=0)
        self.assertEqual(len(events), 1)
        self.assertEqual(events["entry_date"].iloc[0], dates[3])
        expected = close.iloc[5] / close.iloc[3] - 1
        self.assertAlmostEqual(events["r2"].iloc[0], expected)

    def test_non_overlapping_check_keeps_one_event_per_window(self):
        dates = pd.date_range("2024-01-01", periods=30, freq="B")
        events = pd.DataFrame(
            {
                "signal_date": dates[[0, 1, 20]],
                "entry_i": [1, 2, 21],
                "r5": [0.01, 0.02, 0.03],
            }
        )
        out = mg.non_overlapping(events, horizon=5)
        self.assertEqual(out["n"], 2)


if __name__ == "__main__":
    unittest.main()
