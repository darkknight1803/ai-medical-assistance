# AI Medical — Multimodal Vision AI Document Assistant

Visual medical report, prescription, and anatomical diagram understanding with deterministic clinical guardrails, lab trend tracking, medicine safety screening, and user-confirmed medication reminders.

## One-Command Setup (Docker Compose)

1. Copy the root environment template and add your API key(s):
   ```bash
   cp .env.example .env
   ```
   Set `GEMINI_API_KEY` (and optionally `OPENAI_API_KEY` and `ANALYSIS_ENCRYPTION_KEY`) in `.env`.
2. Build and start both backend (FastAPI) and frontend (Vite + Nginx), automatically seeding 3 demo documents:
   ```bash
   docker compose up --build
   ```
3. Open:
   - **Frontend UI**: `http://localhost:8080`
   - **Backend API Docs (OpenAPI)**: `http://localhost:8000/docs`

## Local Development Setup

### 1. Backend (FastAPI)
```bash
cd backend
cp .env.example .env
python -m pip install -r requirements.txt
python -m datasets.synthetic.seed_demo
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

### 2. Frontend (React + Vite)
```bash
cd ai-medical
npm install
npm run dev
```

## Tests & Evaluation Benchmark
```bash
cd backend
python -m pytest -q
python -m evaluation.run_benchmark --mock
```

## Production configuration (single source of truth)

- **Backend URL:** set `VITE_API_URL` **once** in the Netlify site environment
  (Site settings → Environment variables) at build time. There is intentionally
  **no hardcoded production backend fallback** in the frontend: on a non-localhost
  host without `VITE_API_URL`, the app shows a configuration error instead of
  sending medical documents to a guessed server. Use `VITE_API_URL=same-origin`
  only when nginx proxies `/api/` (Docker Compose does this).
  ⚠️ Owner must confirm which Render service is the real backend before setting
  it — earlier code referenced `ai-medical-app-iygt` while `netlify.toml`
  referenced `ai-medical-app-7kqn`; neither is trusted by default now.
- **Auth:** set `VITE_SUPABASE_URL` + `VITE_SUPABASE_ANON_KEY` (frontend build env)
  and `SUPABASE_URL` + `SUPABASE_ANON_KEY` (backend env) for real email/password
  login. Without them the app runs in explicit demo mode ("do not upload real
  reports"). In production set `ENVIRONMENT=production` and
  `ALLOW_DEMO_GUEST=false` so guests are rejected. Run the Supabase migrations
  in `backend/migrations/` and verify RLS yourself before real users.
- **Secrets:** API keys live only in hosting env / local `.env` (gitignored).
  Never zip or commit `.env`, `.venv`, `node_modules`, `dist` or `*.sqlite3`.
  Keys that were ever shared in a ZIP must be rotated.
- **Provider behaviour:** there is no per-request consent gate (owner decision);
  the app shows a plain notice that the document goes to the configured AI
  provider. The provider is pinned (no silent Gemini↔OpenAI fallback) and
  optional enrichments (Hugging Face NLP, RxNav drug lookup) follow server
  config only, default off.
- **Emergency safety:** deterministic English/Hindi/Hinglish emergency-phrase
  detection surfaces a "seek emergency care / call 112" escalation. Phrase lists
  and thresholds are **pending clinician review** before real-patient use; the
  app does not diagnose.

## Deploy: Render backend + Supabase data

1. **Supabase first:** create a project, enable Email auth, then run
   `backend/migrations/001_supabase_schema.sql`,
   `002_user_health_profile.sql` and `003_supabase_persistence.sql` in the
   SQL editor (in order). Migration 003 also creates the private
   `medical-documents` storage bucket. Verify RLS is enabled on all tables.
2. **Render:** New → Blueprint → connect this repo. `render.yaml` creates the
   Docker web service from `backend/` with health check `/health` and prompts
   for the secret env vars: `GEMINI_API_KEY` (rotated key), `SUPABASE_URL`,
   `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY` (secret, backend only),
   `FRONTEND_URL` (deployed frontend origin, for CORS). Production defaults
   in the blueprint: `ENVIRONMENT=production`, `ALLOW_DEMO_GUEST=false`,
   `SYNTHETIC_DEMO_MODE=false`.
3. **Frontend:** set `VITE_API_URL` to the Render service URL and
   `VITE_SUPABASE_URL` + `VITE_SUPABASE_ANON_KEY` (never the service-role
   key) in the frontend host env, then redeploy.
4. **Verify:** `GET /health` should show `"storage_backend": "supabase"`,
   `"synthetic_demo_mode": false`. Sign up, analyze a synthetic document,
   restart the Render service, and confirm history/reminders still exist.

Data behaviour: signed-in users' analyses, history, extracted lab fields,
reminders, notifications, push subscriptions, health profile, retention
setting and audit logs are stored in Supabase. Demo guests use local SQLite
only (ephemeral on Render — demo data is lost on restart, by design).
Original uploaded file bytes are **not** stored yet: `documents` rows are
metadata only (`storage_path` is null) and the bucket is ready for a future
upload step. The medicine-interaction lookup cache is also local/ephemeral.
