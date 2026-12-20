"""Grounded translation, document chatbot, and user-owned analysis history routes."""

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel

from app.api.routes_analyze import _select_provider, resolve_vision_provider
from app.core.config import Settings, get_settings
from app.core.security import AuthenticatedUser, get_current_user, limiter
from app.schemas.analysis import AnalysisResultResponse
from app.schemas.chat import (
    ChatRequest,
    ChatResponse,
    HistoryEntry,
    TranslateRequest,
    TranslateResponse,
    UiTranslateRequest,
    UiTranslateResponse,
)
from app.schemas.voice import (
    VoiceExplainRequest,
    VoiceExplainResponse,
    VoiceExplainSelectedRequest,
    VoiceExplainSelectedResponse,
)
from app.services.chat_service import answer_document_question
from app.services.storage_service import (
    delete_analysis_record,
    get_analysis_record,
    get_retention_days,
    list_audit_logs,
    list_user_history,
    record_audit_log,
    set_retention_days,
)
from app.services.trend_service import (
    get_trend,
    list_trend_labels,
    summarize_trend,
)
from app.services.lab_synonyms import normalize_lab_test_name
from app.services.profile_service import (
    UserHealthProfile,
    get_user_profile,
    save_user_profile,
)
from app.services.translation_service import translate_analysis, translate_ui_strings
from app.services.voice_service import (
    generate_full_voice_explanation,
    generate_selected_item_explanation,
)
from app.services.vision_adapter import (
    BaseVisionProvider,
    ProviderRateLimitError,
    ProviderExecutionError,
    ProviderNotConfiguredError,
)

router = APIRouter(prefix="/api", tags=["Insights & History"])


@router.post("/translate", response_model=TranslateResponse)
@limiter.limit("30/minute")
async def translate_document_explanations(
    request: Request,  # noqa: ARG001
    body: TranslateRequest,
    _user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
    provider: BaseVisionProvider = Depends(resolve_vision_provider),
) -> TranslateResponse:
    """Translate validated explanations while preserving original medicine names/units."""
    active_provider = _select_provider(provider, settings, body.vision_provider)
    try:
        return await translate_analysis(
            analysis=body.analysis,
            target_language=body.target_language,
            provider=active_provider,
        )
    except ProviderNotConfiguredError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except ProviderRateLimitError as exc:
        raise HTTPException(
            status_code=429,
            detail={"error": "rate_limited", "message": str(exc)},
            headers={"Retry-After": "60"},
        ) from exc
    except ProviderExecutionError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc


@router.post("/translate-ui", response_model=UiTranslateResponse)
@limiter.limit("30/minute")
async def translate_ui_labels(
    request: Request,  # noqa: ARG001
    body: UiTranslateRequest,
    _user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
    provider: BaseVisionProvider = Depends(resolve_vision_provider),
) -> UiTranslateResponse:
    """Translate batches of frontend labels into the user's selected language."""
    active_provider = _select_provider(provider, settings, body.vision_provider)
    try:
        strings = await translate_ui_strings(
            strings=body.strings,
            target_language=body.target_language,
            provider=active_provider,
        )
        lang_code = body.target_language.strip().lower()
        return UiTranslateResponse(
            target_language=body.target_language,
            target_language_code=lang_code,
            strings=strings,
        )
    except ProviderNotConfiguredError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ProviderRateLimitError as exc:
        raise HTTPException(
            status_code=429,
            detail={"error": "rate_limited", "message": str(exc)},
            headers={"Retry-After": "60"},
        ) from exc
    except ProviderExecutionError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/chat", response_model=ChatResponse)
@limiter.limit("20/minute")
async def chat_with_document(
    request: Request,  # noqa: ARG001
    body: ChatRequest,
    _user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
    provider: BaseVisionProvider = Depends(resolve_vision_provider),
) -> ChatResponse:
    """Answer document questions grounded strictly in validated extracted JSON.

    Emergency wording in the question short-circuits inside
    answer_document_question before any provider call.
    """
    active_provider = _select_provider(provider, settings, body.vision_provider)
    try:
        return await answer_document_question(
            analysis=body.analysis_context,
            question=body.question,
            language=body.language,
            provider=active_provider,
            settings=settings,
        )
    except ProviderNotConfiguredError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except ProviderRateLimitError as exc:
        raise HTTPException(
            status_code=429,
            detail={"error": "rate_limited", "message": str(exc)},
            headers={"Retry-After": "60"},
        ) from exc
    except ProviderExecutionError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/voice/explain", response_model=VoiceExplainResponse)
@limiter.limit("30/minute")
async def explain_document_by_voice(
    request: Request,  # noqa: ARG001
    body: VoiceExplainRequest,
    _user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
    provider: BaseVisionProvider = Depends(resolve_vision_provider),
) -> VoiceExplainResponse:
    """Generate a segmented, safety-checked spoken explanation of the full analysis."""
    active_provider = _select_provider(provider, settings, body.vision_provider)
    try:
        return await generate_full_voice_explanation(
            analysis=body.analysis_context,
            language=body.language,
            provider=active_provider,
            document_filter=body.document_filter,
        )
    except ProviderNotConfiguredError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ProviderRateLimitError as exc:
        raise HTTPException(
            status_code=429,
            detail={"error": "rate_limited", "message": str(exc)},
            headers={"Retry-After": "60"},
        ) from exc
    except ProviderExecutionError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/voice/explain-selected", response_model=VoiceExplainSelectedResponse)
@limiter.limit("45/minute")
async def explain_selected_item_by_voice(
    request: Request,  # noqa: ARG001
    body: VoiceExplainSelectedRequest,
    _user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
    provider: BaseVisionProvider = Depends(resolve_vision_provider),
) -> VoiceExplainSelectedResponse:
    """Explain only the exact medical item selected in the React findings view."""
    active_provider = _select_provider(provider, settings, body.vision_provider)
    try:
        return await generate_selected_item_explanation(body, active_provider)
    except ProviderNotConfiguredError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ProviderRateLimitError as exc:
        raise HTTPException(
            status_code=429,
            detail={"error": "rate_limited", "message": str(exc)},
            headers={"Retry-After": "60"},
        ) from exc
    except ProviderExecutionError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get("/history", response_model=list[HistoryEntry])
async def get_analysis_history(
    user: AuthenticatedUser = Depends(get_current_user),
) -> list[HistoryEntry]:
    """List saved analyses owned by the current authenticated user or guest."""
    return list_user_history(user_id=user.user_id)


@router.get("/results/{analysis_id}", response_model=AnalysisResultResponse)
async def get_single_result(
    request: Request,
    analysis_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
) -> AnalysisResultResponse:
    """Fetch a stored analysis strictly checking resource ownership."""
    record = get_analysis_record(analysis_id=analysis_id, user_id=user.user_id)
    if not record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Analysis result not found for this user.",
        )
    record_audit_log(
        user_id=user.user_id,
        action="view_result",
        resource_id=analysis_id,
        ip_address=request.client.host if request.client else None,
    )
    return record


@router.delete("/documents/{analysis_id}")
async def delete_document_and_analysis(
    request: Request,
    analysis_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    """Delete an analysis owned by the current user."""
    deleted = delete_analysis_record(analysis_id=analysis_id, user_id=user.user_id)
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document/analysis not found for this user.",
        )
    record_audit_log(
        user_id=user.user_id,
        action="delete_document",
        resource_id=analysis_id,
        ip_address=request.client.host if request.client else None,
    )
    return {"deleted": True, "analysis_id": analysis_id}


@router.get("/trends", response_model=list[str])
async def get_available_trends(
    user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> list[str]:
    """Return canonical lab test labels with 2 or more data points for the user."""
    return list_trend_labels(user_id=user.user_id, settings=settings)


@router.get("/trends/{label:path}")
async def get_lab_trend(
    label: str,
    user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> dict:
    """Return chronologically sorted data points and a non-diagnostic summary for a lab test."""
    canonical = normalize_lab_test_name(label)
    points = get_trend(user_id=user.user_id, canonical_label=canonical, settings=settings)
    return {
        "label": canonical,
        "points": points,
        "summary": summarize_trend(canonical, points),
    }


@router.get("/profile", response_model=UserHealthProfile)
async def fetch_profile(
    user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> UserHealthProfile:
    """Return the user's saved allergy and health condition profile."""
    return get_user_profile(user.user_id, settings=settings)


@router.put("/profile", response_model=UserHealthProfile)
async def update_profile(
    request: Request,
    body: UserHealthProfile,
    user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> UserHealthProfile:
    """Save the user's allergy and health condition profile."""
    saved = save_user_profile(user.user_id, body, settings=settings)
    record_audit_log(
        user_id=user.user_id,
        action="update_profile",
        resource_id=user.user_id,
        ip_address=request.client.host if request.client else None,
    )
    return saved


class RetentionSettingRequest(BaseModel):
    retention_days: int | None = None


@router.get("/retention")
async def get_retention_setting(
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    """Return user's retention setting (7, 30, 90 days, or null for 'keep')."""
    days = get_retention_days(user.user_id)
    return {"retention_days": days, "mode": str(days) if days else "keep"}


@router.put("/retention")
async def update_retention_setting(
    request: Request,
    body: RetentionSettingRequest,
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    """Update user's retention setting (7, 30, 90, or null for 'keep')."""
    try:
        days = set_retention_days(user.user_id, body.retention_days)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    record_audit_log(
        user_id=user.user_id,
        action="update_retention",
        resource_id=str(days) if days else "keep",
        ip_address=request.client.host if request.client else None,
    )
    return {"retention_days": days, "mode": str(days) if days else "keep"}


@router.get("/audit-logs")
async def get_user_audit_logs(
    user: AuthenticatedUser = Depends(get_current_user),
) -> list[dict]:
    """Return the last 50 audit log entries for the current user."""
    return list_audit_logs(user.user_id, limit=50)
