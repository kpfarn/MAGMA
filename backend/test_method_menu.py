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

    def test_all_allocations_are_present(self):
        keys = {row["key"] for row in self.payload["methods"]}
        self.assertEqual(keys, {"final", "v2", "full"})
        self.assertEqual(self.payload["default"], "v2")
        self.assertEqual(set(self.payload["default_view"]), {"v2", "full"})

    def test_variants_are_available_for_the_chart(self):
        variants = self.payload.get("variants", [])
        self.assertGreaterEqual(len(variants), 10)
        keys = {row["key"] for row in variants}
        self.assertNotIn("v2", keys)
        self.assertNotIn("full", keys)
        self.assertNotIn("final", keys)
        dates = len(self.payload["dates"])
        for row in variants:
            self.assertEqual(len(row["curve"]), dates)
            self.assertIn("group", row)

    def test_final_baseline_has_the_lowest_mean_final(self):
        rows = {row["key"]: row for row in self.payload["methods"]}
        self.assertLessEqual(rows["final"]["final"], rows["v2"]["final"])
        self.assertLessEqual(rows["v2"]["final"], rows["full"]["final"])

    def test_worst_drawdown_is_at_least_as_deep_as_average(self):
        for row in self.payload["methods"] + self.payload["benchmarks"]:
            self.assertIn("worst_maxdd", row)
            self.assertLessEqual(row["worst_maxdd"], row["maxdd"])
            self.assertLessEqual(row["maxdd"], 0.0)

    def test_v2_is_the_only_allocation_that_cuts_the_tail(self):
        rows = {row["key"]: row for row in self.payload["methods"]}
        # Less negative is better.
        self.assertGreater(rows["v2"]["worst_maxdd"], rows["full"]["worst_maxdd"])
        self.assertGreater(rows["v2"]["maxdd"], rows["full"]["maxdd"])


if __name__ == "__main__":
    unittest.main()
