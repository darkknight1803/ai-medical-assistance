"""Application configuration loaded cleanly from environment variables."""

from functools import lru_cache
from typing import Literal

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed runtime settings for the AI Medical backend."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "AI Medical Assistant API"
    app_version: str = "1.0.0"
    environment: Literal["development", "staging", "production"] = "development"

    frontend_url: str = "http://localhost:5173"
    cors_extra_origins: str = "http://127.0.0.1:5173,https://doc-re.netlify.app"

    # Provider-independent Vision AI configuration (Gemini + OpenAI GPT-4o)
    vision_provider: Literal["gemini", "openai"] = "gemini"
    gemini_api_key: str = ""
    gemini_api_keys: str = ""
    vision_model: str = ""
    gemini_candidate_models: str = ""

    # OpenAI GPT-4o configuration
    openai_api_key: str = ""
    openai_model: str = "gpt-4o"
    openai_base_url: str = "https://api.openai.com/v1"

    # Hybrid Biomedical & NLI NLP Models (BioBERT, BioGPT, BART-MNLI)
    hf_api_token: str = ""
    hf_inference_base_url: str = "https://router.huggingface.co/hf-inference/models"
    use_local_nlp_models: bool = False
    # Optional third-party enrichments default OFF; server config alone
    # controls them (no per-request consent gate).
    enable_nlp_enrichment: bool = False
    nlp_warmup: bool = False
    nlp_timeout_seconds: float = 15.0
    biobert_model: str = "alvaroalon2/biobert_diseases_ner"
    biogpt_model: str = "microsoft/biogpt"
    bart_mnli_model: str = "facebook/bart-large-mnli"

    # Optional private-network multilingual TTS worker for medical drawings.
    indic_tts_service_url: str = ""
    indic_tts_service_token: str = ""
    indic_tts_timeout_seconds: int = 180

    # File upload & preprocessing limits
    max_file_size_mb: int = 10
    max_pdf_pages: int = 10
    max_image_dimension: int = 8000
    vision_timeout_seconds: int = 60
    rate_limit_per_minute: int = 30

    # Safety & Auth controls
    synthetic_demo_mode: bool = True
    allow_demo_guest: bool = True
    enable_public_drug_lookup: bool = False

    # Optional Supabase / Postgres / Redis integration
    supabase_url: str = ""
    supabase_anon_key: str = ""
    supabase_service_role_key: str = ""
    supabase_jwt_secret: str = ""
    supabase_storage_bucket: str = "medical-documents"
    database_url: str = ""
    redis_url: str = ""

    # Optional Web Push delivery. Private and encryption keys remain backend-only.
    vapid_public_key: str = ""
    vapid_private_key: str = ""
    vapid_subject: str = "mailto:admin@example.com"
    push_subscription_encryption_key: str = ""
    analysis_encryption_key: str = ""
    audit_ip_salt: str = "ai-medical-audit-salt"

    @model_validator(mode="after")
    def _production_safety_defaults(self) -> "Settings":
        """Demo guest access and synthetic demo mode must be opted into
        explicitly in production; never inherit the dev defaults."""
        if self.environment == "production":
            if "allow_demo_guest" not in self.model_fields_set:
                self.allow_demo_guest = False
            if "synthetic_demo_mode" not in self.model_fields_set:
                self.synthetic_demo_mode = False
        return self

    @property
    def max_file_size_bytes(self) -> int:
        """Maximum allowed upload payload in bytes."""
        return self.max_file_size_mb * 1024 * 1024

    @property
    def gemini_key_pool(self) -> list[str]:
        """Ordered deduplicated list of primary + optional backup Gemini API keys."""
        raw = [self.gemini_api_key, *self.gemini_api_keys.split(",")]
        return list(dict.fromkeys(k.strip() for k in raw if k.strip()))

    @property
    def allowed_origins(self) -> list[str]:
        """Deduplicated CORS origins list normalized without trailing slashes."""
        raw = [self.frontend_url, *self.cors_extra_origins.split(",")]
        return list(
            dict.fromkeys(
                origin.strip().rstrip("/") for origin in raw if origin.strip().rstrip("/")
            )
        )


@lru_cache
def get_settings() -> Settings:
    """Cached settings singleton."""
    return Settings()
