"""Central configuration, loaded from environment variables.

All third-party keys default to empty so the app can boot in a partially
configured dev environment. `validate_keys()` (called from main on startup)
logs a clear list of what's missing and which features will fail.
"""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from loguru import logger
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


def _candidate_env_files() -> tuple[str, ...]:
    """Look for .env in the cwd, the backend/ dir, and the project root."""
    here = Path(__file__).resolve()
    candidates = [
        Path(".env"),
        here.parent.parent / ".env",            # backend/.env
        here.parent.parent.parent / ".env",     # project-root/.env
    ]
    return tuple(str(p) for p in candidates if p.exists())


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=_candidate_env_files() or (".env",),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    public_backend_url: str = Field(default="http://localhost:8000")

    # Supabase / Postgres
    supabase_url: str = ""
    supabase_service_role_key: str = ""
    supabase_anon_key: str = ""
    database_url: str = ""

    # Vapi credentials kept in config for migration residue / future re-use.
    # Active telephony now runs via Twilio (Decision 15).
    vapi_api_key: str = ""
    vapi_assistant_id: str = ""
    vapi_phone_number_id: str = ""
    vapi_webhook_secret: str = ""
    vapi_api_base: str = "https://api.vapi.ai"
    vapi_assistant_overrides: dict[str, str] = Field(default_factory=dict)

    # Twilio (active Custom Voice Pipeline)
    twilio_account_sid: str = ""
    twilio_auth_token: str = ""
    twilio_phone_number: str = ""

    # Deepgram (real-time STT for live calls)
    deepgram_api_key: str = ""

    # Gemini (LLM + STT + post-call qualifier).
    # gemini-2.5-flash-lite is the recommended default: same price as old 2.0-flash,
    # native audio support, drop-in replacement (2.0-flash deprecated June 1, 2026).
    google_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash-lite"
    gemini_live_model: str = "gemini-2.5-flash-native-audio-preview-12-2025"
    gemini_live_voice: str = "Puck"

    # Smallest.ai (TTS for live calls)
    smallest_api_key: str = ""
    smallest_voice_id: str = "emily"
    smallest_model: str = "lightning_v3.1_pro"

    # Agent behaviour
    default_voice_provider: Literal["smallest", "deepgram"] = "smallest"
    max_call_duration_seconds: int = 420

    # Job copy
    company_name: str = "Acme BPO"
    job_title: str = "Customer Support Associate (Voice)"
    job_location: str = "Bengaluru / Remote"
    job_shift: str = "Rotational (including night shifts)"
    job_salary_range: str = "INR 2.5-4.5 LPA"
    recruiter_name: str = "Priya from Acme Hiring Team"

    # Security / CORS
    api_secret: str = "change-me"
    allowed_origins: str = "http://localhost:3000"

    @property
    def cors_origins(self) -> list[str]:
        return [o.strip() for o in self.allowed_origins.split(",") if o.strip()]

    @property
    def ws_base_url(self) -> str:
        if self.public_backend_url.startswith("https://"):
            return "wss://" + self.public_backend_url[len("https://"):]
        if self.public_backend_url.startswith("http://"):
            return "ws://" + self.public_backend_url[len("http://"):]
        return self.public_backend_url


@lru_cache
def get_settings() -> Settings:
    return Settings()


def validate_keys() -> dict[str, bool]:
    """Log which optional integrations are wired up. Returns availability map."""
    s = get_settings()
    checks = {
        "supabase": bool(s.supabase_url and s.supabase_service_role_key),
        "twilio": bool(s.twilio_account_sid and s.twilio_auth_token and s.twilio_phone_number),
        "deepgram": bool(s.deepgram_api_key),
        "gemini": bool(s.google_api_key),
        "smallest": bool(s.smallest_api_key),
    }
    ok = [k for k, v in checks.items() if v]
    missing = [k for k, v in checks.items() if not v]
    if ok:
        logger.info(f"Integrations configured: {', '.join(ok)}")
    if missing:
        logger.warning(
            f"Integrations NOT configured: {', '.join(missing)} - "
            "endpoints that need these will return errors. "
            "Update .env to enable."
        )
    return checks
