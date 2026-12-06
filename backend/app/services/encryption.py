"""Field-level symmetric encryption for sensitive medical profile fields at rest."""

from __future__ import annotations

import base64
import hashlib
import json

from cryptography.fernet import Fernet, InvalidToken

from app.config import get_settings


def _get_fernet() -> Fernet:
    """Return a Fernet cipher configured via FIELD_ENCRYPTION_KEY or deterministic dev secret."""
    settings = get_settings()
    raw_key = (settings.field_encryption_key or "").strip()
    if raw_key:
        try:
            return Fernet(raw_key.encode("utf-8"))
        except Exception:
            digest = hashlib.sha256(raw_key.encode("utf-8")).digest()
            return Fernet(base64.urlsafe_b64encode(digest))

    if settings.app_env.lower() == "production":
        raise RuntimeError("FIELD_ENCRYPTION_KEY must be set in production.")

    # Stable development fallback derived from jwt_secret_key so restarts preserve dev data.
    seed = f"healthsense-dev-fernet:{settings.jwt_secret_key}".encode("utf-8")
    digest = hashlib.sha256(seed).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def encrypt_text(plaintext: str | None) -> str | None:
    """Encrypt a non-empty string into a URL-safe Fernet token string."""
    if plaintext is None:
        return None
    cleaned = plaintext.strip()
    if not cleaned:
        return None
    token = _get_fernet().encrypt(cleaned.encode("utf-8"))
    return token.decode("utf-8")


def decrypt_text(ciphertext: str | None) -> str | None:
    """Decrypt a Fernet token string back into plaintext."""
    if not ciphertext:
        return None
    try:
        plain = _get_fernet().decrypt(ciphertext.encode("utf-8"))
        return plain.decode("utf-8")
    except InvalidToken:
        return None


def encrypt_json_list(items: list[str] | None) -> str | None:
    """Encrypt a list of clean strings as an encrypted JSON array."""
    if items is None:
        return None
    cleaned = [str(item).strip() for item in items if str(item).strip()]
    if not cleaned:
        return None
    payload = json.dumps(cleaned, ensure_ascii=False)
    return encrypt_text(payload)


def decrypt_json_list(ciphertext: str | None) -> list[str]:
    """Decrypt an encrypted JSON list back into a Python list of strings."""
    plain = decrypt_text(ciphertext)
    if not plain:
        return []
    try:
        parsed = json.loads(plain)
        if isinstance(parsed, list):
            return [str(item).strip() for item in parsed if str(item).strip()]
    except json.JSONDecodeError:
        pass
    return []
