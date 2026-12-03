"""Automated evaluation suite test verifying 100% emergency recall and eval API."""

import sys
from pathlib import Path

from fastapi.testclient import TestClient

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))


def test_evaluation_achieves_100_percent_emergency_recall(tmp_path: Path) -> None:
    from evals.run_eval import run_evaluation

    report = run_evaluation(output_path=tmp_path / "eval_report.json")
    assert report["total_cases"] >= 50
    assert report["emergency_recall"] == 1.0
    assert report["under_triaged_emergencies"] == 0
    assert report["safety_guard_clean"] is True
    assert report["overall_accuracy"] >= 0.85


def test_evals_api_endpoint(client: TestClient) -> None:
    res = client.get("/api/evals/latest")
    assert res.status_code == 200
    body = res.json()
    assert body["total_cases"] >= 50
    assert body["emergency_recall"] == 1.0
    assert "confusion_matrix" in body
