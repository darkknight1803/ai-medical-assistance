"""Health and readiness check endpoints."""

from fastapi import APIRouter, Depends

from app.core.config import Settings, get_settings
from app.schemas.common import HealthResponse
from app.services import supabase_store
from app.services.nlp_models_service import get_nlp_readiness, get_nlp_status
from app.services.vision_adapter import get_vision_provider

router = APIRouter(tags=["Health"])


@router.get("/", summary="Root welcome payload")
@router.head("/", include_in_schema=False)
def root(settings: Settings = Depends(get_settings)) -> dict:
    """Confirm the backend server is reachable."""
    return {
        "message": settings.app_name,
        "docs": "/docs",
        "health": "/health",
    }


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Health & AI readiness",
    responses={
        200: {
            "description": "Backend health and configured Vision AI provider status",
            "content": {
                "application/json": {
                    "example": {
                        "status": "healthy",
                        "app_name": "AI Medical Assistant API",
                        "version": "1.0.0",
                        "vision_provider": "gemini",
                        "vision_model": "auto (available Gemini Flash model)",
                        "provider_configured": True,
                        "available_providers": {"gemini": True, "openai": False},
                        "synthetic_demo_mode": True,
                        "traditional_ocr_used": False,
                    }
                }
            },
        }
    },
)
@router.head("/health", include_in_schema=False)
def health_check(settings: Settings = Depends(get_settings)) -> HealthResponse:
    """Return service health and honest provider configuration status."""
    provider = get_vision_provider(settings)
    available = {
        "gemini": bool(settings.gemini_key_pool),
        "openai": bool(settings.openai_api_key.strip()),
    }
    is_ready = available.get(provider.provider_name, False)
    return HealthResponse(
        status="healthy",
        app_name=settings.app_name,
        version=settings.app_version,
        vision_provider=provider.provider_name,
        vision_model=provider.model_name,
        provider_configured=is_ready,
        available_providers=available,
        nlp_models=get_nlp_readiness(settings),
        synthetic_demo_mode=settings.synthetic_demo_mode,
        traditional_ocr_used=False,
        storage_backend="supabase" if supabase_store.supabase_configured(settings) else "sqlite",
    )


@router.get("/api/nlp/status", summary="Live Biomedical NLP pipeline status")
def nlp_status(settings: Settings = Depends(get_settings)) -> dict:
    """Return active NLP mode (off/hf_api/local), model load states, and any error without tokens."""
    return get_nlp_status(settings)
