"""Tests for the dynamic point-in-time head evaluation helpers."""

import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd

try:
    import head_pit_eval as evaluation
except ImportError:
    from . import head_pit_eval as evaluation


class PointInTimeUniverseTests(unittest.TestCase):
    def test_universe_is_reselected_from_current_members_and_trailing_liquidity(self):
        dates = pd.date_range("2024-01-01", periods=5, freq="D")
        names = ["A", "B", "C"]
        prices = pd.DataFrame(10.0, index=dates, columns=names)
        returns = pd.DataFrame(0.01, index=dates, columns=names)
        membership = pd.DataFrame(False, index=dates, columns=names)
        membership.loc[dates[1], ["A", "B"]] = True
        membership.loc[dates[2]:, ["B", "C"]] = True
        volume = pd.DataFrame({"A": 10.0, "B": 5.0, "C": 20.0}, index=dates)
        graph_args = {"top_n": 1, "max_lag": 1, "top_k": 1, "margin": 0.0, "min_t": 0.0}

        def fake_graph(frame, **kwargs):
            return np.zeros((frame.shape[1], frame.shape[1])), list(frame.columns)

        with patch.object(evaluation, "build_graph", side_effect=fake_graph):
            snapshots = evaluation.make_snapshots(
                prices, returns, membership, volume,
                universe_size=2, window=2, horizon=1, every=1,
                graph_args=graph_args,
            )

        self.assertEqual(snapshots[0]["names"], ["A", "B"])
        self.assertEqual(snapshots[1]["names"], ["C", "B"])
        self.assertEqual(snapshots[0]["n_pit_members"], 2)


class ForwardLabelTests(unittest.TestCase):
    def test_simple_baselines_are_point_in_time_and_target_specific(self):
        returns = pd.DataFrame({
            "MOM": np.r_[np.full(105, 0.01), np.full(21, -0.02)],
            "LOWVOL": np.r_[np.tile([-0.01, 0.01], 63)],
        })
        scores = evaluation.baseline_scores(returns, horizon=21)
        self.assertAlmostEqual(scores["momentum_126_skip21"][0], 1.05)
        self.assertLess(scores["low_volatility"][1], 0)
        self.assertGreater(scores["low_downside_frequency"][0], scores["low_downside_frequency"][1])

    def test_forward_targets_include_total_loss_and_drawdown(self):
        dates = pd.date_range("2024-01-01", periods=4, freq="D")
        returns = pd.DataFrame({"ALIVE": [0.0, 0.1, -0.1, 0.0], "EXIT": [0.0, 0.0, -1.0, 0.0]}, index=dates)
        labels = evaluation.forward_targets(returns, ["ALIVE", "EXIT"], position=0, horizon=3)
        self.assertIsNotNone(labels)
        self.assertAlmostEqual(labels["return"][0], -0.01)
        self.assertAlmostEqual(labels["return"][1], -1.0)
        self.assertAlmostEqual(labels["drawdown"][1], -1.0)

    def test_block_interval_is_reproducible_and_brackets_mean(self):
        values = [0.01, -0.02, 0.03, 0.02, -0.01, 0.04]
        first = evaluation.block_summary(values, seed=44, reps=300)
        second = evaluation.block_summary(values, seed=44, reps=300)
        self.assertEqual(first, second)
        self.assertLessEqual(first["ci95"][0], first["mean"])
        self.assertGreaterEqual(first["ci95"][1], first["mean"])

    def test_forward_bootstrap_and_holm_adjustment_are_deterministic(self):
        stats = evaluation.block_bootstrap_mean([0.1] * 24, seed=7, reps=100)
        self.assertAlmostEqual(stats["mean"], 0.1)
        self.assertAlmostEqual(stats["ci95"][0], 0.1)
        self.assertAlmostEqual(stats["ci95"][1], 0.1)
        adjusted = evaluation.holm_adjust({"a": 0.01, "b": 0.04, "c": 0.03})
        self.assertAlmostEqual(adjusted["a"], 0.03)
        self.assertAlmostEqual(adjusted["b"], 0.06)
        self.assertAlmostEqual(adjusted["c"], 0.06)

    def test_historical_comparison_is_paired_against_the_named_baseline(self):
        records = []
        for _ in range(24):
            models = {
                "future_link": {
                    "net_top_bottom": {"10": 0.02},
                    "net_top_excess": {"10": 0.025},
                },
                "future_link_expected": {
                    "net_top_bottom": {"10": 0.02},
                    "net_top_excess": {"10": 0.022},
                },
                "future_link_blend": {
                    "net_top_bottom": {"10": 0.02},
                    "net_top_excess": {"10": 0.023},
                },
                "pagerank": {
                    "net_top_bottom": {"10": 0.01},
                    "net_top_excess": {"10": 0.005},
                },
                "momentum_126_skip21": {
                    "net_top_bottom": {"10": 0.01},
                    "net_top_excess": {"10": 0.005},
                },
                "resilience": {"resilience_vol_ic": 0.20},
                "low_volatility": {"resilience_vol_ic": 0.10},
                "diffusion": {"downside_spread": 0.03},
                "low_downside_frequency": {"downside_spread": 0.01},
            }
            records.append({"models": models})
        result = evaluation.historical_baseline_comparisons(records)
        self.assertAlmostEqual(result["future_link_vs_momentum"]["mean"], 0.02)
        self.assertAlmostEqual(result["future_link_vs_pagerank"]["mean"], 0.02)
        self.assertAlmostEqual(result["future_link_expected_vs_momentum"]["mean"], 0.017)
        self.assertAlmostEqual(result["resilience_vs_low_volatility"]["mean"], 0.10)
        self.assertAlmostEqual(result["diffusion_vs_low_downside"]["mean"], 0.02)

    def test_return_summary_reports_cagr_sharpe_and_drawdown(self):
        values = [0.01, -0.02, 0.03, 0.0]
        stats = evaluation.return_summary(values, seed=11, periods=12)
        self.assertAlmostEqual(stats["cumulative"], float(np.prod(1 + np.array(values)) - 1))
        self.assertGreater(stats["cagr"], 0)
        self.assertLess(stats["max_drawdown"], 0)
        self.assertEqual(stats["n"], 4)
        self.assertAlmostEqual(stats["mean"], float(np.mean(values)))

    def test_one_sided_test_rewards_a_consistently_positive_series(self):
        positive = evaluation.block_summary([0.01 + 0.0001 * (i % 3) for i in range(24)], seed=5, reps=400)
        negative = evaluation.block_summary([-0.01 - 0.0001 * (i % 3) for i in range(24)], seed=5, reps=400)
        self.assertLess(positive["p_one_sided"], 0.001)
        self.assertGreater(negative["p_one_sided"], 0.999)

    def test_net_excess_subtracts_long_side_turnover_only(self):
        dates = pd.bdate_range("2024-01-01", periods=4)
        total_returns = pd.DataFrame({"A": 0.0, "B": 0.0, "C": 0.0, "D": 0.0}, index=dates)
        names = ["A", "B", "C", "D"]
        snapshot = {
            "date": dates[0],
            "names": names,
            "n_pit_members": 4,
            "n_eligible": 4,
            "adjacency": np.zeros((4, 4)),
            "scores": {
                model: np.array([3.0, 2.0, 1.0, 0.0]) for model in evaluation.MODEL_KEYS
            },
        }
        records = evaluation.evaluate(
            [snapshot], [], total_returns, top_n=1, horizon=2, min_train=0,
            window=1, scenarios=2, max_lag=1, decay=0.5, alpha=0.5,
            top_k=1, l2=1.0, costs_bps=[10], rebalance_buffer=0,
        )
        self.assertEqual(len(records), 1)
        model = records[0]["models"]["future_link"]
        self.assertAlmostEqual(model["long_turnover"], 1.0)
        self.assertAlmostEqual(model["net_top_return"]["10"], model["top_return"] - 0.001)
        self.assertAlmostEqual(model["net_top_excess"]["10"], model["top_excess"] - 0.001)

    def test_link_training_records_actual_transition_spacing(self):
        adjacency = np.array([[0.0, 1.0], [0.0, 0.0]])
        snapshots = [
            {"date": pd.Timestamp("2024-01-01"), "position": 0, "names": ["A", "B"], "adjacency": adjacency},
            {"date": pd.Timestamp("2024-02-01"), "position": 21, "names": ["A", "B"], "adjacency": adjacency},
            {"date": pd.Timestamp("2024-02-13"), "position": 29, "names": ["A", "B"], "adjacency": adjacency},
        ]
        examples = evaluation.make_link_examples(snapshots)
        self.assertEqual([item["sessions"] for item in examples], [21, 8])

    def test_forward_settlement_begins_after_recording_date(self):
        dates = pd.bdate_range("2026-01-01", periods=30)
        returns = pd.DataFrame({
            "A": np.tile([0.01, 0.02], 15),
            "B": np.tile([-0.02, 0.005], 15),
        }, index=dates)
        heads = evaluation.MODEL_KEYS
        prediction = {
            "signal_date": dates[0].date().isoformat(),
            "recorded_at": "2026-01-05T22:00:00+00:00",
            "label_start_after": "2026-01-05",
            "names": ["A", "B"],
            "scores": {head: {"A": 0.75, "B": 0.25} for head in heads},
            "top_names": {head: ["A"] for head in heads},
            "bottom_names": {head: ["B"] for head in heads},
            "turnover": {head: {"gross": 0.0} for head in heads},
            "settlement": None,
        }
        ledger = {"predictions": [prediction]}
        count = evaluation.settle_forward_predictions(ledger, returns, horizon=21)
        self.assertEqual(count, 1)
        self.assertEqual(prediction["settlement"]["label_start"], "2026-01-06")


class NodeFeatureTests(unittest.TestCase):
    def test_node_features_are_finite_and_cross_sectionally_standardized(self):
        rng = np.random.default_rng(5)
        panel = pd.DataFrame(rng.normal(0.0, 0.01, (126, 6)), columns=list("ABCDEF"))
        node = evaluation.node_feature_matrix(panel, horizon=21)
        self.assertEqual(node.shape, (6, 4))
        self.assertTrue(np.isfinite(node).all())
        np.testing.assert_allclose(node.mean(axis=0), 0.0, atol=1e-10)

    def test_pair_features_append_follower_and_leader_columns(self):
        from future_link import pair_features

        adjacency = np.zeros((4, 4))
        adjacency[0, 1] = 1.0
        node = np.arange(8, dtype=float).reshape(4, 2)
        base = pair_features(adjacency, [adjacency > 0], None)
        extended = pair_features(adjacency, [adjacency > 0], None, node)
        self.assertEqual(extended.shape[-1], base.shape[-1] + 2 * node.shape[1])


class LinkModelTests(unittest.TestCase):
    def test_lightgbm_link_model_returns_calibrated_probabilities(self):
        from future_link import fit_link_model, predict_proba

        rng = np.random.default_rng(11)
        features = rng.normal(0.0, 1.0, (400, 5))
        labels = (features[:, 0] + features[:, 1] > 0).astype(float)
        model = fit_link_model(features, labels, 1.0, "lightgbm")
        probability = predict_proba(model, features)
        self.assertEqual(probability.shape, (400,))
        self.assertTrue(np.isfinite(probability).all())
        self.assertTrue(((probability >= 0.0) & (probability <= 1.0)).all())
        self.assertGreater(probability[labels > 0].mean(), probability[labels == 0].mean())

    def test_default_link_model_stays_logistic(self):
        from future_link import fit_link_model

        rng = np.random.default_rng(12)
        features = rng.normal(0.0, 1.0, (200, 4))
        labels = (features[:, 0] > 0).astype(float)
        model = fit_link_model(features, labels, 1.0, "logistic")
        self.assertIn("beta", model)
        self.assertNotIn("booster", model)


if __name__ == "__main__":
    unittest.main()
