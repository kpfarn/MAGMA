"""Tests for prospective v3 model locking and settlement helpers."""

import json
import unittest

import numpy as np
import pandas as pd

try:
    import future_link_v3_forward as forward
except ImportError:
    from . import future_link_v3_forward as forward


class ForwardLedgerTests(unittest.TestCase):
    def test_model_artifacts_round_trip_as_json(self):
        model = {
            "baseline_coefficients": np.array([0.01, 0.02]),
            "graph_model": {
                "mean": np.array([1.0, 2.0]),
                "scale": np.array([0.5, 1.5]),
                "beta": np.array([0.2, -0.3, 0.4]),
            },
        }
        encoded = json.loads(json.dumps(forward.json_model(model)))
        decoded = forward.decode_model(encoded)
        np.testing.assert_allclose(decoded["baseline_coefficients"], model["baseline_coefficients"])
        np.testing.assert_allclose(decoded["graph_model"]["beta"], model["graph_model"]["beta"])

    def test_settlement_uses_same_dates_and_charges_each_model_turnover(self):
        dates = pd.date_range("2025-01-01", periods=forward.HORIZON + 1, freq="B")
        returns = pd.DataFrame(
            {
                "A": np.full(len(dates), 0.01),
                "B": np.full(len(dates), 0.02),
            },
            index=dates,
        )
        prediction = {
            "signal_date": dates[0].date().isoformat(),
            "names": ["A", "B"],
            "top_names": {"baseline_only": ["A"], "baseline_plus_graph": ["B"]},
            "turnover": {"baseline_only": 0.5, "baseline_plus_graph": 1.0},
            "settlement": None,
        }
        ledger = {"predictions": [prediction]}

        settled = forward.settle_predictions(ledger, returns)

        self.assertEqual(settled, 1)
        result = prediction["settlement"]
        self.assertEqual(result["end_date"], dates[forward.HORIZON].date().isoformat())
        baseline_gross = (1.01 ** forward.HORIZON) - 1.0
        graph_gross = (1.02 ** forward.HORIZON) - 1.0
        self.assertAlmostEqual(result["gross_return"]["baseline_only"], baseline_gross)
        self.assertAlmostEqual(result["gross_return"]["baseline_plus_graph"], graph_gross)
        self.assertAlmostEqual(result["net_return"]["baseline_only"]["10"], baseline_gross - 0.0005)
        self.assertAlmostEqual(result["net_return"]["baseline_plus_graph"]["10"], graph_gross - 0.001)
        self.assertEqual(forward.settle_predictions(ledger, returns), 0)

    def test_protocol_hash_changes_when_training_cache_changes(self):
        first = forward.current_config("cache-a", "2026-09-11")
        second = forward.current_config("cache-b", "2026-09-11")
        self.assertNotEqual(forward.config_hash(first), forward.config_hash(second))


if __name__ == "__main__":
    unittest.main()
