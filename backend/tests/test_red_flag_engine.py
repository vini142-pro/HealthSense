"""Unit tests for the deterministic pre-LLM RedFlagEngine."""

import pytest

from app.services.red_flag_engine import RedFlagEngine


@pytest.fixture()
def engine() -> RedFlagEngine:
    return RedFlagEngine()


@pytest.mark.parametrize(
    ("text", "expected_rule"),
    [
        ("I have severe chest pain radiating to my left arm", "RF_CHEST_PAIN"),
        ("My father says seene mein dard since morning", "RF_CHEST_PAIN"),
        ("I cannot breathe properly and my lips look blue", "RF_SEVERE_BREATHING"),
        ("She fainted and is unresponsive", "RF_FAINTING"),
        ("Sudden confusion and not making sense", "RF_CONFUSION"),
        ("Noticeable face drooping and slurred speech", "RF_STROKE_SIGNS"),
        ("Heavy bleeding won't stop after a cut", "RF_SEVERE_BLEEDING"),
        ("I feel suicidal and want to hurt myself", "RF_SUICIDAL_THOUGHTS"),
        ("My 3-month-old baby has high fever 103", "RF_INFANT_HIGH_FEVER"),
        ("Throat swelling after eating peanuts", "RF_ANAPHYLAXIS"),
    ],
)
def test_red_flag_triggers(engine: RedFlagEngine, text: str, expected_rule: str) -> None:
    result = engine.check(text, emergency_number="112")
    assert result.is_emergency is True
    rule_ids = [match.rule_id for match in result.matched_rules]
    assert expected_rule in rule_ids
    assert "112" in result.message


@pytest.mark.parametrize(
    "text",
    [
        "Mild headache and runny nose, no chest pain",
        "Halka bukhaar aur zukaam hai, no difficulty breathing",
        "Sore throat for 2 days without fever",
        "Pet dard and mild nausea since morning",
    ],
)
def test_non_emergency_and_negations_do_not_trigger(engine: RedFlagEngine, text: str) -> None:
    result = engine.check(text)
    assert result.is_emergency is False
    assert result.matched_rules == []


def test_followup_answers_trigger_emergency(engine: RedFlagEngine) -> None:
    result = engine.check(
        raw_text="Cough for 2 days",
        answers={"breathing": "Yes - severe trouble breathing or chest discomfort"},
    )
    assert result.is_emergency is True
    assert any(m.rule_id == "RF_SEVERE_BREATHING" for m in result.matched_rules)
