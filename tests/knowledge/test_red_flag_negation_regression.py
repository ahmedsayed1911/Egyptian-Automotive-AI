"""Regression for the Phase 4-discovered safety negation bug."""

import pytest

from src.knowledge.red_flags import red_flag_ids


@pytest.mark.parametrize(("positive", "negative", "flag"), [
    ("في ريحة بنزين", "مفيش ريحة بنزين", "RF_FUEL_SMELL"),
    ("لمبة الزيت منورة", "لمبة الزيت مش منورة", "RF_OIL_PRESSURE_LAMP"),
    ("الحرارة في الأحمر", "الحرارة مش في الأحمر", "RF_TEMP_RED_ZONE"),
    ("في نار", "مفيش نار", "RF_ACTIVE_FIRE"),
])
def test_positive_and_negated_safety_minimal_pairs(positive, negative, flag):
    assert flag in red_flag_ids(positive)
    assert flag not in red_flag_ids(negative)


def test_negative_word_inside_danger_alias_is_not_suppressed():
    assert "RF_BRAKE_FAILURE" in red_flag_ids("الفرامل مش ماسكة")
