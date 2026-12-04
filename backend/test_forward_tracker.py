"""Tests for the forward tracker live-series rebasing."""

import json
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import forward_tracker as ft  # noqa: E402


class ForwardLiveSeriesTests(unittest.TestCase):
    def test_live_series_starts_at_the_current_snapshot(self):
        index = pd.to_datetime(["2026-11-24", "2026-12-02", "2026-12-03"])
        frame = pd.DataFrame(
            {"AAPL": [100.0, 200.0, 202.0], "SPY": [100.0, 100.0, 99.0]},
            index=index,
        )
        with patch.object(ft, "_live_prices", return_value=frame):
            live = ft._live_series(["AAPL"], "2026-12-02")

        self.assertEqual(live["dates"], ["2026-12-02", "2026-12-03"])
        self.assertEqual(live["basket"], [0.0, 1.0])
        self.assertEqual(live["spy"], [0.0, -1.0])
        self.assertEqual(live["start"], "2026-12-02")
        self.assertEqual(live["sessions"], 1)

    def test_live_series_uses_the_first_available_date_on_or_after_start(self):
        index = pd.to_datetime(["2026-12-02", "2026-12-04"])
        frame = pd.DataFrame(
            {"AAPL": [200.0, 202.0], "SPY": [100.0, 99.0]},
            index=index,
        )
        with patch.object(ft, "_live_prices", return_value=frame):
            live = ft._live_series(["AAPL"], "2026-12-03")

        self.assertEqual(live["dates"], ["2026-12-04"])
        self.assertEqual(live["start"], "2026-12-04")
        self.assertEqual(live["sessions"], 0)


class ForwardTrackedSnapshotTests(unittest.TestCase):
    def test_tracks_the_first_open_snapshot(self):
        snapshots = [
            {"asof": "2026-11-24", "status": "pending_settlement"},
            {"asof": "2026-12-02", "status": "pending_entry"},
        ]
        self.assertEqual(ft._tracked_snapshot(snapshots)["asof"], "2026-11-24")

    def test_falls_back_to_the_latest_settled_snapshot(self):
        snapshots = [
            {"asof": "2026-11-24", "status": "settled"},
            {"asof": "2026-12-02", "status": "settled"},
        ]
        self.assertEqual(ft._tracked_snapshot(snapshots)["asof"], "2026-12-02")


class MethodForwardTests(unittest.TestCase):
    def test_method_forward_starts_on_the_requested_date(self):
        index = pd.to_datetime(["2026-11-24", "2026-11-25", "2026-11-30"])
        frame = pd.DataFrame(
            {"AAPL": [100.0, 100.0, 101.0], "SPY": [100.0, 100.0, 100.5]},
            index=index,
        )
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, "method_current.json"), "w") as handle:
                json.dump({"legs": {"v2": "peer", "full": "peer"}}, handle)
            with open(os.path.join(tmp, "lead_lag_peer_forward.json"), "w") as handle:
                json.dump({"snapshots": [{"asof": "2026-11-24", "picks": ["AAPL"]}]}, handle)
            with patch.object(ft, "DEMO", tmp), patch.object(ft, "_live_prices", return_value=frame):
                result = ft._method_forward("2026-11-24")

        self.assertEqual(result["start"], "2026-11-24")
        self.assertEqual(result["dates"], ["2026-11-24", "2026-11-25", "2026-11-30"])
        self.assertEqual(result["risk_control"], [0.0, 0.0, 1.0])
        self.assertEqual(result["return_max"], [0.0, 0.0, 1.0])


if __name__ == "__main__":
    unittest.main()
