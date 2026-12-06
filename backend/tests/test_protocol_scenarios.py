"""Scenario verification across all 20 complaint scenarios in evals/failing_cases.json."""

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))


def test_all_20_complaint_scenarios_ask_required_questions_without_irrelevance() -> None:
    from evals.run_failing_cases import run_failing_cases_eval

    report = run_failing_cases_eval()
    assert report["total"] == 20
    assert report["required_questions_pass"] == 20
    assert report["zero_irrelevant_pass"] == 20
    assert report["urgency_pass"] == 20
    assert report["emergency_recall"] == 1.0
    assert report["cause_pass"] >= 19
