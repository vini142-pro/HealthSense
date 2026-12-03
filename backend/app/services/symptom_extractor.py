"""Strict Pydantic-validated symptom extraction service."""

from pydantic import ValidationError

from app.models.schemas import ExtractedSymptoms
from app.services.llm_client import BaseLLMClient, LLMProviderError, MockLLMClient, get_llm_client

EXTRACTION_SYSTEM_PROMPT = """You are a clinical intake parser.
Extract structured symptom metadata from the user's message and return STRICT JSON ONLY matching:
{
  "symptoms": ["string"],
  "duration": "string or null",
  "severity": "mild | moderate | severe | unknown",
  "body_part": "string or null",
  "age": integer or null,
  "existing_conditions": ["string"]
}
Do NOT diagnose. Do NOT recommend medications or dosages."""


class SymptomExtractor:
    """Extracts structured symptom entities using the configured LLM wrapper."""

    def __init__(self, llm_client: BaseLLMClient | None = None) -> None:
        self.llm_client = llm_client or get_llm_client()
        self.fallback_client = MockLLMClient()

    def extract(self, normalized_text: str) -> ExtractedSymptoms:
        """Extract and validate symptom structure from normalized text."""
        try:
            raw_json = self.llm_client.generate_json(
                system_prompt=EXTRACTION_SYSTEM_PROMPT,
                user_prompt=normalized_text,
            )
            return ExtractedSymptoms.model_validate(raw_json)
        except (LLMProviderError, ValidationError):
            fallback_json = self.fallback_client.generate_json(
                system_prompt=EXTRACTION_SYSTEM_PROMPT,
                user_prompt=normalized_text,
            )
            return ExtractedSymptoms.model_validate(fallback_json)
