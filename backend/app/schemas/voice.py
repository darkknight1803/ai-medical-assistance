"""Pydantic schemas for AI Medical Voice Assistant explanations and transcription."""

from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.analysis import AnalysisResultResponse

DrawingTTSLanguage = Literal["en", "hi", "bn", "or"]

VoiceSegmentCategory = Literal[
    "overview",
    "document",
    "test",
    "medicine",
    "diagram",
    "uncertainty",
    "safety",
]

SelectedItemType = Literal[
    "test",
    "medicine",
    "dosage",
    "abbreviation",
    "handwriting",
    "diagram",
    "advised_test",
    "complaint",
    "custom",
]


class VoiceExplanationSegment(BaseModel):
    """One narrated chapter/section of the full document voice explanation."""

    id: str
    title: str
    category: VoiceSegmentCategory = "overview"
    source_filename: str | None = None
    spoken_text: str
    sentences: list[str] = Field(default_factory=list)
    grounded_facts: list[str] = Field(default_factory=list)
    needs_verification: bool = False
    highlight_key: str | None = None


class VoiceExplainRequest(BaseModel):
    """Request to generate an easy-to-understand spoken explanation of analyzed documents."""

    analysis_context: AnalysisResultResponse
    language: str = Field(default="en", min_length=2, max_length=40)
    document_filter: str | None = None
    vision_provider: str | None = None


class VoiceExplainResponse(BaseModel):
    """Segmented, natural-language voice script with sentence splits and safety disclaimers."""

    language_code: str
    language_name: str
    speech_locale: str
    intro_greeting: str
    segments: list[VoiceExplanationSegment] = Field(default_factory=list)
    full_script: str
    safety_notice: str
    fallback_used: bool = False


class VoiceExplainSelectedRequest(BaseModel):
    """Request to explain a single user-selected medical item in simple spoken words."""

    analysis_context: AnalysisResultResponse
    item_type: SelectedItemType
    item_index: int | None = None
    sub_value: str | None = None
    custom_text: str | None = None
    source_filename: str | None = None
    language: str = Field(default="en", min_length=2, max_length=40)
    vision_provider: str | None = None


class VoiceExplainSelectedResponse(BaseModel):
    """Focused, non-diagnostic spoken explanation for one selected medical item."""

    item_type: str
    item_title: str
    language_code: str
    language_name: str
    speech_locale: str
    spoken_text: str
    sentences: list[str] = Field(default_factory=list)
    document_facts: list[str] = Field(default_factory=list)
    educational_meaning: str
    uncertainty_note: str | None = None
    needs_verification: bool = False
    safety_notice: str
    fallback_used: bool = False


class VoiceTranscribeResponse(BaseModel):
    """Audio speech-to-text transcription response for voice Q&A input."""

    transcript: str
    language: str
    confidence_note: str | None = None


class DrawingSpeechSynthesisRequest(BaseModel):
    """Validated request for the drawing analyzer's server-side Indic TTS fallback."""

    text: str = Field(min_length=1, max_length=12000)
    language: DrawingTTSLanguage
