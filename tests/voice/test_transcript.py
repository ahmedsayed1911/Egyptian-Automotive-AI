from __future__ import annotations

import pytest

from src.voice.automotive_terms import AutomotiveVocabulary
from src.voice.confidence import calculate_transcript_confidence, confidence_band
from src.voice.schemas import TranscriptResult, TranscriptSegment
from src.voice.transcript import AutomotiveTranscriptNormalizer


@pytest.mark.parametrize(("raw", "expected"), [
    ("الدينمو مش بيشحن", "الدينامو مش بيشحن"),
    ("سير الكتينة قطع", "سير الكاتينة قطع"),
    ("الكويلز فيها مشكلة", "الكويلات فيها مشكلة"),
    ("اي بي اس منورة", "ABS منورة"),
    ("ار بي ام بيعلى", "RPM بيعلي"),
    ("تشيك انجن منورة", "Check Engine منورة"),
])
def test_known_automotive_corrections(raw, expected):
    normalized, corrections = AutomotiveVocabulary().normalize(raw)
    assert normalized == expected
    assert corrections
    assert all(c.reason == "known automotive alias" for c in corrections)


def test_map_is_not_corrected_without_automotive_context():
    normalized, corrections = AutomotiveVocabulary().normalize("ماب نروح بكرة")
    assert normalized == "ماب نروح بكرة"
    assert corrections == []


@pytest.mark.parametrize("text", [
    "مفيش ريحة بنزين", "مش عارف", "لا لمبة الزيت مش منورة",
])
def test_normalization_preserves_negation(text):
    normalized, _ = AutomotiveVocabulary().normalize(text)
    for negator in ("مفيش", "مش", "لا"):
        if negator in text:
            assert negator in normalized


def test_original_and_normalized_transcripts_are_both_retained():
    result = AutomotiveTranscriptNormalizer().normalize(
        TranscriptResult("الدينمو مش بيشحن"))
    assert result.original_transcript == "الدينمو مش بيشحن"
    assert result.normalized_transcript == "الدينامو مش بيشحن"
    assert result.corrections[0].source == "الدينمو"
    assert result.corrections[0].target == "الدينامو"
    assert "part:alternator" in result.automotive_concepts


def test_stt_separated_egyptian_negation_is_joined_without_losing_meaning():
    result = AutomotiveTranscriptNormalizer().normalize(
        TranscriptResult("العربية ما بتدورش"))
    assert result.normalized_transcript == "العربية مابتدورش"
    assert result.corrections[0].reason == "Egyptian negation spacing from STT"


def test_known_fuel_smell_stt_confusion_is_safety_corrected():
    result = AutomotiveTranscriptNormalizer().normalize(
        TranscriptResult("العربية بتنتش وفي راحة بنزين قوية"))
    assert "ريحة بنزين" in result.normalized_transcript
    assert result.corrections[0].reason == "safety-critical STT variant"


@pytest.mark.parametrize(("text", "concept"), [
    ("العربية محتاجة بوجيهات", "part:spark_plugs"),
    ("الكويلات فيها مشكلة", "part:ignition_coil"),
    ("الدينامو مش بيشحن", "part:alternator"),
    ("الردياتير بيسرب", "part:radiator"),
    ("حساس الأكسجين بايظ", "part:oxygen_sensor"),
    ("ABS نورت", "part:abs"),
])
def test_vocabulary_reuses_existing_alias_ontology(text, concept):
    result = AutomotiveTranscriptNormalizer().normalize(TranscriptResult(text))
    assert concept in result.automotive_concepts


def test_code_switching_survives_normalization():
    result = AutomotiveTranscriptNormalizer().normalize(TranscriptResult(
        "Check Engine منورة والعربية عاملة misfire والـ RPM بيعلى"))
    assert "Check Engine" in result.normalized_transcript
    assert "misfire" in result.normalized_transcript
    assert "RPM" in result.normalized_transcript


def test_transmission_knock_does_not_become_engine_knock():
    result = AutomotiveTranscriptNormalizer().normalize(
        TranscriptResult("الفتيس بيخبط في النقلات"))
    assert "part:transmission" in result.automotive_concepts
    assert "engine_knock" not in result.automotive_concepts


def test_confidence_is_stt_metadata_not_diagnostic():
    result = TranscriptResult("العربية بتنتش", segments=[
        TranscriptSegment(0, 1, "العربية بتنتش", confidence=0.7),
        TranscriptSegment(1, 2, "جدا", confidence=0.9),
    ])
    assert calculate_transcript_confidence(result) == pytest.approx(0.8)
    assert confidence_band(0.8) == "high"
    assert confidence_band(0.6) == "medium"
    assert confidence_band(0.2) == "low"
