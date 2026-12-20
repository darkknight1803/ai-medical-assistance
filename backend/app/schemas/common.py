"""Common enumerations and top-level response schemas."""

from typing import Literal

from pydantic import BaseModel, Field

DocumentCategory = Literal[
    "medical_report",
    "prescription",
    "diagram",
    "mixed",
    "unknown",
]

ReadabilityLevel = Literal["clear", "partial", "unreadable"]

ReliabilityLevel = Literal[
    "high_reliability",
    "needs_verification",
    "unreadable_flagged",
]

RangeStatus = Literal[
    "below_report_range",
    "within_report_range",
    "above_report_range",
    "range_not_provided",
    "invalid_range",
    "unknown",
]


class HealthResponse(BaseModel):
    """Health and provider readiness payload."""

    status: str = "healthy"
    app_name: str
    version: str
    vision_provider: str
    vision_model: str
    provider_configured: bool
    available_providers: dict[str, bool] = Field(default_factory=dict)
    nlp_models: dict[str, str | bool] = Field(default_factory=dict)
    synthetic_demo_mode: bool
    traditional_ocr_used: bool = False
    # "supabase" = signed-in user data persists in Supabase;
    # "sqlite" = local/ephemeral only (demo). Never includes keys/URLs.
    storage_backend: str = "sqlite"


class ErrorDetail(BaseModel):
    """Consistent structured API error body."""

    error: str
    detail: str
    hints: list[str] = Field(default_factory=list)
