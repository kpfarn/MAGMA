import json
import os
import unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
REPORT = os.path.join(ROOT, "data", "demo", "method_menu.json")


class MethodMenuReportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not os.path.exists(REPORT):
            raise unittest.SkipTest("run `make method-menu` first")
        with open(REPORT, encoding="utf-8") as handle:
            cls.payload = json.load(handle)

    def test_production_methods_and_baselines_are_present(self):
        keys = {row["key"] for row in self.payload["methods"]}
        self.assertEqual(keys, {"v2", "full", "final", "peer", "momentum", "margin05"})
        self.assertEqual(self.payload["default"], "v2")
        self.assertNotIn("variants", self.payload)

    def test_curves_match_the_shared_dates(self):
        dates = len(self.payload["dates"])
        for row in self.payload["methods"] + self.payload["benchmarks"]:
            self.assertEqual(len(row["curve"]), dates)

    def test_worst_drawdown_is_at_least_as_deep_as_average(self):
        for row in self.payload["methods"] + self.payload["benchmarks"]:
            self.assertIn("worst_maxdd", row)
            self.assertLessEqual(row["worst_maxdd"], row["maxdd"])
            self.assertLessEqual(row["maxdd"], 0.0)

    def test_risk_controlled_method_cuts_the_tail(self):
        rows = {row["key"]: row for row in self.payload["methods"]}
        # Less negative is better.
        self.assertGreater(rows["v2"]["worst_maxdd"], rows["full"]["worst_maxdd"])
        self.assertGreater(rows["v2"]["maxdd"], rows["full"]["maxdd"])

    def test_usage_includes_daily_returns_for_active_legs(self):
        rows = {row["key"]: row for row in self.payload["methods"]}
        self.assertIsNone(rows["margin05"].get("usage"))
        for key in ("v2", "full"):
            usage = rows[key]["usage"]
            self.assertEqual(set(usage["avg_daily"]), {"gsb", "momentum", "peer"})
            self.assertEqual(set(usage["avg_period"]), {"gsb", "momentum", "peer"})


if __name__ == "__main__":
    unittest.main()
