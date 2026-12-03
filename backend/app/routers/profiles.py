"""Family profile CRUD router."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.db.models import FamilyProfile
from app.models.schemas import FamilyProfileCreate, FamilyProfileResponse
from app.utils.rate_limit import enforce_rate_limit

router = APIRouter(
    prefix="/api/profiles",
    tags=["profiles"],
    dependencies=[Depends(enforce_rate_limit)],
)


def _to_schema(profile: FamilyProfile) -> FamilyProfileResponse:
    return FamilyProfileResponse(
        id=profile.id,
        label=profile.label,
        relationship_type=profile.relationship_type,
        age=profile.age,
        existing_conditions=list(profile.existing_conditions or []),
        allergies=list(profile.allergies or []),
        created_at=profile.created_at,
    )


@router.get("", response_model=list[FamilyProfileResponse])
def list_profiles(db: Session = Depends(get_db)) -> list[FamilyProfileResponse]:
    """List saved family profiles."""
    rows = list(db.scalars(select(FamilyProfile).order_by(FamilyProfile.created_at.asc())))
    return [_to_schema(row) for row in rows]


@router.post("", response_model=FamilyProfileResponse, status_code=status.HTTP_201_CREATED)
def create_profile(
    payload: FamilyProfileCreate,
    db: Session = Depends(get_db),
) -> FamilyProfileResponse:
    """Create a family member profile."""
    profile = FamilyProfile(
        id=str(uuid.uuid4()),
        label=payload.label.strip(),
        relationship_type=payload.relationship_type,
        age=payload.age,
        existing_conditions=[c.strip() for c in payload.existing_conditions if c.strip()],
        allergies=[a.strip() for a in payload.allergies if a.strip()],
    )
    db.add(profile)
    db.commit()
    db.refresh(profile)
    return _to_schema(profile)


@router.delete("/{profile_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_profile(profile_id: str, db: Session = Depends(get_db)) -> Response:
    """Delete a saved family profile."""
    profile = db.get(FamilyProfile, profile_id)
    if profile is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Profile not found.")
    db.delete(profile)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
