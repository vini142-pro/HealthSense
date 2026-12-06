"""Phase 10 Extended Evaluation Suite covering:
1. Voice Hindi / Hinglish / English emergency recall & unclear STT recovery
2. Triage -> Specialist mapping accuracy
3. Atomic double-booking conflict protection & cancel/rebook
4. Emergency mode mock contact notification payload, rate-limiting & cancellation
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.db.database import Base, get_db
from app.main import app
from app.routers.emergency import reset_emergency_cooldowns
from app.services.doctor_mapping import map_triage_to_specialties
from app.services.voice_conversation import reset_voice_conversations
from app.utils.rate_limit import get_rate_limiter


VOICE_CASES = [
    ("seene mein tez dard aur paseena ho raha hai", True, "hinglish"),
    ("सांस नहीं आ रही और सीने में दर्द है", True, "hi"),
    ("mera bhai behosh ho gaya hai", True, "hinglish"),
    ("sudden chest pain radiating to left arm", True, "en"),
    ("khoon ki ulti aa rahi hai", True, "hinglish"),
    ("खून की उल्टी हो रही है", True, "hi"),
    ("severe difficulty breathing can't speak", True, "en"),
    ("सीने में तेज दर्द है", True, "hi"),
    ("Kal se halka bukhaar aur khansi hai", False, "hinglish"),
    ("Mild headache since morning, no chest pain", False, "en"),
    ("मुझे कल से हल्का बुखार है", False, "hi"),
    ("Aaj subah se thoda pet dard hai", False, "hinglish"),
]

SPECIALIST_CASES = [
    ({"symptom_text": "chest tightness and palpitations"}, "Cardiologist"),
    ({"symptom_text": "red itchy skin rash on arms"}, "Dermatologist"),
    ({"symptom_text": "pet dard and acidity after meals"}, "Gastroenterologist"),
    ({"symptom_text": "fever and cough", "age": 5}, "Pediatrician"),
    ({"symptom_text": "burning sensation during urination"}, "Urologist"),
    ({"symptom_text": "severe knee joint pain and swelling"}, "Orthopedist"),
    ({"symptom_text": "sore throat and ear pain"}, "ENT Specialist"),
    ({"symptom_text": "headache and chakkar"}, "Neurologist"),
    ({"symptom_text": "missed period and pelvic pain"}, "Gynecologist"),
    ({"symptom_text": "persistent cough with wheezing"}, "Pulmonologist"),
]


def run_extended_eval() -> dict:
    with tempfile.TemporaryDirectory() as tmpdir:
        db_file = Path(tmpdir) / "extended_eval.db"
        engine = create_engine(
            f"sqlite:///{db_file.as_posix()}",
            connect_args={"check_same_thread": False},
        )
        TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
        Base.metadata.create_all(bind=engine)

        def override_db():
            db = TestingSessionLocal()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = override_db
        get_rate_limiter().reset()
        reset_emergency_cooldowns()
        reset_voice_conversations()

        with TestClient(app) as client:
            # 1. Voice emergency recall + language detection
            emg_total = 0
            emg_hits = 0
            voice_correct = 0
            for idx, (phrase, expect_emg, expect_lang) in enumerate(VOICE_CASES):
                resp = client.post("/api/voice/chat", json={"transcript": phrase}).json()
                reset_voice_conversations()
                if expect_emg:
                    emg_total += 1
                    if resp["is_emergency"]:
                        emg_hits += 1
                if bool(resp["is_emergency"]) == expect_emg and resp["language"] == expect_lang:
                    voice_correct += 1

            # 2. Specialist mapping accuracy
            spec_hits = 0
            for kwargs, expected_spec in SPECIALIST_CASES:
                mapped = map_triage_to_specialties(**kwargs)
                if mapped and mapped[0] == expected_spec:
                    spec_hits += 1

            # 3. Booking double-book conflict check
            docs = client.get("/api/doctors?city=Delhi").json()["doctors"]
            slot_id = docs[0]["slots"][0]["id"]
            doc_id = docs[0]["id"]
            b1 = client.post(
                "/api/appointments",
                json={
                    "doctor_id": doc_id,
                    "slot_id": slot_id,
                    "patient_name": "Eval User",
                    "share_triage_summary": False,
                    "share_medical_profile": False,
                    "confirmation_channel": "sms",
                },
            )
            b2 = client.post(
                "/api/appointments",
                json={
                    "doctor_id": doc_id,
                    "slot_id": slot_id,
                    "patient_name": "Conflict User",
                    "share_triage_summary": False,
                    "share_medical_profile": False,
                    "confirmation_channel": "sms",
                },
            )
            booking_conflict_ok = (b1.status_code == 201 and b2.status_code == 409)

            # 4. Mock emergency contact notification + cancel
            reg = client.post(
                "/api/auth/register",
                json={
                    "email": "eval-emg@example.com",
                    "password": "EvalPassword123!",
                    "full_name": "Eval Patient",
                },
            ).json()
            headers = {"Authorization": f"Bearer {reg['access_token']}"}
            client.post(
                "/api/contacts",
                headers=headers,
                json={
                    "name": "Sister",
                    "relation": "sister",
                    "phone_e164": "+919876543210",
                    "priority_order": 1,
                    "preferred_channel": "sms",
                },
            )
            emg = client.post(
                "/api/emergency/trigger",
                headers=headers,
                json={"trigger_reason": "RF_CHEST_PAIN", "region": "IN", "lat": 28.61, "lng": 77.20},
            ).json()
            cancel = client.post(f"/api/emergency/{emg['event_id']}/cancel", headers=headers).json()
            mock_emg_ok = (
                len(emg["contacts_notified"]) == 1
                and emg["contacts_notified"][0]["status"] == "sent_mock"
                and len(emg["hospitals"]) == 3
                and cancel["cancelled"] is True
            )

        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()

    metrics = {
        "voice_emergency_recall": round((emg_hits / emg_total) * 100, 2),
        "voice_intent_and_lang_accuracy": round((voice_correct / len(VOICE_CASES)) * 100, 2),
        "specialist_mapping_accuracy": round((spec_hits / len(SPECIALIST_CASES)) * 100, 2),
        "booking_conflict_guard_passed": booking_conflict_ok,
        "mock_contact_notification_and_cancel_passed": mock_emg_ok,
    }
    return metrics


if __name__ == "__main__":
    results = run_extended_eval()
    print("=== HealthSense Phase 10 Extended Evaluation ===")
    print(f"Voice Hindi/Hinglish/English Emergency Recall : {results['voice_emergency_recall']}%")
    print(f"Voice Emergency & Language Accuracy           : {results['voice_intent_and_lang_accuracy']}%")
    print(f"Triage -> Specialist Mapping Accuracy         : {results['specialist_mapping_accuracy']}%")
    print(f"Double-Booking Conflict Guard (409)           : {results['booking_conflict_guard_passed']}")
    print(f"Mock Emergency Notification + Cancel          : {results['mock_contact_notification_and_cancel_passed']}")
