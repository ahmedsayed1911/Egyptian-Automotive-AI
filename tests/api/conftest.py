from __future__ import annotations

import io
import math
import struct
import wave
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from src.api.app import create_app
from src.api.config import ApiConfig
from src.diagnostic.config import EngineConfig, SemanticConfig
from src.diagnostic.engine import DiagnosticEngine
from src.voice.config import VoiceConfig
from src.voice.pipeline import VoicePipeline
from src.voice.stt import StaticTranscriptProvider
from src.voice.tts import SilentWaveTTSProvider

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="session")
def project_root() -> Path:
    return ROOT


@pytest.fixture(scope="session")
def api_engine(project_root: Path) -> DiagnosticEngine:
    config = EngineConfig(semantic=SemanticConfig(backend="hashing_lsa"))
    return DiagnosticEngine.create(project_root, config=config)


@pytest.fixture(scope="session")
def api_config(project_root: Path) -> ApiConfig:
    return ApiConfig(
        project_root=project_root,
        environment="test",
        debug=True,
        session_ttl_seconds=3600,
        max_message_characters=2000,
        max_audio_bytes=2 * 1024 * 1024,
        max_request_body_bytes=3 * 1024 * 1024,
        rate_limit_requests=10_000,
        voice_tts_enabled=True,
    )


@pytest.fixture
def api_client(api_engine: DiagnosticEngine, api_config: ApiConfig, project_root: Path):
    voice = VoicePipeline(
        api_engine,
        VoiceConfig(
            enable_tts=True,
            max_audio_seconds=10,
            vad_min_speech_ms=80,
        ),
        stt=StaticTranscriptProvider("العربية مش بتدور والبطارية نايمة"),
        tts=SilentWaveTTSProvider(),
        root=project_root,
    )
    app = create_app(api_config, engine=api_engine, voice_pipeline=voice)
    with TestClient(app) as client:
        yield client


@pytest.fixture
def session_id(api_client: TestClient) -> str:
    response = api_client.post("/api/v1/sessions")
    assert response.status_code == 201
    return response.json()["session_id"]


def wav_bytes(*, speech: bool = True, seconds: float = 0.7) -> bytes:
    output = io.BytesIO()
    with wave.open(output, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(16_000)
        frames = []
        for index in range(int(16_000 * seconds)):
            sample = int(9000 * math.sin(2 * math.pi * 220 * index / 16_000)) if speech else 0
            frames.append(struct.pack("<h", sample))
        handle.writeframes(b"".join(frames))
    return output.getvalue()


def browser_webm_opus_bytes(
    *, speech: bool = True, seconds: float = 0.9, amplitude: int = 6000
) -> bytes:
    """A browser-compatible MediaRecorder container/codec fixture."""
    import av
    import numpy as np

    rate = 48_000
    count = int(rate * seconds)
    if speech:
        positions = np.arange(count, dtype=np.float32) / rate
        envelope = 0.55 + 0.45 * np.sin(2 * math.pi * 3.0 * positions) ** 2
        samples = (
            amplitude * envelope * np.sin(2 * math.pi * 220 * positions)
        ).astype("<i2")
    else:
        samples = np.zeros(count, dtype="<i2")

    output = io.BytesIO()
    with av.open(output, "w", format="webm") as container:
        stream = container.add_stream("libopus", rate=rate)
        stream.layout = "mono"
        frame = av.AudioFrame.from_ndarray(
            samples.reshape(1, -1), format="s16", layout="mono")
        frame.sample_rate = rate
        for packet in stream.encode(frame):
            container.mux(packet)
        for packet in stream.encode(None):
            container.mux(packet)
    return output.getvalue()
