"""Central, environment-aware configuration for the Phase 4 voice layer."""

from __future__ import annotations

import os
import platform
from dataclasses import dataclass, field, replace
from pathlib import Path


def _env_bool(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def cuda_available() -> bool:
    """Return whether a usable CUDA device is visible, without requiring it."""
    try:
        import ctranslate2

        return ctranslate2.get_cuda_device_count() > 0
    except Exception:
        try:
            import torch

            return bool(torch.cuda.is_available())
        except Exception:
            return False


def default_device() -> str:
    requested = os.getenv("VOICE_STT_DEVICE", "auto").strip().lower()
    if requested != "auto":
        return requested
    return "cuda" if cuda_available() else "cpu"


def default_model(device: str | None = None) -> str:
    configured = os.getenv("VOICE_STT_MODEL")
    if configured:
        return configured.strip()
    return "small" if (device or default_device()) == "cuda" else "base"


def default_compute_type(device: str | None = None) -> str:
    configured = os.getenv("VOICE_STT_COMPUTE_TYPE")
    if configured:
        return configured.strip()
    return "float16" if (device or default_device()) == "cuda" else "int8"


def default_tts_provider() -> str:
    configured = os.getenv("VOICE_TTS_PROVIDER")
    if configured:
        return configured.strip().lower()
    return "system" if platform.system() == "Windows" else "pyttsx3"


@dataclass(frozen=True)
class VoiceConfig:
    """All voice configuration in one place.

    Environment variables use the ``VOICE_`` prefix.  Model weights stay in
    their providers' standard caches and are never written to the repository.
    """

    stt_provider: str = field(default_factory=lambda: os.getenv(
        "VOICE_STT_PROVIDER", "faster-whisper"))
    stt_model: str = field(default_factory=default_model)
    device: str = field(default_factory=default_device)
    compute_type: str = field(default_factory=default_compute_type)
    language_hint: str | None = field(default_factory=lambda: os.getenv(
        "VOICE_LANGUAGE_HINT", "ar") or None)
    beam_size: int = field(default_factory=lambda: int(os.getenv(
        "VOICE_STT_BEAM_SIZE", "5")))
    word_confidence_threshold: float = field(default_factory=lambda: float(
        os.getenv("VOICE_WORD_CONFIDENCE_THRESHOLD", "0.55")))

    target_sample_rate: int = 16_000
    target_channels: int = 1
    peak_target: float = 0.95
    max_normalization_gain: float = 3.0
    min_audio_seconds: float = field(default_factory=lambda: float(os.getenv(
        "VOICE_MIN_AUDIO_SECONDS", "0.35")))
    max_audio_seconds: float = field(default_factory=lambda: float(os.getenv(
        "VOICE_MAX_AUDIO_SECONDS", "600")))
    supported_formats: tuple[str, ...] = (
        ".wav", ".mp3", ".m4a", ".flac", ".webm", ".ogg")

    vad_enabled: bool = field(default_factory=lambda: _env_bool(
        "VOICE_VAD_ENABLED", True))
    vad_frame_ms: int = 30
    vad_padding_ms: int = 240
    vad_min_speech_ms: int = 120
    vad_noise_margin_db: float = 8.0
    vad_min_threshold_dbfs: float = -55.0
    vad_max_threshold_dbfs: float = -32.0

    safety_uncertainty_threshold: float = field(default_factory=lambda: float(
        os.getenv("VOICE_SAFETY_UNCERTAINTY_THRESHOLD", "0.62")))

    tts_provider: str = field(default_factory=default_tts_provider)
    tts_voice: str = field(default_factory=lambda: os.getenv(
        "VOICE_TTS_VOICE", ""))
    tts_rate: int = field(default_factory=lambda: int(os.getenv(
        "VOICE_TTS_RATE", "0")))
    enable_tts: bool = field(default_factory=lambda: _env_bool(
        "VOICE_TTS_ENABLED", True))

    debug_save_audio: bool = field(default_factory=lambda: _env_bool(
        "VOICE_DEBUG_SAVE_AUDIO", False))
    debug_save_transcript: bool = field(default_factory=lambda: _env_bool(
        "VOICE_DEBUG_SAVE_TRANSCRIPT", False))
    debug_directory: Path = field(default_factory=lambda: Path(os.getenv(
        "VOICE_DEBUG_DIRECTORY", "data/voice_debug")))
    output_directory: Path = field(default_factory=lambda: Path(os.getenv(
        "VOICE_OUTPUT_DIRECTORY", "data/voice_output")))

    def with_overrides(self, **changes: object) -> "VoiceConfig":
        return replace(self, **changes)

    def to_dict(self) -> dict[str, object]:
        return {
            "stt_provider": self.stt_provider,
            "stt_model": self.stt_model,
            "device": self.device,
            "compute_type": self.compute_type,
            "language_hint": self.language_hint,
            "vad_enabled": self.vad_enabled,
            "tts_provider": self.tts_provider,
            "tts_voice": self.tts_voice,
            "safety_uncertainty_threshold": self.safety_uncertainty_threshold,
            "debug_save_audio": self.debug_save_audio,
            "debug_save_transcript": self.debug_save_transcript,
        }
