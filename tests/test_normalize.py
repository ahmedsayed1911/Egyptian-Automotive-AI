"""Arabic / mixed-script normalization."""

from __future__ import annotations

import pytest

from src.data_quality.normalize import (
    arabic_ratio,
    collapse_whitespace,
    comparison_key,
    has_corrupted_characters,
    is_placeholder,
    is_whitespace_only,
    jaccard,
    normalize_text,
    normalize_whitespace_only,
    token_set,
)


class TestWhitespace:
    def test_trims_and_collapses(self):
        assert normalize_whitespace_only("  العربية   بتنتش  ") == "العربية بتنتش"

    def test_whitespace_only_becomes_empty(self):
        assert normalize_whitespace_only("   ") == ""
        assert normalize_whitespace_only("\t\n ") == ""

    def test_none_and_nan(self):
        assert normalize_whitespace_only(None) == ""
        assert normalize_whitespace_only(float("nan")) == ""

    def test_detects_whitespace_only_cells(self):
        assert is_whitespace_only("   ") is True
        assert is_whitespace_only("") is False
        assert is_whitespace_only("نص") is False

    def test_collapse_whitespace_handles_newlines(self):
        assert collapse_whitespace("a\n\n b\tc") == "a b c"


class TestArabicNormalization:
    @pytest.mark.parametrize(
        "raw,expected",
        [
            ("أحمد", "احمد"),
            ("إسماعيل", "اسماعيل"),
            ("آلة", "الة"),
            ("ٱلعربية", "العربية"),
        ],
    )
    def test_alef_variants_fold(self, raw, expected):
        assert normalize_text(raw) == expected

    def test_diacritics_removed(self):
        assert normalize_text("العَرَبِيَّة") == "العربية"

    def test_tatweel_removed(self):
        assert normalize_text("كاتينــــة") == "كاتينة"

    def test_alef_maksura_folds_to_yaa(self):
        assert normalize_text("على") == "علي"

    def test_teh_marbuta_preserved_by_default(self):
        assert normalize_text("بطارية").endswith("ة")

    def test_teh_marbuta_folded_in_comparison_key(self):
        assert comparison_key("بطارية") == comparison_key("بطاريه")

    def test_arabic_digits_normalized(self):
        assert normalize_text("العربية ٣ غرف") == "العربية 3 غرف"

    def test_english_lowercased(self):
        assert normalize_text("CHECK Engine") == "check engine"

    def test_arabic_punctuation_mapped(self):
        assert normalize_text("إيه المشكلة؟") == "ايه المشكلة?"

    def test_repeated_punctuation_collapsed(self):
        assert normalize_text("العربية بتقطع!!!!!") == "العربية بتقطع!"

    def test_mixed_script_boundary_gets_a_space(self):
        assert normalize_text("العربيةcheck engine") == "العربية check engine"

    def test_bidi_marks_do_not_weld_words(self):
        assert normalize_text("في‏صوت تكتكة") == "في صوت تكتكة"

    def test_zero_width_joiner_inside_word_is_dropped(self):
        assert normalize_text("بطا‍رية") == "بطارية"

    def test_idempotent(self):
        once = normalize_text("العَرَبيّة  أبتنش  ١٢٣  CHECK!!!")
        assert normalize_text(once) == once


class TestDialectPreservation:
    """Egyptian Arabic must never be silently rewritten into MSA."""

    @pytest.mark.parametrize(
        "a,b",
        [
            ("مابتسحبش", "مش بتسحب"),
            ("ما بتسحبش", "مش بتسحب"),
            ("العربية مابتجمعش سحب", "العربية مش بتجمع سحب"),
        ],
    )
    def test_negation_variants_stay_distinct(self, a, b):
        assert comparison_key(a) != comparison_key(b)

    def test_negation_equivalence_is_opt_in_only(self):
        default = comparison_key("ما بتسحبش")
        opted_in = comparison_key("ما بتسحبش", apply_negation_equivalence=True)
        assert default != opted_in
        assert opted_in == comparison_key(
            "مابتسحبش", apply_negation_equivalence=True
        )

    def test_colloquial_verbs_survive(self):
        assert "بتنتش" in normalize_text("العربية بتنتش وأنا ماشي")


class TestHealthProbes:
    def test_detects_mojibake(self):
        assert has_corrupted_characters("Ø§ÙØ¹Ø±Ø¨ÙØ©") is True

    def test_detects_replacement_char(self):
        assert has_corrupted_characters("العربي�ة") is True

    def test_clean_arabic_is_not_corrupt(self):
        assert has_corrupted_characters("العربية بتنتش") is False

    @pytest.mark.parametrize(
        "value", ["", "   ", "-", "---", "N/A", "nan", "لا يوجد", "غير معروف", "???"]
    )
    def test_placeholders_detected(self, value):
        assert is_placeholder(value) is True

    def test_real_text_is_not_placeholder(self):
        assert is_placeholder("البطارية نامت") is False

    def test_arabic_ratio(self):
        assert arabic_ratio("العربية") == 1.0
        assert arabic_ratio("check engine") == 0.0
        assert 0.0 < arabic_ratio("العربية check") < 1.0
        assert arabic_ratio("123 !!") == 0.0


class TestTokenSimilarity:
    def test_identical_text_scores_one(self):
        assert jaccard(token_set("تيل الفرامل"), token_set("تيل الفرامل")) == 1.0

    def test_disjoint_text_scores_zero(self):
        assert jaccard(token_set("تيل الفرامل"), token_set("طلمبة البنزين")) == 0.0

    def test_empty_inputs_score_zero(self):
        assert jaccard(token_set(""), token_set("")) == 0.0
