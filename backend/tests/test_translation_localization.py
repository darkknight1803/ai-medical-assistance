"""Integration tests for full-field grounded translation and language localization propagation."""

from typing import TypeVar

from fastapi.testclient import TestClient
from pydantic import BaseModel

from app.api.routes_analyze import resolve_vision_provider
from app.core.security import AuthenticatedUser, get_current_user
from app.main import app
from app.schemas.analysis import (
    DocumentMetadata,
    RawExtractedDiagram,
    RawExtractedMedicine,
    RawExtractedTest,
    RawVLMExtraction,
    ReferenceRange,
    RereadPrescriptionPass,
)
from app.services.vision_adapter import BaseVisionProvider
from tests.conftest import make_synthetic_report_png

SchemaT = TypeVar("SchemaT", bound=BaseModel)


class BengaliMockProvider(BaseVisionProvider):
    """Mock provider returning deterministic Bengali translations across all clinical metadata fields."""

    provider_name = "gemini"
    model_name = "mock-gemini-bn"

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
            return schema.model_validate(
                {
                    "medicines": [
                        RawExtractedMedicine(
                            name="Cap. Veloz-D",
                            dosage="1 cap",
                            frequency="BBF",
                            duration="14 days",
                            instructions="after lunch / dinner",
                            readability="clear",
                            source_text="Cap. Veloz-D BBF x 14d",
                        ).model_dump()
                    ],
                    "notes": [],
                }
            )
        return schema.model_validate(
            RawVLMExtraction(
                document_type="prescription",
                language_detected="English",
                metadata=DocumentMetadata(
                    doctor_name="Dr. G. C. Mondal",
                    clinic_name="DR. G. C. MONDAL CLINIC",
                    patient_name="Himangshu Anand",
                    patient_age_sex="20 + / M",
                    document_date="07/02/26",
                    chief_complaints=["Abd. pain", "Dyspepsia"],
                    advised_tests=["CBC"],
                ),
                tests=[
                    RawExtractedTest(
                        name="BP",
                        value="110/80",
                        unit="mmHg",
                        reference_range=ReferenceRange(),
                        source_text="BP 110/80 mmHg",
                        readability="clear",
                    )
                ],
                medicines=[
                    RawExtractedMedicine(
                        name="Cap. Veloz-D",
                        dosage="1 cap",
                        frequency="BBF",
                        duration="14 days",
                        instructions="after lunch / dinner",
                        readability="clear",
                        source_text="Cap. Veloz-D BBF x 14d",
                    )
                ],
                diagrams=[
                    RawExtractedDiagram(
                        diagram_type="anatomical_sketch",
                        title="Appendix",
                        labels=["Appendix"],
                        educational_description="Hand-drawn anatomical sketch indicating appendix area.",
                    )
                ],
                summary="Prescription issued for Abd. pain and Dyspepsia.",
            ).model_dump()
        )

    async def generate_structured_text(
        self,
        prompt: str,
        schema: type[SchemaT],
    ) -> SchemaT:
        return schema.model_validate(
            {
                "translated_summary": "পেটে ব্যথা (Abd. pain) এবং বদহজমের (Dyspepsia) জন্য প্রেসক্রিপশন।",
                "test_explanations": ["রক্তচাপ BP 110/80 mmHg নথিভুক্ত হয়েছে।"],
                "medicine_explanations": ["Cap. Veloz-D (Rabeprazole + Domperidone) ডাক্তারের পরামর্শে নিন।"],
                "diagram_descriptions": ["অ্যাপেন্ডিক্স এলাকা নির্দেশকারী স্কেচ।"],
                "translated_complaints": ["পেটে ব্যথা (Abd. pain)", "বদহজম (Dyspepsia)"],
                "translated_advised_tests": ["CBC (সম্পূর্ণ রক্ত পরীক্ষা)"],
                "translated_abbreviation_notes": [
                    ["BBF: নাস্তার আগে (ডাক্তারের পরামর্শ যাচাই করুন)"]
                ],
                "translated_medicine_categories": ["গ্যাস্ট্রিক ও অ্যাসিড রিফ্লাক্স"],
                "translated_medicine_instructions": ["দুপুর ও রাতের খাবারের পর"],
                "translated_disclaimer": "শুধুমাত্র তথ্যের জন্য; রোগ নির্ণয় বা ওষুধের মাত্রা পরিবর্তন করে না।",
            }
        )


def test_non_english_pipeline_translates_complaints_notes_and_disclaimer():
    provider = BengaliMockProvider()
    app.dependency_overrides[resolve_vision_provider] = lambda: provider
    app.dependency_overrides[get_current_user] = lambda: AuthenticatedUser(
        user_id="test-bn-user",
        email="bn@example.com",
        is_guest=False,
    )
    try:
        client = TestClient(app)
        png_bytes = make_synthetic_report_png(blurry=False)

        analyze_resp = client.post(
            "/api/analyze/auto",
            files={"file": ("rx.png", png_bytes, "image/png")},
            data={"document_type": "Prescription", "language": "bn"},
        )
        assert analyze_resp.status_code == 200
        body = analyze_resp.json()

        assert body["summary"].startswith("পেটে ব্যথা")
        assert body["metadata"]["chief_complaints"] == [
            "পেটে ব্যথা (Abd. pain)",
            "বদহজম (Dyspepsia)",
        ]
        assert body["metadata"]["advised_tests"] == ["CBC (সম্পূর্ণ রক্ত পরীক্ষা)"]
        assert "BBF:" in body["medicines"][0]["abbreviation_notes"][0]
        assert "নাস্তার আগে" in body["medicines"][0]["abbreviation_notes"][0]
        assert body["medicines"][0]["category"] == "গ্যাস্ট্রিক ও অ্যাসিড রিফ্লাক্স"
        assert body["medicines"][0]["instructions"] == "দুপুর ও রাতের খাবারের পর"
        assert "শুধুমাত্র তথ্যমূলক" in body["disclaimer"]
        assert "110/80" in body["tests"][0]["explanation"]
        assert "Cap. Veloz-D" in body["medicines"][0].get("explanation", "")

        tr_resp = client.post(
            "/api/translate",
            json={"analysis": body, "target_language": "Bengali"},
        )
        assert tr_resp.status_code == 200
        tr_body = tr_resp.json()
        assert tr_body["target_language"] == "Bengali"
        assert tr_body["target_language_code"] == "bn"
        assert tr_body["translated_complaints"] == [
            "পেটে ব্যথা (Abd. pain)",
            "বদহজম (Dyspepsia)",
        ]
        assert tr_body["translated_medicine_categories"] == ["গ্যাস্ট্রিক ও অ্যাসিড রিফ্লাক্স"]
        assert "শুধুমাত্র তথ্যমূলক" in tr_body["translated_disclaimer"]
    finally:
        app.dependency_overrides.clear()
