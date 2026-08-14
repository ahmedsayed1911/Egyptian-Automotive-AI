"""Automotive transcript normalization while retaining every source form."""

from __future__ import annotations

from pathlib import Path

from src.data_quality.normalize import normalize_text

from .automotive_terms import AutomotiveVocabulary
from .confidence import calculate_transcript_confidence
from .schemas import TranscriptCorrection, TranscriptResult


SHORT_ANSWER_CANONICAL: dict[str, str] = {
    "اه": "اه",
    "ايوه": "ايوه",
    "ايوة": "ايوه",
    "ايو": "ايوه",
    "يب": "ايوه",
    "لا": "لا",
    "لأ": "لا",
    "لاء": "لا",
    "مش عارف": "مش عارف",
    "معرفش": "مش عارف",
    "ماعرفش": "مش عارف",
    "ماعرافش": "مش عارف",
    "منوش عارف": "مش عارف",
}


class AutomotiveTranscriptNormalizer:
    def __init__(self, root: Path | None = None,
                 vocabulary: AutomotiveVocabulary | None = None):
        self.vocabulary = vocabulary or AutomotiveVocabulary(root)

    def normalize(self, result: TranscriptResult) -> TranscriptResult:
        raw = result.original_transcript
        normalized, corrections = self.vocabulary.normalize(raw)
        short_key = normalize_text(raw).strip()
        canonical = SHORT_ANSWER_CANONICAL.get(short_key)
        if canonical is not None and canonical != normalized:
            corrections.append(TranscriptCorrection(
                source=raw, target=canonical,
                reason="short Egyptian answer variant"))
            normalized = canonical
        result.normalized_transcript = normalized
        result.corrections = corrections
        terms, concepts = self.vocabulary.detect(
            raw, normalized, *result.alternatives)
        result.automotive_terms = terms
        result.automotive_concepts = concepts
        result.transcript_confidence = calculate_transcript_confidence(result)
        return result
