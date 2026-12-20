"""Pytest fixtures and synthetic document generators."""

import io
from typing import TypeVar

import pymupdf as fitz
from PIL import Image, ImageDraw
from pydantic import BaseModel

from app.schemas.analysis import (
    MedicalDrawingExplanation,
    RawExtractedDiagram,
    RawExtractedMedicine,
    RawExtractedTest,
    RawVLMExtraction,
    ReferenceRange,
    RereadPrescriptionPass,
)
from app.services.vision_adapter import BaseVisionProvider

SchemaT = TypeVar("SchemaT", bound=BaseModel)


def make_synthetic_report_png(blurry: bool = False) -> bytes:
    """Create a crisp synthetic medical report PNG in memory for testing."""
    img = Image.new("RGB", (800, 600), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)
    if not blurry:
        draw.rectangle([40, 40, 760, 120], outline=(20, 40, 80), width=3)
        draw.text((60, 70), "SYNTHETIC LAB REPORT - SAMPLE", fill=(15, 25, 45))
        draw.text((60, 180), "Hemoglobin: 9.8 g/dL (Ref: 12 - 16)", fill=(20, 20, 20))
        draw.text((60, 230), "WBC: 7200 cells/uL (Ref: 4000 - 11000)", fill=(20, 20, 20))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def make_synthetic_pdf(page_count: int = 2, encrypt: bool = False) -> bytes:
    """Create an in-memory synthetic PDF with `page_count` pages."""
    doc = fitz.open()
    for i in range(page_count):
        page = doc.new_page(width=595, height=842)
        page.insert_text((72, 90), f"Synthetic Medical Page {i + 1}", fontsize=16)
        page.insert_text((72, 130), "Hemoglobin 9.8 g/dL (12 - 16)", fontsize=12)
    if encrypt:
        return doc.tobytes(
            encryption=fitz.PDF_ENCRYPT_AES_256,
            user_pw="secret123",
            owner_pw="owner123",
        )
    return doc.tobytes()


class MockVisionProvider(BaseVisionProvider):
    """Deterministic test double implementing BaseVisionProvider for unit/integration tests."""

    provider_name = "mock_vlm"
    model_name = "mock-vision-v1"

    def __init__(self, mismatch_pass2: bool = False) -> None:
        self._mismatch = mismatch_pass2

    def is_configured(self) -> bool:
        return True

    async def analyze_image(
        self,
        image_bytes: bytes,
        mime_type: str,
        prompt: str,
        schema: type[SchemaT],
    ) -> SchemaT:
        if schema is RereadPrescriptionPass:
            med_name = "Azithromycin" if self._mismatch else "Amoxicillin"
            return schema.model_validate(
                {
                    "medicines": [
                        RawExtractedMedicine(
                            name=med_name,
                            dosage="500 mg",
                            frequency="BD",
                            duration="5 days",
                            readability="partial",
                            source_text="Tab Amoxicillin 500mg BD x 5d",
                        ).model_dump()
                    ],
                    "notes": [],
                }
            )

        extraction = RawVLMExtraction(
            document_type="mixed",
            language_detected="English",
            tests=[
                RawExtractedTest(
                    name="Hemoglobin",
                    value=9.8,
                    unit="g/dL",
                    reference_range=ReferenceRange(lower=12.0, upper=16.0, raw="12-16"),
                    source_text="Hemoglobin: 9.8 g/dL (Ref: 12 - 16)",
                    readability="clear",
                    bbox=[170, 50, 210, 500],
                )
            ],
            medicines=[
                RawExtractedMedicine(
                    name="Amoxicillin",
                    dosage="500 mg",
                    frequency="BD",
                    duration="5 days",
                    readability="partial",
                    source_text="Tab Amoxicillin 500mg BD x 5d",
                )
            ],
            diagrams=[
                RawExtractedDiagram(
                    diagram_type="anatomical_sketch",
                    title="Sample Heart Sketch",
                    labels=["Right Atrium", "Left Ventricle"],
                    relationships=["Arrow flows to ventricle"],
                    educational_description="Visible heart chamber diagram labels.",
                    bbox=[300, 100, 700, 600],
                )
            ],
            summary="Sample synthetic report and prescription analyzed.",
        )
        if "For this Medical Drawing request" in prompt:
            extraction.drawing_explanation = MedicalDrawingExplanation(
                what_is_shown="A simple heart sketch with two visible labels.",
                possible_condition="A drawing alone cannot confirm a medical condition.",
                how_it_develops="The drawing does not provide enough information to explain a specific disease process.",
                symptoms="Symptoms depend on the condition and are not established by this drawing.",
                patient_next_steps="Ask the treating clinician what the labeled structures mean.",
                treatment_options="Treatment depends on a clinician's assessment and cannot be selected from this drawing.",
                simple_summary="This is a labeled heart sketch; it is not a diagnosis.",
                localized_disclaimer=(
                    "This AI-generated explanation is for education and does not replace "
                    "a doctor's diagnosis, advice, or treatment."
                ),
                localized_section_titles=[
                    "What is shown in this picture?",
                    "Possible condition",
                    "How the condition develops",
                    "Possible symptoms",
                    "What the patient can do",
                    "Treatment options",
                    "Simple summary",
                    "Visible regions",
                    "Numbered notes for clear parts",
                    "Details that need confirmation",
                    "General educational illustration concept",
                    "Not an illustration of actual anatomy",
                    "Medical drawing interpretation",
                    "Visible observations and possible interpretations",
                ],
                visible_regions=[
                    {
                        "label": "Heart outline",
                        "explanation": "The drawing appears to outline a heart.",
                        "confidence": "medium",
                    }
                ],
            )
        return schema.model_validate(extraction.model_dump())

    async def generate_structured_text(
        self,
        prompt: str,
        schema: type[SchemaT],
    ) -> SchemaT:
        if "target_language" in prompt or "Validated JSON to translate" in prompt:
            return schema.model_validate(
                {
                    "translated_summary": "नमूना रिपोर्ट सारांश (9.8 g/dL, Amoxicillin 500 mg)।",
                    "test_explanations": ["Hemoglobin मान 9.8 g/dL रिपोर्ट सीमा 12–16 से कम है।"],
                    "medicine_explanations": ["Amoxicillin 500 mg डॉक्टर से सत्यापित करें।"],
                    "diagram_descriptions": ["हृदय आरेख के लेबल दिखाए गए हैं।"],
                }
            )
        return schema.model_validate(
            {
                "answer": "Your sample report shows Hemoglobin 9.8 g/dL, which is below the printed 12–16 g/dL range.",
                "grounded_fields": ["Hemoglobin"],
            }
        )
