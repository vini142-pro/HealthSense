"""Hypothesis-driven follow-up question agent backed by YAML Complaint Protocols + safe LLM fallback."""

from __future__ import annotations

import json
import logging

from pydantic import BaseModel, Field, ValidationError

from app.models.schemas import ExtractedSymptoms, FollowUpQuestion
from app.services.llm_client import BaseLLMClient, LLMProviderError, MockLLMClient, get_llm_client
from app.services.protocol_engine import HypothesisProtocolEngine
from app.utils.logging import get_logger, log_event

logger = get_logger("healthsense.followup")

FOLLOWUP_SYSTEM_PROMPT = """You are a clinical follow-up question generator for a safe health triage assistant.
No complaint protocol matched this rare symptom, so generate 2 to 4 safe, symptom-specific clarifying questions
focusing on red-flag warning signs, duration, severity, and progression.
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
Never diagnose, never prescribe, and never mention medicine names or dosages."""


class FollowUpBatch(BaseModel):
    """Strict Pydantic validation for LLM-generated follow-up questions."""

    questions: list[FollowUpQuestion] = Field(..., min_length=1, max_length=5)


class FollowUpAgent:
    """Selects discriminating complaint-protocol questions or logs unmatched fallback."""

    def __init__(
        self,
        llm_client: BaseLLMClient | None = None,
        protocol_engine: HypothesisProtocolEngine | None = None,
    ) -> None:
        self.llm_client = llm_client or get_llm_client()
        self.fallback_client = MockLLMClient()
        self.protocol_engine = protocol_engine or HypothesisProtocolEngine()

    def generate_questions(
        self,
        extracted: ExtractedSymptoms,
        existing_answers: dict[str, str] | None = None,
        raw_text: str = "",
        asked_ids: set[str] | None = None,
        session_id: str | None = None,
    ) -> list[FollowUpQuestion]:
        """Return next discriminating follow-up questions from matched protocols or safe fallback."""
        answers = existing_answers or {}
        answered = set(answers.keys())

        matched_protocols = self.protocol_engine.match_protocols(
            raw_text=raw_text,
            normalized_text=raw_text,
            extracted=extracted,
        )
        extracted.matched_protocols = [p.complaint for p in matched_protocols]

        if matched_protocols:
            return self.protocol_engine.select_next_questions(
                protocols=matched_protocols,
                raw_text=raw_text,
                normalized_text=raw_text,
                extracted=extracted,
                existing_answers=answers,
                asked_ids=asked_ids,
            )

        # No YAML protocol matched: log privacy-safe unmatched_complaint event and use safe fallback
        log_event(
            logger,
            logging.INFO,
            "unmatched_complaint",
            session_id=session_id or "unknown",
            symptom_count=len(extracted.symptoms),
            has_body_part=bool(extracted.body_part),
        )

        # If already asked at least 1 fallback question in prior round, stop asking
        if answered:
            return []

        payload = json.dumps(
            {
                "raw_text": raw_text,
                "symptoms": extracted.symptoms,
                "duration": extracted.duration,
                "severity": extracted.severity,
                "body_part": extracted.body_part,
                "age": extracted.age,
                "existing_conditions": extracted.existing_conditions,
                "answered_ids": list(answered),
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
                return filtered[:4]
        except (LLMProviderError, ValidationError):
            pass

        fallback_json = self.fallback_client.generate_json(
            system_prompt=FOLLOWUP_SYSTEM_PROMPT,
            user_prompt=payload,
        )
        batch = FollowUpBatch.model_validate(fallback_json)
        return [q for q in batch.questions if q.id not in answered][:4]
