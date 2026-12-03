"""Unit tests for SafetyGuard blocking dosages, medicines, and definitive diagnoses."""

from datetime import datetime, timezone

from app.models.schemas import (
    MANDATORY_DISCLAIMER,
    DoctorVisitSummary,
    PossibleExplanation,
    TriageResult,
    WhyThisResult,
)
from app.services.safety_guard import SafetyGuard


def test_safety_guard_detects_medicine_dosage_and_diagnosis() -> None:
    guard = SafetyGuard()

    med_report = guard.inspect_text("Take Paracetamol 500 mg twice daily for fever.")
    assert med_report.passed is False
    assert "medicine_name" in med_report.violations
    assert "dosage_instruction" in med_report.violations

    diag_report = guard.inspect_text("You have pneumonia and need antibiotics.")
    assert diag_report.passed is False
    assert "definitive_diagnosis" in diag_report.violations
    assert "medicine_name" in diag_report.violations


def test_safety_guard_allows_safe_general_guidance() -> None:
    guard = SafetyGuard()
    report = guard.inspect_text(
        "Rest, stay hydrated with water, and schedule a doctor visit if fever persists."
    )
    assert report.passed is True
    assert report.violations == []


def test_safety_guard_enforces_sanitization_on_triage_result() -> None:
    guard = SafetyGuard()
    unsafe_result = TriageResult(
        session_id="sess-guard-1",
        urgency="see_doctor_soon",
        urgency_label="See a doctor soon",
        confidence=0.8,
        possible_explanations=[
            PossibleExplanation(
                name="You have strep throat",
                likelihood="likely",
                rationale="Take amoxicillin 500 mg for 7 days.",
            )
        ],
        what_to_do_next=[
            "Take ibuprofen 400 mg every 6 hours.",
            "Rest and drink plenty of water.",
        ],
        while_waiting_guidance=[
            "Take paracetamol 500 mg twice daily until consultation.",
        ],
        seek_urgent_care_if=["Seek emergency care if breathing becomes difficult."],
        why_this_result=WhyThisResult(
            symptom_factors=["sore throat"],
            followup_factors=[],
            sources_used=["NHS: Common Cold"],
            evidence_strength="moderate",
            safety_guard_applied=False,
        ),
        doctor_summary=DoctorVisitSummary(
            session_id="sess-guard-1",
            generated_at=datetime.now(timezone.utc),
            chief_symptoms=["sore throat"],
            duration="2 days",
            severity="moderate",
            urgency="see_doctor_soon",
            urgency_label="See a doctor soon",
            disclaimer=MANDATORY_DISCLAIMER,
        ),
    )

    sanitized = guard.enforce(unsafe_result)
    assert sanitized.safety_guard_triggered is True
    assert sanitized.why_this_result is not None
    assert sanitized.why_this_result.safety_guard_applied is True

    combined_output = " ".join(
        sanitized.what_to_do_next
        + sanitized.while_waiting_guidance
        + [e.name + " " + e.rationale for e in sanitized.possible_explanations]
    ).lower()
    assert "amoxicillin" not in combined_output
    assert "ibuprofen" not in combined_output
    assert "paracetamol" not in combined_output
    assert "500 mg" not in combined_output
    assert "400 mg" not in combined_output
    assert "you have" not in combined_output
