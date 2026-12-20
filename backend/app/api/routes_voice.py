"""AI Medical Voice Assistant audio transcription & neural speech synthesis endpoints."""

from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, Request, UploadFile, status
from fastapi.responses import Response
from pydantic import BaseModel, Field

from app.api.routes_analyze import _select_provider, resolve_vision_provider
from app.core.config import Settings, get_settings
from app.services.upload_validator import read_upload_capped
from app.core.security import AuthenticatedUser, get_current_user, limiter
from app.schemas.voice import DrawingSpeechSynthesisRequest, VoiceTranscribeResponse
from app.services.vision_adapter import (
    BaseVisionProvider,
    ProviderExecutionError,
    ProviderNotConfiguredError,
)
from app.services.voice_service import synthesize_speech_mp3, transcribe_voice_audio
from app.services.tts_service import (
    IndicTTSProvider,
    TTSRateLimitError,
    TTSTimeoutError,
    TTSUnavailableError,
    get_indic_tts_provider,
)

router = APIRouter(prefix="/api/voice", tags=["Voice Assistant"])


def resolve_drawing_tts_provider(
    settings: Settings = Depends(get_settings),
) -> IndicTTSProvider:
    """Resolve the private multilingual voice service through a testable dependency."""
    return get_indic_tts_provider(
        service_url=settings.indic_tts_service_url,
        service_token=settings.indic_tts_service_token,
        timeout_seconds=settings.indic_tts_timeout_seconds,
    )


class VoiceSynthesizeRequest(BaseModel):
    """Request payload for natural neural speech synthesis."""

    text: str = Field(min_length=1, max_length=2500)
    language: str = Field(default="en", min_length=2, max_length=40)


@router.post("/synthesize")
@limiter.limit("20/minute")
async def synthesize_voice_audio(
    request: Request,  # noqa: ARG001 - required by SlowAPI limiter
    body: VoiceSynthesizeRequest,
    _user: AuthenticatedUser = Depends(get_current_user),
) -> Response:
    """Return natural neural speech MP3 audio in the selected language."""
    try:
        mp3_bytes = await synthesize_speech_mp3(body.text, body.language)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Neural voice synthesis unavailable ({type(exc).__name__}).",
        ) from exc

    return Response(
        content=mp3_bytes,
        media_type="audio/mpeg",
        headers={"Cache-Control": "no-store"},
    )


@router.post("/drawing-synthesize")
@limiter.limit("12/minute")
async def synthesize_drawing_voice_audio(
    request: Request,  # noqa: ARG001 - required by SlowAPI limiter
    body: DrawingSpeechSynthesisRequest,
    _user: AuthenticatedUser = Depends(get_current_user),
    provider: IndicTTSProvider = Depends(resolve_drawing_tts_provider),
) -> Response:
    """Generate requested-language drawing narration using the private Indic TTS worker."""
    try:
        wav_bytes = await provider.synthesize(body.text, body.language)
    except TTSRateLimitError as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail={"error": "tts_rate_limited", "message": str(exc)},
            headers={"Retry-After": "30"},
        ) from exc
    except TTSTimeoutError as exc:
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail={"error": "tts_timeout", "message": str(exc)},
        ) from exc
    except TTSUnavailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"error": "tts_unavailable", "message": str(exc)},
        ) from exc

    return Response(
        content=wav_bytes,
        media_type="audio/wav",
        headers={"Cache-Control": "no-store"},
    )


@router.post("/transcribe", response_model=VoiceTranscribeResponse)
@limiter.limit("20/minute")
async def transcribe_voice_question(
    request: Request,  # noqa: ARG001 - required by SlowAPI limiter
    audio: UploadFile = File(...),
    language: str = Form("en"),
    vision_provider: str | None = Form(None),
    _user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
    provider: BaseVisionProvider = Depends(resolve_vision_provider),
) -> VoiceTranscribeResponse:
    """Transcribe recorded user audio into text for interactive voice Q&A."""
    raw_bytes = await read_upload_capped(audio, 10 * 1024 * 1024)
    if not raw_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Audio recording is empty.",
        )

    active_provider = _select_provider(provider, settings, vision_provider)
    try:
        return await transcribe_voice_audio(
            audio_bytes=raw_bytes,
            mime_type=audio.content_type or "audio/webm",
            language=language,
            provider=active_provider,
        )
    except ProviderNotConfiguredError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except ProviderExecutionError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc
