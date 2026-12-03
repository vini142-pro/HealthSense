"""Evaluation metrics router exposing benchmark accuracy, emergency recall, and confusion matrix."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from fastapi import APIRouter

ROOT_DIR = Path(__file__).resolve().parents[3]
LATEST_RESULTS_PATH = ROOT_DIR / "evals" / "latest_results.json"

router = APIRouter(prefix="/api/evals", tags=["evals"])


def _run_eval_script() -> dict[str, Any]:
    if str(ROOT_DIR) not in sys.path:
        sys.path.insert(0, str(ROOT_DIR))
    from evals.run_eval import run_evaluation

    return run_evaluation()


@router.get("/latest")
def get_latest_evals() -> dict[str, Any]:
    """Return latest evaluation metrics, computing them if not yet generated."""
    if LATEST_RESULTS_PATH.exists():
        return json.loads(LATEST_RESULTS_PATH.read_text(encoding="utf-8"))
    return _run_eval_script()


@router.post("/run")
def trigger_eval_run() -> dict[str, Any]:
    """Re-run the 50+ case triage evaluation suite and return fresh metrics."""
    return _run_eval_script()
