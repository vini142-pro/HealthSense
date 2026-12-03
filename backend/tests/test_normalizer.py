"""Tests for Hinglish and Devanagari Hindi symptom normalization."""

from app.services.normalizer import normalize_with_mappings
from app.services.red_flag_engine import RedFlagEngine


def test_normalizes_romanized_hinglish_and_devanagari_hindi() -> None:
    roman = normalize_with_mappings("Kal se pet dard aur tez bukhaar aur ulti ho rahi hai")
    assert "stomach pain" in roman.normalized_text
    assert "high fever" in roman.normalized_text
    assert "vomiting" in roman.normalized_text
    assert len(roman.applied_mappings) >= 3

    hindi = normalize_with_mappings("मुझे कल से बुखार और सिर दर्द है")
    assert "fever" in hindi.normalized_text
    assert "headache" in hindi.normalized_text


def test_hindi_emergency_phrase_triggers_red_flag_engine() -> None:
    engine = RedFlagEngine()
    res = engine.check("मरीज को सीने में दर्द और सांस लेने में दिक्कत है", emergency_number="112")
    assert res.is_emergency is True
    rule_ids = {m.rule_id for m in res.matched_rules}
    assert "RF_CHEST_PAIN" in rule_ids
    assert "RF_SEVERE_BREATHING" in rule_ids
