"""Transactional appointment booking, rescheduling, cancellation, checklists, and reminders."""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.db.models import (
    Appointment,
    Doctor,
    DoctorSlot,
    FamilyProfile,
    MedicalProfile,
    TriageSession,
    User,
)
from app.models.schemas import (
    AppointmentItemResponse,
    AppointmentRescheduleRequest,
    BookingCreateRequest,
)
from app.services.audit import record_audit_event
from app.services.doctor_mapping import build_suggested_questions, build_what_to_carry_checklist
from app.services.emergency_providers import get_notification_provider
from app.services.encryption import decrypt_json_list, decrypt_text
from app.services.security import get_optional_user, normalize_e164
from app.utils.logging import get_logger, log_event
from app.utils.rate_limit import enforce_rate_limit

router = APIRouter(
    prefix="/api/appointments",
    tags=["appointments"],
    dependencies=[Depends(enforce_rate_limit)],
)

logger = get_logger("healthsense.appointments")


def _compute_reminder_statuses(slot_start: datetime) -> tuple[str, str]:
    now = datetime.now(timezone.utc)
    start_utc = slot_start.replace(tzinfo=timezone.utc) if slot_start.tzinfo is None else slot_start
    hours_until = (start_utc - now).total_seconds() / 3600.0
    rem_24h = "scheduled (1 day before)" if hours_until > 24 else "immediate (<24h to visit)"
    rem_2h = "scheduled (2 hours before)" if hours_until > 2 else "immediate (<2h to visit)"
    return rem_24h, rem_2h


def _to_response(appt: Appointment, doctor: Doctor, slot: DoctorSlot) -> AppointmentItemResponse:
    return AppointmentItemResponse(
        id=appt.id,
        doctor_id=doctor.id,
        doctor_name=doctor.name,
        doctor_specialization=doctor.specialization,
        clinic_name=doctor.clinic_name,
        is_demo_doctor=doctor.is_demo,
        slot_id=slot.id,
        slot_start=slot.slot_start,
        slot_end=slot.slot_end,
        patient_name=appt.patient_name,
        status=appt.status,
        share_triage_summary=appt.share_triage_summary,
        share_medical_profile=appt.share_medical_profile,
        confirmation_channel=appt.confirmation_channel,
        confirmation_detail=appt.confirmation_detail,
        reminder_24h_status=appt.reminder_24h_status,
        reminder_2h_status=appt.reminder_2h_status,
        what_to_carry_checklist=list(appt.what_to_carry_checklist or []),
        suggested_questions=list(appt.suggested_questions or []),
        triage_summary_attached=bool(appt.share_triage_summary and appt.triage_summary_snapshot),
        medical_profile_attached=bool(appt.share_medical_profile and appt.medical_profile_snapshot),
        created_at=appt.created_at,
    )


@router.get("", response_model=list[AppointmentItemResponse])
def list_appointments(
    session_id: str | None = Query(default=None, max_length=64),
    ids: str | None = Query(default=None, max_length=500),
    current_user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
) -> list[AppointmentItemResponse]:
    """List appointments for the authenticated user (or scoped session/IDs for guests)."""
    if current_user is not None:
        appts = list(
            db.scalars(
                select(Appointment)
                .where(Appointment.user_id == current_user.id)
                .order_by(Appointment.created_at.desc())
            )
        )
    elif session_id:
        appts = list(
            db.scalars(
                select(Appointment)
                .where(Appointment.user_id.is_(None), Appointment.session_id == session_id)
                .order_by(Appointment.created_at.desc())
            )
        )
    elif ids:
        id_list = [part.strip() for part in ids.split(",") if part.strip()]
        appts = list(
            db.scalars(
                select(Appointment)
                .where(Appointment.user_id.is_(None), Appointment.id.in_(id_list))
                .order_by(Appointment.created_at.desc())
            )
        )
    else:
        return []

    out: list[AppointmentItemResponse] = []
    for appt in appts:
        doc = db.get(Doctor, appt.doctor_id)
        slot = db.get(DoctorSlot, appt.slot_id)
        if doc and slot:
            out.append(_to_response(appt, doc, slot))
    return out


@router.post("", response_model=AppointmentItemResponse, status_code=status.HTTP_201_CREATED)
def book_appointment(
    payload: BookingCreateRequest,
    request: Request,
    current_user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
) -> AppointmentItemResponse:
    """Atomically book an available slot (prevents double booking) with consent-gated attachments."""
    doctor = db.get(Doctor, payload.doctor_id)
    if doctor is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Doctor not found.")

    slot = db.get(DoctorSlot, payload.slot_id)
    if slot is None or slot.doctor_id != doctor.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Slot not found for doctor.")

    # Atomic conditional update prevents concurrent double booking cleanly
    booking_update = db.execute(
        update(DoctorSlot)
        .where(
            DoctorSlot.id == payload.slot_id,
            DoctorSlot.doctor_id == doctor.id,
            DoctorSlot.is_booked.is_(False),
        )
        .values(is_booked=True, version=DoctorSlot.version + 1)
    )
    if booking_update.rowcount != 1:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This time slot has already been booked. Please pick another slot.",
        )

    triage_snapshot: dict | None = None
    chief_symptoms: list[str] = []
    if payload.session_id:
        session = db.get(TriageSession, payload.session_id)
        if session is not None and isinstance(session.result_payload, dict):
            doc_summary = session.result_payload.get("doctor_summary")
            if isinstance(doc_summary, dict):
                chief_symptoms = [str(s) for s in doc_summary.get("chief_symptoms", [])]
                if payload.share_triage_summary:
                    triage_snapshot = doc_summary

    medical_snapshot: dict | None = None
    has_current_medicines = False
    if payload.share_medical_profile and payload.profile_id and current_user is not None:
        profile = db.get(FamilyProfile, payload.profile_id)
        if profile is not None and profile.owner_user_id == current_user.id:
            med = db.scalar(
                select(MedicalProfile).where(MedicalProfile.profile_id == profile.id)
            )
            if med is not None:
                meds_list = decrypt_json_list(med.current_medicines_enc)
                has_current_medicines = len(meds_list) > 0
                medical_snapshot = {
                    "blood_group": decrypt_text(med.blood_group_enc),
                    "allergies": decrypt_json_list(med.allergies_enc),
                    "chronic_conditions": decrypt_json_list(med.chronic_conditions_enc),
                    "current_medicines": meds_list,
                    "past_surgeries": decrypt_json_list(med.past_surgeries_enc),
                }

    checklist = build_what_to_carry_checklist(
        specialization=doctor.specialization,
        chief_symptoms=chief_symptoms,
        has_current_medicines=has_current_medicines,
    )
    questions = build_suggested_questions(
        specialization=doctor.specialization,
        chief_symptoms=chief_symptoms,
    )

    notifier = get_notification_provider()
    formatted_time = slot.slot_start.strftime("%Y-%m-%d %H:%M UTC")
    confirm_msg = (
        f"Appointment confirmed with {doctor.name} ({doctor.clinic_name}) at {formatted_time}."
    )
    target_phone: str | None = None
    if payload.patient_phone and payload.patient_phone.strip():
        try:
            target_phone = normalize_e164(payload.patient_phone)
        except ValueError:
            target_phone = None

    if payload.confirmation_channel in ("sms", "whatsapp") and target_phone:
        dispatch = notifier.send_alert(
            to_e164=target_phone,
            channel=payload.confirmation_channel,
            message=confirm_msg,
        )
        confirm_detail = dispatch.detail
    else:
        confirm_detail = f"Mock {payload.confirmation_channel.upper()} confirmation queued cleanly."

    rem_24h, rem_2h = _compute_reminder_statuses(slot.slot_start)

    appt = Appointment(
        id=str(uuid.uuid4()),
        user_id=current_user.id if current_user is not None else None,
        profile_id=payload.profile_id if current_user is not None else None,
        doctor_id=doctor.id,
        slot_id=slot.id,
        session_id=payload.session_id,
        patient_name=payload.patient_name.strip(),
        patient_phone=target_phone,
        share_triage_summary=payload.share_triage_summary,
        share_medical_profile=payload.share_medical_profile,
        triage_summary_snapshot=triage_snapshot if payload.share_triage_summary else None,
        medical_profile_snapshot=medical_snapshot if payload.share_medical_profile else None,
        what_to_carry_checklist=checklist,
        suggested_questions=questions,
        status="confirmed",
        confirmation_channel=payload.confirmation_channel,
        confirmation_detail=confirm_detail,
        reminder_24h_status=rem_24h,
        reminder_2h_status=rem_2h,
    )
    db.add(appt)
    if current_user is not None:
        record_audit_event(
            db,
            actor_user_id=current_user.id,
            action="appointment.create",
            resource_type="appointment",
            resource_id=appt.id,
            request=request,
        )
    db.commit()
    db.refresh(appt)
    db.refresh(slot)

    log_event(
        logger,
        logging.INFO,
        "appointment_booked",
        appointment_id=appt.id,
        doctor_id=doctor.id,
        share_triage=payload.share_triage_summary,
        share_medical=payload.share_medical_profile,
    )
    return _to_response(appt, doctor, slot)


@router.patch("/{appointment_id}/reschedule", response_model=AppointmentItemResponse)
def reschedule_appointment(
    appointment_id: str,
    payload: AppointmentRescheduleRequest,
    request: Request,
    current_user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
) -> AppointmentItemResponse:
    """Atomically switch an existing appointment to a new available slot."""
    appt = db.get(Appointment, appointment_id)
    if appt is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Appointment not found.")
    if appt.user_id and (current_user is None or appt.user_id != current_user.id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Appointment not found.")
    if appt.status == "cancelled":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cancelled appointments cannot be rescheduled.",
        )

    new_slot = db.get(DoctorSlot, payload.new_slot_id)
    if new_slot is None or new_slot.doctor_id != appt.doctor_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Target slot not found.")

    lock_new = db.execute(
        update(DoctorSlot)
        .where(
            DoctorSlot.id == payload.new_slot_id,
            DoctorSlot.doctor_id == appt.doctor_id,
            DoctorSlot.is_booked.is_(False),
        )
        .values(is_booked=True, version=DoctorSlot.version + 1)
    )
    if lock_new.rowcount != 1:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Requested reschedule slot has already been booked.",
        )

    # Free previous slot
    db.execute(
        update(DoctorSlot)
        .where(DoctorSlot.id == appt.slot_id)
        .values(is_booked=False, version=DoctorSlot.version + 1)
    )

    rem_24h, rem_2h = _compute_reminder_statuses(new_slot.slot_start)
    appt.slot_id = new_slot.id
    appt.status = "rescheduled"
    appt.reminder_24h_status = rem_24h
    appt.reminder_2h_status = rem_2h
    appt.confirmation_detail = f"Rescheduled cleanly via {appt.confirmation_channel.upper()} (mock)."

    if current_user is not None:
        record_audit_event(
            db,
            actor_user_id=current_user.id,
            action="appointment.reschedule",
            resource_type="appointment",
            resource_id=appt.id,
            request=request,
        )
    db.commit()
    db.refresh(appt)
    db.refresh(new_slot)
    doctor = db.get(Doctor, appt.doctor_id)
    assert doctor is not None
    return _to_response(appt, doctor, new_slot)


@router.post("/{appointment_id}/cancel", response_model=AppointmentItemResponse)
def cancel_appointment(
    appointment_id: str,
    request: Request,
    current_user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
) -> AppointmentItemResponse:
    """Cancel an appointment and release its slot back to available inventory."""
    appt = db.get(Appointment, appointment_id)
    if appt is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Appointment not found.")
    if appt.user_id and (current_user is None or appt.user_id != current_user.id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Appointment not found.")

    if appt.status != "cancelled":
        appt.status = "cancelled"
        appt.reminder_24h_status = "cancelled"
        appt.reminder_2h_status = "cancelled"
        db.execute(
            update(DoctorSlot)
            .where(DoctorSlot.id == appt.slot_id)
            .values(is_booked=False, version=DoctorSlot.version + 1)
        )

    if current_user is not None:
        record_audit_event(
            db,
            actor_user_id=current_user.id,
            action="appointment.cancel",
            resource_type="appointment",
            resource_id=appt.id,
            request=request,
        )
    db.commit()
    db.refresh(appt)
    doctor = db.get(Doctor, appt.doctor_id)
    slot = db.get(DoctorSlot, appt.slot_id)
    assert doctor is not None and slot is not None
    return _to_response(appt, doctor, slot)
