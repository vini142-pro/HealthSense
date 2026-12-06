"""SQLAlchemy ORM models for triage sessions and user feedback."""

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.database import Base


def utcnow() -> datetime:
    """Return timezone-aware UTC timestamp."""
    return datetime.now(timezone.utc)


class TriageSession(Base):
    """Persisted triage session state across follow-up rounds."""

    __tablename__ = "triage_sessions"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    status: Mapped[str] = mapped_column(String(32), default="in_progress", index=True)
    emergency_number: Mapped[str] = mapped_column(String(64), default="112 / 911")
    is_emergency: Mapped[bool] = mapped_column(Boolean, default=False)
    red_flag_payload: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)

    initial_text: Mapped[str] = mapped_column(Text, default="")
    normalized_text: Mapped[str] = mapped_column(Text, default="")
    extracted_symptoms: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    asked_questions: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    answers: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    result_payload: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )

    feedback_items: Mapped[list["Feedback"]] = relationship(
        back_populates="session", cascade="all, delete-orphan"
    )
    checkins: Mapped[list["SymptomCheckIn"]] = relationship(
        back_populates="session", cascade="all, delete-orphan", order_by="SymptomCheckIn.created_at"
    )


class SymptomCheckIn(Base):
    """Daily symptom check-in entry for longitudinal severity trend tracking."""

    __tablename__ = "symptom_checkins"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("triage_sessions.id", ondelete="CASCADE"), index=True
    )
    day_label: Mapped[str] = mapped_column(String(40))
    severity_score: Mapped[int] = mapped_column(Integer)
    temperature_f: Mapped[float | None] = mapped_column(Float, nullable=True)
    status_note: Mapped[str] = mapped_column(String(40), default="same")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    session: Mapped[TriageSession] = relationship(back_populates="checkins")


class User(Base):
    """Registered patient or caregiver account."""

    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    email: Mapped[str | None] = mapped_column(String(160), unique=True, nullable=True, index=True)
    phone: Mapped[str | None] = mapped_column(String(32), unique=True, nullable=True, index=True)
    full_name: Mapped[str] = mapped_column(String(120))
    password_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)
    role: Mapped[str] = mapped_column(String(24), default="patient")
    doctor_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    profiles: Mapped[list["FamilyProfile"]] = relationship(
        back_populates="owner", cascade="all, delete-orphan"
    )
    contacts: Mapped[list["EmergencyContact"]] = relationship(
        back_populates="user", cascade="all, delete-orphan", order_by="EmergencyContact.priority_order"
    )
    consents: Mapped[list["ConsentRecord"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )


class OtpChallenge(Base):
    """Short-lived OTP challenge hash for phone/email verification."""

    __tablename__ = "otp_challenges"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    target: Mapped[str] = mapped_column(String(160), index=True)
    full_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    code_hash: Mapped[str] = mapped_column(String(128))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    verified: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class FamilyProfile(Base):
    """Saved family member profile (caregiver-managed or self) for faster triage."""

    __tablename__ = "family_profiles"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    owner_user_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True
    )
    label: Mapped[str] = mapped_column(String(80))
    relationship_type: Mapped[str] = mapped_column(String(40), default="self")
    age: Mapped[int | None] = mapped_column(Integer, nullable=True)
    existing_conditions: Mapped[list[str]] = mapped_column(JSON, default=list)
    allergies: Mapped[list[str]] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    owner: Mapped[User | None] = relationship(back_populates="profiles")
    medical_profile: Mapped["MedicalProfile | None"] = relationship(
        back_populates="profile", uselist=False, cascade="all, delete-orphan"
    )


class MedicalProfile(Base):
    """Field-level encrypted medical background per family profile."""

    __tablename__ = "medical_profiles"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    profile_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("family_profiles.id", ondelete="CASCADE"), unique=True, index=True
    )
    user_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True
    )
    blood_group_enc: Mapped[str | None] = mapped_column(Text, nullable=True)
    allergies_enc: Mapped[str | None] = mapped_column(Text, nullable=True)
    chronic_conditions_enc: Mapped[str | None] = mapped_column(Text, nullable=True)
    current_medicines_enc: Mapped[str | None] = mapped_column(Text, nullable=True)
    past_surgeries_enc: Mapped[str | None] = mapped_column(Text, nullable=True)
    emergency_notes_enc: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )

    profile: Mapped[FamilyProfile] = relationship(back_populates="medical_profile")


class EmergencyContact(Base):
    """Prioritized emergency contact with validated E.164 phone and notification channel."""

    __tablename__ = "emergency_contacts"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True
    )
    profile_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("family_profiles.id", ondelete="CASCADE"), nullable=True, index=True
    )
    name: Mapped[str] = mapped_column(String(100))
    relation: Mapped[str] = mapped_column(String(50), default="family")
    phone_e164: Mapped[str] = mapped_column(String(20))
    priority_order: Mapped[int] = mapped_column(Integer, default=1)
    preferred_channel: Mapped[str] = mapped_column(String(20), default="sms")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    user: Mapped[User | None] = relationship(back_populates="contacts")


class ConsentRecord(Base):
    """Explicit DPDP consent tracking record."""

    __tablename__ = "consent_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True
    )
    profile_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("family_profiles.id", ondelete="CASCADE"), nullable=True, index=True
    )
    consent_type: Mapped[str] = mapped_column(String(64), index=True)
    granted: Mapped[bool] = mapped_column(Boolean, default=True)
    policy_version: Mapped[str] = mapped_column(String(40), default="2026-01-dpdp")
    ip_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    granted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    user: Mapped[User | None] = relationship(back_populates="consents")


class AuditLog(Base):
    """Privacy-safe access audit trail (actor + action + resource metadata, never health text)."""

    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    actor_user_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    action: Mapped[str] = mapped_column(String(64), index=True)
    resource_type: Mapped[str] = mapped_column(String(64))
    resource_id: Mapped[str] = mapped_column(String(64))
    ip_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class EmergencyEvent(Base):
    """Safety audit log for triggered emergency flows (no raw symptom text stored)."""

    __tablename__ = "emergency_events"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    session_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    trigger_reason: Mapped[str] = mapped_column(String(120), default="red_flag")
    region: Mapped[str] = mapped_column(String(16), default="IN")
    cancelled: Mapped[bool] = mapped_column(Boolean, default=False)
    contacts_notified_count: Mapped[int] = mapped_column(Integer, default=0)
    ambulance_requested: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Doctor(Base):
    """Doctors directory (seeded clearly-marked DEMO doctors + real pluggable clinicians)."""

    __tablename__ = "doctors"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(120), index=True)
    specialization: Mapped[str] = mapped_column(String(80), index=True)
    languages: Mapped[list[str]] = mapped_column(JSON, default=list)
    fee_inr: Mapped[int] = mapped_column(Integer, default=500)
    clinic_name: Mapped[str] = mapped_column(String(140))
    city: Mapped[str] = mapped_column(String(64), index=True)
    pincode: Mapped[str] = mapped_column(String(16), default="110001")
    address: Mapped[str] = mapped_column(String(240), default="")
    lat: Mapped[float] = mapped_column(Float)
    lng: Mapped[float] = mapped_column(Float)
    rating: Mapped[float | None] = mapped_column(Float, nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=True)
    doctor_email: Mapped[str | None] = mapped_column(String(160), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    slots: Mapped[list["DoctorSlot"]] = relationship(
        back_populates="doctor", cascade="all, delete-orphan", order_by="DoctorSlot.slot_start"
    )
    appointments: Mapped[list["Appointment"]] = relationship(back_populates="doctor")


class DoctorSlot(Base):
    """Bookable appointment slot with optimistic version counter preventing double booking."""

    __tablename__ = "doctor_slots"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    doctor_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("doctors.id", ondelete="CASCADE"), index=True
    )
    slot_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    slot_end: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    is_booked: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    version: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    doctor: Mapped[Doctor] = relationship(back_populates="slots")


class Appointment(Base):
    """Patient appointment booking with consent-gated triage summary & checklist."""

    __tablename__ = "appointments"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    profile_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("family_profiles.id", ondelete="SET NULL"), nullable=True
    )
    doctor_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("doctors.id", ondelete="CASCADE"), index=True
    )
    slot_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("doctor_slots.id", ondelete="CASCADE"), index=True
    )
    session_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    patient_name: Mapped[str] = mapped_column(String(120))
    patient_phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    share_triage_summary: Mapped[bool] = mapped_column(Boolean, default=False)
    share_medical_profile: Mapped[bool] = mapped_column(Boolean, default=False)
    triage_summary_snapshot: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    medical_profile_snapshot: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    what_to_carry_checklist: Mapped[list[str]] = mapped_column(JSON, default=list)
    suggested_questions: Mapped[list[str]] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(24), default="confirmed", index=True)
    confirmation_channel: Mapped[str] = mapped_column(String(20), default="sms")
    confirmation_detail: Mapped[str] = mapped_column(String(240), default="")
    reminder_24h_status: Mapped[str] = mapped_column(String(80), default="scheduled (1 day before)")
    reminder_2h_status: Mapped[str] = mapped_column(String(80), default="scheduled (2 hours before)")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )

    doctor: Mapped[Doctor] = relationship(back_populates="appointments")


class Feedback(Base):
    """User feedback on triage clarity and helpfulness."""

    __tablename__ = "feedback"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("triage_sessions.id", ondelete="CASCADE"), index=True
    )
    rating: Mapped[int] = mapped_column(Integer)
    helpful: Mapped[bool] = mapped_column(Boolean, default=True)
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    session: Mapped[TriageSession] = relationship(back_populates="feedback_items")
