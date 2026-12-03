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


class FamilyProfile(Base):
    """Saved family member profile (age & existing conditions) for faster triage."""

    __tablename__ = "family_profiles"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    label: Mapped[str] = mapped_column(String(80))
    relationship_type: Mapped[str] = mapped_column(String(40), default="self")
    age: Mapped[int | None] = mapped_column(Integer, nullable=True)
    existing_conditions: Mapped[list[str]] = mapped_column(JSON, default=list)
    allergies: Mapped[list[str]] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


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
