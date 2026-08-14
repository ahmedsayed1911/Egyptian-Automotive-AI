from __future__ import annotations

import wave
from pathlib import Path

import numpy as np
import pytest

from src.voice.audio import AudioProcessor, controlled_audio_variant
from src.voice.config import VoiceConfig
from src.voice.schemas import VoiceProcessingError
from src.voice.vad import EnergyVoiceActivityDetector


def test_audio_normalizes_stereo_and_sample_rate(speech_wav):
    audio = AudioProcessor().load(speech_wav)
    assert audio.metadata.original_channels == 2
    assert audio.metadata.original_sample_rate == 22_050
    assert audio.metadata.channels == 1
    assert audio.metadata.sample_rate == 16_000
    assert audio.samples.dtype == np.float32
    assert float(np.abs(audio.samples).max()) <= 1.0
    assert audio.metadata.duration_seconds == pytest.approx(3.0, abs=0.02)


def test_original_audio_is_not_modified(speech_wav):
    before = speech_wav.read_bytes()
    AudioProcessor().load(speech_wav)
    assert speech_wav.read_bytes() == before


def test_vad_trims_edge_silence_conservatively(speech_wav):
    audio = AudioProcessor().load(speech_wav)
    result = EnergyVoiceActivityDetector().detect(audio)
    assert result.speech_detected
    assert 0.7 <= result.speech_duration <= 1.3
    assert 0.5 <= result.start_seconds <= 1.0
    assert 2.0 <= result.end_seconds <= 2.5
    assert len(result.samples) < len(audio.samples)


def test_vad_rejects_silence(silence_wav):
    audio = AudioProcessor().load(silence_wav)
    result = EnergyVoiceActivityDetector().detect(audio)
    assert not result.speech_detected
    assert result.speech_duration == 0
    assert len(result.samples) == 0


def test_vad_can_be_disabled(silence_wav):
    config = VoiceConfig(vad_enabled=False)
    audio = AudioProcessor(config).load(silence_wav)
    result = EnergyVoiceActivityDetector(config).detect(audio)
    assert result.speech_detected
    assert result.samples.size == audio.samples.size


def test_missing_audio_is_structured(tmp_path):
    with pytest.raises(VoiceProcessingError) as caught:
        AudioProcessor().load(tmp_path / "missing.wav")
    assert caught.value.error.code == "AUDIO_FILE_NOT_FOUND"


def test_unsupported_audio_is_structured(tmp_path):
    path = tmp_path / "sample.aac"
    path.write_bytes(b"not audio")
    with pytest.raises(VoiceProcessingError) as caught:
        AudioProcessor().load(path)
    assert caught.value.error.code == "UNSUPPORTED_AUDIO_FORMAT"


def test_corrupt_audio_is_structured(tmp_path):
    path = tmp_path / "broken.wav"
    path.write_bytes(b"not a wav")
    with pytest.raises(VoiceProcessingError) as caught:
        AudioProcessor().load(path)
    assert caught.value.error.code == "CORRUPTED_AUDIO"


def test_short_recording_is_supported(tmp_path):
    path = tmp_path / "short.wav"
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(8_000)
        handle.writeframes((np.ones(400) * 1000).astype("<i2").tobytes())
    audio = AudioProcessor().load(path)
    assert audio.metadata.duration_seconds == pytest.approx(0.05, abs=0.01)


def test_explicit_debug_wav_write(speech_wav, tmp_path):
    audio = AudioProcessor().load(speech_wav)
    output = AudioProcessor.save_wav(audio, tmp_path / "normalized.wav")
    assert output.exists() and output.stat().st_size > 44


@pytest.mark.parametrize("variant", [
    "clean", "low_volume", "low_background_noise", "moderate_background_noise",
])
def test_controlled_noise_variants_are_deterministic(speech_wav, variant):
    audio = AudioProcessor().load(speech_wav)
    first = controlled_audio_variant(audio, variant)
    second = controlled_audio_variant(audio, variant)
    assert np.array_equal(first.samples, second.samples)
    assert first.metadata.duration_seconds == audio.metadata.duration_seconds
    assert float(np.abs(first.samples).max()) <= 1.0


@pytest.mark.parametrize(("suffix", "codec", "format_name"), [
    (".mp3", "libmp3lame", None),
    (".m4a", "aac", "ipod"),
    (".flac", "flac", None),
])
def test_compressed_formats_decode_when_backend_codec_is_available(
        tmp_path: Path, suffix: str, codec: str, format_name: str | None):
    import av

    path = tmp_path / f"sample{suffix}"
    samples = (np.sin(np.arange(16_000) * 2 * np.pi * 220 / 16_000)
               * 4000).astype("<i2")
    try:
        with av.open(str(path), "w", format=format_name) as container:
            stream = container.add_stream(codec, rate=16_000)
            stream.layout = "mono"
            frame = av.AudioFrame.from_ndarray(
                samples.reshape(1, -1), format="s16", layout="mono")
            frame.sample_rate = 16_000
            for packet in stream.encode(frame):
                container.mux(packet)
            for packet in stream.encode(None):
                container.mux(packet)
    except Exception as exc:
        pytest.skip(f"optional encoder unavailable: {exc}")
    audio = AudioProcessor().load(path)
    assert audio.metadata.sample_rate == 16_000
    assert audio.metadata.channels == 1
    assert audio.metadata.duration_seconds > 0.5


def test_configurable_long_audio_limit(speech_wav):
    with pytest.raises(VoiceProcessingError) as caught:
        AudioProcessor(VoiceConfig(max_audio_seconds=1.0)).load(speech_wav)
    assert caught.value.error.code == "AUDIO_TOO_LONG"
