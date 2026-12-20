"""Document upload and preprocessing Pydantic schemas."""

from pydantic import BaseModel, Field


class QualityMetrics(BaseModel):
    """Non-destructive visual quality checks on the uploaded document/page."""

    status: str = Field(description="clear | slightly_blurry | blurry | low_light")
    blur_score: float = Field(ge=0.0)
    quality_score: float = Field(default=0.85, ge=0.0, le=1.0)
    brightness: float = Field(ge=0.0, le=255.0)
    width: int = Field(gt=0)
    height: int = Field(gt=0)
    rotation_applied: int = Field(default=0, description="EXIF rotation degrees fixed")
    warnings: list[str] = Field(default_factory=list)


class PagePreviewMeta(BaseModel):
    """Metadata for a single rendered document page."""

    page_number: int = Field(ge=1)
    width: int = Field(gt=0)
    height: int = Field(gt=0)
    quality: QualityMetrics


class UploadSummaryResponse(BaseModel):
    """Response returned by /api/documents/upload."""

    document_id: str
    filename: str
    detected_mime: str
    file_size_bytes: int
    page_count: int
    pages: list[PagePreviewMeta] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
