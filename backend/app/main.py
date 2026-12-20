"""FastAPI entrypoint wiring CORS, rate limiting, security headers, and API routers."""

import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from app.api.routes_analyze import router as analyze_router
from app.api.routes_documents import router as documents_router
from app.api.routes_health import router as health_router
from app.api.routes_insights import router as insights_router
from app.api.routes_reminders import router as reminders_router
from app.api.routes_voice import router as voice_router
from app.core.config import get_settings
from app.core.security import limiter
from app.services.nlp_models_service import warmup_nlp_models
from app.services.reminder_service import reminder_scheduler
from app.services.storage_service import (
    migrate_encrypt_existing_analyses,
    retention_cleanup_scheduler,
)
from app.services.vision_adapter import probe_gemini_models_on_startup

settings = get_settings()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    migrate_encrypt_existing_analyses()
    await asyncio.to_thread(probe_gemini_models_on_startup, settings)
    await warmup_nlp_models(settings)
    scheduler_task = asyncio.create_task(reminder_scheduler(settings))
    retention_task = asyncio.create_task(retention_cleanup_scheduler())
    try:
        yield
    finally:
        for task in (scheduler_task, retention_task):
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass


_OPENAPI_TAGS = [
    {"name": "Health", "description": "Service readiness, provider availability, and root metadata."},
    {"name": "Documents", "description": "Magic-byte file upload validation and page inspection."},
    {"name": "Analyze", "description": "Multimodal Vision AI extraction for reports, prescriptions, and diagrams."},
    {"name": "Insights & History", "description": "Translation, grounded Q&A, lab value trends, user health profile, retention, and audit logs."},
    {"name": "Voice Assistant", "description": "Audio transcription and neural speech synthesis."},
    {"name": "Reminders & Notifications", "description": "User-confirmed medication reminders, notifications, and Web Push."},
]

app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description=(
        "Multimodal Vision AI medical document understanding, safety screening, "
        "lab trend tracking, and user-confirmed medication reminder API."
    ),
    openapi_tags=_OPENAPI_TAGS,
    docs_url="/docs" if settings.environment == "development" else None,
    redoc_url="/redoc" if settings.environment == "development" else None,
    lifespan=lifespan,
)

app.state.limiter = limiter


@app.middleware("http")
async def security_headers(request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Cache-Control", "no-store")
    return response
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

is_dev = settings.environment == "development"
dev_origin_regex = (
    r"^https?://(localhost|127\.0\.0\.1|\[::1\]|192\.168\.\d+\.\d+|10\.\d+\.\d+\.\d+)(:\d+)?$"
    if is_dev
    else None
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_origin_regex=dev_origin_regex,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["*"] if is_dev else ["Authorization", "Content-Type", "Accept", "X-Guest-Session"],
    allow_private_network=is_dev,
)

app.include_router(health_router)
app.include_router(documents_router)
app.include_router(analyze_router)
app.include_router(insights_router)
app.include_router(voice_router)
app.include_router(reminders_router)
