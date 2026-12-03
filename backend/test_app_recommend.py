"""Tests for the current buy-research focus-list response."""

import os
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import app  # noqa: E402


class ResearchBuyTests(unittest.TestCase):
    @staticmethod
    def _context(leg: str = "peer", state: str = "gap", profile: str = "risk"):
        leg_data = {
            "as_of": "2026-01-02",
            "picks": ["MU", "META"],
            "scores": {"MU": 1.0, "META": 0.5},
        }
        data = {
            "state": state,
            "legs": {"v2": "peer", "full": "momentum"},
            "method_inputs_as_of": "2026-01-02",
            "gsb2": {},
            leg: leg_data,
        }
        return data, profile, state, leg, leg_data

    def test_buy_uses_the_current_focus_leg(self):
        with patch.object(app, "_focus_context", return_value=self._context()):
            result = app._research_buy("risk")

        self.assertEqual(
            [item["ticker"] for item in result["candidates"]], ["MU", "META"]
        )
        self.assertEqual(result["pick"]["ticker"], "MU")
        self.assertEqual(result["profile"], "risk")

    def test_buy_topic_dispatches_the_return_profile(self):
        with patch.object(app, "_research_buy", return_value={"candidates": []}) as buy:
            app.api_research("buy", risk="return")

        buy.assert_called_once_with("return")

    def test_buy_handles_an_empty_focus_list(self):
        data, profile, state, leg, _ = self._context()
        empty = {"as_of": "2026-01-02", "picks": [], "scores": {}}
        data[leg] = empty
        with patch.object(
            app, "_focus_context", return_value=(data, profile, state, leg, empty)
        ):
            result = app._research_buy(profile)

        self.assertEqual(result["candidates"], [])
        self.assertIsNone(result["pick"])


if __name__ == "__main__":
    unittest.main()
