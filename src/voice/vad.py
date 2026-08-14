"""Conservative energy-based voice activity detection."""

from __future__ import annotations

import math

import numpy as np

from .config import VoiceConfig
from .schemas import NormalizedAudio, VADResult


class EnergyVoiceActivityDetector:
    """Trim long edge silence without aggressively cutting quiet speech."""

    def __init__(self, config: VoiceConfig | None = None):
        self.config = config or VoiceConfig()

    def detect(self, audio: NormalizedAudio) -> VADResult:
        samples = audio.samples
        rate = audio.metadata.sample_rate
        total = len(samples) / float(rate)
        if len(samples) == 0:
            return VADResult(False, 0.0, 0.0, 0.0, 0.0,
                             self.config.vad_min_threshold_dbfs, 0.0,
                             np.empty(0, dtype=np.float32))
        if not self.config.vad_enabled:
            return VADResult(True, total, total, 0.0, total, -120.0, 1.0,
                             samples.copy())

        frame_size = max(1, round(rate * self.config.vad_frame_ms / 1000))
        frame_count = math.ceil(len(samples) / frame_size)
        padded = np.pad(samples, (0, frame_count * frame_size - len(samples)))
        frames = padded.reshape(frame_count, frame_size)
        rms = np.sqrt(np.mean(frames * frames, axis=1) + 1e-12)
        dbfs = 20.0 * np.log10(rms)
        noise_floor = float(np.percentile(dbfs, 20))
        # Browser clips often contain speech from start to finish. Then the
        # lower percentile is still speech, not room noise, and adding the
        # margin can put the threshold above every frame. Bound the adaptive
        # estimate below the clip's upper energy band. Silence remains below
        # the absolute minimum threshold and is still rejected.
        speech_filled_ceiling = float(np.percentile(dbfs, 70)) - 3.0
        adaptive_threshold = min(
            noise_floor + self.config.vad_noise_margin_db,
            speech_filled_ceiling,
        )
        threshold = min(
            self.config.vad_max_threshold_dbfs,
            max(self.config.vad_min_threshold_dbfs,
                adaptive_threshold),
        )
        active = dbfs >= threshold

        min_frames = max(1, math.ceil(
            self.config.vad_min_speech_ms / self.config.vad_frame_ms))
        if not np.any(active) or int(active.sum()) < min_frames:
            return VADResult(False, 0.0, total, 0.0, 0.0, threshold, 0.0,
                             np.empty(0, dtype=np.float32))

        indices = np.flatnonzero(active)
        pad_frames = math.ceil(
            self.config.vad_padding_ms / self.config.vad_frame_ms)
        first = max(0, int(indices[0]) - pad_frames)
        last = min(frame_count, int(indices[-1]) + pad_frames + 1)
        start_sample = first * frame_size
        end_sample = min(len(samples), last * frame_size)
        trimmed = samples[start_sample:end_sample].copy()
        speech_seconds = float(active.sum() * frame_size / rate)
        return VADResult(
            speech_detected=True,
            speech_duration=min(speech_seconds, total),
            total_duration=total,
            start_seconds=start_sample / float(rate),
            end_seconds=end_sample / float(rate),
            threshold_dbfs=threshold,
            speech_ratio=min(1.0, speech_seconds / total) if total else 0.0,
            samples=trimmed,
        )
