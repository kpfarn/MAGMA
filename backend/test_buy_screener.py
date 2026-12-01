"""Tests for the timed buy screener protocol."""

import json
import os
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd

try:
    import buy_screener as bs
except ImportError:
    from . import buy_screener as bs


class BarbellTests(unittest.TestCase):
    def test_weights_sum_to_one(self):
        weights = bs.barbell_weights(["A", "B", "C"], ["C", "D", "E"], 0.5)
        self.assertAlmostEqual(sum(row["weight"] for row in weights), 1.0)

    def test_overlap_combines_weights(self):
        weights = {row["ticker"]: row["weight"] for row in bs.barbell_weights(["A", "B"], ["A", "B"], 0.5)}
        self.assertEqual(set(weights), {"A", "B"})
        self.assertAlmostEqual(weights["A"], 0.5)
        self.assertAlmostEqual(weights["B"], 0.5)

    def test_weight_is_the_risk_on_share(self):
        weights = {row["ticker"]: row["weight"] for row in bs.barbell_weights(["A"], ["B"], 0.25)}
        self.assertAlmostEqual(weights["A"], 0.75)
        self.assertAlmostEqual(weights["B"], 0.25)

    def test_empty_baskets(self):
        self.assertEqual(bs.barbell_weights([], [], 0.5), [])


class PortfolioPathTests(unittest.TestCase):
    def test_equal_weight_return(self):
        index = pd.date_range("2020-01-01", periods=6, freq="D")
        returns = pd.DataFrame({"A": [0.01] * 6, "B": [0.01] * 6}, index=index)
        path = bs.portfolio_path(
            returns,
            [{"ticker": "A", "weight": 0.5}, {"ticker": "B", "weight": 0.5}],
            0,
            5,
        )
        self.assertAlmostEqual(path["return"], 1.01**5 - 1.0)
        self.assertAlmostEqual(path["max_drawdown"], 0.0)

    def test_drawdown_is_computed_on_the_weighted_basket(self):
        index = pd.date_range("2020-01-01", periods=4, freq="D")
        returns = pd.DataFrame({"A": [0.0, 0.10, -0.20, 0.05], "B": [0.0, 0.0, 0.0, 0.0]}, index=index)
        path = bs.portfolio_path(
            returns,
            [{"ticker": "A", "weight": 0.5}, {"ticker": "B", "weight": 0.5}],
            0,
            3,
        )
        self.assertLess(path["max_drawdown"], 0.0)

    def test_short_window_returns_none(self):
        index = pd.date_range("2020-01-01", periods=3, freq="D")
        returns = pd.DataFrame({"A": [0.0, 0.01, 0.01]}, index=index)
        self.assertIsNone(bs.portfolio_path(returns, [{"ticker": "A", "weight": 1.0}], 0, 5))


class BetaTests(unittest.TestCase):
    def test_beta_uses_only_the_supplied_history(self):
        index = pd.date_range("2020-01-01", periods=300, freq="D")
        rng = np.random.default_rng(7)
        spy = pd.Series(rng.normal(0, 0.01, 300), index=index)
        stock = 2.0 * spy + pd.Series(rng.normal(0, 0.0005, 300), index=index)
        history = pd.DataFrame({"A": stock}, index=index)
        full = bs._beta_scores(history, spy, ["A"])["A"]
        truncated = bs._beta_scores(history.iloc[:200], spy.iloc[:200], ["A"])["A"]
        self.assertAlmostEqual(full, 2.0, places=1)
        self.assertAlmostEqual(truncated, 2.0, places=1)

    def test_missing_history_is_skipped(self):
        index = pd.date_range("2020-01-01", periods=100, freq="D")
        spy = pd.Series(0.01, index=index)
        history = pd.DataFrame({"A": np.nan}, index=index)
        self.assertTrue(bs._beta_scores(history, spy, ["A"]).empty)


class ReboundTests(unittest.TestCase):
    def _prices(self):
        n = 252
        index = pd.date_range("2020-01-01", periods=n, freq="D")

        def series(points):
            values = pd.Series(index=range(n), dtype=float)
            for position, price in points:
                values.iloc[position] = price
            return values.interpolate().to_numpy()

        prices = pd.DataFrame(
            {
                # deep drawdown, partial recovery above the 20d average
                "A": series([(0, 100), (189, 80), (230, 40), (251, 55)]),
                # deep drawdown but still below the 20d average
                "B": series([(0, 100), (189, 80), (251, 38)]),
                # no drawdown, above the 20d average
                "C": series([(0, 100), (231, 100), (251, 105)]),
            },
            index=index,
        )
        return prices, np.log(prices).diff()

    def test_scores_reward_drawdown_and_require_the_bounce(self):
        prices, history = self._prices()
        scores = bs.rebound_scores(history, prices, ["A", "B", "C"], len(prices) - 1)
        self.assertGreater(scores["A"], scores["C"])
        self.assertTrue(np.isnan(scores["B"]))

    def test_rebound_is_a_tactical_mode(self):
        self.assertIn("rebound", bs.MODES)
        self.assertEqual(bs.REBOUND_TOP_N, 10)

    def test_secondary_timing_is_the_vix25_variant(self):
        self.assertEqual(bs.SECONDARY_TIMING["vix_threshold"], 25.0)
        self.assertNotEqual(bs.SECONDARY_LEDGER_PATH, bs.LEDGER_PATH)

    def test_dedup_keeps_one_entry_per_window(self):
        dates = [
            pd.Timestamp("2020-01-01"),
            pd.Timestamp("2020-01-10"),
            pd.Timestamp("2020-03-01"),
        ]
        self.assertEqual(bs._dedup_dates(dates, 21), [dates[0], dates[2]])


class EpisodeTests(unittest.TestCase):
    def test_episode_map_clusters_close_signals(self):
        dates = [
            pd.Timestamp("2020-01-02"),
            pd.Timestamp("2020-02-03"),
            pd.Timestamp("2020-07-01"),
            pd.Timestamp("2022-01-03"),
        ]
        mapping, count = bs._episode_map(dates)
        self.assertEqual(count, 3)
        self.assertEqual(mapping[dates[0]], mapping[dates[1]])
        self.assertNotEqual(mapping[dates[1]], mapping[dates[2]])


class CurrentStateTests(unittest.TestCase):
    def _inputs(self, *, signal: bool, stress: bool, above_ma: bool):
        dates = pd.date_range("2020-01-01", periods=300, freq="D")
        timing = pd.DataFrame(
            {
                "stress": [False] * 299 + [stress],
                "above_ma": [False] * 299 + [above_ma],
                "signal": [False] * 299 + [signal],
                "absorption_pct": [0.5] * 300,
                "vix": [20.0] * 300,
                "ma": [100.0] * 300,
            },
            index=dates,
        )
        cross = pd.DataFrame({"SPY": [100.0] * 300}, index=dates)
        prices = pd.DataFrame({"A": [1.0] * 300}, index=dates)
        basket = {
            "names": ["A"],
            "baskets": {mode: bs._weights(["A"]) for mode in bs.MODES},
            "beta": pd.Series({"A": 1.0}),
            "pagerank": pd.Series({"A": 1.0}),
            "momentum": pd.Series({"A": 0.0}),
            "volatility": pd.Series({"A": 0.1}),
        }
        return prices, timing, cross, basket

    def test_new_signal_opens_the_window(self):
        prices, timing, cross, basket = self._inputs(signal=True, stress=True, above_ma=True)
        state = bs.current_state(prices=prices, timing=timing, cross=cross, basket=basket)
        self.assertEqual(state["state"], "new_signal")
        self.assertTrue(state["buy_window_open"])

    def test_stress_without_trigger_waits(self):
        prices, timing, cross, basket = self._inputs(signal=False, stress=True, above_ma=False)
        state = bs.current_state(prices=prices, timing=timing, cross=cross, basket=basket)
        self.assertEqual(state["state"], "stress_waiting_for_trigger")
        self.assertFalse(state["buy_window_open"])

    def test_no_signal_is_closed(self):
        prices, timing, cross, basket = self._inputs(signal=False, stress=False, above_ma=True)
        state = bs.current_state(prices=prices, timing=timing, cross=cross, basket=basket)
        self.assertEqual(state["state"], "no_signal")
        self.assertFalse(state["buy_window_open"])

    def test_recent_signal_keeps_the_window_open_through_new_stress(self):
        prices, timing, cross, basket = self._inputs(signal=False, stress=True, above_ma=False)
        timing.loc[timing.index[-11], "signal"] = True
        state = bs.current_state(prices=prices, timing=timing, cross=cross, basket=basket)
        self.assertEqual(state["state"], "stress_waiting_for_trigger")
        self.assertTrue(state["buy_window_open"])


class SummaryTests(unittest.TestCase):
    def test_summary_reports_excess_and_splits(self):
        rows = [
            {
                "date": "2020-03-01",
                "episode": 0,
                "mode": "barbell",
                "horizon": 21,
                "return": 0.10,
                "spy_return": 0.05,
                "ew_return": 0.06,
                "excess_spy": 0.05,
                "excess_ew": 0.04,
                "beta": 1.3,
                "volatility": 0.25,
                "max_drawdown": -0.08,
                "name_beat_ew": 0.6,
                "name_beat_spy": 0.55,
            },
            {
                "date": "2022-03-01",
                "episode": 1,
                "mode": "barbell",
                "horizon": 21,
                "return": -0.02,
                "spy_return": -0.01,
                "ew_return": -0.015,
                "excess_spy": -0.01,
                "excess_ew": -0.005,
                "beta": 1.4,
                "volatility": 0.30,
                "max_drawdown": -0.12,
                "name_beat_ew": 0.4,
                "name_beat_spy": 0.45,
            },
        ]
        summary = bs.summarize(rows, "barbell", 21)
        self.assertEqual(summary["n_events"], 2)
        self.assertEqual(summary["n_episodes"], 2)
        self.assertAlmostEqual(summary["mean_excess_spy"], 0.02)
        self.assertAlmostEqual(summary["mean_name_beat_ew"], 0.5)
        self.assertAlmostEqual(summary["mean_name_beat_spy"], 0.5)
        self.assertIn("development", summary["splits"])
        self.assertIn("validation", summary["splits"])


class ForwardLedgerTests(unittest.TestCase):
    def test_pending_signal_settles_at_the_matured_horizon(self):
        index = pd.date_range("2020-01-01", periods=60, freq="D")
        prices = pd.DataFrame({"A": np.linspace(100, 160, len(index))}, index=index)
        total_returns = pd.DataFrame({"A": [0.01] * len(index)}, index=index)
        cross = pd.DataFrame({"SPY": np.linspace(100, 130, len(index))}, index=index)
        weights = [{"ticker": "A", "weight": 1.0}]
        signal = {
            "signal_date": "2020-01-01",
            "entry_date": "2020-01-02",
            "modes": {mode: {"picks": ["A"], "weights": weights} for mode in bs.MODES},
            "settlements": {
                "21": {"status": "pending", "settle_date": None, "spy_return": None, "returns": {}},
                "252": {"status": "pending", "settle_date": None, "spy_return": None, "returns": {}},
            },
        }
        ledger = {
            "protocol": bs.PROTOCOL,
            "created_at": "2019-12-01T00:00:00+00:00",
            "horizons": list(bs.LEDGER_HORIZONS),
            "signals": [signal],
            "last_checked": None,
        }
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "ledger.json")
            with open(path, "w") as handle:
                json.dump(ledger, handle)
            with patch.object(bs, "LEDGER_PATH", path):
                result = bs.update_forward_ledger(
                    signal_dates=[],
                    prices=prices,
                    members=pd.DataFrame(False, index=prices.index, columns=prices.columns),
                    logret=prices.pct_change(fill_method=None),
                    dollar_volume=pd.DataFrame(1.0, index=prices.index, columns=prices.columns),
                    spy_log=np.log(cross["SPY"]).diff().reindex(prices.index),
                    total_returns=total_returns,
                    cross=cross,
                )
        short = result["signals"][0]["settlements"]["21"]
        long = result["signals"][0]["settlements"]["252"]
        self.assertEqual(short["status"], "settled")
        self.assertAlmostEqual(short["returns"]["barbell"], 1.01**21 - 1.0)
        self.assertAlmostEqual(short["spy_return"], cross["SPY"].iloc[22] / cross["SPY"].iloc[1] - 1.0)
        self.assertEqual(long["status"], "pending")


if __name__ == "__main__":
    unittest.main()
