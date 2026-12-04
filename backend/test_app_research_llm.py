"""Tests for the optional hosted-model research rewrite."""

import os
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import app  # noqa: E402


class ResearchLlmTests(unittest.TestCase):
    def test_api_research_attaches_optional_model_text(self):
        with patch.object(app, "_research_buy", return_value={"headline": "Buy"}), patch.object(
            app, "_research_llm_rewrite", return_value=("Plain English rewrite", None)
        ) as rewrite:
            result = app.api_research("buy", llm=True)

        rewrite.assert_called_once()
        self.assertEqual(result["llm_text"], "Plain English rewrite")
        self.assertIn("llm_model", result)

    def test_api_research_skips_model_by_default(self):
        with patch.dict(os.environ, {"RESEARCH_LLM_ENABLED": "0"}, clear=False), patch.object(
            app, "_research_buy", return_value={"headline": "Buy"}
        ), patch.object(app, "_research_llm_rewrite") as rewrite:
            result = app.api_research("buy")

        rewrite.assert_not_called()
        self.assertNotIn("llm_text", result)

    def test_missing_api_key_returns_a_clear_error(self):
        with patch.dict(
            os.environ,
            {"AI_GATEWAY_API_KEY": "", "RESEARCH_LLM_API_KEY": ""},
            clear=False,
        ):
            text, error = app._research_llm_rewrite("buy", {"headline": "Buy"})
        self.assertIsNone(text)
        self.assertIn("AI_GATEWAY_API_KEY", error)

    def test_placeholder_key_is_rejected(self):
        with patch.dict(
            os.environ,
            {"AI_GATEWAY_API_KEY": "placeholder", "RESEARCH_LLM_API_KEY": ""},
            clear=False,
        ):
            text, error = app._research_llm_rewrite("buy", {"headline": "Buy"})
        self.assertIsNone(text)
        self.assertIn("not a real key", error)


if __name__ == "__main__":
    unittest.main()
