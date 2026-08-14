"""Central environment configuration for the Phase 5 application boundary."""

from __future__ import annotations

import os
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, field_validator


def _env_bool(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _env_int(name: str, default: int) -> int:
    value = os.getenv(name)
    return int(value) if value is not None else default


class ApiConfig(BaseModel):
    """Validated configuration shared by API routes, services and middleware."""

    model_config = ConfigDict(frozen=True)

    project_root: Path = Field(default_factory=Path.cwd)
    environment: str = "development"
    debug: bool = False
    host: str = "0.0.0.0"
    port: int = Field(default=8000, ge=1, le=65_535)
    cors_origins: tuple[str, ...] = ("http://localhost:5173",)

    session_ttl_seconds: int = Field(default=3600, ge=60, le=86_400)
    audio_reference_ttl_seconds: int = Field(default=300, ge=30, le=3600)
    max_message_characters: int = Field(default=2000, ge=50, le=20_000)
    max_audio_bytes: int = Field(default=12 * 1024 * 1024, ge=1024)
    max_audio_seconds: float = Field(default=120.0, ge=1.0, le=600.0)
    max_request_body_bytes: int = Field(default=14 * 1024 * 1024, ge=1024)
    rate_limit_requests: int = Field(default=120, ge=1, le=10_000)
    rate_limit_window_seconds: int = Field(default=60, ge=1, le=3600)

    allow_unreviewed_knowledge: bool = True
    voice_tts_enabled: bool = False

    @field_validator("environment")
    @classmethod
    def validate_environment(cls, value: str) -> str:
        value = value.strip().lower()
        if value not in {"development", "test", "staging", "production"}:
            raise ValueError("environment must be development, test, staging or production")
        return value

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return tuple(origin.strip() for origin in value.split(",") if origin.strip())
        return value

    @classmethod
    def from_env(cls, project_root: Path | None = None) -> "ApiConfig":
        root = Path(project_root or os.getenv("APP_PROJECT_ROOT", Path.cwd())).resolve()
        origins = os.getenv("APP_CORS_ORIGINS", "http://localhost:5173")
        return cls(
            project_root=root,
            environment=os.getenv("APP_ENV", "development"),
            debug=_env_bool("APP_DEBUG", False),
            host=os.getenv("APP_HOST", "0.0.0.0"),
            port=_env_int("APP_PORT", 8000),
            cors_origins=origins,
            session_ttl_seconds=_env_int("SESSION_TTL_SECONDS", 3600),
            audio_reference_ttl_seconds=_env_int("AUDIO_REFERENCE_TTL_SECONDS", 300),
            max_message_characters=_env_int("MAX_MESSAGE_CHARACTERS", 2000),
            max_audio_bytes=_env_int("MAX_AUDIO_BYTES", 12 * 1024 * 1024),
            max_audio_seconds=float(os.getenv("MAX_AUDIO_SECONDS", "120")),
            max_request_body_bytes=_env_int(
                "MAX_REQUEST_BODY_BYTES", 14 * 1024 * 1024
            ),
            rate_limit_requests=_env_int("RATE_LIMIT_REQUESTS", 120),
            rate_limit_window_seconds=_env_int("RATE_LIMIT_WINDOW_SECONDS", 60),
            allow_unreviewed_knowledge=_env_bool(
                "ALLOW_UNREVIEWED_KNOWLEDGE", True
            ),
            voice_tts_enabled=_env_bool("VOICE_TTS_ENABLED", False),
        )
