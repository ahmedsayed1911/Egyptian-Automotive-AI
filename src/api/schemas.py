"""Public Pydantic request and response contracts for Phase 5."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ApiModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ErrorDetail(ApiModel):
    code: str
    message: str
    retryable: bool = False
    request_id: str
    details: dict[str, Any] = Field(default_factory=dict)


class ErrorResponse(ApiModel):
    error: ErrorDetail


class ComponentHealth(ApiModel):
    status: Literal["available", "degraded", "unavailable"]
    detail: str = ""


class HealthResponse(ApiModel):
    status: Literal["ok", "degraded"]
    version: str
    components: dict[str, ComponentHealth]
    metrics: dict[str, Any] | None = None


class ReadyResponse(ApiModel):
    ready: bool
    core_diagnosis: str


class VehicleInput(ApiModel):
    make: str | None = Field(default=None, max_length=80)
    model: str | None = Field(default=None, max_length=80)
    year: str | None = Field(default=None, max_length=12)
    engine: str | None = Field(default=None, max_length=80)
    fuel_type: str | None = Field(default=None, max_length=40)
    transmission: str | None = Field(default=None, max_length=40)
    mileage: str | None = Field(default=None, max_length=40)

    @field_validator("make", "model", "year", "engine", "fuel_type", "transmission", "mileage")
    @classmethod
    def clean_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = " ".join(value.strip().split())
        if any(ord(char) < 32 for char in value):
            raise ValueError("control characters are not allowed")
        return value


class SessionResponse(ApiModel):
    session_id: str
    created_at: str
    updated_at: str
    expires_at: str
    turn: int
    vehicle: dict[str, str]


class ResetSessionResponse(ApiModel):
    replaced_session_id: str
    session: SessionResponse


class ChatRequest(ApiModel):
    message: str = Field(min_length=1, max_length=20_000)

    @field_validator("message")
    @classmethod
    def clean_message(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("message must not be blank")
        if "\x00" in value:
            raise ValueError("message contains an invalid null character")
        return value


class QuestionResponse(ApiModel):
    id: str
    text_ar: str
    options_ar: list[str] = Field(default_factory=list)


class SafetyResponse(ApiModel):
    level: str
    stop_driving: bool
    red_flags: list[str] = Field(default_factory=list)
    codes: list[str] = Field(default_factory=list)


class CauseResponse(ApiModel):
    id: str
    name_ar: str
    rank: int
    confidence_band: str
    likelihood: str
    reasons: list[str] = Field(default_factory=list)
    service_type: str = ""


class CheckResponse(ApiModel):
    id: str
    description_ar: str
    difficulty: str
    safety_note_ar: str = ""


class DiagnosticResponse(ApiModel):
    decision_type: str
    message_ar: str
    question: QuestionResponse | None = None
    safety: SafetyResponse
    possible_causes: list[CauseResponse] = Field(default_factory=list)
    user_safe_checks: list[CheckResponse] = Field(default_factory=list)
    service_routes: list[str] = Field(default_factory=list)
    match_quality: str
    knowledge_status: str
    session_id: str
    turn: int
    debug: dict[str, Any] | None = None


class VoiceErrorResponse(ApiModel):
    code: str
    message: str
    retryable: bool = False


class VoiceResponse(ApiModel):
    status: str
    session_id: str
    original_transcript: str = ""
    normalized_transcript: str = ""
    transcript_confidence: float | None = None
    decision: DiagnosticResponse | None = None
    response_audio_url: str | None = None
    response_audio_expires_in: int | None = None
    error: VoiceErrorResponse | None = None
    debug: dict[str, Any] | None = None


class DiagnosticStateResponse(ApiModel):
    session_id: str
    turn: int
    vehicle: dict[str, str]
    effective_safety: str
    stop_driving: bool
    red_flags: list[str]
    pending_question: bool
    detected_symptoms: list[str]
    candidate_causes: list[CauseResponse]
    knowledge_status: str
    resolved: bool
    debug: dict[str, Any] | None = None
