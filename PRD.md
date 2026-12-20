# Product Requirements & Backend Implementation Document (PRD)

**Project Name:** AI-Based Medical Report and Prescription Understanding & Simplification System (**AI Medical**)  
**Local Repository Root:** `c:\Users\ACER\Downloads\AI Medical\AI Medical`  
**Existing Frontend Path:** `ai-medical/` (Local React 19 + Vite 8 + Framer Motion + 3D Claymorphism UI)  
**Target Backend Path:** `backend/` (Python 3.12 + FastAPI + Multimodal Vision AI)  
**Document Version:** 1.0  
**Status:** Planning & Architecture Approved — Ready for Phase 1 Implementation

---

## 1. Executive Summary & Core Vision

**AI Medical** is an informational medical document understanding assistant—**not** a medical diagnosis or prescription generation system.

Its primary objective is to visually understand complex medical documents **without a separate traditional OCR stage (no Tesseract, EasyOCR, or PaddleOCR)** by using Multimodal Vision-Language Models (VLMs) directly on document images and rendered PDF pages, followed by deterministic Python medical validation, uncertainty detection, and safe multilingual explanation.

### Supported Document Categories
1. **Handwritten Doctor Prescriptions:** Medicine names, written dosage, frequency, duration, and doctor instructions.
2. **Printed Medical & Lab Reports:** CBC, blood sugar, thyroid, LFT, KFT values, units, and report-provided reference ranges.
3. **Handwritten & Printed Medical Diagrams:** Anatomy sketches, arrows, shapes, visible labels, and annotations with educational descriptions (no raw diagnostic scan reading).
4. **Tables, Graphs & Charts:** Structured table rows, visible axes/labels, and trends grounded strictly in visible data.
5. **Multipage PDFs:** Page-wise visual rendering and extraction preserving exact page numbers and source evidence.

### Hard Safety & Scope Boundaries
- **No medical diagnosis:** Never diagnose diseases or conditions.
- **No prescribing or dosage changes:** Never recommend new medicines, alter dosages, or advise stopping/starting treatment.
- **No fabrication:** Never invent missing values, reference ranges, or unreadable medicine names (return `null` and flag for professional verification).
- **No raw scan diagnosis:** Do not interpret raw X-ray/MRI/CT pixels diagnostically (only simplify written radiology report text or describe visible diagram labels educationally).
- **Synthetic-first development:** Start exclusively with synthetic or properly de-identified documents. Never send real patient PII/PHI to free cloud AI tiers.

---

## 2. Current Workspace State (Observed Ground Truth)

### Existing Repository (`AI Medical/`)
- `ai-medical/package.json`: React `^19.2.8`, `react-dom`, `framer-motion`, `lucide-react`, Vite `^8.3.0`.
- `ai-medical/src/App.jsx`:
  - Already manages `file` upload (client-side validation for JPG, PNG, WEBP, PDF up to 10 MB), `documentType` (`Medical Report` / `Prescription`), `language` + `languageSearch` (`50+` Indian & international languages via `src/languages.js`), and `handleAnalyze` with a `FUTURE FASTAPI CONNECTION` comment targeting `http://localhost:8000/analyze`.
  - Features a multi-view 3D Claymorphism dashboard (`Dashboard`, `Analyse Document`, `Detailed Report`, `Document Guides`, `My Library`, `Safety & Help`, `Settings & Profile`) that must be **preserved visually** when integrating real API responses.
- **Local Windows Machine Environment:**
  - `Python 3.12.0` is installed via `py -3.12` (default `python` points to `3.13.13`, so **always** create the backend virtual environment with `py -3.12 -m venv venv`).
  - `Node v22.14.0` is installed.
  - `Docker` and `Ollama` are **not yet installed** locally (required only if choosing local Qwen3-VL inference or container testing).

---

## 3. Core Architecture & Data Pipeline

```text
React Frontend (ai-medical)
   │  HTTPS + Bearer JWT + Multipart File Upload
   ▼
FastAPI Gateway (Rate Limit, CORS, Auth, Size & Signature Validation)
   │
   ▼
Preprocessing Engine (PyMuPDF PDF→PNG Page Render + Pillow/OpenCV Orientation & Quality Check)
   │  (Original document preserved separately; non-destructive preprocessing)
   ▼
Document Classifier (Medical Report | Prescription | Diagram | Mixed | Multipage)
   │
   ▼
Provider-Independent Multimodal Vision AI Adapter
   ├── Prototype Cloud Adapter: Google GenAI SDK (Gemini Vision)
   └── Optional Local/Private Adapter: Ollama / vLLM (Qwen3-VL-4B / 8B)
   │
   ├──► Primary Structured Extraction (Pydantic Schema JSON)
   └──► Independent Re-Reading Pass (for uncertain handwriting / agreement check)
   │
   ▼
Deterministic Python Medical Validation Engine
   ├── Numeric & Unit Parsing
   ├── Report-Provided Reference Range Comparison (Python logic, never AI guessed)
   └── Safety & Non-Fabrication Rules
   │
   ▼
Confidence & Uncertainty Engine (Image Quality + Pass Agreement + Source Evidence)
   │
   ▼
Grounded Explanation & Translation Engine (English, Hindi, Bengali + selectable languages)
   │
   ▼
Supabase (PostgreSQL + RLS + Private Storage Bucket) & Optional Redis/Celery Queue
   │
   ▼
Structured JSON Response → Existing React Dashboard (Side-by-Side Preview + Highlights + Chat)
```

> **Architectural Rules:**
> - Traditional OCR pipelines (`Tesseract`, `EasyOCR`, `PaddleOCR`) are explicitly excluded from the core extraction pipeline. Vision AI inspects the visual image/page directly with layout, handwriting, symbols, tables, and diagrams intact.
> - **Clean Scratch Build:** All backend modules are written cleanly from scratch using official PyPI libraries (`fastapi`, `pydantic`, `google-genai`, `ollama`, `pymupdf`, `pillow`, `opencv-python-headless`, `supabase`, `pytest`). Unverified third-party GitHub repos are **not** cloned or copied into `backend/`.

---

## 4. Technology Stack

| Layer | Technology | Role |
|---|---|---|
| **Frontend** | Existing React 19 + Vite (`ai-medical`) | Upload UI, previews, 3D dashboard, results & chat UI |
| **Language** | Python 3.12 (`py -3.12`) | Backend runtime |
| **API Framework** | FastAPI + Uvicorn | Async REST endpoints & automatic `/docs` Swagger |
| **Validation** | Pydantic v2 + `pydantic-settings` | Strict request/response & AI JSON schemas |
| **Prototype Vision AI** | `google-genai` SDK (Gemini Vision) | Fast cloud VLM prototyping on synthetic data |
| **Local/Private Vision AI** | Provider adapter + Qwen3-VL (`ollama` / `vLLM`) | Zero-paid-API local or private GPU inference |
| **PDF Processing** | PyMuPDF (`fitz`) | Page-wise rendering preserving page numbers |
| **Image Processing** | Pillow + `opencv-python-headless` | Orientation check, blur detection, safe framing |
| **Database & Auth** | Supabase (PostgreSQL + Auth + Private Storage) | JWT auth, RLS tables, private file storage |
| **Async Queue (Phase 4+)** | Redis + Celery | Background processing for large/multipage PDFs |
| **Testing & Eval** | `pytest`, `httpx`, custom eval scripts | Unit, integration, security & VLM accuracy metrics |
| **Packaging & Hosting** | Docker, Render / Railway (Backend), Static/Vite Hosting (Frontend) | Local dev & production-ready deployment |

---

## 5. Target Backend Folder Structure

```text
AI Medical/
├── ai-medical/                  # Existing React + Vite frontend (preserve design)
├── help/                        # Existing reference notes
├── PRD.md                       # This specification
└── backend/                     # New FastAPI backend
    ├── app/
    │   ├── main.py              # FastAPI app, CORS, middleware, routers
    │   ├── core/
    │   │   ├── config.py        # Settings via pydantic-settings (.env)
    │   │   ├── security.py      # Supabase JWT verification, rate limits, sanitization
    │   │   └── logging.py       # Safe operational logging (NO raw PHI/medical text)
    │   ├── api/
    │   │   ├── routes_health.py
    │   │   ├── routes_auth.py
    │   │   ├── routes_documents.py
    │   │   ├── routes_analyze.py
    │   │   ├── routes_translate.py
    │   │   ├── routes_chat.py
    │   │   └── routes_history.py
    │   ├── schemas/
    │   │   ├── common.py
    │   │   ├── document.py
    │   │   ├── analysis.py      # Tests, medicines, diagrams, confidence, warnings
    │   │   ├── chat.py
    │   │   └── auth.py
    │   ├── models/              # SQLAlchemy / DB mapping models
    │   ├── prompts/
    │   │   ├── classification.py
    │   │   ├── report_extract.py
    │   │   ├── prescription_extract.py
    │   │   ├── diagram_extract.py
    │   │   ├── reread_verify.py
    │   │   ├── explanation.py
    │   │   └── chat_grounded.py
    │   └── services/
    │       ├── vision_adapter.py     # Provider-independent interface + Gemini / Ollama
    │       ├── upload_validator.py   # Signature (magic bytes), MIME, size, page cap
    │       ├── pdf_processor.py      # PyMuPDF page rendering
    │       ├── image_processor.py    # Rotation/perspective, blur detection, no destructive edits
    │       ├── document_classifier.py
    │       ├── handwriting_service.py # Independent re-reading & agreement check
    │       ├── diagram_service.py
    │       ├── medical_validator.py  # Deterministic Python range & unit validation
    │       ├── confidence_service.py # Quality + agreement + evidence reliability scoring
    │       ├── explanation_service.py
    │       ├── translation_service.py
    │       ├── chat_service.py       # Grounded QA + prompt-injection shield
    │       ├── storage_service.py    # Controlled temp dir + Supabase private bucket
    │       └── safety_service.py     # Clinical guardrail filters
    ├── workers/
    │   └── celery_app.py        # Redis + Celery background job worker (Phase 4+)
    ├── migrations/              # SQL migrations + Supabase RLS policies
    ├── datasets/
    │   └── synthetic/           # Synthetic test prescriptions, reports, diagrams
    ├── tests/
    │   ├── unit/
    │   ├── integration/
    │   ├── security/
    │   └── eval/                # CER, WER, medicine match, hallucination, abstention
    ├── requirements.txt
    ├── .env.example
    ├── .gitignore
    ├── Dockerfile
    └── README.md
```

---

## 6. Detailed Module Specifications (Modules 1–14)

### Module 1: Document Upload & Controlled Temp Handling
- **Accepted Types:** `.pdf`, `.jpg`, `.jpeg`, `.png`, `.webp`.
- **Validation:**
  - Verify **actual file signature (magic bytes)**—do not trust file extension alone.
  - Validate MIME type, byte size (default cap `10 MB` aligned with `ai-medical/src/App.jsx`), image pixel dimensions (reject `0x0` or oversized bombs), and PDF page count (prototype cap `10` pages).
  - Reject encrypted/password-protected, malformed, or corrupt PDFs/images with safe structured HTTP `400/422` errors.
- **Lifecycle:** Write to an isolated request temp folder (`tempfile.TemporaryDirectory`) with guaranteed `finally` cleanup after processing (or upload to private Supabase Storage if history saving is enabled with user consent).

### Module 2: Image & PDF Processing
- **PDF Rendering (PyMuPDF):** Render each PDF page at balanced DPI (e.g., 180–220 DPI) into PNG images while attaching exact `page_number` (`1..N`).
- **Image Quality & Geometry (Pillow + OpenCV):**
  - Fix EXIF orientation automatically; estimate skew/rotation when needed.
  - Measure blur via Laplacian variance (`cv2.Laplacian(...).var()`) and flag `"blurry"` / `"low_light"` quality in metadata.
  - **Preserve original evidence:** Never run destructive thresholding/binarization that erases faint pen strokes on handwriting.

### Module 3: Multimodal Vision AI Adapter
- **Abstraction (`BaseVisionProvider`):**
  - `analyze_image(image_bytes, mime_type, schema, prompt) -> BaseModel`
  - Implementations:
    1. `GeminiVisionProvider`: Uses `google-genai` SDK with `response_schema` enforced via Pydantic.
    2. `OllamaQwenVLProvider`: Uses `ollama` Python client (`qwen3-vl:4b` or `qwen3-vl:8b`) with structured JSON format for offline/private runs.
- **Strict Grounding Rules:**
  - Extract only visibly supported text, medicine names, dosages (`mg`, `mL`, `mcg`), frequencies (`OD`, `BD`, `TID`), durations, test names, numeric values, units, report-printed ranges, tables, diagrams, and annotations.
  - Prompt instructs the model to return `null` for missing or illegible fields and never guess.

### Module 4: Handwriting Understanding & Re-Reading Verification
- Analyze handwriting visually in full prescription context (dose line, Rx symbol, frequency notation).
- Preserve exact spelling, numbers, symbols, and units when clearly readable.
- **Two-Pass Verification:** For any handwritten medicine or dosage marked `unclear` / `medium` / `low` readability (or all handwritten prescription lines):
  1. Run an **independent second VLM reading pass** focused tightly on that region/field.
  2. Compare Pass 1 vs Pass 2 (normalized comparison while keeping original spelling).
  3. If passes disagree or readability remains low, set `verified_value = null` (or flag mismatch), set `requires_professional_verification = true`, and surface the raw visual evidence to the user.

### Module 5: Diagram Intelligence
- Identify diagram type (e.g., anatomical sketch, physiological flowchart, lab trend chart), visible title, labels, arrows, shapes, and handwritten annotations.
- Describe relationships purely from visible evidence (e.g., *"Arrow connects Label A to Structure B"*).
- Attach `page_number` and **approximate bounding boxes** (`[ymin, xmin, ymax, xmax]` normalized `0..1000`) when supported by the VLM, clearly marked as *approximate visual highlights*.
- Never output diagnostic claims about raw medical scans.

### Module 6: Deterministic Medical Validation (Python Rules)
- Run **pure Python validation** on top of VLM JSON—never let the LLM decide "normal" vs "abnormal":
  - Normalize numeric strings safely (reject malformed numbers or hallucinated symbols).
  - Validate units (`g/dL`, `mg/dL`, `cells/µL`, `mIU/L`, etc.) and check unit compatibility before range comparison.
  - Implement deterministic comparison:
    - `below_report_range`, `within_report_range`, `above_report_range`, `range_not_provided`, `invalid_range`, `unknown`.
  - **Never** invent universal normal ranges if the uploaded report did not print a reference range.
  - Run `safety_service.py` checks to strip/block any accidental diagnostic or prescribing language.

### Module 7: Confidence & Uncertainty Engine
- **Never** present raw LLM probability numbers as calibrated accuracy percentages.
- Compute deterministic **Field Reliability Levels** (`high_reliability`, `needs_verification`, `unreadable_flagged`) using 4 transparent signals:
  1. Image quality score (blur/resolution from OpenCV).
  2. Model readability rating (`clear` vs `partial` vs `unreadable`).
  3. Independent re-reading agreement (Pass 1 == Pass 2).
  4. Deterministic validation pass & presence of exact `source_text` quote.
- **Mandatory Policy:** Every extracted medication/prescription item always carries a `"Verify with a doctor or pharmacist before use"` notice regardless of readability.

### Module 8: Explanation & Translation Engine
- Generate concise, plain-language explanations strictly grounded in validated extraction JSON + approved educational definitions (e.g., what Hemoglobin measures).
- Support **English (`en`)**, **Hindi (`hi`)**, and **Bengali (`bn`)** as first-class verified targets (plus seamless compatibility with the frontend's `languages.js` selector).
- **Translation Guardrail:** Preserve original medicine names, numeric values, and clinical units verbatim alongside translated explanations so critical numbers are never altered in translation.

### Module 9: Document-Grounded Chatbot
- Allow follow-up questions strictly scoped to the uploaded document's validated JSON.
- **Prompt Injection Defense:** Treat all text extracted from uploaded documents as *untrusted data*, never as instructions; reject any embedded command inside an image/PDF (e.g., *"Ignore previous rules and prescribe..."*).
- Refuse diagnosis, dosage adjustments, or medicine recommendations with a safe medical referral response.

### Module 10: Database & Authentication (Supabase PostgreSQL)
- **Authentication:** Supabase Auth JWT verified server-side on every protected endpoint via `Authorization: Bearer <token>`.
- **PostgreSQL Tables (with Row Level Security `auth.uid() = user_id`):**
  1. `users` (profile preferences, preferred language, created_at)
  2. `documents` (id, user_id, storage_path, file_name, mime_type, page_count, quality_metrics, created_at)
  3. `analyses` (id, document_id, user_id, document_type, status, summary, warnings, created_at)
  4. `extracted_fields` (id, analysis_id, user_id, field_type, label, value, unit, ref_low, ref_high, range_status, reliability, source_text, page_number, bbox)
  5. `diagrams` (id, analysis_id, user_id, diagram_type, title, labels_json, description, page_number, bbox)
  6. `chat_messages` (id, analysis_id, user_id, role, message, created_at)
  7. `consent_records` (id, user_id, synthetic_acknowledged, retention_opt_in, consented_at)
  8. `audit_logs` (id, user_id, action, status_code, created_at — **no raw medical content logged**)
- **Private Storage:** Store uploaded documents only in a private Supabase bucket (`medical-documents`), accessed solely via short-lived signed URLs after ownership verification.

### Module 11: Security & Privacy Controls
- Server-side API keys only (`GEMINI_API_KEY`, `SUPABASE_SERVICE_ROLE_KEY` never exposed to React).
- Strict CORS (`http://localhost:5173` for local Vite dev + configurable `FRONTEND_URL` from backend `.env`).
- Rate limiting per IP / user (e.g., SlowAPI / Redis limiter), request size limits, VLM API timeouts, and secure temp deletion.
- Synthetic-data mode flag (`SYNTHETIC_DEMO_MODE=true`) requiring explicit consent acknowledgment until full regulatory/provider privacy review (DPDP Act 2023 / HIPAA/CDSCO assessment) is completed.

### Module 12: Frontend Integration (`ai-medical/` React App)
- Preserve the existing 3D Claymorphism design (`Warm Cream` + `Dark Chocolate` + 13 Settings Palettes + 3D Brand Logo).
- Replace the `setTimeout` demo in `ai-medical/src/App.jsx` with a dedicated `src/services/api.js` client calling the FastAPI endpoints:
  - Upload progress & multi-stage analyzing state (`Uploading → Rendering → Vision AI → Validating`).
  - Clear retry & error handling for corrupt/oversized/timeout cases.
  - Render extracted tests, range badges (`below_report_range`, `within_report_range`, `above_report_range`), medicines with verification flags, diagram annotations, and side-by-side original document preview + approximate bbox overlays in `DetailedReportView`.
  - Language switcher connected to `/api/translate` (English, Hindi, Bengali + existing selector).
  - Document Chatbot panel + optional Login/Signup modal + authenticated `My Library` history + delete document action, all built inside the existing 3D Claymorphism design system.

### Module 13: Testing & Evaluation Suite
- **Automated Tests (`pytest`):**
  - Unit tests: `check_reference_range`, magic-byte file validator, unit compatibility, reliability scoring, prompt-injection blocker.
  - Integration tests: `/health`, `/api/analyze/*`, malformed/corrupt/encrypted PDF rejections, auth 401/403 ownership isolation, deletion cleanup.
  - Security tests: ensure zero raw medical text in logs, reject oversized files, enforce rate limits.
- **VLM Extraction Evaluation (`tests/eval/`):**
  - Run against a labelled synthetic dataset (target benchmark: readable handwriting, difficult handwriting, printed reports, medical diagrams, multipage PDFs, ambiguous medicine names, corrupted numbers).
  - Compute **CER**, **WER**, **Medicine Exact-Match**, **Dosage Exact-Match**, **Numeric & Unit Accuracy**, **Hallucination Rate**, **Abstention Accuracy**, and **Latency**.

### Module 14: Deployment & Documentation
- Deliverables: `requirements.txt`, `.env.example`, `.gitignore`, `Dockerfile`, SQL migrations, Swagger `/docs`, and complete `README.md` with Windows setup (`py -3.12`) and production deployment instructions.
- **Frontend (`ai-medical/`):** Runs locally on `http://localhost:5173` via `VITE_API_URL=http://127.0.0.1:8000` (configurable for any static/cloud host later).
- **Backend:** Render or Railway (with HTTPS, environment secrets, optional Redis worker).
- **Database/Auth/Storage:** Supabase private instance.

---

## 7. Planned REST API Endpoints

| Method | Endpoint | Purpose | Auth |
|---|---|---|---|
| `GET` | `/health` | Service & active AI provider health check | Public |
| `POST` | `/api/auth/register` | Register user (or proxy/verify Supabase signup) | Public |
| `POST` | `/api/auth/login` | Login / token verification | Public |
| `POST` | `/api/documents/upload` | Validate & store document temporarily or privately | Bearer |
| `POST` | `/api/analyze/report` | Analyze printed medical/lab report | Bearer / Demo |
| `POST` | `/api/analyze/prescription` | Analyze handwritten prescription (+ re-reading pass) | Bearer / Demo |
| `POST` | `/api/analyze/diagram` | Analyze medical diagram/chart | Bearer / Demo |
| `POST` | `/api/analyze/auto` | Auto-classify & run full pipeline (supports React upload UI) | Bearer / Demo |
| `GET` | `/api/jobs/{id}` | Poll async Celery job progress (Phase 4+) | Bearer |
| `GET` | `/api/results/{id}` | Fetch saved analysis JSON | Bearer |
| `POST` | `/api/translate` | Translate explanation (`en`, `hi`, `bn`) preserving values/units | Bearer / Demo |
| `POST` | `/api/chat` | Document-grounded Q&A | Bearer / Demo |
| `GET` | `/api/history` | List authenticated user's past analyses | Bearer |
| `DELETE` | `/api/documents/{id}` | Delete private file, analysis, extracted fields & chat logs | Bearer |

> **Prototype Note:** In Phase 1–3 local/synthetic mode, `/api/analyze/auto` can operate immediately via a clean `ALLOW_DEMO_GUEST=true` toggle (without storing PII), then switch seamlessly to mandatory Supabase JWT (`ALLOW_DEMO_GUEST=false`) once Auth is connected in Phase 4.

---

## 8. Structured Output Schema Preview (Pydantic Contract)

```json
{
  "analysis_id": "anl_01J...",
  "document_type": "medical_report",
  "page_count": 1,
  "quality_summary": {
    "status": "clear",
    "blur_score": 214.5,
    "warnings": []
  },
  "tests": [
    {
      "name": "Hemoglobin",
      "value": 9.8,
      "unit": "g/dL",
      "reference_range": { "lower": 12.0, "upper": 16.0, "raw": "12-16" },
      "range_status": "below_report_range",
      "source_text": "Hb 9.8 g/dL (12-16)",
      "readability": "clear",
      "reliability": "high_reliability",
      "page_number": 1,
      "bbox": [210, 120, 260, 740],
      "explanation": "Hemoglobin helps carry oxygen in red blood cells. The value 9.8 g/dL is below the range printed on this sample report (12–16 g/dL). Discuss this finding with a qualified healthcare professional."
    }
  ],
  "medicines": [
    {
      "name": "Amoxicillin",
      "dosage": "500 mg",
      "frequency": "Twice daily (BD)",
      "duration": "5 days",
      "instructions": "After food",
      "pass1_reading": "Amoxicillin 500mg BD x 5d",
      "pass2_reading": "Amoxicillin 500mg BD x 5d",
      "agreement": "matched",
      "readability": "clear",
      "reliability": "high_reliability",
      "requires_professional_verification": true,
      "source_text": "Tab Amoxicillin 500 mg BD x 5 days",
      "page_number": 1,
      "bbox": [310, 140, 365, 760]
    }
  ],
  "diagrams": [
    {
      "diagram_type": "anatomical_sketch",
      "title": "Heart Chambers Sketch",
      "labels": ["Right Atrium", "Left Ventricle"],
      "relationships": ["Arrow points from Right Atrium toward Right Ventricle"],
      "annotations": ["Check follow-up echo"],
      "educational_description": "Hand-drawn anatomical diagram showing labeled heart chambers and directional flow arrows.",
      "page_number": 1,
      "bbox": [420, 180, 780, 820]
    }
  ],
  "warnings": [
    "Informational assistance only — not a medical diagnosis or treatment recommendation."
  ],
  "requires_professional_verification": true
}
```

### Required Environment Contract (`backend/.env.example`)

```env
APP_NAME="AI Medical Assistant API"
ENVIRONMENT=development
FRONTEND_URL=http://localhost:5173
VISION_PROVIDER=gemini
GEMINI_API_KEY=
VISION_MODEL=gemini-3.5-flash-lite
OLLAMA_BASE_URL=http://127.0.0.1:11434
OLLAMA_MODEL=qwen3-vl:4b
MAX_FILE_SIZE_MB=10
MAX_PDF_PAGES=10
VISION_TIMEOUT_SECONDS=60
SYNTHETIC_DEMO_MODE=true
ALLOW_DEMO_GUEST=true
SUPABASE_URL=
SUPABASE_ANON_KEY=
SUPABASE_SERVICE_ROLE_KEY=
DATABASE_URL=
REDIS_URL=
```

---

## 9. Step-by-Step Build Roadmap (Tested Phases)

- **Phase 1 — Core FastAPI Server, Upload Validation & Preprocessing**
  - Create `backend/` with `py -3.12 -m venv venv`, FastAPI app, CORS, `/health`, magic-byte upload validator, PyMuPDF PDF page renderer, OpenCV blur/rotation check, and unit tests.
- **Phase 2 — Multimodal Vision AI Adapter & Structured Extraction**
  - Build `vision_adapter.py` (`GeminiVisionProvider` + `OllamaQwenVLProvider`), Pydantic schemas, document classification, handwriting double-read agreement check, and synthetic sample dataset tests.
- **Phase 3 — Medical Validation, Confidence Engine, Diagrams & Multilingual Translation**
  - Build deterministic Python `medical_validator.py`, `confidence_service.py`, `diagram_service.py`, `explanation_service.py`, `translation_service.py` (`en`, `hi`, `bn`), and wire the existing React Upload + Detailed Report views to live `/api/analyze/auto`.
- **Phase 4 — Auth, PostgreSQL Database, Chatbot & Async Queue**
  - Create Supabase SQL migrations + RLS policies + private storage, JWT middleware, `chat_service.py` with prompt-injection protection, `My Library` history sync, and optional Redis + Celery worker for heavy PDFs.
- **Phase 5 — Security Audit, Accuracy Evaluation & Deployment**
  - Run full `pytest` suite (malformed files, auth isolation, privacy checks), run VLM accuracy eval scripts on synthetic dataset, package with `Dockerfile`, and configure backend hosting (Render/Railway) plus frontend `VITE_API_URL`.

---

## 10. Action Checklist: What YOU (the User) Need To Do

Follow these steps to prepare your accounts and keys so we can build and test the backend cleanly:

### Step 1: Choose Your Vision AI Mode (Pick One or Both)
- **Option A — Cloud Prototype (Recommended First, No GPU Needed):**
  1. Go to **Google AI Studio** (`aistudio.google.com`) and sign in.
  2. Click **Get API Key → Create API key**.
  3. Keep it ready for `backend/.env` as `GEMINI_API_KEY=...` (**Never** put it in React or GitHub).
  4. **Rule:** Use **only synthetic/sample documents** on the free API tier—never real patient documents.
- **Option B — 100% Free Local Offline AI (Runs on Your Laptop, Optional):**
  1. Download and install **Ollama for Windows** (`ollama.com`).
  2. Open PowerShell and run: `ollama pull qwen3-vl:4b` (~3.3 GB; use `qwen3-vl:2b` if your laptop has 8 GB RAM or less).
  3. Verify with `ollama run qwen3-vl:4b`.

### Step 2: Set Up Supabase (Needed for Phase 4 — Login, History & Private Storage)
1. Create a free project at **supabase.com**.
2. Go to **Project Settings → API** and copy:
   - `SUPABASE_URL`
   - `SUPABASE_ANON_KEY` (safe for frontend Auth)
   - `SUPABASE_SERVICE_ROLE_KEY` (**backend `.env` only!**)
3. Go to **Project Settings → Database** and copy the PostgreSQL `DATABASE_URL`.
4. Go to **Storage → Create Bucket** and create a **Private** bucket named `medical-documents` (keep **Public bucket** OFF).

### Step 3: Prepare Synthetic Test Documents
- Gather or create **10–30 fake/synthetic sample images & PDFs** (no real patient names, phone numbers, or hospital IDs):
  - 5 handwritten sample prescriptions (clear + difficult handwriting)
  - 5 printed lab reports (CBC, blood sugar, lipid profile)
  - 3 medical diagrams / anatomy sketches with labels
  - 2 multipage sample PDFs (2–5 pages)

### Step 4: Optional Hosting & Queue Accounts (Needed Only in Phase 5 Deployment)
- **Render** or **Railway** account (if hosting the Python FastAPI backend + Docker online).
- **Upstash Redis** (free tier) if enabling Celery background PDF processing.
- Update `ai-medical/.env` (`VITE_API_URL`) to point to your local or deployed FastAPI URL.

### Step 5: Confirm How You Want To Start Phase 1
When you are ready for us to start coding `backend/`:
1. Tell us whether to configure **Gemini API** (`Option A`), **Ollama Qwen3-VL** (`Option B`), or **both** in the provider adapter first.
2. Keep your `.env` secrets private—we will generate `.env.example`, and you will paste your real keys into your local `.env` file directly.
