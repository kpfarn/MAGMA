"""Tests for the vectorized information coefficient."""

import unittest

import numpy as np
import pandas as pd

try:
    import backtest
except ImportError:
    from . import backtest


class InformationCoefficientTests(unittest.TestCase):
    def test_matches_rowwise_spearman(self):
        rng = np.random.default_rng(42)
        dates = pd.date_range("2024-01-01", periods=40, freq="B")
        names = [f"S{i}" for i in range(50)]
        scores = pd.DataFrame(rng.normal(size=(len(dates), len(names))), index=dates, columns=names)
        forward = pd.DataFrame(rng.normal(size=(len(dates), len(names))), index=dates, columns=names)
        members = pd.DataFrame(rng.random(size=(len(dates), len(names))) > 0.2, index=dates, columns=names)

        expected = []
        for date in dates:
            valid = members.loc[date] & scores.loc[date].notna() & forward.loc[date].notna()
            if valid.sum() > 20:
                expected.append(scores.loc[date][valid].corr(forward.loc[date][valid], method="spearman"))

        result = backtest.information_coefficient(scores, forward, members)
        self.assertAlmostEqual(result["mean"], float(np.nanmean(expected)), places=12)
        self.assertAlmostEqual(result["median"], float(np.nanmedian(expected)), places=12)


if __name__ == "__main__":
    unittest.main()
