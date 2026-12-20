"""Tests for NLP mode resolution, /api/nlp/status, graceful failure, and BioGPT safety filtering."""

import asyncio

import httpx
import pytest
from fastapi.testclient import TestClient

import app.services.nlp_models_service as nlp_svc
from app.core.config import Settings
from app.core.security import get_settings
from app.main import app
from app.schemas.analysis import AnalysisResultResponse, QualityMetrics, ValidatedTestItem
from datetime import datetime, timezone


@pytest.fixture(autouse=True)
def _reset_nlp_state():
    with nlp_svc._STATE_LOCK:
        nlp_svc._MODEL_STATE.clear()
        nlp_svc._LAST_NLP_ERROR = None
    yield
    with nlp_svc._STATE_LOCK:
        nlp_svc._MODEL_STATE.clear()
        nlp_svc._LAST_NLP_ERROR = None


def test_nlp_mode_resolution_and_status_endpoint(monkeypatch):
    # 1. Off mode
    s_off = Settings(_env_file=None, enable_nlp_enrichment=False, hf_api_token="", use_local_nlp_models=False)
    assert nlp_svc.get_nlp_status(s_off)["mode"] == "off"
    assert nlp_svc.get_nlp_status(s_off)["status_label"] == "Optional"

    # 2. HF API mode (must never expose token)
    s_hf = Settings(_env_file=None, enable_nlp_enrichment=True, hf_api_token="hf_secret_12345", use_local_nlp_models=False)
    st_hf = nlp_svc.get_nlp_status(s_hf)
    assert st_hf["mode"] == "hf_api"
    assert st_hf["status_label"] == "Active: HF API"
    assert "hf_secret_12345" not in str(st_hf)

    # 3. Local mode
    monkeypatch.setattr(nlp_svc, "_transformers_available", lambda: True)
    s_loc = Settings(_env_file=None, enable_nlp_enrichment=True, hf_api_token="", use_local_nlp_models=True)
    st_loc = nlp_svc.get_nlp_status(s_loc)
    assert st_loc["mode"] == "local"
    assert st_loc["status_label"] == "Active: local"

    app.dependency_overrides[get_settings] = lambda: s_hf
    try:
        client = TestClient(app)
        resp = client.get("/api/nlp/status")
        assert resp.status_code == 200
        body = resp.json()
        assert body["mode"] == "hf_api"
        assert "hf_secret_12345" not in resp.text
    finally:
        app.dependency_overrides.pop(get_settings, None)


def test_hf_api_404_and_503_degrade_gracefully(monkeypatch):
    async def no_sleep(_delay: float) -> None:
        return None

    monkeypatch.setattr("app.services.vision_adapter.asyncio.sleep", no_sleep)

    class FakeResp:
        def __init__(self, status_code: int):
            self.status_code = status_code

        def json(self):
            return {}

    class FailingHFClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, url: str, headers=None, json=None):
            if "biogpt" in url:
                return FakeResp(404)
            return FakeResp(503)

    monkeypatch.setattr(nlp_svc.httpx, "AsyncClient", FailingHFClient)
    monkeypatch.setattr(nlp_svc, "_transformers_available", lambda: False)

    settings = Settings(
        _env_file=None,
        enable_nlp_enrichment=True,
        hf_api_token="hf_test_token",
        use_local_nlp_models=False,
    )
    analysis = AnalysisResultResponse(
        analysis_id="ana_nlp_graceful",
        filename="report.png",
        document_type="medical_report",
        requested_document_type="Medical Report",
        provider="gemini",
        model="gemini-2.5-flash",
        language="en",
        page_count=1,
        quality_summary=QualityMetrics(
            status="good", blur_score=100.0, brightness=180.0, width=800, height=600
        ),
        created_at=datetime.now(timezone.utc),
        summary="Hemoglobin 10.5 g/dL",
        tests=[ValidatedTestItem(name="Hemoglobin", value=10.5, unit="g/dL")],
    )

    result = asyncio.run(nlp_svc.enrich_analysis_with_nlp(analysis, settings))
    assert result.execution_mode == "huggingface_api"
    assert result.biogpt_notes == []
    status_info = nlp_svc.get_nlp_status(settings)
    assert status_info["models"]["biogpt"]["status"] == "unavailable"
    assert status_info["status_label"] == "Unavailable"


def test_biogpt_unsafe_note_filtering():
    prompt = "In clinical medicine, Hemoglobin is"
    raw = [
        {
            "generated_text": (
                "an oxygen-carrying protein in red blood cells. "
                "Take 500 mg twice daily for anemia. "
                "You have iron deficiency disease."
            )
        }
    ]
    cleaned = nlp_svc._clean_biogpt_continuation(prompt, raw)
    assert cleaned.startswith("AI-generated educational note:")
    assert "oxygen-carrying protein" in cleaned
    assert "500 mg" not in cleaned
    assert "twice daily" not in cleaned
    assert "you have" not in cleaned.lower()


def test_enable_nlp_enrichment_false_skips_all_hf_calls(monkeypatch, caplog):
    called = 0

    class ExplodingClient:
        def __init__(self, *args, **kwargs):
            nonlocal called
            called += 1

    monkeypatch.setattr(nlp_svc.httpx, "AsyncClient", ExplodingClient)
    settings = Settings(
        _env_file=None,
        enable_nlp_enrichment=False,
        hf_api_token="hf_should_not_be_used",
        use_local_nlp_models=False,
    )
    analysis = AnalysisResultResponse(
        analysis_id="ana_nlp_off",
        filename="report.png",
        document_type="medical_report",
        requested_document_type="Medical Report",
        provider="gemini",
        model="gemini-2.5-flash",
        language="en",
        page_count=1,
        quality_summary=QualityMetrics(
            status="good", blur_score=100.0, brightness=180.0, width=800, height=600
        ),
        created_at=datetime.now(timezone.utc),
        summary="Hemoglobin 12.5 g/dL",
        tests=[ValidatedTestItem(name="Hemoglobin", value=12.5, unit="g/dL")],
    )
    with caplog.at_level("WARNING", logger="ai_medical.nlp"):
        res = asyncio.run(nlp_svc.enrich_analysis_with_nlp(analysis, settings))
    assert res.execution_mode == "disabled"
    assert called == 0
    assert caplog.records == []
