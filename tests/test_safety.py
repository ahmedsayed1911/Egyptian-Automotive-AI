"""Safety classification."""

from __future__ import annotations

import pandas as pd
import pytest

from src.data_quality.config import (
    COL_PROBLEM,
    SAFETY_ATTENTION,
    SAFETY_CRITICAL,
    SAFETY_NORMAL,
    SAFETY_UNKNOWN,
)
from src.data_quality.ontology import classify_symptom_family
from src.data_quality.safety import (
    CRITICAL_CATEGORIES,
    SAFETY_CATEGORIES,
    classify_safety,
    evaluate_safety,
    safety_categories,
)


class TestSafetyLevels:
    @pytest.mark.parametrize(
        "problem",
        [
            "الفرامل هربت ومابتوقفش والدواسة بتنزل للأخر",
            "العربية سخنت وطلعت ريحة شياط ودخان من الكبوت",
            "مؤشر الحرارة دخل في المنطقة الحمراء",
            "في ريحة بنزين قوية وتسريب بنزين تحت العربية",
            "الفرامل بتصفر جامد والتيل خلصان",
        ],
    )
    def test_critical_situations(self, problem):
        level, _cats, _reason = classify_safety(
            problem, symptom_family=classify_symptom_family(problem)[0]
        )
        assert level == SAFETY_CRITICAL

    @pytest.mark.parametrize(
        "problem",
        [
            "لمبة التشيك إنجن قايدة في التابلوه",
            "الشكمان بيطلع دخان أسود",
            "الفتيس بيزحلق والنقلة بتفلت",
        ],
    )
    def test_attention_situations(self, problem):
        level, _cats, _reason = classify_safety(
            problem, symptom_family=classify_symptom_family(problem)[0]
        )
        assert level in (SAFETY_ATTENTION, SAFETY_CRITICAL)

    def test_comfort_fault_is_normal(self):
        problem = "زجاج الباب مش راضي يطلع ولا ينزل خالص"
        level, _cats, _reason = classify_safety(
            problem,
            "باظت مكنة أو موتور الإزاز الكهرباء",
            "غير موتور مكنة الإزاز",
            classify_symptom_family(problem)[0],
        )
        assert level == SAFETY_NORMAL

    def test_empty_record_is_unknown_not_safe(self):
        level, _cats, _reason = classify_safety("", "", "")
        assert level == SAFETY_UNKNOWN

    def test_unrecognisable_text_is_unknown(self):
        level, _cats, _reason = classify_safety("النهاردة الجو حلو")
        assert level == SAFETY_UNKNOWN

    def test_level_is_the_maximum_over_signals(self):
        """A brake component drags a bland sentence up to critical."""
        bland, _, _ = classify_safety("في حاجة غريبة")
        with_brakes, _, _ = classify_safety("في حاجة غريبة في تيل الفرامل")
        assert bland == SAFETY_UNKNOWN
        assert with_brakes == SAFETY_CRITICAL

    def test_reason_is_populated(self):
        _level, _cats, reason = classify_safety("الفرامل هربت ومابتوقفش")
        assert reason and reason != "no safety signal"


class TestSafetyCategories:
    def test_detects_expected_categories(self):
        cats = safety_categories("الفرامل هربت ومابتوقفش وطلع دخان")
        assert "loss_of_braking" in cats
        assert "smoke" in cats

    def test_returns_sorted_unique(self):
        cats = safety_categories("الفرامل بتصفر والفرامل بتخبط")
        assert cats == sorted(set(cats))

    def test_empty_text_has_no_categories(self):
        assert safety_categories("") == []

    def test_critical_categories_are_declared_in_the_catalogue(self):
        assert CRITICAL_CATEGORIES <= set(SAFETY_CATEGORIES)


class TestFrameEvaluation:
    def test_columns_and_row_alignment(self, synthetic_frame):
        families = pd.Series(
            [classify_symptom_family(p)[0] for p in synthetic_frame[COL_PROBLEM]],
            index=synthetic_frame.index,
        )
        out = evaluate_safety(synthetic_frame, families)
        assert list(out.columns) == [
            "safety_level",
            "safety_categories",
            "safety_reason",
        ]
        assert len(out) == len(synthetic_frame)
        assert out.loc[8, "safety_level"] == SAFETY_CRITICAL
        assert out.loc[9, "safety_level"] == SAFETY_CRITICAL
        assert out.loc[10, "safety_level"] == SAFETY_NORMAL

    def test_only_four_levels_are_ever_emitted(self, synthetic_frame):
        families = pd.Series(
            [classify_symptom_family(p)[0] for p in synthetic_frame[COL_PROBLEM]],
            index=synthetic_frame.index,
        )
        out = evaluate_safety(synthetic_frame, families)
        assert set(out["safety_level"]) <= {
            SAFETY_NORMAL,
            SAFETY_ATTENTION,
            SAFETY_CRITICAL,
            SAFETY_UNKNOWN,
        }
