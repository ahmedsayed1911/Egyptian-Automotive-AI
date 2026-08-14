"""Pluggable speech-to-text providers."""

from __future__ import annotations

import math
from abc import ABC, abstractmethod
from typing import Iterable

from .config import VoiceConfig
from .schemas import (
    NormalizedAudio,
    TranscriptResult,
    TranscriptSegment,
    UncertainTerm,
    VoiceProcessingError,
)


AUTOMOTIVE_PROMPT_TERMS: tuple[str, ...] = (
    "بوجيهات", "كويلات", "دينامو", "مارش", "كاتينة", "ردياتير",
    "ثرموستات", "طلمبة بنزين", "رشاشات", "فتيس", "دبرياج", "طنابير",
    "تيل فرامل", "دركسيون", "عفشة", "شكمان", "حساس كرنك",
    "MAF", "MAP", "ABS", "RPM", "Check Engine",
    "أيوه", "لا", "مش عارف",
)


class SpeechToTextProvider(ABC):
    """Provider boundary; no Whisper-specific object escapes this interface."""

    name = "abstract"

    @abstractmethod
    def transcribe(self, audio: NormalizedAudio) -> TranscriptResult:
        raise NotImplementedError


class FasterWhisperProvider(SpeechToTextProvider):
    name = "faster-whisper"

    def __init__(self, config: VoiceConfig | None = None):
        self.config = config or VoiceConfig()
        self._model = None
        self._actual_device = self.config.device
        self._actual_compute_type = self.config.compute_type

    def _load_model(self):
        if self._model is not None:
            return self._model
        try:
            from faster_whisper import WhisperModel
        except ImportError as exc:
            raise VoiceProcessingError(
                "STT_UNAVAILABLE",
                "faster-whisper is not installed. Install requirements-voice.txt.",
                retryable=False) from exc
        try:
            self._model = WhisperModel(
                self.config.stt_model, device=self.config.device,
                compute_type=self.config.compute_type)
        except Exception as first_exc:
            # A CUDA runtime can be visible yet unusable by CTranslate2.  The
            # voice path must remain available through a real CPU fallback.
            if self.config.device == "cuda":
                try:
                    self._model = WhisperModel(
                        self.config.stt_model, device="cpu", compute_type="int8")
                    self._actual_device = "cpu"
                    self._actual_compute_type = "int8"
                except Exception as fallback_exc:
                    raise VoiceProcessingError(
                        "STT_MODEL_UNAVAILABLE",
                        f"Could not load STT model {self.config.stt_model!r} on "
                        f"CUDA or CPU fallback: {fallback_exc}", retryable=True,
                        details={"cuda_error": str(first_exc)}) from fallback_exc
            else:
                raise VoiceProcessingError(
                    "STT_MODEL_UNAVAILABLE",
                    f"Could not load STT model {self.config.stt_model!r} on "
                    f"{self.config.device}/{self.config.compute_type}: {first_exc}",
                    retryable=True) from first_exc
        return self._model

    def transcribe(self, audio: NormalizedAudio) -> TranscriptResult:
        model = self._load_model()
        prompt = "، ".join(AUTOMOTIVE_PROMPT_TERMS)
        try:
            generated, info = model.transcribe(
                audio.samples,
                language=self.config.language_hint,
                beam_size=self.config.beam_size,
                word_timestamps=True,
                vad_filter=False,
                condition_on_previous_text=False,
                initial_prompt=prompt,
            )
            segments = []
            uncertain: list[UncertainTerm] = []
            texts: list[str] = []
            word_confidences: list[float] = []
            for segment in generated:
                text = str(segment.text or "").strip()
                if text:
                    texts.append(text)
                words = list(segment.words or [])
                probabilities = [float(w.probability) for w in words
                                 if w.probability is not None]
                word_confidences.extend(probabilities)
                confidence = (sum(probabilities) / len(probabilities)
                              if probabilities else
                              math.exp(float(segment.avg_logprob)))
                segments.append(TranscriptSegment(
                    start=float(segment.start), end=float(segment.end),
                    text=text, confidence=max(0.0, min(1.0, confidence)),
                    avg_logprob=float(segment.avg_logprob),
                    no_speech_probability=float(segment.no_speech_prob),
                ))
                for word in words:
                    probability = (float(word.probability)
                                   if word.probability is not None else None)
                    if (probability is not None and probability
                            < self.config.word_confidence_threshold):
                        uncertain.append(UncertainTerm(
                            text=str(word.word or "").strip(),
                            confidence=probability,
                            start=float(word.start), end=float(word.end),
                        ))
        except VoiceProcessingError:
            raise
        except Exception as exc:
            raise VoiceProcessingError(
                "VOICE_TRANSCRIPTION_FAILED",
                f"Speech transcription failed: {exc}", retryable=True) from exc

        transcript = " ".join(texts).strip()
        confidence = (sum(word_confidences) / len(word_confidences)
                      if word_confidences else None)
        return TranscriptResult(
            original_transcript=transcript,
            language=str(getattr(info, "language", "") or ""),
            language_probability=float(getattr(
                info, "language_probability", 0.0) or 0.0),
            duration_seconds=audio.metadata.duration_seconds,
            segments=segments,
            uncertain_terms=uncertain,
            transcript_confidence=confidence,
            provider=self.name,
            model=self.config.stt_model,
            device=f"{self._actual_device}/{self._actual_compute_type}",
        )


class StaticTranscriptProvider(SpeechToTextProvider):
    """Deterministic provider for offline tests and curated evaluations."""

    name = "static-test-provider"

    def __init__(self, result: TranscriptResult | str):
        self.result = (result if isinstance(result, TranscriptResult)
                       else TranscriptResult(str(result), provider=self.name))

    def transcribe(self, audio: NormalizedAudio) -> TranscriptResult:
        if not self.result.duration_seconds:
            self.result.duration_seconds = audio.metadata.duration_seconds
        return self.result


class FailingSpeechToTextProvider(SpeechToTextProvider):
    name = "failing-test-provider"

    def transcribe(self, audio: NormalizedAudio) -> TranscriptResult:
        raise VoiceProcessingError(
            "VOICE_TRANSCRIPTION_FAILED", "Configured STT provider failed.",
            retryable=True)


def create_stt_provider(config: VoiceConfig) -> SpeechToTextProvider:
    name = config.stt_provider.strip().lower()
    if name in {"faster-whisper", "faster_whisper", "whisper"}:
        return FasterWhisperProvider(config)
    raise VoiceProcessingError(
        "STT_UNAVAILABLE", f"Unknown STT provider: {config.stt_provider}")
