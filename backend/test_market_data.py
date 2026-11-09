"""Unit tests for the shared point-in-time market-data transformations."""

import unittest
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

try:
    from panel import canonical_panel, canonical_prices
    from security_master import asset_id, normalize_symbol
except ImportError:
    from .panel import canonical_panel, canonical_prices
    from .security_master import asset_id, normalize_symbol


class SecurityIdentityTests(unittest.TestCase):
    def test_yahoo_share_class_and_ticker_change_normalization(self):
        self.assertEqual(normalize_symbol("BRK.B"), "BRK-B")
        self.assertEqual(normalize_symbol("BRKB"), "BRK-B")
        self.assertEqual(normalize_symbol("BFB"), "BF-B")
        self.assertEqual(asset_id("FB"), "META")
        self.assertEqual(asset_id("PCLN"), "BKNG")
        self.assertEqual(asset_id("WLTW"), "WTW")
        self.assertEqual(asset_id("ANTM"), "ELV")


class CanonicalPanelTests(unittest.TestCase):
    def test_recycled_symbol_history_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "REUSE.csv").write_text(
                "Price,Close\nTicker,REUSE\nDate,\n2015-01-02,10\n2015-01-05,11\n"
            )
            membership = pd.DataFrame({"date": ["2013-01-01"], "ticker": ["REUSE"]})
            prices, provenance = canonical_prices(["REUSE"], folder, membership)
        self.assertTrue(prices.empty)
        self.assertEqual(provenance, {})

    def test_reviewed_ticker_change_can_keep_partial_history_flaggable(self):
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "BKNG.csv").write_text(
                "Price,Close\nTicker,BKNG\nDate,\n2018-02-27,10\n2018-02-28,11\n"
            )
            membership = pd.DataFrame({"date": ["2013-01-01"], "ticker": ["PCLN"]})
            prices, _ = canonical_prices(["PCLN"], folder, membership)
        self.assertIn("BKNG", prices.columns)
        self.assertEqual(prices.index.min(), pd.Timestamp("2018-02-27"))

    def test_recovered_share_class_symbol_is_not_rejected_as_recycled(self):
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "BRK-B.csv").write_text(
                "Price,Close\nTicker,BRK-B\nDate,\n2015-07-01,100\n2015-07-02,101\n"
            )
            membership = pd.DataFrame({"date": ["2013-01-01"], "ticker": ["BRKB"]})
            prices, _ = canonical_prices(["BRKB"], folder, membership)
        self.assertIn("BRK-B", prices.columns)

    def test_aliases_missing_prices_and_death_outcomes_are_distinct(self):
        dates = pd.to_datetime([
            "2024-01-02", "2024-01-03", "2024-01-04",
            "2024-01-05", "2024-01-08", "2024-01-09",
        ])
        closes = pd.DataFrame(
            {"META": [10.0, 11.0, 12.0, 12.0, 13.0, 14.0]},
            index=dates,
        )
        rows = pd.DataFrame([
            ("2024-01-01", "FB"), ("2024-01-01", "DEAD"), ("2024-01-01", "OPEN"),
            ("2024-01-04", "META"), ("2024-01-04", "OPEN"),
            ("2024-01-08", "META"), ("2024-01-08", "OPEN"),
        ], columns=["date", "ticker"])
        result = canonical_panel(closes, rows)

        members = result["members"]
        self.assertIn("META", members.columns)
        self.assertTrue(members["META"].all())
        self.assertFalse(members.loc["2024-01-04":, "DEAD"].any())
        self.assertTrue(members["OPEN"].all())

        observed = result["returns"]
        self.assertAlmostEqual(observed.loc[dates[1], "META"], 0.1)
        self.assertTrue(np.isnan(observed.loc[dates[0], "META"]))

        total = result["total_loss_returns"]
        imputed = result["return_imputed"]
        # The missing security is explicitly assumed cash-like while held, then
        # receives a -100% sensitivity outcome on the next quarterly snapshot.
        self.assertEqual(total.loc[dates[0], "DEAD"], 0.0)
        self.assertEqual(total.loc[dates[1], "DEAD"], 0.0)
        self.assertEqual(total.loc[dates[2], "DEAD"], -1.0)
        self.assertTrue(imputed.loc[dates[2], "DEAD"])
        # A missing price for a still-current member is not mislabeled a death.
        self.assertEqual(total.loc[dates[-1], "OPEN"], 0.0)
        self.assertFalse(
            (result["exit_events"].loc[lambda x: x.asset_id == "OPEN", "status"] == "unpriceable_exit").any()
        )


if __name__ == "__main__":
    unittest.main()
