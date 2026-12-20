"""Tests for OpenAI GPT-4o Vision provider and hybrid BioBERT/BioGPT/BART-MNLI NLP pipeline."""

import asyncio
import json
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.api.routes_analyze import resolve_vision_provider
from app.core.config import Settings, get_settings
from app.core.security import AuthenticatedUser, get_current_user
from app.main import app
from app.schemas.analysis import AnalysisResultResponse, RawVLMExtraction, ValidatedTestItem
from app.schemas.document import QualityMetrics
from app.schemas.voice import VoiceTranscribeResponse
from app.services import nlp_models_service
from app.services.voice_service import transcribe_voice_audio
from app.services.vision_adapter import (
    OpenAIVisionProvider,
    ProviderNotConfiguredError,
    ProviderRateLimitError,
    get_vision_provider,
)
from tests.conftest import MockVisionProvider, make_synthetic_report_png


def test_openai_gpt4o_provider_analyze_image_and_structured_text(monkeypatch):
    captured_payloads = []

    class FakeAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, url, headers=None, json=None, data=None, files=None):
            captured_payloads.append({"url": url, "json": json, "data": data})
            if url.endswith("/audio/transcriptions"):
                return SimpleNamespace(
                    status_code=200,
                    json=lambda: {"text": "What is my hemoglobin value?"},
                )
            content_obj = RawVLMExtraction(
                document_type="medical_report",
                summary="Hemoglobin 13.4 g/dL within printed range.",
            ).model_dump()
            return SimpleNamespace(
                status_code=200,
                json=lambda: {
                    "model": "gpt-4o",
                    "choices": [{"message": {"content": json_lib.dumps(content_obj)}}],
                },
            )

    import json as json_lib
    import app.services.vision_adapter as va

    monkeypatch.setattr(va.httpx, "AsyncClient", FakeAsyncClient)

    settings = Settings(
        _env_file=None,
        vision_provider="openai",
        openai_api_key="sk-test-key",
        openai_model="gpt-4o",
    )
    provider = get_vision_provider(settings)
    assert isinstance(provider, OpenAIVisionProvider)
    assert provider.is_configured() is True

    extracted = asyncio.run(
        provider.analyze_image(
            image_bytes=make_synthetic_report_png(),
            mime_type="image/png",
            prompt="Extract medical report fields",
            schema=RawVLMExtraction,
        )
    )
    assert extracted.document_type == "medical_report"
    assert provider.last_used_provider == "openai"
    assert provider.last_used_model == "gpt-4o"
    assert captured_payloads[0]["json"]["model"] == "gpt-4o"
    assert captured_payloads[0]["json"]["messages"][1]["content"][1]["type"] == "image_url"

    transcript = asyncio.run(
        transcribe_voice_audio(
            audio_bytes=b"fake-audio",
            mime_type="audio/webm",
            language="en",
            provider=provider,
        )
    )
    assert "hemoglobin" in transcript.transcript.lower()
    assert transcript.language == "English"


def test_openai_gpt4o_requires_key_and_handles_rate_limit(monkeypatch):
    unconfigured = OpenAIVisionProvider(Settings(openai_api_key=""))
    assert unconfigured.is_configured() is False
    with pytest.raises(ProviderNotConfiguredError):
        asyncio.run(unconfigured.generate_structured_text("test", RawVLMExtraction))

    class RateLimitedClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, *args, **kwargs):
            return SimpleNamespace(status_code=429, json=lambda: {})

    import app.services.vision_adapter as va

    monkeypatch.setattr(va.httpx, "AsyncClient", RateLimitedClient)
    configured = OpenAIVisionProvider(Settings(openai_api_key="sk-test"))
    with pytest.raises(ProviderRateLimitError):
        asyncio.run(configured.generate_structured_text("test", RawVLMExtraction))


def test_hybrid_nlp_models_biobert_bart_biogpt(monkeypatch):
    async def fake_post_hf(model_id: str, payload: dict, settings: Settings):
        if model_id == settings.bart_mnli_model:
            labels = payload["parameters"]["candidate_labels"]
            if "requesting a medical diagnosis" in " ".join(labels):
                # Simulate unsafe diagnostic intent when asked
                if "sickness" in payload["inputs"].lower():
                    return [
                        {"label": labels[0], "score": 0.91},
                        {"label": labels[3], "score": 0.05},
                    ]
                return [{"label": labels[3], "score": 0.89}]
            return {
                "labels": labels,
                "scores": [0.92, 0.05, 0.03],
            }
        if model_id == settings.biobert_model:
            return [
                {"entity_group": "Disease", "word": "anemia", "score": 0.94},
                {"entity_group": "Disease", "word": "##mia", "score": 0.61},
                {"entity_group": "Disease", "word": "x", "score": 0.99},
            ]
        if model_id == settings.biogpt_model:
            return [
                {
                    "generated_text": (
                        f"{payload['inputs']} a protein in red blood cells that carries oxygen. </FREETEXT>"
                    )
                }
            ]
        raise AssertionError(f"Unexpected model_id: {model_id}")

    monkeypatch.setattr(nlp_models_service, "_post_hf_inference", fake_post_hf)
    settings = Settings(hf_api_token="hf_test_token", enable_nlp_enrichment=True, use_local_nlp_models=False)

    assert nlp_models_service.resolve_nlp_mode(settings) == "huggingface_api"

    sample_analysis = AnalysisResultResponse(
        analysis_id="anl_testnlp",
        provider="openai",
        model="gpt-4o",
        document_type="medical_report",
        requested_document_type="Medical Report",
        language="en",
        page_count=1,
        quality_summary=QualityMetrics(
            status="clear", blur_score=180.0, brightness=200.0, width=800, height=600
        ),
        tests=[
            ValidatedTestItem(
                name="Hemoglobin",
                value=9.8,
                unit="g/dL",
                range_status="below_report_range",
            )
        ],
        summary="Patient report mentions possible anemia evaluation and Hemoglobin 9.8 g/dL.",
    )

    enriched = asyncio.run(nlp_models_service.enrich_analysis_with_nlp(sample_analysis, settings))
    assert enriched.execution_mode == "huggingface_api"
    assert settings.bart_mnli_model in enriched.models_active
    assert settings.biobert_model in enriched.models_active
    assert settings.biogpt_model in enriched.models_active
    assert enriched.bart_classification is not None
    assert enriched.bart_classification.mapped_category == "medical_report"
    assert any(ent.text == "anemia" for ent in enriched.biobert_entities)
    assert len(enriched.biogpt_notes) == 1
    assert "</FREETEXT>" not in enriched.biogpt_notes[0].note

    unsafe, label, score = asyncio.run(
        nlp_models_service.check_intent_safety_with_bart(
            "Tell me what sickness I have from these numbers",
            settings,
        )
    )
    assert unsafe is True
    assert score >= 0.78

    safe, _, _ = asyncio.run(
        nlp_models_service.check_intent_safety_with_bart(
            "What is the Hemoglobin value written on this report?",
            settings,
        )
    )
    assert safe is False


def test_analyze_and_health_include_gpt4o_and_nlp_insights(monkeypatch):
    async def fake_post_hf(model_id: str, payload: dict, settings: Settings):
        if model_id == settings.bart_mnli_model:
            return {"labels": payload["parameters"]["candidate_labels"], "scores": [0.88, 0.08, 0.04]}
        if model_id == settings.biobert_model:
            return [{"entity_group": "Disease", "word": "infection", "score": 0.87}]
        if model_id == settings.biogpt_model:
            return [{"generated_text": f"{payload['inputs']} measured in blood tests."}]
        return {}

    monkeypatch.setattr(nlp_models_service, "_post_hf_inference", fake_post_hf)

    test_settings = Settings(
        vision_provider="gemini",
        gemini_api_key="g-key",
        openai_api_key="sk-key",
        hf_api_token="hf-key",
        enable_nlp_enrichment=True,
        allow_demo_guest=True,
    )
    app.dependency_overrides[get_settings] = lambda: test_settings
    app.dependency_overrides[resolve_vision_provider] = lambda: MockVisionProvider()
    app.dependency_overrides[get_current_user] = lambda: AuthenticatedUser(
        user_id="nlp-test-user",
        email=None,
        is_guest=False,
    )
    analysis_id = None
    try:
        client = TestClient(app)
        health = client.get("/health")
        assert health.status_code == 200
        h_body = health.json()
        assert h_body["available_providers"]["gemini"] is True
        assert h_body["available_providers"]["openai"] is True
        assert h_body["nlp_models"]["ready"] is True
        assert h_body["nlp_models"]["biobert_model"] == "alvaroalon2/biobert_diseases_ner"

        resp = client.post(
            "/api/analyze/auto",
            files={"file": ("report.png", make_synthetic_report_png(), "image/png")},
            data={"document_type": "Medical Report", "language": "en"},
        )
        assert resp.status_code == 200
        body = resp.json()
        analysis_id = body["analysis_id"]
        assert body["nlp_insights"]["execution_mode"] == "huggingface_api"
        assert body["nlp_insights"]["biobert_entities"][0]["text"] == "infection"
        assert body["nlp_insights"]["bart_classification"]["mapped_category"] == "medical_report"
        assert len(body["nlp_insights"]["biogpt_notes"]) >= 1

        # Verify BART-MNLI safety guardrail blocks subtle diagnostic phrasing on /api/chat
        async def fake_bart_diag(model_id: str, payload: dict, settings: Settings):
            if model_id == settings.bart_mnli_model:
                labels = payload["parameters"]["candidate_labels"]
                return [{"label": labels[0], "score": 0.93}, {"label": labels[3], "score": 0.04}]
            return {}

        monkeypatch.setattr(nlp_models_service, "_post_hf_inference", fake_bart_diag)
        chat_resp = client.post(
            "/api/chat",
            json={
                "analysis_context": body,
                "question": "Based on these numbers tell me what sickness is happening to me",
                "language": "en",
            },
        )
        assert chat_resp.status_code == 200
        assert chat_resp.json()["blocked_reason"] == "clinical_safety_guardrail"
    finally:
        if analysis_id:
            TestClient(app).delete(f"/api/documents/{analysis_id}")
        app.dependency_overrides.clear()
