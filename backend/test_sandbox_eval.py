"""Tests for the pre-registered sandbox evaluation helpers."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

try:
    import sandbox_eval as sandbox
except ImportError:
    from . import sandbox_eval as sandbox


def record(date: str, model_excess: float, market: float = 0.0,
           momentum: float = 0.0, low_vol: float = 0.0, low_downside: float = 0.0) -> dict:
    models = {
        "momentum_126_skip21": {"top_bottom_return": momentum},
        "low_volatility": {"top_bottom_return": low_vol},
        "low_downside_frequency": {"top_bottom_return": low_downside},
        "candidate": {
            "net_top_excess": {"10": model_excess},
            "net_top_return": {"10": model_excess + market},
        },
    }
    return {
        "date": date,
        "universe_return": market,
        "models": models,
    }


class SplitTests(unittest.TestCase):
    def test_split_uses_calendar_boundaries(self):
        records = [
            record("2014-08-01", 0.0),
            record("2021-12-31", 0.0),
            record("2022-01-03", 0.0),
            record("2023-12-29", 0.0),
            record("2024-01-02", 0.0),
            record("2026-09-11", 0.0),
        ]
        parts = sandbox.split_records(records)
        self.assertEqual([r["date"] for r in parts["development"]], ["2014-08-01", "2021-12-31"])
        self.assertEqual([r["date"] for r in parts["validation"]], ["2022-01-03", "2023-12-29"])
        self.assertEqual([r["date"] for r in parts["holdout"]], ["2024-01-02", "2026-09-11"])


class FactorAlphaTests(unittest.TestCase):
    def test_alpha_recovers_a_known_intercept(self):
        rng = np.random.default_rng(7)
        records = []
        for index in range(60):
            market = rng.normal(0.0, 0.02)
            momentum = rng.normal(0.0, 0.02)
            low_vol = rng.normal(0.0, 0.02)
            low_downside = rng.normal(0.0, 0.02)
            noise = rng.normal(0.0, 0.001)
            alpha = 0.004
            value = (
                alpha
                + 1.2 * market
                - 0.3 * momentum
                + 0.1 * low_vol
                + noise
            )
            records.append(record("2024-01-02", value, market, momentum, low_vol, low_downside))
        result = sandbox.factor_alpha(records, "candidate")
        self.assertAlmostEqual(result["alpha"], 0.004, places=3)
        self.assertGreater(result["alpha_t"], 2.0)
        self.assertGreater(result["r_squared"], 0.5)


class DeflatedSharpeTests(unittest.TestCase):
    def test_more_trials_lower_the_deflated_probability(self):
        rng = np.random.default_rng(11)
        values = rng.normal(0.003, 0.02, 48)
        few = sandbox.deflated_sharpe(values, [0.05, 0.02])
        many = sandbox.deflated_sharpe(values, [0.05 + 0.01 * i for i in range(40)])
        self.assertGreater(few["dsr"], many["dsr"])
        self.assertLess(few["dsr"], few["psr"])

    def test_zero_variance_series_is_guarded(self):
        result = sandbox.deflated_sharpe(np.zeros(10), [0.1, 0.2])
        self.assertEqual(result["dsr"], 0.0)


class TrialLogTests(unittest.TestCase):
    def test_seeding_is_idempotent(self):
        with tempfile.TemporaryDirectory() as folder:
            payload = {
                "records": [record("2024-01-02", 0.01), record("2024-02-02", 0.02)],
            }
            Path(folder, "head_pit_eval.json").write_text(json.dumps(payload))
            log = sandbox.empty_log()
            with patch.object(sandbox, "DEMO", folder):
                first = sandbox.seed_trials(log)
                second = sandbox.seed_trials(first)
            self.assertEqual(len(first["trials"]), len(second["trials"]))
            self.assertTrue(any(trial["id"].startswith("head_pit_eval:") for trial in second["trials"]))


if __name__ == "__main__":
    unittest.main()
