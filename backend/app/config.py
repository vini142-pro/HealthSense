"""Application settings loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parents[2]
BACKEND_DIR = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    """Central configuration for the HealthSense backend."""

    model_config = SettingsConfigDict(
        env_file=(str(BASE_DIR / ".env"), str(BACKEND_DIR / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "AI Health Triage & Symptom Understanding Assistant"
    app_env: str = "development"
    log_level: str = "INFO"

    llm_provider: Literal["gemini", "openai", "anthropic", "mock"] = "mock"
    llm_model: str = "gemini-2.5-flash"
    gemini_api_key: str = ""
    openai_api_key: str = ""
    anthropic_api_key: str = ""

    database_url: str = f"sqlite:///{(BACKEND_DIR / 'healthsense.db').as_posix()}"
    default_emergency_number: str = "112 / 911"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    rate_limit_per_minute: int = Field(default=60, ge=1, le=10000)

    red_flags_path: str = str(Path(__file__).resolve().parent / "rules" / "red_flags.yaml")
    data_sources_dir: str = str(BASE_DIR / "data" / "sources")
    chroma_persist_dir: str = str(BACKEND_DIR / "chroma_db")
    embedding_model: str = "all-MiniLM-L6-v2"
    rag_top_k: int = 3
    rag_min_similarity: float = 0.25

    whisper_backend: Literal["faster_whisper", "openai_api", "mock"] = "mock"
    whisper_model: str = "base"

    # Phase 6: Auth, Field-Level Encryption & Privacy
    jwt_secret_key: str = "dev-insecure-healthsense-jwt-secret-change-in-prod"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 10080  # 7 days
    field_encryption_key: str = ""
    otp_provider: Literal["mock", "twilio"] = "mock"
    privacy_policy_version: str = "2026-01-dpdp"

    # Phase 7: Emergency Mode (Pluggable Notification, Places & Simulated Ambulance)
    notification_provider: Literal["mock", "twilio"] = "mock"
    twilio_account_sid: str = ""
    twilio_auth_token: str = ""
    twilio_from_phone: str = ""
    twilio_whatsapp_from: str = ""
    places_provider: Literal["mock", "osm", "google_places"] = "mock"
    google_places_api_key: str = ""
    ambulance_provider: Literal["mock"] = "mock"
    emergency_alert_cooldown_seconds: int = 60

    # Phase 9: AI Voice Health Assistant ("Sehat Saathi") & Avatar Provider
    assistant_name: str = "Sehat Saathi"
    avatar_provider: Literal["svg_2d", "heygen", "did", "tavus"] = "svg_2d"

    @property
    def cors_origin_list(self) -> list[str]:
        """Parse comma-separated CORS origins."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()
