"""Structured inputs, outputs and errors for the voice pipeline."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

from src.diagnostic.schemas import Decision


@dataclass(frozen=True)
class VoiceError:
    code: str
    message: str
    retryable: bool = False
    details: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class VoiceProcessingError(RuntimeError):
    def __init__(self, code: str, message: str, *, retryable: bool = False,
                 details: dict[str, Any] | None = None):
        super().__init__(message)
        self.error = VoiceError(code, message, retryable, details or {})


@dataclass(frozen=True)
class AudioMetadata:
    source_path: str
    container_format: str
    original_sample_rate: int
    original_channels: int
    sample_rate: int
    channels: int
    duration_seconds: float
    sample_count: int
    peak: float
    rms: float
    codec_name: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class NormalizedAudio:
    samples: np.ndarray
    metadata: AudioMetadata


@dataclass
class VADResult:
    speech_detected: bool
    speech_duration: float
    total_duration: float
    start_seconds: float
    end_seconds: float
    threshold_dbfs: float
    speech_ratio: float
    samples: np.ndarray = field(repr=False)

    def to_dict(self) -> dict[str, Any]:
        return {
            "speech_detected": self.speech_detected,
            "speech_duration": round(self.speech_duration, 4),
            "total_duration": round(self.total_duration, 4),
            "start_seconds": round(self.start_seconds, 4),
            "end_seconds": round(self.end_seconds, 4),
            "threshold_dbfs": round(self.threshold_dbfs, 2),
            "speech_ratio": round(self.speech_ratio, 4),
        }


@dataclass(frozen=True)
class TranscriptSegment:
    start: float
    end: float
    text: str
    confidence: float | None = None
    avg_logprob: float | None = None
    no_speech_probability: float | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class UncertainTerm:
    text: str
    confidence: float | None = None
    start: float | None = None
    end: float | None = None
    alternatives: list[str] = field(default_factory=list)
    safety_candidate: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class TranscriptCorrection:
    source: str
    target: str
    reason: str
    confidence: float = 1.0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class TranscriptResult:
    original_transcript: str
    normalized_transcript: str = ""
    language: str = ""
    language_probability: float | None = None
    duration_seconds: float = 0.0
    segments: list[TranscriptSegment] = field(default_factory=list)
    uncertain_terms: list[UncertainTerm] = field(default_factory=list)
    automotive_terms: list[str] = field(default_factory=list)
    automotive_concepts: list[str] = field(default_factory=list)
    corrections: list[TranscriptCorrection] = field(default_factory=list)
    alternatives: list[str] = field(default_factory=list)
    transcript_confidence: float | None = None
    provider: str = ""
    model: str = ""
    device: str = ""

    @property
    def raw(self) -> str:
        return self.original_transcript

    def to_dict(self) -> dict[str, Any]:
        return {
            "original_transcript": self.original_transcript,
            "normalized_transcript": self.normalized_transcript,
            "language": self.language,
            "language_probability": self.language_probability,
            "duration_seconds": round(self.duration_seconds, 4),
            "segments": [s.to_dict() for s in self.segments],
            "uncertain_terms": [t.to_dict() for t in self.uncertain_terms],
            "automotive_terms": list(self.automotive_terms),
            "automotive_concepts": list(self.automotive_concepts),
            "corrections": [c.to_dict() for c in self.corrections],
            "alternatives": list(self.alternatives),
            # This is STT confidence, never diagnostic confidence.
            "transcript_confidence": self.transcript_confidence,
            "provider": self.provider,
            "model": self.model,
            "device": self.device,
        }


@dataclass(frozen=True)
class SafetyTermMatch:
    red_flag_id: str
    source: str
    severity: str
    stop_driving: bool
    label_ar: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class VoiceSafetyResult:
    matches: list[SafetyTermMatch] = field(default_factory=list)
    red_flags: list[str] = field(default_factory=list)
    critical_red_flags: list[str] = field(default_factory=list)
    clarification_required: bool = False
    clarification_message_ar: str = ""
    uncertain_safety_terms: list[str] = field(default_factory=list)
    preserved_terms: list[str] = field(default_factory=list)
    engine_text: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "matches": [m.to_dict() for m in self.matches],
            "red_flags": list(self.red_flags),
            "critical_red_flags": list(self.critical_red_flags),
            "clarification_required": self.clarification_required,
            "clarification_message_ar": self.clarification_message_ar,
            "uncertain_safety_terms": list(self.uncertain_safety_terms),
            "preserved_terms": list(self.preserved_terms),
            "engine_text": self.engine_text,
        }


@dataclass
class TTSResult:
    success: bool
    provider: str
    audio_path: str = ""
    voice: str = ""
    duration_seconds: float | None = None
    error: VoiceError | None = None

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["error"] = self.error.to_dict() if self.error else None
        return payload


@dataclass
class VoicePipelineResult:
    status: str
    session_id: str
    transcript: TranscriptResult | None = None
    decision: Decision | None = None
    audio: AudioMetadata | None = None
    vad: VADResult | None = None
    safety: VoiceSafetyResult | None = None
    tts: TTSResult | None = None
    error: VoiceError | None = None
    latencies_ms: dict[str, float] = field(default_factory=dict)
    trace: dict[str, Any] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return self.status in {"OK", "SAFETY_CLARIFICATION_REQUIRED"}

    def to_dict(self, include_trace: bool = False) -> dict[str, Any]:
        payload = {
            "status": self.status,
            "session_id": self.session_id,
            "audio": self.audio.to_dict() if self.audio else None,
            "vad": self.vad.to_dict() if self.vad else None,
            "transcript": self.transcript.to_dict() if self.transcript else None,
            "safety": self.safety.to_dict() if self.safety else None,
            "decision": self.decision.to_dict() if self.decision else None,
            "tts": self.tts.to_dict() if self.tts else None,
            "error": self.error.to_dict() if self.error else None,
            "latencies_ms": {k: round(v, 3)
                             for k, v in self.latencies_ms.items()},
        }
        if include_trace:
            payload["trace"] = self.trace
        return payload


def output_path(value: str | Path) -> Path:
    return value if isinstance(value, Path) else Path(value)
