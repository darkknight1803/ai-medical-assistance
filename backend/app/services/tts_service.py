"""Provider interface and private-service adapter for drawing narration TTS."""

from abc import ABC, abstractmethod

import httpx

SUPPORTED_DRAWING_TTS_LANGUAGES = frozenset({"en", "hi", "bn", "or"})


class TTSUnavailableError(RuntimeError):
    """Raised when the self-hosted speech model is not configured or available."""


class TTSTimeoutError(TTSUnavailableError):
    """Raised when the speech model exceeds its configured request timeout."""


class TTSRateLimitError(RuntimeError):
    """Raised when the speech model asks the caller to retry later."""


class TTSProvider(ABC):
    """Interface implemented by server-side medical drawing speech providers."""

    @abstractmethod
    async def synthesize(self, text: str, language: str) -> bytes:
        """Return browser-compatible WAV bytes for a supported language."""


class IndicTTSProvider(TTSProvider):
    """Call a private AI4Bharat Indic Parler-TTS worker without exposing credentials."""

    def __init__(
        self,
        service_url: str,
        service_token: str,
        timeout_seconds: int = 180,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._service_url = service_url.rstrip("/")
        self._service_token = service_token
        self._timeout_seconds = timeout_seconds
        self._transport = transport

    @property
    def is_configured(self) -> bool:
        return bool(self._service_url and self._service_token)

    async def synthesize(self, text: str, language: str) -> bytes:
        if language not in SUPPORTED_DRAWING_TTS_LANGUAGES:
            raise ValueError("Drawing speech supports English, Hindi, Bengali, and Odia.")
        if not self.is_configured:
            raise TTSUnavailableError(
                "The self-hosted multilingual speech service is not configured."
            )

        try:
            async with httpx.AsyncClient(
                timeout=self._timeout_seconds,
                transport=self._transport,
            ) as client:
                response = await client.post(
                    f"{self._service_url}/synthesize",
                    json={"text": text, "language": language},
                    headers={"Authorization": f"Bearer {self._service_token}"},
                )
        except httpx.TimeoutException as exc:
            raise TTSTimeoutError(
                "The multilingual speech service took too long to respond."
            ) from exc
        except httpx.RequestError as exc:
            raise TTSUnavailableError(
                "The self-hosted multilingual speech service could not be reached."
            ) from exc

        if response.status_code == 429:
            raise TTSRateLimitError("The speech service is temporarily busy.")
        if response.status_code in (401, 403):
            raise TTSUnavailableError(
                "The self-hosted multilingual speech service rejected its server credentials."
            )
        if response.status_code in (502, 503, 504):
            raise TTSUnavailableError(
                "The self-hosted multilingual speech service is temporarily unavailable."
            )
        if response.status_code >= 400:
            raise TTSUnavailableError(
                f"The multilingual speech service returned HTTP {response.status_code}."
            )

        content_type = response.headers.get("content-type", "").split(";", 1)[0].lower()
        audio = response.content
        if content_type not in {"audio/wav", "audio/x-wav"} or not (
            audio.startswith(b"RIFF") and audio[8:12] == b"WAVE"
        ):
            raise TTSUnavailableError(
                "The multilingual speech service returned an invalid audio response."
            )
        return audio


def get_indic_tts_provider(
    service_url: str,
    service_token: str,
    timeout_seconds: int = 180,
) -> IndicTTSProvider:
    """Construct the configured self-hosted Indic speech provider."""
    return IndicTTSProvider(
        service_url=service_url,
        service_token=service_token,
        timeout_seconds=timeout_seconds,
    )
