"""Unit tests for vision provider retries, model switching, fallback, and circuit breaking."""

import asyncio
from types import SimpleNamespace

import pytest
from google.genai import errors as genai_errors
from pydantic import BaseModel

import app.services.vision_adapter as va
from app.core.config import Settings
from app.services.vision_adapter import (
    FallbackVisionProvider,
    GeminiVisionProvider,
    OpenAIVisionProvider,
    ProviderExecutionError,
    get_vision_provider,
    reset_circuit_breakers,
)


class _DummySchema(BaseModel):
    answer: str


@pytest.fixture(autouse=True)
def _clean_circuit_breakers():
    reset_circuit_breakers()
    yield
    reset_circuit_breakers()


def test_retry_then_success(monkeypatch):
    """Transient 503 errors are retried up to 3 attempts with exponential backoff and succeed."""
    sleep_delays: list[float] = []

    async def fake_sleep(delay: float) -> None:
        sleep_delays.append(delay)

    monkeypatch.setattr(va.asyncio, "sleep", fake_sleep)

    settings = Settings(
        _env_file=None,
        gemini_api_key="test-gemini-key",
        gemini_api_keys="",
        vision_model="gemini-2.5-flash",
    )
    provider = GeminiVisionProvider(settings)

    attempts = 0

    class FakeModels:
        def generate_content(self, *, model, contents, config):
            nonlocal attempts
            attempts += 1
            if attempts < 3:
                raise genai_errors.APIError(
                    503,
                    {"error": {"message": "No capacity available for model"}},
                )
            return SimpleNamespace(text='{"answer": "ok"}')

    fake_client = SimpleNamespace(models=FakeModels())
    monkeypatch.setattr(provider, "_build_client", lambda _key: fake_client)
    monkeypatch.setattr(provider, "candidate_models", lambda _c, _k: ["gemini-2.5-flash"])

    result = asyncio.run(
        provider.generate_structured_text("Return ok", _DummySchema)
    )

    assert result.answer == "ok"
    assert attempts == 3
    assert len(sleep_delays) == 2
    assert 1.0 <= sleep_delays[0] <= 1.5
    assert 2.0 <= sleep_delays[1] <= 2.5
    assert provider.last_used_model == "gemini-2.5-flash"


@pytest.mark.parametrize("status_code", [400, 401, 403])
def test_never_retries_non_transient_status_codes(monkeypatch, status_code: int):
    """HTTP 400, 401, and 403 must never be retried."""
    sleep_calls = 0

    async def fake_sleep(_delay: float) -> None:
        nonlocal sleep_calls
        sleep_calls += 1

    monkeypatch.setattr(va.asyncio, "sleep", fake_sleep)

    settings = Settings(
        _env_file=None,
        gemini_api_key="test-gemini-key",
        gemini_api_keys="",
        vision_model="gemini-2.5-flash",
    )
    provider = GeminiVisionProvider(settings)

    attempts = 0

    class FakeModels:
        def generate_content(self, *, model, contents, config):
            nonlocal attempts
            attempts += 1
            raise genai_errors.APIError(
                status_code,
                {"error": {"message": f"HTTP {status_code}"}},
            )

    fake_client = SimpleNamespace(models=FakeModels())
    monkeypatch.setattr(provider, "_build_client", lambda _key: fake_client)
    monkeypatch.setattr(provider, "candidate_models", lambda _c, _k: ["gemini-2.5-flash"])

    with pytest.raises(ProviderExecutionError):
        asyncio.run(provider.generate_structured_text("Return ok", _DummySchema))

    assert attempts == 1
    assert sleep_calls == 0


def test_gemini_switches_candidate_model_after_transient_retries(monkeypatch):
    """If the first candidate model fails all 3 attempts with 503, Gemini tries the next model."""
    async def fake_sleep(_delay: float) -> None:
        return None

    monkeypatch.setattr(va.asyncio, "sleep", fake_sleep)

    settings = Settings(gemini_api_key="test-gemini-key", vision_model="")
    provider = GeminiVisionProvider(settings)

    called_models: list[str] = []

    class FakeModels:
        def generate_content(self, *, model, contents, config):
            called_models.append(model)
            if model == "gemini-2.5-flash-lite":
                raise genai_errors.APIError(
                    503,
                    {"error": {"message": "503 UNAVAILABLE"}},
                )
            return SimpleNamespace(text='{"answer": "from-second-model"}')

    fake_client = SimpleNamespace(models=FakeModels())
    monkeypatch.setattr(provider, "_build_client", lambda _key: fake_client)
    monkeypatch.setattr(
        provider,
        "candidate_models",
        lambda _c, _k: ["gemini-2.5-flash-lite", "gemini-2.5-flash"],
    )

    result = asyncio.run(
        provider.generate_structured_text("Return ok", _DummySchema)
    )

    assert result.answer == "from-second-model"
    assert called_models == [
        "gemini-2.5-flash-lite",
        "gemini-2.5-flash-lite",
        "gemini-2.5-flash-lite",
        "gemini-2.5-flash",
    ]
    assert provider.last_used_model == "gemini-2.5-flash"


def test_fallback_to_second_provider_gemini_to_openai_and_vice_versa(monkeypatch):
    """get_vision_provider falls back from Gemini to OpenAI and vice versa when configured."""
    # Case 1: Primary Gemini fails -> falls back to OpenAI
    settings = Settings(
        vision_provider="gemini",
        gemini_api_key="test-gemini-key",
        openai_api_key="test-openai-key",
        openai_model="gpt-4o",
    )
    wrapper = get_vision_provider(settings, allow_fallback=True)
    assert isinstance(wrapper, FallbackVisionProvider)
    assert isinstance(wrapper.primary, GeminiVisionProvider)
    assert isinstance(wrapper.fallback, OpenAIVisionProvider)

    async def gemini_fail(*_args, **_kwargs):
        raise ProviderExecutionError("503 UNAVAILABLE", status_code=503)

    async def openai_ok(*_args, **_kwargs):
        wrapper.fallback.last_used_provider = "openai"
        wrapper.fallback.last_used_model = "gpt-4o"
        return _DummySchema(answer="openai-fallback-ok")

    monkeypatch.setattr(wrapper.primary, "analyze_image", gemini_fail)
    monkeypatch.setattr(wrapper.fallback, "analyze_image", openai_ok)

    res1 = asyncio.run(
        wrapper.analyze_image(b"img", "image/png", "prompt", _DummySchema)
    )
    assert res1.answer == "openai-fallback-ok"
    assert wrapper.last_used_provider == "openai"
    assert wrapper.last_used_model == "gpt-4o"

    # Case 2: Primary OpenAI fails -> falls back to Gemini
    reset_circuit_breakers()
    settings_rev = Settings(
        vision_provider="openai",
        gemini_api_key="test-gemini-key",
        openai_api_key="test-openai-key",
    )
    wrapper_rev = get_vision_provider(settings_rev, allow_fallback=True)
    assert isinstance(wrapper_rev, FallbackVisionProvider)
    assert isinstance(wrapper_rev.primary, OpenAIVisionProvider)
    assert isinstance(wrapper_rev.fallback, GeminiVisionProvider)

    async def openai_fail(*_args, **_kwargs):
        raise ProviderExecutionError("502 Bad Gateway", status_code=502)

    async def gemini_ok(*_args, **_kwargs):
        wrapper_rev.fallback.last_used_provider = "gemini"
        wrapper_rev.fallback.last_used_model = "gemini-2.5-flash"
        return _DummySchema(answer="gemini-fallback-ok")

    monkeypatch.setattr(wrapper_rev.primary, "generate_structured_text", openai_fail)
    monkeypatch.setattr(wrapper_rev.fallback, "generate_structured_text", gemini_ok)

    res2 = asyncio.run(
        wrapper_rev.generate_structured_text("prompt", _DummySchema)
    )
    assert res2.answer == "gemini-fallback-ok"
    assert wrapper_rev.last_used_provider == "gemini"
    assert wrapper_rev.last_used_model == "gemini-2.5-flash"


def test_circuit_breaker_opens_after_3_failures_and_recovers(monkeypatch):
    """After 3 consecutive failures, provider is skipped for 60s, then retried after cooldown."""
    now = [1000.0]
    monkeypatch.setattr(va.time, "monotonic", lambda: now[0])

    settings = Settings(
        vision_provider="gemini",
        gemini_api_key="test-gemini-key",
        openai_api_key="test-openai-key",
    )
    wrapper = get_vision_provider(settings, allow_fallback=True)
    assert isinstance(wrapper, FallbackVisionProvider)

    gemini_calls = 0
    openai_calls = 0
    gemini_should_fail = True

    async def gemini_call(*_args, **_kwargs):
        nonlocal gemini_calls
        gemini_calls += 1
        if gemini_should_fail:
            raise ProviderExecutionError("503 UNAVAILABLE", status_code=503)
        wrapper.primary.last_used_provider = "gemini"
        wrapper.primary.last_used_model = "gemini-2.5-flash"
        return _DummySchema(answer="gemini-recovered")

    async def openai_call(*_args, **_kwargs):
        nonlocal openai_calls
        openai_calls += 1
        wrapper.fallback.last_used_provider = "openai"
        wrapper.fallback.last_used_model = "gpt-4o"
        return _DummySchema(answer="openai-ok")

    monkeypatch.setattr(wrapper.primary, "generate_structured_text", gemini_call)
    monkeypatch.setattr(wrapper.fallback, "generate_structured_text", openai_call)

    # Failures 1, 2, 3 trigger fallback and open Gemini's circuit breaker.
    for _ in range(3):
        res = asyncio.run(wrapper.generate_structured_text("prompt", _DummySchema))
        assert res.answer == "openai-ok"

    assert gemini_calls == 3
    assert openai_calls == 3

    # 4th call within 60s: Gemini must be skipped completely.
    now[0] += 30.0
    res4 = asyncio.run(wrapper.generate_structured_text("prompt", _DummySchema))
    assert res4.answer == "openai-ok"
    assert gemini_calls == 3  # Still 3! Skipped due to open circuit.
    assert openai_calls == 4

    # Advance past 60s cooldown: Gemini is tried again and succeeds.
    now[0] += 31.0
    gemini_should_fail = False
    res5 = asyncio.run(wrapper.generate_structured_text("prompt", _DummySchema))
    assert res5.answer == "gemini-recovered"
    assert gemini_calls == 4
    assert openai_calls == 4
