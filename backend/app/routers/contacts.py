"""Emergency contacts CRUD endpoints with strict E.164 validation."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.db.models import EmergencyContact, FamilyProfile, User
from app.models.schemas import (
    EmergencyContactCreate,
    EmergencyContactResponse,
    EmergencyContactUpdate,
)
from app.services.audit import record_audit_event
from app.services.security import get_current_user, normalize_e164
from app.utils.rate_limit import enforce_rate_limit

router = APIRouter(
    prefix="/api/contacts",
    tags=["contacts"],
    dependencies=[Depends(enforce_rate_limit)],
)


def _to_schema(contact: EmergencyContact) -> EmergencyContactResponse:
    return EmergencyContactResponse(
        id=contact.id,
        profile_id=contact.profile_id,
        name=contact.name,
        relation=contact.relation,
        phone_e164=contact.phone_e164,
        priority_order=contact.priority_order,
        preferred_channel=contact.preferred_channel,
        created_at=contact.created_at,
    )


@router.get("", response_model=list[EmergencyContactResponse])
def list_contacts(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[EmergencyContactResponse]:
    """List prioritized emergency contacts for the authenticated account."""
    rows = list(
        db.scalars(
            select(EmergencyContact)
            .where(EmergencyContact.user_id == current_user.id)
            .order_by(EmergencyContact.priority_order.asc(), EmergencyContact.created_at.asc())
        )
    )
    return [_to_schema(row) for row in rows]


@router.post("", response_model=EmergencyContactResponse, status_code=status.HTTP_201_CREATED)
def create_contact(
    payload: EmergencyContactCreate,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> EmergencyContactResponse:
    """Create a validated E.164 emergency contact."""
    try:
        phone_e164 = normalize_e164(payload.phone_e164)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc

    if payload.profile_id:
        profile = db.get(FamilyProfile, payload.profile_id)
        if profile is None or profile.owner_user_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Referenced family profile not found.",
            )

    contact = EmergencyContact(
        id=str(uuid.uuid4()),
        user_id=current_user.id,
        profile_id=payload.profile_id,
        name=payload.name.strip(),
        relation=payload.relation.strip(),
        phone_e164=phone_e164,
        priority_order=payload.priority_order,
        preferred_channel=payload.preferred_channel,
    )
    db.add(contact)
    db.flush()
    record_audit_event(
        db,
        actor_user_id=current_user.id,
        action="contact.create",
        resource_type="emergency_contact",
        resource_id=contact.id,
        request=request,
    )
    db.commit()
    db.refresh(contact)
    return _to_schema(contact)


@router.put("/{contact_id}", response_model=EmergencyContactResponse)
def update_contact(
    contact_id: str,
    payload: EmergencyContactUpdate,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> EmergencyContactResponse:
    """Update an existing emergency contact owned by the current user."""
    contact = db.get(EmergencyContact, contact_id)
    if contact is None or contact.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Emergency contact not found.",
        )

    if payload.name is not None:
        contact.name = payload.name.strip()
    if payload.relation is not None:
        contact.relation = payload.relation.strip()
    if payload.phone_e164 is not None:
        try:
            contact.phone_e164 = normalize_e164(payload.phone_e164)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=str(exc),
            ) from exc
    if payload.priority_order is not None:
        contact.priority_order = payload.priority_order
    if payload.preferred_channel is not None:
        contact.preferred_channel = payload.preferred_channel

    record_audit_event(
        db,
        actor_user_id=current_user.id,
        action="contact.update",
        resource_type="emergency_contact",
        resource_id=contact.id,
        request=request,
    )
    db.commit()
    db.refresh(contact)
    return _to_schema(contact)


@router.delete("/{contact_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_contact(
    contact_id: str,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    """Delete an emergency contact owned by the current user."""
    contact = db.get(EmergencyContact, contact_id)
    if contact is None or contact.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Emergency contact not found.",
        )

    record_audit_event(
        db,
        actor_user_id=current_user.id,
        action="contact.delete",
        resource_type="emergency_contact",
        resource_id=contact_id,
        request=request,
    )
    db.delete(contact)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
