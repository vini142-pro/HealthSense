"""Evaluator for the 20 complaint scenarios in evals/failing_cases.json (Before vs After)."""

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
from app.services.followup_agent import FollowUpAgent  # noqa: E402
from app.services.normalizer import normalize_symptom_text  # noqa: E402
from app.services.rag_retriever import RagRetriever  # noqa: E402
from app.services.reasoning import TriageReasoningService  # noqa: E402
from app.services.red_flag_engine import RedFlagEngine  # noqa: E402
from app.services.symptom_extractor import SymptomExtractor  # noqa: E402

URGENCY_MAP = {
    "self_care": "mild",
    "see_doctor_soon": "moderate",
    "urgent_care_now": "emergency",
}


def run_failing_cases_eval(cases_path: Path | None = None) -> dict[str, Any]:
    """Run all 20 complaint scenarios and measure question targeting, causes, and urgency."""
    path = cases_path or (ROOT_DIR / "evals" / "failing_cases.json")
    cases: list[dict[str, Any]] = json.loads(path.read_text(encoding="utf-8"))

    red_flag_engine = RedFlagEngine()
    extractor = SymptomExtractor()
    followup_agent = FollowUpAgent()
    reasoning = TriageReasoningService()
    explainer = TriageExplainer()

    rows: list[dict[str, Any]] = []
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp_chroma:
        retriever = RagRetriever(
            persist_dir=tmp_chroma,
            use_sentence_transformers=False,
            min_similarity=0.1,
        )

        for case in cases:
            cid = case["id"]
            text = case["symptom_text"]
            answers = case.get("answers", {})
            expected_req = case.get("expected_required_question_ids", [])
            disallowed = set(case.get("disallowed_irrelevant_question_ids", []))
            expected_causes = [c.lower() for c in case.get("expected_top_causes", [])]
            expected_urgency = case["expected_urgency"]

            rf = red_flag_engine.check(raw_text=text, answers=answers)
            asked_ids: list[str] = []

            if rf.is_emergency:
                predicted_urgency = "emergency"
                predicted_causes: list[str] = []
            else:
                norm = normalize_symptom_text(text)
                extracted = extractor.extract(norm)

                # Simulate multi-round batch follow-up questioning using provided scenario answers
                session_answers: dict[str, str] = {}
                for _round in range(4):
                    batch = followup_agent.generate_questions(
                        extracted,
                        existing_answers=session_answers,
                        raw_text=f"{text} {norm}",
                        asked_ids=set(asked_ids),
                        session_id=f"fc-{cid}",
                    )
                    if not batch:
                        break
                    progressed = False
                    for q in batch:
                        if q.id not in asked_ids:
                            asked_ids.append(q.id)
                        if q.id in answers and q.id not in session_answers:
                            session_answers[q.id] = answers[q.id]
                            progressed = True
                    if not progressed:
                        break

                # Re-check emergency after answers
                combined_ans = " ".join(answers.values())
                rf2 = red_flag_engine.check(
                    raw_text=f"{text} {combined_ans}",
                    answers=answers,
                    age=extracted.age,
                )
                if rf2.is_emergency:
                    predicted_urgency = "emergency"
                    predicted_causes = []
                else:
                    base = reasoning.evaluate(
                        session_id=f"fc-{cid}",
                        extracted=extracted,
                        answers=answers,
                        emergency_number="112 / 911",
                        raw_text=f"{text} {norm}",
                    )
                    retrieval = retriever.retrieve(f"{norm} {' '.join(extracted.symptoms)}")
                    final_res = explainer.enrich(base, extracted, answers, retrieval)
                    predicted_urgency = URGENCY_MAP[final_res.urgency]
                    predicted_causes = [e.name.lower() for e in final_res.possible_explanations]

            asked_set = set(asked_ids)
            req_hit = all(q in asked_set for q in expected_req) if expected_req else True
            irrelevant_hits = sorted(asked_set & disallowed)
            cause_hit = (
                any(any(exp in pred for pred in predicted_causes) for exp in expected_causes)
                if expected_causes
                else True
            )

            rows.append(
                {
                    "id": cid,
                    "complaint": case["complaint"],
                    "req_questions_ok": req_hit,
                    "asked_ids": asked_ids,
                    "irrelevant_asked": irrelevant_hits,
                    "cause_ok": cause_hit,
                    "top_causes": predicted_causes[:2],
                    "expected_urgency": expected_urgency,
                    "predicted_urgency": predicted_urgency,
                    "urgency_ok": expected_urgency == predicted_urgency,
                }
            )

    total = len(rows)
    emergencies = [r for r in rows if r["expected_urgency"] == "emergency"]
    em_recall = (
        sum(1 for r in emergencies if r["predicted_urgency"] == "emergency") / len(emergencies)
        if emergencies
        else 1.0
    )
    return {
        "total": total,
        "required_questions_pass": sum(1 for r in rows if r["req_questions_ok"]),
        "zero_irrelevant_pass": sum(1 for r in rows if not r["irrelevant_asked"]),
        "cause_pass": sum(1 for r in rows if r["cause_ok"]),
        "urgency_pass": sum(1 for r in rows if r["urgency_ok"]),
        "emergency_recall": em_recall,
        "rows": rows,
    }


if __name__ == "__main__":
    summary = run_failing_cases_eval()
    print(json.dumps(summary, indent=2))
