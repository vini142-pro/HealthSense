"""Tests for symptom timeline daily check-ins and worsening/improving trend detection."""

from fastapi.testclient import TestClient


def test_timeline_checkins_and_worsening_trend(client: TestClient) -> None:
    start_res = client.post(
        "/api/triage/start",
        json={"symptom_text": "Mild cough and headache for 1 day", "body_part": "head"},
    )
    assert start_res.status_code == 200
    body = start_res.json()
    session_id = body["session_id"]
    assert body["extracted_symptoms"]["body_part"] == "head"

    # Initial timeline is empty
    empty_tl = client.get(f"/api/timeline/{session_id}/checkins")
    assert empty_tl.status_code == 200
    assert empty_tl.json()["trend"] == "insufficient_data"

    # Day 1 mild
    day1 = client.post(
        f"/api/timeline/{session_id}/checkins",
        json={"day_label": "Day 1", "severity_score": 3, "temperature_f": 99.1, "status_note": "same"},
    )
    assert day1.status_code == 201
    assert len(day1.json()["checkins"]) == 1

    # Day 2 worsening significantly
    day2 = client.post(
        f"/api/timeline/{session_id}/checkins",
        json={
            "day_label": "Day 2",
            "severity_score": 7,
            "temperature_f": 102.0,
            "status_note": "worsening",
        },
    )
    assert day2.status_code == 201
    tl_body = day2.json()
    assert tl_body["trend"] == "worsening"
    assert tl_body["trend_alert"] is not None


def test_timeline_unknown_session_returns_404(client: TestClient) -> None:
    res = client.get("/api/timeline/missing-session-id/checkins")
    assert res.status_code == 404
