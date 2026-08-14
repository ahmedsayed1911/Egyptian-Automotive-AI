"""Application orchestration that delegates diagnosis to the existing engines."""

from __future__ import annotations

import importlib.util
import platform
import time
from pathlib import Path

from src.diagnostic.engine import DiagnosticEngine
from src.voice.pipeline import VoicePipeline

from .audio_upload import ValidatedAudioUpload
from .config import ApiConfig
from .errors import ApiError
from .metrics import AppMetrics
from .schemas import DiagnosticResponse, VoiceErrorResponse, VoiceResponse
from .serializers import decision_response
from .store import AudioArtifactStore, InMemorySessionStore


class DiagnosticService:
    def __init__(
        self,
        engine: DiagnosticEngine,
        sessions: InMemorySessionStore,
        metrics: AppMetrics,
    ) -> None:
        self.engine = engine
        self.sessions = sessions
        self.metrics = metrics

    def chat(self, session_id: str, message: str, *, debug: bool) -> DiagnosticResponse:
        started = time.perf_counter()
        try:
            with self.sessions.guard(session_id):
                decision = self.engine.process(session_id, message)
            self.metrics.increment("diagnostic_turns")
            return decision_response(decision, include_debug=debug)
        except ApiError:
            self.metrics.increment("diagnostic_errors")
            raise
        finally:
            self.metrics.observe("diagnostic_ms", (time.perf_counter() - started) * 1000)

    def update_vehicle(self, session_id: str, values: dict[str, str | None]) -> None:
        with self.sessions.guard(session_id):
            vehicle = self.engine.get_session(session_id).vehicle
            for key, value in values.items():
                setattr(vehicle, key, value or "")


class VoiceService:
    def __init__(
        self,
        pipeline: VoicePipeline,
        sessions: InMemorySessionStore,
        audio_artifacts: AudioArtifactStore,
        metrics: AppMetrics,
        config: ApiConfig,
    ) -> None:
        self.pipeline = pipeline
        self.sessions = sessions
        self.audio_artifacts = audio_artifacts
        self.metrics = metrics
        self.config = config

    def process(
        self,
        session_id: str,
        upload: ValidatedAudioUpload,
        *,
        synthesize: bool,
        debug: bool,
    ) -> VoiceResponse:
        started = time.perf_counter()
        synthesize = synthesize and self.config.voice_tts_enabled
        token = ""
        output_path: Path | None = None
        if synthesize:
            provider = self.pipeline.config.tts_provider.lower()
            suffix = ".mp3" if provider in {"edge", "edge-tts"} else ".wav"
            token, output_path = self.audio_artifacts.reserve(suffix)
        try:
            with self.sessions.guard(session_id):
                result = self.pipeline.process_audio(
                    upload.path,
                    session_id,
                    output_path,
                    synthesize=synthesize,
                )
            self.metrics.increment("voice_turns")
            transcript = result.transcript
            response_audio_url = None
            response_audio_expires_in = None
            if (
                token
                and output_path is not None
                and result.tts is not None
                and result.tts.success
                and output_path.is_file()
            ):
                media_type = "audio/mpeg" if output_path.suffix == ".mp3" else "audio/wav"
                self.audio_artifacts.commit(token, output_path, media_type)
                response_audio_url = f"/api/v1/audio/{token}"
                response_audio_expires_in = self.config.audio_reference_ttl_seconds
            elif token and output_path is not None:
                self.audio_artifacts.discard(token, output_path)

            error = None
            if result.error is not None:
                error = VoiceErrorResponse(
                    code=result.error.code,
                    message=result.error.message,
                    retryable=result.error.retryable,
                )
                self.metrics.increment("voice_errors")
            elif result.tts is not None and result.tts.error is not None:
                error = VoiceErrorResponse(
                    code=result.tts.error.code,
                    message=result.tts.error.message,
                    retryable=result.tts.error.retryable,
                )
                self.metrics.increment("tts_errors")
            voice_debug = None
            if debug:
                decoded = result.audio
                voice_debug = {
                    "upload": upload.debug_dict(),
                    "decode_success": decoded is not None,
                    "decoded_audio": ({
                        "container_format": decoded.container_format,
                        "codec_name": decoded.codec_name,
                        "original_sample_rate": decoded.original_sample_rate,
                        "original_channels": decoded.original_channels,
                        "sample_rate": decoded.sample_rate,
                        "channels": decoded.channels,
                        "duration_seconds": round(
                            decoded.duration_seconds, 4),
                        "rms": round(decoded.rms, 6),
                        "peak": round(decoded.peak, 6),
                    } if decoded is not None else None),
                    "vad": result.vad.to_dict() if result.vad else None,
                    "transcript": {
                        "length": len(transcript.original_transcript),
                        "confidence": transcript.transcript_confidence,
                        "language": transcript.language,
                    } if transcript else None,
                    "failure_reason": result.error.code if result.error else None,
                    "latencies_ms": {
                        key: round(value, 3)
                        for key, value in result.latencies_ms.items()
                    },
                }
            return VoiceResponse(
                status=result.status,
                session_id=session_id,
                original_transcript=(transcript.original_transcript if transcript else ""),
                normalized_transcript=(transcript.normalized_transcript if transcript else ""),
                transcript_confidence=(transcript.transcript_confidence if transcript else None),
                decision=(
                    decision_response(result.decision, include_debug=debug)
                    if result.decision is not None
                    else None
                ),
                response_audio_url=response_audio_url,
                response_audio_expires_in=response_audio_expires_in,
                error=error,
                debug=voice_debug,
            )
        except ApiError:
            if token and output_path is not None:
                self.audio_artifacts.discard(token, output_path)
            self.metrics.increment("voice_errors")
            raise
        finally:
            self.metrics.observe("voice_ms", (time.perf_counter() - started) * 1000)


def component_status(
    engine: DiagnosticEngine | None,
    pipeline: VoicePipeline | None,
    startup_error: str,
) -> dict[str, dict[str, str]]:
    core_available = bool(engine is not None and engine.view.entries)
    components: dict[str, dict[str, str]] = {
        "api": {"status": "available", "detail": "HTTP boundary is running."},
        "core": {
            "status": "available" if core_available else "unavailable",
            "detail": (
                f"Diagnostic knowledge loaded ({len(engine.view.entries)} entries)."
                if core_available and engine is not None
                else startup_error or "Diagnostic knowledge is unavailable."
            ),
        },
        "index": {
            "status": "available" if engine is not None else "unavailable",
            "detail": (
                engine.index_reason or "Retrieval index loaded."
                if engine is not None
                else "Retrieval index is unavailable."
            ),
        },
    }
    stt_available = (
        pipeline is not None
        and importlib.util.find_spec("av") is not None
        and importlib.util.find_spec("faster_whisper") is not None
    )
    components["stt"] = {
        "status": "available" if stt_available else "degraded",
        "detail": (
            "Voice decoder and lazy local STT provider are installed."
            if stt_available
            else "Voice transcription is unavailable; text input remains available."
        ),
    }
    if pipeline is None or not pipeline.config.enable_tts:
        tts_available = False
        detail = "Speech output is disabled; text responses remain available."
    elif pipeline.config.tts_provider.lower() in {"system", "windows", "sapi"}:
        tts_available = platform.system() == "Windows"
        detail = (
            "Windows System.Speech is configured."
            if tts_available
            else "System.Speech is Windows-only; configure pyttsx3 or edge-tts."
        )
    else:
        module = "edge_tts" if "edge" in pipeline.config.tts_provider else "pyttsx3"
        tts_available = importlib.util.find_spec(module) is not None
        detail = (
            f"{pipeline.config.tts_provider} is configured."
            if tts_available
            else f"{pipeline.config.tts_provider} is not installed."
        )
    components["tts"] = {
        "status": "available" if tts_available else "degraded",
        "detail": detail,
    }
    return components
