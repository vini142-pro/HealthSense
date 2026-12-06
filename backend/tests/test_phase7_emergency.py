"""Tests for Phase 7: Emergency Mode triggers, mock Twilio contact alerts,
regional numbers, top-3 ER hospitals, simulated ambulance, cancel & cooldown rate-limiting.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.db.models import EmergencyEvent


@pytest.mark.parametrize(
    "symptom_input",
    [
        "seene mein tez dard aur paseena",
        "chest pain left arm",
    ],
)
def test_emergency_inputs_trigger_fast_red_flag_and_side_effects(
    client: TestClient,
    test_db: sessionmaker[Session],
    symptom_input: str,
) -> None:
    # 1. Register caregiver user + encrypted medical profile + emergency contact
    reg = client.post(
        "/api/auth/register",
        json={
            "email": f"emg-{abs(hash(symptom_input)) % 10000}@example.com",
            "password": "StrongPassword123!",
            "full_name": "Rohan Sharma",
        },
    )
    assert reg.status_code == 201
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

    profiles = client.get("/api/profiles", headers=headers).json()
    profile_id = profiles[0]["id"]

    client.put(
        f"/api/profiles/{profile_id}/medical",
        headers=headers,
        json={
            "blood_group": "B+",
            "allergies": ["Aspirin"],
            "chronic_conditions": ["hypertension"],
            "current_medicines": ["Amlodipine 5mg"],
            "consent_granted": True,
        },
    )
    client.post(
        "/api/contacts",
        headers=headers,
        json={
            "name": "Meera Sharma",
            "relation": "spouse",
            "phone_e164": "+919876543211",
            "priority_order": 1,
            "preferred_channel": "whatsapp",
            "profile_id": profile_id,
        },
    )

    # 2. Triage start triggers immediate red-flag emergency
    triage = client.post(
        "/api/triage/start",
        headers=headers,
        json={"symptom_text": symptom_input, "profile_id": profile_id},
    )
    assert triage.status_code == 200
    triage_data = triage.json()
    assert triage_data["status"] == "emergency"
    assert triage_data["red_flag"]["is_emergency"] is True

    # 3. Trigger Emergency Mode endpoint (mock NotificationProvider + MockPlacesProvider)
    rule_ids = ",".join(r["rule_id"] for r in triage_data["red_flag"]["matched_rules"]) or "red_flag"
    emg = client.post(
        "/api/emergency/trigger",
        headers=headers,
        json={
            "session_id": triage_data["session_id"],
            "profile_id": profile_id,
            "trigger_reason": rule_ids,
            "region": "IN",
            "lat": 28.5672,
            "lng": 77.2100,
            "notify_contacts": True,
        },
    )
    assert emg.status_code == 200
    emg_data = emg.json()
    assert emg_data["region"] == "IN"
    assert emg_data["primary_number"] == "112"
    assert emg_data["ambulance_number"] == "108"
    assert emg_data["rate_limited"] is False
    assert len(emg_data["hospitals"]) == 3
    assert emg_data["hospitals"][0]["distance_km"] <= emg_data["hospitals"][1]["distance_km"]
    assert "directions_url" in emg_data["hospitals"][0]

    # Contact notified with person's name, location link, blood group, allergies, conditions, medicines
    assert len(emg_data["contacts_notified"]) == 1
    notified = emg_data["contacts_notified"][0]
    assert notified["status"] == "sent_mock"
    assert notified["channel"] == "whatsapp"
    preview = notified["preview_message"]
    assert "may need urgent medical help" in preview
    assert "maps.google.com/?q=28.56720,77.21000" in preview
    assert "Blood Group: B+" in preview
    assert "Allergies: Aspirin" in preview
    assert "Conditions: hypertension" in preview
    assert "Amlodipine 5mg" in preview

    # 4. Ensure raw symptom text is NOT stored inside EmergencyEvent
    with test_db() as db:
        ev = db.scalar(select(EmergencyEvent).where(EmergencyEvent.id == emg_data["event_id"]))
        assert ev is not None
        assert symptom_input not in ev.trigger_reason
        assert ev.contacts_notified_count == 1
        assert ev.cancelled is False

    # 5. Immediate second trigger hits cooldown rate limit (does not spam contacts)
    repeat = client.post(
        "/api/emergency/trigger",
        headers=headers,
        json={
            "session_id": triage_data["session_id"],
            "trigger_reason": rule_ids,
            "region": "US",
            "notify_contacts": True,
        },
    )
    assert repeat.status_code == 200
    assert repeat.json()["primary_number"] == "911"
    assert repeat.json()["rate_limited"] is True
    assert repeat.json()["contacts_notified"] == []

    # 6. Cancel countdown updates EmergencyEvent.cancelled = True
    cancel = client.post(f"/api/emergency/{emg_data['event_id']}/cancel", headers=headers)
    assert cancel.status_code == 200
    assert cancel.json()["cancelled"] is True
    with test_db() as db:
        ev_after = db.get(EmergencyEvent, emg_data["event_id"])
        assert ev_after is not None and ev_after.cancelled is True

    # 7. Simulated ambulance dispatch returns clear Demo label
    amb = client.post(
        "/api/emergency/ambulance",
        json={"event_id": emg_data["event_id"], "region": "IN", "lat": 28.5672, "lng": 77.21},
    )
    assert amb.status_code == 200
    amb_data = amb.json()
    assert amb_data["is_demo"] is True
    assert amb_data["demo_badge"] == "Demo – not a real dispatch"
    assert amb_data["eta_minutes"] > 0
