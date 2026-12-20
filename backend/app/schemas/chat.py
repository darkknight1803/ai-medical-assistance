"""Translation, document Q&A chatbot, and session history schemas."""

from pydantic import BaseModel, Field

from app.schemas.analysis import AnalysisResultResponse, MedicalDrawingExplanation
from app.schemas.emergency import EmergencyAlert


class TranslateRequest(BaseModel):
    """Request to translate an already validated analysis into a target language."""

    analysis: AnalysisResultResponse
    target_language: str = Field(min_length=2, max_length=40)
    vision_provider: str | None = None


class TranslateResponse(BaseModel):
    """Translated explanation preserving original medicine names, numbers, and units."""

    target_language: str
    target_language_code: str | None = None
    translated_summary: str
    test_explanations: list[str] = Field(default_factory=list)
    medicine_explanations: list[str] = Field(default_factory=list)
    diagram_descriptions: list[str] = Field(default_factory=list)
    drawing_explanation: MedicalDrawingExplanation | None = None
    translated_complaints: list[str] = Field(default_factory=list)
    translated_advised_tests: list[str] = Field(default_factory=list)
    translated_abbreviation_notes: list[list[str]] = Field(default_factory=list)
    translated_medicine_categories: list[str | None] = Field(default_factory=list)
    translated_medicine_instructions: list[str | None] = Field(default_factory=list)
    translated_disclaimer: str | None = None
    translated_warnings: list[str] = Field(default_factory=list)
    preserved_notice: str = (
        "Original medicine names, numeric values, and clinical units are preserved verbatim."
    )


class UiTranslateRequest(BaseModel):
    """Batch UI-label translation request."""

    target_language: str = Field(min_length=2, max_length=40)
    strings: dict[str, str] = Field(min_length=1, max_length=300)
    vision_provider: str | None = None


class UiTranslateResponse(BaseModel):
    target_language: str
    target_language_code: str
    strings: dict[str, str]


class ChatRequest(BaseModel):
    """Document-grounded question request."""

    analysis_id: str | None = None
    analysis_context: AnalysisResultResponse
    question: str = Field(min_length=2, max_length=600)
    language: str = "en"
    vision_provider: str | None = None


class ChatResponse(BaseModel):
    """Safe grounded chatbot answer."""

    answer: str
    grounded_fields: list[str] = Field(default_factory=list)
    blocked_reason: str | None = None
    emergency_alert: EmergencyAlert | None = None
    safety_notice: str = (
        "Answers are grounded strictly in the validated document information. "
        "Consult a healthcare professional for medical advice."
    )


class HistoryEntry(BaseModel):
    """Compact summary item for the user's analysis history library."""

    analysis_id: str
    filename: str
    document_type: str
    language: str
    page_count: int
    created_at: str
    summary: str
