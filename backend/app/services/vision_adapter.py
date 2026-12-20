
"""Multimodal Vision AI adapters (Google Gemini Vision & OpenAI GPT-4o) for visual and text generation."""

import asyncio
import base64
import hashlib
import json
import random
import re
import threading
import time
from abc import ABC, abstractmethod
from collections.abc import Awaitable, Callable
from typing import TypeVar

import httpx
from google import genai
from google.genai import errors as genai_errors
from google.genai import types
from pydantic import BaseModel, ValidationError

from app.core.config import Settings
from app.core.logging import get_logger

SchemaT = TypeVar("SchemaT", bound=BaseModel)

logger = get_logger("ai_medical.vision")

_MODEL_CACHE_TTL_SECONDS = 300
_MODEL_CACHE: dict[str, tuple[float, tuple[str, ...]]] = {}
_MODEL_CACHE_LOCK = threading.Lock()
_DEAD_MODELS: set[str] = set()


class ProviderNotConfiguredError(RuntimeError):
    """Raised when the Gemini API key is not configured."""


class ProviderExecutionError(RuntimeError):
    """Raised when a vision provider request fails or times out."""

    def __init__(self, message: str = "", *, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


class ProviderRateLimitError(ProviderExecutionError):
    """Raised when all configured provider keys are rate-limited."""

    def __init__(self, message: str = "", *, status_code: int | None = 429) -> None:
        super().__init__(message, status_code=status_code)


_TRANSIENT_STATUS_CODES = frozenset({429, 500, 502, 503, 504})
_NON_RETRYABLE_STATUS_CODES = frozenset({400, 401, 403})


def _extract_status_code(exc: BaseException) -> int | None:
    """Extract an HTTP status code from provider/HTTP exceptions when present."""
    for attr in ("code", "status_code"):
        val = getattr(exc, attr, None)
        if isinstance(val, int):
            return val
    resp = getattr(exc, "response", None)
    resp_code = getattr(resp, "status_code", None)
    if isinstance(resp_code, int):
        return resp_code
    return None


def _is_transient_error(exc: BaseException) -> bool:
    """Return True only for transient HTTP/network/timeout errors."""
    code = _extract_status_code(exc)
    if code is not None:
        if code in _NON_RETRYABLE_STATUS_CODES:
            return False
        return code in _TRANSIENT_STATUS_CODES

    return isinstance(
        exc,
        (
            asyncio.TimeoutError,
            TimeoutError,
            ConnectionError,
            httpx.TimeoutException,
            httpx.ConnectError,
            httpx.NetworkError,
            httpx.RemoteProtocolError,
        ),
    )


async def _retry_async(
    operation: Callable[[], Awaitable[SchemaT]],
    *,
    provider: str,
    model: str,
    max_attempts: int = 3,
    base_delay: float = 1.0,
) -> SchemaT:
    """Retry an async operation with exponential backoff and jitter on transient errors."""
    for attempt in range(1, max_attempts + 1):
        try:
            return await operation()
        except Exception as exc:
            if attempt >= max_attempts or not _is_transient_error(exc):
                raise
            status_code = _extract_status_code(exc)
            error_code = str(status_code) if status_code is not None else type(exc).__name__
            delay = base_delay * (2 ** (attempt - 1)) + random.uniform(0.0, 0.5 * base_delay)
            logger.warning(
                "Vision retry | provider=%s model=%s attempt=%d/%d error_code=%s delay_s=%.2f",
                provider,
                model,
                attempt,
                max_attempts,
                error_code,
                delay,
            )
            await asyncio.sleep(delay)

    raise ProviderExecutionError("Retry loop exhausted unexpectedly.")


class CircuitBreaker:
    """Simple per-provider circuit breaker opening after consecutive failures."""

    def __init__(self, failure_threshold: int = 3, recovery_timeout: float = 60.0) -> None:
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self._lock = threading.Lock()
        self._failure_count: dict[str, int] = {}
        self._open_until: dict[str, float] = {}

    def is_open(self, provider_name: str) -> bool:
        """Return True if the provider circuit is currently open (within cooldown)."""
        now = time.monotonic()
        with self._lock:
            open_until = self._open_until.get(provider_name)
            if open_until is None:
                return False
            if now < open_until:
                return True
            self._open_until.pop(provider_name, None)
            self._failure_count[provider_name] = 0
            return False

    def record_success(self, provider_name: str) -> None:
        """Reset failure tracking after a successful provider call."""
        with self._lock:
            self._failure_count[provider_name] = 0
            self._open_until.pop(provider_name, None)

    def record_failure(self, provider_name: str) -> bool:
        """Increment failure count and return True if the circuit just opened."""
        with self._lock:
            count = self._failure_count.get(provider_name, 0) + 1
            self._failure_count[provider_name] = count
            if count >= self.failure_threshold:
                self._open_until[provider_name] = time.monotonic() + self.recovery_timeout
                return True
            return False

    def reset(self, provider_name: str | None = None) -> None:
        """Reset circuit state for one provider or all providers."""
        with self._lock:
            if provider_name is None:
                self._failure_count.clear()
                self._open_until.clear()
            else:
                self._failure_count.pop(provider_name, None)
                self._open_until.pop(provider_name, None)


_CIRCUIT_BREAKER = CircuitBreaker(failure_threshold=3, recovery_timeout=60.0)


def reset_circuit_breakers() -> None:
    """Reset all provider circuit breakers (intended for tests)."""
    _CIRCUIT_BREAKER.reset()


class BaseVisionProvider(ABC):
    """Interface implemented by the Google Gemini provider and test doubles."""

    provider_name: str
    model_name: str

    @abstractmethod
    def is_configured(self) -> bool:
        """Return whether the provider has required credentials."""

    @abstractmethod
    async def analyze_image(
        self,
        image_bytes: bytes,
        mime_type: str,
        prompt: str,
        schema: type[SchemaT],
    ) -> SchemaT:
        """Pass original visual data to the model and validate its structured response."""

    @abstractmethod
    async def generate_structured_text(
        self,
        prompt: str,
        schema: type[SchemaT],
    ) -> SchemaT:
        """Generate structured text without a visual input."""

    async def transcribe_audio(
        self,
        audio_bytes: bytes,
        mime_type: str,
        prompt: str,
        schema: type[SchemaT],
    ) -> SchemaT:
        """Transcribe audio bytes into `schema`; defaults to multimodal analyze_image."""
        return await self.analyze_image(
            image_bytes=audio_bytes,
            mime_type=mime_type,
            prompt=prompt,
            schema=schema,
        )


class GeminiVisionProvider(BaseVisionProvider):
    """Google GenAI SDK provider. No OCR engine; no cross-vendor fallback."""

    provider_name = "gemini"

    def __init__(self, settings: Settings) -> None:
        self._api_keys = settings.gemini_key_pool
        self._configured_model = settings.vision_model.strip()
        self._configured_candidates = [
            m.strip().removeprefix("models/")
            for m in settings.gemini_candidate_models.split(",")
            if m.strip()
        ]
        self.model_name = (
            self._configured_model
            or "auto (available Gemini Flash model)"
        )
        self.last_used_provider = self.provider_name
        self.last_used_model = self.model_name
        self._timeout = float(settings.vision_timeout_seconds)

    def is_configured(self) -> bool:
        return bool(self._api_keys)

    def candidate_models(
        self,
        client: genai.Client,
        api_key: str,
    ) -> list[str]:
        """Discover generation-capable Gemini Flash models for this API key."""

        cache_key = hashlib.sha256(
            api_key.encode("utf-8")
        ).hexdigest()

        now = time.monotonic()

        with _MODEL_CACHE_LOCK:
            cached = _MODEL_CACHE.get(cache_key)

            if (
                cached
                and now - cached[0] < _MODEL_CACHE_TTL_SECONDS
            ):
                available = list(cached[1])
            else:
                available = []

        if not available:
            discovered: list[str] = []

            for model in client.models.list():
                actions = {
                    action.lower()
                    for action in (model.supported_actions or [])
                }

                name = (model.name or "").removeprefix("models/")

                if name and "generatecontent" in actions:
                    discovered.append(name)

            available = list(dict.fromkeys(discovered))

            with _MODEL_CACHE_LOCK:
                _MODEL_CACHE[cache_key] = (
                    now,
                    tuple(available),
                )

        # If a model is explicitly configured, use only that model.
        if self._configured_model:
            configured = self._configured_model.removeprefix("models/")

            if configured not in available:
                raise ProviderExecutionError(
                    "VISION_MODEL is not currently available for this "
                    "Gemini API key or does not support generateContent. "
                    "Set it to an image-capable model listed by the "
                    "Google Gemini API."
                )

            return [configured]

        # Find all available Gemini Flash models.
        flash_models = [
            name
            for name in available
            if "flash" in name.lower()
        ]

        # Prefer Flash-Lite, then try other Flash models.
        flash_models.sort(
            key=lambda name: (
                0 if "flash-lite" in name.lower() else 1,
                len(name),
                name,
            )
        )

        if not flash_models:
            raise ProviderExecutionError(
                "No currently available Gemini Flash model supports "
                "generateContent for this API key."
            )

        # If GEMINI_CANDIDATE_MODELS is configured, keep only valid existing models in that order.
        if self._configured_candidates:
            available_set = set(available)
            configured_valid = [m for m in self._configured_candidates if m in available_set]
            if configured_valid:
                flash_models = configured_valid

        # Filter out models that recently returned 404 so we don't waste time on them.
        with _MODEL_CACHE_LOCK:
            live_flash = [m for m in flash_models if m not in _DEAD_MODELS]
        if live_flash:
            flash_models = live_flash

        # Return every candidate so the request can try the next model
        # if an earlier model returns 404 or another retryable error.
        return flash_models

    def _build_client(self, api_key: str) -> genai.Client:
        timeout_ms = int(self._timeout * 1000)

        return genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(
                timeout=timeout_ms
            ),
        )

    async def _generate_validated_json(
        self,
        prompt: str,
        schema: type[SchemaT],
        image_part: types.Part | None = None,
    ) -> SchemaT:

        if not self.is_configured():
            raise ProviderNotConfiguredError(
                "GEMINI_API_KEY is not set. Add it to backend/.env "
                "or use a server-side backup key."
            )

        schema_json = json.dumps(
            schema.model_json_schema(),
            separators=(",", ":"),
        )

        full_prompt = (
            f"{prompt}\n\n"
            "Return strictly valid JSON (no markdown fences) "
            "matching this JSON Schema:\n"
            f"{schema_json}"
        )

        contents = (
            [image_part, full_prompt]
            if image_part is not None
            else full_prompt
        )

        last_exc: Exception | None = None

        for key_idx, api_key in enumerate(self._api_keys):
            client = self._build_client(api_key)

            try:
                models = await asyncio.to_thread(
                    self.candidate_models,
                    client,
                    api_key,
                )

            except genai_errors.APIError as exc:
                last_exc = exc
                status_code = getattr(exc, "code", None)

                logger.warning(
                    "Gemini model discovery failed for key#%d (%s)",
                    key_idx + 1,
                    status_code,
                )

                if status_code in (401, 403, 429):
                    continue

                raise ProviderExecutionError(
                    f"Gemini model discovery failed (HTTP {status_code})."
                ) from exc

            except ProviderExecutionError:
                raise

            except Exception as exc:
                raise ProviderExecutionError(
                    f"Gemini model discovery failed: {type(exc).__name__}"
                ) from exc

            # Try up to 3 discovered models in priority order so fallback stays responsive.
            models = models[:3]
            for model_idx, model_id in enumerate(models):

                def sync_call(
                    active_model: str = model_id,
                    active_client: genai.Client = client,
                ) -> str:

                    response = active_client.models.generate_content(
                        model=active_model,
                        contents=contents,
                        config=types.GenerateContentConfig(
                            temperature=0.1,
                            response_mime_type="application/json",
                        ),
                    )

                    if not response.text:
                        raise ProviderExecutionError(
                            "Gemini returned an empty response."
                        )

                    return response.text

                async def attempt_model(
                    active_model: str = model_id,
                ) -> SchemaT:
                    raw_json = await asyncio.wait_for(
                        asyncio.to_thread(sync_call),
                        timeout=self._timeout,
                    )
                    return schema.model_validate_json(_strip_json_fences(raw_json))

                try:
                    parsed = await _retry_async(
                        attempt_model,
                        provider=self.provider_name,
                        model=model_id,
                        max_attempts=3,
                        base_delay=1.0,
                    )

                    self.last_used_provider = self.provider_name
                    self.last_used_model = model_id

                    return parsed

                except genai_errors.APIError as exc:
                    last_exc = exc
                    status_code = getattr(exc, "code", None)

                    logger.warning(
                        "Gemini key#%d failed | provider=%s model=%s error_code=%s",
                        key_idx + 1,
                        self.provider_name,
                        model_id,
                        status_code,
                    )

                    # Never retry or switch models on auth errors; try next API key.
                    if status_code in (401, 403):
                        break

                    # Never retry or switch models on 400 bad request.
                    if status_code == 400:
                        raise ProviderExecutionError(
                            f"Gemini request failed (HTTP {status_code}).",
                            status_code=status_code,
                        ) from exc

                    # Move to the next candidate model for transient errors or 404.
                    if status_code in _TRANSIENT_STATUS_CODES or status_code == 404:
                        if status_code == 404:
                            with _MODEL_CACHE_LOCK:
                                _DEAD_MODELS.add(model_id)
                        if model_idx + 1 < len(models):
                            logger.warning(
                                "Vision model_switch | provider=%s model=%s next_model=%s attempt=3 error_code=%s",
                                self.provider_name,
                                model_id,
                                models[model_idx + 1],
                                status_code,
                            )
                        continue

                    raise ProviderExecutionError(
                        f"Gemini request failed (HTTP {status_code}).",
                        status_code=status_code,
                    ) from exc

                except (
                    asyncio.TimeoutError,
                    TimeoutError,
                    ConnectionError,
                    httpx.HTTPError,
                    ValidationError,
                ) as exc:
                    last_exc = exc
                    error_code = type(exc).__name__

                    if model_idx + 1 < len(models):
                        logger.warning(
                            "Vision model_switch | provider=%s model=%s next_model=%s attempt=3 error_code=%s",
                            self.provider_name,
                            model_id,
                            models[model_idx + 1],
                            error_code,
                        )
                    else:
                        logger.warning(
                            "Gemini model failed | provider=%s model=%s error_code=%s",
                            self.provider_name,
                            model_id,
                            error_code,
                        )

                except ProviderExecutionError:
                    raise

                except Exception as exc:
                    last_exc = exc

                    logger.warning(
                        "Gemini request failed | provider=%s model=%s error_code=%s",
                        self.provider_name,
                        model_id,
                        type(exc).__name__,
                    )

                    raise ProviderExecutionError(
                        f"Gemini Vision request failed: {type(exc).__name__}"
                    ) from exc

        status_code = _extract_status_code(last_exc) if last_exc is not None else None

        if status_code in (401, 403):
            raise ProviderExecutionError(
                "Gemini API key was rejected (HTTP 401/403). "
                "Check server credentials.",
                status_code=status_code,
            ) from last_exc

        if status_code == 429:
            raise ProviderRateLimitError(
                "Gemini's free-tier request quota is currently limited. "
                "Please wait a minute and try again.",
                status_code=429,
            ) from last_exc

        raise ProviderExecutionError(
            "The selected Gemini model or all configured API keys were unavailable.",
            status_code=status_code,
        ) from last_exc

    async def analyze_image(
        self,
        image_bytes: bytes,
        mime_type: str,
        prompt: str,
        schema: type[SchemaT],
    ) -> SchemaT:

        image_part = types.Part.from_bytes(
            data=image_bytes,
            mime_type=mime_type,
        )

        return await self._generate_validated_json(
            prompt,
            schema,
            image_part,
        )

    async def generate_structured_text(
        self,
        prompt: str,
        schema: type[SchemaT],
    ) -> SchemaT:

        return await self._generate_validated_json(
            prompt,
            schema,
        )


def _strip_json_fences(raw_text: str) -> str:
    """Remove optional markdown code fences surrounding JSON responses."""
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    return cleaned.strip()


def _normalize_provider_name(name: str | None) -> str:
    """Normalize provider identifiers and GPT-4o aliases."""
    low = (name or "").strip().lower()
    if low in ("gpt-4o", "gpt4o", "gpt_4o", "openai-gpt-4o"):
        return "openai"
    return low


class OpenAIVisionProvider(BaseVisionProvider):
    """OpenAI GPT-4o multimodal provider using structured JSON output."""

    provider_name = "openai"

    def __init__(self, settings: Settings) -> None:
        self._api_key = settings.openai_api_key.strip()
        self._base_url = (settings.openai_base_url or "https://api.openai.com/v1").rstrip("/")
        self.model_name = (settings.openai_model or "gpt-4o").strip()
        self.last_used_provider = self.provider_name
        self.last_used_model = self.model_name
        self._timeout = float(settings.vision_timeout_seconds)

    def is_configured(self) -> bool:
        return bool(self._api_key)

    async def _chat_json(
        self,
        messages: list[dict],
        schema: type[SchemaT],
    ) -> SchemaT:
        if not self.is_configured():
            raise ProviderNotConfiguredError(
                "OPENAI_API_KEY is not set. Add it to backend/.env to use GPT-4o."
            )

        payload = {
            "model": self.model_name,
            "temperature": 0.1,
            "response_format": {"type": "json_object"},
            "messages": messages,
        }
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }

        async def _send_request() -> httpx.Response:
            try:
                async with httpx.AsyncClient(timeout=self._timeout) as client:
                    response = await client.post(
                        f"{self._base_url}/chat/completions",
                        headers=headers,
                        json=payload,
                    )
            except httpx.TimeoutException as exc:
                raise ProviderExecutionError(
                    "OpenAI GPT-4o request timed out."
                ) from exc
            except httpx.HTTPError as exc:
                raise ProviderExecutionError(
                    f"OpenAI GPT-4o network error: {type(exc).__name__}"
                ) from exc

            if response.status_code in (401, 403):
                raise ProviderExecutionError(
                    f"OpenAI API key was rejected (HTTP {response.status_code}). Check server credentials.",
                    status_code=response.status_code,
                )
            if response.status_code == 429:
                raise ProviderRateLimitError(
                    "OpenAI rate limit or quota exceeded. Please wait a minute and try again.",
                    status_code=429,
                )
            if response.status_code >= 400:
                raise ProviderExecutionError(
                    f"OpenAI GPT-4o request failed (HTTP {response.status_code}).",
                    status_code=response.status_code,
                )
            return response

        response = await _retry_async(
            _send_request,
            provider=self.provider_name,
            model=self.model_name,
            max_attempts=3,
            base_delay=1.0,
        )

        try:
            body = response.json()
            raw_content = body["choices"][0]["message"]["content"]
            if not raw_content:
                raise ProviderExecutionError("OpenAI GPT-4o returned an empty response.")
            parsed = schema.model_validate_json(_strip_json_fences(raw_content))
            self.last_used_provider = self.provider_name
            self.last_used_model = body.get("model") or self.model_name
            return parsed
        except ProviderExecutionError:
            raise
        except (KeyError, IndexError, TypeError, ValidationError, ValueError) as exc:
            raise ProviderExecutionError(
                f"OpenAI GPT-4o returned invalid structured JSON: {type(exc).__name__}"
            ) from exc

    async def analyze_image(
        self,
        image_bytes: bytes,
        mime_type: str,
        prompt: str,
        schema: type[SchemaT],
    ) -> SchemaT:
        schema_json = json.dumps(
            schema.model_json_schema(),
            separators=(",", ":"),
        )
        full_prompt = (
            f"{prompt}\n\n"
            "Return strictly valid JSON (no markdown fences) "
            "matching this JSON Schema:\n"
            f"{schema_json}"
        )
        b64_image = base64.b64encode(image_bytes).decode("ascii")
        data_url = f"data:{mime_type or 'image/png'};base64,{b64_image}"
        messages = [
            {
                "role": "system",
                "content": "You are a precise medical document vision extraction assistant. Output valid JSON only.",
            },
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": full_prompt},
                    {
                        "type": "image_url",
                        "image_url": {"url": data_url, "detail": "high"},
                    },
                ],
            },
        ]
        return await self._chat_json(messages, schema)

    async def generate_structured_text(
        self,
        prompt: str,
        schema: type[SchemaT],
    ) -> SchemaT:
        schema_json = json.dumps(
            schema.model_json_schema(),
            separators=(",", ":"),
        )
        full_prompt = (
            f"{prompt}\n\n"
            "Return strictly valid JSON (no markdown fences) "
            "matching this JSON Schema:\n"
            f"{schema_json}"
        )
        messages = [
            {
                "role": "system",
                "content": "You are a precise medical document assistant. Output valid JSON only.",
            },
            {"role": "user", "content": full_prompt},
        ]
        return await self._chat_json(messages, schema)

    async def transcribe_audio(
        self,
        audio_bytes: bytes,
        mime_type: str,
        prompt: str,  # noqa: ARG002 - OpenAI Whisper endpoint transcribes spoken audio directly
        schema: type[SchemaT],
    ) -> SchemaT:
        if not self.is_configured():
            raise ProviderNotConfiguredError(
                "OPENAI_API_KEY is not set. Add it to backend/.env to use GPT-4o audio transcription."
            )

        ext = "webm"
        if "wav" in (mime_type or "").lower():
            ext = "wav"
        elif "mp3" in (mime_type or "").lower() or "mpeg" in (mime_type or "").lower():
            ext = "mp3"
        elif "mp4" in (mime_type or "").lower() or "m4a" in (mime_type or "").lower():
            ext = "m4a"

        try:
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                response = await client.post(
                    f"{self._base_url}/audio/transcriptions",
                    headers={"Authorization": f"Bearer {self._api_key}"},
                    data={"model": "whisper-1"},
                    files={"file": (f"voice.{ext}", audio_bytes, mime_type or "audio/webm")},
                )
        except httpx.HTTPError as exc:
            raise ProviderExecutionError(
                f"OpenAI audio transcription failed: {type(exc).__name__}"
            ) from exc

        if response.status_code == 429:
            raise ProviderRateLimitError(
                "OpenAI rate limit reached during audio transcription."
            )
        if response.status_code >= 400:
            raise ProviderExecutionError(
                f"OpenAI audio transcription failed (HTTP {response.status_code})."
            )

        transcript_text = (response.json().get("text") or "").strip()
        payload_out: dict[str, str] = {
            "transcript": transcript_text,
            "confidence_note": "Transcribed via OpenAI Whisper",
        }
        if "language" in schema.model_fields:
            payload_out["language"] = (response.json().get("language") or "en").strip()
        return schema.model_validate(payload_out)


class FallbackVisionProvider(BaseVisionProvider):
    """Wrapper that falls back to a secondary provider and enforces circuit breaking."""

    def __init__(
        self,
        primary: BaseVisionProvider,
        fallback: BaseVisionProvider | None = None,
        circuit_breaker: CircuitBreaker | None = None,
        allow_fallback: bool = True,
    ) -> None:
        self.primary = primary
        self.fallback = fallback
        # Provider pinning: fallback to the other vendor is only used when
        # a caller explicitly constructs this wrapper with allow_fallback.
        # No API route does, so requests stay on the configured provider.
        self.allow_fallback = allow_fallback
        self._circuit_breaker = circuit_breaker or _CIRCUIT_BREAKER
        self.provider_name = primary.provider_name
        self.model_name = primary.model_name
        self.last_used_provider = primary.provider_name
        self.last_used_model = primary.model_name

    def is_configured(self) -> bool:
        if self.primary.is_configured():
            return True
        return bool(
            self.allow_fallback
            and self.fallback is not None
            and self.fallback.is_configured()
        )

    async def _execute_with_fallback(
        self,
        method_name: str,
        *args: object,
        **kwargs: object,
    ) -> SchemaT:
        providers: list[BaseVisionProvider] = [self.primary]
        if (
            self.allow_fallback
            and self.fallback is not None
            and self.fallback.is_configured()
        ):
            providers.append(self.fallback)

        last_exc: Exception | None = None

        for idx, provider in enumerate(providers):
            if self._circuit_breaker.is_open(provider.provider_name):
                next_provider = providers[idx + 1].provider_name if idx + 1 < len(providers) else "none"
                logger.warning(
                    "Vision circuit_skip | provider=%s model=%s attempt=0 error_code=CIRCUIT_OPEN fallback_provider=%s",
                    provider.provider_name,
                    provider.model_name,
                    next_provider,
                )
                continue

            try:
                method = getattr(provider, method_name)
                result = await method(*args, **kwargs)
                self._circuit_breaker.record_success(provider.provider_name)
                self.last_used_provider = getattr(
                    provider, "last_used_provider", provider.provider_name
                )
                self.last_used_model = getattr(
                    provider, "last_used_model", provider.model_name
                )
                return result
            except (ProviderExecutionError, ProviderNotConfiguredError) as exc:
                last_exc = exc
                status_code = _extract_status_code(exc)
                error_code = str(status_code) if status_code is not None else type(exc).__name__

                if not isinstance(exc, ProviderNotConfiguredError):
                    opened = self._circuit_breaker.record_failure(provider.provider_name)
                    if opened:
                        logger.warning(
                            "Vision circuit_open | provider=%s model=%s cooldown_seconds=%.0f error_code=%s",
                            provider.provider_name,
                            getattr(provider, "last_used_model", provider.model_name),
                            self._circuit_breaker.recovery_timeout,
                            error_code,
                        )

                if idx + 1 < len(providers):
                    next_p = providers[idx + 1]
                    logger.warning(
                        "Vision fallback | provider=%s model=%s fallback_provider=%s fallback_model=%s attempt=%d error_code=%s",
                        provider.provider_name,
                        getattr(provider, "last_used_model", provider.model_name),
                        next_p.provider_name,
                        next_p.model_name,
                        idx + 1,
                        error_code,
                    )
                    continue
                raise

        if last_exc is not None:
            raise last_exc
        raise ProviderExecutionError(
            "All configured vision providers are temporarily unavailable (circuit breaker open)."
        )

    async def analyze_image(
        self,
        image_bytes: bytes,
        mime_type: str,
        prompt: str,
        schema: type[SchemaT],
    ) -> SchemaT:
        return await self._execute_with_fallback(
            "analyze_image",
            image_bytes,
            mime_type,
            prompt,
            schema,
        )

    async def generate_structured_text(
        self,
        prompt: str,
        schema: type[SchemaT],
    ) -> SchemaT:
        return await self._execute_with_fallback(
            "generate_structured_text",
            prompt,
            schema,
        )

    async def transcribe_audio(
        self,
        audio_bytes: bytes,
        mime_type: str,
        prompt: str,
        schema: type[SchemaT],
    ) -> SchemaT:
        return await self._execute_with_fallback(
            "transcribe_audio",
            audio_bytes,
            mime_type,
            prompt,
            schema,
        )


def get_vision_provider(
    settings: Settings,
    override: str | None = None,
    allow_fallback: bool = False,
) -> BaseVisionProvider:
    """Return the selected Vision AI provider, pinned by default.

    The other vendor is only wired as a fallback when a caller explicitly
    passes ``allow_fallback=True``; no API route does. Without it, a
    provider failure surfaces honestly instead of silently sending the
    document to the other vendor.
    """

    selected = _normalize_provider_name(
        override or settings.vision_provider or "gemini"
    )

    if selected == "gemini":
        primary: BaseVisionProvider = GeminiVisionProvider(settings)
        secondary: BaseVisionProvider = OpenAIVisionProvider(settings)
    elif selected == "openai":
        primary = OpenAIVisionProvider(settings)
        secondary = GeminiVisionProvider(settings)
    else:
        raise ValueError(
            "Unsupported document AI provider. Supported providers: gemini, openai (GPT-4o)."
        )

    if allow_fallback and secondary.is_configured():
        return FallbackVisionProvider(
            primary=primary, fallback=secondary, allow_fallback=True
        )
    return primary


def probe_gemini_models_on_startup(settings: Settings) -> list[str]:
    """Query Gemini list-models at startup and log which candidate models exist."""
    if not settings.gemini_key_pool:
        return []
    provider = GeminiVisionProvider(settings)
    api_key = settings.gemini_key_pool[0]
    try:
        client = provider._build_client(api_key)
        valid = provider.candidate_models(client, api_key)
        logger.info("Startup Gemini model probe | valid_candidates=%s", valid)
        return valid
    except Exception as exc:
        logger.warning("Startup Gemini model probe skipped: %s", type(exc).__name__)
        return []
