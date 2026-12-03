"""Reasoning and doctor-visit summary builder (non-diagnostic, symptom-specific, safe guidance)."""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone

from pydantic import BaseModel, Field, ValidationError

from app.models.schemas import (
    MANDATORY_DISCLAIMER,
    DoctorVisitSummary,
    ExtractedSymptoms,
    PossibleExplanation,
    RedFlagResult,
    TriageResult,
    UrgencyLevel,
)
from app.services.clinical_engine import ClinicalKnowledgeEngine
from app.services.llm_client import BaseLLMClient, LLMProviderError, MockLLMClient, get_llm_client

URGENCY_LABELS: dict[UrgencyLevel, str] = {
    "self_care": "Self-care",
    "see_doctor_soon": "See a doctor soon",
    "urgent_care_now": "Urgent care now",
}

REASONING_SYSTEM_PROMPT = """You are a clinical triage reasoning assistant.
Given extracted symptoms and follow-up answers, output STRICT JSON ONLY matching:
{
  "possible_explanations": [
    {
      "name": "Possible non-diagnostic explanation",
      "likelihood": "likely | possible | less likely",
      "rationale": "Plain-language rationale connecting symptoms and answers"
    }
  ],
  "what_to_do_next": [
    "Safe general self-care or clinician-follow-up step (NO medicine names, NO dosages)"
  ],
  "while_waiting_guidance": [
    "Safe non-drug comfort/hydration/intake step while waiting for a doctor consultation (NO medicine names, NO dosages)"
  ]
}
Rules:
- NEVER diagnose ("you have..."). Use "possible explanations".
- NEVER mention drug/medicine names or dosages.
- Tailor explanations, next steps, and while-waiting comfort tips specifically to the reported symptoms and follow-up answers."""


class ReasoningLLMOutput(BaseModel):
    """Strict schema for LLM-synthesized possible explanations and general next steps."""

    possible_explanations: list[PossibleExplanation] = Field(..., min_length=1, max_length=4)
    what_to_do_next: list[str] = Field(..., min_length=1, max_length=6)
    while_waiting_guidance: list[str] = Field(default_factory=list, max_length=5)


def _parse_age_from_answers(extracted: ExtractedSymptoms, answers: dict[str, str]) -> int | None:
    if extracted.age is not None:
        return extracted.age
    raw_age = answers.get("age", "")
    if raw_age.isdigit():
        return int(raw_age)
    age_group = answers.get("age_group", "").lower()
    if "infant" in age_group or "under 2" in age_group:
        return 1
    if "child" in age_group:
        return 7
    if "older adult" in age_group or "65+" in age_group:
        return 70
    if "adult" in age_group:
        return 30
    return None


class TriageReasoningService:
    """Computes urgency, symptom-specific explanations, safe guidance, and doctor summary."""

    def __init__(self, llm_client: BaseLLMClient | None = None) -> None:
        self.llm_client = llm_client or get_llm_client()
        self.fallback_client = MockLLMClient()
        self.clinical_engine = ClinicalKnowledgeEngine()

    def build_emergency_result(
        self,
        session_id: str,
        red_flag: RedFlagResult,
        extracted: ExtractedSymptoms | None,
        answers: dict[str, str],
        emergency_number: str,
    ) -> TriageResult:
        """Build immediate red-alert triage result when a rule-based red flag matches."""
        symptoms = extracted.symptoms if extracted and extracted.symptoms else ["Emergency red-flag symptom"]
        key_factors = [f"Red-flag rule triggered: {m.description}" for m in red_flag.matched_rules]
        what_to_do = [
            f"Call {emergency_number} or go to the nearest emergency room immediately.",
            "Do not drive yourself if feeling faint, dizzy, confused, or short of breath.",
            "Keep your phone nearby and ask someone to stay with you if possible.",
        ]
        seek_urgent = [
            "Emergency care is recommended right now based on the warning signs reported.",
        ]
        summary = DoctorVisitSummary(
            session_id=session_id,
            generated_at=datetime.now(timezone.utc),
            chief_symptoms=symptoms,
            duration=(extracted.duration if extracted and extracted.duration else answers.get("duration", "Not specified")),
            severity="severe",
            body_part=extracted.body_part if extracted else None,
            age=_parse_age_from_answers(extracted or ExtractedSymptoms(), answers),
            existing_conditions=extracted.existing_conditions if extracted else [],
            follow_up_qa=answers,
            urgency="urgent_care_now",
            urgency_label=URGENCY_LABELS["urgent_care_now"],
            possible_explanations=[],
            general_guidance=what_to_do,
            seek_urgent_care_if=seek_urgent,
            disclaimer=MANDATORY_DISCLAIMER,
        )
        return TriageResult(
            session_id=session_id,
            is_emergency=True,
            urgency="urgent_care_now",
            urgency_label=URGENCY_LABELS["urgent_care_now"],
            confidence=0.98,
            possible_explanations=[],
            what_to_do_next=what_to_do,
            seek_urgent_care_if=seek_urgent,
            missing_info=[],
            key_factors=key_factors,
            red_flag_result=red_flag,
            extracted_symptoms=extracted,
            doctor_summary=summary,
            emergency_number=emergency_number,
            disclaimer=MANDATORY_DISCLAIMER,
        )

    def _synthesize_guidance(
        self,
        extracted: ExtractedSymptoms,
        answers: dict[str, str],
        urgency: UrgencyLevel,
    ) -> ReasoningLLMOutput:
        payload = json.dumps(
            {
                "symptoms": extracted.symptoms,
                "duration": extracted.duration or answers.get("duration"),
                "severity": extracted.severity,
                "body_part": extracted.body_part,
                "age": _parse_age_from_answers(extracted, answers),
                "existing_conditions": extracted.existing_conditions,
                "answers": answers,
                "computed_urgency": urgency,
            }
        )
        try:
            raw_json = self.llm_client.generate_json(
                system_prompt=REASONING_SYSTEM_PROMPT,
                user_prompt=payload,
            )
            return ReasoningLLMOutput.model_validate(raw_json)
        except (LLMProviderError, ValidationError):
            fallback_json = self.fallback_client.generate_json(
                system_prompt=REASONING_SYSTEM_PROMPT,
                user_prompt=payload,
            )
            return ReasoningLLMOutput.model_validate(fallback_json)

    def evaluate(
        self,
        session_id: str,
        extracted: ExtractedSymptoms,
        answers: dict[str, str],
        emergency_number: str,
    ) -> TriageResult:
        """Assess urgency, symptom-specific explanations, general guidance, and missing info."""
        effective_age = _parse_age_from_answers(extracted, answers)
        duration = extracted.duration or answers.get("duration") or "Not specified"
        temp_ans = answers.get("temperature", "").lower()
        breathing_ans = answers.get("breathing", "").lower()
        pregnancy_ans = answers.get("pregnancy", "").lower()
        cond_ans = answers.get("existing_conditions", "")

        conditions = list(extracted.existing_conditions)
        if cond_ans and cond_ans.lower() != "none" and cond_ans not in conditions:
            conditions.append(cond_ans)

        urgency: UrgencyLevel = "self_care"
        key_factors: list[str] = []
        confidence = 0.80

        if extracted.severity == "severe":
            urgency = "see_doctor_soon"
            key_factors.append("Reported symptom severity is severe")
        elif extracted.severity == "moderate":
            urgency = "see_doctor_soon"
            key_factors.append("Reported symptom severity is moderate")

        if any(tag in temp_ans for tag in ("very high", "103", "39.5", "moderate-high", "101")):
            urgency = "see_doctor_soon"
            key_factors.append("Elevated fever reported")

        if "mild shortness" in breathing_ans or "mild fatigue/breathlessness" in breathing_ans:
            urgency = "see_doctor_soon"
            key_factors.append("Mild shortness of breath with activity")

        if any(tag in duration.lower() for tag in ("4 to 7", "more than 1 week", "week", "weeks")) or re.search(
            r"\b(?:[4-9]|\d{2,})\s*days?\b", duration.lower()
        ):
            urgency = "see_doctor_soon"
            key_factors.append(f"Persistent symptom duration ({duration})")

        if conditions:
            if urgency == "self_care":
                urgency = "see_doctor_soon"
            key_factors.append(f"Existing medical conditions noted ({', '.join(conditions)})")

        if effective_age is not None and (effective_age <= 2 or effective_age >= 65):
            if urgency == "self_care":
                urgency = "see_doctor_soon"
            key_factors.append(f"Higher-risk age group ({effective_age} years)")

        if pregnancy_ans == "yes":
            if urgency == "self_care":
                urgency = "see_doctor_soon"
            key_factors.append("Pregnancy reported — clinician review advised")

        if any("painful urination" in s.lower() for s in extracted.symptoms):
            urgency = "see_doctor_soon"
            key_factors.append("Urinary symptoms typically need clinician testing")

        # Domain-specific follow-up escalation checks
        joined_answers = " ".join(str(v) for v in answers.values()).lower()
        escalation_triggers = [
            ("cannot keep fluids down", "Unable to keep fluids down — dehydration risk"),
            ("unable to move / bear weight", "Unable to move or bear weight on affected limb"),
            ("persistent numbness", "Persistent numbness or nerve tingling reported"),
            ("shooting pain, numbness", "Radiating nerve pain or numbness reported"),
            ("fever, chills, or back/side pain", "Urinary symptoms with fever or flank pain"),
            ("sharp waves of flank-to-groin", "Flank-to-groin pain suggesting possible kidney stone"),
            ("visible blood", "Visible blood reported during follow-up"),
            ("yellow eyes", "Yellowing of eyes or dark urine requires prompt clinical evaluation"),
            ("noticeable swelling, pus, or vision change", "Swelling, discharge, or vision changes reported"),
            ("severe eye pain, blurry vision", "Eye pain or vision change requires prompt exam"),
            ("sticky or crusty discharge", "Eye discharge warrants clinical evaluation"),
            ("painful clustered blisters along one side", "One-sided blistering rash warrants timely clinician exam"),
            ("sudden hot, swollen painful joint", "Acute hot swollen joint requires clinician evaluation"),
            ("throbbing on one side", "Migraine-like throbbing headache reported"),
            ("spinning dizziness", "Positional vertigo reported"),
            ("getting noticeably worse rapidly", "Rapidly worsening symptom trajectory"),
            ("thick phlegm with chest rattling", "Productive cough with chest rattling or fever"),
            ("lower right abdomen", "Lower right abdominal pain warrants prompt clinical exam"),
            ("upper right abdomen", "Upper right abdominal pain warrants clinical evaluation"),
            ("severe sudden pain, dizziness, or very heavy bleeding", "Severe pelvic pain or heavy bleeding"),
        ]
        for marker, factor_label in escalation_triggers:
            if marker in joined_answers:
                urgency = "see_doctor_soon"
                key_factors.append(factor_label)

        kb_recommendation = self.clinical_engine.score_conditions(
            symptoms=extracted.symptoms,
            answers=answers,
            body_part=extracted.body_part,
        )
        if kb_recommendation.get("recommended_urgency") == "see_doctor_soon" and urgency == "self_care":
            urgency = "see_doctor_soon"
            top_name = kb_recommendation["possible_explanations"][0]["name"]
            key_factors.append(f"Clinical pattern ({top_name}) warrants prompt doctor evaluation")

        if not key_factors:
            symptom_preview = ", ".join(extracted.symptoms[:3]) or "mild symptoms"
            key_factors.append(f"Mild, short-duration {symptom_preview} with no warning signs")

        missing_info: list[str] = []
        if effective_age is None:
            missing_info.append("Exact age")
        if duration == "Not specified":
            missing_info.append("Exact symptom duration")
        if not extracted.body_part:
            missing_info.append("Specific body location")
        if "temperature" in answers and "not measured" in temp_ans:
            missing_info.append("Measured body temperature")

        if missing_info:
            confidence = max(0.5, round(confidence - 0.06 * len(missing_info), 2))

        synthesized = self._synthesize_guidance(extracted, answers, urgency)
        what_to_do = list(synthesized.what_to_do_next)
        if urgency == "see_doctor_soon" and not any("doctor" in s.lower() or "clinic" in s.lower() or "dental" in s.lower() or "clinician" in s.lower() for s in what_to_do):
            what_to_do.insert(0, "Schedule a prompt visit with a doctor or local clinic within 24-48 hours.")

        while_waiting = list(synthesized.while_waiting_guidance) or self.clinical_engine.build_while_waiting_tips(
            symptoms=extracted.symptoms,
            answers=answers,
            body_part=extracted.body_part,
        )

        seek_urgent_care_if = [
            f"Call {emergency_number} or seek urgent care if you develop chest pain or pressure.",
            "Difficulty breathing, blue lips, fainting, or sudden confusion develops.",
            "Fever rises above 103°F (39.5°C) or you cannot keep fluids down for 24 hours.",
            "Symptoms worsen rapidly instead of gradually improving.",
        ]

        summary = DoctorVisitSummary(
            session_id=session_id,
            generated_at=datetime.now(timezone.utc),
            chief_symptoms=extracted.symptoms,
            duration=duration,
            severity=extracted.severity,
            body_part=extracted.body_part,
            age=effective_age,
            existing_conditions=conditions,
            follow_up_qa=answers,
            urgency=urgency,
            urgency_label=URGENCY_LABELS[urgency],
            possible_explanations=synthesized.possible_explanations,
            general_guidance=what_to_do,
            while_waiting_guidance=while_waiting,
            seek_urgent_care_if=seek_urgent_care_if,
            disclaimer=MANDATORY_DISCLAIMER,
        )

        return TriageResult(
            session_id=session_id,
            is_emergency=False,
            urgency=urgency,
            urgency_label=URGENCY_LABELS[urgency],
            confidence=confidence,
            possible_explanations=synthesized.possible_explanations,
            what_to_do_next=what_to_do,
            while_waiting_guidance=while_waiting,
            seek_urgent_care_if=seek_urgent_care_if,
            missing_info=missing_info,
            key_factors=key_factors,
            red_flag_result=RedFlagResult(
                is_emergency=False,
                matched_rules=[],
                message="No immediate emergency red flags matched.",
            ),
            extracted_symptoms=extracted,
            doctor_summary=summary,
            emergency_number=emergency_number,
            disclaimer=MANDATORY_DISCLAIMER,
        )
