"""Tests for the interactive lead-lag endpoint."""

import os
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import app  # noqa: E402


class LeadLagEndpointTests(unittest.TestCase):
    def test_endpoint_reads_the_explorer_data(self):
        payload = {"protocol": "lead-lag-explorer-v1", "snapshots": []}
        with patch.object(app, "_demo_json", return_value=payload) as loader:
            result = app.api_lead_lag()
        loader.assert_called_once_with(
            "lead_lag_explorer.json",
            "lead_lag_explorer.json missing; run `make lead-lag-explorer`",
        )
        self.assertIs(result, payload)

    def test_api_index_lists_the_page(self):
        self.assertEqual(app.api_index()["lead_lag"], "/lead-lag")


if __name__ == "__main__":
    unittest.main()
