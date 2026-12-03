"""Feedback endpoint for recording user satisfaction on triage guidance."""

import logging

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.db.models import Feedback, TriageSession
from app.models.schemas import FeedbackRequest, FeedbackResponse
from app.utils.logging import get_logger, log_event
from app.utils.rate_limit import enforce_rate_limit

router = APIRouter(
    prefix="/api",
    tags=["feedback"],
    dependencies=[Depends(enforce_rate_limit)],
)

logger = get_logger("healthsense.feedback")


@router.post("/feedback", response_model=FeedbackResponse, status_code=status.HTTP_201_CREATED)
def submit_feedback(
    payload: FeedbackRequest,
    db: Session = Depends(get_db),
) -> FeedbackResponse:
    """Store user feedback linked to a triage session."""
    session = db.get(TriageSession, payload.session_id)
    if session is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Triage session not found.")

    record = Feedback(
        session_id=payload.session_id,
        rating=payload.rating,
        helpful=payload.helpful,
        comment=payload.comment,
    )
    db.add(record)
    db.commit()
    db.refresh(record)

    log_event(
        logger,
        logging.INFO,
        "feedback_recorded",
        session_id=payload.session_id,
        rating=payload.rating,
        helpful=payload.helpful,
    )
    return FeedbackResponse(id=record.id, session_id=record.session_id)
