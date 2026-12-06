"""Pydantic schema definitions for YAML complaint protocols."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, model_validator

AnswerType = Literal["yes_no", "choice", "number", "free_text"]
UrgencyLevel = Literal["self_care", "see_doctor_soon", "urgent_care_now"]


class LocalizedQuestionText(BaseModel):
    """Multilingual question prompt supporting English, Hindi (Devanagari), and Hinglish."""

    en: str = Field(..., min_length=5)
    hi: str = Field(..., min_length=3)
    hinglish: str = Field(..., min_length=5)


class ProtocolQuestion(BaseModel):
    """Single structured protocol question with cause-separation metadata."""

    id: str = Field(..., min_length=2, pattern=r"^[a-z][a-z0-9_]*$")
    text: LocalizedQuestionText
    answer_type: AnswerType
    options: list[str] = Field(default_factory=list)
    separates_causes: list[str] = Field(default_factory=list)
    inferable_patterns: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _validate_options(self) -> "ProtocolQuestion":
        if self.answer_type == "choice" and len(self.options) < 2:
            raise ValueError(f"Question '{self.id}' with answer_type='choice' must define >= 2 options.")
        if self.answer_type == "yes_no" and not self.options:
            self.options = ["Yes", "No", "Not sure"]
        return self


class ConditionalTrigger(BaseModel):
    """Condition determining when a conditional follow-up question activates."""

    question_id: str
    contains_any: list[str] = Field(..., min_length=1)


class ConditionalQuestion(ProtocolQuestion):
    """Follow-up question activated only when an earlier answer matches `trigger_if`."""

    trigger_if: ConditionalTrigger


class EvidenceWeight(BaseModel):
    """Rule adjusting a candidate cause's score up or down based on symptoms or answers."""

    when: str = Field(..., min_length=2)
    question_id: str | None = None
    weight: float = Field(default=1.5, gt=0.0, le=10.0)
    reason: str = Field(..., min_length=3)


class ProtocolCause(BaseModel):
    """Candidate possible cause inside a complaint protocol."""

    name: str = Field(..., min_length=3)
    base_score: float = Field(default=0.5, ge=0.0, le=5.0)
    rationale: str = Field(..., min_length=10)
    raise_if: list[EvidenceWeight] = Field(default_factory=list)
    lower_if: list[EvidenceWeight] = Field(default_factory=list)
    while_waiting_tips: list[str] = Field(default_factory=list)
    next_steps: list[str] = Field(default_factory=list)


class UrgencyCondition(BaseModel):
    """Matcher used inside an urgency rule."""

    question_id: str | None = None
    contains_any: list[str] = Field(..., min_length=1)
    exclude_if_contains: list[str] = Field(default_factory=list)


class UrgencyRule(BaseModel):
    """Deterministic mapping from answer patterns to urgency level."""

    urgency: UrgencyLevel
    when_any_matches: list[UrgencyCondition] = Field(..., min_length=1)
    reason: str = Field(..., min_length=5)
    red_flag_override: bool = False


class ComplaintProtocol(BaseModel):
    """Complete validated clinical complaint protocol."""

    complaint: str = Field(..., min_length=2, pattern=r"^[a-z][a-z0-9_]*$")
    display_name: str = Field(..., min_length=3)
    aliases: list[str] = Field(..., min_length=2)
    priority: int = Field(default=10, ge=1, le=100)
    red_flag_questions: list[ProtocolQuestion] = Field(default_factory=list)
    required_questions: list[ProtocolQuestion] = Field(..., min_length=1)
    conditional_questions: list[ConditionalQuestion] = Field(default_factory=list)
    possible_causes: list[ProtocolCause] = Field(..., min_length=1)
    urgency_rules: list[UrgencyRule] = Field(default_factory=list)
    default_urgency: UrgencyLevel = "self_care"

    @model_validator(mode="after")
    def _validate_unique_question_ids(self) -> "ComplaintProtocol":
        all_questions = [
            *self.red_flag_questions,
            *self.required_questions,
            *self.conditional_questions,
        ]
        ids = [q.id for q in all_questions]
        if len(ids) != len(set(ids)):
            raise ValueError(f"Duplicate question IDs detected in protocol '{self.complaint}'.")
        return self
