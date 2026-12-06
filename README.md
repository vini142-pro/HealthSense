# HealthSense — AI Health Triage, Emergency Mode, Booking & Voice Assistant ("Sehat Saathi")

> **Disclaimer:** HealthSense is a health-triage and symptom-understanding assistant. **It is NOT a medical diagnosis, prescription, or treatment tool.** Never rely on it as a substitute for clinical care. In any emergency, call your local emergency number (`112` / `108` / `911` / `999`) immediately.

---

## Project Overview

HealthSense supports **English**, **Romanized Hinglish** (e.g., `"pet dard"`, `"bukhaar"`, `"seene mein tez dard aur paseena"`), and **Devanagari Hindi** (`"बुखार"`, `"सांस नहीं आ रही"`), across both structured web triage and the **"Sehat Saathi"** elder-friendly voice assistant:

1. **Deterministic Pre-LLM Red-Flag Engine & Emergency Mode (Phases 1 & 7)**: Runs YAML red-flag rules (`backend/app/rules/red_flags.yaml`) *before* any LLM call. On emergency triggers (`status="emergency"` or `urgent_care_now`), opens a high-contrast full-screen red Emergency Mode with Web Speech voice readout, a 10-second countdown with a large **CANCEL** button, regional `tel:` tap-to-call numbers (`IN: 112 / 108`, `US: 911`, `UK: 999`), automated mock/Twilio alerting to saved emergency contacts (including live location link + blood group/allergies/conditions/reference medicines), top 3 nearby ER hospitals, and a simulated ambulance request clearly badged **"Demo – not a real dispatch"**.
2. **Complaint Protocol Bank & Hypothesis-Driven Follow-Up Engine (Phases 2–5)**: Matches symptoms across 14 structured complaint YAML protocols (`backend/app/protocols/`), scores candidate causes after each answer, picks the highest-discriminating unanswered question next, retrieves WHO/CDC/NHS/MedlinePlus evidence via ChromaDB RAG, validates all outputs through `SafetyGuard` (zero drug names, dosages, or diagnosis claims), and provides safe drug-free comfort tips while waiting for consultation.
3. **Accounts, Caregiver Profiles & DPDP Privacy (Phase 6)**: Supports email+password JWT auth, phone/email OTP (`OTP_PROVIDER=mock` / `twilio`), zero-storage Guest Mode, caregiver family profiles, **Fernet field-level encrypted** `MedicalProfile` storage at rest (reference-only current medicines list), E.164 emergency contacts, explicit DPDP consent tracking, metadata-only `AuditLog`, JSON data export (`GET /api/privacy/export`), and full account erasure (`DELETE /api/privacy/account`).
4. **Nearby Doctors Directory, Booking & Doctor Dashboard (Phase 8)**: Seeds **32 clearly-marked `[DEMO]` doctors** across 7 Indian cities (`Delhi`, `Mumbai`, `Bengaluru`, `Hyderabad`, `Chennai`, `Pune`, `Kolkata`), maps symptoms to clinical specialists, sorts by GPS Haversine distance (with manual City/Pincode fallback), enforces atomic DB slot locking (`409 Conflict` against double booking), attaches triage/medical summaries only with explicit consent, generates a non-prescribing **What to Carry** checklist + 4 questions to ask, displays separate **"Nearby clinics (not bookable)"**, and provides a **Clinician / Doctor Dashboard**.
5. **AI Voice Health Assistant — "Sehat Saathi" (Phase 9)**: Multilingual (`hi` / `hinglish` / `en`) conversational assistant reusing the exact triage and booking engines, asking one question at a time, offering slow/clear TTS and a 2D SVG lip-sync avatar behind an extensible `AvatarProvider` interface, with immediate emergency handoff and elder-friendly quick actions.

---

## Architecture

```mermaid
flowchart TD
    A["Text / Hinglish / Hindi / Voice / Body Map"] --> B["Normalizer & Language Auto-Detect"]
    A --> C["Rule-Based Red-Flag Engine (YAML)"]
    B --> C
    C -->|is_emergency = true| E["Full-Screen Emergency Mode (10s Countdown, tel:, Alerts, Nearest 3 ERs)"]
    C -->|is_emergency = false| D["Hypothesis-Driven Protocol Engine + Extractor"]
    D --> F["Follow-Up Engine (Prioritizes Red Flags & Discriminating Questions)"]
    F -->|Answers Re-checked| C
    F --> G["ChromaDB RAG (WHO / CDC / NHS / MedlinePlus)"]
    G --> H["Reasoning + SafetyGuard (No Diagnoses / No Medicines / No Dosages)"]
    H --> I["Result + Doctor Summary PDF/QR + Find Doctors & Book + Sehat Saathi Voice"]
```

---

## Important Web & Demo Limitations

- **Emergency Calling (`tel:` Restriction)**: A web browser **cannot silently place phone calls** or initiate server-side calls to `112`/`911`/`108`. After the 10-second countdown, HealthSense highlights and activates explicit **`tel:` tap-to-call buttons** that open the device's phone dialer.
- **Simulated Ambulance Dispatch**: Clicking **Request Ambulance (Demo)** invokes `MockAmbulanceProvider` behind the `AmbulanceProvider` interface and is explicitly labeled **"Demo – not a real dispatch"** in both the UI and API response. It is NOT connected to any real 108/911 dispatch system.
- **Seeded Demo Doctors & Mock Notifications**: All 32 doctors in the bookable directory carry a `[DEMO]` marker. Local development defaults (`OTP_PROVIDER=mock`, `NOTIFICATION_PROVIDER=mock`, `PLACES_PROVIDER=mock`) simulate SMS/WhatsApp/email dispatch and fallback hospitals locally until live Twilio and Places/OSM credentials are set in `.env`.
- **Not a Clinical Device**: HealthSense never outputs diagnoses, medicine names, or dosages. Saved `current_medicines` inside an encrypted `MedicalProfile` are stored strictly for patient/emergency reference and clinician review.

---

## Setup & Local Development

### 1. Configure Environment
```bash
cp .env.example .env
# Defaults use LLM_PROVIDER=mock, OTP_PROVIDER=mock, NOTIFICATION_PROVIDER=mock,
# PLACES_PROVIDER=mock, AMBULANCE_PROVIDER=mock, and AVATAR_PROVIDER=svg_2d.
```

### 2. Backend Setup & Demo Seed
```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate  |  macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt

# Optional: pre-index trusted RAG documents
python -m app.scripts.ingest_rag

# Initialize database, apply SQLite column migrations, and seed 32 DEMO doctors
python -m app.scripts.seed_demo

uvicorn app.main:app --reload --port 8000
```
Demo clinician dashboard credentials: `dr.ananya@demo.healthsense.local` / `DoctorDemo123!`

### 3. Frontend Setup
```bash
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173`.

### 4. Docker Compose
```bash
docker compose up --build
```
- Frontend UI: `http://localhost:8080`
- Backend API & OpenAPI Docs: `http://localhost:8000/docs`

---

## Running Tests & Evaluations

```bash
# Backend unit + integration tests (Phases 1-9)
cd backend
pytest -q

# Frontend tests (Vitest + Testing Library) & production Vite build
cd frontend
npm test
npm run build

# Benchmark & Extended Safety Evals
python evals/run_eval.py
python evals/run_failing_cases.py
python evals/run_extended_eval.py
```
