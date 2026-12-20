"""P0 backend fixes: auth scoping, emergency detection, no consent gate,
provider pinning, push-endpoint SSRF allowlist, streaming upload caps, and
batch persistence with cross-document interaction checks.

No real Supabase / provider / network: token verification and providers are
mocked, settings use empty/fake values with _env_file=None.
"""

import asyncio
import uuid

import pytest
from cryptography.fernet import Fernet
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.api.routes_analyze import _select_provider, resolve_vision_provider
from app.core.config import Settings, get_settings
from app.core.security import AuthenticatedUser, get_current_user
import app.core.security as security
import app.services.analysis_pipeline as pipeline
import app.services.interaction_service as interaction_svc
import app.services.reminder_service as reminder_svc
from app.main import app
from app.schemas.analysis import (
    AnalysisResultResponse,
    RawExtractedMedicine,
    RawVLMExtraction,
    RereadPrescriptionPass,
)
from app.schemas.document import QualityMetrics
from app.services import storage_service
from app.services.emergency_service import detect_emergency
from app.services.interaction_service import check_medicine_safety
from app.services.reminder_service import is_allowed_push_endpoint, save_push_subscription
from app.services.upload_validator import read_upload_capped
from app.services.vision_adapter import (
    BaseVisionProvider,
    FallbackVisionProvider,
    GeminiVisionProvider,
    OpenAIVisionProvider,
    ProviderExecutionError,
    get_vision_provider,
    reset_circuit_breakers,
)
from tests.conftest import MockVisionProvider, make_synthetic_report_png


@pytest.fixture(autouse=True)
def _no_rate_limit_and_clean_overrides():
    limiter = app.state.limiter
    was_enabled = limiter.enabled
    limiter.enabled = False
    yield
    limiter.enabled = was_enabled
    app.dependency_overrides.clear()
    reset_circuit_breakers()


def _settings(**kwargs) -> Settings:
    kwargs.setdefault("_env_file", None)
    kwargs.setdefault("gemini_api_key", "")
    kwargs.setdefault("gemini_api_keys", "")
    kwargs.setdefault("openai_api_key", "")
    kwargs.setdefault("hf_api_token", "")
    return Settings(**kwargs)


def _sample_analysis(analysis_id: str = "anl_p0_sample") -> AnalysisResultResponse:
    return AnalysisResultResponse(
        analysis_id=analysis_id,
        provider="mock",
        model="mock-v1",
        document_type="medical_report",
        requested_document_type="Medical Report",
        language="en",
        page_count=1,
        quality_summary=QualityMetrics(
            status="clear", blur_score=180.0, brightness=200.0, width=800, height=600
        ),
        summary="Synthetic sample report.",
    )


def _override_user(user_id: str) -> None:
    app.dependency_overrides[get_current_user] = lambda: AuthenticatedUser(
        user_id=user_id, email=None, is_guest=False
    )


# --------------------------------------------------------------------------
# 1. Auth: guest rejected in production, ownership scoping
# --------------------------------------------------------------------------

def test_guest_and_no_token_rejected_when_demo_guest_disabled():
    app.dependency_overrides[get_settings] = lambda: _settings(
        environment="production", allow_demo_guest=False
    )
    app.dependency_overrides[resolve_vision_provider] = lambda: MockVisionProvider()
    client = TestClient(app)
    guest = {"X-Guest-Session": str(uuid.uuid4())}
    png = make_synthetic_report_png()
    chat_body = {
        "analysis_context": _sample_analysis().model_dump(),
        "question": "What does this report show?",
    }
    for headers in (guest, {}):
        assert client.get("/api/history", headers=headers).status_code == 401
        assert client.get("/api/reminders", headers=headers).status_code == 401
        assert client.get("/api/notifications", headers=headers).status_code == 401
        assert client.get("/api/profile", headers=headers).status_code == 401
        assert client.get("/api/results/anl_x", headers=headers).status_code == 401
        assert client.delete("/api/documents/anl_x", headers=headers).status_code == 401
        assert client.post("/api/chat", json=chat_body, headers=headers).status_code == 401
        assert client.post(
            "/api/documents/upload",
            headers=headers,
            files={"file": ("r.png", png, "image/png")},
        ).status_code == 401
        assert client.post(
            "/api/analyze/auto",
            headers=headers,
            files={"file": ("r.png", png, "image/png")},
            data={},
        ).status_code == 401


def test_guest_allowed_only_when_demo_guest_enabled():
    app.dependency_overrides[get_settings] = lambda: _settings(
        environment="development", allow_demo_guest=True
    )
    client = TestClient(app)
    resp = client.get(
        "/api/history", headers={"X-Guest-Session": str(uuid.uuid4())}
    )
    assert resp.status_code == 200


def test_ownership_scoping_with_mocked_supabase_tokens(monkeypatch):
    async def fake_verify(token, settings):
        users = {"token-a": "p0-user-a", "token-b": "p0-user-b"}
        if token not in users:
            raise HTTPException(status_code=401, detail="Invalid token.")
        return AuthenticatedUser(user_id=users[token], email=None, is_guest=False)

    monkeypatch.setattr(security, "_verify_supabase_token", fake_verify)
    app.dependency_overrides[get_settings] = lambda: _settings(
        environment="production",
        allow_demo_guest=False,
        supabase_url="https://example.supabase.co",
        supabase_anon_key="fake-anon-key",
    )
    analysis_id = f"anl_p0_{uuid.uuid4().hex[:8]}"
    storage_service.save_analysis_record(
        user_id="p0-user-a", filename="a.png", result=_sample_analysis(analysis_id)
    )
    client = TestClient(app)
    a = {"Authorization": "Bearer token-a"}
    b = {"Authorization": "Bearer token-b"}
    try:
        assert client.get(f"/api/results/{analysis_id}", headers=a).status_code == 200
        # User B cannot read or delete user A's document/history.
        assert client.get(f"/api/results/{analysis_id}", headers=b).status_code == 404
        assert client.delete(f"/api/documents/{analysis_id}", headers=b).status_code == 404
        history_b = client.get("/api/history", headers=b).json()
        assert all(entry["analysis_id"] != analysis_id for entry in history_b)
        history_a = client.get("/api/history", headers=a).json()
        assert any(entry["analysis_id"] == analysis_id for entry in history_a)
        # Invalid Bearer token never falls back to guest identity.
        bad = {"Authorization": "Bearer nope", "X-Guest-Session": str(uuid.uuid4())}
        assert client.get("/api/history", headers=bad).status_code == 401
    finally:
        client.delete(f"/api/documents/{analysis_id}", headers=a)


# --------------------------------------------------------------------------
# 2. Emergency detection: EN + Hindi + Hinglish, negation, routine negatives
# --------------------------------------------------------------------------

@pytest.mark.parametrize(
    "text,category",
    [
        ("I have severe chest pain since morning", "chest_pain"),
        ("मुझे सीने में दर्द हो रहा है", "chest_pain"),
        ("mujhe seene me dard ho raha hai", "chest_pain"),
        ("I cannot breathe properly", "breathing_difficulty"),
        ("मुझे सांस लेने में तकलीफ हो रही है", "breathing_difficulty"),
        ("mujhe saans lene me takleef ho rahi hai", "breathing_difficulty"),
        ("His face is drooping and speech is slurred", "stroke_signs"),
        ("उनका मुंह टेढ़ा हो गया है", "stroke_signs"),
        ("unka chehra tedha ho gaya hai, bolne me ladkhadahat hai", "stroke_signs"),
        ("There is heavy bleeding from the wound", "severe_bleeding"),
        ("बहुत खून बह रहा है, खून नहीं रुक रहा", "severe_bleeding"),
        ("bahut khoon beh raha hai", "severe_bleeding"),
        ("He is unconscious and not waking up", "unconsciousness"),
        ("वह बेहोश है, होश नहीं आ रहा", "unconsciousness"),
        ("woh behosh hai, jaag nahi raha", "unconsciousness"),
        ("I want to kill myself", "suicidal_intent"),
        ("मैं आत्महत्या करना चाहता हूँ", "suicidal_intent"),
        ("main khud ko maar dunga, jeene ka man nahi hai", "suicidal_intent"),
    ],
)
def test_emergency_detection_multilingual(text, category):
    alert = detect_emergency(text)
    assert alert is not None
    assert alert.detected is True
    assert alert.category == category
    assert "112" in alert.action
    assert "diagnos" in alert.message.lower()  # explicitly non-diagnostic


@pytest.mark.parametrize(
    "text",
    [
        "No chest pain reported.",
        "Patient denies chest pain and breathing difficulty.",
        "seene me dard nahi hai",
        "सीने में दर्द नहीं है",
        "Hemoglobin 13.5 g/dL. Chest X-ray normal. Breathing rate 16/min.",
        "Suicidal ideation: denied.",
        "Routine follow-up in 2 weeks. Take medicines after food.",
        "Heart rate 72 bpm, blood pressure 120/80 mmHg.",
    ],
)
def test_emergency_detection_negatives(text):
    assert detect_emergency(text) is None


def test_emergency_negation_does_not_hide_real_symptom():
    assert detect_emergency("No fever, but chest pain hai").category == "chest_pain"
    assert detect_emergency("chest pain nahi ruk raha").category == "chest_pain"


def test_suicidal_alert_is_supportive_with_crisis_guidance():
    alert = detect_emergency("I don't want to live anymore")
    assert alert.category == "suicidal_intent"
    assert "112" in alert.action
    assert "14416" in alert.action  # Tele-MANAS (India)
    assert "support" in alert.message.lower()


class _CountingProvider(MockVisionProvider):
    def __init__(self):
        super().__init__()
        self.calls = 0

    async def analyze_image(self, *args, **kwargs):
        self.calls += 1
        return await super().analyze_image(*args, **kwargs)

    async def generate_structured_text(self, *args, **kwargs):
        self.calls += 1
        return await super().generate_structured_text(*args, **kwargs)


def test_chat_emergency_short_circuits_without_provider_call():
    provider = _CountingProvider()
    app.dependency_overrides[resolve_vision_provider] = lambda: provider
    _override_user("p0-chat-emergency")
    resp = TestClient(app).post(
        "/api/chat",
        json={
            "analysis_context": _sample_analysis().model_dump(),
            "question": "mujhe seene me dard ho raha hai, kya karu?",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["emergency_alert"]["detected"] is True
    assert body["emergency_alert"]["category"] == "chest_pain"
    assert "112" in body["answer"]
    assert provider.calls == 0


def test_analyze_user_text_emergency_alert_and_routine_null():
    app.dependency_overrides[resolve_vision_provider] = lambda: MockVisionProvider()
    _override_user(f"p0-analyze-{uuid.uuid4().hex[:6]}")
    client = TestClient(app)
    png = make_synthetic_report_png()
    resp = client.post(
        "/api/analyze/auto",
        files={"file": ("r.png", png, "image/png")},
        data={"user_text": "मुझे सांस लेने में तकलीफ है"},
    )
    assert resp.status_code == 200
    assert resp.json()["emergency_alert"]["category"] == "breathing_difficulty"

    resp2 = client.post(
        "/api/analyze/auto",
        files={"file": ("r.png", png, "image/png")},
        data={"user_text": "routine checkup report"},
    )
    assert resp2.status_code == 200
    assert resp2.json()["emergency_alert"] is None


# --------------------------------------------------------------------------
# 3. No consent gate, provider pinning, enrichments follow server config
# --------------------------------------------------------------------------


def test_analyze_batch_chat_drawing_proceed_without_consent():
    """No consent fields anywhere: requests go straight to the provider.

    Legacy consent fields from older clients (even false) are ignored,
    never a 403.
    """
    provider = _CountingProvider()
    app.dependency_overrides[resolve_vision_provider] = lambda: provider
    _override_user(f"p0-noconsent-{uuid.uuid4().hex[:6]}")
    client = TestClient(app)
    png = make_synthetic_report_png()

    resp = client.post(
        "/api/analyze/auto", files={"file": ("r.png", png, "image/png")}, data={}
    )
    assert resp.status_code == 200, resp.text
    assert provider.calls >= 1

    resp = client.post(
        "/api/analyze/batch",
        files=[("files", ("r.png", png, "image/png"))],
        data={"provider_consent": "false", "consent_fallback": "false"},
    )
    assert resp.status_code == 200, resp.text

    resp = client.post(
        "/api/analyze/drawing",
        files={"file": ("r.png", png, "image/png")},
        data={},
    )
    assert resp.status_code == 200, resp.text

    resp = client.post(
        "/api/chat",
        json={
            "analysis_context": _sample_analysis().model_dump(),
            "question": "What is shown?",
            "provider_consent": False,
            "consent_enrichments": False,
        },
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["answer"]


def test_chat_emergency_alert_without_consent_and_no_provider_call():
    provider = _CountingProvider()
    app.dependency_overrides[resolve_vision_provider] = lambda: provider
    _override_user("p0-chat-emergency-noconsent")
    resp = TestClient(app).post(
        "/api/chat",
        json={
            "analysis_context": _sample_analysis().model_dump(),
            "question": "I have chest pain right now",
        },
    )
    assert resp.status_code == 200
    assert resp.json()["emergency_alert"]["category"] == "chest_pain"
    assert provider.calls == 0

def test_provider_pinned_by_default_no_silent_fallback():
    settings = _settings(
        vision_provider="gemini",
        gemini_api_key="fake-gemini-key",
        openai_api_key="fake-openai-key",
    )
    pinned = get_vision_provider(settings)
    assert isinstance(pinned, GeminiVisionProvider)
    assert not isinstance(pinned, FallbackVisionProvider)

    with_fallback = get_vision_provider(settings, allow_fallback=True)
    assert isinstance(with_fallback, FallbackVisionProvider)

    # Requesting the other provider selects it directly, still pinned:
    # no fallback wrapper is wired by any route.
    selected = _select_provider(pinned, settings, "openai")
    assert isinstance(selected, OpenAIVisionProvider)
    assert not isinstance(selected, FallbackVisionProvider)

    # Even a fallback wrapper handed in is unwrapped to its primary.
    unwrapped = _select_provider(with_fallback, settings, None)
    assert isinstance(unwrapped, GeminiVisionProvider)
    assert not isinstance(unwrapped, FallbackVisionProvider)


def test_fallback_wrapper_does_not_call_secondary_when_disabled():
    class _Schema(AnalysisResultResponse):
        pass

    class _Failing(BaseVisionProvider):
        provider_name = "gemini"
        model_name = "fake"

        def is_configured(self):
            return True

        async def analyze_image(self, *a, **k):
            raise ProviderExecutionError("primary down", status_code=503)

        async def generate_structured_text(self, *a, **k):
            raise ProviderExecutionError("primary down", status_code=503)

    class _Secondary(BaseVisionProvider):
        provider_name = "openai"
        model_name = "fake"
        called = False

        def is_configured(self):
            return True

        async def analyze_image(self, *a, **k):
            type(self).called = True
            raise AssertionError("secondary must not be called")

        async def generate_structured_text(self, *a, **k):
            type(self).called = True
            raise AssertionError("secondary must not be called")

    wrapper = FallbackVisionProvider(
        primary=_Failing(), fallback=_Secondary(), allow_fallback=False
    )
    with pytest.raises(ProviderExecutionError):
        asyncio.run(wrapper.generate_structured_text("hi", RereadPrescriptionPass))
    assert _Secondary.called is False


def test_enrichment_config_defaults_off():
    settings = _settings()
    assert settings.enable_nlp_enrichment is False
    assert settings.enable_public_drug_lookup is False



def test_nlp_enrichment_follows_server_config_only(monkeypatch):
    """HF enrichment runs iff ENABLE_NLP_ENRICHMENT is on; no consent field."""
    calls = {"n": 0}

    async def fake_enrich(result, settings):
        calls["n"] += 1
        from app.schemas.analysis import NLPEnrichmentResult

        return NLPEnrichmentResult(execution_mode="disabled")

    monkeypatch.setattr(pipeline, "enrich_analysis_with_nlp", fake_enrich)
    app.dependency_overrides[resolve_vision_provider] = lambda: MockVisionProvider()
    _override_user(f"p0-nlp-{uuid.uuid4().hex[:6]}")
    client = TestClient(app)
    png = make_synthetic_report_png()

    # Config off (default): enrichment not called, status says disabled.
    app.dependency_overrides[get_settings] = lambda: _settings(
        enable_nlp_enrichment=False
    )
    resp = client.post(
        "/api/analyze/auto",
        files={"file": ("r.png", png, "image/png")},
        data={},
    )
    assert resp.status_code == 200, resp.text
    assert calls["n"] == 0
    assert "disabled" in resp.json()["nlp_status"]

    # Config on: enrichment runs with no consent field in the request.
    app.dependency_overrides[get_settings] = lambda: _settings(
        enable_nlp_enrichment=True, hf_api_token="fake-hf-token"
    )
    resp = client.post(
        "/api/analyze/auto",
        files={"file": ("r.png", png, "image/png")},
        data={},
    )
    assert resp.status_code == 200, resp.text
    assert calls["n"] == 1

def test_interaction_check_makes_no_public_lookup_by_default(monkeypatch):
    class _ExplodingClient:
        def __init__(self, *a, **k):
            raise AssertionError("public drug lookup must not run by default")

    monkeypatch.setattr(interaction_svc.httpx, "AsyncClient", _ExplodingClient)
    result = asyncio.run(
        check_medicine_safety([{"name": "Warfarin"}, {"name": "Aspirin"}])
    )
    # Offline local table still finds the interaction.
    assert result["interactions"]
    assert result["interactions"][0]["source"] == "local_fallback"



def test_tts_proceeds_without_consent(monkeypatch):
    from app.api import routes_voice
    from app.api.routes_voice import resolve_drawing_tts_provider

    calls = {"n": 0}

    async def fake_tts(text, language="en"):
        calls["n"] += 1
        return b"ID3"

    class _FakeDrawingTTS:
        async def synthesize(self, text, language):
            calls["n"] += 1
            return b"RIFF"

    monkeypatch.setattr(routes_voice, "synthesize_speech_mp3", fake_tts)
    app.dependency_overrides[resolve_drawing_tts_provider] = (
        lambda: _FakeDrawingTTS()
    )
    _override_user("p0-tts")
    client = TestClient(app)

    resp = client.post("/api/voice/synthesize", json={"text": "Hello", "language": "en"})
    assert resp.status_code == 200, resp.text
    assert calls["n"] == 1

    resp = client.post(
        "/api/voice/drawing-synthesize", json={"text": "Hello", "language": "en"}
    )
    assert resp.status_code == 200, resp.text
    assert calls["n"] == 2

    # Legacy consent field (even false) is ignored, not a 403.
    resp = client.post(
        "/api/voice/synthesize",
        json={"text": "Hello", "language": "en", "consent_enrichments": False},
    )
    assert resp.status_code == 200, resp.text
    assert calls["n"] == 3

# --------------------------------------------------------------------------
# 4. Push endpoint SSRF allowlist
# --------------------------------------------------------------------------

@pytest.mark.parametrize(
    "endpoint",
    [
        "https://fcm.googleapis.com/fcm/send/abc123",
        "https://updates.push.services.mozilla.com/wpush/v2/abc",
        "https://web.push.apple.com/abc123",
        "https://wns2-bl2p.notify.windows.com/w/?token=abc",
        "https://fcm.googleapis.com:443/fcm/send/abc",
    ],
)
def test_push_endpoint_allowlist_accepts_known_services(endpoint):
    assert is_allowed_push_endpoint(endpoint) is True


@pytest.mark.parametrize(
    "endpoint",
    [
        "http://fcm.googleapis.com/fcm/send/abc",
        "https://evil.example.com/push",
        "https://fcm.googleapis.com.evil.example.com/push",
        "https://evilfcm.googleapis.com/push",
        "https://169.254.169.254/latest/meta-data",
        "https://localhost/push",
        "https://127.0.0.1/push",
        "https://user:pass@fcm.googleapis.com/push",
        "https://fcm.googleapis.com:8443/push",
        "https://push.services.mozilla.com/wpush",
        "https://evilpush.services.mozilla.com/wpush",
        "not-a-url",
        "",
        None,
    ],
)
def test_push_endpoint_allowlist_rejects_others(endpoint):
    assert is_allowed_push_endpoint(endpoint) is False


def test_save_push_subscription_rejects_ssrf_endpoint(tmp_path, monkeypatch):
    monkeypatch.setattr(reminder_svc, "_DB_PATH", tmp_path / "push.sqlite3")
    reminder_svc.init_reminder_storage()
    settings = _settings(
        push_subscription_encryption_key=Fernet.generate_key().decode()
    )
    sub = {
        "endpoint": "https://169.254.169.254/latest/meta-data",
        "keys": {"p256dh": "x", "auth": "y"},
    }
    with pytest.raises(ValueError):
        save_push_subscription("p0-push-user", sub, settings)
    sub["endpoint"] = "https://fcm.googleapis.com/fcm/send/abc"
    save_push_subscription("p0-push-user", sub, settings)  # must not raise


# --------------------------------------------------------------------------
# 5. Streaming upload size caps
# --------------------------------------------------------------------------

def test_read_upload_capped_aborts_early():
    class _EndlessUpload:
        def __init__(self):
            self.served = 0

        async def read(self, size=-1):
            self.served += size
            return b"x" * size

    upload = _EndlessUpload()
    with pytest.raises(HTTPException) as excinfo:
        asyncio.run(read_upload_capped(upload, 100_000))
    assert excinfo.value.status_code == 413
    # Stopped within one chunk past the cap; did not drain the stream.
    assert upload.served <= 100_000 + 64 * 1024


def test_oversize_uploads_rejected_413():
    app.dependency_overrides[get_settings] = lambda: _settings(max_file_size_mb=1)
    app.dependency_overrides[resolve_vision_provider] = lambda: MockVisionProvider()
    _override_user("p0-oversize")
    client = TestClient(app)
    big = make_synthetic_report_png() + b"\x00" * (1024 * 1024)
    assert client.post(
        "/api/documents/upload", files={"file": ("big.png", big, "image/png")}
    ).status_code == 413
    assert client.post(
        "/api/analyze/auto",
        files={"file": ("big.png", big, "image/png")},
        data={},
    ).status_code == 413
    assert client.post(
        "/api/analyze/batch",
        files=[("files", ("big.png", big, "image/png"))],
        data={},
    ).status_code == 413


# --------------------------------------------------------------------------
# 6. Batch persistence + cross-document interaction check
# --------------------------------------------------------------------------

class _BatchMedicineProvider(BaseVisionProvider):
    """First document yields Warfarin, second yields Aspirin (known pair)."""

    provider_name = "mock_batch"
    model_name = "mock-batch-v1"

    def __init__(self):
        self.doc_index = 0

    def is_configured(self):
        return True

    async def analyze_image(self, image_bytes, mime_type, prompt, schema):
        if schema is RereadPrescriptionPass:
            return schema.model_validate({"medicines": [], "notes": []})
        name = "Warfarin" if self.doc_index == 0 else "Aspirin"
        self.doc_index += 1
        extraction = RawVLMExtraction(
            document_type="prescription",
            medicines=[
                RawExtractedMedicine(
                    name=name,
                    dosage="5 mg" if name == "Warfarin" else "75 mg",
                    frequency="OD",
                    duration="30 days",
                    readability="clear",
                    source_text=f"Tab {name}",
                )
            ],
            summary=f"Prescription with {name}.",
        )
        return schema.model_validate(extraction.model_dump())

    async def generate_structured_text(self, prompt, schema):
        return schema.model_validate({"answer": "ok", "grounded_fields": []})


def test_batch_persisted_as_returned_with_cross_document_interactions():
    user_id = f"p0-batch-{uuid.uuid4().hex[:8]}"
    app.dependency_overrides[resolve_vision_provider] = lambda: _BatchMedicineProvider()
    _override_user(user_id)
    client = TestClient(app)
    png = make_synthetic_report_png()
    resp = client.post(
        "/api/analyze/batch",
        files=[
            ("files", ("rx1.png", png, "image/png")),
            ("files", ("rx2.png", png, "image/png")),
        ],
        data={
            "document_type": "Prescription",
            "language": "en",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert len(body["source_documents"]) == 2
    assert {m["name"] for m in body["medicines"]} == {"Warfarin", "Aspirin"}
    # Cross-document interaction found even though each doc alone has 1 med.
    interactions = body["safety_check"]["interactions"]
    assert interactions, "expected cross-document Warfarin/Aspirin interaction"
    pair = {interactions[0]["drug_a"], interactions[0]["drug_b"]}
    assert pair == {"Warfarin", "Aspirin"}

    # Persisted exactly as returned, under the combined id, once in history.
    stored = client.get(f"/api/results/{body['analysis_id']}")
    assert stored.status_code == 200
    assert stored.json()["safety_check"] == body["safety_check"]
    assert stored.json()["source_documents"] == body["source_documents"]
    history = client.get("/api/history").json()
    assert [h["analysis_id"] for h in history] == [body["analysis_id"]]
