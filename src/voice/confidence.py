"""Transcript-confidence helpers, kept separate from diagnostic confidence."""

from __future__ import annotations

import math

from .schemas import TranscriptResult


def calculate_transcript_confidence(result: TranscriptResult) -> float | None:
    """Aggregate word/segment evidence into an explicitly STT-only score."""
    if result.transcript_confidence is not None:
        return max(0.0, min(1.0, result.transcript_confidence))
    segment_scores = [s.confidence for s in result.segments
                      if s.confidence is not None]
    if segment_scores:
        return max(0.0, min(1.0,
                            sum(segment_scores) / len(segment_scores)))
    log_probs = [s.avg_logprob for s in result.segments
                 if s.avg_logprob is not None]
    if log_probs:
        return max(0.0, min(1.0, math.exp(
            sum(log_probs) / len(log_probs))))
    return None


def confidence_band(value: float | None) -> str:
    if value is None:
        return "unknown"
    if value >= 0.8:
        return "high"
    if value >= 0.55:
        return "medium"
    return "low"
