"""Authentication, password hashing, JWT tokens, OTP helpers, and E.164 validation."""

from __future__ import annotations

import hashlib
import re
import secrets
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db.database import get_db
from app.db.models import User

E164_REGEX = re.compile(r"^\+[1-9]\d{6,14}$")

_bearer_scheme = HTTPBearer(auto_error=False)


def normalize_e164(phone: str) -> str:
    """Validate and normalize a phone number to strict E.164 format (+country+number)."""
    cleaned = re.sub(r"[\s\-().]", "", phone.strip())
    if not E164_REGEX.match(cleaned):
        raise ValueError(
            "Phone number must be in E.164 format (e.g. +919876543210 or +14155552671)."
        )
    return cleaned


def is_valid_e164(phone: str) -> bool:
    """Return True when phone strictly matches E.164 format."""
    return bool(E164_REGEX.match(re.sub(r"[\s\-().]", "", phone.strip())))


def hash_password(password: str) -> str:
    """Hash a password using bcrypt."""
    salt = bcrypt.gensalt(rounds=10)
    return bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")


def verify_password(password: str, password_hash: str | None) -> bool:
    """Verify a plaintext password against a stored bcrypt hash."""
    if not password_hash:
        return False
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        return False


def hash_otp(target: str, code: str) -> str:
    """Compute keyed SHA-256 digest of an OTP challenge."""
    settings = get_settings()
    raw = f"{settings.jwt_secret_key}:{target.strip().lower()}:{code.strip()}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def generate_otp_code(use_mock: bool) -> str:
    """Return deterministic OTP code in mock mode, or secure 6-digit code in live mode."""
    if use_mock:
        return "123456"
    return f"{secrets.randbelow(900000) + 100000}"


def hash_ip(ip_address: str | None) -> str | None:
    """One-way salted hash for client IPs stored in audit/consent logs."""
    if not ip_address:
        return None
    settings = get_settings()
    raw = f"{settings.jwt_secret_key}:ip:{ip_address}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]


def get_client_ip(request: Request) -> str | None:
    """Extract client IP address from request headers or socket."""
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else None


def create_access_token(user: User) -> str:
    """Issue a signed JWT access token for an authenticated user."""
    settings = get_settings()
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user.id,
        "role": user.role,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=settings.jwt_expire_minutes)).timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> dict | None:
    """Decode and validate a JWT access token."""
    settings = get_settings()
    try:
        return jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
        )
    except jwt.PyJWTError:
        return None


def get_optional_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    db: Session = Depends(get_db),
) -> User | None:
    """Return authenticated User when a valid Bearer token is present, otherwise None (Guest)."""
    if credentials is None or not credentials.credentials:
        return None
    payload = decode_access_token(credentials.credentials)
    if not payload or not payload.get("sub"):
        return None
    user = db.get(User, str(payload["sub"]))
    if user is None or not user.is_active:
        return None
    return user


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """Require a valid Bearer JWT and return the active User."""
    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
        )
    payload = decode_access_token(credentials.credentials)
    if not payload or not payload.get("sub"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token.",
        )
    user = db.get(User, str(payload["sub"]))
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account not found or inactive.",
        )
    return user
