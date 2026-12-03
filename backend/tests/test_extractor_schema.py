"""Unit tests for symptom extraction schema, fallback behavior, and logging redaction."""

import json
import logging

from app.models.schemas import ExtractedSymptoms
from app.services.llm_client import BaseLLMClient, LLMProviderError
from app.services.normalizer import normalize_symptom_text
from app.services.symptom_extractor import SymptomExtractor
from app.utils.logging import JsonFormatter


class BrokenLLMClient(BaseLLMClient):
    """Simulates a failing or malformed external LLM provider."""

    def generate_json(self, system_prompt: str, user_prompt: str) -> dict:
        raise LLMProviderError("Simulated provider failure")


class InvalidSchemaLLMClient(BaseLLMClient):
    """Simulates an LLM returning invalid schema values."""

    def generate_json(self, system_prompt: str, user_prompt: str) -> dict:
        return {"symptoms": "cough", "severity": "invalid_severity", "age": -5}


def test_normalizer_maps_hinglish_terms() -> None:
    normalized = normalize_symptom_text("Mujhe kal se bukhaar aur pet dard hai")
    assert "fever" in normalized
    assert "stomach pain" in normalized


def test_extractor_falls_back_cleanly_on_provider_error() -> None:
    extractor = SymptomExtractor(llm_client=BrokenLLMClient())
    extracted = extractor.extract("mild fever and sore throat for 2 days, age 28")
    assert isinstance(extracted, ExtractedSymptoms)
    assert "fever" in extracted.symptoms
    assert "sore throat" in extracted.symptoms
    assert extracted.duration == "2 days"
    assert extracted.age == 28


def test_extractor_falls_back_on_invalid_schema() -> None:
    extractor = SymptomExtractor(llm_client=InvalidSchemaLLMClient())
    extracted = extractor.extract("mild cough for 3 days")
    assert extracted.severity in ("mild", "moderate", "severe", "unknown")
    assert "cough" in extracted.symptoms


def test_structured_logger_redacts_raw_health_text() -> None:
    formatter = JsonFormatter()
    record = logging.LogRecord(
        name="test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="triage_started",
        args=(),
        exc_info=None,
    )
    record.structured_fields = {
        "session_id": "abc-123",
        "symptom_text": "Sensitive raw patient symptom description",
        "answers": {"breathing": "severe"},
    }
    output = json.loads(formatter.format(record))
    assert output["session_id"] == "abc-123"
    assert output["symptom_text"] == "[REDACTED_HEALTH_TEXT]"
    assert output["answers"] == "[REDACTED_HEALTH_TEXT]"
