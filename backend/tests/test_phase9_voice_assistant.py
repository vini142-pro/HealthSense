"""Tests for Phase 9: Sehat Saathi AI voice assistant (Hindi/English/Hinglish),
one-question-at-a-time triage reuse, emergency override, voice booking confirmation,
what-to-carry, call-family, add-family, and STT error recovery.
"""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.services.safety_guard import SafetyGuard


def test_voice_unclear_recovery_and_multilang_triage(client: TestClient) -> None:
    # 1. Empty / unclear voice audio recovers gracefully
    clarify = client.post("/api/voice/chat", json={"transcript": ""}).json()
    assert clarify["assistant_name"] == "Sehat Saathi"
    assert "NOT a doctor" in clarify["disclaimer"]
    assert clarify["intent"] == "clarify"
    assert "please say that again" in clarify["reply_text"].lower()

    # 2. Hinglish symptom input -> auto-detects hinglish, asks ONLY 1 question
    t1 = client.post(
        "/api/voice/chat",
        json={"transcript": "Kal se bukhaar aur khansi hai"},
    )
    assert t1.status_code == 200
    d1 = t1.json()
    assert d1["language"] == "hinglish"
    assert d1["action"] == "ask_followup"
    assert d1["follow_up_question"] is not None
    assert "NOT a doctor" in d1["disclaimer"]
    assert SafetyGuard().inspect_text(d1["reply_text"]).passed

    # If unclear right after a hinglish turn, prompt replies in hinglish "Maaf kijiye, dobara boliye."
    clarify_hi = client.post(
        "/api/voice/chat",
        json={"transcript": " ", "conversation_id": d1["conversation_id"]},
    ).json()
    assert "Maaf kijiye, dobara boliye" in clarify_hi["reply_text"]

    # 3. Hindi Devanagari turn -> detects language="hi" and tts_locale="hi-IN"
    hi_turn = client.post(
        "/api/voice/chat",
        json={"transcript": "मुझे कल से बुखार और खांसी है"},
    ).json()
    assert hi_turn["language"] == "hi"
    assert hi_turn["tts_locale"] == "hi-IN"
    assert hi_turn["action"] == "ask_followup"


def test_voice_hindi_hinglish_emergency_detection(client: TestClient) -> None:
    for phrase in (
        "seene mein tez dard aur paseena ho raha hai",
        "सांस नहीं आ रही और सीने में दर्द है",
    ):
        res = client.post(
            "/api/voice/chat",
            json={"transcript": phrase, "emergency_number": "112"},
        )
        assert res.status_code == 200
        body = res.json()
        assert body["is_emergency"] is True
        assert body["action"] == "trigger_emergency"
        assert body["intent"] == "emergency"
        assert body["red_flag"]["is_emergency"] is True


def test_voice_booking_confirmation_checklist_call_family_and_add_family(client: TestClient) -> None:
    reg = client.post(
        "/api/auth/register",
        json={
            "email": "voiceuser@example.com",
            "password": "StrongPassword123!",
            "full_name": "Kiran Patel",
        },
    ).json()
    headers = {"Authorization": f"Bearer {reg['access_token']}"}
    client.post(
        "/api/contacts",
        headers=headers,
        json={
            "name": "Ravi Patel",
            "relation": "son",
            "phone_e164": "+919876543299",
            "priority_order": 1,
            "preferred_channel": "call",
        },
    )

    # 1. Add family member via voice intent
    add_fam = client.post(
        "/api/voice/chat",
        headers=headers,
        json={"transcript": "Add family member mother age 70"},
    ).json()
    assert add_fam["intent"] == "add_family_member"
    assert add_fam["action"] == "profile_created"
    conv_id = add_fam["conversation_id"]

    # 2. Find doctor -> proposes slot with confirmation step
    find_doc = client.post(
        "/api/voice/chat",
        headers=headers,
        json={"transcript": "Doctor dhundho", "conversation_id": conv_id, "city": "Delhi"},
    ).json()
    assert find_doc["action"] == "confirm_booking"
    assert find_doc["doctor_suggestion"] is not None

    # 3. Voice confirmation "Haan, book kar do" -> books slot atomically
    booked = client.post(
        "/api/voice/chat",
        headers=headers,
        json={"transcript": "Haan, book kar do", "conversation_id": conv_id},
    ).json()
    assert booked["action"] == "appointment_booked"
    assert booked["appointment"]["status"] == "confirmed"
    assert len(booked["checklist"]) >= 4

    # 4. Ask "What to carry"
    carry = client.post(
        "/api/voice/chat",
        headers=headers,
        json={"transcript": "Kya le jana hai", "conversation_id": conv_id},
    ).json()
    assert carry["intent"] == "what_to_carry"
    assert len(carry["checklist"]) >= 4
    assert SafetyGuard().inspect_text(" ".join(carry["checklist"])).passed

    # 5. Call family intent returns saved E.164 contact
    fam_call = client.post(
        "/api/voice/chat",
        headers=headers,
        json={"transcript": "Call family", "conversation_id": conv_id},
    ).json()
    assert fam_call["intent"] == "call_family"
    assert fam_call["contacts"][0]["phone_e164"] == "+919876543299"

    # 6. Cancel appointment via voice
    cancel = client.post(
        "/api/voice/chat",
        headers=headers,
        json={"transcript": "Cancel appointment", "conversation_id": conv_id},
    ).json()
    assert cancel["action"] == "appointment_cancelled"
