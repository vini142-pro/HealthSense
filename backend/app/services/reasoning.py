"""Reasoning and doctor-visit summary builder combining Protocol Bank + RAG + safe LLM explanation."""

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
    RedFlagMatch,
    RedFlagResult,
    TriageResult,
    UrgencyLevel,
)
from app.services.clinical_engine import ClinicalKnowledgeEngine
from app.services.llm_client import BaseLLMClient, LLMProviderError, MockLLMClient, get_llm_client
from app.services.protocol_engine import HypothesisProtocolEngine

URGENCY_LABELS: dict[UrgencyLevel, str] = {
    "self_care": "Self-care",
    "see_doctor_soon": "See a doctor soon",
    "urgent_care_now": "Urgent care now",
}

REASONING_SYSTEM_PROMPT = """You are a clinical triage reasoning assistant.
Given protocol-scored candidate causes, symptoms, and follow-up answers, refine the plain-language rationale
and general next steps while strictly preserving the supplied cause names, likelihoods, and urgency level.
Return STRICT JSON ONLY matching:
{
  "possible_explanations": [
    {
      "name": "Possible non-diagnostic explanation",
      "likelihood": "likely | possible | less likely",
      "rationale": "Plain-language rationale connecting symptoms and answers",
      "influencing_answers": ["Short summary of answers supporting/lowering this cause"]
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
- NEVER downgrade urgency."""


class ReasoningLLMOutput(BaseModel):
    """Strict schema for LLM-synthesized possible explanations and general next steps."""

    possible_explanations: list[PossibleExplanation] = Field(..., min_length=1, max_length=4)
    what_to_do_next: list[str] = Field(..., min_length=1, max_length=6)
    while_waiting_guidance: list[str] = Field(default_factory=list, max_length=5)


def _parse_age_from_answers(extracted: ExtractedSymptoms, answers: dict[str, str]) -> int | None:
    if extracted.age is not None:
        return extracted.age
    for key in ("age", "ped_age_months"):
        raw = str(answers.get(key, "")).strip()
        if raw.isdigit():
            val = int(raw)
            return max(0, val // 12) if key == "ped_age_months" else val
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
    """Computes urgency, hypothesis-scored explanations, answer attribution, and doctor summary."""

    def __init__(
        self,
        llm_client: BaseLLMClient | None = None,
        protocol_engine: HypothesisProtocolEngine | None = None,
    ) -> None:
        self.llm_client = llm_client or get_llm_client()
        self.fallback_client = MockLLMClient()
        self.clinical_engine = ClinicalKnowledgeEngine()
        self.protocol_engine = protocol_engine or HypothesisProtocolEngine()

    def build_emergency_result(
        self,
        session_id: str,
        red_flag: RedFlagResult,
        extracted: ExtractedSymptoms | None,
        answers: dict[str, str],
        emergency_number: str,
        emergency_explanations: list[PossibleExplanation] | None = None,
    ) -> TriageResult:
        """Build immediate red-alert triage result when a rule-based or protocol red flag matches."""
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
            possible_explanations=emergency_explanations or [],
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
            possible_explanations=emergency_explanations or [],
            what_to_do_next=what_to_do,
            seek_urgent_care_if=seek_urgent,
            missing_info=[],
            what_i_still_dont_know=[],
            matched_protocols=extracted.matched_protocols if extracted else [],
            key_factors=key_factors,
            red_flag_result=red_flag,
            extracted_symptoms=extracted,
            doctor_summary=summary,
            emergency_number=emergency_number,
            disclaimer=MANDATORY_DISCLAIMER,
        )

    def _synthesize_fallback_guidance(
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
        raw_text: str = "",
    ) -> TriageResult:
        """Combine protocol scores + urgency rules + safe explanation synthesis."""
        effective_age = _parse_age_from_answers(extracted, answers)
        duration = extracted.duration or answers.get("duration") or answers.get("fever_duration") or "Not specified"
        cond_ans = answers.get("existing_conditions", "")

        conditions = list(extracted.existing_conditions)
        if cond_ans and cond_ans.lower() != "none" and cond_ans not in conditions:
            conditions.append(cond_ans)

        protocols = self.protocol_engine.match_protocols(
            raw_text=raw_text,
            normalized_text=raw_text,
            extracted=extracted,
        )
        extracted.matched_protocols = [p.complaint for p in protocols]

        urgency: UrgencyLevel = "self_care"
        urgency_rank = {"self_care": 0, "see_doctor_soon": 1, "urgent_care_now": 2}
        key_factors: list[str] = []
        confidence = 0.82

        # 1. Deterministic Protocol Urgency Rules (cannot be overridden by LLM)
        what_i_still_dont_know: list[str] = []
        if protocols:
            proto_urgency, proto_reasons, red_flag_override, still_unknown = (
                self.protocol_engine.evaluate_urgency_and_unknowns(
                    protocols=protocols,
                    raw_text=raw_text,
                    answers=answers,
                )
            )
            what_i_still_dont_know = still_unknown
            if urgency_rank[proto_urgency] > urgency_rank[urgency]:
                urgency = proto_urgency
            for reason in proto_reasons:
                if reason not in key_factors:
                    key_factors.append(reason)

            if red_flag_override or urgency == "urgent_care_now":
                hyps = self.protocol_engine.score_hypotheses(
                    protocols=protocols,
                    raw_text=raw_text,
                    normalized_text=raw_text,
                    extracted=extracted,
                    answers=answers,
                )
                em_explanations = self.protocol_engine.hypotheses_to_explanations(hyps[:2])
                rf_result = RedFlagResult(
                    is_emergency=True,
                    matched_rules=[
                        RedFlagMatch(
                            rule_id=f"PROTOCOL_{protocols[0].complaint.upper()}",
                            category=protocols[0].complaint,
                            description=proto_reasons[0] if proto_reasons else "Protocol emergency red flag triggered",
                            action=f"Call {emergency_number} or seek emergency care immediately.",
                        )
                    ],
                    message=f"Potential medical emergency detected. Call {emergency_number} immediately.",
                )
                return self.build_emergency_result(
                    session_id=session_id,
                    red_flag=rf_result,
                    extracted=extracted,
                    answers=answers,
                    emergency_number=emergency_number,
                    emergency_explanations=em_explanations,
                )

        # 2. General safety escalation checks (severity, elderly/infant, chronic conditions, persistent duration)
        if extracted.severity == "severe" and urgency == "self_care":
            urgency = "see_doctor_soon"
            key_factors.append("Reported symptom severity is severe")
        elif extracted.severity == "moderate" and urgency == "self_care":
            urgency = "see_doctor_soon"
            key_factors.append("Reported symptom severity is moderate")

        if (
            any(tag in duration.lower() for tag in ("4 to 7", "more than 1 week", "week", "weeks"))
            or re.search(r"\b(?:[4-9]|\d{2,})\s*days?\b", duration.lower())
        ) and urgency == "self_care":
            urgency = "see_doctor_soon"
            key_factors.append(f"Persistent symptom duration ({duration})")

        if conditions and urgency == "self_care":
            urgency = "see_doctor_soon"
            key_factors.append(f"Existing medical conditions noted ({', '.join(conditions)})")

        if effective_age is not None and (effective_age <= 2 or effective_age >= 65) and urgency == "self_care":
            urgency = "see_doctor_soon"
            key_factors.append(f"Higher-risk age group ({effective_age} years)")

        if str(answers.get("pregnancy", "")).lower() == "yes" and urgency == "self_care":
            urgency = "see_doctor_soon"
            key_factors.append("Pregnancy reported — clinician review advised")

        # 3. Hypothesis Scoring (Protocol Bank primary; fallback to ClinicalKnowledgeEngine/LLM if unmatched)
        if protocols:
            hypotheses = self.protocol_engine.score_hypotheses(
                protocols=protocols,
                raw_text=raw_text,
                normalized_text=raw_text,
                extracted=extracted,
                answers=answers,
            )
            possible_explanations = self.protocol_engine.hypotheses_to_explanations(hypotheses)
            what_to_do: list[str] = []
            while_waiting: list[str] = []
            for idx, hyp in enumerate(hypotheses[:2]):
                for step in hyp.next_steps:
                    if step not in what_to_do:
                        what_to_do.append(step)
                if idx == 0 or (len(possible_explanations) > idx and possible_explanations[idx].likelihood in ("likely", "possible")):
                    for tip in hyp.while_waiting_tips:
                        if tip not in while_waiting:
                            while_waiting.append(tip)

            if not what_to_do:
                what_to_do = [
                    "Rest, stay hydrated, and monitor your symptoms closely.",
                    "Consult a qualified healthcare professional if symptoms persist or worsen.",
                ]
            if not while_waiting:
                while_waiting = self.clinical_engine.build_while_waiting_tips(
                    symptoms=extracted.symptoms,
                    answers=answers,
                    body_part=extracted.body_part,
                )
            else:
                pharm_tip = (
                    "Avoid self-medicating with leftover prescriptions or unverified doses. If your consultation is delayed, ask a licensed local pharmacist or nurse triage line which safe over-the-counter comfort options suit your age, allergies, and medical conditions."
                )
                if pharm_tip not in while_waiting:
                    while_waiting.append(pharm_tip)
        else:
            synthesized = self._synthesize_fallback_guidance(extracted, answers, urgency)
            possible_explanations = synthesized.possible_explanations
            what_to_do = list(synthesized.what_to_do_next)
            while_waiting = list(synthesized.while_waiting_guidance) or self.clinical_engine.build_while_waiting_tips(
                symptoms=extracted.symptoms,
                answers=answers,
                body_part=extracted.body_part,
            )
            if not what_i_still_dont_know:
                what_i_still_dont_know = ["Matched protocol guidance is unavailable for this uncommon symptom"]

        if urgency == "see_doctor_soon" and not any(
            w in " ".join(what_to_do).lower() for w in ("doctor", "clinic", "dental", "clinician", "pediatrician", "urgent care")
        ):
            what_to_do.insert(0, "Schedule a prompt visit with a doctor or local clinic within 24-48 hours.")

        if not key_factors:
            symptom_preview = ", ".join(extracted.symptoms[:3]) or "mild symptoms"
            key_factors.append(f"Mild, short-duration {symptom_preview} with no warning signs")

        missing_info: list[str] = []
        if effective_age is None and "age_group" not in answers and "ped_age_months" not in answers:
            missing_info.append("Exact age")
        if duration == "Not specified":
            missing_info.append("Exact symptom duration")
        if not extracted.body_part:
            missing_info.append("Specific body location")

        for item in what_i_still_dont_know:
            if item not in missing_info:
                missing_info.append(item)

        if missing_info:
            confidence = max(0.45, round(confidence - 0.05 * len(missing_info), 2))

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
            possible_explanations=possible_explanations,
            general_guidance=what_to_do[:5],
            while_waiting_guidance=while_waiting[:5],
            seek_urgent_care_if=seek_urgent_care_if,
            disclaimer=MANDATORY_DISCLAIMER,
        )

        return TriageResult(
            session_id=session_id,
            is_emergency=False,
            urgency=urgency,
            urgency_label=URGENCY_LABELS[urgency],
            confidence=confidence,
            possible_explanations=possible_explanations,
            what_to_do_next=what_to_do[:5],
            while_waiting_guidance=while_waiting[:5],
            seek_urgent_care_if=seek_urgent_care_if,
            missing_info=missing_info[:5],
            what_i_still_dont_know=what_i_still_dont_know[:5],
            matched_protocols=[p.display_name for p in protocols],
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
