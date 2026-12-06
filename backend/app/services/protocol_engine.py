"""Hypothesis-driven complaint protocol matcher, follow-up selector, and cause scorer."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from app.models.schemas import (
    ExtractedSymptoms,
    FollowUpQuestion,
    LikelihoodLevel,
    PossibleExplanation,
    UrgencyLevel,
)
from app.protocols.loader import get_protocol_bank
from app.protocols.schema import (
    ComplaintProtocol,
    ConditionalQuestion,
    ProtocolCause,
    ProtocolQuestion,
    UrgencyCondition,
)

MAX_PROTOCOL_QUESTIONS = 7
NEGATION_PREFIXES = ("no ", "not ", "without ", "denies ", "none ")


def _contains_positive(text: str, needle: str, span_commas: bool = False) -> bool:
    """Match `needle` in `text` while guarding against negated clauses like 'No X'."""
    lowered = text.lower()
    target = needle.lower()
    sep_pattern = r"[.;!?]" if span_commas else r"[.,;!?]"
    start = 0
    while True:
        idx = lowered.find(target, start)
        if idx == -1:
            return False
        window = lowered[max(0, idx - 80) : idx]
        clause = re.split(sep_pattern, window)[-1].lstrip()
        if not any(clause.startswith(prefix) or f" {prefix}" in clause for prefix in NEGATION_PREFIXES):
            return True
        start = idx + len(target)


def _match_condition(condition: UrgencyCondition, answers: dict[str, str], combined_text: str) -> bool:
    if condition.question_id:
        ans = answers.get(condition.question_id, "")
        if not ans:
            return False
        lowered = ans.lower()
        if any(ex.lower() in lowered for ex in condition.exclude_if_contains):
            return False
        return any(_contains_positive(lowered, tok, span_commas=True) for tok in condition.contains_any)

    lowered_all = combined_text.lower()
    if any(ex.lower() in lowered_all for ex in condition.exclude_if_contains):
        return False
    return any(_contains_positive(lowered_all, tok, span_commas=True) for tok in condition.contains_any)


@dataclass
class ScoredHypothesis:
    """Candidate possible cause with running score and answer attribution."""

    name: str
    score: float
    rationale: str
    influencing_answers: list[str] = field(default_factory=list)
    while_waiting_tips: list[str] = field(default_factory=list)
    next_steps: list[str] = field(default_factory=list)


class HypothesisProtocolEngine:
    """Matches complaint protocols, drives discriminating follow-ups, and scores causes."""

    def __init__(self, protocols: dict[str, ComplaintProtocol] | None = None) -> None:
        self.protocols = protocols or get_protocol_bank()

    def match_protocols(
        self,
        raw_text: str,
        normalized_text: str,
        extracted: ExtractedSymptoms,
    ) -> list[ComplaintProtocol]:
        """Match one or more complaint protocols using aliases and extracted symptoms."""
        search_blob = " ".join(
            [
                raw_text.lower(),
                normalized_text.lower(),
                " ".join(extracted.symptoms).lower(),
                (extracted.body_part or "").lower(),
            ]
        )
        matched: list[tuple[int, ComplaintProtocol]] = []

        for protocol in self.protocols.values():
            hits = 0
            for alias in protocol.aliases:
                alias_l = alias.lower()
                if alias_l.isascii():
                    pattern = re.compile(rf"(?<!\w){re.escape(alias_l)}(?!\w)", flags=re.IGNORECASE)
                    for m in pattern.finditer(search_blob):
                        window = search_blob[max(0, m.start() - 80) : m.start()]
                        clause = re.split(r"[.,;!?]", window)[-1].lstrip()
                        if not any(
                            clause.startswith(prefix) or f" {prefix}" in clause
                            for prefix in NEGATION_PREFIXES
                        ):
                            hits += 1
                            break
                elif alias_l in search_blob:
                    hits += 1
            if hits > 0:
                matched.append((hits * 10 + protocol.priority, protocol))

        matched.sort(key=lambda pair: pair[0], reverse=True)
        selected = [p for _score, p in matched]

        # If pediatric age + fever matched child_fever, avoid duplicating generic adult fever protocol
        selected_names = {p.complaint for p in selected}
        if "child_fever" in selected_names and "fever" in selected_names:
            selected = [p for p in selected if p.complaint != "fever"]

        # If pregnancy_symptoms is active alongside headache/nausea, prioritize pregnancy_symptoms first
        if "pregnancy_symptoms" in selected_names and len(selected) > 1:
            selected.sort(key=lambda p: 0 if p.complaint == "pregnancy_symptoms" else 1)

        return selected[:3]

    def score_hypotheses(
        self,
        protocols: list[ComplaintProtocol],
        raw_text: str,
        normalized_text: str,
        extracted: ExtractedSymptoms,
        answers: dict[str, str],
    ) -> list[ScoredHypothesis]:
        """Score all candidate causes across matched protocols and record answer attribution."""
        symptom_context = " ".join(
            [raw_text, normalized_text, " ".join(extracted.symptoms), extracted.body_part or ""]
        ).lower()
        answer_context = " ".join(str(v) for v in answers.values()).lower()
        combined_positive = f"{symptom_context} {answer_context}"

        by_name: dict[str, ScoredHypothesis] = {}

        for protocol in protocols:
            for cause in protocol.possible_causes:
                score = cause.base_score
                influences: list[str] = []

                for rule in cause.raise_if:
                    target_text = (
                        answers.get(rule.question_id, "").lower()
                        if rule.question_id
                        else combined_positive
                    )
                    if target_text and _contains_positive(target_text, rule.when):
                        score += rule.weight
                        influences.append(f"+ {rule.reason}")

                for rule in cause.lower_if:
                    target_text = (
                        answers.get(rule.question_id, "").lower()
                        if rule.question_id
                        else combined_positive
                    )
                    if target_text and _contains_positive(target_text, rule.when):
                        score -= rule.weight
                        influences.append(f"- {rule.reason}")

                existing = by_name.get(cause.name)
                if existing is None or score > existing.score:
                    by_name[cause.name] = ScoredHypothesis(
                        name=cause.name,
                        score=round(score, 3),
                        rationale=cause.rationale,
                        influencing_answers=influences,
                        while_waiting_tips=list(cause.while_waiting_tips),
                        next_steps=list(cause.next_steps),
                    )

        ranked = sorted(by_name.values(), key=lambda h: h.score, reverse=True)
        return ranked

    @staticmethod
    def _is_inferable_from_text(question: ProtocolQuestion, raw_text: str, extracted: ExtractedSymptoms) -> bool:
        """Never re-ask facts already clearly stated in initial user input."""
        if question.id == "fever_duration" and extracted.duration:
            return True
        if question.id == "ped_age_months" and extracted.age is not None:
            return True
        combined = raw_text.lower()
        return any(re.search(pattern, combined, flags=re.IGNORECASE) for pattern in question.inferable_patterns)

    @staticmethod
    def _is_conditional_triggered(question: ConditionalQuestion, answers: dict[str, str]) -> bool:
        prior = answers.get(question.trigger_if.question_id, "").lower()
        if not prior:
            return False
        return any(tok.lower() in prior for tok in question.trigger_if.contains_any)

    @staticmethod
    def _to_followup_schema(question: ProtocolQuestion, is_red_flag: bool = False) -> FollowUpQuestion:
        return FollowUpQuestion(
            id=question.id,
            field=question.id,
            question=question.text.en,
            input_type=question.answer_type,
            options=list(question.options),
            required=True,
            separates_causes=list(question.separates_causes),
            is_red_flag=is_red_flag,
        )

    def select_next_questions(
        self,
        protocols: list[ComplaintProtocol],
        raw_text: str,
        normalized_text: str,
        extracted: ExtractedSymptoms,
        existing_answers: dict[str, str],
        asked_ids: set[str] | None = None,
        max_batch: int = 5,
    ) -> list[FollowUpQuestion]:
        """Select highest-priority unanswered red-flag, required, or triggered conditional questions."""
        answered = set(existing_answers.keys())
        total_asked = len(answered | (asked_ids or set()))
        if total_asked >= MAX_PROTOCOL_QUESTIONS:
            return []

        hypotheses = self.score_hypotheses(
            protocols=protocols,
            raw_text=raw_text,
            normalized_text=normalized_text,
            extracted=extracted,
            answers=existing_answers,
        )
        top_names = {h.name for h in hypotheses[:3]}

        candidates: list[tuple[tuple[int, int], FollowUpQuestion]] = []
        seen_q_ids: set[str] = set(answered)

        # Check stopping criterion: if top hypothesis leads strongly and all red-flag + required answered
        all_req_and_rf_answered = True
        for p_idx, protocol in enumerate(protocols):
            for q in protocol.red_flag_questions:
                if q.id not in seen_q_ids:
                    all_req_and_rf_answered = False
                    seen_q_ids.add(q.id)
                    overlap = len(set(q.separates_causes) & top_names)
                    # Tier 0: Red-flag questions ALWAYS first
                    candidates.append(((0, p_idx * 10 - overlap), self._to_followup_schema(q, is_red_flag=True)))

            for q in protocol.required_questions:
                if q.id in seen_q_ids:
                    continue
                if self._is_inferable_from_text(q, raw_text, extracted):
                    continue
                all_req_and_rf_answered = False
                seen_q_ids.add(q.id)
                overlap = len(set(q.separates_causes) & top_names)
                discriminating_power = overlap * 3 + len(q.separates_causes)
                # Tier 1: Required questions ordered by discriminating power & protocol priority
                candidates.append(((1, p_idx * 10 - discriminating_power), self._to_followup_schema(q)))

            for cq in protocol.conditional_questions:
                if cq.id in seen_q_ids:
                    continue
                if self._is_inferable_from_text(cq, raw_text, extracted):
                    continue
                if self._is_conditional_triggered(cq, existing_answers):
                    seen_q_ids.add(cq.id)
                    overlap = len(set(cq.separates_causes) & top_names)
                    discriminating_power = overlap * 3 + len(cq.separates_causes)
                    candidates.append(((2, p_idx * 10 - discriminating_power), self._to_followup_schema(cq)))

        # Stop if all red-flag/required answered and no conditional questions triggered,
        # OR if top hypothesis already has decisive lead (>=2.5 ahead) and red-flag/required done
        if all_req_and_rf_answered and not candidates:
            return []

        candidates.sort(key=lambda item: item[0])
        remaining_budget = max(0, MAX_PROTOCOL_QUESTIONS - len(answered))
        return [q for _prio, q in candidates[: min(max_batch, remaining_budget)]]

    def evaluate_urgency_and_unknowns(
        self,
        protocols: list[ComplaintProtocol],
        raw_text: str,
        answers: dict[str, str],
    ) -> tuple[UrgencyLevel, list[str], bool, list[str]]:
        """Evaluate deterministic protocol urgency rules and list unanswered discriminating info."""
        combined = f"{raw_text} {' '.join(str(v) for v in answers.values())}"
        urgency: UrgencyLevel = "self_care"
        reasons: list[str] = []
        red_flag_override = False

        urgency_rank = {"self_care": 0, "see_doctor_soon": 1, "urgent_care_now": 2}

        for protocol in protocols:
            if urgency_rank[protocol.default_urgency] > urgency_rank[urgency]:
                urgency = protocol.default_urgency

            for rule in protocol.urgency_rules:
                if any(_match_condition(cond, answers, combined) for cond in rule.when_any_matches):
                    if urgency_rank[rule.urgency] > urgency_rank[urgency]:
                        urgency = rule.urgency
                    if rule.red_flag_override and rule.urgency == "urgent_care_now":
                        red_flag_override = True
                    reasons.append(rule.reason)

        # Collect unanswered discriminating questions as "what I still don't know"
        still_unknown: list[str] = []
        for protocol in protocols:
            for q in [*protocol.red_flag_questions, *protocol.required_questions]:
                if q.id not in answers and not self._is_inferable_from_text(q, raw_text, ExtractedSymptoms()):
                    still_unknown.append(q.text.en)
            for cq in protocol.conditional_questions:
                if cq.id not in answers and self._is_conditional_triggered(cq, answers):
                    still_unknown.append(cq.text.en)

        return urgency, reasons, red_flag_override, still_unknown[:5]

    @staticmethod
    def hypotheses_to_explanations(hypotheses: list[ScoredHypothesis]) -> list[PossibleExplanation]:
        """Convert scored protocol hypotheses into likelihood-labeled PossibleExplanations."""
        if not hypotheses:
            return []
        top_score = hypotheses[0].score
        output: list[PossibleExplanation] = []
        for idx, hyp in enumerate(hypotheses[:4]):
            if idx == 0 and hyp.score >= 1.8:
                likelihood: LikelihoodLevel = "likely"
            elif hyp.score >= max(1.0, top_score * 0.55):
                likelihood = "possible"
            else:
                likelihood = "less likely"

            output.append(
                PossibleExplanation(
                    name=hyp.name,
                    likelihood=likelihood,
                    rationale=hyp.rationale,
                    influencing_answers=hyp.influencing_answers[:4],
                )
            )
        return output
