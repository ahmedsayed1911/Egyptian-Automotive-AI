"""Deterministic, non-destructive audio decoding and normalization."""

from __future__ import annotations

import math
import wave
from pathlib import Path

import numpy as np

from .config import VoiceConfig
from .schemas import AudioMetadata, NormalizedAudio, VoiceProcessingError


def _float_samples(array: np.ndarray) -> np.ndarray:
    if np.issubdtype(array.dtype, np.floating):
        return np.asarray(array, dtype=np.float32)
    if np.issubdtype(array.dtype, np.signedinteger):
        scale = float(max(abs(np.iinfo(array.dtype).min), np.iinfo(array.dtype).max))
        return np.asarray(array, dtype=np.float32) / scale
    if np.issubdtype(array.dtype, np.unsignedinteger):
        info = np.iinfo(array.dtype)
        midpoint = (info.max + 1) / 2.0
        return (np.asarray(array, dtype=np.float32) - midpoint) / midpoint
    return np.asarray(array, dtype=np.float32)


class AudioProcessor:
    """Decode supported file and browser containers to mono 16 kHz audio.

    PyAV supplies the codec abstraction.  The source file is opened read-only;
    preprocessing never overwrites or copies it unless debug persistence is
    explicitly enabled by the caller.
    """

    def __init__(self, config: VoiceConfig | None = None):
        self.config = config or VoiceConfig()

    def load(self, audio_path: str | Path) -> NormalizedAudio:
        path = Path(audio_path)
        if not path.exists() or not path.is_file():
            raise VoiceProcessingError(
                "AUDIO_FILE_NOT_FOUND", f"Audio file not found: {path}")
        if path.suffix.lower() not in self.config.supported_formats:
            raise VoiceProcessingError(
                "UNSUPPORTED_AUDIO_FORMAT",
                f"Unsupported audio format {path.suffix or '<none>'}; "
                f"supported: {', '.join(self.config.supported_formats)}")

        try:
            import av
        except ImportError as exc:
            raise VoiceProcessingError(
                "AUDIO_BACKEND_UNAVAILABLE",
                "PyAV is required for audio decoding. Install requirements-voice.txt.") from exc

        chunks: list[np.ndarray] = []
        original_rate = 0
        original_channels = 0
        container_name = path.suffix.lower().lstrip(".")
        codec_name = ""
        try:
            with av.open(str(path), mode="r") as container:
                streams = [s for s in container.streams if s.type == "audio"]
                if not streams:
                    raise VoiceProcessingError(
                        "CORRUPTED_AUDIO", "The file contains no audio stream.")
                stream = streams[0]
                codec_name = str(stream.codec_context.name or "")
                original_rate = int(stream.codec_context.sample_rate or 0)
                original_channels = int(stream.codec_context.channels or 0)
                container_name = str(container.format.name or container_name)
                resampler = av.audio.resampler.AudioResampler(
                    format="flt", layout="mono",
                    rate=self.config.target_sample_rate)
                for frame in container.decode(stream):
                    if not original_rate:
                        original_rate = int(frame.sample_rate or 0)
                    if not original_channels:
                        original_channels = len(frame.layout.channels)
                    for converted in resampler.resample(frame):
                        data = _float_samples(converted.to_ndarray())
                        chunks.append(data.reshape(-1))
                for converted in resampler.resample(None):
                    data = _float_samples(converted.to_ndarray())
                    chunks.append(data.reshape(-1))
        except VoiceProcessingError:
            raise
        except Exception as exc:
            raise VoiceProcessingError(
                "CORRUPTED_AUDIO", f"Audio could not be decoded: {exc}") from exc

        if not chunks:
            raise VoiceProcessingError(
                "EMPTY_AUDIO", "The audio stream contains no decoded samples.")
        samples = np.concatenate(chunks).astype(np.float32, copy=False)
        if not np.all(np.isfinite(samples)):
            samples = np.nan_to_num(samples, nan=0.0, posinf=1.0, neginf=-1.0)
        samples = np.clip(samples, -1.0, 1.0)

        duration = len(samples) / float(self.config.target_sample_rate)
        if duration > self.config.max_audio_seconds:
            raise VoiceProcessingError(
                "AUDIO_TOO_LONG",
                f"Audio is {duration:.1f}s; maximum is "
                f"{self.config.max_audio_seconds:.1f}s.",
                details={"duration_seconds": duration})

        peak = float(np.max(np.abs(samples))) if len(samples) else 0.0
        # Moderate peak normalization only.  Never amplify digital silence and
        # cap gain so quiet background noise is not turned into fake speech.
        if 1e-5 < peak < self.config.peak_target:
            gain = min(self.config.max_normalization_gain,
                       self.config.peak_target / peak)
            samples = np.clip(samples * gain, -1.0, 1.0).astype(np.float32)
            peak = float(np.max(np.abs(samples)))
        rms = float(math.sqrt(float(np.mean(samples * samples)))) if len(samples) else 0.0
        metadata = AudioMetadata(
            source_path=str(path.resolve()),
            container_format=container_name,
            original_sample_rate=original_rate,
            original_channels=original_channels,
            sample_rate=self.config.target_sample_rate,
            channels=1,
            duration_seconds=duration,
            sample_count=len(samples),
            peak=peak,
            rms=rms,
            codec_name=codec_name,
        )
        return NormalizedAudio(samples=samples, metadata=metadata)

    @staticmethod
    def save_wav(audio: NormalizedAudio, output_path: str | Path) -> Path:
        """Write normalized PCM only when a caller explicitly requests it."""
        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        pcm = (np.clip(audio.samples, -1.0, 1.0) * 32767.0).astype("<i2")
        with wave.open(str(path), "wb") as handle:
            handle.setnchannels(1)
            handle.setsampwidth(2)
            handle.setframerate(audio.metadata.sample_rate)
            handle.writeframes(pcm.tobytes())
        return path


class MicrophoneSource:
    """Future microphone abstraction; no recording dependency is mandatory."""

    def record(self, duration_seconds: float | None = None) -> Path:
        raise VoiceProcessingError(
            "MICROPHONE_UNAVAILABLE",
            "Microphone capture is optional in Phase 4 and no backend is configured.")


def controlled_audio_variant(audio: NormalizedAudio, variant: str,
                             seed: int = 20260814) -> NormalizedAudio:
    """Create reproducible, signal-preserving evaluation variants.

    This helper never writes a file.  It is used only when an evaluation has a
    real or synthetic source sample and does not pretend that a corpus exists.
    """
    samples = audio.samples.copy()
    key = variant.strip().lower()
    if key == "clean":
        transformed = samples
    elif key == "low_volume":
        transformed = samples * 0.30
    elif key in {"low_background_noise", "moderate_background_noise"}:
        rng = np.random.default_rng(seed)
        signal_rms = float(np.sqrt(np.mean(samples * samples))) or 1e-4
        snr_db = 30.0 if key == "low_background_noise" else 20.0
        noise_rms = signal_rms / (10 ** (snr_db / 20.0))
        noise = rng.normal(0.0, noise_rms, len(samples)).astype(np.float32)
        transformed = samples + noise
    else:
        raise VoiceProcessingError(
            "UNKNOWN_AUDIO_VARIANT", f"Unknown controlled variant: {variant}")
    transformed = np.clip(transformed, -1.0, 1.0).astype(np.float32)
    peak = float(np.max(np.abs(transformed))) if len(transformed) else 0.0
    rms = float(np.sqrt(np.mean(transformed * transformed))) if len(transformed) else 0.0
    meta = AudioMetadata(
        source_path=audio.metadata.source_path,
        container_format=audio.metadata.container_format,
        original_sample_rate=audio.metadata.original_sample_rate,
        original_channels=audio.metadata.original_channels,
        sample_rate=audio.metadata.sample_rate,
        channels=audio.metadata.channels,
        duration_seconds=audio.metadata.duration_seconds,
        sample_count=len(transformed), peak=peak, rms=rms,
        codec_name=audio.metadata.codec_name)
    return NormalizedAudio(transformed, meta)
