"""End-to-end voice orchestration above the existing Phase 3 engine."""

from __future__ import annotations

import json
import tempfile
import time
import uuid
from pathlib import Path

from src.diagnostic.engine import DiagnosticEngine
from src.diagnostic.schemas import Decision

from .audio import AudioProcessor
from .config import VoiceConfig
from .safety_terms import SafetyTermDetector
from .schemas import (
    AudioMetadata,
    NormalizedAudio,
    TranscriptResult,
    TTSResult,
    VoiceError,
    VoicePipelineResult,
    VoiceProcessingError,
)
from .stt import SpeechToTextProvider, create_stt_provider
from .transcript import AutomotiveTranscriptNormalizer
from .tts import TextToSpeechProvider, create_tts_provider
from .vad import EnergyVoiceActivityDetector


class VoicePipeline:
    """Audio presentation layer with exactly one diagnostic source of truth."""

    def __init__(self, engine: DiagnosticEngine,
                 config: VoiceConfig | None = None,
                 stt: SpeechToTextProvider | None = None,
                 tts: TextToSpeechProvider | None = None,
                 root: Path | None = None):
        self.engine = engine
        self.config = config or VoiceConfig()
        self.root = root or Path.cwd()
        self.audio_processor = AudioProcessor(self.config)
        self.vad = EnergyVoiceActivityDetector(self.config)
        self.normalizer = AutomotiveTranscriptNormalizer(self.root)
        self.safety_detector = SafetyTermDetector(self.config, self.root,
                                                   self.normalizer.vocabulary)
        self._stt = stt
        self._tts = tts

    def process_audio(self, audio_path: str | Path,
                      session_id: str | None = None,
                      tts_output_path: str | Path | None = None,
                      *, synthesize: bool | None = None) -> VoicePipelineResult:
        latencies: dict[str, float] = {}
        started = time.perf_counter()
        audio: NormalizedAudio | None = None
        vad = None
        try:
            session_id = self._session(session_id)
            step = time.perf_counter()
            audio = self.audio_processor.load(audio_path)
            latencies["audio_preprocessing"] = self._ms(step)
            if audio.metadata.duration_seconds < self.config.min_audio_seconds:
                return self._error_result(
                    "AUDIO_TOO_SHORT",
                    "The recording is too short to contain a useful complaint.",
                    session_id, latencies, audio=audio.metadata,
                    retryable=True,
                    details={
                        "duration_seconds": audio.metadata.duration_seconds,
                        "minimum_seconds": self.config.min_audio_seconds,
                    }, started=started)

            step = time.perf_counter()
            vad = self.vad.detect(audio)
            latencies["vad"] = self._ms(step)
            if not vad.speech_detected:
                return self._error_result(
                    "NO_SPEECH_DETECTED",
                    "No speech was detected. Try again or use text input.",
                    session_id, latencies, audio=audio.metadata, vad=vad,
                    retryable=True, started=started)

            speech_meta = AudioMetadata(
                source_path=audio.metadata.source_path,
                container_format=audio.metadata.container_format,
                original_sample_rate=audio.metadata.original_sample_rate,
                original_channels=audio.metadata.original_channels,
                sample_rate=audio.metadata.sample_rate,
                channels=1,
                duration_seconds=len(vad.samples) / audio.metadata.sample_rate,
                sample_count=len(vad.samples),
                peak=float(abs(vad.samples).max()) if len(vad.samples) else 0.0,
                rms=float((vad.samples * vad.samples).mean() ** 0.5)
                if len(vad.samples) else 0.0,
                codec_name=audio.metadata.codec_name,
            )
            speech_audio = NormalizedAudio(vad.samples, speech_meta)
            self._debug_audio(speech_audio, session_id)

            step = time.perf_counter()
            transcript = self.stt.transcribe(speech_audio)
            latencies["stt"] = self._ms(step)
            if not transcript.original_transcript.strip():
                return self._error_result(
                    "VOICE_TRANSCRIPTION_FAILED",
                    "Speech was detected but no transcript was produced. "
                    "Try again or use text input.", session_id, latencies,
                    audio=audio.metadata, vad=vad, retryable=True,
                    started=started)
            return self._process_transcript(
                transcript, session_id, latencies, started,
                audio.metadata, vad, tts_output_path,
                synthesize=synthesize)
        except VoiceProcessingError as exc:
            return self._error_result(
                exc.error.code, exc.error.message, session_id or "", latencies,
                retryable=exc.error.retryable, details=exc.error.details,
                audio=audio.metadata if audio else None, vad=vad,
                started=started)
        except Exception as exc:  # structured boundary for normal CLI use
            return self._error_result(
                "VOICE_PIPELINE_FAILED", f"Voice processing failed: {exc}",
                session_id or "", latencies, retryable=True, started=started)

    def process_transcript(self, transcript: TranscriptResult | str,
                           session_id: str | None = None,
                           synthesize: bool | None = None,
                           tts_output_path: str | Path | None = None
                           ) -> VoicePipelineResult:
        """Offline transcript entry used by robustness evaluation and tests."""
        result = (transcript if isinstance(transcript, TranscriptResult)
                  else TranscriptResult(str(transcript), provider="text-robustness"))
        started = time.perf_counter()
        try:
            session_id = self._session(session_id)
            if synthesize is None:
                synthesize = self.config.enable_tts
            return self._process_transcript(
                result, session_id, {}, started, None, None, tts_output_path,
                synthesize=synthesize)
        except VoiceProcessingError as exc:
            return self._error_result(
                exc.error.code, exc.error.message, session_id or "", {},
                retryable=exc.error.retryable, details=exc.error.details,
                started=started)

    @property
    def stt(self) -> SpeechToTextProvider:
        if self._stt is None:
            self._stt = create_stt_provider(self.config)
        return self._stt

    @property
    def tts(self) -> TextToSpeechProvider:
        if self._tts is None:
            self._tts = create_tts_provider(self.config)
        return self._tts

    def _process_transcript(self, transcript: TranscriptResult,
                            session_id: str,
                            latencies: dict[str, float], started: float,
                            audio: AudioMetadata | None, vad,
                            tts_output_path: str | Path | None,
                            *, synthesize: bool | None = None
                            ) -> VoicePipelineResult:
        step = time.perf_counter()
        transcript = self.normalizer.normalize(transcript)
        latencies["transcript_normalization"] = self._ms(step)
        self._debug_transcript(transcript, session_id)

        step = time.perf_counter()
        safety = self.safety_detector.detect(transcript)
        latencies["voice_safety"] = self._ms(step)

        if safety.clarification_required:
            decision = Decision(
                type="SAFETY_CLARIFICATION_REQUIRED",
                message_ar=safety.clarification_message_ar,
                effective_safety="urgent",
                stop_driving=False,
                red_flags=list(safety.red_flags),
                knowledge_status="UNVALIDATED",
                session_id=session_id,
            )
            status = "SAFETY_CLARIFICATION_REQUIRED"
        else:
            step = time.perf_counter()
            decision = self.engine.process(session_id, safety.engine_text)
            latencies["diagnostic"] = self._ms(step)
            status = "OK"

        tts_result = None
        should_synthesize = (self.config.enable_tts if synthesize is None
                             else synthesize)
        if should_synthesize:
            step = time.perf_counter()
            tts_result = self._synthesize(decision.message_ar, tts_output_path)
            latencies["tts"] = self._ms(step)
        latencies["end_to_end"] = self._ms(started)
        trace = {
            "audio": audio.to_dict() if audio else None,
            "vad": vad.to_dict() if vad else None,
            "transcript": transcript.to_dict(),
            "safety_terms": safety.to_dict(),
            "diagnostic_trace_summary": {
                "type": decision.type,
                "profile_id": decision.profile_id,
                "symptom_id": decision.symptom_id,
                "effective_safety": decision.effective_safety,
                "stop_driving": decision.stop_driving,
                "red_flags": list(decision.red_flags),
                "engine_trace": decision.trace,
            },
            "tts": tts_result.to_dict() if tts_result else None,
            "latencies_ms": {k: round(v, 3) for k, v in latencies.items()},
        }
        return VoicePipelineResult(
            status=status, session_id=session_id, transcript=transcript,
            decision=decision, audio=audio, vad=vad, safety=safety,
            tts=tts_result, latencies_ms=latencies, trace=trace)

    def _synthesize(self, text: str,
                    output_path: str | Path | None) -> TTSResult:
        suffix = ".mp3" if self.config.tts_provider.lower() in {
            "edge", "edge-tts"} else ".wav"
        if output_path is None:
            handle = tempfile.NamedTemporaryFile(
                prefix="automotive-response-", suffix=suffix, delete=False)
            handle.close()
            path = Path(handle.name)
        else:
            path = Path(output_path)
        try:
            return self.tts.synthesize(text, path)
        except VoiceProcessingError as exc:
            path.unlink(missing_ok=True)
            return TTSResult(False, getattr(self._tts, "name", "unavailable"),
                             error=exc.error)
        except Exception as exc:
            path.unlink(missing_ok=True)
            return TTSResult(False, getattr(self._tts, "name", "unavailable"),
                             error=VoiceError("TTS_UNAVAILABLE", str(exc), True))

    def _session(self, session_id: str | None) -> str:
        if session_id is None:
            return self.engine.start_session()
        try:
            self.engine.get_session(session_id)
        except KeyError as exc:
            raise VoiceProcessingError(
                "UNKNOWN_SESSION", f"Unknown diagnostic session: {session_id}") from exc
        return session_id

    def _debug_audio(self, audio: NormalizedAudio, session_id: str) -> None:
        if not self.config.debug_save_audio:
            return
        directory = self.root / self.config.debug_directory
        name = f"{session_id}-{uuid.uuid4().hex[:8]}-normalized.wav"
        self.audio_processor.save_wav(audio, directory / name)

    def _debug_transcript(self, transcript: TranscriptResult,
                          session_id: str) -> None:
        if not self.config.debug_save_transcript:
            return
        directory = self.root / self.config.debug_directory
        directory.mkdir(parents=True, exist_ok=True)
        name = f"{session_id}-{uuid.uuid4().hex[:8]}-transcript.json"
        (directory / name).write_text(
            json.dumps(transcript.to_dict(), ensure_ascii=False, indent=2),
            encoding="utf-8")

    @staticmethod
    def _ms(started: float) -> float:
        return (time.perf_counter() - started) * 1000.0

    def _error_result(self, code: str, message: str, session_id: str,
                      latencies: dict[str, float], *, retryable: bool = False,
                      details: dict | None = None,
                      audio: AudioMetadata | None = None, vad=None,
                      started: float | None = None) -> VoicePipelineResult:
        if started is not None:
            latencies["end_to_end"] = self._ms(started)
        return VoicePipelineResult(
            status=code, session_id=session_id, audio=audio, vad=vad,
            error=VoiceError(code, message, retryable, details or {}),
            latencies_ms=latencies,
            trace={"error": {"code": code, "message": message},
                   "latencies_ms": latencies},
        )
