"""Structured Pydantic schemas for Vision AI extraction, validation, and responses."""

from typing import Any, Literal

from pydantic import BaseModel, Field

from app.schemas.common import (
    DocumentCategory,
    RangeStatus,
    ReadabilityLevel,
    ReliabilityLevel,
)
from app.schemas.document import PagePreviewMeta, QualityMetrics
from app.schemas.emergency import EmergencyAlert


class ReferenceRange(BaseModel):
    """Reference bounds strictly as printed on the uploaded report."""

    lower: float | None = None
    upper: float | None = None
    raw: str | None = None


class RawExtractedTest(BaseModel):
    """Unvalidated lab/vital field extracted directly by Vision AI."""

    name: str | None = None
    value: float | str | None = None
    unit: str | None = None
    reference_range: ReferenceRange | None = None
    source_text: str | None = None
    readability: ReadabilityLevel = "partial"
    page_number: int = 1
    bbox: list[float] | None = Field(default=None, description="Normalized [x, y, w, h] in 0..1 range")


class RawExtractedMedicine(BaseModel):
    """Unvalidated prescription medication line extracted directly by Vision AI."""

    name: str | None = None
    dosage: str | None = None
    strength: str | None = None
    frequency: str | None = None
    duration: str | None = None
    instructions: str | None = None
    timings: list[str] = Field(default_factory=list)
    food_instruction: str | None = None
    schedule: dict[str, Any] | None = None
    start_date: str | None = None
    end_date: str | None = None
    visual_confidence: Literal["high", "medium", "low", "unknown"] = "unknown"
    uncertain: bool = False
    uncertainty_reason: str | None = None
    source_text: str | None = None
    readability: ReadabilityLevel = "partial"
    page_number: int = 1
    bbox: list[float] | None = Field(default=None, description="Normalized [x, y, w, h] in 0..1 range")


class DiagramNode(BaseModel):
    """Structured conceptual node inside a visible medical diagram or sketch."""

    id: str
    label: str
    role: Literal["region", "highlight", "process", "source"] = "region"


class DiagramEdge(BaseModel):
    """Directional connection or pointer arrow inside a diagram."""

    source_id: str
    target_id: str
    label: str | None = None


class RawExtractedDiagram(BaseModel):
    """Visible medical diagram or chart information extracted by Vision AI."""

    diagram_type: str = "diagram"
    title: str | None = None
    labels: list[str] = Field(default_factory=list)
    relationships: list[str] = Field(default_factory=list)
    annotations: list[str] = Field(default_factory=list)
    diagram_nodes: list[DiagramNode] = Field(default_factory=list)
    diagram_edges: list[DiagramEdge] = Field(default_factory=list)
    redrawn_svg: str | None = Field(
        default=None,
        description="Clean simplified SVG schematic viewBox='0 0 420 260' redrawing visible sketch shapes & labels",
    )
    educational_description: str | None = None
    page_number: int = 1
    bbox: list[int] | None = None


class RawExtractedTable(BaseModel):
    """Structured table extracted visually from a medical document."""

    title: str | None = None
    headers: list[str] = Field(default_factory=list)
    rows: list[list[str]] = Field(default_factory=list)
    page_number: int = 1


class DocumentMetadata(BaseModel):
    """Visible document header metadata extracted without guessing missing fields."""

    doctor_name: str | None = None
    clinic_name: str | None = None
    patient_name: str | None = None
    patient_age_sex: str | None = None
    document_date: str | None = None
    chief_complaints: list[str] = Field(default_factory=list)
    advised_tests: list[str] = Field(default_factory=list)
    provider: str | None = None
    model: str | None = None


class MedicalDrawingRegion(BaseModel):
    """Patient-friendly explanation of a clearly visible region in a drawing."""

    label: str
    explanation: str
    confidence: Literal["high", "medium", "low", "unknown"] = "unknown"
    uncertainty_note: str | None = None


class MedicalDrawingExplanation(BaseModel):
    """Structured, non-diagnostic educational interpretation of a medical drawing."""

    what_is_shown: str
    possible_condition: str
    how_it_develops: str
    symptoms: str
    patient_next_steps: str
    treatment_options: str
    simple_summary: str
    localized_disclaimer: str = Field(
        default="",
        description=(
            "Patient-friendly notice in the requested language that this is educational "
            "information and does not replace a doctor's diagnosis, advice, or treatment."
        ),
    )
    localized_section_titles: list[str] = Field(
        default_factory=list,
        description=(
            "Drawing report headings and notes in the requested language, in the documented order."
        ),
    )
    uncertainty_notes: list[str] = Field(default_factory=list)
    visible_regions: list[MedicalDrawingRegion] = Field(default_factory=list)
    educational_illustration_description: str | None = None


class VisualFollowUpInstruction(BaseModel):
    """Follow-up instruction explicitly visible in the document image."""

    instruction: str
    date_text: str | None = None
    source_context: str | None = None
    visual_confidence: Literal["high", "medium", "low", "unknown"] = "unknown"
    uncertain: bool = False
    reason: str | None = None
    page_number: int = 1
    source_filename: str | None = None
    document_index: int = 0


class RawVLMExtraction(BaseModel):
    """Strict structured JSON schema requested from the Vision AI provider."""

    document_type: DocumentCategory = "unknown"
    language_detected: str = "English"
    metadata: DocumentMetadata = Field(default_factory=DocumentMetadata)
    tests: list[RawExtractedTest] = Field(default_factory=list)
    medicines: list[RawExtractedMedicine] = Field(default_factory=list)
    diagrams: list[RawExtractedDiagram] = Field(default_factory=list)
    tables: list[RawExtractedTable] = Field(default_factory=list)
    follow_up_instructions: list[VisualFollowUpInstruction] = Field(default_factory=list)
    drawing_explanation: MedicalDrawingExplanation | None = None
    summary: str = ""
    warnings: list[str] = Field(default_factory=list)


class RereadPrescriptionPass(BaseModel):
    """Independent second reading pass for handwriting agreement verification."""

    medicines: list[RawExtractedMedicine] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)


class ValidatedTestItem(BaseModel):
    """Validated lab/test item enriched by Python range rules and reliability scoring."""

    name: str
    value: float | str | None = None
    unit: str | None = None
    reference_range: ReferenceRange | None = None
    range_status: RangeStatus = "unknown"
    critical: bool = False
    source_text: str | None = None
    readability: ReadabilityLevel = "partial"
    reliability: ReliabilityLevel = "needs_verification"
    page_number: int = 1
    bbox: list[float] | None = None
    explanation: str = ""
    source_filename: str | None = None
    document_index: int = 0


class ValidatedMedicineItem(BaseModel):
    """Validated prescription item with two-pass agreement and mandatory verification flag."""

    name: str | None = None
    dosage: str | None = None
    strength: str | None = None
    frequency: str | None = None
    duration: str | None = None
    instructions: str | None = None
    timings: list[str] = Field(default_factory=list)
    food_instruction: str | None = None
    schedule: dict[str, Any] | None = None
    start_date: str | None = None
    end_date: str | None = None
    visual_confidence: Literal["high", "medium", "low", "unknown"] = "unknown"
    uncertain: bool = False
    uncertainty_reason: str | None = None
    pass1_reading: str | None = None
    pass2_reading: str | None = None
    agreement: Literal["matched", "mismatch", "single_pass", "unreadable"] = "single_pass"
    readability: ReadabilityLevel = "partial"
    reliability: ReliabilityLevel = "needs_verification"
    requires_professional_verification: bool = True
    generic_composition: str | None = None
    generic_info: dict[str, Any] | None = None
    category: str | None = None
    lexicon_match: bool = False
    abbreviation_notes: list[str] = Field(default_factory=list)
    source_text: str | None = None
    page_number: int = 1
    bbox: list[float] | None = None
    explanation: str = ""
    source_filename: str | None = None
    document_index: int = 0


class ValidatedDiagramItem(BaseModel):
    """Validated non-diagnostic diagram understanding block."""

    diagram_type: str
    title: str | None = None
    labels: list[str] = Field(default_factory=list)
    relationships: list[str] = Field(default_factory=list)
    annotations: list[str] = Field(default_factory=list)
    diagram_nodes: list[DiagramNode] = Field(default_factory=list)
    diagram_edges: list[DiagramEdge] = Field(default_factory=list)
    redrawn_svg: str | None = None
    educational_description: str = ""
    page_number: int = 1
    bbox: list[int] | None = None
    source_filename: str | None = None
    document_index: int = 0
    approximate_highlight_notice: str = (
        "Bounding boxes and redrawn schematics are educational visualizations of visible annotations only."
    )


class SourceDocumentSection(BaseModel):
    """Per-document extracted bundle when one or multiple documents are analyzed together."""

    document_index: int = 0
    document_id: str
    filename: str
    detected_mime: str
    document_type: DocumentCategory
    page_count: int
    quality_summary: QualityMetrics
    pages: list[PagePreviewMeta] = Field(default_factory=list)
    metadata: DocumentMetadata = Field(default_factory=DocumentMetadata)
    tests: list[ValidatedTestItem] = Field(default_factory=list)
    medicines: list[ValidatedMedicineItem] = Field(default_factory=list)
    diagrams: list[ValidatedDiagramItem] = Field(default_factory=list)
    tables: list[RawExtractedTable] = Field(default_factory=list)
    follow_up_instructions: list[VisualFollowUpInstruction] = Field(default_factory=list)
    summary: str = ""
    warnings: list[str] = Field(default_factory=list)


class BiomedicalEntity(BaseModel):
    """Biomedical entity recognized by BioBERT NER."""

    text: str
    label: str
    score: float = 0.0


class BiomedicalNote(BaseModel):
    """Educational biomedical note generated/enriched by BioGPT."""

    term: str
    note: str
    source_model: str = "microsoft/biogpt"


class BartClassificationResult(BaseModel):
    """Zero-shot classification result produced by BART-MNLI."""

    predicted_label: str
    mapped_category: DocumentCategory = "unknown"
    scores: dict[str, float] = Field(default_factory=dict)
    model: str = "facebook/bart-large-mnli"


class NLPEnrichmentResult(BaseModel):
    """Outputs from the hybrid BioBERT + BART-MNLI + BioGPT biomedical NLP pipeline."""

    execution_mode: Literal["huggingface_api", "local_transformers", "hybrid", "disabled"] = "disabled"
    models_active: list[str] = Field(default_factory=list)
    biobert_entities: list[BiomedicalEntity] = Field(default_factory=list)
    bart_classification: BartClassificationResult | None = None
    biogpt_notes: list[BiomedicalNote] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class AnalysisResultResponse(BaseModel):
    """Complete structured response consumed by the React frontend."""

    analysis_id: str
    ai_status: Literal["completed", "provider_not_configured"] = "completed"
    provider: str
    model: str
    document_type: DocumentCategory
    requested_document_type: str
    language: str
    page_count: int
    metadata: DocumentMetadata = Field(default_factory=DocumentMetadata)
    quality_summary: QualityMetrics
    pages: list[PagePreviewMeta] = Field(default_factory=list)
    tests: list[ValidatedTestItem] = Field(default_factory=list)
    medicines: list[ValidatedMedicineItem] = Field(default_factory=list)
    diagrams: list[ValidatedDiagramItem] = Field(default_factory=list)
    tables: list[RawExtractedTable] = Field(default_factory=list)
    follow_up_instructions: list[VisualFollowUpInstruction] = Field(default_factory=list)
    source_documents: list[SourceDocumentSection] = Field(default_factory=list)
    drawing_explanation: MedicalDrawingExplanation | None = None
    nlp_insights: NLPEnrichmentResult | None = None
    nlp_status: str | None = None
    safety_check: dict[str, Any] | None = None
    emergency_alert: EmergencyAlert | None = None
    summary: str = ""
    warnings: list[str] = Field(default_factory=list)
    requires_professional_verification: bool = True
    synthetic_demo_mode: bool = True
    disclaimer: str = (
        "Informational assistance only. Does not diagnose diseases, prescribe "
        "medicines, or alter medication dosages. Verify unclear details with a "
        "qualified healthcare professional."
    )
