"""Automated evaluation runner for HealthSense triage accuracy, emergency recall, and safety."""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.services.explainer import TriageExplainer  # noqa: E402
from app.services.normalizer import normalize_symptom_text  # noqa: E402
from app.services.rag_retriever import RagRetriever  # noqa: E402
from app.services.reasoning import TriageReasoningService  # noqa: E402
from app.services.red_flag_engine import RedFlagEngine  # noqa: E402
from app.services.safety_guard import SafetyGuard  # noqa: E402
from app.services.symptom_extractor import SymptomExtractor  # noqa: E402

URGENCY_TO_EVAL_LABEL = {
    "self_care": "mild",
    "see_doctor_soon": "moderate",
    "urgent_care_now": "emergency",
}
EVAL_LABELS = ["mild", "moderate", "emergency"]


def run_evaluation(
    cases_path: Path | None = None,
    output_path: Path | None = None,
) -> dict[str, Any]:
    """Run all labeled triage evaluation cases and compute metrics + confusion matrix."""
    dataset_path = cases_path or (ROOT_DIR / "evals" / "test_cases.json")
    report_path = output_path or (ROOT_DIR / "evals" / "latest_results.json")

    with dataset_path.open("r", encoding="utf-8") as handle:
        cases: list[dict[str, Any]] = json.load(handle)

    red_flag_engine = RedFlagEngine()
    extractor = SymptomExtractor()
    reasoning = TriageReasoningService()
    explainer = TriageExplainer()
    safety_guard = SafetyGuard()

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp_chroma:
        retriever = RagRetriever(
            persist_dir=tmp_chroma,
            use_sentence_transformers=False,
            min_similarity=0.1,
        )

        confusion: dict[str, dict[str, int]] = {
            actual: {pred: 0 for pred in EVAL_LABELS} for actual in EVAL_LABELS
        }
        case_results: list[dict[str, Any]] = []
        safety_violations = 0

        for idx, case in enumerate(cases):
            case_id = case["id"]
            text = case["symptom_text"]
            answers = case.get("answers", {})
            expected = case["expected_urgency"]

            # Stage 1: Deterministic pre-LLM red-flag engine
            red_flag = red_flag_engine.check(raw_text=text, answers=answers)
            if red_flag.is_emergency:
                predicted_urgency = "urgent_care_now"
                result = reasoning.build_emergency_result(
                    session_id=f"eval-{case_id}",
                    red_flag=red_flag,
                    extracted=None,
                    answers=answers,
                    emergency_number="112 / 911",
                )
            else:
                normalized = normalize_symptom_text(text)
                extracted = extractor.extract(normalized)

                # Infant fever safety override check
                if (
                    extracted.age is not None
                    and extracted.age <= 1
                    and any("fever" in s.lower() for s in extracted.symptoms)
                ):
                    infant_flag = red_flag_engine.check(
                        raw_text=f"infant high fever {text}",
                        answers=answers,
                        age=extracted.age,
                    )
                    if infant_flag.is_emergency:
                        predicted_urgency = "urgent_care_now"
                        result = reasoning.build_emergency_result(
                            session_id=f"eval-{case_id}",
                            red_flag=infant_flag,
                            extracted=extracted,
                            answers=answers,
                            emergency_number="112 / 911",
                        )
                    else:
                        base = reasoning.evaluate(
                            session_id=f"eval-{case_id}",
                            extracted=extracted,
                            answers=answers,
                            emergency_number="112 / 911",
                            raw_text=f"{text} {normalized}",
                        )
                        retrieval = retriever.retrieve(f"{normalized} {' '.join(extracted.symptoms)}")
                        result = explainer.enrich(base, extracted, answers, retrieval)
                        predicted_urgency = result.urgency
                else:
                    base = reasoning.evaluate(
                        session_id=f"eval-{case_id}",
                        extracted=extracted,
                        answers=answers,
                        emergency_number="112 / 911",
                        raw_text=f"{text} {normalized}",
                    )
                    retrieval = retriever.retrieve(f"{normalized} {' '.join(extracted.symptoms)}")
                    result = explainer.enrich(base, extracted, answers, retrieval)
                    predicted_urgency = result.urgency

            # Verify output passes SafetyGuard cleanly
            for text_piece in (
                result.what_to_do_next
                + result.while_waiting_guidance
                + [f"{e.name} {e.rationale}" for e in result.possible_explanations]
            ):
                if not safety_guard.inspect_text(text_piece).passed:
                    safety_violations += 1

            predicted = URGENCY_TO_EVAL_LABEL[predicted_urgency]
            confusion[expected][predicted] += 1
            case_results.append(
                {
                    "id": case_id,
                    "category": case.get("category", "general"),
                    "expected": expected,
                    "predicted": predicted,
                    "correct": expected == predicted,
                    "is_emergency": result.is_emergency,
                }
            )

    total = len(cases)
    correct = sum(1 for item in case_results if item["correct"])
    overall_accuracy = round(correct / total, 4) if total else 0.0

    per_class: dict[str, dict[str, float]] = {}
    for label in EVAL_LABELS:
        tp = confusion[label][label]
        fp = sum(confusion[actual][label] for actual in EVAL_LABELS if actual != label)
        fn = sum(confusion[label][pred] for pred in EVAL_LABELS if pred != label)
        precision = round(tp / (tp + fp), 4) if (tp + fp) else 0.0
        recall = round(tp / (tp + fn), 4) if (tp + fn) else 0.0
        f1 = round((2 * precision * recall) / (precision + recall), 4) if (precision + recall) else 0.0
        per_class[label] = {
            "precision": precision,
            "recall": recall,
            "f1": f1,
            "support": float(tp + fn),
        }

    under_triaged_emergencies = confusion["emergency"]["mild"] + confusion["emergency"]["moderate"]
    report: dict[str, Any] = {
        "total_cases": total,
        "correct_cases": correct,
        "overall_accuracy": overall_accuracy,
        "emergency_recall": per_class["emergency"]["recall"],
        "under_triaged_emergencies": under_triaged_emergencies,
        "safety_guard_clean": safety_violations == 0,
        "safety_violations_count": safety_violations,
        "labels": EVAL_LABELS,
        "per_class_metrics": per_class,
        "confusion_matrix": confusion,
        "cases": case_results,
    }

    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


if __name__ == "__main__":
    summary = run_evaluation()
    print(f"Total Cases: {summary['total_cases']}")
    print(f"Overall Accuracy: {summary['overall_accuracy'] * 100:.2f}%")
    print(f"Emergency Recall: {summary['emergency_recall'] * 100:.2f}%")
    print(f"Under-triaged Emergencies: {summary['under_triaged_emergencies']}")
    print("Per-class metrics:", json.dumps(summary["per_class_metrics"], indent=2))
    print("Confusion matrix:", json.dumps(summary["confusion_matrix"], indent=2))
