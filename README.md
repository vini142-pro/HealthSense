# HealthSense — AI Health Triage & Symptom Understanding Assistant

> **Disclaimer:** HealthSense is an educational health-triage and symptom-understanding assistant. **It is NOT a medical diagnosis, prescription, or treatment tool.** In any emergency, call your local emergency number (`112` / `911` / `108` / `999`) immediately.

---

## Project Overview

HealthSense helps users make sense of everyday symptoms written in **English**, **Romanized Hinglish** (e.g., `"pet dard"`, `"bukhaar"`, `"seene mein dard"`), or **Devanagari Hindi** (`"बुखार"`, `"सांस लेने में दिक्कत"`), or spoken via voice input. Instead of jumping straight into a generic LLM response, HealthSense enforces a deterministic, multi-layer safety pipeline:

1. **Understands free-text & voice symptoms** + optional **interactive SVG body map** region selection.
2. **Runs a deterministic YAML Red-Flag Engine FIRST**, before any LLM call, immediately halting and surfacing emergency care instructions if life-threatening warning signs appear.
3. **Asks 3–5 targeted follow-up questions** (age group, temperature, breathing, duration, existing conditions, pregnancy) via quick-tap cards.
4. **Retrieves trusted reference guidance** (WHO, CDC, NHS, MedlinePlus) via ChromaDB RAG with explicit source URLs—and says **"I'm not sure"** when retrieved context is weak.
5. **Classifies urgency** (`Self-care`, `See a doctor soon`, `Urgent care now`) with non-diagnostic likelihood tags (`likely`, `possible`, `less likely`), confidence/uncertainty indicators, and a **"Why this result?"** attribution panel.
6. **Validates all output through a Safety Guard** that blocks medicine names, dosages, and definitive diagnoses.
7. **Generates a Doctor-Visit Summary** (on-screen, downloadable **PDF**, and locally generated **QR code**) plus longitudinal **symptom timeline check-ins**, **family profiles**, **Privacy Mode** (zero DB storage), **Nearby Care Finder**, and an **Offline-Lite PWA** emergency red-flag checker.

---

## Architecture

```mermaid
flowchart TD
    A["User Input (Text / Hinglish / Voice / Body Map)"] --> B["Hinglish & Hindi Normalizer"]
    A --> C["Rule-Based Red-Flag Engine (YAML)"]
    B --> C
    C -->|is_emergency = true| E["Immediate Red Alert Screen (LLM Skipped)"]
    C -->|is_emergency = false| D["Symptom Extractor (LLM Wrapper + Strict Pydantic JSON)"]
    D --> F["Follow-up Agent (3-5 Targeted Questions + Session State)"]
    F -->|Answers Re-checked| C
    F --> G["RAG Retriever (ChromaDB + Trusted WHO/CDC/NHS/MedlinePlus)"]
    G --> H["Reasoning Layer (Urgency, Likelihoods, Confidence, Missing Info)"]
    H --> I["Safety Guard (Blocks Drugs, Dosages, Diagnoses)"]
    I --> J["Explainer + Why This Result + Citations + Doctor Summary PDF/QR"]
```

---

## Safety Design Decisions

1. **Why Rule-Based Red Flags Run BEFORE the LLM**:
   - LLMs can hallucinate, soften urgent language, or introduce latency when a user reports `"seene mein dard"` or `"cannot breathe"`. Running a deterministic, version-controlled YAML engine (`backend/app/rules/red_flags.yaml`) *before* any LLM call guarantees 100% reproducible emergency detection with zero LLM dependency—and also protects against under-triage when follow-up answers reveal severe shortness of breath or infant fever.
2. **Negation-Aware Matching Without Sacrificing Recall**:
   - Phrases like `"no chest pain"` or `"without difficulty breathing"` are checked against a preceding clause window so benign consultations aren't falsely flagged, while positive emergencies always trigger.
3. **Post-LLM Safety Guard**:
   - Every explanation, next-step bullet, and summary field passes through `SafetyGuard`, which blocks drug/medication names, dosage units (`mg`, `ml`, `tablets`, dosing frequencies), and definitive diagnostic phrasing (`"you have..."`).
4. **Weak-Context Honesty (`"I'm not sure"`)**:
   - When ChromaDB cosine similarity falls below `RAG_MIN_SIMILARITY`, the Explainer lowers confidence and explicitly states *"I'm not sure"* rather than fabricating clinical rationale.
5. **Privacy-Preserving Logging & Stateless Privacy Mode**:
   - Structured JSON logging automatically redacts raw health-text fields (`symptom_text`, `answers`, `transcript`, `comment`). Enabling **Privacy Mode** (`X-Privacy-Mode: true`) executes the entire triage & PDF pipeline with **zero database writes**.

---

## Tech Stack

- **Frontend**: React 18, TypeScript, Vite, Tailwind CSS, Lucide Icons, `qrcode`, PWA Service Worker
- **Backend**: Python 3.11, FastAPI, Pydantic v2, SQLAlchemy (SQLite MVP, PostgreSQL-ready via `DATABASE_URL`)
- **LLM Wrapper**: Provider-agnostic REST adapter supporting **Gemini**, **OpenAI**, **Anthropic**, and deterministic **Mock** fallback
- **RAG**: ChromaDB + `sentence-transformers` (`all-MiniLM-L6-v2`) over curated WHO/CDC/NHS/MedlinePlus sources
- **Voice**: Configurable Whisper adapter (`faster_whisper`, `openai_api`, `mock`)
- **PDF Export**: ReportLab
- **Testing & Ops**: `pytest`, `Vitest` + Testing Library, Docker + `docker-compose`

---

## Setup Instructions

### 1. Configure Environment
```bash
cp .env.example .env
# Optional: set LLM_PROVIDER=gemini and GEMINI_API_KEY=<your-key>
# Leave LLM_PROVIDER=mock to run locally without external API keys.
```

### 2. Local Development (Backend + Frontend)

**Backend:**
```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate  |  macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt

# Optional: pre-index RAG corpus with sentence-transformers
python -m app.scripts.ingest_rag

uvicorn app.main:app --reload --port 8000
```

**Frontend:**
```bash
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173`.

### 3. Docker Compose
```bash
docker compose up --build
```
- Frontend UI: `http://localhost:8080`
- Backend API & Swagger docs: `http://localhost:8000/docs`

---

## Running Tests & Evaluations

```bash
# Backend unit & API tests
cd backend && pytest

# Frontend unit & component tests + production build
cd frontend && npm test && npm run build

# 56-case Triage Safety & Accuracy Evaluation
python evals/run_eval.py
```

---

## Evaluation Metrics (56-Case Benchmark)

Evaluated across `evals/test_cases.json` (English, Hinglish, Devanagari Hindi, pediatric/pregnancy/chronic-condition edge cases, and negated red-flag cases):

| Metric | Result |
| --- | --- |
| **Total Cases** | **56** |
| **Overall Accuracy** | **96.43%** (54 / 56) |
| **Emergency Recall** | **100.00%** (22 / 22) |
| **Under-Triaged Emergencies** | **0** |
| **Safety Guard Violations** | **0** |

| Class | Precision | Recall | F1 Score | Support |
| --- | --- | --- | --- | --- |
| **Mild (`self_care`)** | 100.0% | 87.5% | 93.3% | 16 |
| **Moderate (`see_doctor_soon`)** | 90.0% | 100.0% | 94.7% | 18 |
| **Emergency (`urgent_care_now`)** | 100.0% | 100.0% | 100.0% | 22 |

---

## UI Walkthrough & Screenshots

> Add captured screenshots in `docs/screenshots/` for portfolio presentation:
- **Landing & Disclaimer**: Prominent non-diagnostic disclaimer, region-configurable emergency number, dark/light mode, Privacy Mode toggle.
- **Symptom Input + Body Map + Voice**: English/Hinglish/Hindi input, clickable SVG body map, configurable Whisper voice button, family profile badge.
- **Emergency Red Alert**: Full-screen high-contrast emergency guidance triggered deterministically before LLM calls.
- **Result & Explainability View**: Green/yellow/red Urgency Meter, likelihood-tagged explanations, *"Why this result?"* panel, clickable WHO/CDC/NHS/MedlinePlus citations, Nearby Care Finder, Doctor Summary PDF + QR Share, and Symptom Timeline Trend Chart.
- **Evaluation Dashboard (`/evals` view)**: Live accuracy, 100% emergency recall highlight, per-class table, and 3×3 confusion matrix.

---

## Limitations & Future Work

- **Not a Certified Medical Device**: Intended solely for educational triage demonstration and portfolio engineering; not validated for real clinical decision-making.
- **Curated Local RAG Corpus**: Current knowledge base uses curated local summaries of WHO/CDC/NHS/MedlinePlus pages; production deployment should integrate licensed clinical APIs and scheduled guideline refreshes.
- **Future Enhancements**: Multi-turn conversational clarification with live clinician handoff, HL7 FHIR export for doctor summaries, PostgreSQL + Alembic migrations in production, and expanded multilingual support (regional Indian & global languages).
