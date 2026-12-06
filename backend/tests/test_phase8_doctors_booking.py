"""Tests for Phase 8: 32+ seeded DEMO doctors, Haversine & filter sorting,
triage->specialist mapping, urgency ER-first handling, atomic double-booking prevention,
reschedule/cancel, consent-gated attachments, checklists, and Doctor Dashboard.
"""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.services.doctor_seed import DEMO_DOCTOR_DEFAULT_PASSWORD
from app.services.safety_guard import SafetyGuard


def test_seeded_demo_doctors_filters_haversine_and_specialist_mapping(client: TestClient) -> None:
    # 1. Default directory lists 32 DEMO doctors + separate non-bookable clinics
    res = client.get("/api/doctors?city=Mumbai")
    assert res.status_code == 200
    data = res.json()
    assert data["nearby_clinics_label"] == "Nearby clinics (not bookable)"
    assert len(data["nearby_clinics"]) == 3

    all_docs = client.get("/api/doctors").json()["doctors"]
    assert len(all_docs) >= 30
    assert all(d["is_demo"] is True for d in all_docs)

    # Distance sorting with Mumbai city fallback
    mumbai_docs = data["doctors"]
    assert len(mumbai_docs) >= 5
    distances = [d["distance_km"] for d in mumbai_docs]
    assert all(dist is not None for dist in distances)
    assert distances == sorted(distances)

    # Filters: specialty + language + max_fee + available_today
    filtered = client.get(
        "/api/doctors?specialty=General%20Physician&language=Hindi&max_fee=600&available_today=true"
    ).json()["doctors"]
    assert len(filtered) >= 1
    assert all(d["fee_inr"] <= 600 and d["available_today"] is True for d in filtered)
    assert all("Hindi" in d["languages"] for d in filtered)

    # Triage -> Specialist mapping + Urgent ER-first check
    derm = client.get("/api/doctors?symptoms=skin%20rash%20and%20itching").json()
    assert derm["recommended_specialties"][0] == "Dermatologist"

    cardio_urgent = client.get(
        "/api/doctors?symptoms=chest%20tightness&urgency=urgent_care_now"
    ).json()
    assert cardio_urgent["recommended_specialties"][0] == "Cardiologist"
    assert cardio_urgent["urgent_er_first"] is True
    assert "Emergency Room" in (cardio_urgent["urgent_er_notice"] or "")
    assert len(cardio_urgent["er_hospitals"]) == 3


def test_booking_double_book_guard_reschedule_cancel_checklist_and_doctor_dashboard(
    client: TestClient,
) -> None:
    # 1. Patient registers, creates medical profile, and runs a quick triage session
    reg = client.post(
        "/api/auth/register",
        json={
            "email": "patient8@example.com",
            "password": "StrongPassword123!",
            "full_name": "Neha Kapoor",
            "phone": "+919876500001",
        },
    )
    assert reg.status_code == 201
    p_headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    profile_id = client.get("/api/profiles", headers=p_headers).json()[0]["id"]

    client.put(
        f"/api/profiles/{profile_id}/medical",
        headers=p_headers,
        json={
            "blood_group": "AB+",
            "allergies": ["Sulfa"],
            "chronic_conditions": ["asthma"],
            "current_medicines": ["Budesonide inhaler"],
            "consent_granted": True,
        },
    )

    triage_start = client.post(
        "/api/triage/start",
        headers=p_headers,
        json={"symptom_text": "Mild fever and cough for 2 days", "profile_id": profile_id},
    )
    assert triage_start.status_code == 200
    session_id = triage_start.json()["session_id"]

    # Answer follow-up questions cleanly to get completed result
    followups = triage_start.json()["follow_up_questions"]
    answers = {
        q["id"]: (q["options"][0] if q.get("options") else "No")
        for q in followups
    }
    ans_resp = client.post(
        "/api/triage/answer",
        headers=p_headers,
        json={"session_id": session_id, "answers": answers},
    ).json()
    while ans_resp["status"] == "needs_followup":
        next_answers = {
            q["id"]: (q["options"][0] if q.get("options") else "No")
            for q in ans_resp["follow_up_questions"]
        }
        ans_resp = client.post(
            "/api/triage/answer",
            headers=p_headers,
            json={"session_id": session_id, "answers": next_answers},
        ).json()
    assert ans_resp["status"] == "completed"

    # 2. Pick Dr. Ananya Sharma [DEMO] (demo-doc-01) slots
    docs = client.get("/api/doctors?city=Delhi").json()["doctors"]
    target_doc = next(d for d in docs if d["id"] == "demo-doc-01")
    slot_1 = target_doc["slots"][0]["id"]
    slot_2 = target_doc["slots"][1]["id"]

    # 3. Book slot_1 WITH explicit consent to attach triage + medical profile
    book1 = client.post(
        "/api/appointments",
        headers=p_headers,
        json={
            "doctor_id": target_doc["id"],
            "slot_id": slot_1,
            "patient_name": "Neha Kapoor",
            "patient_phone": "+919876500001",
            "profile_id": profile_id,
            "session_id": session_id,
            "share_triage_summary": True,
            "share_medical_profile": True,
            "confirmation_channel": "whatsapp",
        },
    )
    assert book1.status_code == 201
    b1 = book1.json()
    assert b1["status"] == "confirmed"
    assert b1["triage_summary_attached"] is True
    assert b1["medical_profile_attached"] is True
    assert "1 day before" in b1["reminder_24h_status"] or "<24h" in b1["reminder_24h_status"]
    assert 3 <= len(b1["suggested_questions"]) <= 5
    assert len(b1["what_to_carry_checklist"]) >= 4

    # Verify SafetyGuard clean on What-to-Carry & Suggested Questions (no medicine prescriptions!)
    guard = SafetyGuard()
    combined_advice = " ".join(b1["what_to_carry_checklist"] + b1["suggested_questions"])
    assert guard.inspect_text(combined_advice).passed

    # 4. Double booking the exact same slot MUST fail with 409 Conflict
    double_book = client.post(
        "/api/appointments",
        json={
            "doctor_id": target_doc["id"],
            "slot_id": slot_1,
            "patient_name": "Another Patient",
            "share_triage_summary": False,
            "share_medical_profile": False,
            "confirmation_channel": "sms",
        },
    )
    assert double_book.status_code == 409

    # 5. Book slot_2 WITHOUT consent -> check Doctor Dashboard hides snapshots when consent is false
    book2 = client.post(
        "/api/appointments",
        headers=p_headers,
        json={
            "doctor_id": target_doc["id"],
            "slot_id": slot_2,
            "patient_name": "Private Patient",
            "profile_id": profile_id,
            "session_id": session_id,
            "share_triage_summary": False,
            "share_medical_profile": False,
            "confirmation_channel": "sms",
        },
    )
    assert book2.status_code == 201

    # 6. Doctor logs into Doctor Dashboard and inspects appointments
    doc_login = client.post(
        "/api/doctors/login",
        json={
            "email": "dr.ananya@demo.healthsense.local",
            "password": DEMO_DOCTOR_DEFAULT_PASSWORD,
        },
    )
    assert doc_login.status_code == 200
    d_headers = {"Authorization": f"Bearer {doc_login.json()['access_token']}"}
    dash = client.get("/api/doctors/dashboard/appointments", headers=d_headers)
    assert dash.status_code == 200
    dash_rows = dash.json()

    neha_row = next(r for r in dash_rows if r["patient_name"] == "Neha Kapoor")
    assert neha_row["triage_summary_snapshot"] is not None
    assert neha_row["medical_profile_snapshot"]["blood_group"] == "AB+"

    priv_row = next(r for r in dash_rows if r["patient_name"] == "Private Patient")
    assert priv_row["triage_summary_snapshot"] is None
    assert priv_row["medical_profile_snapshot"] is None

    # 7. Reschedule and Cancel lifecycle frees slots back to directory
    slot_3 = target_doc["slots"][2]["id"]
    resched = client.patch(
        f"/api/appointments/{b1['id']}/reschedule",
        headers=p_headers,
        json={"new_slot_id": slot_3},
    )
    assert resched.status_code == 200
    assert resched.json()["status"] == "rescheduled"
    assert resched.json()["slot_id"] == slot_3

    cancelled = client.post(f"/api/appointments/{b1['id']}/cancel", headers=p_headers)
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"

    # Freed slot_3 can now be booked again
    rebook = client.post(
        "/api/appointments",
        json={
            "doctor_id": target_doc["id"],
            "slot_id": slot_3,
            "patient_name": "Rebooked Patient",
            "share_triage_summary": False,
            "share_medical_profile": False,
            "confirmation_channel": "email",
        },
    )
    assert rebook.status_code == 201
