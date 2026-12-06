"""DPDP privacy endpoints: explicit consent, audit logs, data export, and account deletion."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db.database import get_db
from app.db.models import (
    AuditLog,
    ConsentRecord,
    EmergencyContact,
    FamilyProfile,
    MedicalProfile,
    TriageSession,
    User,
)
from app.models.schemas import (
    AuditLogResponse,
    ConsentRecordResponse,
    ConsentRequest,
    DataExportResponse,
    EmergencyContactResponse,
    FamilyProfileResponse,
    MedicalProfileResponse,
    UserAccountResponse,
)
from app.services.audit import record_audit_event
from app.services.encryption import decrypt_json_list, decrypt_text
from app.services.security import get_client_ip, get_current_user, hash_ip
from app.utils.rate_limit import enforce_rate_limit

router = APIRouter(
    prefix="/api/privacy",
    tags=["privacy"],
    dependencies=[Depends(enforce_rate_limit)],
)


def _medical_to_response(profile_id: str, med: MedicalProfile) -> MedicalProfileResponse:
    return MedicalProfileResponse(
        profile_id=profile_id,
        blood_group=decrypt_text(med.blood_group_enc),
        allergies=decrypt_json_list(med.allergies_enc),
        chronic_conditions=decrypt_json_list(med.chronic_conditions_enc),
        current_medicines=decrypt_json_list(med.current_medicines_enc),
        past_surgeries=decrypt_json_list(med.past_surgeries_enc),
        emergency_notes=decrypt_text(med.emergency_notes_enc),
        encrypted_at_rest=True,
        updated_at=med.updated_at,
    )


@router.post("/consent", response_model=ConsentRecordResponse, status_code=status.HTTP_201_CREATED)
def record_consent(
    payload: ConsentRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ConsentRecordResponse:
    """Record explicit user consent under India DPDP Act guidelines."""
    settings = get_settings()
    if payload.profile_id:
        profile = db.get(FamilyProfile, payload.profile_id)
        if profile is None or profile.owner_user_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Referenced family profile not found.",
            )

    record = ConsentRecord(
        user_id=current_user.id,
        profile_id=payload.profile_id,
        consent_type=payload.consent_type,
        granted=payload.granted,
        policy_version=settings.privacy_policy_version,
        ip_hash=hash_ip(get_client_ip(request)),
    )
    db.add(record)
    db.flush()
    record_audit_event(
        db,
        actor_user_id=current_user.id,
        action=f"consent.{'grant' if payload.granted else 'revoke'}",
        resource_type="consent",
        resource_id=payload.consent_type,
        request=request,
    )
    db.commit()
    db.refresh(record)
    return ConsentRecordResponse(
        id=record.id,
        consent_type=record.consent_type,
        granted=record.granted,
        policy_version=record.policy_version,
        profile_id=record.profile_id,
        granted_at=record.granted_at,
    )


@router.get("/consent", response_model=list[ConsentRecordResponse])
def list_consents(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ConsentRecordResponse]:
    """List recorded consent decisions for the current user."""
    rows = list(
        db.scalars(
            select(ConsentRecord)
            .where(ConsentRecord.user_id == current_user.id)
            .order_by(ConsentRecord.granted_at.desc(), ConsentRecord.id.desc())
        )
    )
    return [
        ConsentRecordResponse(
            id=row.id,
            consent_type=row.consent_type,
            granted=row.granted,
            policy_version=row.policy_version,
            profile_id=row.profile_id,
            granted_at=row.granted_at,
        )
        for row in rows
    ]


@router.get("/audit-logs", response_model=list[AuditLogResponse])
def list_audit_logs(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[AuditLogResponse]:
    """Return metadata-only audit log entries for the authenticated user."""
    rows = list(
        db.scalars(
            select(AuditLog)
            .where(AuditLog.actor_user_id == current_user.id)
            .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
            .limit(100)
        )
    )
    return [
        AuditLogResponse(
            id=row.id,
            actor_user_id=row.actor_user_id,
            action=row.action,
            resource_type=row.resource_type,
            resource_id=row.resource_id,
            ip_hash=row.ip_hash,
            created_at=row.created_at,
        )
        for row in rows
    ]


@router.get("/export", response_model=DataExportResponse)
def export_my_data(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DataExportResponse:
    """Export all account, family, decrypted medical, contact, consent, and session data."""
    record_audit_event(
        db,
        actor_user_id=current_user.id,
        action="data.export",
        resource_type="user",
        resource_id=current_user.id,
        request=request,
    )
    db.commit()

    profiles = list(
        db.scalars(
            select(FamilyProfile)
            .where(FamilyProfile.owner_user_id == current_user.id)
            .order_by(FamilyProfile.created_at.asc())
        )
    )
    medical_items: list[MedicalProfileResponse] = []
    profile_schemas: list[FamilyProfileResponse] = []
    for p in profiles:
        med = db.scalar(select(MedicalProfile).where(MedicalProfile.profile_id == p.id))
        if med is not None:
            medical_items.append(_medical_to_response(p.id, med))
        profile_schemas.append(
            FamilyProfileResponse(
                id=p.id,
                owner_user_id=p.owner_user_id,
                label=p.label,
                relationship_type=p.relationship_type,
                age=p.age,
                existing_conditions=list(p.existing_conditions or []),
                allergies=list(p.allergies or []),
                has_medical_profile=med is not None,
                created_at=p.created_at,
            )
        )

    contacts = list(
        db.scalars(
            select(EmergencyContact)
            .where(EmergencyContact.user_id == current_user.id)
            .order_by(EmergencyContact.priority_order.asc())
        )
    )
    consents = list(
        db.scalars(
            select(ConsentRecord)
            .where(ConsentRecord.user_id == current_user.id)
            .order_by(ConsentRecord.granted_at.desc())
        )
    )
    sessions = list(
        db.scalars(
            select(TriageSession)
            .where(TriageSession.user_id == current_user.id)
            .order_by(TriageSession.created_at.desc())
        )
    )
    audits = list(
        db.scalars(
            select(AuditLog)
            .where(AuditLog.actor_user_id == current_user.id)
            .order_by(AuditLog.created_at.desc())
            .limit(200)
        )
    )

    return DataExportResponse(
        exported_at=datetime.now(timezone.utc),
        user=UserAccountResponse(
            id=current_user.id,
            email=current_user.email,
            phone=current_user.phone,
            full_name=current_user.full_name,
            role=current_user.role,
            created_at=current_user.created_at,
        ),
        profiles=profile_schemas,
        medical_profiles=medical_items,
        emergency_contacts=[
            EmergencyContactResponse(
                id=c.id,
                profile_id=c.profile_id,
                name=c.name,
                relation=c.relation,
                phone_e164=c.phone_e164,
                priority_order=c.priority_order,
                preferred_channel=c.preferred_channel,
                created_at=c.created_at,
            )
            for c in contacts
        ],
        consents=[
            ConsentRecordResponse(
                id=r.id,
                consent_type=r.consent_type,
                granted=r.granted,
                policy_version=r.policy_version,
                profile_id=r.profile_id,
                granted_at=r.granted_at,
            )
            for r in consents
        ],
        triage_sessions_count=len(sessions),
        triage_sessions=[
            {
                "id": s.id,
                "status": s.status,
                "is_emergency": s.is_emergency,
                "initial_text": s.initial_text,
                "answers": s.answers,
                "result": s.result_payload,
                "created_at": s.created_at.isoformat() if s.created_at else None,
            }
            for s in sessions
        ],
        audit_logs=[
            AuditLogResponse(
                id=a.id,
                actor_user_id=a.actor_user_id,
                action=a.action,
                resource_type=a.resource_type,
                resource_id=a.resource_id,
                ip_hash=a.ip_hash,
                created_at=a.created_at,
            )
            for a in audits
        ],
    )


@router.delete("/account", status_code=status.HTTP_204_NO_CONTENT)
def delete_my_account(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    """Erase the user's account and all associated personal, medical, contact, and triage data."""
    user_id = current_user.id
    db.execute(delete(TriageSession).where(TriageSession.user_id == user_id))
    db.execute(delete(AuditLog).where(AuditLog.actor_user_id == user_id))
    db.delete(current_user)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
