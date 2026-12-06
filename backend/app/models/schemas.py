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
    matched_protocols: list[str] = Field(default_factory=list)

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
    input_type: Literal["choice", "text", "number", "boolean", "yes_no", "free_text"] = "choice"
    options: list[str] = Field(default_factory=list)
    required: bool = True
    separates_causes: list[str] = Field(default_factory=list)
    is_red_flag: bool = False


class PossibleExplanation(BaseModel):
    """Non-diagnostic possible cause with likelihood label."""

    name: str
    likelihood: LikelihoodLevel
    rationale: str
    influencing_answers: list[str] = Field(default_factory=list)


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
    what_i_still_dont_know: list[str] = Field(default_factory=list)
    matched_protocols: list[str] = Field(default_factory=list)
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
    owner_user_id: str | None = None
    label: str
    relationship_type: str
    age: int | None = None
    existing_conditions: list[str] = Field(default_factory=list)
    allergies: list[str] = Field(default_factory=list)
    has_medical_profile: bool = False
    created_at: datetime


class AuthRegisterRequest(BaseModel):
    """Email+password registration request."""

    email: str = Field(..., min_length=5, max_length=160)
    password: str = Field(..., min_length=8, max_length=128)
    full_name: str = Field(..., min_length=1, max_length=120)
    phone: str | None = Field(default=None, max_length=32)


class AuthLoginRequest(BaseModel):
    """Email+password login request."""

    email: str = Field(..., min_length=5, max_length=160)
    password: str = Field(..., min_length=1, max_length=128)


class OtpRequest(BaseModel):
    """Request an OTP code via phone (E.164) or email."""

    target: str = Field(..., min_length=5, max_length=160)
    full_name: str | None = Field(default=None, max_length=120)


class OtpRequestResponse(BaseModel):
    """OTP challenge dispatch response."""

    challenge_id: str
    target: str
    provider: str
    expires_in_seconds: int = 300
    dev_otp_hint: str | None = None


class OtpVerifyRequest(BaseModel):
    """Verify an OTP challenge and obtain a JWT token."""

    challenge_id: str = Field(..., min_length=8, max_length=64)
    target: str = Field(..., min_length=5, max_length=160)
    otp_code: str = Field(..., min_length=4, max_length=12)
    full_name: str | None = Field(default=None, max_length=120)


class UserAccountResponse(BaseModel):
    """Authenticated user account metadata."""

    id: str
    email: str | None = None
    phone: str | None = None
    full_name: str
    role: str
    created_at: datetime


class AuthTokenResponse(BaseModel):
    """JWT access token + authenticated user summary."""

    access_token: str
    token_type: str = "bearer"
    user: UserAccountResponse


class MedicalProfileUpdate(BaseModel):
    """Encrypted medical profile fields per person (medicines stored for reference only)."""

    blood_group: str | None = Field(default=None, max_length=16)
    allergies: list[str] = Field(default_factory=list)
    chronic_conditions: list[str] = Field(default_factory=list)
    current_medicines: list[str] = Field(default_factory=list)
    past_surgeries: list[str] = Field(default_factory=list)
    emergency_notes: str | None = Field(default=None, max_length=1000)
    consent_granted: bool = False


class MedicalProfileResponse(BaseModel):
    """Decrypted medical profile returned to owner/caregiver only."""

    profile_id: str
    blood_group: str | None = None
    allergies: list[str] = Field(default_factory=list)
    chronic_conditions: list[str] = Field(default_factory=list)
    current_medicines: list[str] = Field(default_factory=list)
    past_surgeries: list[str] = Field(default_factory=list)
    emergency_notes: str | None = None
    medicines_notice: str = (
        "Current medicines are stored for clinician and emergency reference only. "
        "HealthSense never recommends medicines or dosages."
    )
    encrypted_at_rest: bool = True
    updated_at: datetime | None = None


class EmergencyContactCreate(BaseModel):
    """Emergency contact entry with E.164 validation."""

    name: str = Field(..., min_length=1, max_length=100)
    relation: str = Field(default="family", min_length=1, max_length=50)
    phone_e164: str = Field(..., min_length=8, max_length=20)
    priority_order: int = Field(default=1, ge=1, le=20)
    preferred_channel: Literal["call", "sms", "whatsapp"] = "sms"
    profile_id: str | None = Field(default=None, max_length=64)


class EmergencyContactUpdate(BaseModel):
    """Update fields on an existing emergency contact."""

    name: str | None = Field(default=None, min_length=1, max_length=100)
    relation: str | None = Field(default=None, min_length=1, max_length=50)
    phone_e164: str | None = Field(default=None, min_length=8, max_length=20)
    priority_order: int | None = Field(default=None, ge=1, le=20)
    preferred_channel: Literal["call", "sms", "whatsapp"] | None = None


class EmergencyContactResponse(BaseModel):
    """Saved emergency contact."""

    id: str
    profile_id: str | None = None
    name: str
    relation: str
    phone_e164: str
    priority_order: int
    preferred_channel: str
    created_at: datetime


class ConsentRequest(BaseModel):
    """Record explicit user consent under DPDP Act."""

    consent_type: Literal[
        "medical_data_storage",
        "emergency_contact_sharing",
        "privacy_policy",
    ]
    granted: bool = True
    profile_id: str | None = Field(default=None, max_length=64)


class ConsentRecordResponse(BaseModel):
    """Stored consent event."""

    id: int
    consent_type: str
    granted: bool
    policy_version: str
    profile_id: str | None = None
    granted_at: datetime


class AuditLogResponse(BaseModel):
    """Audit trail entry shown to user (metadata only)."""

    id: int
    actor_user_id: str | None = None
    action: str
    resource_type: str
    resource_id: str
    ip_hash: str | None = None
    created_at: datetime


class DataExportResponse(BaseModel):
    """Portable DPDP data export bundle for the authenticated user."""

    exported_at: datetime
    user: UserAccountResponse
    profiles: list[FamilyProfileResponse] = Field(default_factory=list)
    medical_profiles: list[MedicalProfileResponse] = Field(default_factory=list)
    emergency_contacts: list[EmergencyContactResponse] = Field(default_factory=list)
    consents: list[ConsentRecordResponse] = Field(default_factory=list)
    triage_sessions_count: int = 0
    triage_sessions: list[dict] = Field(default_factory=list)
    audit_logs: list[AuditLogResponse] = Field(default_factory=list)


class EmergencyTriggerRequest(BaseModel):
    """Trigger emergency mode side-effects: notify contacts & look up nearest ERs."""

    session_id: str | None = Field(default=None, max_length=64)
    profile_id: str | None = Field(default=None, max_length=64)
    trigger_reason: str = Field(default="red_flag", min_length=1, max_length=120)
    region: str = Field(default="IN", max_length=16)
    lat: float | None = Field(default=None, ge=-90.0, le=90.0)
    lng: float | None = Field(default=None, ge=-180.0, le=180.0)
    notify_contacts: bool = True


class NotifiedContactItem(BaseModel):
    """Outcome of dispatching an urgent alert to one saved emergency contact."""

    contact_id: str
    name: str
    relation: str
    channel: str
    status: str
    provider: str
    detail: str
    preview_message: str


class NearbyHospitalItem(BaseModel):
    """Nearest hospital with emergency department details."""

    name: str
    address: str
    phone: str
    distance_km: float
    directions_url: str
    has_emergency: bool = True
    source: str
    is_demo: bool = True


class EmergencyTriggerResponse(BaseModel):
    """Response from triggering Emergency Mode."""

    event_id: str
    region: str
    primary_number: str
    ambulance_number: str
    contacts_notified: list[NotifiedContactItem] = Field(default_factory=list)
    hospitals: list[NearbyHospitalItem] = Field(default_factory=list)
    rate_limited: bool = False
    cooldown_seconds_remaining: int = 0


class EmergencyCancelResponse(BaseModel):
    """Response after cancelling the emergency countdown."""

    event_id: str
    cancelled: bool = True


class AmbulanceRequestPayload(BaseModel):
    """Simulated ambulance dispatch request."""

    event_id: str | None = Field(default=None, max_length=64)
    region: str = Field(default="IN", max_length=16)
    lat: float | None = Field(default=None, ge=-90.0, le=90.0)
    lng: float | None = Field(default=None, ge=-180.0, le=180.0)


class AmbulanceRequestResponse(BaseModel):
    """Simulated ambulance response clearly badged Demo – not a real dispatch."""

    dispatch_id: str
    is_demo: bool = True
    demo_badge: str = "Demo – not a real dispatch"
    eta_minutes: int
    vehicle_label: str
    status: str
    status_updates: list[str] = Field(default_factory=list)
    emergency_call_number: str


class DoctorSlotItem(BaseModel):
    """Single bookable appointment slot."""

    id: str
    slot_start: datetime
    slot_end: datetime
    is_booked: bool


class DoctorListItem(BaseModel):
    """Doctor directory item with Haversine distance and available slots."""

    id: str
    name: str
    specialization: str
    languages: list[str] = Field(default_factory=list)
    fee_inr: int
    clinic_name: str
    city: str
    pincode: str
    address: str
    lat: float
    lng: float
    rating: float | None = None
    is_demo: bool = True
    distance_km: float | None = None
    available_today: bool = False
    next_available_slot: datetime | None = None
    slots: list[DoctorSlotItem] = Field(default_factory=list)


class DoctorDirectoryResponse(BaseModel):
    """Doctors directory search result with urgency-aware ER notice and separate clinics."""

    recommended_specialties: list[str] = Field(default_factory=list)
    urgent_er_first: bool = False
    urgent_er_notice: str | None = None
    er_hospitals: list[NearbyHospitalItem] = Field(default_factory=list)
    doctors: list[DoctorListItem] = Field(default_factory=list)
    nearby_clinics: list[NearbyHospitalItem] = Field(default_factory=list)
    nearby_clinics_label: str = "Nearby clinics (not bookable)"


class BookingCreateRequest(BaseModel):
    """Create a doctor appointment with explicit consent toggles."""

    doctor_id: str = Field(..., min_length=2, max_length=64)
    slot_id: str = Field(..., min_length=2, max_length=64)
    patient_name: str = Field(..., min_length=1, max_length=120)
    patient_phone: str | None = Field(default=None, max_length=32)
    profile_id: str | None = Field(default=None, max_length=64)
    session_id: str | None = Field(default=None, max_length=64)
    share_triage_summary: bool = False
    share_medical_profile: bool = False
    confirmation_channel: Literal["sms", "whatsapp", "email"] = "sms"


class AppointmentRescheduleRequest(BaseModel):
    """Move an existing appointment to a new unbooked slot."""

    new_slot_id: str = Field(..., min_length=2, max_length=64)


class AppointmentItemResponse(BaseModel):
    """Patient appointment summary including reminders and 'What to carry' checklist."""

    id: str
    doctor_id: str
    doctor_name: str
    doctor_specialization: str
    clinic_name: str
    is_demo_doctor: bool = True
    slot_id: str
    slot_start: datetime
    slot_end: datetime
    patient_name: str
    status: str
    share_triage_summary: bool
    share_medical_profile: bool
    confirmation_channel: str
    confirmation_detail: str
    reminder_24h_status: str
    reminder_2h_status: str
    what_to_carry_checklist: list[str] = Field(default_factory=list)
    suggested_questions: list[str] = Field(default_factory=list)
    triage_summary_attached: bool = False
    medical_profile_attached: bool = False
    created_at: datetime


class DoctorLoginRequest(BaseModel):
    """Sign in to the Doctor Dashboard."""

    email: str = Field(..., min_length=5, max_length=160)
    password: str = Field(..., min_length=1, max_length=128)


class DoctorDashboardAppointment(BaseModel):
    """Appointment row visible to the signed-in doctor (respects patient consent toggles)."""

    id: str
    slot_start: datetime
    slot_end: datetime
    patient_name: str
    status: str
    triage_summary_snapshot: dict | None = None
    medical_profile_snapshot: dict | None = None
    consent_note: str


class DoctorAuthResponse(BaseModel):
    """Doctor portal JWT response."""

    access_token: str
    token_type: str = "bearer"
    doctor: DoctorListItem
