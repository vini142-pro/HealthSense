"""Unit tests for YAML complaint protocol schema validation and unmatched logging."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from app.models.schemas import ExtractedSymptoms
from app.protocols.loader import load_all_protocols, load_protocol_file
from app.services.followup_agent import FollowUpAgent


def test_all_protocol_yaml_files_load_and_validate() -> None:
    protocols = load_all_protocols()
    assert len(protocols) >= 12
    expected = {
        "fever",
        "abdominal_pain",
        "chest_pain",
        "headache",
        "cough_respiratory",
        "diarrhea_vomiting",
        "urinary_burning",
        "skin_rash",
        "joint_pain",
        "dizziness",
        "back_pain",
        "child_fever",
        "pregnancy_symptoms",
        "eye_ear_ent",
    }
    assert expected.issubset(set(protocols.keys()))


def test_malformed_protocol_raises_validation_error(tmp_path: Path) -> None:
    bad_duplicate_ids = tmp_path / "bad_dup.yaml"
    bad_duplicate_ids.write_text(
        """
complaint: bad_case
display_name: Bad Case
aliases: [bad, broken]
required_questions:
  - id: q_one
    text:
      en: "Question one?"
      hi: "सवाल एक?"
      hinglish: "Sawal ek?"
    answer_type: choice
    options: ["A", "B"]
  - id: q_one
    text:
      en: "Duplicate question?"
      hi: "डुप्लीकेट?"
      hinglish: "Duplicate?"
    answer_type: yes_no
possible_causes:
  - name: "Sample Cause"
    rationale: "Sample rationale text for validation."
""",
        encoding="utf-8",
    )
    with pytest.raises(ValidationError):
        load_protocol_file(bad_duplicate_ids)

    bad_missing_options = tmp_path / "bad_opts.yaml"
    bad_missing_options.write_text(
        """
complaint: bad_opts
display_name: Bad Options
aliases: [opt, missing]
required_questions:
  - id: q_only_one
    text:
      en: "Only one option?"
      hi: "केवल एक?"
      hinglish: "Sirf ek?"
    answer_type: choice
    options: ["OnlyOne"]
possible_causes:
  - name: "Sample Cause"
    rationale: "Sample rationale text for validation."
""",
        encoding="utf-8",
    )
    with pytest.raises(ValidationError):
        load_protocol_file(bad_missing_options)


def test_unmatched_complaint_logs_event_without_raw_text() -> None:
    import io
    import logging

    from app.utils.logging import JsonFormatter

    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(JsonFormatter())
    followup_logger = logging.getLogger("healthsense.followup")
    followup_logger.addHandler(handler)
    try:
        agent = FollowUpAgent()
        extracted = ExtractedSymptoms(symptoms=["recurring hiccups"], duration="3 days")
        questions = agent.generate_questions(
            extracted,
            raw_text="Recurring hiccups for 3 days",
            session_id="sess-unmatched-1",
        )
    finally:
        followup_logger.removeHandler(handler)

    assert len(questions) >= 1
    assert extracted.matched_protocols == []
    log_output = stream.getvalue()
    assert '"event": "unmatched_complaint"' in log_output
    assert "Recurring hiccups" not in log_output
