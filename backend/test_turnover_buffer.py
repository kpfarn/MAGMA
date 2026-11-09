"""Tests for the optional rank-buffer portfolio selector."""

import unittest

import numpy as np

try:
    from head_pit_eval import select_baskets
except ImportError:
    from .head_pit_eval import select_baskets


class RankBufferTests(unittest.TestCase):
    def test_zero_buffer_matches_plain_top_and_bottom(self):
        names = ["A", "B", "C", "D", "E", "F"]
        scores = np.array([0.9, 0.7, 0.4, 0.3, 0.2, 0.1])
        previous = ({"C": 0.5, "D": 0.5}, {"A": -0.5, "B": -0.5})

        top, bottom = select_baskets(scores, names, 2, buffer=0, previous=previous)

        np.testing.assert_array_equal(top, [0, 1])
        np.testing.assert_array_equal(bottom, [5, 4])

    def test_buffer_retains_near_boundary_holdings_and_fills_vacancies(self):
        names = ["A", "B", "C", "D", "E", "F"]
        scores = np.array([0.9, 0.8, 0.7, 0.3, 0.2, 0.1])
        previous = ({"B": 0.5, "C": 0.5}, {"D": -0.5, "E": -0.5})

        top, bottom = select_baskets(scores, names, 2, buffer=1, previous=previous)

        self.assertEqual({names[index] for index in top}, {"B", "C"})
        self.assertEqual({names[index] for index in bottom}, {"D", "E"})
        self.assertFalse(set(top) & set(bottom))

    def test_holdings_outside_buffer_are_replaced(self):
        names = ["A", "B", "C", "D", "E", "F"]
        scores = np.array([0.9, 0.8, 0.7, 0.3, 0.2, 0.1])
        previous = ({"E": 0.5, "F": 0.5}, {"A": -0.5, "B": -0.5})

        top, bottom = select_baskets(scores, names, 2, buffer=1, previous=previous)

        self.assertEqual({names[index] for index in top}, {"A", "B"})
        self.assertEqual({names[index] for index in bottom}, {"E", "F"})


if __name__ == "__main__":
    unittest.main()
