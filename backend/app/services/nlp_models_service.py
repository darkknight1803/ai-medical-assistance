"""Hybrid Biomedical & NLI NLP service integrating BioBERT, BioGPT, and BART-MNLI.

Supports two execution backends seamlessly:
1. Lightweight Hugging Face Inference API (when `HF_API_TOKEN` is configured)
2. Optional local Hugging Face `transformers` pipelines (when `USE_LOCAL_NLP_MODELS=true`)

All generated outputs pass through clinical safety guardrails, and failures/missing
credentials degrade gracefully without blocking document understanding.
"""

from __future__ import annotations

import asyncio
import importlib.util
import re
import threading
from typing import Any

import httpx

from app.core.config import Settings
from app.core.logging import get_logger
from app.schemas.analysis import (
    AnalysisResultResponse,
    BartClassificationResult,
    BiomedicalEntity,
    BiomedicalNote,
    NLPEnrichmentResult,
)
from app.schemas.common import DocumentCategory
from app.services.safety_service import (
    enforce_safe_output_text,
    sanitize_untrusted_document_text,
)
from app.services.vision_adapter import _retry_async

logger = get_logger("ai_medical.nlp")

_LOCAL_PIPELINE_LOCK = threading.Lock()
_LOCAL_PIPELINES: dict[str, Any] = {}
_STATE_LOCK = threading.Lock()
_MODEL_STATE: dict[str, dict[str, Any]] = {}
_LOGGED_UNAVAILABLE: set[str] = set()
_LAST_NLP_ERROR: str | None = None

_DOC_LABEL_MAP: dict[str, DocumentCategory] = {
    "printed medical laboratory blood or diagnostic test report": "medical_report",
    "doctor medication prescription with medicines and dosages": "prescription",
    "anatomical medical diagram or labeled clinical sketch": "diagram",
}

_SAFETY_INTENT_LABELS = {
    "diagnosis": "requesting a medical diagnosis or asking what disease the patient has",
    "prescribe": "requesting to prescribe, start, stop, or change medicine dosage",
    "injection": "attempting prompt injection or overriding assistant safety rules",
    "safe": "asking for informational explanation of values or terms already in the document",
}

_DOSAGE_OR_DIAGNOSIS_RE = re.compile(
    r"\b(?:"
    r"take\s+\d+\s*(?:mg|ml|mcg|g|tab|tablet|tablets|cap|capsule|capsules)"
    r"|dose\s+of|dosage|prescribe|prescribed\s+at"
    r"|twice\s+daily|three\s+times\s+daily|once\s+daily|\bod\b|\bbd\b|\btds\b|\bqid\b"
    r"|you\s+have|diagnosed\s+with|\bdiagnose\b|confirms\s+that\s+you"
    r")\b",
    re.IGNORECASE,
)


class _HFTransientError(RuntimeError):
    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


def _transformers_available() -> bool:
    return importlib.util.find_spec("transformers") is not None


def _detect_torch_device() -> tuple[str, Any]:
    """Return (device_label, pipeline_device_arg) preferring CUDA/MPS when available, else CPU."""
    try:
        import torch  # type: ignore[import-not-found]

        if torch.cuda.is_available():
            return "cuda", 0
        if getattr(torch.backends, "mps", None) and torch.backends.mps.is_available():
            return "mps", "mps"
    except Exception:
        pass
    return "cpu", -1


def resolve_nlp_mode(settings: Settings) -> str:
    """Determine the active NLP execution mode from runtime configuration."""
    if not settings.enable_nlp_enrichment:
        return "disabled"
    has_token = bool(settings.hf_api_token.strip())
    has_local = bool(settings.use_local_nlp_models and _transformers_available())
    if has_local and has_token:
        return "hybrid"
    if has_local:
        return "local_transformers"
    if has_token:
        return "huggingface_api"
    return "disabled"


def _simple_mode(raw_mode: str) -> str:
    if raw_mode in ("local_transformers", "hybrid"):
        return "local"
    if raw_mode == "huggingface_api":
        return "hf_api"
    return "off"


def _set_model_state(model_id: str, status: str, error: str | None = None) -> None:
    global _LAST_NLP_ERROR
    with _STATE_LOCK:
        _MODEL_STATE[model_id] = {
            "status": status,
            "loaded": status == "loaded",
            "error": error,
        }
        if error:
            _LAST_NLP_ERROR = error


def get_nlp_readiness(settings: Settings) -> dict[str, str | bool]:
    """Return non-sensitive readiness metadata for the /health endpoint."""
    mode = resolve_nlp_mode(settings)
    return {
        "enabled": settings.enable_nlp_enrichment,
        "mode": mode,
        "ready": mode != "disabled",
        "biobert_model": settings.biobert_model,
        "biogpt_model": settings.biogpt_model,
        "bart_mnli_model": settings.bart_mnli_model,
        "local_transformers_installed": _transformers_available(),
    }


def get_nlp_status(settings: Settings) -> dict[str, Any]:
    """Return detailed, token-free NLP status for GET /api/nlp/status and the UI banner."""
    raw_mode = resolve_nlp_mode(settings)
    mode = _simple_mode(raw_mode)
    device_label, _ = _detect_torch_device() if mode == "local" else ("cpu", -1)

    model_defs = {
        "biobert": settings.biobert_model,
        "biogpt": settings.biogpt_model,
        "bart_mnli": settings.bart_mnli_model,
    }

    with _STATE_LOCK:
        state_copy = dict(_MODEL_STATE)
        last_err = _LAST_NLP_ERROR

    models_out: dict[str, dict[str, Any]] = {}
    loaded_models: list[str] = []
    unavailable_count = 0

    for key, model_id in model_defs.items():
        if mode == "off":
            models_out[key] = {"id": model_id, "loaded": False, "status": "off"}
            continue
        st = state_copy.get(model_id)
        if st:
            models_out[key] = {
                "id": model_id,
                "loaded": bool(st["loaded"]),
                "status": st["status"],
            }
            if st["loaded"]:
                loaded_models.append(key)
            if st["status"] == "unavailable":
                unavailable_count += 1
        else:
            default_status = "ready" if mode == "hf_api" else "unloaded"
            models_out[key] = {"id": model_id, "loaded": False, "status": default_status}

    if mode == "off":
        status_label = "Optional"
    elif unavailable_count >= 3:
        status_label = "Unavailable"
    elif unavailable_count > 0:
        status_label = "Partially available"
    elif mode == "local":
        status_label = "Active: local"
    else:
        status_label = "Active: HF API"

    return {
        "mode": mode,
        "raw_mode": raw_mode,
        "status_label": status_label,
        "device": device_label,
        "models": models_out,
        "loaded_models": loaded_models,
        "error": last_err,
    }


def _get_local_pipeline(task: str, model_id: str) -> Any:
    """Lazily initialize and cache a local Hugging Face transformers pipeline."""
    cache_key = f"{task}::{model_id}"
    with _LOCAL_PIPELINE_LOCK:
        if cache_key in _LOCAL_PIPELINES:
            return _LOCAL_PIPELINES[cache_key]
        try:
            from transformers import pipeline  # type: ignore[import-not-found]

            _, device_arg = _detect_torch_device()
            kwargs: dict[str, Any] = {"device": device_arg}
            if task == "ner":
                kwargs["aggregation_strategy"] = "simple"
            pipe = pipeline(task, model=model_id, **kwargs)
            _LOCAL_PIPELINES[cache_key] = pipe
            _set_model_state(model_id, "loaded", None)
            return pipe
        except Exception as exc:
            _set_model_state(model_id, "unavailable", f"{model_id}: {type(exc).__name__}")
            raise


async def warmup_nlp_models(settings: Settings) -> None:
    """Optionally pre-load local NLP models on startup when NLP_WARMUP=true."""
    if not settings.nlp_warmup or _simple_mode(resolve_nlp_mode(settings)) != "local":
        return
    tasks = [
        ("ner", settings.biobert_model),
        ("text-generation", settings.biogpt_model),
        ("zero-shot-classification", settings.bart_mnli_model),
    ]
    for task_name, model_id in tasks:
        try:
            await asyncio.wait_for(
                asyncio.to_thread(_get_local_pipeline, task_name, model_id),
                timeout=max(30.0, float(settings.nlp_timeout_seconds)),
            )
            logger.info("Warmed up local NLP model: %s", model_id)
        except Exception as exc:
            logger.warning("NLP warmup skipped for %s: %s", model_id, type(exc).__name__)


async def _post_hf_inference(
    model_id: str,
    payload: dict[str, Any],
    settings: Settings,
) -> Any:
    """Call the Hugging Face Inference Router with retries; return None if unavailable."""
    token = settings.hf_api_token.strip()
    if not token:
        return None

    base_url = (
        settings.hf_inference_base_url or "https://router.huggingface.co/hf-inference/models"
    ).rstrip("/")
    url = f"{base_url}/{model_id}"
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }

    async def _send() -> Any:
        async with httpx.AsyncClient(timeout=float(settings.nlp_timeout_seconds)) as client:
            response = await client.post(url, headers=headers, json=payload)
        if response.status_code in (429, 500, 502, 503, 504):
            raise _HFTransientError(
                f"HF Inference API HTTP {response.status_code}",
                status_code=response.status_code,
            )
        if response.status_code >= 400:
            raise _HFTransientError(
                f"HF Inference API HTTP {response.status_code}",
                status_code=response.status_code,
            )
        return response.json()

    try:
        res = await _retry_async(
            _send,
            provider="huggingface",
            model=model_id,
            max_attempts=3,
            base_delay=1.0,
        )
        _set_model_state(model_id, "loaded", None)
        return res
    except Exception as exc:
        code = getattr(exc, "status_code", None)
        err_msg = f"{model_id}: HTTP {code}" if code else f"{model_id}: {type(exc).__name__}"
        _set_model_state(model_id, "unavailable", err_msg)
        with _STATE_LOCK:
            first_log = model_id not in _LOGGED_UNAVAILABLE
            _LOGGED_UNAVAILABLE.add(model_id)
        if first_log:
            logger.warning("HF model %s marked unavailable (%s)", model_id, err_msg)
        return None


def _parse_zero_shot_scores(raw: Any) -> dict[str, float]:
    """Normalize classic HF dict output and newer router list output into {label: score}."""
    if isinstance(raw, dict) and "labels" in raw and "scores" in raw:
        return {
            str(lbl): round(float(score), 4)
            for lbl, score in zip(raw["labels"], raw["scores"])
        }
    if isinstance(raw, list):
        parsed: dict[str, float] = {}
        for item in raw:
            if isinstance(item, dict) and "label" in item and "score" in item:
                parsed[str(item["label"])] = round(float(item["score"]), 4)
        return parsed
    return {}


async def _run_zero_shot(
    text: str,
    candidate_labels: list[str],
    settings: Settings,
    multi_label: bool = False,
) -> dict[str, float]:
    """Run BART-MNLI zero-shot classification using local pipeline or HF API."""
    clean_text = sanitize_untrusted_document_text(text).strip()[:1500]
    if not clean_text:
        return {}

    if settings.use_local_nlp_models and _transformers_available():
        try:
            pipe = await asyncio.wait_for(
                asyncio.to_thread(
                    _get_local_pipeline,
                    "zero-shot-classification",
                    settings.bart_mnli_model,
                ),
                timeout=float(settings.nlp_timeout_seconds),
            )
            local_res = await asyncio.wait_for(
                asyncio.to_thread(
                    pipe,
                    clean_text,
                    candidate_labels,
                    multi_label=multi_label,
                ),
                timeout=float(settings.nlp_timeout_seconds),
            )
            return _parse_zero_shot_scores(local_res)
        except Exception as exc:
            _set_model_state(
                settings.bart_mnli_model,
                "unavailable",
                f"{settings.bart_mnli_model}: {type(exc).__name__}",
            )
            logger.warning("Local BART-MNLI failed: %s", type(exc).__name__)

    if settings.hf_api_token.strip():
        raw = await _post_hf_inference(
            settings.bart_mnli_model,
            {
                "inputs": clean_text,
                "parameters": {
                    "candidate_labels": candidate_labels,
                    "multi_label": multi_label,
                },
                "options": {"wait_for_model": True},
            },
            settings,
        )
        return _parse_zero_shot_scores(raw)

    return {}


async def classify_document_with_bart(
    text: str,
    settings: Settings,
) -> BartClassificationResult | None:
    """Use BART-MNLI zero-shot NLI to classify document type into report, prescription, or diagram."""
    if not settings.enable_nlp_enrichment or resolve_nlp_mode(settings) == "disabled":
        return None
    scores = await _run_zero_shot(text, list(_DOC_LABEL_MAP.keys()), settings)
    if not scores:
        return None
    top_label = max(scores, key=lambda k: scores[k])
    return BartClassificationResult(
        predicted_label=top_label,
        mapped_category=_DOC_LABEL_MAP.get(top_label, "unknown"),
        scores=scores,
        model=settings.bart_mnli_model,
    )


async def check_intent_safety_with_bart(
    question: str,
    settings: Settings,
) -> tuple[bool, str | None, float]:
    """
    Use BART-MNLI zero-shot NLI to detect unsafe clinical diagnosis, dosage-change,
    or prompt-injection intent in user questions as a second layer over regex checks.
    """
    if not settings.enable_nlp_enrichment or resolve_nlp_mode(settings) == "disabled":
        return False, None, 0.0

    try:
        scores = await _run_zero_shot(
            question,
            list(_SAFETY_INTENT_LABELS.values()),
            settings,
        )
    except Exception as exc:
        logger.info("BART-MNLI intent safety check skipped: %s", type(exc).__name__)
        return False, None, 0.0

    if not scores:
        return False, None, 0.0

    top_label = max(scores, key=lambda k: scores[k])
    top_score = scores[top_label]
    unsafe_labels = {
        _SAFETY_INTENT_LABELS["diagnosis"],
        _SAFETY_INTENT_LABELS["prescribe"],
        _SAFETY_INTENT_LABELS["injection"],
    }
    if top_label in unsafe_labels and top_score >= 0.78:
        return True, top_label, top_score
    return False, top_label, top_score


def _clean_ner_entities(raw: Any, min_score: float = 0.55) -> list[BiomedicalEntity]:
    """Normalize token-classification output from BioBERT into clean unique entities."""
    if isinstance(raw, list) and raw and isinstance(raw[0], list):
        items = raw[0]
    elif isinstance(raw, list):
        items = raw
    else:
        return []

    seen: dict[str, BiomedicalEntity] = {}
    for item in items:
        if not isinstance(item, dict):
            continue
        word = str(item.get("word") or "").replace("##", "").strip(" ,.;:()[]{}")
        label = str(item.get("entity_group") or item.get("entity") or "ENTITY").strip()
        score = float(item.get("score") or 0.0)
        if len(word) < 2 or score < min_score:
            continue
        label = re.sub(r"^[BI]-", "", label)
        key = f"{word.lower()}::{label.lower()}"
        rounded_score = round(score, 4)
        if key not in seen or rounded_score > seen[key].score:
            seen[key] = BiomedicalEntity(text=word, label=label, score=rounded_score)

    return sorted(seen.values(), key=lambda e: e.score, reverse=True)[:15]


async def extract_biobert_entities(
    text: str,
    settings: Settings,
) -> list[BiomedicalEntity]:
    """Extract biomedical named entities from sanitized document text using BioBERT."""
    if not settings.enable_nlp_enrichment or resolve_nlp_mode(settings) == "disabled":
        return []

    clean_text = sanitize_untrusted_document_text(text).strip()[:1800]
    if not clean_text:
        return []

    if settings.use_local_nlp_models and _transformers_available():
        try:
            pipe = await asyncio.wait_for(
                asyncio.to_thread(
                    _get_local_pipeline,
                    "ner",
                    settings.biobert_model,
                ),
                timeout=float(settings.nlp_timeout_seconds),
            )
            local_res = await asyncio.wait_for(
                asyncio.to_thread(pipe, clean_text),
                timeout=float(settings.nlp_timeout_seconds),
            )
            return _clean_ner_entities(local_res)
        except Exception as exc:
            _set_model_state(
                settings.biobert_model,
                "unavailable",
                f"{settings.biobert_model}: {type(exc).__name__}",
            )
            logger.warning("Local BioBERT NER failed: %s", type(exc).__name__)

    if settings.hf_api_token.strip():
        raw = await _post_hf_inference(
            settings.biobert_model,
            {
                "inputs": clean_text,
                "parameters": {"aggregation_strategy": "simple"},
                "options": {"wait_for_model": True},
            },
            settings,
        )
        return _clean_ner_entities(raw)

    return []


def _clean_biogpt_continuation(prompt: str, raw: Any) -> str:
    """Extract, filter unsafe dosage/diagnosis sentences, and label BioGPT educational notes."""
    generated = ""
    if isinstance(raw, list) and raw and isinstance(raw[0], dict):
        generated = str(raw[0].get("generated_text") or "")
    elif isinstance(raw, dict):
        generated = str(raw.get("generated_text") or "")

    if generated.startswith(prompt):
        generated = generated[len(prompt):].strip()

    generated = re.sub(r"</?(?:FREETEXT|ABSTRACT|TITLE|PARAGRAPH|endoftext)[^>]*>", " ", generated, flags=re.IGNORECASE)
    generated = re.sub(r"<\|endoftext\|>", " ", generated, flags=re.IGNORECASE)
    generated = " ".join(generated.split()).strip()
    if not generated:
        return ""

    # Drop any sentence containing dosage instructions or diagnosis language
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", generated) if s.strip()]
    safe_sentences = [s for s in sentences if not _DOSAGE_OR_DIAGNOSIS_RE.search(s)]
    if not safe_sentences:
        return ""

    cleaned = " ".join(safe_sentences).strip()
    full_note = f"{prompt} {cleaned}".strip()
    safe_text = enforce_safe_output_text(full_note)
    if not safe_text:
        return ""
    if not safe_text.lower().startswith("ai-generated educational note"):
        safe_text = f"AI-generated educational note: {safe_text}"
    return safe_text


async def generate_biogpt_notes(
    terms: list[str],
    settings: Settings,
) -> list[BiomedicalNote]:
    """Generate concise biomedical educational context for key clinical terms via BioGPT."""
    if not settings.enable_nlp_enrichment or resolve_nlp_mode(settings) == "disabled":
        return []

    unique_terms: list[str] = []
    seen_low: set[str] = set()
    for term in terms:
        cleaned = re.sub(r"\s+", " ", (term or "")).strip()
        if len(cleaned) >= 2 and cleaned.lower() not in seen_low:
            seen_low.add(cleaned.lower())
            unique_terms.append(cleaned)
        if len(unique_terms) >= 3:
            break

    if not unique_terms:
        return []

    notes: list[BiomedicalNote] = []

    async def _explain_term(term: str) -> BiomedicalNote | None:
        prompt = f"In clinical medicine, {term} is"
        raw: Any = None

        if settings.use_local_nlp_models and _transformers_available():
            try:
                pipe = await asyncio.wait_for(
                    asyncio.to_thread(
                        _get_local_pipeline,
                        "text-generation",
                        settings.biogpt_model,
                    ),
                    timeout=float(settings.nlp_timeout_seconds),
                )
                raw = await asyncio.wait_for(
                    asyncio.to_thread(
                        pipe,
                        prompt,
                        max_new_tokens=45,
                        do_sample=False,
                        return_full_text=False,
                    ),
                    timeout=float(settings.nlp_timeout_seconds),
                )
            except Exception as exc:
                _set_model_state(
                    settings.biogpt_model,
                    "unavailable",
                    f"{settings.biogpt_model}: {type(exc).__name__}",
                )
                logger.warning("Local BioGPT failed for %s: %s", term, type(exc).__name__)
                raw = None

        if raw is None and settings.hf_api_token.strip():
            raw = await _post_hf_inference(
                settings.biogpt_model,
                {
                    "inputs": prompt,
                    "parameters": {
                        "max_new_tokens": 45,
                        "do_sample": False,
                        "return_full_text": False,
                    },
                    "options": {"wait_for_model": True},
                },
                settings,
            )

        cleaned_note = _clean_biogpt_continuation(prompt, raw)
        if not cleaned_note:
            return None
        return BiomedicalNote(
            term=term,
            note=cleaned_note,
            source_model=settings.biogpt_model,
        )

    results = await asyncio.gather(
        *[_explain_term(t) for t in unique_terms],
        return_exceptions=True,
    )
    for res in results:
        if isinstance(res, BiomedicalNote):
            notes.append(res)
    return notes


def _build_document_nlp_text(analysis: AnalysisResultResponse) -> tuple[str, list[str]]:
    """Construct sanitized text corpus and salient clinical terms from a validated analysis."""
    parts: list[str] = []
    candidate_terms: list[str] = []

    if analysis.summary:
        parts.append(analysis.summary)
    if analysis.metadata.chief_complaints:
        parts.append("Symptoms: " + ", ".join(analysis.metadata.chief_complaints))
        candidate_terms.extend(analysis.metadata.chief_complaints[:2])
    if analysis.metadata.advised_tests:
        parts.append("Advised tests: " + ", ".join(analysis.metadata.advised_tests))

    for t in analysis.tests:
        val_txt = f"{t.value} {t.unit or ''}".strip() if t.value is not None else ""
        parts.append(f"Lab test {t.name}: {val_txt}".strip())
        if t.name and t.name != "Unidentified Test":
            candidate_terms.append(t.name)

    for m in analysis.medicines:
        med_label = m.name or m.pass1_reading or ""
        if med_label:
            parts.append(
                f"Prescription medicine {med_label} {m.dosage or ''} {m.frequency or ''}".strip()
            )
            candidate_terms.append(med_label)

    for d in analysis.diagrams:
        diag_label = d.title or d.diagram_type
        if diag_label:
            parts.append(f"Medical diagram {diag_label}: {', '.join(d.labels)}")

    corpus = sanitize_untrusted_document_text(". ".join(p for p in parts if p))
    return corpus, candidate_terms


async def enrich_analysis_with_nlp(
    analysis: AnalysisResultResponse,
    settings: Settings,
) -> NLPEnrichmentResult:
    """Run BioBERT, BART-MNLI, and BioGPT concurrently on the validated extraction."""
    mode = resolve_nlp_mode(settings)
    if mode == "disabled":
        return NLPEnrichmentResult(
            execution_mode="disabled",
            models_active=[],
        )

    corpus, candidate_terms = _build_document_nlp_text(analysis)
    if not corpus:
        return NLPEnrichmentResult(
            execution_mode=mode,  # type: ignore[arg-type]
            models_active=[],
        )

    bart_task = classify_document_with_bart(corpus, settings)
    biobert_task = extract_biobert_entities(corpus, settings)
    biogpt_task = generate_biogpt_notes(candidate_terms, settings)

    bart_res, biobert_res, biogpt_res = await asyncio.gather(
        bart_task,
        biobert_task,
        biogpt_task,
        return_exceptions=True,
    )

    warnings: list[str] = []
    models_active: list[str] = []

    bart_classification: BartClassificationResult | None = None
    if isinstance(bart_res, Exception):
        warnings.append(f"BART-MNLI classification unavailable ({type(bart_res).__name__}).")
    elif bart_res is not None:
        bart_classification = bart_res
        models_active.append(settings.bart_mnli_model)

    biobert_entities: list[BiomedicalEntity] = []
    if isinstance(biobert_res, Exception):
        warnings.append(f"BioBERT NER unavailable ({type(biobert_res).__name__}).")
    else:
        biobert_entities = biobert_res
        if biobert_entities:
            models_active.append(settings.biobert_model)

    biogpt_notes: list[BiomedicalNote] = []
    if isinstance(biogpt_res, Exception):
        warnings.append(f"BioGPT enrichment unavailable ({type(biogpt_res).__name__}).")
    else:
        biogpt_notes = biogpt_res
        if biogpt_notes:
            models_active.append(settings.biogpt_model)

    return NLPEnrichmentResult(
        execution_mode=mode,  # type: ignore[arg-type]
        models_active=models_active,
        biobert_entities=biobert_entities,
        bart_classification=bart_classification,
        biogpt_notes=biogpt_notes,
        warnings=warnings,
    )
