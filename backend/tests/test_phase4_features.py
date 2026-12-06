"""Tests for Phase 4 features: voice transcription, family profiles, and Privacy Mode."""

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.db.models import TriageSession
from app.services.whisper_service import FasterWhisperAdapter, OpenAIWhisperAdapter, get_whisper_adapter


def test_voice_transcribe_endpoint_and_validation(client: TestClient) -> None:
    res = client.post(
        "/api/voice/transcribe",
        files={"audio": ("sample.webm", b"fake-audio-bytes", "audio/webm")},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["backend"] == "mock"
    assert len(body["transcript"]) > 3

    empty_res = client.post(
        "/api/voice/transcribe",
        files={"audio": ("empty.webm", b"", "audio/webm")},
    )
    assert empty_res.status_code == 400

    bad_type = client.post(
        "/api/voice/transcribe",
        files={"audio": ("note.txt", b"hello", "text/plain")},
    )
    assert bad_type.status_code == 415


def test_whisper_adapter_selection(monkeypatch) -> None:
    from app.config import get_settings

    settings = get_settings()
    monkeypatch.setattr(settings, "whisper_backend", "faster_whisper")
    assert isinstance(get_whisper_adapter(), FasterWhisperAdapter)

    monkeypatch.setattr(settings, "whisper_backend", "openai_api")
    assert isinstance(get_whisper_adapter(), OpenAIWhisperAdapter)


def test_family_profiles_crud_and_triage_integration(client: TestClient) -> None:
    create_res = client.post(
        "/api/profiles",
        json={
            "label": "Dad",
            "relationship_type": "parent",
            "age": 68,
            "existing_conditions": ["diabetes"],
            "allergies": [],
        },
    )
    assert create_res.status_code == 201
    profile_id = create_res.json()["id"]

    list_res = client.get("/api/profiles")
    assert list_res.status_code == 200
    assert any(item["id"] == profile_id for item in list_res.json())

    triage_res = client.post(
        "/api/triage/start",
        json={"symptom_text": "Mild cough since yesterday", "profile_id": profile_id},
    )
    assert triage_res.status_code == 200
    extracted = triage_res.json()["extracted_symptoms"]
    assert extracted["age"] == 68
    assert "diabetes" in extracted["existing_conditions"]

    del_res = client.delete(f"/api/profiles/{profile_id}")
    assert del_res.status_code == 204


def test_privacy_mode_writes_zero_rows_and_exports_stateless_pdf(
    client: TestClient, test_db: sessionmaker[Session]
) -> None:
    headers = {"X-Privacy-Mode": "true"}

    start_res = client.post(
        "/api/triage/start",
        headers=headers,
        json={"symptom_text": "Mild headache and sore throat for 2 days"},
    )
    assert start_res.status_code == 200
    start_body = start_res.json()
    assert start_body["privacy_mode"] is True
    session_id = start_body["session_id"]
    assert session_id.startswith("priv-")

    answers = {
        q["id"]: q["options"][0]
        for q in start_body["follow_up_questions"]
        if q.get("options")
    }
    ans_res = client.post(
        "/api/triage/answer",
        headers=headers,
        json={
            "session_id": session_id,
            "answers": answers,
            "ephemeral_context": {
                "initial_text": "Mild headache and sore throat for 2 days",
                "extracted_symptoms": start_body["extracted_symptoms"],
                "emergency_number": "112 / 911",
            },
        },
    )
    assert ans_res.status_code == 200
    body = ans_res.json()
    while body["status"] == "needs_followup":
        for q in body["follow_up_questions"]:
            answers[q["id"]] = q["options"][0] if q.get("options") else "No"
        ans_res = client.post(
            "/api/triage/answer",
            headers=headers,
            json={
                "session_id": session_id,
                "answers": answers,
                "ephemeral_context": {
                    "initial_text": "Mild headache and sore throat for 2 days",
                    "extracted_symptoms": start_body["extracted_symptoms"],
                    "emergency_number": "112 / 911",
                },
            },
        )
        assert ans_res.status_code == 200
        body = ans_res.json()

    result = body["result"]
    assert result["session_id"] == session_id

    # Verify zero rows persisted in DB
    with test_db() as db:
        count = db.scalar(select(func.count()).select_from(TriageSession))
        assert count == 0

    # Verify stateless PDF export works in Privacy Mode
    pdf_res = client.post("/api/summary/pdf", json=result)
    assert pdf_res.status_code == 200
    assert pdf_res.content.startswith(b"%PDF-")
