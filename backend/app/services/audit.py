"""Privacy-preserving audit logger storing metadata only (never medical payloads)."""

from __future__ import annotations

from fastapi import Request
from sqlalchemy.orm import Session

from app.db.models import AuditLog
from app.services.security import get_client_ip, hash_ip


def record_audit_event(
    db: Session,
    *,
    actor_user_id: str | None,
    action: str,
    resource_type: str,
    resource_id: str,
    request: Request | None = None,
) -> AuditLog:
    """Persist an immutable audit log record without storing any health or symptom text."""
    ip_hash = hash_ip(get_client_ip(request)) if request is not None else None
    entry = AuditLog(
        actor_user_id=actor_user_id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        ip_hash=ip_hash,
    )
    db.add(entry)
    db.flush()
    return entry
