"""Optional, self-hosted AI4Bharat Indic Parler-TTS worker application."""

import asyncio
import io
import logging
import os
import re
import secrets
import threading

from fastapi import FastAPI, Header, HTTPException, status
from fastapi.responses import Response
from pydantic import BaseModel, Field

from app.schemas.voice import DrawingTTSLanguage

logger = logging.getLogger("ai_medical.indic_tts")

MAX_TEXT_CHARS = 12000
MAX_CHUNK_CHARS = 450
MODEL_ID = os.getenv("INDIC_TTS_MODEL_ID", "ai4bharat/indic-parler-tts")
WORKER_TOKEN = os.getenv("INDIC_TTS_SERVICE_TOKEN", "")
HF_TOKEN = os.getenv("HF_TOKEN", "")
DEVICE_SETTING = os.getenv("INDIC_TTS_DEVICE", "auto").lower()

_inference_lock = threading.Lock()
_model_load_lock = threading.Lock()
_model = None
_text_tokenizer = None
_description_tokenizer = None
_torch = None
_sample_rate = None
_device = None

app = FastAPI(title="Private Indic Medical Drawing TTS", docs_url=None, redoc_url=None)


class SynthesisRequest(BaseModel):
    text: str = Field(min_length=1, max_length=MAX_TEXT_CHARS)
    language: DrawingTTSLanguage


def split_text_into_chunks(text: str, max_chars: int = MAX_CHUNK_CHARS) -> list[str]:
    """Split long narration at sentence/word boundaries for stable model inference."""
    normalized = " ".join(text.split()).strip()
    if not normalized:
        return []

    sentences = re.split(r"(?<=[.!?।॥])\s+", normalized)
    chunks: list[str] = []
    current = ""
    for sentence in sentences:
        words = sentence.split()
        for word in words:
            if len(word) > max_chars:
                if current:
                    chunks.append(current)
                    current = ""
                chunks.extend(
                    word[index : index + max_chars]
                    for index in range(0, len(word), max_chars)
                )
                continue
            candidate = f"{current} {word}".strip()
            if current and len(candidate) > max_chars:
                chunks.append(current)
                current = word
            else:
                current = candidate
        if current and sentence.endswith((".", "!", "?", "।", "॥")):
            chunks.append(current)
            current = ""
    if current:
        chunks.append(current)
    return chunks


def _load_model() -> None:
    """Load the selected model once; HF_TOKEN must have accepted the model terms."""
    global _model, _text_tokenizer, _description_tokenizer, _torch, _sample_rate, _device
    if _model is not None:
        return
    with _model_load_lock:
        if _model is not None:
            return
        if not HF_TOKEN:
            raise RuntimeError("The model repository requires an accepted Hugging Face account token.")

        import torch
        import soundfile as sf  # noqa: F401 - validate the audio encoder before marking ready
        from parler_tts import ParlerTTSForConditionalGeneration
        from transformers import AutoTokenizer

        if DEVICE_SETTING == "auto":
            device = "cuda:0" if torch.cuda.is_available() else "cpu"
        elif DEVICE_SETTING.startswith("cuda") and not torch.cuda.is_available():
            raise RuntimeError("CUDA was requested but no compatible GPU is available.")
        else:
            device = DEVICE_SETTING

        model = ParlerTTSForConditionalGeneration.from_pretrained(
            MODEL_ID,
            token=HF_TOKEN,
        ).to(device)
        text_tokenizer = AutoTokenizer.from_pretrained(MODEL_ID, token=HF_TOKEN)
        description_tokenizer = AutoTokenizer.from_pretrained(
            model.config.text_encoder._name_or_path,
            token=HF_TOKEN,
        )
        model.eval()

        _model = model
        _text_tokenizer = text_tokenizer
        _description_tokenizer = description_tokenizer
        _torch = torch
        _sample_rate = int(model.config.sampling_rate)
        _device = device


def _generate_wav(text: str, language: str) -> bytes:
    import numpy as np
    import soundfile as sf

    _load_model()
    language_name = {"en": "English", "hi": "Hindi", "bn": "Bengali", "or": "Odia"}[
        language
    ]
    description = (
        f"A calm, clear Indian {language_name}-speaking narrator speaks slowly and "
        "naturally, with careful pronunciation and a close, clean recording."
    )
    audio_chunks = []

    with _inference_lock, _torch.inference_mode():
        description_tokens = _description_tokenizer(
            description,
            return_tensors="pt",
        ).to(_device)
        for chunk in split_text_into_chunks(text):
            prompt_tokens = _text_tokenizer(chunk, return_tensors="pt").to(_device)
            generated = _model.generate(
                input_ids=description_tokens.input_ids,
                attention_mask=description_tokens.attention_mask,
                prompt_input_ids=prompt_tokens.input_ids,
                prompt_attention_mask=prompt_tokens.attention_mask,
            )
            samples = generated.detach().cpu().numpy().squeeze()
            if samples.ndim != 1 or samples.size == 0:
                raise RuntimeError("The TTS model generated an invalid audio chunk.")
            audio_chunks.append(samples.astype(np.float32, copy=False))

    if not audio_chunks:
        raise ValueError("Text to synthesize cannot be empty.")

    silence = np.zeros(int(_sample_rate * 0.12), dtype=np.float32)
    combined = np.concatenate(
        [
            part
            for index, chunk in enumerate(audio_chunks)
            for part in ((silence, chunk) if index else (chunk,))
        ]
    )
    output = io.BytesIO()
    sf.write(output, combined, _sample_rate, format="WAV", subtype="PCM_16")
    return output.getvalue()


@app.get("/health")
async def health() -> dict[str, str]:
    return {
        "status": "ready" if _model is not None else "model_not_loaded",
        "model": MODEL_ID,
        "device": _device or DEVICE_SETTING,
    }


@app.post("/synthesize")
async def synthesize(
    body: SynthesisRequest,
    authorization: str | None = Header(default=None),
) -> Response:
    if not WORKER_TOKEN or not authorization or not secrets.compare_digest(
        authorization, f"Bearer {WORKER_TOKEN}"
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid internal service credentials.",
        )
    if not body.text.strip():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Text to synthesize cannot be empty.",
        )

    try:
        wav_bytes = await asyncio.to_thread(_generate_wav, body.text, body.language)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Text to synthesize cannot be empty.",
        ) from exc
    except Exception as exc:
        logger.error("Indic TTS generation failed (%s).", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="The self-hosted Indic speech model is not ready.",
        ) from exc

    return Response(
        content=wav_bytes,
        media_type="audio/wav",
        headers={"Cache-Control": "no-store"},
    )
