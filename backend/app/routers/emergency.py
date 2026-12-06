"""Emergency Mode API endpoints: notify saved contacts, find nearest ERs, simulated ambulance."""

from __future__ import annotations

import logging
import time
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db.database import get_db
from app.db.models import EmergencyContact, EmergencyEvent, FamilyProfile, MedicalProfile, User
from app.models.schemas import (
    AmbulanceRequestPayload,
    AmbulanceRequestResponse,
    EmergencyCancelResponse,
    EmergencyTriggerRequest,
    EmergencyTriggerResponse,
    NearbyHospitalItem,
    NotifiedContactItem,
)
from app.services.audit import record_audit_event
from app.services.emergency_providers import (
    get_ambulance_provider,
    get_notification_provider,
    get_places_provider,
    resolve_region_numbers,
)
from app.services.encryption import decrypt_json_list, decrypt_text
from app.services.security import get_client_ip, get_optional_user
from app.utils.logging import get_logger, log_event
from app.utils.rate_limit import enforce_rate_limit

router = APIRouter(
    prefix="/api/emergency",
    tags=["emergency"],
    dependencies=[Depends(enforce_rate_limit)],
)

logger = get_logger("healthsense.emergency")

# Cooldown map keyed by user_id or hashed client IP -> monotonic timestamp of last contact alert
_last_alert_timestamps: dict[str, float] = {}


def reset_emergency_cooldowns() -> None:
    """Clear in-memory emergency alert cooldown timestamps (used by automated tests)."""
    _last_alert_timestamps.clear()


def _sanitize_trigger_reason(reason: str) -> str:
    """Keep only concise rule codes/category labels; never persist free-form symptom text."""
    cleaned = reason.strip()[:120]
    if not cleaned:
        return "red_flag"
    return cleaned


def _build_emergency_alert_text(
    *,
    person_name: str,
    lat: float | None,
    lng: float | None,
    medical: MedicalProfile | None,
) -> str:
    parts = [f"URGENT: {person_name} may need urgent medical help."]
    if lat is not None and lng is not None:
        parts.append(f"Live location: https://maps.google.com/?q={lat:.5f},{lng:.5f}")
    else:
        parts.append("Location permission not available yet.")

    if medical is not None:
        bg = decrypt_text(medical.blood_group_enc)
        allergies = decrypt_json_list(medical.allergies_enc)
        conditions = decrypt_json_list(medical.chronic_conditions_enc)
        medicines = decrypt_json_list(medical.current_medicines_enc)
        med_bits = []
        if bg:
            med_bits.append(f"Blood Group: {bg}")
        if allergies:
            med_bits.append(f"Allergies: {', '.join(allergies)}")
        if conditions:
            med_bits.append(f"Conditions: {', '.join(conditions)}")
        if medicines:
            med_bits.append(f"Current Medicines (reference): {', '.join(medicines)}")
        if med_bits:
            parts.append(" | ".join(med_bits))
    return " ".join(parts)


@router.post("/trigger", response_model=EmergencyTriggerResponse)
def trigger_emergency(
    payload: EmergencyTriggerRequest,
    request: Request,
    current_user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
) -> EmergencyTriggerResponse:
    """Log emergency event (no symptom text), notify contacts (rate-limited), and fetch 3 nearest ERs."""
    settings = get_settings()
    region_code, primary_number, ambulance_number = resolve_region_numbers(payload.region)

    cooldown = max(1, settings.emergency_alert_cooldown_seconds)
    cooldown_key = current_user.id if current_user is not None else (get_client_ip(request) or "anon")
    now = time.monotonic()
    last_sent = _last_alert_timestamps.get(cooldown_key)
    rate_limited = bool(last_sent is not None and (now - last_sent) < cooldown)
    remaining_seconds = int(max(0.0, cooldown - (now - last_sent))) if rate_limited and last_sent is not None else 0

    contacts_notified: list[NotifiedContactItem] = []
    if current_user is not None and payload.notify_contacts and not rate_limited:
        contacts = list(
            db.scalars(
                select(EmergencyContact)
                .where(EmergencyContact.user_id == current_user.id)
                .order_by(EmergencyContact.priority_order.asc(), EmergencyContact.created_at.asc())
            )
        )
        profile: FamilyProfile | None = None
        if payload.profile_id:
            candidate = db.get(FamilyProfile, payload.profile_id)
            if candidate and candidate.owner_user_id == current_user.id:
                profile = candidate
        if profile is None:
            profile = db.scalar(
                select(FamilyProfile)
                .where(FamilyProfile.owner_user_id == current_user.id)
                .order_by(FamilyProfile.created_at.asc())
                .limit(1)
            )

        medical = (
            db.scalar(select(MedicalProfile).where(MedicalProfile.profile_id == profile.id))
            if profile is not None
            else None
        )
        person_name = (profile.label if profile is not None else current_user.full_name) or "Family Member"
        alert_text = _build_emergency_alert_text(
            person_name=person_name,
            lat=payload.lat,
            lng=payload.lng,
            medical=medical,
        )

        notifier = get_notification_provider()
        for contact in contacts:
            dispatch = notifier.send_alert(
                to_e164=contact.phone_e164,
                channel=contact.preferred_channel,
                message=alert_text,
            )
            contacts_notified.append(
                NotifiedContactItem(
                    contact_id=contact.id,
                    name=contact.name,
                    relation=contact.relation,
                    channel=contact.preferred_channel,
                    status=dispatch.status,
                    provider=dispatch.provider,
                    detail=dispatch.detail,
                    preview_message=alert_text,
                )
            )
        if contacts_notified:
            _last_alert_timestamps[cooldown_key] = now

    places = get_places_provider().find_nearest_er(
        lat=payload.lat,
        lng=payload.lng,
        region=region_code,
        limit=3,
    )
    hospitals = [
        NearbyHospitalItem(
            name=h.name,
            address=h.address,
            phone=h.phone,
            distance_km=h.distance_km,
            directions_url=h.directions_url,
            has_emergency=h.has_emergency,
            source=h.source,
            is_demo=h.is_demo,
        )
        for h in places
    ]

    safe_reason = _sanitize_trigger_reason(payload.trigger_reason)
    event = EmergencyEvent(
        id=str(uuid.uuid4()),
        user_id=current_user.id if current_user is not None else None,
        session_id=payload.session_id,
        trigger_reason=safe_reason,
        region=region_code,
        cancelled=False,
        contacts_notified_count=len(contacts_notified),
        ambulance_requested=False,
    )
    db.add(event)
    if current_user is not None:
        record_audit_event(
            db,
            actor_user_id=current_user.id,
            action="emergency.trigger",
            resource_type="emergency_event",
            resource_id=event.id,
            request=request,
        )
    db.commit()

    log_event(
        logger,
        logging.WARNING,
        "emergency_mode_triggered",
        event_id=event.id,
        trigger_reason=safe_reason,
        region=region_code,
        contacts_notified=len(contacts_notified),
        rate_limited=rate_limited,
    )

    return EmergencyTriggerResponse(
        event_id=event.id,
        region=region_code,
        primary_number=primary_number,
        ambulance_number=ambulance_number,
        contacts_notified=contacts_notified,
        hospitals=hospitals,
        rate_limited=rate_limited,
        cooldown_seconds_remaining=remaining_seconds,
    )


@router.post("/{event_id}/cancel", response_model=EmergencyCancelResponse)
def cancel_emergency(
    event_id: str,
    request: Request,
    current_user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
) -> EmergencyCancelResponse:
    """Record that the user cancelled the emergency countdown."""
    event = db.get(EmergencyEvent, event_id)
    if event is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Emergency event not found.",
        )
    if event.user_id and (current_user is None or event.user_id != current_user.id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Emergency event not found.",
        )

    event.cancelled = True
    if current_user is not None:
        record_audit_event(
            db,
            actor_user_id=current_user.id,
            action="emergency.cancel",
            resource_type="emergency_event",
            resource_id=event_id,
            request=request,
        )
    db.commit()

    log_event(
        logger,
        logging.INFO,
        "emergency_mode_cancelled",
        event_id=event_id,
        cancelled=True,
    )
    return EmergencyCancelResponse(event_id=event_id, cancelled=True)


@router.get("/hospitals", response_model=list[NearbyHospitalItem])
def list_nearest_hospitals(
    lat: float | None = Query(default=None, ge=-90.0, le=90.0),
    lng: float | None = Query(default=None, ge=-180.0, le=180.0),
    region: str = Query(default="IN", max_length=16),
) -> list[NearbyHospitalItem]:
    """Return the 3 nearest hospitals with emergency departments."""
    places = get_places_provider().find_nearest_er(lat=lat, lng=lng, region=region, limit=3)
    return [
        NearbyHospitalItem(
            name=h.name,
            address=h.address,
            phone=h.phone,
            distance_km=h.distance_km,
            directions_url=h.directions_url,
            has_emergency=h.has_emergency,
            source=h.source,
            is_demo=h.is_demo,
        )
        for h in places
    ]


@router.post("/ambulance", response_model=AmbulanceRequestResponse)
def request_simulated_ambulance(
    payload: AmbulanceRequestPayload,
    db: Session = Depends(get_db),
) -> AmbulanceRequestResponse:
    """Simulated ambulance request clearly badged Demo – not a real dispatch."""
    dispatch = get_ambulance_provider().request_ambulance(
        lat=payload.lat,
        lng=payload.lng,
        region=payload.region,
    )
    if payload.event_id:
        event = db.get(EmergencyEvent, payload.event_id)
        if event is not None:
            event.ambulance_requested = True
            db.commit()

    log_event(
        logger,
        logging.INFO,
        "ambulance_demo_requested",
        dispatch_id=dispatch.dispatch_id,
        is_demo=dispatch.is_demo,
    )
    return AmbulanceRequestResponse(
        dispatch_id=dispatch.dispatch_id,
        is_demo=dispatch.is_demo,
        demo_badge=dispatch.demo_badge,
        eta_minutes=dispatch.eta_minutes,
        vehicle_label=dispatch.vehicle_label,
        status=dispatch.status,
        status_updates=dispatch.status_updates,
        emergency_call_number=dispatch.emergency_call_number,
    )
