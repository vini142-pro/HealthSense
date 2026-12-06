"""Authentication endpoints: email+password registration/login and phone/email OTP."""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db.database import get_db
from app.db.models import FamilyProfile, OtpChallenge, User
from app.models.schemas import (
    AuthLoginRequest,
    AuthRegisterRequest,
    AuthTokenResponse,
    OtpRequest,
    OtpRequestResponse,
    OtpVerifyRequest,
    UserAccountResponse,
)
from app.services.audit import record_audit_event
from app.services.security import (
    create_access_token,
    generate_otp_code,
    get_current_user,
    hash_otp,
    hash_password,
    normalize_e164,
    verify_password,
)
from app.utils.logging import get_logger, log_event
from app.utils.rate_limit import enforce_rate_limit

router = APIRouter(
    prefix="/api/auth",
    tags=["auth"],
    dependencies=[Depends(enforce_rate_limit)],
)

logger = get_logger("healthsense.auth")


def _to_user_response(user: User) -> UserAccountResponse:
    return UserAccountResponse(
        id=user.id,
        email=user.email,
        phone=user.phone,
        full_name=user.full_name,
        role=user.role,
        created_at=user.created_at,
    )


def _create_default_self_profile(db: Session, user: User) -> FamilyProfile:
    profile = FamilyProfile(
        id=str(uuid.uuid4()),
        owner_user_id=user.id,
        label=user.full_name.strip() or "Me",
        relationship_type="self",
        age=None,
        existing_conditions=[],
        allergies=[],
    )
    db.add(profile)
    db.flush()
    return profile


def _normalize_otp_target(target: str) -> tuple[str, bool]:
    cleaned = target.strip()
    if "@" in cleaned:
        if "." not in cleaned.split("@", 1)[-1]:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Please enter a valid email address or E.164 phone number.",
            )
        return cleaned.lower(), True
    try:
        return normalize_e164(cleaned), False
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc


@router.post("/register", response_model=AuthTokenResponse, status_code=status.HTTP_201_CREATED)
def register(
    payload: AuthRegisterRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> AuthTokenResponse:
    """Register a new account with email and password plus optional E.164 phone."""
    email = payload.email.strip().lower()
    if "@" not in email or "." not in email.split("@", 1)[-1]:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Please provide a valid email address.",
        )

    phone: str | None = None
    if payload.phone and payload.phone.strip():
        try:
            phone = normalize_e164(payload.phone)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=str(exc),
            ) from exc

    if db.scalar(select(User).where(User.email == email)) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )
    if phone and db.scalar(select(User).where(User.phone == phone)) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this phone number already exists.",
        )

    user = User(
        id=str(uuid.uuid4()),
        email=email,
        phone=phone,
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        role="patient",
        is_active=True,
    )
    db.add(user)
    db.flush()
    _create_default_self_profile(db, user)
    record_audit_event(
        db,
        actor_user_id=user.id,
        action="auth.register",
        resource_type="user",
        resource_id=user.id,
        request=request,
    )
    db.commit()
    db.refresh(user)

    log_event(logger, logging.INFO, "user_registered", user_id=user.id)
    token = create_access_token(user)
    return AuthTokenResponse(access_token=token, user=_to_user_response(user))


@router.post("/login", response_model=AuthTokenResponse)
def login(
    payload: AuthLoginRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> AuthTokenResponse:
    """Authenticate an existing account with email and password."""
    email = payload.email.strip().lower()
    user = db.scalar(select(User).where(User.email == email))
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account is inactive.",
        )

    record_audit_event(
        db,
        actor_user_id=user.id,
        action="auth.login",
        resource_type="user",
        resource_id=user.id,
        request=request,
    )
    db.commit()
    log_event(logger, logging.INFO, "user_logged_in", user_id=user.id)
    token = create_access_token(user)
    return AuthTokenResponse(access_token=token, user=_to_user_response(user))


@router.post("/otp/request", response_model=OtpRequestResponse)
def request_otp(
    payload: OtpRequest,
    db: Session = Depends(get_db),
) -> OtpRequestResponse:
    """Create a 5-minute OTP challenge for E.164 phone or email sign-in."""
    settings = get_settings()
    normalized_target, _is_email = _normalize_otp_target(payload.target)
    use_mock = settings.otp_provider == "mock"
    otp_code = generate_otp_code(use_mock=use_mock)

    challenge = OtpChallenge(
        id=str(uuid.uuid4()),
        target=normalized_target,
        full_name=payload.full_name.strip() if payload.full_name and payload.full_name.strip() else None,
        code_hash=hash_otp(normalized_target, otp_code),
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=5),
        verified=False,
    )
    db.add(challenge)
    db.commit()

    log_event(logger, logging.INFO, "otp_requested", provider=settings.otp_provider)
    return OtpRequestResponse(
        challenge_id=challenge.id,
        target=normalized_target,
        provider=settings.otp_provider,
        expires_in_seconds=300,
        dev_otp_hint=otp_code if (use_mock and settings.app_env != "production") else None,
    )


@router.post("/otp/verify", response_model=AuthTokenResponse)
def verify_otp(
    payload: OtpVerifyRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> AuthTokenResponse:
    """Verify OTP challenge and issue JWT (creating account seamlessly on first sign-in)."""
    normalized_target, is_email = _normalize_otp_target(payload.target)
    challenge = db.get(OtpChallenge, payload.challenge_id)
    if challenge is None or challenge.target != normalized_target or challenge.verified:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or already used OTP challenge.",
        )

    expires_at = challenge.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at < datetime.now(timezone.utc):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="OTP challenge has expired.",
        )

    if challenge.code_hash != hash_otp(normalized_target, payload.otp_code):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect OTP code.",
        )

    challenge.verified = True
    user = (
        db.scalar(select(User).where(User.email == normalized_target))
        if is_email
        else db.scalar(select(User).where(User.phone == normalized_target))
    )
    if user is None:
        chosen_name = (
            (payload.full_name or "").strip()
            or (challenge.full_name or "").strip()
        )
        default_name = (
            chosen_name
            if chosen_name
            else (normalized_target.split("@")[0] if is_email else f"User {normalized_target[-4:]}")
        )
        user = User(
            id=str(uuid.uuid4()),
            email=normalized_target if is_email else None,
            phone=None if is_email else normalized_target,
            full_name=default_name,
            password_hash=None,
            role="patient",
            is_active=True,
        )
        db.add(user)
        db.flush()
        _create_default_self_profile(db, user)

    record_audit_event(
        db,
        actor_user_id=user.id,
        action="auth.otp_verify",
        resource_type="user",
        resource_id=user.id,
        request=request,
    )
    db.commit()
    db.refresh(user)

    log_event(logger, logging.INFO, "otp_verified", user_id=user.id)
    token = create_access_token(user)
    return AuthTokenResponse(access_token=token, user=_to_user_response(user))


@router.get("/me", response_model=UserAccountResponse)
def get_me(current_user: User = Depends(get_current_user)) -> UserAccountResponse:
    """Return the authenticated user's profile."""
    return _to_user_response(current_user)
