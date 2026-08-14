from __future__ import annotations

import pytest

from src.knowledge.red_flags import red_flag_ids
from src.voice.config import VoiceConfig
from src.voice.safety_terms import SafetyTermDetector
from src.voice.schemas import TranscriptResult, UncertainTerm
from src.voice.transcript import AutomotiveTranscriptNormalizer


@pytest.mark.parametrize(("positive", "negative", "flag"), [
    ("في ريحة بنزين", "مفيش ريحة بنزين", "RF_FUEL_SMELL"),
    ("الفرامل مش ماسكة", "الفرامل ماسكة", "RF_BRAKE_FAILURE"),
    ("الحرارة في الأحمر", "الحرارة مش في الأحمر", "RF_TEMP_RED_ZONE"),
    ("لمبة الزيت منورة", "لمبة الزيت مش منورة", "RF_OIL_PRESSURE_LAMP"),
    ("في نار", "مفيش نار", "RF_ACTIVE_FIRE"),
])
def test_core_red_flag_minimal_pairs(positive, negative, flag):
    assert flag in red_flag_ids(positive)
    assert flag not in red_flag_ids(negative)


@pytest.mark.parametrize(("text", "flag"), [
    ("في ريحة بنزين قوية", "RF_FUEL_SMELL"),
    ("الفرامل راحت", "RF_BRAKE_FAILURE"),
    ("الحرارة دخلت الأحمر", "RF_TEMP_RED_ZONE"),
    ("لمبة الزيت الحمرا نورت", "RF_OIL_PRESSURE_LAMP"),
    ("دخان طالع من الكبوت", "RF_ENGINE_BAY_SMOKE"),
    ("الدركسيون قفل", "RF_STEERING_LOCK"),
    ("العجلة بتتهز جامد", "RF_WHEEL_INSTABILITY"),
])
def test_voice_safety_detector_preserves_critical_terms(text, flag):
    transcript = AutomotiveTranscriptNormalizer().normalize(
        TranscriptResult(text))
    result = SafetyTermDetector().detect(transcript)
    assert flag in result.red_flags
    assert flag in result.critical_red_flags
    assert not result.clarification_required


def test_raw_red_flag_lost_by_normalization_is_injected(monkeypatch):
    transcript = TranscriptResult(
        "في ريحة بنزين", normalized_transcript="العربية بتنتش")
    result = SafetyTermDetector().detect(transcript)
    assert result.red_flags == ["RF_FUEL_SMELL"]
    assert "ريحة بنزين" in result.engine_text
    assert result.preserved_terms


def test_alternative_red_flag_is_preserved():
    transcript = TranscriptResult(
        "العربية بتنتش", normalized_transcript="العربية بتنتش",
        alternatives=["العربية بتنتش وفي ريحة بنزين"])
    result = SafetyTermDetector().detect(transcript)
    assert "RF_FUEL_SMELL" in result.red_flags
    assert "ريحة بنزين" in result.engine_text


def test_uncertain_safety_term_requires_clarification():
    transcript = AutomotiveTranscriptNormalizer().normalize(TranscriptResult(
        "العربية بتنتش وفي ريحة بنزين",
        uncertain_terms=[UncertainTerm("بنزين", confidence=0.40)]))
    # An exact critical flag is preserved rather than downgraded to a question.
    exact = SafetyTermDetector().detect(transcript)
    assert not exact.clarification_required
    assert "RF_FUEL_SMELL" in exact.critical_red_flags

    uncertain_only = AutomotiveTranscriptNormalizer().normalize(TranscriptResult(
        "العربية بتنتش وفي ريحة بنزيم",
        uncertain_terms=[UncertainTerm("بنزيم", confidence=0.40)]))
    result = SafetyTermDetector().detect(uncertain_only)
    assert result.clarification_required
    assert "بنزيم" in result.uncertain_safety_terms


def test_high_confidence_similar_term_does_not_force_clarification():
    transcript = AutomotiveTranscriptNormalizer().normalize(TranscriptResult(
        "العربية بتنتش وفي ريحة بنزيم",
        uncertain_terms=[UncertainTerm("بنزيم", confidence=0.95)]))
    result = SafetyTermDetector().detect(transcript)
    assert not result.clarification_required


@pytest.mark.parametrize(("damaged", "flag"), [
    ("لنبت زيت الحمر نورت", "RF_OIL_PRESSURE_LAMP"),
    ("الدركيون قفل", "RF_STEERING_LOCK"),
])
def test_strong_damaged_safety_cooccurrence_is_preserved(damaged, flag):
    transcript = AutomotiveTranscriptNormalizer().normalize(
        TranscriptResult(damaged))
    result = SafetyTermDetector().detect(transcript)
    assert flag in result.critical_red_flags
    assert not result.clarification_required


def test_inferred_oil_warning_respects_negation():
    transcript = AutomotiveTranscriptNormalizer().normalize(
        TranscriptResult("زيت الموتور مش منور"))
    result = SafetyTermDetector().detect(transcript)
    assert "RF_OIL_PRESSURE_LAMP" not in result.red_flags
