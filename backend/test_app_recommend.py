"""Tests for the buy-research endpoint and its holdings exclusion."""

import unittest
from unittest.mock import patch

try:
    import app
except ImportError:
    from . import app


class ResearchBuyTests(unittest.TestCase):
    def setUp(self):
        app._BUY_CACHE.clear()
        self.payloads = {
            "recommendations.json": {
                "as_of": "2026-01-02",
                "generated_at": "2026-01-02T21:00:00+00:00",
                "candidates": [
                    {"rank": i, "ticker": ticker, "score": 1.0 - i / 100}
                    for i, ticker in enumerate(
                        ("MU", "META", "MPC", "AMD", "VLO", "AMZN", "IQV", "NTAP"), 1
                    )
                ],
                "backtest": {},
            },
            "ablation.json": {
                "latest": {
                    "candidates": [
                        {"rank": i, "ticker": ticker, "score": 0.9 - i / 100}
                        for i, ticker in enumerate(
                            ("HPE", "AMD", "GLW", "AMAT", "WDC", "KLAC"), 1
                        )
                    ]
                }
            },
            "leaderboard_2.5.json": {
                "scores": [
                    {"ticker": ticker} for ticker in ("MU", "META", "HPE", "AMD", "GLW")
                ]
            },
            "sectors100.json": {},
        }

    def _demo_json(self, name):
        return self.payloads.get(name, {})

    def test_buy_reruns_and_excludes_held_names(self):
        with patch.object(app, "_run_recommend") as rerun, patch.object(
            app, "_optional_demo_json", side_effect=self._demo_json
        ):
            result = app._research_buy("MU,META")

        rerun.assert_called_once()
        tickers = [item["ticker"] for item in result["candidates"]]
        self.assertNotIn("MU", tickers)
        self.assertNotIn("META", tickers)
        self.assertEqual(tickers[:3], ["MPC", "AMD", "VLO"])
        self.assertEqual(len(tickers), 7)
        self.assertEqual(result["generated_at"], "2026-01-02T21:00:00+00:00")

    def test_buy_endpoint_passes_exclusion_list(self):
        with patch.object(app, "_research_buy", return_value={"candidates": []}) as buy:
            app.api_research("buy", exclude="MU,META")
        buy.assert_called_once_with("MU,META")

    def test_buy_endpoint_accepts_tickers_alias(self):
        with patch.object(app, "_research_buy", return_value={"candidates": []}) as buy:
            app.api_research("buy", tickers="MU")
        buy.assert_called_once_with("MU")

    def test_all_top_names_held_returns_empty_candidate_list(self):
        self.payloads["recommendations.json"]["candidates"] = [
            {"rank": 1, "ticker": "MU", "score": 1.0}
        ]
        self.payloads["ablation.json"]["latest"]["candidates"] = [
            {"rank": 1, "ticker": "META", "score": 1.0}
        ]
        with patch.object(app, "_run_recommend"), patch.object(
            app, "_optional_demo_json", side_effect=self._demo_json
        ):
            result = app._research_buy("MU,META")
        self.assertEqual(result["candidates"], [])
        self.assertIn("No new candidates", result["headline"])

    def test_same_day_same_portfolio_uses_cache(self):
        with patch.object(app, "_run_recommend") as rerun, patch.object(
            app, "_optional_demo_json", side_effect=self._demo_json
        ):
            first = app._research_buy("MU,META")
            second = app._research_buy("META,MU")

        rerun.assert_called_once()
        self.assertEqual(first, second)
        self.assertEqual(second["generated_at"], "2026-01-02T21:00:00+00:00")

    def test_changed_portfolio_reruns_model(self):
        with patch.object(app, "_run_recommend") as rerun, patch.object(
            app, "_optional_demo_json", side_effect=self._demo_json
        ):
            app._research_buy("MU")
            app._research_buy("META")

        self.assertEqual(rerun.call_count, 2)

    def test_new_day_invalidates_cache(self):
        with patch.object(
            app, "_research_cache_day",
            side_effect=("2026-01-01", "2026-01-01", "2026-01-02", "2026-01-02"),
        ), patch.object(app, "_run_recommend") as rerun, patch.object(
            app, "_optional_demo_json", side_effect=self._demo_json
        ):
            app._research_buy("MU")
            app._research_buy("MU")
            app._research_buy("MU")
            app._research_buy("MU")

        self.assertEqual(rerun.call_count, 2)


if __name__ == "__main__":
    unittest.main()
