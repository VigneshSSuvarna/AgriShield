import json
import re
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from openai import APITimeoutError, RateLimitError

from backend.llm_formatter import llm_client

MOCK_PATH = Path(__file__).resolve().parent.parent / "contract_mock.json"


class TestLLMFallback(unittest.TestCase):
    def setUp(self):
        with open(MOCK_PATH, "r", encoding="utf-8") as f:
            self.mock_contract = json.load(f)
        llm_client._CLIENT = None  # Reset singleton before each test

    def tearDown(self):
        llm_client._CLIENT = None

    def _assert_valid_markdown(self, md: str, latency: float):
        self.assertIsInstance(md, str)
        for index, heading in enumerate(llm_client.REPORT_HEADINGS, start=1):
            self.assertIn(f"### {index}. {heading}", md)
        word_count = len(re.findall(r"\b[\w]+(?:['’-][\w]+)*\b", md))
        self.assertGreaterEqual(word_count, 450)
        self.assertLessEqual(word_count, 650)
        self.assertIn("**Moisture (+0.450):**", md)
        self.assertLess(latency, 0.5)

    def test_disease_context_is_used_by_the_deterministic_report(self):
        contract = dict(self.mock_contract)
        contract["disease_context"] = {
            "causal_agent": "Alternaria solani",
            "visual_symptoms": ["Target-like lesions on older leaves"],
            "favorable_conditions": ["Warm weather and prolonged leaf wetness"],
            "immediate_actions": ["Inspect lower leaves and record affected plants"],
            "treatment_protocol": ["Confirm locally before selecting a registered product"],
            "preventive_practices": ["Manage residues and avoid prolonged leaf wetness"],
        }
        prompt_context = json.loads(
            llm_client.build_diagnosis_messages(contract)[1]["content"]
        )
        self.assertEqual(prompt_context["disease_context"], contract["disease_context"])

        report = llm_client._fallback_report(contract, "test")

        self.assertIn("Alternaria solani", report)
        self.assertIn("Target-like lesions on older leaves", report)
        self.assertIn("Confirm locally before selecting a registered product", report)
        self.assertIn("Manage residues and avoid prolonged leaf wetness", report)
        self._assert_valid_markdown(report, 0.0)

    def test_live_prompt_uses_complete_six_section_report_and_token_budget(self):
        body = "Observe crop stage, soil, weather, symptoms, and field response. "
        live_report = "\n\n".join(
            f"### {index}. {heading}\n\n{body * 9}"
            for index, heading in enumerate(llm_client.REPORT_HEADINGS, start=1)
        )
        mock_response = MagicMock()
        mock_response.choices = [
            MagicMock(
                finish_reason="stop",
                message=MagicMock(content=live_report),
            )
        ]
        mock_client = MagicMock()
        mock_client.chat.completions.create.return_value = mock_response

        with (
            patch.dict(
                "os.environ",
                {
                    "LLM_API_KEY": "test-key",
                    "OPENROUTER_API_KEY": "",
                    "GROQ_API_KEY": "",
                    "LLM_MAX_TOKENS": "900",
                },
                clear=False,
            ),
            patch(
                "backend.llm_formatter.llm_client.get_llm_client",
                return_value=mock_client,
            ),
            patch(
                "backend.llm_formatter.llm_client._resolve_provider_config",
                return_value=("test-key", "https://example.test/v1", "test-model"),
            ),
        ):
            report, _ = llm_client.format_diagnosis_markdown(self.mock_contract)

        for index, heading in enumerate(llm_client.REPORT_HEADINGS, start=1):
            self.assertIn(f"### {index}. {heading}", report)
        call = mock_client.chat.completions.create.call_args
        self.assertEqual(call.kwargs["max_tokens"], 1200)
        self.assertIn("450–650 words", call.kwargs["messages"][0]["content"])

    @patch.dict("os.environ", {"LLM_API_KEY": "", "OPENROUTER_API_KEY": ""}, clear=False)
    def test_missing_api_key_triggers_fallback(self):
        md, latency = llm_client.format_diagnosis_markdown(self.mock_contract)
        self._assert_valid_markdown(md, latency)

    @patch("backend.llm_formatter.llm_client.get_llm_client")
    @patch(
        "backend.llm_formatter.llm_client._resolve_provider_config",
        return_value=("key", "https://example.test/v1", "test-model"),
    )
    def test_timeout_triggers_fallback(self, _mock_cfg, mock_get_client):
        mock_client = MagicMock()
        mock_client.chat.completions.create.side_effect = APITimeoutError(
            request=MagicMock()
        )
        mock_get_client.return_value = mock_client

        md, latency = llm_client.format_diagnosis_markdown(self.mock_contract)
        self._assert_valid_markdown(md, latency)

    @patch("backend.llm_formatter.llm_client.get_llm_client")
    @patch(
        "backend.llm_formatter.llm_client._resolve_provider_config",
        return_value=("key", "https://example.test/v1", "test-model"),
    )
    def test_rate_limit_429_triggers_fallback(self, _mock_cfg, mock_get_client):
        mock_client = MagicMock()
        mock_response = MagicMock()
        mock_response.status_code = 429
        mock_client.chat.completions.create.side_effect = RateLimitError(
            message="Rate limit exceeded", response=mock_response, body=None
        )
        mock_get_client.return_value = mock_client

        md, latency = llm_client.format_diagnosis_markdown(self.mock_contract)
        self._assert_valid_markdown(md, latency)

    @patch("backend.llm_formatter.llm_client.get_llm_client")
    @patch(
        "backend.llm_formatter.llm_client._resolve_provider_config",
        return_value=("key", "https://example.test/v1", "test-model"),
    )
    def test_empty_response_triggers_fallback(self, _mock_cfg, mock_get_client):
        mock_response = MagicMock()
        mock_response.choices = [MagicMock(message=MagicMock(content="   "))]
        mock_client = MagicMock()
        mock_client.chat.completions.create.return_value = mock_response
        mock_get_client.return_value = mock_client

        md, latency = llm_client.format_diagnosis_markdown(self.mock_contract)
        self._assert_valid_markdown(md, latency)


if __name__ == "__main__":
    unittest.main()