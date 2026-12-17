"""AgriShield Feature 6: LLM formatting with offline fallback."""

import json
import logging
import os
import re
import time
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from dotenv import load_dotenv
from openai import OpenAI

try:
    from backend.llm_formatter.prompt_templates import (
        REPORT_HEADINGS,
        assemble_markdown_report,
        build_diagnosis_messages,
    )
except ImportError:
    try:
        from llm_formatter.prompt_templates import (
            REPORT_HEADINGS,
            assemble_markdown_report,
            build_diagnosis_messages,
        )
    except ImportError:
        from prompt_templates import (
            REPORT_HEADINGS,
            assemble_markdown_report,
            build_diagnosis_messages,
        )


logger = logging.getLogger(__name__)

BACKEND_DIR = Path(__file__).resolve().parent.parent

load_dotenv(BACKEND_DIR / ".env", override=True)

_CLIENT: Optional[OpenAI] = None
_CLIENT_KEY: Optional[Tuple[str, str, float]] = None
LAST_REPORT_SOURCE: str = "deterministic_fallback"
MIN_REPORT_WORDS = 450
MAX_REPORT_WORDS = 650


def _get_api_key() -> str:
    return (
        os.getenv("LLM_API_KEY")
        or os.getenv("OPENROUTER_API_KEY")
        or os.getenv("GROQ_API_KEY")
        or ""
    ).strip()


def _resolve_provider_config() -> Tuple[str, str, str]:
    api_key = _get_api_key()

    if not api_key:
        raise ValueError("No LLM API key configured")

    if api_key.startswith("gsk_") or os.getenv("GROQ_API_KEY"):
        base_url = (
            os.getenv("LLM_BASE_URL")
            or "https://api.groq.com/openai/v1"
        ).strip()

        model = (
            os.getenv("LLM_MODEL")
            or "llama-3.1-8b-instant"
        ).strip()
    else:
        base_url = (
            os.getenv("LLM_BASE_URL")
            or os.getenv("OPENROUTER_BASE_URL")
            or "https://openrouter.ai/api/v1"
        ).strip()

        configured_model = (
            os.getenv("LLM_MODEL")
            or os.getenv("OPENROUTER_MODEL")
            or ""
        ).strip()

        model = (
            "openrouter/free"
            if configured_model in ("", "auto")
            else configured_model
        )

    return api_key, base_url, model


def _get_timeout_seconds() -> float:
    try:
        timeout = float(os.getenv("LLM_TIMEOUT", "10"))
    except ValueError:
        timeout = 10.0
    return max(1.0, timeout)


def get_llm_client() -> OpenAI:
    """Return an OpenAI-compatible client for the current provider configuration."""
    global _CLIENT, _CLIENT_KEY

    api_key, base_url, _ = _resolve_provider_config()
    timeout = _get_timeout_seconds()
    config_key = (api_key, base_url, timeout)

    if _CLIENT is None or _CLIENT_KEY != config_key:
        _CLIENT = OpenAI(
            api_key=api_key,
            base_url=base_url,
            timeout=timeout,
            max_retries=0,
            default_headers={
                "HTTP-Referer": os.getenv(
                    "FRONTEND_URL",
                    "http://localhost:5173",
                ),
                "X-Title": "AgriShield Crop Expert System",
            },
        )
        _CLIENT_KEY = config_key

    return _CLIENT


def _fallback_shap_bullets(
    contract_data: Dict[str, Any],
) -> str:
    """Generate SHAP bullets from actual supplied contributions."""
    data = contract_data if isinstance(contract_data, dict) else {}
    lines = []

    prediction = data.get("prediction", "Unknown")

    for item in data.get("shap_drivers") or []:
        if not isinstance(item, dict):
            continue

        feature = item.get("feature", "Sensor")

        try:
            impact = float(item.get("impact", 0))
        except (ValueError, TypeError):
            continue

        if impact > 0:
            direction = "Increases the model score"
        elif impact < 0:
            direction = "Decreases the model score"
        else:
            direction = "Does not change the model score"

        lines.append(
            f"- **{feature} ({impact:+.3f}):** "
            f"{direction} for {prediction}."
        )

    return "\n".join(lines) or "- No SHAP contributions available."


def _complete_report(markdown: str) -> bool:
    """Reject empty, truncated, or undersized six-section LLM responses."""
    if not isinstance(markdown, str) or not markdown.strip():
        return False

    markers = [
        f"### {index}. {heading}"
        for index, heading in enumerate(REPORT_HEADINGS, start=1)
    ]
    positions = [markdown.find(marker) for marker in markers]
    if any(position < 0 for position in positions):
        return False
    if positions != sorted(positions) or any(
        markdown.count(marker) != 1 for marker in markers
    ):
        return False

    word_count = len(re.findall(r"\b[\w]+(?:['’-][\w]+)*\b", markdown))
    if not MIN_REPORT_WORDS <= word_count <= MAX_REPORT_WORDS - 10:
        return False

    for index, start in enumerate(positions):
        end = positions[index + 1] if index + 1 < len(positions) else len(markdown)
        section_words = re.findall(
            r"\b[\w]+(?:['’-][\w]+)*\b",
            markdown[start:end],
        )
        if len(section_words) < 20:
            return False

    return True


def _fallback_report(
    contract_data: Dict[str, Any],
    reason: str,
) -> str:
    safe_contract = contract_data if isinstance(contract_data, dict) else {}
    return assemble_markdown_report(
        safe_contract,
        llm_driver_bullets=_fallback_shap_bullets(safe_contract),
        report_source=f"deterministic_fallback ({reason})",
    )


def format_diagnosis_markdown(
    contract_data: Dict[str, Any],
) -> Tuple[str, float]:
    """Return a six-section Markdown report and elapsed time.

    Any missing key, provider error, timeout, or incomplete response
    triggers the deterministic report builder.
    """
    global LAST_REPORT_SOURCE
    started = time.perf_counter()
    safe_contract = contract_data if isinstance(contract_data, dict) else {}

    if not _get_api_key():
        report = _fallback_report(safe_contract, "no_api_key")
        elapsed = time.perf_counter() - started
        LAST_REPORT_SOURCE = "deterministic_fallback"
        logger.info("Generated offline fallback report in %.3fs", elapsed)
        return report, elapsed

    try:
        client = get_llm_client()
        _, _, model = _resolve_provider_config()
        messages = build_diagnosis_messages(safe_contract)

        try:
            max_tokens = int(os.getenv("LLM_MAX_TOKENS", "1400"))
        except ValueError:
            max_tokens = 1400
        max_tokens = min(1400, max(1200, max_tokens))

        response = client.chat.completions.create(
            model=model,
            messages=messages,
            temperature=0.0,
            max_tokens=max_tokens,
        )

        choices = getattr(response, "choices", None) or []
        if not choices:
            raise ValueError("Empty completion choices")

        first = choices[0]
        finish_reason = getattr(first, "finish_reason", None)
        message = getattr(first, "message", None)
        content = getattr(message, "content", None)

        if not isinstance(content, str):
            raise ValueError("Non-text LLM response")

        report = content.strip()

        if finish_reason == "length":
            raise ValueError("LLM response was truncated")

        if not _complete_report(report):
            raise ValueError("LLM report missing required sections")

        report += (
            "\n\n---\n"
            f"*Report source: LLM-assisted ({model}). "
            "Verify agricultural recommendations locally.*"
        )
        source = "llm_live"

    except Exception as exc:
        logger.warning(
            "LLM formatting failed (%s); using deterministic fallback.",
            type(exc).__name__,
        )
        report = _fallback_report(safe_contract, type(exc).__name__)
        source = "deterministic_fallback"

    elapsed = time.perf_counter() - started
    LAST_REPORT_SOURCE = source
    logger.info("Report source=%s, latency=%.3fs", source, elapsed)
    return report, elapsed


if __name__ == "__main__":
    mock_file = BACKEND_DIR / "contract_mock.json"

    with open(mock_file, "r", encoding="utf-8") as file:
        mock_contract = json.load(file)

    markdown, elapsed = format_diagnosis_markdown(mock_contract)
    print(markdown)
    print(f"\nReport generation time: {elapsed:.3f}s")
