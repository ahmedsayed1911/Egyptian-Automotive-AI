from __future__ import annotations

import platform

import pytest

from src.voice.config import VoiceConfig
from src.voice.tts import (
    SilentWaveTTSProvider,
    SystemSpeechTTSProvider,
    create_tts_provider,
)


@pytest.mark.parametrize("text", [
    "العربية بتنتش.",
    "لمبة Check Engine منورة والـ RPM بيعلى.",
    "ما تكملش قيادة العربية. أوقف في مكان آمن واطفئ المحرك.",
])
def test_response_audio_contract_without_network(tmp_path, text):
    output = tmp_path / "response.wav"
    result = SilentWaveTTSProvider().synthesize(text, output)
    assert result.success
    assert output.exists() and output.stat().st_size > 44


@pytest.mark.skipif(platform.system() != "Windows", reason="Windows SAPI only")
def test_actual_local_tts_creates_nonempty_arabic_audio(tmp_path):
    output = tmp_path / "arabic-response.wav"
    result = SystemSpeechTTSProvider(
        VoiceConfig(tts_provider="system")).synthesize(
            "ما تكملش قيادة العربية. أوقفها في مكان آمن.", output)
    assert result.success
    assert output.stat().st_size > 44


def test_tts_factory_rejects_unknown_provider():
    with pytest.raises(Exception) as caught:
        create_tts_provider(VoiceConfig(tts_provider="unknown"))
    assert caught.value.error.code == "TTS_UNAVAILABLE"
