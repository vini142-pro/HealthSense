"""Tests for Phase 6: Auth (JWT + OTP), caregiver family profiles, Fernet encryption,
E.164 emergency contacts, DPDP consent, audit logs, export/delete, and triage pre-fill.
"""

from __future__ import annotations

import io
import logging

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.db.models import AuditLog, MedicalProfile, TriageSession, User
from app.utils.logging import get_logger, log_event


def _register_and_auth_headers(client: TestClient, email: str = "caregiver@example.com") -> tuple[dict[str, str], str]:
    resp = client.post(
        "/api/auth/register",
        json={
            "email": email,
            "password": "StrongPassword123!",
            "full_name": "Asha Verma",
            "phone": "+919876543210",
        },
    )
    assert resp.status_code == 201, resp.text
    data = resp.json()
    return {"Authorization": f"Bearer {data['access_token']}"}, data["user"]["id"]


def test_email_password_and_otp_auth_flow(client: TestClient) -> None:
    headers, user_id = _register_and_auth_headers(client, "asha@example.com")

    me_resp = client.get("/api/auth/me", headers=headers)
    assert me_resp.status_code == 200
    assert me_resp.json()["id"] == user_id
    assert me_resp.json()["full_name"] == "Asha Verma"

    login_resp = client.post(
        "/api/auth/login",
        json={"email": "asha@example.com", "password": "StrongPassword123!"},
    )
    assert login_resp.status_code == 200
    assert login_resp.json()["access_token"]

    bad_login = client.post(
        "/api/auth/login",
        json={"email": "asha@example.com", "password": "wrong"},
    )
    assert bad_login.status_code == 401

    # OTP flow with mock phone number
    otp_req = client.post(
        "/api/auth/otp/request",
        json={"target": "+919811112233", "full_name": "Ramesh Kumar"},
    )
    assert otp_req.status_code == 200
    challenge = otp_req.json()
    assert challenge["dev_otp_hint"] == "123456"

    otp_verify = client.post(
        "/api/auth/otp/verify",
        json={
            "challenge_id": challenge["challenge_id"],
            "target": "+919811112233",
            "otp_code": "123456",
        },
    )
    assert otp_verify.status_code == 200
    assert otp_verify.json()["user"]["phone"] == "+919811112233"
    assert otp_verify.json()["user"]["full_name"] == "Ramesh Kumar"


def test_medical_profile_requires_consent_and_encrypts_at_rest(
    client: TestClient,
    test_db: sessionmaker[Session],
) -> None:
    headers, user_id = _register_and_auth_headers(client)

    # Create a caregiver parent profile
    prof_resp = client.post(
        "/api/profiles",
        headers=headers,
        json={
            "label": "Mother (Senior)",
            "relationship_type": "parent",
            "age": 68,
            "existing_conditions": [],
            "allergies": [],
        },
    )
    assert prof_resp.status_code == 201
    profile_id = prof_resp.json()["id"]

    # Attempt to save medical profile WITHOUT consent -> 403
    blocked = client.put(
        f"/api/profiles/{profile_id}/medical",
        headers=headers,
        json={
            "blood_group": "O+",
            "allergies": ["Penicillin"],
            "chronic_conditions": ["diabetes", "hypertension"],
            "current_medicines": ["Metformin 500mg"],
            "past_surgeries": ["Cataract 2021"],
            "emergency_notes": "Lives alone on 2nd floor",
            "consent_granted": False,
        },
    )
    assert blocked.status_code == 403

    # Grant explicit consent and save
    saved = client.put(
        f"/api/profiles/{profile_id}/medical",
        headers=headers,
        json={
            "blood_group": "O+",
            "allergies": ["Penicillin"],
            "chronic_conditions": ["diabetes", "hypertension"],
            "current_medicines": ["Metformin 500mg"],
            "past_surgeries": ["Cataract 2021"],
            "emergency_notes": "Lives alone on 2nd floor",
            "consent_granted": True,
        },
    )
    assert saved.status_code == 200
    body = saved.json()
    assert body["blood_group"] == "O+"
    assert body["current_medicines"] == ["Metformin 500mg"]
    assert "never recommends medicines" in body["medicines_notice"].lower()

    # Verify raw database row is Fernet ciphertext (no plaintext leakage at rest)
    with test_db() as db:
        raw_med = db.scalar(select(MedicalProfile).where(MedicalProfile.profile_id == profile_id))
        assert raw_med is not None
        assert raw_med.blood_group_enc and "O+" not in raw_med.blood_group_enc
        assert raw_med.allergies_enc and "Penicillin" not in raw_med.allergies_enc
        assert raw_med.chronic_conditions_enc and "diabetes" not in raw_med.chronic_conditions_enc
        assert raw_med.current_medicines_enc and "Metformin" not in raw_med.current_medicines_enc
        assert raw_med.emergency_notes_enc and "2nd floor" not in raw_med.emergency_notes_enc

    # Read decrypted medical profile and verify audit log recorded both write + read
    fetched = client.get(f"/api/profiles/{profile_id}/medical", headers=headers)
    assert fetched.status_code == 200
    assert fetched.json()["past_surgeries"] == ["Cataract 2021"]

    audits = client.get("/api/privacy/audit-logs", headers=headers)
    assert audits.status_code == 200
    actions = [item["action"] for item in audits.json()]
    assert "medical_profile.write" in actions
    assert "medical_profile.read" in actions

    # Ensure triage auto-populates age + encrypted chronic_conditions when profile_id is passed
    triage_resp = client.post(
        "/api/triage/start",
        headers=headers,
        json={
            "symptom_text": "Mild fever since yesterday evening",
            "profile_id": profile_id,
        },
    )
    assert triage_resp.status_code == 200
    extracted = triage_resp.json()["extracted_symptoms"]
    assert extracted["age"] == 68
    assert "diabetes" in [c.lower() for c in extracted["existing_conditions"]]


def test_emergency_contacts_e164_validation_and_priority(client: TestClient) -> None:
    headers, _ = _register_and_auth_headers(client, "contacts@example.com")

    invalid = client.post(
        "/api/contacts",
        headers=headers,
        json={
            "name": "Local Contact",
            "relation": "brother",
            "phone_e164": "9876543210",
            "priority_order": 1,
            "preferred_channel": "sms",
        },
    )
    assert invalid.status_code == 422

    c2 = client.post(
        "/api/contacts",
        headers=headers,
        json={
            "name": "Sister Priya",
            "relation": "sister",
            "phone_e164": "+919822223344",
            "priority_order": 2,
            "preferred_channel": "whatsapp",
        },
    )
    c1 = client.post(
        "/api/contacts",
        headers=headers,
        json={
            "name": "Dr. Neighbour",
            "relation": "neighbor",
            "phone_e164": "+14155550199",
            "priority_order": 1,
            "preferred_channel": "call",
        },
    )
    assert c2.status_code == 201
    assert c1.status_code == 201

    listed = client.get("/api/contacts", headers=headers).json()
    assert [c["name"] for c in listed] == ["Dr. Neighbour", "Sister Priya"]


def test_dpdp_export_delete_and_no_plaintext_medical_logs(
    client: TestClient,
    test_db: sessionmaker[Session],
) -> None:
    headers, user_id = _register_and_auth_headers(client, "dpdp@example.com")

    # Verify structured logger redacts medical/auth fields
    log_buffer = io.StringIO()
    test_logger = get_logger("healthsense.phase6_test")
    handler = logging.StreamHandler(log_buffer)
    handler.setFormatter(test_logger.handlers[0].formatter)
    test_logger.addHandler(handler)
    try:
        log_event(
            test_logger,
            logging.INFO,
            "test_redaction",
            password="SecretPassword!",
            otp_code="654321",
            current_medicines=["Atorvastatin 10mg"],
            allergies=["Sulfa"],
        )
        logged_output = log_buffer.getvalue()
        assert "SecretPassword!" not in logged_output
        assert "654321" not in logged_output
        assert "Atorvastatin" not in logged_output
        assert "Sulfa" not in logged_output
    finally:
        test_logger.removeHandler(handler)

    prof_id = client.get("/api/profiles", headers=headers).json()[0]["id"]
    client.put(
        f"/api/profiles/{prof_id}/medical",
        headers=headers,
        json={
            "blood_group": "A+",
            "allergies": ["Peanuts"],
            "chronic_conditions": ["asthma"],
            "current_medicines": ["Salbutamol inhaler"],
            "consent_granted": True,
        },
    )
    client.post(
        "/api/triage/start",
        headers=headers,
        json={"symptom_text": "Mild cough since morning", "profile_id": prof_id},
    )

    export_resp = client.get("/api/privacy/export", headers=headers)
    assert export_resp.status_code == 200
    bundle = export_resp.json()
    assert bundle["user"]["email"] == "dpdp@example.com"
    assert bundle["medical_profiles"][0]["blood_group"] == "A+"
    assert bundle["triage_sessions_count"] == 1

    # Delete account (right to erasure)
    del_resp = client.delete("/api/privacy/account", headers=headers)
    assert del_resp.status_code == 204

    with test_db() as db:
        assert db.get(User, user_id) is None
        assert db.scalar(select(MedicalProfile).where(MedicalProfile.user_id == user_id)) is None
        assert db.scalar(select(TriageSession).where(TriageSession.user_id == user_id)) is None
        assert db.scalar(select(AuditLog).where(AuditLog.actor_user_id == user_id)) is None

    # Old token is now rejected
    assert client.get("/api/auth/me", headers=headers).status_code == 401
