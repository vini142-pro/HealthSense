"""Adaptive follow-up question agent generating 3-5 symptom-specific questions."""

from __future__ import annotations

import json

from pydantic import BaseModel, Field, ValidationError

from app.models.schemas import ExtractedSymptoms, FollowUpQuestion
from app.services.llm_client import BaseLLMClient, LLMProviderError, MockLLMClient, get_llm_client

FOLLOWUP_SYSTEM_PROMPT = """You are a clinical follow-up question generator for a safe health triage assistant.
Given the user's symptoms and missing metadata, generate 3 to 5 targeted multiple-choice follow-up questions
SPECIFICALLY tailored to those symptoms (do NOT ask generic irrelevant questions).
Always screen for symptom-specific warning signs and critical missing details (like duration, age, fever, or chronic conditions when relevant).
Return STRICT JSON ONLY matching:
{
  "questions": [
    {
      "id": "snake_case_id",
      "field": "field_name",
      "question": "Clear plain-language question?",
      "input_type": "choice",
      "options": ["Option 1", "Option 2", "Option 3"],
      "required": true
    }
  ]
}
Never diagnose and never mention medicine names or dosages."""


class FollowUpBatch(BaseModel):
    """Strict Pydantic validation for LLM-generated follow-up questions."""

    questions: list[FollowUpQuestion] = Field(..., min_length=1, max_length=5)


class FollowUpAgent:
    """Generates 3-5 symptom-specific clarifying questions using LLM + safe fallback."""

    def __init__(self, llm_client: BaseLLMClient | None = None) -> None:
        self.llm_client = llm_client or get_llm_client()
        self.fallback_client = MockLLMClient()

    def generate_questions(
        self,
        extracted: ExtractedSymptoms,
        existing_answers: dict[str, str] | None = None,
        raw_text: str = "",
    ) -> list[FollowUpQuestion]:
        """Return 3-5 targeted follow-up questions tailored to extracted symptoms."""
        answered = list((existing_answers or {}).keys())
        payload = json.dumps(
            {
                "raw_text": raw_text,
                "symptoms": extracted.symptoms,
                "duration": extracted.duration,
                "severity": extracted.severity,
                "body_part": extracted.body_part,
                "age": extracted.age,
                "existing_conditions": extracted.existing_conditions,
                "answered_ids": answered,
            }
        )

        try:
            raw_json = self.llm_client.generate_json(
                system_prompt=FOLLOWUP_SYSTEM_PROMPT,
                user_prompt=payload,
            )
            batch = FollowUpBatch.model_validate(raw_json)
            filtered = [q for q in batch.questions if q.id not in answered and len(q.options) >= 2]
            if filtered:
                return filtered[:5]
        except (LLMProviderError, ValidationError):
            pass

        fallback_json = self.fallback_client.generate_json(
            system_prompt=FOLLOWUP_SYSTEM_PROMPT,
            user_prompt=payload,
        )
        batch = FollowUpBatch.model_validate(fallback_json)
        return [q for q in batch.questions if q.id not in answered][:5]
