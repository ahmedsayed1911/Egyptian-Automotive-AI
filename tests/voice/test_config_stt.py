from __future__ import annotations

import numpy as np
import pytest

from src.voice.config import VoiceConfig
from src.voice.schemas import AudioMetadata, NormalizedAudio, TranscriptResult
from src.voice.stt import (
    FailingSpeechToTextProvider,
    SpeechToTextProvider,
    StaticTranscriptProvider,
    create_stt_provider,
)


def _audio() -> NormalizedAudio:
    metadata = AudioMetadata("test.wav", "wav", 16_000, 1, 16_000, 1,
                             0.1, 1600, 0.0, 0.0)
    return NormalizedAudio(np.zeros(1600, dtype=np.float32), metadata)


def test_voice_config_has_safe_hardware_defaults():
    config = VoiceConfig()
    assert config.stt_model in {"tiny", "base", "small", "medium", "large-v3"}
    assert config.device in {"cpu", "cuda"}
    assert config.compute_type
    assert config.language_hint == "ar"
    assert not config.debug_save_audio
    assert not config.debug_save_transcript


def test_voice_config_environment_overrides(monkeypatch):
    monkeypatch.setenv("VOICE_STT_MODEL", "tiny")
    monkeypatch.setenv("VOICE_STT_DEVICE", "cpu")
    monkeypatch.setenv("VOICE_STT_COMPUTE_TYPE", "int8")
    monkeypatch.setenv("VOICE_TTS_ENABLED", "false")
    config = VoiceConfig()
    assert config.stt_model == "tiny"
    assert config.device == "cpu"
    assert config.compute_type == "int8"
    assert not config.enable_tts


def test_static_provider_obeys_abstraction():
    provider = StaticTranscriptProvider("العربية بتنتش")
    assert isinstance(provider, SpeechToTextProvider)
    result = provider.transcribe(_audio())
    assert result.original_transcript == "العربية بتنتش"
    assert result.provider == provider.name


def test_failing_provider_returns_structured_failure():
    with pytest.raises(Exception) as caught:
        FailingSpeechToTextProvider().transcribe(_audio())
    assert caught.value.error.code == "VOICE_TRANSCRIPTION_FAILED"
    assert caught.value.error.retryable


def test_stt_factory_rejects_unknown_provider():
    with pytest.raises(Exception) as caught:
        create_stt_provider(VoiceConfig(stt_provider="unknown"))
    assert caught.value.error.code == "STT_UNAVAILABLE"


def test_static_provider_accepts_structured_result():
    expected = TranscriptResult("ABS منورة", language="ar",
                                language_probability=0.9)
    actual = StaticTranscriptProvider(expected).transcribe(_audio())
    assert actual is expected
    assert actual.language_probability == 0.9
