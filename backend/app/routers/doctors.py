"""Doctors directory search, triage->specialist mapping, and Doctor Dashboard endpoints."""

from __future__ import annotations

import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.db.database import get_db
from app.db.models import Appointment, Doctor, DoctorSlot, TriageSession, User
from app.models.schemas import (
    DoctorAuthResponse,
    DoctorDashboardAppointment,
    DoctorDirectoryResponse,
    DoctorListItem,
    DoctorLoginRequest,
    DoctorSlotItem,
    NearbyHospitalItem,
)
from app.services.audit import record_audit_event
from app.services.doctor_mapping import map_triage_to_specialties, resolve_reference_coords
from app.services.doctor_seed import ensure_demo_doctors_seeded
from app.services.emergency_providers import get_places_provider, haversine_km
from app.services.security import create_access_token, get_current_user, verify_password
from app.utils.logging import get_logger, log_event
from app.utils.rate_limit import enforce_rate_limit

router = APIRouter(
    prefix="/api/doctors",
    tags=["doctors"],
    dependencies=[Depends(enforce_rate_limit)],
)

logger = get_logger("healthsense.doctors")


def _serialize_doctor(
    doctor: Doctor,
    *,
    ref_lat: float | None,
    ref_lng: float | None,
    now_utc: datetime,
) -> DoctorListItem:
    end_of_today_utc = now_utc.replace(hour=23, minute=59, second=59, microsecond=999999)
    upcoming_slots = [
        slot
        for slot in (doctor.slots or [])
        if not slot.is_booked
        and (slot.slot_start.replace(tzinfo=timezone.utc) if slot.slot_start.tzinfo is None else slot.slot_start)
        >= now_utc
    ]
    available_today = any(
        (s.slot_start.replace(tzinfo=timezone.utc) if s.slot_start.tzinfo is None else s.slot_start)
        <= end_of_today_utc
        for s in upcoming_slots
    )
    next_slot = upcoming_slots[0].slot_start if upcoming_slots else None
    dist = (
        haversine_km(ref_lat, ref_lng, doctor.lat, doctor.lng)
        if ref_lat is not None and ref_lng is not None
        else None
    )

    return DoctorListItem(
        id=doctor.id,
        name=doctor.name,
        specialization=doctor.specialization,
        languages=list(doctor.languages or []),
        fee_inr=doctor.fee_inr,
        clinic_name=doctor.clinic_name,
        city=doctor.city,
        pincode=doctor.pincode,
        address=doctor.address,
        lat=doctor.lat,
        lng=doctor.lng,
        rating=doctor.rating,
        is_demo=doctor.is_demo,
        distance_km=dist,
        available_today=available_today,
        next_available_slot=next_slot,
        slots=[
            DoctorSlotItem(
                id=s.id,
                slot_start=s.slot_start,
                slot_end=s.slot_end,
                is_booked=s.is_booked,
            )
            for s in upcoming_slots
        ],
    )


@router.get("", response_model=DoctorDirectoryResponse)
def list_doctors(
    specialty: str | None = Query(default=None, max_length=80),
    language: str | None = Query(default=None, max_length=40),
    city: str | None = Query(default=None, max_length=64),
    pincode: str | None = Query(default=None, max_length=16),
    lat: float | None = Query(default=None, ge=-90.0, le=90.0),
    lng: float | None = Query(default=None, ge=-180.0, le=180.0),
    max_distance_km: float | None = Query(default=None, ge=1.0, le=2000.0),
    max_fee: int | None = Query(default=None, ge=0, le=20000),
    available_today: bool = Query(default=False),
    session_id: str | None = Query(default=None, max_length=64),
    urgency: str | None = Query(default=None, max_length=32),
    symptoms: str | None = Query(default=None, max_length=300),
    age: int | None = Query(default=None, ge=0, le=120),
    db: Session = Depends(get_db),
) -> DoctorDirectoryResponse:
    """List nearby DEMO doctors sorted by Haversine distance then availability, plus nearby clinics."""
    ensure_demo_doctors_seeded(db)

    effective_urgency = (urgency or "").strip().lower()
    symptom_blob = symptoms or ""
    protocols: list[str] = []
    effective_age = age

    if session_id:
        session = db.get(TriageSession, session_id)
        if session is not None:
            symptom_blob = f"{symptom_blob} {session.initial_text or ''} {session.normalized_text or ''}".strip()
            ext = session.extracted_symptoms or {}
            if isinstance(ext, dict):
                protocols = [str(p) for p in ext.get("matched_protocols", [])]
                if effective_age is None and ext.get("age") is not None:
                    effective_age = int(ext["age"])
            res = session.result_payload or {}
            if session.is_emergency:
                effective_urgency = "urgent_care_now"
            elif isinstance(res, dict) and res.get("urgency"):
                effective_urgency = str(res["urgency"]).lower()

    recommended = map_triage_to_specialties(
        symptom_text=symptom_blob,
        protocols=protocols,
        age=effective_age,
    )
    urgent_er_first = effective_urgency in ("urgent_care_now", "emergency")
    urgent_notice = (
        "Urgent symptoms detected — visit the nearest Hospital / Emergency Room first rather than waiting for a scheduled outpatient slot."
        if urgent_er_first
        else None
    )

    ref_lat, ref_lng = resolve_reference_coords(
        lat=lat,
        lng=lng,
        city=city,
        pincode=pincode,
    )
    now_utc = datetime.now(timezone.utc)

    rows = list(
        db.scalars(
            select(Doctor)
            .options(selectinload(Doctor.slots))
            .order_by(Doctor.id.asc())
        )
    )

    items: list[DoctorListItem] = []
    for doc in rows:
        item = _serialize_doctor(doc, ref_lat=ref_lat, ref_lng=ref_lng, now_utc=now_utc)
        if specialty and specialty.strip().lower() not in item.specialization.lower():
            continue
        if language and not any(language.strip().lower() == l.lower() for l in item.languages):
            continue
        if city and item.city.lower() != city.strip().lower():
            continue
        if max_fee is not None and item.fee_inr > max_fee:
            continue
        if available_today and not item.available_today:
            continue
        if max_distance_km is not None and item.distance_km is not None and item.distance_km > max_distance_km:
            continue
        items.append(item)

    far_future = datetime.max.replace(tzinfo=timezone.utc)
    items.sort(
        key=lambda d: (
            d.distance_km if d.distance_km is not None else 99999.0,
            not d.available_today,
            (
                d.next_available_slot.replace(tzinfo=timezone.utc)
                if d.next_available_slot and d.next_available_slot.tzinfo is None
                else (d.next_available_slot or far_future)
            ),
            d.fee_inr,
        )
    )

    # Pull non-bookable nearby hospitals/clinics via pluggable PlacesProvider
    places = get_places_provider().find_nearest_er(
        lat=ref_lat,
        lng=ref_lng,
        region="IN",
        limit=3,
    )
    clinic_items = [
        NearbyHospitalItem(
            name=p.name,
            address=p.address,
            phone=p.phone,
            distance_km=p.distance_km,
            directions_url=p.directions_url,
            has_emergency=p.has_emergency,
            source=p.source,
            is_demo=p.is_demo,
        )
        for p in places
    ]

    return DoctorDirectoryResponse(
        recommended_specialties=recommended,
        urgent_er_first=urgent_er_first,
        urgent_er_notice=urgent_notice,
        er_hospitals=clinic_items if urgent_er_first else [],
        doctors=items,
        nearby_clinics=clinic_items,
        nearby_clinics_label="Nearby clinics (not bookable)",
    )


@router.post("/login", response_model=DoctorAuthResponse)
def doctor_login(
    payload: DoctorLoginRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> DoctorAuthResponse:
    """Authenticate a doctor account to view the Doctor Dashboard."""
    ensure_demo_doctors_seeded(db)
    email = payload.email.strip().lower()
    user = db.scalar(select(User).where(User.email == email))
    if (
        user is None
        or user.role != "doctor"
        or not user.doctor_id
        or not verify_password(payload.password, user.password_hash)
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid doctor credentials.",
        )

    doctor = db.scalar(
        select(Doctor).options(selectinload(Doctor.slots)).where(Doctor.id == user.doctor_id)
    )
    if doctor is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Doctor profile not found.")

    record_audit_event(
        db,
        actor_user_id=user.id,
        action="doctor.login",
        resource_type="doctor",
        resource_id=doctor.id,
        request=request,
    )
    db.commit()
    log_event(logger, logging.INFO, "doctor_logged_in", doctor_id=doctor.id)

    token = create_access_token(user)
    return DoctorAuthResponse(
        access_token=token,
        doctor=_serialize_doctor(
            doctor,
            ref_lat=None,
            ref_lng=None,
            now_utc=datetime.now(timezone.utc),
        ),
    )


@router.get("/dashboard/appointments", response_model=list[DoctorDashboardAppointment])
def get_doctor_dashboard_appointments(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[DoctorDashboardAppointment]:
    """List upcoming appointments for the logged-in doctor, honoring patient consent toggles."""
    if current_user.role != "doctor" or not current_user.doctor_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Doctor account privileges required.",
        )

    rows = list(
        db.scalars(
            select(Appointment)
            .where(
                Appointment.doctor_id == current_user.doctor_id,
                Appointment.status.in_(["confirmed", "rescheduled"]),
            )
            .order_by(Appointment.created_at.desc())
        )
    )

    slot_map = {
        s.id: s
        for s in db.scalars(
            select(DoctorSlot).where(DoctorSlot.doctor_id == current_user.doctor_id)
        )
    }

    result: list[DoctorDashboardAppointment] = []
    for appt in rows:
        slot = slot_map.get(appt.slot_id)
        if slot is None:
            continue
        triage_snap = appt.triage_summary_snapshot if appt.share_triage_summary else None
        med_snap = appt.medical_profile_snapshot if appt.share_medical_profile else None
        if appt.share_triage_summary and appt.share_medical_profile:
            consent_note = "Patient consented to share triage summary and encrypted medical profile."
        elif appt.share_triage_summary:
            consent_note = "Patient consented to share triage summary only."
        elif appt.share_medical_profile:
            consent_note = "Patient consented to share medical profile only."
        else:
            consent_note = "Patient did not attach triage or medical records."

        result.append(
            DoctorDashboardAppointment(
                id=appt.id,
                slot_start=slot.slot_start,
                slot_end=slot.slot_end,
                patient_name=appt.patient_name,
                status=appt.status,
                triage_summary_snapshot=triage_snap,
                medical_profile_snapshot=med_snap,
                consent_note=consent_note,
            )
        )

    result.sort(key=lambda a: a.slot_start)
    return result
