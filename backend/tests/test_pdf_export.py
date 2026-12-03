"""Tests for doctor summary PDF export endpoint and Phase 2 Why/Citations API output."""

from pathlib import Path

from fastapi.testclient import TestClient

from app.routers import triage as triage_router
from app.services.rag_retriever import RagRetriever


def test_triage_result_includes_citations_why_panel_and_pdf_export(
    client: TestClient, tmp_path: Path, monkeypatch
) -> None:
    # Point RagRetriever to an isolated temp Chroma directory during API tests
    monkeypatch.setattr(
        triage_router,
        "RagRetriever",
        lambda: RagRetriever(
            persist_dir=tmp_path / "api_chroma",
            use_sentence_transformers=False,
            min_similarity=0.1,
        ),
    )

    start_res = client.post(
        "/api/triage/start",
        json={"symptom_text": "Sore throat, cough, and mild fever for 2 days"},
    )
    assert start_res.status_code == 200
    session_id = start_res.json()["session_id"]

    # Exporting PDF before completion should return 409
    early_pdf = client.post(f"/api/summary/{session_id}/pdf")
    assert early_pdf.status_code == 409

    ans_res = client.post(
        "/api/triage/answer",
        json={
            "session_id": session_id,
            "answers": {
                "age_group": "Teen / Adult (13-64 years)",
                "temperature": "Mild fever (99-100.9°F / 37.2-38.3°C)",
                "breathing": "No, breathing normally",
                "existing_conditions": "None",
                "pregnancy": "No / Not applicable",
            },
        },
    )
    assert ans_res.status_code == 200
    result = ans_res.json()["result"]
    assert result["why_this_result"] is not None
    assert len(result["citations"]) >= 1
    assert result["citations"][0]["url"].startswith("https://")

    pdf_res = client.post(f"/api/summary/{session_id}/pdf")
    assert pdf_res.status_code == 200
    assert pdf_res.headers["content-type"] == "application/pdf"
    assert pdf_res.content.startswith(b"%PDF-")
    assert len(pdf_res.content) > 500


def test_pdf_export_unknown_session_returns_404(client: TestClient) -> None:
    res = client.post("/api/summary/non-existent-session/pdf")
    assert res.status_code == 404
