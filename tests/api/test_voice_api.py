from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from src.api.app import create_app
from src.api.config import ApiConfig
from src.diagnostic.engine import DiagnosticEngine
from src.voice.config import VoiceConfig
from src.voice.pipeline import VoicePipeline
from src.voice.stt import StaticTranscriptProvider
from src.voice.tts import FailingTextToSpeechProvider

from .conftest import wav_bytes


def test_voice_upload_runs_real_audio_boundary_and_returns_short_audio_reference(
    api_client: TestClient, session_id: str
):
    response = api_client.post(
        f"/api/v1/sessions/{session_id}/voice",
        files={"audio": ("recording.wav", wav_bytes(), "audio/wav")},
        data={"synthesize": "true"},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "OK"
    assert payload["original_transcript"] == "العربية مش بتدور والبطارية نايمة"
    assert payload["decision"]["knowledge_status"] == "UNVALIDATED"
    assert payload["response_audio_url"].startswith("/api/v1/audio/")
    assert "audio_path" not in payload

    audio = api_client.get(payload["response_audio_url"])
    assert audio.status_code == 200
    assert audio.headers["content-type"].startswith("audio/wav")
    assert audio.content.startswith(b"RIFF")


def test_voice_validates_magic_not_filename(api_client: TestClient, session_id: str):
    valid_bytes_wrong_name = api_client.post(
        f"/api/v1/sessions/{session_id}/voice",
        files={"audio": ("payload.exe", wav_bytes(), "audio/wav")},
        data={"synthesize": "false"},
    )
    assert valid_bytes_wrong_name.status_code == 200
    assert valid_bytes_wrong_name.json()["decision"] is not None

    fake_wav = api_client.post(
        f"/api/v1/sessions/{session_id}/voice",
        files={"audio": ("fake.wav", b"not really audio", "audio/wav")},
    )
    assert fake_wav.status_code == 415
    assert fake_wav.json()["error"]["code"] == "UNSUPPORTED_AUDIO_FORMAT"

    mismatch = api_client.post(
        f"/api/v1/sessions/{session_id}/voice",
        files={"audio": ("recording.mp3", wav_bytes(), "audio/mpeg")},
    )
    assert mismatch.status_code == 415
    assert mismatch.json()["error"]["code"] == "AUDIO_TYPE_MISMATCH"


def test_no_speech_is_structured_and_text_session_survives(
    api_client: TestClient, session_id: str
):
    response = api_client.post(
        f"/api/v1/sessions/{session_id}/voice",
        files={"audio": ("silence.wav", wav_bytes(speech=False), "audio/wav")},
    )
    assert response.status_code == 200
    assert response.json()["status"] == "NO_SPEECH_DETECTED"
    assert response.json()["error"]["retryable"] is True

    text = api_client.post(
        f"/api/v1/sessions/{session_id}/chat", json={"message": "العربية مش بتدور"}
    )
    assert text.status_code == 200


def test_tts_failure_keeps_the_text_decision(
    api_engine: DiagnosticEngine,
    api_config: ApiConfig,
    project_root: Path,
):
    pipeline = VoicePipeline(
        api_engine,
        VoiceConfig(enable_tts=True, max_audio_seconds=10, vad_min_speech_ms=80),
        stt=StaticTranscriptProvider("العربية مش بتدور"),
        tts=FailingTextToSpeechProvider(),
        root=project_root,
    )
    with TestClient(
        create_app(api_config, engine=api_engine, voice_pipeline=pipeline)
    ) as client:
        session_id = client.post("/api/v1/sessions").json()["session_id"]
        response = client.post(
            f"/api/v1/sessions/{session_id}/voice",
            files={"audio": ("speech.wav", wav_bytes(), "audio/wav")},
            data={"synthesize": "true"},
        )
    assert response.status_code == 200
    assert response.json()["decision"] is not None
    assert response.json()["response_audio_url"] is None
    assert response.json()["error"]["code"] == "TTS_UNAVAILABLE"
