"""Tests for the novelty lab's core mechanics."""

import unittest

import numpy as np
import pandas as pd

try:
    import novelty_lab as nl
except ImportError:
    from . import novelty_lab as nl


def _prices(n=260, assets=("A", "B", "C", "D"), seed=1):
    rng = np.random.default_rng(seed)
    dates = pd.date_range("2020-01-01", periods=n, freq="B")
    data = {
        name: 100 * np.exp(np.cumsum(rng.normal(0.0, 0.01, n)))
        for name in assets
    }
    return pd.DataFrame(data, index=dates)


class AbsorptionTests(unittest.TestCase):
    def test_independent_assets_are_low(self):
        rng = np.random.default_rng(2)
        frame = pd.DataFrame(
            {name: 100 * np.exp(np.cumsum(rng.normal(0.0, 0.01, 800)))
             for name in "ABCD"}
        )
        frame.index = pd.date_range("2020-01-01", periods=800, freq="B")
        value = nl.absorption(frame, tuple(frame.columns), window=60).dropna()
        self.assertLess(float(value.mean()), 0.35)

    def test_common_factor_is_high(self):
        rng = np.random.default_rng(3)
        common = rng.normal(0.0, 1.0, 800)
        frame = pd.DataFrame(
            {name: 100 * np.exp(np.cumsum(common + 0.02 * rng.normal(0.0, 1.0, 800)))
             for name in "ABCD"}
        )
        frame.index = pd.date_range("2020-01-01", periods=800, freq="B")
        value = nl.absorption(frame, tuple(frame.columns), window=60).dropna()
        self.assertGreater(float(value.mean()), 0.90)


class ReleaseTests(unittest.TestCase):
    def test_release_requires_recent_stress(self):
        dates = pd.date_range("2020-01-01", periods=30, freq="B")
        stress = pd.Series(False, index=dates)
        stress.iloc[10:13] = True
        release = pd.Series(False, index=dates)
        release.iloc[20] = True  # too late
        self.assertFalse(bool(nl.release_from_stress(stress, release, lookback=5).iloc[20]))
        self.assertTrue(bool(nl.release_from_stress(stress, release, lookback=21).iloc[20]))

    def test_release_does_not_fire_without_stress(self):
        dates = pd.date_range("2020-01-01", periods=10, freq="B")
        stress = pd.Series(False, index=dates)
        release = pd.Series(True, index=dates)
        self.assertFalse(bool(nl.release_from_stress(stress, release, lookback=5).any()))


class SignalTests(unittest.TestCase):
    def test_entry_needs_above_ma(self):
        dates = pd.date_range("2020-01-01", periods=40, freq="B")
        close = pd.Series(np.linspace(100, 80, 40), index=dates)  # falling
        frame = pd.DataFrame({"SPY": close}, index=dates)
        trigger = pd.Series(True, index=dates)
        self.assertEqual(int(nl.entry_from_trigger(frame, "SPY", trigger).sum()), 0)

    def test_non_overlapping_keeps_one_per_horizon(self):
        dates = pd.date_range("2020-01-01", periods=30, freq="B")
        values = pd.Series(np.arange(30, dtype=float), index=dates)
        kept = nl.non_overlapping(values, horizon=5)
        self.assertEqual(len(kept), 5)  # every ~7 calendar days
        self.assertTrue(all(
            (b - a).days >= 7 for a, b in zip(kept.index[:-1], kept.index[1:])
        ))


class DeploymentTests(unittest.TestCase):
    def test_signal_holds_for_horizon(self):
        dates = pd.date_range("2020-01-01", periods=80, freq="B")
        frame = pd.DataFrame(
            {"SPY": 100 * np.exp(np.linspace(0, 0.2, 80))}, index=dates
        )
        entry = pd.Series(False, index=dates)
        entry.iloc[10] = True
        result = nl.deployment_curve(frame, entry, "SPY", horizon=20)
        self.assertGreater(result["final"], 10_000.0)
        self.assertAlmostEqual(result["active_share"], 20 / 79, places=2)


if __name__ == "__main__":
    unittest.main()
