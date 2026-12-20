"""Document upload validation and non-destructive preprocessing route."""

from fastapi import APIRouter, Depends, File, Request, UploadFile

from app.core.config import Settings, get_settings
from app.core.security import AuthenticatedUser, get_current_user, limiter
from app.schemas.document import PagePreviewMeta, UploadSummaryResponse
from app.services.analysis_pipeline import prepare_document_pages
from app.services.upload_validator import read_upload_capped, validate_upload_bytes

router = APIRouter(prefix="/api/documents", tags=["Documents"])


@router.post("/upload", response_model=UploadSummaryResponse)
@limiter.limit("30/minute")
async def upload_and_inspect_document(
    request: Request,  # noqa: ARG001 - required by SlowAPI limiter
    file: UploadFile = File(...),
    _user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> UploadSummaryResponse:
    """Validate file signature, render PDF pages if needed, and compute quality metrics."""
    raw_bytes = await read_upload_capped(file, settings.max_file_size_bytes)
    validated = validate_upload_bytes(
        data=raw_bytes,
        filename=file.filename,
        declared_mime=file.content_type,
        settings=settings,
    )
    pages = prepare_document_pages(validated)
    page_metas = [
        PagePreviewMeta(
            page_number=p.page_number,
            width=p.quality.width,
            height=p.quality.height,
            quality=p.quality,
        )
        for p in pages
    ]
    all_warnings = list(dict.fromkeys(w for p in pages for w in p.quality.warnings))
    return UploadSummaryResponse(
        document_id=validated.document_id,
        filename=validated.filename,
        detected_mime=validated.detected_mime,
        file_size_bytes=len(validated.raw_bytes),
        page_count=validated.page_count,
        pages=page_metas,
        warnings=all_warnings,
    )
