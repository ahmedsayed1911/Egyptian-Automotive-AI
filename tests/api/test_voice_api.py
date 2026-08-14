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

from .conftest import browser_webm_opus_bytes, wav_bytes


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


def test_browser_mediarecorder_webm_opus_decodes_and_reaches_diagnosis(
    api_client: TestClient, session_id: str
):
    browser_audio = browser_webm_opus_bytes()
    response = api_client.post(
        f"/api/v1/sessions/{session_id}/voice?debug=true",
        files={
            "audio": (
                "recording.webm",
                browser_audio,
                "audio/webm;codecs=opus",
            )
        },
        data={"synthesize": "false"},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "OK"
    assert payload["original_transcript"]
    assert payload["decision"] is not None
    assert payload["debug"]["upload"] == {
        "declared_media_type": "audio/webm;codecs=opus",
        "detected_container": "webm",
        "size_bytes": len(browser_audio),
    }
    assert "webm" in payload["debug"]["decoded_audio"]["container_format"]
    assert payload["debug"]["decoded_audio"]["codec_name"] == "opus"
    assert payload["debug"]["vad"]["speech_detected"] is True
    assert payload["debug"]["failure_reason"] is None


def test_quiet_browser_recording_is_sent_to_stt_not_rejected_as_silence(
    api_client: TestClient, session_id: str
):
    response = api_client.post(
        f"/api/v1/sessions/{session_id}/voice?debug=true",
        files={
            "audio": (
                "quiet.webm",
                browser_webm_opus_bytes(amplitude=300),
                "audio/webm;codecs=opus",
            )
        },
    )
    payload = response.json()
    assert payload["status"] == "OK"
    assert payload["debug"]["vad"]["speech_detected"] is True


def test_browser_silence_remains_no_speech(
    api_client: TestClient, session_id: str
):
    response = api_client.post(
        f"/api/v1/sessions/{session_id}/voice?debug=true",
        files={
            "audio": (
                "silence.webm",
                browser_webm_opus_bytes(speech=False),
                "audio/webm;codecs=opus",
            )
        },
    )
    payload = response.json()
    assert payload["status"] == "NO_SPEECH_DETECTED"
    assert payload["debug"]["decode_success"] is True
    assert payload["debug"]["failure_reason"] == "NO_SPEECH_DETECTED"


def test_corrupt_browser_container_is_not_reported_as_no_speech(
    api_client: TestClient, session_id: str
):
    response = api_client.post(
        f"/api/v1/sessions/{session_id}/voice?debug=true",
        files={
            "audio": (
                "broken.webm",
                b"\x1aE\xdf\xa3" + b"broken-browser-audio",
                "audio/webm;codecs=opus",
            )
        },
    )
    payload = response.json()
    assert payload["status"] == "CORRUPTED_AUDIO"
    assert payload["status"] != "NO_SPEECH_DETECTED"
    assert payload["debug"]["decode_success"] is False
    assert payload["debug"]["failure_reason"] == "CORRUPTED_AUDIO"


def test_empty_and_short_uploads_have_explicit_errors(
    api_client: TestClient, session_id: str
):
    empty = api_client.post(
        f"/api/v1/sessions/{session_id}/voice",
        files={"audio": ("empty.webm", b"", "audio/webm;codecs=opus")},
    )
    assert empty.status_code == 400
    assert empty.json()["error"]["code"] == "EMPTY_AUDIO"

    short = api_client.post(
        f"/api/v1/sessions/{session_id}/voice",
        files={
            "audio": (
                "short.webm",
                browser_webm_opus_bytes(seconds=0.1),
                "audio/webm;codecs=opus",
            )
        },
    )
    assert short.status_code == 200
    assert short.json()["status"] == "AUDIO_TOO_SHORT"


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
