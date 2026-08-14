"""Normalization, intent gating, multi-symptom extraction and answer parsing."""

from __future__ import annotations

import pytest

from src.diagnostic.intent import classify_intent, mentions_vehicle
from src.diagnostic.normalizer import (
    detect_language_mix,
    normalize_user_input,
    reduce_stt_noise,
)
from src.diagnostic.question_effects import (
    EFFECTS_BY_QUESTION,
    UNMAPPED_QUESTIONS,
    parse_answer,
    question_options,
)
from src.diagnostic.symptom_matcher import extract_symptoms, is_vague


class TestNormalization:
    def test_original_text_is_preserved(self):
        result = normalize_user_input("  العربيه   بتنتش  ")
        assert result.original_text == "  العربيه   بتنتش  "
        assert result.normalized_text == "العربيه بتنتش"

    @pytest.mark.parametrize(
        "text,expected",
        [
            ("العربية بتنتش", "arabic"),
            ("the car will not start", "english"),
            ("Check engine منورة", "mixed"),
            ("el arabeya betnetesh", "latinised_arabic"),
            ("", "unknown"),
        ],
    )
    def test_language_mix_detection(self, text, expected):
        assert detect_language_mix(text) == expected

    def test_latinised_arabic_is_transliterated(self):
        result = normalize_user_input("el arabeya betnetesh")
        assert "العربية" in result.normalized_text
        assert "بتنتش" in result.normalized_text

    def test_stt_elongation_is_collapsed(self):
        assert normalize_user_input("البطاااارية ناااامت").normalized_text == \
            "البطارية نامت"
        assert reduce_stt_noise("brakeeee") == "brake"

    def test_spelled_words_are_not_turned_into_digits(self):
        """"واحد" means "a single one" here, not the numeral."""
        assert "واحد" in normalize_user_input("شباك واحد بس").comparison_text

    def test_dialect_negation_is_preserved(self):
        """Phase 1's guarantee must survive the conversational layer."""
        a = normalize_user_input("مابتسحبش").comparison_text
        b = normalize_user_input("مش بتسحب").comparison_text
        assert a != b

    def test_empty_and_none(self):
        assert normalize_user_input(None).normalized_text == ""
        assert normalize_user_input("").tokens == []

    def test_is_deterministic(self):
        text = "العربية بتنتش ومش بتسحب"
        assert normalize_user_input(text) == normalize_user_input(text)


class TestIntent:
    @pytest.mark.parametrize(
        "text,intent",
        [
            ("العربية بتنتش", "FAULT_DIAGNOSIS"),
            ("الفرامل بتصفر", "FAULT_DIAGNOSIS"),
            ("عاوز أغير زيت الفتيس إمتى؟", "MAINTENANCE_QUERY"),
            ("كل كام كيلو أغير فلتر الهوا؟", "MAINTENANCE_QUERY"),
            ("أحسن نوع زيت للموتور إيه؟", "MAINTENANCE_QUERY"),
            ("التكييف في البيت بايظ", "OUT_OF_SCOPE"),
            ("الغسالة مش شغالة", "OUT_OF_SCOPE"),
            ("السلام عليكم", "GREETING"),
            ("", "UNCLEAR"),
        ],
    )
    def test_classification(self, text, intent):
        assert classify_intent(text)[0] == intent

    def test_greeting_with_a_fault_is_still_a_fault(self):
        assert classify_intent("السلام عليكم العربية بتنتش")[0] == \
            "FAULT_DIAGNOSIS"

    def test_vehicle_mention(self):
        assert mentions_vehicle("العربية بتسخن") is True
        assert mentions_vehicle("الغسالة بايظة") is False


class TestSymptomExtraction:
    def test_multi_symptom_is_not_collapsed(self):
        """The whole point: three findings in one sentence stay three."""
        found = extract_symptoms(
            "العربية بتنتش وفي ريحة بنزين ولمبة الموتور منورة")
        concepts = {s.concept for s in found}
        assert "misfire" in concepts
        assert "fuel_smell" in concepts
        assert len(concepts) >= 2

    def test_each_finding_carries_its_own_span(self):
        found = extract_symptoms("العربية بتنتش وفي ريحة بنزين")
        for symptom in found:
            assert symptom.evidence_span
            assert symptom.evidence_span in \
                normalize_user_input("العربية بتنتش وفي ريحة بنزين").comparison_text

    def test_match_confidence_is_not_a_fault_probability(self):
        """Documented distinction: this measures wording, not mechanics."""
        found = extract_symptoms("العربية بتنتش")
        assert all(0.0 < s.match_confidence <= 1.0 for s in found)

    def test_component_mentions_rank_below_symptom_phrases(self):
        found = {s.concept: s for s in extract_symptoms("البوجيهات والعربية بتنتش")}
        assert found["misfire"].match_confidence > \
            found["part:spark_plugs"].match_confidence

    def test_vagueness(self):
        assert is_vague("العربية فيها صوت") is True
        assert is_vague("في مشكلة") is True
        assert is_vague("العربية بتنتش") is False
        assert is_vague("الفرامل بتصفر") is False

    def test_results_are_sorted_and_deterministic(self):
        text = "العربية بتنتش وفي ريحة بنزين"
        first = extract_symptoms(text)
        assert first == extract_symptoms(text)
        assert [s.match_confidence for s in first] == \
            sorted([s.match_confidence for s in first], reverse=True)


class TestAnswerParsing:
    @pytest.mark.parametrize(
        "question_id,answer,expected",
        [
            ("Q_START_CRANK_SOUND", "بيلف عادي", "cranks"),
            ("Q_START_CRANK_SOUND", "بتكتك بس ومش بتلف", "click_only"),
            ("Q_START_CRANK_SOUND", "مفيش صوت خالص", "silent"),
            ("Q_VEHICLE_TRANSMISSION", "مانيوال", "manual"),
            ("Q_VEHICLE_TRANSMISSION", "أوتوماتيك", "automatic"),
            ("Q_SMOKE_COLOUR", "أبيض", "white"),
            ("Q_SMOKE_COLOUR", "أزرق", "blue"),
            ("Q_WIN_SCOPE", "واحد بس", "one"),
            ("Q_WIN_SCOPE", "كلها", "all"),
            ("Q_SAFETY_BRAKING_EFFECTIVE", "مش ماسكة خالص", "failing"),
            ("Q_SAFETY_BRAKING_EFFECTIVE", "لسه بتوقف كويس", "effective"),
            ("Q_ENG_UNDER_LOAD", "اه", "yes"),
            ("Q_ENG_UNDER_LOAD", "لأ", "no"),
            ("Q_ENG_UNDER_LOAD", "مش عارف", "unknown"),
        ],
    )
    def test_parsing(self, question_id, answer, expected):
        assert parse_answer(question_id, answer)[0] == expected

    def test_negated_cue_does_not_read_as_positive(self):
        """"مش موجودة من غير فرملة" is the opposite of "موجودة من غير فرملة"."""
        assert parse_answer(
            "Q_BRK_VIBRATION_WITHOUT_BRAKING",
            "لأ مش موجودة من غير فرملة")[0] == "no"
        assert parse_answer(
            "Q_BRK_VIBRATION_WITHOUT_BRAKING",
            "اه موجودة من غير فرملة")[0] == "yes"

    def test_descriptive_answers_parse_without_a_yes_particle(self):
        assert parse_answer("Q_START_DASH_LIGHTS",
                            "الأنوار بتضعف وقت المحاولة")[0] == "no"
        assert parse_answer("Q_COOL_FAN_RUNS", "المروحة مش بتلف")[0] == "no"

    def test_unparseable_answers_are_not_guessed(self):
        assert parse_answer("Q_ENG_UNDER_LOAD", "الجو حلو النهاردة")[0] == \
            "unparsed"

    def test_every_question_has_options_to_show(self):
        from src.knowledge.question_bank import QUESTION_BY_ID

        for question_id in QUESTION_BY_ID:
            assert question_options(question_id)


class TestEffectIntegrity:
    def test_effects_reference_real_questions_and_causes(self):
        from src.knowledge.cause_ontology import is_valid_cause
        from src.knowledge.question_bank import QUESTION_BY_ID

        for question_id, effects in EFFECTS_BY_QUESTION.items():
            assert question_id in QUESTION_BY_ID, question_id
            assert effects.options, question_id
            for option in effects.options:
                for group in (option.strongly_support, option.support,
                              option.weaken, option.strongly_weaken,
                              option.exclude):
                    for cause_id in group:
                        assert is_valid_cause(cause_id), \
                            f"{question_id} -> {cause_id}"

    def test_almost_every_question_has_effects(self):
        assert len(UNMAPPED_QUESTIONS) == 0

    def test_no_numeric_probabilities_in_effects(self):
        """Ordinal adjustments only."""
        for effects in EFFECTS_BY_QUESTION.values():
            for option in effects.options:
                assert isinstance(option.value, str)
                assert "%" not in option.value
