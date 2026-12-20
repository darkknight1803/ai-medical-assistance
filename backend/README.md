# AI Medical Assistant — FastAPI Backend

FastAPI backend for visual medical-document understanding and user-confirmed reminders.

## Document understanding

- Google Gemini Vision and OpenAI GPT-4o are supported document-understanding providers. Select the backend default with `VISION_PROVIDER=gemini` or `VISION_PROVIDER=openai`; the frontend can also select an available provider. No OCR engine, OCR endpoint, or OCR fallback is used.
- Gemini model discovery uses the configured server key and caches the current API-supported `generateContent` models briefly. By default it selects an available Flash model (preferring Flash-Lite); optionally set `VISION_MODEL` to a currently listed generation-capable model. No model ID is assumed to remain available.
- Original image content is sent as visual image input to Gemini. PDF pages are rendered to images and sent visually; PDF text is never extracted for analysis.
- Pydantic schemas validate Gemini's structured output. Illegible prescription details and dates remain uncertain instead of being inferred.
- `POST /api/analyze/drawing` accepts one validated JPG, PNG, or WEBP image and returns a structured, non-diagnostic drawing explanation. It uses the same server-side Gemini configuration, authentication, rate limiting, and user-owned history as document analysis.
- Drawing reports include visible observations, a cautious possible interpretation, general educational context, next steps, uncertainty notes, and clearly separated visible-region explanations. The frontend reuses the existing multilingual voice, text-to-speech, and grounded document chat endpoints.
- Uploaded image bytes are processed in memory and are not saved with analysis history; only the structured analysis is retained. Users can delete saved analyses through the existing document deletion endpoint.
- Reminders are not created automatically from model output. A user must review and confirm the details and schedule.
- Reminder and notification records use the existing SQLite database and are isolated by user/session identifier.

## Local setup (Windows PowerShell)

```powershell
cd "D:\Affiliate Messo\AI Medical\AI Medical\AI Medical\backend"
copy .env.example .env
python -m pip install -r requirements.txt
```

Set `GEMINI_API_KEY` (for Gemini) or `OPENAI_API_KEY` (for OpenAI), and choose `VISION_PROVIDER=gemini` or `VISION_PROVIDER=openai` in `backend/.env`, then run:

```powershell
python -m uvicorn app.main:app --reload --port 8000
```

API keys must remain in the backend environment; do not put them in the frontend `.env` or any `VITE_*` variable. If a key has been shared publicly, revoke it and use a newly generated key.

The API docs are available at `http://127.0.0.1:8000/docs`.

## Web Push setup

Browser push requires HTTPS (except localhost) and server-side VAPID keys. Configure:

- `VAPID_PUBLIC_KEY`: base64url-encoded application server key (the frontend receives this public value).
- `VAPID_PRIVATE_KEY`: path to the generated private PEM file; keep it outside the repository.
- `VAPID_SUBJECT`: contact URI, such as `mailto:admin@example.com`.
- `PUSH_SUBSCRIPTION_ENCRYPTION_KEY`: Fernet key used to encrypt saved push subscriptions.

Generate the VAPID pair in a private directory outside the project. The command prints the public application server key:

```powershell
$keys = Join-Path $env:USERPROFILE "ai-medical-vapid"
New-Item -ItemType Directory -Force $keys | Out-Null
Push-Location $keys
vapid --gen --applicationServerKey
Pop-Location
```

Set `VAPID_PRIVATE_KEY` to the generated `private_key.pem` path and `VAPID_PUBLIC_KEY` to the printed application server key. Generate a Fernet encryption key separately:

```powershell
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

When VAPID or encryption configuration is absent, in-app notifications and reminder scheduling continue to work; browser push remains disabled. For production, set `ALLOW_DEMO_GUEST=false` and use the configured Supabase authentication.

## Tests

```bash
python -m pytest -q
```

## Evaluation Benchmark

Generate the 100-sample synthetic dataset (40 lab reports, 40 prescriptions, 10 diagrams, 10 multi-page PDFs):

```bash
python -m datasets.synthetic.generate_samples
```

Run the benchmark offline using the mock provider (`--mock`, no API keys required) or against the configured live Vision AI provider:

```bash
python -m evaluation.run_benchmark --mock
# Or live:
python -m evaluation.run_benchmark
```

Results are written to `backend/evaluation/results/benchmark_<timestamp>.json` and `backend/evaluation/results/results.md`.

## Local Biomedical NLP Setup (BioBERT, BioGPT, BART-MNLI)

To run the NLP pipeline locally (CPU by default, or CUDA / Apple MPS automatically when available):

```bash
pip install torch transformers
```

Set these environment variables in `backend/.env`:

```env
ENABLE_NLP_ENRICHMENT=true
USE_LOCAL_NLP_MODELS=true
NLP_WARMUP=true
NLP_TIMEOUT_SECONDS=15
```

Or use the Hugging Face Inference API instead by setting `HF_API_TOKEN=hf_...` with `USE_LOCAL_NLP_MODELS=false`. Check live model status at `GET /api/nlp/status`.

## Provider pinning & enrichments

Analyze, batch, chat, voice and drawing requests proceed directly — there is
no per-request consent gate. Legacy consent fields sent by older clients are
ignored.

- The selected/configured AI provider (Gemini or OpenAI) is pinned: a failed
  provider call does not silently fall back to the other vendor; failures
  surface honestly in the error detail.
- Optional third-party enrichments (Hugging Face NLP, RxNorm/RxNav public
  drug lookup) follow server config only (`ENABLE_NLP_ENRICHMENT` /
  `ENABLE_PUBLIC_DRUG_LOOKUP`, both default `false`). Server-side
  Edge-TTS / Indic TTS run when the user requests speech via
  `/api/voice/synthesize` and `/api/voice/drawing-synthesize`.

Optional `user_text` form field on analyze/batch carries the user's own
symptom description for emergency scanning.

## Emergency detection — CLINICIAN REVIEW REQUIRED

`app/services/emergency_service.py` deterministically scans extracted text,
chief complaints, the user's own words and chat questions for emergency
phrases in English, Hindi (Devanagari) and Hinglish: chest pain, breathing
difficulty, stroke signs, severe bleeding, unconsciousness, suicidal intent.
Responses carry `emergency_alert` (`null` or
`{detected, category, message, action}`) with seek-emergency-care / call 112
(India) wording and no diagnosis. **These phrase lists and wordings are an
engineering safety net, not clinically validated triage; a qualified
clinician must review and sign them off before real-patient use.** Detection
is biased toward false positives over false negatives; simple local negation
("no chest pain", "seene me dard nahi hai") is handled, complex negation and
historical mentions are not.

## Auth & push endpoints

With `ALLOW_DEMO_GUEST=false` (the production default), guest/no-token
requests are rejected `401` on history, documents, analyze, reminders and
all other user routes; a Supabase Bearer token is required and all records
are ownership-scoped by user id. Web Push subscription endpoints are
allowlisted to known push services (FCM, Mozilla autopush, Apple Web Push,
Microsoft WNS) over https to prevent SSRF at delivery time. Uploads are read
in chunks with a hard size cap (`413` when exceeded) before validation.
