"""Unit and FastAPI integration tests for AI Medical Voice Assistant & multi-document analysis."""

from fastapi.testclient import TestClient

from app.api.routes_analyze import resolve_vision_provider
from app.core.security import AuthenticatedUser, get_current_user
from app.main import app
from app.schemas.analysis import (
    AnalysisResultResponse,
    DocumentMetadata,
    ReferenceRange,
    ValidatedDiagramItem,
    ValidatedMedicineItem,
    ValidatedTestItem,
)
from app.schemas.document import QualityMetrics
from app.services.voice_service import split_into_sentences
from tests.conftest import MockVisionProvider, make_synthetic_pdf, make_synthetic_report_png


def _sample_analysis() -> AnalysisResultResponse:
    return AnalysisResultResponse(
        analysis_id="anl_voice_test",
        provider="gemini",
        model="gemini-3.5-flash-lite",
        document_type="mixed",
        requested_document_type="Medical Report",
        language="en",
        page_count=1,
        metadata=DocumentMetadata(
            doctor_name="Dr. Sen",
            clinic_name="City Clinic",
            chief_complaints=["Fatigue"],
            advised_tests=["CBC"],
        ),
        quality_summary=QualityMetrics(
            status="clear",
            blur_score=180.0,
            brightness=210.0,
            width=800,
            height=600,
        ),
        tests=[
            ValidatedTestItem(
                name="Hemoglobin",
                value=10.5,
                unit="g/dL",
                reference_range=ReferenceRange(lower=12.0, upper=16.0, raw="12-16"),
                range_status="below_report_range",
                readability="clear",
                reliability="high_reliability",
                source_text="Hemoglobin: 10.5 g/dL (Ref: 12-16)",
                source_filename="blood_report.png",
            )
        ],
        medicines=[
            ValidatedMedicineItem(
                name="Tab. Amoxicillin",
                dosage="500 mg",
                frequency="BD",
                duration="5 days",
                instructions="After food",
                agreement="matched",
                readability="clear",
                reliability="high_reliability",
                abbreviation_notes=["BD: Twice a day"],
                source_text="Tab. Amoxicillin 500mg BD x 5d",
                source_filename="rx.png",
            ),
            ValidatedMedicineItem(
                name=None,
                dosage=None,
                pass1_reading="Tab Azithro 500",
                pass2_reading="Tab Atorva 20",
                agreement="mismatch",
                readability="partial",
                reliability="unreadable_flagged",
                source_text="Tab A... unclear",
                source_filename="rx.png",
            ),
        ],
        diagrams=[
            ValidatedDiagramItem(
                diagram_type="anatomical_sketch",
                title="Heart Chambers",
                labels=["Right Atrium", "Left Ventricle"],
                relationships=["Blood flows from atrium to ventricle"],
                educational_description="Visible heart chamber sketch.",
                source_filename="diagram.png",
            ),
            ValidatedDiagramItem(
                diagram_type="anatomical_sketch",
                title=None,
                labels=[],
                relationships=[],
                educational_description="",
                source_filename="unclear_sketch.png",
            ),
        ],
        summary="Sample report with Hemoglobin 10.5 g/dL and prescription.",
    )


def test_split_into_sentences_handles_english_hindi_bengali():
    assert split_into_sentences("Hello world. Second sentence!") == [
        "Hello world.",
        "Second sentence!",
    ]
    assert split_into_sentences("पहला वाक्य। दूसरा वाक्य।") == [
        "पहला वाक्य।",
        "दूसरा वाक्य।",
    ]
    assert split_into_sentences("প্রথম বাক্য। দ্বিতীয় বাক্য!") == [
        "প্রথম বাক্য।",
        "দ্বিতীয় বাক্য!",
    ]


def test_voice_explain_full_and_selected_items_multilingual():
    app.dependency_overrides[resolve_vision_provider] = lambda: MockVisionProvider()
    app.dependency_overrides[get_current_user] = lambda: AuthenticatedUser(
        user_id="voice-user",
        email="voice@example.com",
        is_guest=False,
    )
    try:
        client = TestClient(app)
        analysis = _sample_analysis().model_dump()

        # 1. Full report voice explanation in English, Hindi, Bengali
        for lang_code, expected_code in [("en", "en"), ("hi", "hi"), ("bn", "bn")]:
            resp = client.post(
                "/api/voice/explain",
                json={"analysis_context": analysis, "language": lang_code},
            )
            assert resp.status_code == 200
            body = resp.json()
            assert body["language_code"] == expected_code
            assert len(body["segments"]) >= 1
            assert body["safety_notice"]

        # 2. Selected abnormal Hemoglobin test
        test_resp = client.post(
            "/api/voice/explain-selected",
            json={
                "analysis_context": analysis,
                "item_type": "test",
                "item_index": 0,
                "language": "en",
            },
        )
        assert test_resp.status_code == 200
        test_body = test_resp.json()
        assert test_body["item_title"] == "Hemoglobin"
        assert len(test_body["sentences"]) >= 1

        # 3. Selected uncertain handwriting medicine -> never guesses
        hw_resp = client.post(
            "/api/voice/explain-selected",
            json={
                "analysis_context": analysis,
                "item_type": "handwriting",
                "item_index": 1,
                "language": "en",
            },
        )
        assert hw_resp.status_code == 200
        hw_body = hw_resp.json()
        assert hw_body["needs_verification"] is True
        assert hw_body["uncertainty_note"]

        # 4. Selected unclear diagram -> communicates limitation
        diag_resp = client.post(
            "/api/voice/explain-selected",
            json={
                "analysis_context": analysis,
                "item_type": "diagram",
                "item_index": 1,
                "language": "en",
            },
        )
        assert diag_resp.status_code == 200
        diag_body = diag_resp.json()
        assert diag_body["needs_verification"] is True
    finally:
        app.dependency_overrides.clear()


def test_batch_analysis_preserves_distinguishable_source_documents():
    app.dependency_overrides[resolve_vision_provider] = lambda: MockVisionProvider()
    app.dependency_overrides[get_current_user] = lambda: AuthenticatedUser(
        user_id="batch-user",
        email="batch@example.com",
        is_guest=False,
    )
    try:
        client = TestClient(app)
        png = make_synthetic_report_png()
        pdf = make_synthetic_pdf(page_count=1)

        resp = client.post(
            "/api/analyze/batch",
            files=[
                ("files", ("blood_report.png", png, "image/png")),
                ("files", ("thyroid_report.pdf", pdf, "application/pdf")),
            ],
            data={"document_type": "Medical Report", "language": "en"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert len(data["source_documents"]) == 2
        assert data["source_documents"][0]["filename"] == "blood_report.png"
        assert data["source_documents"][1]["filename"] == "thyroid_report.pdf"
        assert data["tests"][0]["source_filename"] == "blood_report.png"
    finally:
        app.dependency_overrides.clear()


def test_voice_transcribe_rejects_empty_audio():
    app.dependency_overrides[resolve_vision_provider] = lambda: MockVisionProvider()
    app.dependency_overrides[get_current_user] = lambda: AuthenticatedUser(
        user_id="voice-user",
        email="voice@example.com",
        is_guest=False,
    )
    try:
        client = TestClient(app)
        resp = client.post(
            "/api/voice/transcribe",
            files={"audio": ("empty.webm", b"", "audio/webm")},
            data={"language": "en"},
        )
        assert resp.status_code == 400
    finally:
        app.dependency_overrides.clear()


def test_voice_synthesize_returns_mp3_for_selected_language(monkeypatch):
    from app.api import routes_voice

    async def _fake_tts(text: str, language: str = "en") -> bytes:
        assert text
        assert language == "bn"
        return b"ID3_FAKE_MP3_BYTES"

    monkeypatch.setattr(routes_voice, "synthesize_speech_mp3", _fake_tts)
    app.dependency_overrides[get_current_user] = lambda: AuthenticatedUser(
        user_id="voice-user",
        email="voice@example.com",
        is_guest=False,
    )
    try:
        client = TestClient(app)
        resp = client.post(
            "/api/voice/synthesize",
            json={"text": "নমস্কার", "language": "bn"},
        )
        assert resp.status_code == 200
        assert resp.headers["content-type"].startswith("audio/mpeg")
        assert resp.content == b"ID3_FAKE_MP3_BYTES"
    finally:
        app.dependency_overrides.clear()


def test_drawing_voice_synthesis_returns_wav_for_supported_languages():
    from app.api.routes_voice import resolve_drawing_tts_provider

    class FakeDrawingTTSProvider:
        async def synthesize(self, text: str, language: str) -> bytes:
            assert text
            assert language in {"en", "hi", "bn", "or"}
            return b"RIFF\x04\x00\x00\x00WAVE"

    app.dependency_overrides[resolve_drawing_tts_provider] = (
        lambda: FakeDrawingTTSProvider()
    )
    app.dependency_overrides[get_current_user] = lambda: AuthenticatedUser(
        user_id="drawing-voice-user",
        email=None,
        is_guest=False,
    )
    try:
        client = TestClient(app)
        for language, text in (
            ("en", "A clear explanation."),
            ("hi", "सरल व्याख्या।"),
            ("bn", "সহজ ব্যাখ্যা।"),
            ("or", "ସରଳ ବ୍ୟାଖ୍ୟା।"),
        ):
            response = client.post(
                "/api/voice/drawing-synthesize",
                json={"text": text, "language": language},
            )
            assert response.status_code == 200
            assert response.headers["content-type"].startswith("audio/wav")
            assert response.content.startswith(b"RIFF")
    finally:
        app.dependency_overrides.clear()


def test_drawing_voice_synthesis_rejects_unsupported_language():
    from app.api.routes_voice import resolve_drawing_tts_provider

    class UnexpectedTTSProvider:
        async def synthesize(self, text: str, language: str) -> bytes:
            raise AssertionError("Unsupported languages must fail schema validation.")

    app.dependency_overrides[resolve_drawing_tts_provider] = (
        lambda: UnexpectedTTSProvider()
    )
    app.dependency_overrides[get_current_user] = lambda: AuthenticatedUser(
        user_id="drawing-voice-user",
        email=None,
        is_guest=False,
    )
    try:
        response = TestClient(app).post(
            "/api/voice/drawing-synthesize",
            json={"text": "Text", "language": "es"},
        )
        assert response.status_code == 422
    finally:
        app.dependency_overrides.clear()


def test_drawing_voice_synthesis_reports_missing_private_tts_service():
    from app.api.routes_voice import resolve_drawing_tts_provider
    from app.services.tts_service import IndicTTSProvider

    app.dependency_overrides[resolve_drawing_tts_provider] = lambda: IndicTTSProvider(
        service_url="",
        service_token="",
    )
    app.dependency_overrides[get_current_user] = lambda: AuthenticatedUser(
        user_id="drawing-voice-user",
        email=None,
        is_guest=False,
    )
    try:
        response = TestClient(app).post(
            "/api/voice/drawing-synthesize",
            json={"text": "A clear explanation.", "language": "en"},
        )
        assert response.status_code == 503
        assert response.json()["detail"]["error"] == "tts_unavailable"
    finally:
        app.dependency_overrides.clear()
