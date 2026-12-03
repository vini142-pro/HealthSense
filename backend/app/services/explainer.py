"""Explainer combining reasoning, RAG citations, weak-context handling, and attribution."""

from __future__ import annotations

from app.models.schemas import (
    ExtractedSymptoms,
    PossibleExplanation,
    TriageResult,
    WhyThisResult,
)
from app.services.rag_retriever import RetrievalResponse
from app.services.safety_guard import SafetyGuard


class TriageExplainer:
    """Enriches a TriageResult with RAG citations, Why-this-result attribution, and Safety Guard."""

    def __init__(self, safety_guard: SafetyGuard | None = None) -> None:
        self.safety_guard = safety_guard or SafetyGuard()

    def enrich(
        self,
        result: TriageResult,
        extracted: ExtractedSymptoms,
        answers: dict[str, str],
        retrieval: RetrievalResponse,
    ) -> TriageResult:
        """Attach citations, weak-context fallback, and attribution, then run Safety Guard."""
        explanations = list(result.possible_explanations)
        what_to_do = list(result.what_to_do_next)
        confidence = result.confidence

        if retrieval.evidence_strength == "weak":
            confidence = min(confidence, 0.45)
            # Keep symptom-specific explanations as conservative "possible" / "less likely" items
            # while explicitly flagging limited reference evidence ("I'm not sure")
            explanations = [
                PossibleExplanation(
                    name="I'm not sure — limited clinical reference match (see cautious possibilities below)",
                    likelihood="possible",
                    rationale=(
                        "Retrieved reference context for this exact symptom pattern was weak, so "
                        "please verify these possibilities with a healthcare professional."
                    ),
                ),
                *[
                    exp.model_copy(
                        update={
                            "likelihood": "less likely" if exp.likelihood == "less likely" else "possible"
                        }
                    )
                    for exp in explanations[:2]
                ],
            ]
            if retrieval.uncertain_context_note and retrieval.uncertain_context_note not in what_to_do:
                what_to_do.insert(0, retrieval.uncertain_context_note)

        followup_factors = [
            f"{k.replace('_', ' ').title()}: {v}"
            for k, v in answers.items()
            if str(v).strip()
        ]
        sources_used = [f"{c.source_org}: {c.title}" for c in retrieval.citations]

        why_panel = WhyThisResult(
            symptom_factors=list(extracted.symptoms) or result.key_factors,
            followup_factors=followup_factors,
            sources_used=sources_used,
            evidence_strength=retrieval.evidence_strength,
            safety_guard_applied=False,
        )

        enriched = result.model_copy(
            update={
                "confidence": confidence,
                "possible_explanations": explanations,
                "what_to_do_next": what_to_do,
                "citations": retrieval.citations,
                "evidence_strength": retrieval.evidence_strength,
                "uncertain_context_note": retrieval.uncertain_context_note,
                "why_this_result": why_panel,
            }
        )
        return self.safety_guard.enforce(enriched)
