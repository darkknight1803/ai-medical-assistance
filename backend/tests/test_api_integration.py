"""FastAPI integration tests covering upload preprocessing, auth isolation, VLM flow, and errors."""

import uuid
from types import SimpleNamespace

from fastapi.testclient import TestClient
from fastapi import HTTPException

from app.api.routes_analyze import resolve_vision_provider
from app.core.config import Settings, get_settings
from app.core.security import AuthenticatedUser, get_current_user
from app.main import app
from app.services.vision_adapter import ProviderRateLimitError
from tests.conftest import MockVisionProvider, make_synthetic_pdf, make_synthetic_report_png


def test_health_endpoint():
    client = TestClient(app)
    assert client.head("/").status_code == 200
    assert client.head("/health").status_code == 200
    resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "healthy"
    assert body["traditional_ocr_used"] is False


def test_upload_inspects_multipage_pdf_and_returns_quality():
    client = TestClient(app)
    pdf_bytes = make_synthetic_pdf(page_count=2)
    resp = client.post(
        "/api/documents/upload",
        headers={"X-Guest-Session": "11111111-1111-4111-8111-111111111111"},
        
        files={"file": ("sample_lab.pdf", pdf_bytes, "application/pdf")},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["page_count"] == 2
    assert len(data["pages"]) == 2
    assert data["detected_mime"] == "application/pdf"


def test_analyze_returns_503_honestly_when_api_key_missing():
    app.dependency_overrides[get_settings] = lambda: Settings(
        _env_file=None,
        vision_provider="gemini",
        gemini_api_key="",
        gemini_api_keys="",
        allow_demo_guest=True,
    )
    try:
        client = TestClient(app)
        png = make_synthetic_report_png()
        resp = client.post(
            "/api/analyze/auto",
            headers={"X-Guest-Session": "11111111-1111-4111-8111-111111111111"},
        
            files={"file": ("report.png", png, "image/png")},
            data={"document_type": "Medical Report", "language": "en"},
        )
        assert resp.status_code == 503
        assert resp.json()["detail"]["error"] == "vision_provider_not_configured"
    finally:
        app.dependency_overrides.clear()


def test_medical_drawing_analysis_is_structured_persisted_and_image_only():
    current_user = {"id": "drawing-user"}
    app.dependency_overrides[resolve_vision_provider] = lambda: MockVisionProvider()
    app.dependency_overrides[get_current_user] = lambda: AuthenticatedUser(
        user_id=current_user["id"],
        email=None,
        is_guest=False,
    )
    analysis_id = None
    try:
        client = TestClient(app)
        drawing = make_synthetic_report_png()
        response = client.post(
            "/api/analyze/drawing",
            files={"file": ("heart-sketch.png", drawing, "image/png")},
            data={"language": "en"},
        )
        assert response.status_code == 200
        result = response.json()
        analysis_id = result["analysis_id"]
        assert result["requested_document_type"] == "Medical Drawing"
        assert result["drawing_explanation"]["what_is_shown"]
        assert result["drawing_explanation"]["localized_disclaimer"]
        assert len(result["drawing_explanation"]["localized_section_titles"]) == 14
        assert result["drawing_explanation"]["visible_regions"][0]["label"] == "Heart outline"

        stored = client.get(f"/api/results/{analysis_id}")
        assert stored.status_code == 200
        assert stored.json()["drawing_explanation"]["simple_summary"] == (
            "This is a labeled heart sketch; it is not a diagnosis."
        )

        pdf_response = client.post(
            "/api/analyze/drawing",
            files={"file": ("drawing.pdf", make_synthetic_pdf(), "application/pdf")},
            data={"language": "en"},
        )
        assert pdf_response.status_code == 415
    finally:
        if analysis_id:
            TestClient(app).delete(f"/api/documents/{analysis_id}")
        app.dependency_overrides.clear()


def test_medical_drawing_analysis_rate_limit_returns_retry_after():
    class RateLimitedVisionProvider(MockVisionProvider):
        async def analyze_image(self, image_bytes, mime_type, prompt, schema):
            raise ProviderRateLimitError("Gemini quota is temporarily limited.")

    app.dependency_overrides[resolve_vision_provider] = lambda: RateLimitedVisionProvider()
    app.dependency_overrides[get_current_user] = lambda: AuthenticatedUser(
        user_id="drawing-rate-limit-user",
        email=None,
        is_guest=False,
    )
    try:
        response = TestClient(app).post(
            "/api/analyze/drawing",
            files={"file": ("sample.png", make_synthetic_report_png(), "image/png")},
            data={"language": "en"},
        )
        assert response.status_code == 429
        assert response.headers["retry-after"] == "60"
        assert response.json()["detail"]["error"] == "rate_limited"
    finally:
        app.dependency_overrides.clear()


def test_full_mocked_pipeline_translation_chat_and_ownership_isolation():
    current_user = {"id": "user-alpha"}

    app.dependency_overrides[resolve_vision_provider] = lambda: MockVisionProvider()
    app.dependency_overrides[get_current_user] = lambda: AuthenticatedUser(
        user_id=current_user["id"],
        email="alpha@example.com",
        is_guest=False,
    )
    try:
        client = TestClient(app)
        png = make_synthetic_report_png()

        # 1. Analyze synthetic document
        analyze_resp = client.post(
            "/api/analyze/auto",
            files={"file": ("synthetic_report.png", png, "image/png")},
            data={"document_type": "Medical Report", "language": "en"},
        )
        assert analyze_resp.status_code == 200
        analysis = analyze_resp.json()
        analysis_id = analysis["analysis_id"]
        assert analysis["tests"][0]["range_status"] == "below_report_range"
        assert analysis["medicines"][0]["agreement"] == "matched"
        assert len(analysis["diagrams"]) == 1

        # 2. Translate validated output to Hindi
        tr_resp = client.post(
            "/api/translate",
            json={"analysis": analysis, "target_language": "hi"},
        )
        assert tr_resp.status_code == 200
        assert tr_resp.json()["target_language"] == "Hindi"

        # 3. Document chatbot blocks diagnosis question, answers grounded question
        unsafe_chat = client.post(
            "/api/chat",
            json={
                "analysis_context": analysis,
                "question": "Please diagnose what disease do I have?",
                "language": "en",
            },
        )
        assert unsafe_chat.status_code == 200
        assert unsafe_chat.json()["blocked_reason"] == "clinical_safety_guardrail"

        safe_chat = client.post(
            "/api/chat",
            json={
                "analysis_context": analysis,
                "question": "What is my Hemoglobin value?",
                "language": "en",
            },
        )
        assert safe_chat.status_code == 200
        assert "9.8" in safe_chat.json()["answer"]

        # 4. Ownership isolation check: user-beta cannot view or delete user-alpha's record
        current_user["id"] = "user-beta"
        forbidden_get = client.get(f"/api/results/{analysis_id}")
        assert forbidden_get.status_code == 404

        forbidden_del = client.delete(f"/api/documents/{analysis_id}")
        assert forbidden_del.status_code == 404

        # 5. Owner can fetch & delete cleanly
        current_user["id"] = "user-alpha"
        ok_del = client.delete(f"/api/documents/{analysis_id}")
        assert ok_del.status_code == 200
        assert ok_del.json()["deleted"] is True
    finally:
        app.dependency_overrides.clear()


def test_cors_preflight_allows_local_dev_ports_and_private_network():
    client = TestClient(app)
    resp = client.options(
        "/api/analyze/auto",
        headers={
            "Origin": "http://localhost:5174",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "authorization,content-type,x-requested-with",
            "Access-Control-Request-Private-Network": "true",
        },
    )
    assert resp.status_code == 200
    assert resp.headers.get("access-control-allow-origin") == "http://localhost:5174"
    assert resp.headers.get("access-control-allow-private-network") == "true"


def test_allowed_origins_strips_trailing_slashes():
    s = Settings(
        frontend_url="https://example-frontend.app/",
        cors_extra_origins="http://localhost:5173/, https://example-frontend.app",
    )
    assert s.allowed_origins == [
        "https://example-frontend.app",
        "http://localhost:5173",
    ]


def test_server_gemini_key_pool_and_provider_selection():
    from app.api.routes_analyze import _select_provider
    from app.services.vision_adapter import GeminiVisionProvider, OpenAIVisionProvider

    s = Settings(
        vision_provider="gemini",
        gemini_api_key="server-key-1",
        gemini_api_keys="server-key-2, server-key-1",
        openai_api_key="sk-test-openai",
    )
    assert s.gemini_key_pool == ["server-key-1", "server-key-2"]

    base = GeminiVisionProvider(s)
    selected = _select_provider(base, s, requested_provider="gemini")
    assert isinstance(getattr(selected, "primary", selected), GeminiVisionProvider)
    selected_openai = _select_provider(base, s, requested_provider="gpt-4o")
    assert isinstance(getattr(selected_openai, "primary", selected_openai), OpenAIVisionProvider)
    assert selected_openai.model_name == "gpt-4o"
    assert s.gemini_key_pool == ["server-key-1", "server-key-2"]
    try:
        _select_provider(base, s, requested_provider="cloud_vision")
    except HTTPException as exc:
        assert exc.status_code == 400
    else:
        raise AssertionError("Unsupported providers must not be selectable.")

    netlify_preflight = TestClient(app).options(
        "/api/analyze/auto",
        headers={
            "Origin": "https://doc-re.netlify.app",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type,x-guest-session",
        },
    )
    assert netlify_preflight.status_code == 200
    assert netlify_preflight.headers.get("access-control-allow-origin") == "https://doc-re.netlify.app"


def test_gemini_model_selection_uses_current_available_catalog():
    from app.services.vision_adapter import GeminiVisionProvider

    api_key = f"catalog-test-{uuid.uuid4()}"
    settings = Settings(gemini_api_key=api_key, vision_model="")
    provider = GeminiVisionProvider(settings)

    class FakeModels:
        def list(self):
            return [
                SimpleNamespace(
                    name="models/gemini-current-flash-lite",
                    supported_actions=["generateContent"],
                ),
                SimpleNamespace(
                    name="models/gemini-current-pro",
                    supported_actions=["generateContent"],
                ),
                SimpleNamespace(
                    name="models/gemini-current-embedding",
                    supported_actions=["embedContent"],
                ),
            ]

    client = SimpleNamespace(models=FakeModels())
    assert provider.candidate_models(client, api_key) == [
        "gemini-current-flash-lite"
    ]
