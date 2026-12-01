import unittest

import numpy as np
import pandas as pd

from siamese_tail_forward import basket_turnover, settle_pending


class SiameseTailForwardTests(unittest.TestCase):
    def test_basket_turnover_is_one_way_long_only_turnover(self):
        self.assertEqual(basket_turnover(["A", "B"], None), 1.0)
        self.assertEqual(basket_turnover(["A", "B"], ["A", "B"]), 0.0)
        self.assertEqual(basket_turnover(["B", "C"], ["A", "B"]), 1.0)

    def test_settlement_scores_top_decile_hits_and_costed_returns(self):
        names = [f"S{i:02d}" for i in range(20)]
        dates = pd.bdate_range("2026-01-05", periods=22)
        daily = np.tile(np.linspace(-0.005, 0.005, len(names)), (len(dates), 1))
        returns = pd.DataFrame(daily, index=dates, columns=names)
        ledger = {"predictions": [{
            "signal_date": dates[0].date().isoformat(),
            "names": names,
            "top_names": {
                "siamese_top10": names[-10:],
                "momentum_top10": names[:10],
            },
            "turnover": {"siamese": 1.0, "momentum": 1.0},
            "settlement": None,
        }]}
        self.assertEqual(settle_pending(ledger, returns), 1)
        settled = ledger["predictions"][0]["settlement"]
        self.assertEqual(settled["top10_hit_rate"], {"siamese": 1.0, "momentum": 0.0})
        self.assertGreater(settled["gross_return"]["siamese"], settled["gross_return"]["momentum"])
        self.assertLess(settled["net_return"]["siamese"]["10"], settled["gross_return"]["siamese"])
        self.assertEqual(settled["end_date"], dates[21].date().isoformat())


if __name__ == "__main__":
    unittest.main()
