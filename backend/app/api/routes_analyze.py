"""Multimodal document analysis routes sharing one unified validation/pipeline helper.

Requests proceed directly on the configured provider (pinned: no silent
cross-vendor fallback). Optional enrichments (HF NLP / RxNav) follow server
config only and default off. Legacy consent form fields sent by older
clients are ignored. Optional ``user_text`` is the user's own description
of symptoms, scanned deterministically for emergency phrases.
"""

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status

from app.core.config import Settings, get_settings
from app.core.security import AuthenticatedUser, get_current_user, limiter
from app.schemas.analysis import AnalysisResultResponse
from app.services.analysis_pipeline import (
    run_batch_document_analysis,
    run_document_analysis,
)
from app.services.emergency_service import detect_emergency
from app.services.upload_validator import read_upload_capped, validate_upload_bytes
from app.services.reminder_service import create_analysis_notification
from app.services.vision_adapter import (
    BaseVisionProvider,
    FallbackVisionProvider,
    ProviderRateLimitError,
    ProviderExecutionError,
    ProviderNotConfiguredError,
    get_vision_provider,
)

router = APIRouter(tags=["Analyze"])


def resolve_vision_provider(settings: Settings = Depends(get_settings)) -> BaseVisionProvider:
    """FastAPI dependency allowing clean test overrides of the AI provider.

    Pinned: no fallback vendor is wired here or in _select_provider, so a
    request stays on the configured provider.
    """
    return get_vision_provider(settings)


def _select_provider(
    default_provider: BaseVisionProvider,
    settings: Settings,
    requested_provider: str | None,
) -> BaseVisionProvider:
    """Resolve the requested Vision AI provider (Gemini or OpenAI GPT-4o).

    Provider pinning: the selected/configured provider is used as-is, with
    no cross-vendor fallback. A fallback wrapper handed in is unwrapped to
    its primary so a failure never silently sends the document elsewhere.
    """
    if default_provider.provider_name.startswith("mock"):
        return default_provider
    if requested_provider:
        normalized = requested_provider.strip().lower()
        if normalized in ("gpt-4o", "gpt4o", "gpt_4o", "openai-gpt-4o"):
            normalized = "openai"
        if normalized not in ("gemini", "openai"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Unsupported document AI provider. Supported providers: gemini, openai (GPT-4o).",
            )
        return get_vision_provider(settings, override=normalized)
    if isinstance(default_provider, FallbackVisionProvider):
        return default_provider.primary
    return default_provider


def _provider_error_detail(
    error: str,
    message: str,
    user_text: str,
    extra: dict | None = None,
) -> dict:
    """Provider-error detail, with any emergency alert in user_text attached."""
    detail: dict = {"error": error, "message": message}
    if extra:
        detail.update(extra)
    alert = detect_emergency(user_text)
    if alert is not None:
        detail["emergency_alert"] = alert.model_dump()
    return detail


async def _execute_analysis(
    file: UploadFile,
    document_type: str,
    language: str,
    user: AuthenticatedUser,
    settings: Settings,
    provider: BaseVisionProvider,
    vision_provider: str | None = None,
    image_only: bool = False,
    user_text: str = "",
) -> AnalysisResultResponse:
    active_provider = _select_provider(provider, settings, vision_provider)
    raw_bytes = await read_upload_capped(file, settings.max_file_size_bytes)
    validated = validate_upload_bytes(
        data=raw_bytes,
        filename=file.filename,
        declared_mime=file.content_type,
        settings=settings,
    )
    if image_only and validated.kind != "image":
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Medical drawing analysis accepts image files only (JPG, PNG, or WEBP).",
        )

    try:
        result = await run_document_analysis(
            upload=validated,
            requested_document_type=document_type,
            target_language=language,
            user_id=user.user_id,
            settings=settings,
            provider=active_provider,
            user_text=user_text,
        )
        create_analysis_notification(user.user_id, result.analysis_id)
        return result
    except ProviderRateLimitError as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=_provider_error_detail("rate_limited", str(exc), user_text),
            headers={"Retry-After": "60"},
        ) from exc
    except ProviderNotConfiguredError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=_provider_error_detail(
                "vision_provider_not_configured",
                str(exc),
                user_text,
                extra={
                    "validated_document": {
                        "document_id": validated.document_id,
                        "filename": validated.filename,
                        "detected_mime": validated.detected_mime,
                        "page_count": validated.page_count,
                    }
                },
            ),
        ) from exc
    except ProviderExecutionError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=_provider_error_detail("vision_provider_error", str(exc), user_text),
        ) from exc


@router.post("/api/analyze/drawing", response_model=AnalysisResultResponse)
@limiter.limit("20/minute")
async def analyze_medical_drawing(
    request: Request,  # noqa: ARG001 - required by SlowAPI limiter
    file: UploadFile = File(...),
    language: str = Form("en"),
    vision_provider: str | None = Form(None),
    user_text: str = Form(""),
    user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
    provider: BaseVisionProvider = Depends(resolve_vision_provider),
) -> AnalysisResultResponse:
    """Analyze a hand-drawn medical image and return a structured, non-diagnostic explanation."""
    return await _execute_analysis(
        file,
        "Medical Drawing",
        language,
        user,
        settings,
        provider,
        vision_provider,
        image_only=True,
        user_text=user_text,
    )


@router.post("/api/analyze/auto", response_model=AnalysisResultResponse)
@router.post("/analyze", response_model=AnalysisResultResponse, include_in_schema=False)
@limiter.limit("20/minute")
async def analyze_auto(
    request: Request,  # noqa: ARG001 - required by SlowAPI limiter
    file: UploadFile = File(...),
    document_type: str = Form("Medical Report"),
    language: str = Form("en"),
    vision_provider: str | None = Form(None),
    user_text: str = Form(""),
    user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
    provider: BaseVisionProvider = Depends(resolve_vision_provider),
) -> AnalysisResultResponse:
    """Auto-classify and analyze a medical report, prescription, or diagram."""
    return await _execute_analysis(
        file,
        document_type,
        language,
        user,
        settings,
        provider,
        vision_provider,
        user_text=user_text,
    )


@router.post("/api/analyze/report", response_model=AnalysisResultResponse)
@limiter.limit("20/minute")
async def analyze_report(
    request: Request,  # noqa: ARG001
    file: UploadFile = File(...),
    language: str = Form("en"),
    vision_provider: str | None = Form(None),
    user_text: str = Form(""),
    user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
    provider: BaseVisionProvider = Depends(resolve_vision_provider),
) -> AnalysisResultResponse:
    """Analyze a printed medical/lab report."""
    return await _execute_analysis(
        file,
        "Medical Report",
        language,
        user,
        settings,
        provider,
        vision_provider,
        user_text=user_text,
    )


@router.post("/api/analyze/prescription", response_model=AnalysisResultResponse)
@limiter.limit("20/minute")
async def analyze_prescription(
    request: Request,  # noqa: ARG001
    file: UploadFile = File(...),
    language: str = Form("en"),
    vision_provider: str | None = Form(None),
    user_text: str = Form(""),
    user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
    provider: BaseVisionProvider = Depends(resolve_vision_provider),
) -> AnalysisResultResponse:
    """Analyze a handwritten prescription with two-pass verification."""
    return await _execute_analysis(
        file,
        "Prescription",
        language,
        user,
        settings,
        provider,
        vision_provider,
        user_text=user_text,
    )


@router.post("/api/analyze/diagram", response_model=AnalysisResultResponse)
@limiter.limit("20/minute")
async def analyze_diagram(
    request: Request,  # noqa: ARG001
    file: UploadFile = File(...),
    language: str = Form("en"),
    vision_provider: str | None = Form(None),
    user_text: str = Form(""),
    user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
    provider: BaseVisionProvider = Depends(resolve_vision_provider),
) -> AnalysisResultResponse:
    """Analyze medical diagrams, labels, arrows, and annotations."""
    return await _execute_analysis(
        file,
        "Diagram",
        language,
        user,
        settings,
        provider,
        vision_provider,
        user_text=user_text,
    )


@router.post("/api/analyze/batch", response_model=AnalysisResultResponse)
@limiter.limit("10/minute")
async def analyze_multiple_documents(
    request: Request,  # noqa: ARG001
    files: list[UploadFile] = File(...),
    document_type: str = Form("Medical Report"),
    language: str = Form("en"),
    vision_provider: str | None = Form(None),
    user_text: str = Form(""),
    user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
    provider: BaseVisionProvider = Depends(resolve_vision_provider),
) -> AnalysisResultResponse:
    """Analyze related documents together; combined result persisted as returned.

    Cross-document medicine interaction/duplicate checks run across all
    documents in the batch (see run_batch_document_analysis).
    """
    if not files:
        raise HTTPException(status_code=400, detail="At least one document is required.")
    if len(files) > 10:
        raise HTTPException(status_code=400, detail="A maximum of 10 documents may be uploaded together.")

    active_provider = _select_provider(provider, settings, vision_provider)
    validated_uploads = []
    for upload in files:
        raw_bytes = await read_upload_capped(upload, settings.max_file_size_bytes)
        validated_uploads.append(
            validate_upload_bytes(
                data=raw_bytes,
                filename=upload.filename,
                declared_mime=upload.content_type,
                settings=settings,
            )
        )

    try:
        result = await run_batch_document_analysis(
            uploads=validated_uploads,
            requested_document_type=document_type,
            target_language=language,
            user_id=user.user_id,
            settings=settings,
            provider=active_provider,
            user_text=user_text,
        )
    except ProviderRateLimitError as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=_provider_error_detail("rate_limited", str(exc), user_text),
            headers={"Retry-After": "60"},
        ) from exc
    except ProviderNotConfiguredError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=_provider_error_detail("vision_provider_not_configured", str(exc), user_text),
        ) from exc
    except ProviderExecutionError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=_provider_error_detail("vision_provider_error", str(exc), user_text),
        ) from exc
    create_analysis_notification(user.user_id, result.analysis_id)
    return result
