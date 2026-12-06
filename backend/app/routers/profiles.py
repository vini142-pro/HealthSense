"""Family profile and encrypted medical profile CRUD router."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db.database import get_db
from app.db.models import ConsentRecord, FamilyProfile, MedicalProfile, User
from app.models.schemas import (
    FamilyProfileCreate,
    FamilyProfileResponse,
    MedicalProfileResponse,
    MedicalProfileUpdate,
)
from app.services.audit import record_audit_event
from app.services.encryption import (
    decrypt_json_list,
    decrypt_text,
    encrypt_json_list,
    encrypt_text,
)
from app.services.security import get_client_ip, get_current_user, get_optional_user, hash_ip
from app.utils.rate_limit import enforce_rate_limit

router = APIRouter(
    prefix="/api/profiles",
    tags=["profiles"],
    dependencies=[Depends(enforce_rate_limit)],
)


def _to_schema(profile: FamilyProfile, has_medical_profile: bool = False) -> FamilyProfileResponse:
    return FamilyProfileResponse(
        id=profile.id,
        owner_user_id=profile.owner_user_id,
        label=profile.label,
        relationship_type=profile.relationship_type,
        age=profile.age,
        existing_conditions=list(profile.existing_conditions or []),
        allergies=list(profile.allergies or []),
        has_medical_profile=has_medical_profile,
        created_at=profile.created_at,
    )


def _has_medical_consent(db: Session, user_id: str) -> bool:
    latest = db.scalar(
        select(ConsentRecord)
        .where(
            ConsentRecord.user_id == user_id,
            ConsentRecord.consent_type == "medical_data_storage",
        )
        .order_by(ConsentRecord.granted_at.desc(), ConsentRecord.id.desc())
        .limit(1)
    )
    return bool(latest and latest.granted)


def _verify_profile_access(db: Session, profile_id: str, user: User) -> FamilyProfile:
    profile = db.get(FamilyProfile, profile_id)
    if profile is None or profile.owner_user_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Profile not found.",
        )
    return profile


@router.get("", response_model=list[FamilyProfileResponse])
def list_profiles(
    current_user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
) -> list[FamilyProfileResponse]:
    """List saved family profiles (scoped to user when authenticated)."""
    if current_user is not None:
        rows = list(
            db.scalars(
                select(FamilyProfile)
                .where(FamilyProfile.owner_user_id == current_user.id)
                .order_by(FamilyProfile.created_at.asc())
            )
        )
    else:
        rows = list(
            db.scalars(
                select(FamilyProfile)
                .where(FamilyProfile.owner_user_id.is_(None))
                .order_by(FamilyProfile.created_at.asc())
            )
        )

    med_profile_ids = {
        row.profile_id
        for row in db.scalars(
            select(MedicalProfile).where(MedicalProfile.profile_id.in_([r.id for r in rows]))
        )
    } if rows else set()

    return [_to_schema(row, has_medical_profile=(row.id in med_profile_ids)) for row in rows]


@router.post("", response_model=FamilyProfileResponse, status_code=status.HTTP_201_CREATED)
def create_profile(
    payload: FamilyProfileCreate,
    request: Request,
    current_user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
) -> FamilyProfileResponse:
    """Create a family member profile (linked to owner account when authenticated)."""
    profile = FamilyProfile(
        id=str(uuid.uuid4()),
        owner_user_id=current_user.id if current_user is not None else None,
        label=payload.label.strip(),
        relationship_type=payload.relationship_type,
        age=payload.age,
        existing_conditions=[c.strip() for c in payload.existing_conditions if c.strip()],
        allergies=[a.strip() for a in payload.allergies if a.strip()],
    )
    db.add(profile)
    db.flush()
    if current_user is not None:
        record_audit_event(
            db,
            actor_user_id=current_user.id,
            action="profile.create",
            resource_type="family_profile",
            resource_id=profile.id,
            request=request,
        )
    db.commit()
    db.refresh(profile)
    return _to_schema(profile, has_medical_profile=False)


@router.delete("/{profile_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_profile(
    profile_id: str,
    request: Request,
    current_user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
) -> Response:
    """Delete a saved family profile owned by the caller."""
    profile = db.get(FamilyProfile, profile_id)
    if profile is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Profile not found.")
    if current_user is not None:
        if profile.owner_user_id != current_user.id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Profile not found.")
        record_audit_event(
            db,
            actor_user_id=current_user.id,
            action="profile.delete",
            resource_type="family_profile",
            resource_id=profile_id,
            request=request,
        )
    elif profile.owner_user_id is not None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Profile not found.")

    db.delete(profile)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{profile_id}/medical", response_model=MedicalProfileResponse)
def get_medical_profile(
    profile_id: str,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MedicalProfileResponse:
    """Decrypt and return the medical profile for an owned family profile."""
    _verify_profile_access(db, profile_id, current_user)
    med = db.scalar(select(MedicalProfile).where(MedicalProfile.profile_id == profile_id))

    record_audit_event(
        db,
        actor_user_id=current_user.id,
        action="medical_profile.read",
        resource_type="medical_profile",
        resource_id=profile_id,
        request=request,
    )
    db.commit()

    if med is None:
        return MedicalProfileResponse(profile_id=profile_id)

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


@router.put("/{profile_id}/medical", response_model=MedicalProfileResponse)
def upsert_medical_profile(
    profile_id: str,
    payload: MedicalProfileUpdate,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MedicalProfileResponse:
    """Encrypt with Fernet and store medical profile after explicit consent."""
    _verify_profile_access(db, profile_id, current_user)
    settings = get_settings()

    if payload.consent_granted:
        db.add(
            ConsentRecord(
                user_id=current_user.id,
                profile_id=profile_id,
                consent_type="medical_data_storage",
                granted=True,
                policy_version=settings.privacy_policy_version,
                ip_hash=hash_ip(get_client_ip(request)),
            )
        )
        db.flush()
    elif not _has_medical_consent(db, current_user.id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Explicit consent is required before saving medical records.",
        )

    med = db.scalar(select(MedicalProfile).where(MedicalProfile.profile_id == profile_id))
    if med is None:
        med = MedicalProfile(
            id=str(uuid.uuid4()),
            profile_id=profile_id,
            user_id=current_user.id,
        )
        db.add(med)

    med.blood_group_enc = encrypt_text(payload.blood_group)
    med.allergies_enc = encrypt_json_list(payload.allergies)
    med.chronic_conditions_enc = encrypt_json_list(payload.chronic_conditions)
    med.current_medicines_enc = encrypt_json_list(payload.current_medicines)
    med.past_surgeries_enc = encrypt_json_list(payload.past_surgeries)
    med.emergency_notes_enc = encrypt_text(payload.emergency_notes)

    record_audit_event(
        db,
        actor_user_id=current_user.id,
        action="medical_profile.write",
        resource_type="medical_profile",
        resource_id=profile_id,
        request=request,
    )
    db.commit()
    db.refresh(med)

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
