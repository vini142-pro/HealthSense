"""API endpoint tests for MVP triage lifecycle."""

from fastapi.testclient import TestClient

from app.routers import triage as triage_router


def test_health_endpoint(client: TestClient) -> None:
    res = client.get("/api/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["database"] == "ok"


def test_emergency_bypasses_llm_extractor(client: TestClient, monkeypatch) -> None:
    def fail_if_called(*args, **kwargs):
        raise AssertionError("SymptomExtractor must NOT be called when a red flag matches!")

    monkeypatch.setattr(triage_router.SymptomExtractor, "extract", fail_if_called)

    res = client.post(
        "/api/triage/start",
        json={"symptom_text": "Sudden chest pain and difficulty breathing", "emergency_number": "911"},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "emergency"
    assert body["red_flag"]["is_emergency"] is True
    assert body["result"]["urgency"] == "urgent_care_now"
    assert "not a medical diagnosis" in body["disclaimer"].lower()
    assert "911" in body["red_flag"]["message"]


def test_full_non_emergency_triage_flow_and_feedback(client: TestClient) -> None:
    start_res = client.post(
        "/api/triage/start",
        json={"symptom_text": "Halka bukhaar and sore throat for 2 days"},
    )
    assert start_res.status_code == 200
    start_body = start_res.json()
    assert start_body["status"] == "needs_followup"
    session_id = start_body["session_id"]
    assert 3 <= len(start_body["follow_up_questions"]) <= 5

    # Before answering, result endpoint should return 409
    pending_res = client.get(f"/api/triage/{session_id}/result")
    assert pending_res.status_code == 409

    answers = {
        "age_group": "Teen / Adult (13-64 years)",
        "temperature": "Mild fever (99-100.9°F / 37.2-38.3°C)",
        "breathing": "No, breathing normally",
        "existing_conditions": "None",
        "pregnancy": "No / Not applicable",
    }
    ans_res = client.post(
        "/api/triage/answer",
        json={"session_id": session_id, "answers": answers},
    )
    assert ans_res.status_code == 200
    ans_body = ans_res.json()
    assert ans_body["status"] == "completed"
    result = ans_body["result"]
    assert result["urgency"] in ("self_care", "see_doctor_soon", "urgent_care_now")
    assert len(result["possible_explanations"]) >= 1
    assert all(
        item["likelihood"] in ("likely", "possible", "less likely")
        for item in result["possible_explanations"]
    )
    assert "not a medical diagnosis" in result["disclaimer"].lower()
    assert result["doctor_summary"]["session_id"] == session_id

    # Fetch persisted result
    get_res = client.get(f"/api/triage/{session_id}/result")
    assert get_res.status_code == 200
    assert get_res.json()["session_id"] == session_id

    # Submit feedback
    fb_res = client.post(
        "/api/feedback",
        json={"session_id": session_id, "rating": 5, "helpful": True, "comment": "Very clear"},
    )
    assert fb_res.status_code == 201
    assert fb_res.json()["status"] == "recorded"


def test_validation_rejects_too_short_input(client: TestClient) -> None:
    res = client.post("/api/triage/start", json={"symptom_text": "hi"})
    assert res.status_code == 422
