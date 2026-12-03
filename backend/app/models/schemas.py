"""Pydantic schemas for triage pipeline, strict LLM output, and API responses."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator


UrgencyLevel = Literal["self_care", "see_doctor_soon", "urgent_care_now"]
LikelihoodLevel = Literal["likely", "possible", "less likely"]
SeverityLevel = Literal["mild", "moderate", "severe", "unknown"]
EvidenceStrength = Literal["strong", "moderate", "weak"]

MANDATORY_DISCLAIMER = (
    "This is not a medical diagnosis. It provides general health information only. "
    "If this is an emergency or your symptoms worsen rapidly, call your local emergency number immediately."
)


class RedFlagMatch(BaseModel):
    """Single matched red-flag rule."""

    rule_id: str
    category: str
    description: str
    action: str


class RedFlagResult(BaseModel):
    """Output of the deterministic pre-LLM red-flag engine."""

    is_emergency: bool
    matched_rules: list[RedFlagMatch] = Field(default_factory=list)
    message: str


class ExtractedSymptoms(BaseModel):
    """Strict JSON schema for LLM symptom extraction."""

    symptoms: list[str] = Field(default_factory=list)
    duration: str | None = None
    severity: SeverityLevel = "unknown"
    body_part: str | None = None
    age: int | None = Field(default=None, ge=0, le=120)
    existing_conditions: list[str] = Field(default_factory=list)

    @field_validator("symptoms", "existing_conditions", mode="before")
    @classmethod
    def _clean_string_list(cls, value: object) -> list[str]:
        if value is None:
            return []
        if isinstance(value, str):
            return [item.strip() for item in value.split(",") if item.strip()]
        if isinstance(value, list):
            return [str(item).strip() for item in value if str(item).strip()]
        return []


class FollowUpQuestion(BaseModel):
    """Targeted follow-up question rendered as card/chips in the UI."""

    id: str
    question: str
    field: str
    input_type: Literal["choice", "text", "number", "boolean"] = "choice"
    options: list[str] = Field(default_factory=list)
    required: bool = True


class PossibleExplanation(BaseModel):
    """Non-diagnostic possible cause with likelihood label."""

    name: str
    likelihood: LikelihoodLevel
    rationale: str


class CitationChunk(BaseModel):
    """Trusted medical source snippet retrieved by RAG."""

    source_org: str
    title: str
    url: str
    snippet: str
    score: float = Field(ge=0.0, le=1.0)


class WhyThisResult(BaseModel):
    """Structured explanation of what drove urgency and which sources were used."""

    symptom_factors: list[str] = Field(default_factory=list)
    followup_factors: list[str] = Field(default_factory=list)
    sources_used: list[str] = Field(default_factory=list)
    evidence_strength: EvidenceStrength = "moderate"
    safety_guard_applied: bool = False


class DoctorVisitSummary(BaseModel):
    """Structured summary ready for on-screen review and PDF export."""

    session_id: str
    generated_at: datetime
    chief_symptoms: list[str]
    duration: str
    severity: str
    body_part: str | None = None
    age: int | None = None
    existing_conditions: list[str] = Field(default_factory=list)
    follow_up_qa: dict[str, str] = Field(default_factory=dict)
    urgency: UrgencyLevel
    urgency_label: str
    possible_explanations: list[PossibleExplanation] = Field(default_factory=list)
    general_guidance: list[str] = Field(default_factory=list)
    while_waiting_guidance: list[str] = Field(default_factory=list)
    seek_urgent_care_if: list[str] = Field(default_factory=list)
    disclaimer: str = MANDATORY_DISCLAIMER


class TriageResult(BaseModel):
    """Complete triage assessment returned once follow-ups complete or emergency triggers."""

    session_id: str
    is_emergency: bool = False
    urgency: UrgencyLevel
    urgency_label: str
    confidence: float = Field(ge=0.0, le=1.0)
    possible_explanations: list[PossibleExplanation] = Field(default_factory=list)
    what_to_do_next: list[str] = Field(default_factory=list)
    while_waiting_guidance: list[str] = Field(default_factory=list)
    seek_urgent_care_if: list[str] = Field(default_factory=list)
    missing_info: list[str] = Field(default_factory=list)
    key_factors: list[str] = Field(default_factory=list)
    citations: list[CitationChunk] = Field(default_factory=list)
    evidence_strength: EvidenceStrength = "moderate"
    uncertain_context_note: str | None = None
    why_this_result: WhyThisResult | None = None
    normalized_mappings: list[dict[str, str]] = Field(default_factory=list)
    safety_guard_triggered: bool = False
    red_flag_result: RedFlagResult | None = None
    extracted_symptoms: ExtractedSymptoms | None = None
    doctor_summary: DoctorVisitSummary
    emergency_number: str = "112 / 911"
    disclaimer: str = MANDATORY_DISCLAIMER


class TriageStartRequest(BaseModel):
    """Request payload for POST /api/triage/start."""

    symptom_text: str = Field(..., min_length=3, max_length=2000)
    emergency_number: str | None = Field(default=None, max_length=40)
    body_part: str | None = Field(default=None, max_length=64)
    profile_id: str | None = Field(default=None, max_length=64)
    profile_age: int | None = Field(default=None, ge=0, le=120)
    profile_conditions: list[str] = Field(default_factory=list)
    privacy_mode: bool = False

    @field_validator("symptom_text")
    @classmethod
    def _strip_non_empty(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 3:
            raise ValueError("Please describe your symptoms in at least 3 characters.")
        return cleaned


class TriageStartResponse(BaseModel):
    """Response from POST /api/triage/start."""

    session_id: str
    status: Literal["emergency", "needs_followup", "completed"]
    privacy_mode: bool = False
    red_flag: RedFlagResult
    extracted_symptoms: ExtractedSymptoms | None = None
    normalized_mappings: list[dict[str, str]] = Field(default_factory=list)
    follow_up_questions: list[FollowUpQuestion] = Field(default_factory=list)
    result: TriageResult | None = None
    emergency_number: str
    disclaimer: str = MANDATORY_DISCLAIMER


class EphemeralContext(BaseModel):
    """Client-held context used when Privacy Mode disables server persistence."""

    initial_text: str
    extracted_symptoms: ExtractedSymptoms
    emergency_number: str = "112 / 911"


class TriageAnswerRequest(BaseModel):
    """Request payload for POST /api/triage/answer."""

    session_id: str = Field(..., min_length=8, max_length=64)
    answers: dict[str, str] = Field(..., min_length=1)
    privacy_mode: bool = False
    ephemeral_context: EphemeralContext | None = None


class TriageAnswerResponse(BaseModel):
    """Response from POST /api/triage/answer."""

    session_id: str
    status: Literal["emergency", "needs_followup", "completed"]
    privacy_mode: bool = False
    red_flag: RedFlagResult | None = None
    follow_up_questions: list[FollowUpQuestion] = Field(default_factory=list)
    result: TriageResult | None = None
    emergency_number: str
    disclaimer: str = MANDATORY_DISCLAIMER


class FeedbackRequest(BaseModel):
    """Request payload for POST /api/feedback."""

    session_id: str = Field(..., min_length=8, max_length=64)
    rating: int = Field(..., ge=1, le=5)
    helpful: bool = True
    comment: str | None = Field(default=None, max_length=1000)


class FeedbackResponse(BaseModel):
    """Response from POST /api/feedback."""

    id: int
    session_id: str
    status: str = "recorded"


class HealthResponse(BaseModel):
    """Response from GET /api/health."""

    status: str
    environment: str
    llm_provider: str
    database: str


class CheckInCreate(BaseModel):
    """Request payload for recording a symptom timeline check-in."""

    day_label: str = Field(..., min_length=1, max_length=40)
    severity_score: int = Field(..., ge=1, le=10)
    temperature_f: float | None = Field(default=None, ge=90.0, le=110.0)
    status_note: Literal["improving", "same", "worsening"] = "same"


class CheckInItem(BaseModel):
    """Persisted check-in item."""

    id: int
    session_id: str
    day_label: str
    severity_score: int
    temperature_f: float | None = None
    status_note: str
    created_at: datetime


class TimelineResponse(BaseModel):
    """Timeline entries and computed recovery/worsening trend."""

    session_id: str
    trend: Literal["improving", "stable", "worsening", "insufficient_data"]
    trend_alert: str | None = None
    checkins: list[CheckInItem] = Field(default_factory=list)


class FamilyProfileCreate(BaseModel):
    """Create a family member profile."""

    label: str = Field(..., min_length=1, max_length=80)
    relationship_type: Literal["self", "child", "parent", "partner", "other"] = "self"
    age: int | None = Field(default=None, ge=0, le=120)
    existing_conditions: list[str] = Field(default_factory=list)
    allergies: list[str] = Field(default_factory=list)


class FamilyProfileResponse(BaseModel):
    """Persisted family member profile."""

    id: str
    label: str
    relationship_type: str
    age: int | None = None
    existing_conditions: list[str] = Field(default_factory=list)
    allergies: list[str] = Field(default_factory=list)
    created_at: datetime
