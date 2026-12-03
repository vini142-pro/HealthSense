"""Symptom timeline check-in endpoints for tracking recovery or worsening trends."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.db.models import SymptomCheckIn, TriageSession
from app.models.schemas import CheckInCreate, CheckInItem, TimelineResponse
from app.utils.rate_limit import enforce_rate_limit

router = APIRouter(
    prefix="/api/timeline",
    tags=["timeline"],
    dependencies=[Depends(enforce_rate_limit)],
)


def _compute_trend(rows: list[SymptomCheckIn]) -> tuple[str, str | None]:
    if len(rows) < 2:
        return "insufficient_data", None
    first = rows[0].severity_score
    last = rows[-1].severity_score
    delta = last - first

    if delta >= 2 or (rows[-1].status_note == "worsening" and last >= 6):
        return (
            "worsening",
            "Symptoms appear to be worsening over time. Consider scheduling a prompt doctor evaluation or seeking urgent care if severe.",
        )
    if delta <= -2 or (rows[-1].status_note == "improving" and delta <= 0):
        return "improving", None
    return "stable", None


def _build_response(session_id: str, rows: list[SymptomCheckIn]) -> TimelineResponse:
    trend, alert = _compute_trend(rows)
    items = [
        CheckInItem(
            id=row.id,
            session_id=row.session_id,
            day_label=row.day_label,
            severity_score=row.severity_score,
            temperature_f=row.temperature_f,
            status_note=row.status_note,
            created_at=row.created_at,
        )
        for row in rows
    ]
    return TimelineResponse(
        session_id=session_id,
        trend=trend,  # type: ignore[arg-type]
        trend_alert=alert,
        checkins=items,
    )


@router.get("/{session_id}/checkins", response_model=TimelineResponse)
def get_timeline(session_id: str, db: Session = Depends(get_db)) -> TimelineResponse:
    """Return recorded daily check-ins and computed severity trend for a session."""
    session = db.get(TriageSession, session_id)
    if session is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Triage session not found.")
    rows = list(
        db.scalars(
            select(SymptomCheckIn)
            .where(SymptomCheckIn.session_id == session_id)
            .order_by(SymptomCheckIn.created_at.asc(), SymptomCheckIn.id.asc())
        )
    )
    return _build_response(session_id, rows)


@router.post("/{session_id}/checkins", response_model=TimelineResponse, status_code=status.HTTP_201_CREATED)
def add_checkin(
    session_id: str,
    payload: CheckInCreate,
    db: Session = Depends(get_db),
) -> TimelineResponse:
    """Record a daily symptom check-in and recompute the longitudinal trend."""
    session = db.get(TriageSession, session_id)
    if session is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Triage session not found.")

    entry = SymptomCheckIn(
        session_id=session_id,
        day_label=payload.day_label.strip(),
        severity_score=payload.severity_score,
        temperature_f=payload.temperature_f,
        status_note=payload.status_note,
    )
    db.add(entry)
    db.commit()

    rows = list(
        db.scalars(
            select(SymptomCheckIn)
            .where(SymptomCheckIn.session_id == session_id)
            .order_by(SymptomCheckIn.created_at.asc(), SymptomCheckIn.id.asc())
        )
    )
    return _build_response(session_id, rows)
