"""Duplicate detection and conflict grouping."""

from __future__ import annotations

import pandas as pd

from src.data_quality.config import (
    COL_DIAGNOSIS,
    COL_PROBLEM,
    LIKELY_DATA_ERROR,
    MULTI_CAUSE_SYMPTOM,
    NO_CONFLICT,
)
from src.data_quality.duplicates import (
    add_comparison_keys,
    build_conflict_groups,
    detect_exact_duplicates,
    detect_normalized_duplicates,
    detect_problem_duplicates,
    duplicate_group_sizes,
)
from src.data_quality.ontology import classify_symptom_family

from .conftest import ELECTRICIAN, MECHANIC, record


def _families(frame: pd.DataFrame) -> pd.Series:
    return pd.Series(
        [classify_symptom_family(p)[0] for p in frame[COL_PROBLEM]],
        index=frame.index,
    )


class TestExactDuplicates:
    def test_flags_second_occurrence_only(self, synthetic_frame):
        dup = detect_exact_duplicates(synthetic_frame)
        assert dup.iloc[0] is False or not dup.iloc[0]
        assert bool(dup.iloc[1]) is True
        assert int(dup.sum()) == 1

    def test_no_duplicates_in_distinct_frame(self):
        frame = pd.DataFrame(
            [
                record("A", "مشكلة واحدة", "تشخيص", "حل", MECHANIC),
                record("B", "مشكلة اتنين", "تشخيص", "حل", MECHANIC),
            ]
        )
        assert int(detect_exact_duplicates(frame).sum()) == 0


class TestNormalizedDuplicates:
    def test_catches_diacritic_and_spacing_variants(self, synthetic_frame):
        keyed = add_comparison_keys(synthetic_frame)
        dup = detect_normalized_duplicates(keyed)
        # rows 1 and 2 both normalize onto row 0
        assert bool(dup.iloc[1]) and bool(dup.iloc[2])
        assert int(dup.sum()) == 2

    def test_superset_of_exact_duplicates(self, synthetic_frame):
        keyed = add_comparison_keys(synthetic_frame)
        exact = detect_exact_duplicates(synthetic_frame)
        norm = detect_normalized_duplicates(keyed)
        assert (norm | exact).equals(norm)

    def test_group_size_counts_all_members(self, synthetic_frame):
        keyed = add_comparison_keys(synthetic_frame)
        sizes = duplicate_group_sizes(keyed)
        assert sizes.iloc[0] == 3

    def test_dialect_variants_are_not_merged(self):
        frame = pd.DataFrame(
            [
                record("A", "العربية مابتسحبش", "تشخيص", "حل", MECHANIC),
                record("A", "العربية مش بتسحب", "تشخيص", "حل", MECHANIC),
            ]
        )
        keyed = add_comparison_keys(frame)
        assert int(detect_normalized_duplicates(keyed).sum()) == 0


class TestProblemDuplicates:
    def test_counts_occurrences_and_label_spread(self):
        frame = pd.DataFrame(
            [
                record("A", "العربية مش عايزة تدور", "البطارية نامت", "غير البطارية",
                       ELECTRICIAN),
                record("B", "العربية مش عايزة تدور", "المرش باظ", "غير المارش",
                       ELECTRICIAN),
                record("C", "الفرامل بتصفر", "تيل الفرامل اتأكل", "غير تيل الفرامل",
                       MECHANIC),
            ]
        )
        out = detect_problem_duplicates(add_comparison_keys(frame))
        assert out["problem_occurrences"].tolist() == [2, 2, 1]
        assert out["problem_distinct_diagnoses"].tolist() == [2, 2, 1]
        assert out["problem_duplicate"].tolist() == [True, True, False]


class TestConflictGroups:
    def test_multiple_plausible_causes_are_kept_as_multi_cause(self):
        frame = pd.DataFrame(
            [
                record("A", "العربية مش عايزة تدور خالص ومبتنطقش",
                       "البطارية نامت وماتت خالص", "غير البطارية", ELECTRICIAN),
                record("B", "العربية مش عايزة تدور خالص ومبتنطقش",
                       "المرش باظ ومش بيلقط دارة", "غير المارش", ELECTRICIAN),
                record("C", "العربية مش عايزة تدور خالص ومبتنطقش",
                       "الدينامو بايظ ومش بيشحن البطارية", "غير الدينامو",
                       ELECTRICIAN),
            ]
        )
        groups, per_row = build_conflict_groups(
            add_comparison_keys(frame), _families(frame)
        )
        assert len(groups) == 1
        assert groups.iloc[0]["verdict"] == MULTI_CAUSE_SYMPTOM
        assert set(per_row) == {MULTI_CAUSE_SYMPTOM}

    def test_out_of_system_diagnosis_is_a_likely_error(self):
        frame = pd.DataFrame(
            [
                record("A", "الفرامل بتصفر صفرة حادة وأنا سايق",
                       "تيل الفرامل اتأكل وخلصان", "غير تيل الفرامل", MECHANIC),
                record("B", "الفرامل بتصفر صفرة حادة وأنا سايق",
                       "طلمبة البنزين ضعفت وبتموت", "غير طلمبة البنزين", MECHANIC),
            ]
        )
        groups, per_row = build_conflict_groups(
            add_comparison_keys(frame), _families(frame)
        )
        assert groups.iloc[0]["verdict"] == LIKELY_DATA_ERROR
        assert groups.iloc[0]["implausible_diagnoses"] == 1
        assert set(per_row) == {LIKELY_DATA_ERROR}

    def test_single_consistent_row_has_no_conflict(self):
        frame = pd.DataFrame(
            [
                record("A", "الفرامل بتصفر صفرة حادة وأنا سايق",
                       "تيل الفرامل اتأكل وخلصان", "غير تيل الفرامل", MECHANIC),
            ]
        )
        groups, per_row = build_conflict_groups(
            add_comparison_keys(frame), _families(frame)
        )
        assert groups.empty
        assert set(per_row) == {NO_CONFLICT}

    def test_group_reports_diagnosis_breakdown(self):
        frame = pd.DataFrame(
            [
                record("A", "العربية مش عايزة تدور خالص", "البطارية نامت",
                       "غير البطارية", ELECTRICIAN),
                record("B", "العربية مش عايزة تدور خالص", "المرش باظ",
                       "غير المارش", ELECTRICIAN),
            ]
        )
        groups, _ = build_conflict_groups(add_comparison_keys(frame), _families(frame))
        breakdown = groups.iloc[0]["diagnosis_breakdown"]
        assert "البطارية نامت" in breakdown and "المرش باظ" in breakdown
        assert groups.iloc[0]["occurrences"] == 2
