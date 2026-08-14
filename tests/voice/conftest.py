from __future__ import annotations

import math
import wave
from pathlib import Path

import numpy as np
import pytest

from src.diagnostic.engine import DiagnosticEngine


ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="session")
def project_root() -> Path:
    return ROOT


@pytest.fixture(scope="session")
def voice_engine() -> DiagnosticEngine:
    return DiagnosticEngine.create(ROOT)


@pytest.fixture
def speech_wav(tmp_path: Path) -> Path:
    """One second silence + one second tone + one second silence."""
    rate = 22_050
    silence = np.zeros(rate, dtype=np.float32)
    time = np.arange(rate, dtype=np.float32) / rate
    tone = 0.2 * np.sin(2 * math.pi * 220 * time)
    samples = np.concatenate([silence, tone, silence])
    path = tmp_path / "stereo-22050.wav"
    stereo = np.column_stack((samples, samples * 0.8))
    pcm = (stereo * 32767).astype("<i2")
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(2)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(pcm.tobytes())
    return path


@pytest.fixture
def silence_wav(tmp_path: Path) -> Path:
    path = tmp_path / "silence.wav"
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(16_000)
        handle.writeframes(b"\x00\x00" * 16_000)
    return path
