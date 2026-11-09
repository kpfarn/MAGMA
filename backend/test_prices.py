"""Tests for non-destructive tail refresh of adjusted-price cache files."""

import tempfile
import unittest
from pathlib import Path

import pandas as pd

try:
    from prices import merge_tail, read_cached, write_cached
    from panel import read_adjusted_close
except ImportError:
    from .prices import merge_tail, read_cached, write_cached
    from .panel import read_adjusted_close


class PriceTailRefreshTests(unittest.TestCase):
    def test_tail_merge_preserves_history_and_writes_readable_yfinance_header(self):
        dates = pd.to_datetime(["2026-10-21", "2026-10-22"])
        cached = pd.DataFrame(
            {"Close": [10.0, 11.0], "High": [10.0, 11.0], "Low": [10.0, 11.0], "Open": [10.0, 11.0], "Volume": [100, 110]},
            index=dates,
        )
        with tempfile.TemporaryDirectory() as folder:
            path = str(Path(folder, "ABC.csv"))
            write_cached(path, "ABC", cached)
            update_index = pd.to_datetime(["2026-10-22", "2026-10-23"])
            update = pd.DataFrame(
                [[12.0, 120], [13.0, 130]],
                index=update_index,
                columns=pd.MultiIndex.from_tuples([("Close", "ABC"), ("Volume", "ABC")]),
            )
            combined = merge_tail(path, "ABC", update)
            reread = read_cached(path)
            adjusted_close = read_adjusted_close(path)

        self.assertEqual(len(combined), 3)
        self.assertEqual(len(reread), 3)
        self.assertEqual(float(reread.loc["2026-10-22", "Close"]), 12.0)
        self.assertEqual(float(adjusted_close.loc["2026-10-21"]), 10.0)
        self.assertEqual(float(adjusted_close.loc["2026-10-23"]), 13.0)


if __name__ == "__main__":
    unittest.main()
