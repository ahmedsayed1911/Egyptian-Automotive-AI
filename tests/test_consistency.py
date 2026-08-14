"""Diagnosis↔Solution, Problem↔Diagnosis and Service Type checks."""

from __future__ import annotations

import pandas as pd
import pytest

from src.data_quality.config import (
    COL_PROBLEM,
    CONSISTENT,
    DEFAULT_THRESHOLDS,
    IMPLAUSIBLE,
    MISMATCH,
    PARTIAL_MISMATCH,
    PLAUSIBLE,
    SERVICE_TYPE_OK,
    SERVICE_TYPE_SUSPICIOUS,
    SERVICE_TYPE_UNKNOWN,
    UNKNOWN,
)
from src.data_quality.consistency import (
    diagnosis_solution_verdict,
    evaluate_diagnosis_solution,
    evaluate_problem_diagnosis,
    evaluate_service_type,
    expected_repair_targets,
    pair_frequency_stats,
)
from src.data_quality.ontology import classify_symptom_family

from .conftest import ELECTRICIAN, MECHANIC, record


def _families(frame: pd.DataFrame) -> pd.Series:
    return pd.Series(
        [classify_symptom_family(p)[0] for p in frame[COL_PROBLEM]],
        index=frame.index,
    )


class TestDiagnosisSolutionVerdict:
    @pytest.mark.parametrize(
        "diagnosis,solution",
        [
            ("البوجيهات اتأكلت وعايزة تتغير", "غير طقم بوجيهات جديد"),
            ("بوجيهات تالفة", "فحص أو تغيير البوجيهات"),
            ("البطارية نامت وماتت خالص", "غير البطارية بواحدة جديدة"),
            ("الدينامو بايظ ومش بيشحن", "غير الدينامو واكشف على البطارية"),
            ("كاتينة الموتور مقطوعة", "غير سير الكاتينة فوراً"),
            ("تيل الفرامل اتأكل", "غير تيل الفرامل ونزل طنابير جديدة"),
        ],
    )
    def test_matching_repair_is_consistent(self, diagnosis, solution):
        assert diagnosis_solution_verdict(diagnosis, solution).verdict == CONSISTENT

    @pytest.mark.parametrize(
        "diagnosis,solution",
        [
            # the example from the brief
            ("بطارية ضعيفة", "غير تيل الفرامل"),
            ("كاتينة الموتور (سير الكاتينة) مقطوع أو بايظ", "غير طقم بوجيهات جديد"),
            ("البطارية نامت وماتت خالص", "غير ديسك وإسطوانة وبلية دبرياج"),
            ("طلمبة البنزين ضعفت وبتموت", "غير الدينامو"),
        ],
    )
    def test_unrelated_repair_is_a_mismatch(self, diagnosis, solution):
        assert diagnosis_solution_verdict(diagnosis, solution).verdict == MISMATCH

    def test_right_system_wrong_part_is_partial(self):
        v = diagnosis_solution_verdict(
            "نقص حاد في زيت الفرامل (الباكم)", "غير تيل الفرامل وامسح الطنابير"
        )
        assert v.verdict == PARTIAL_MISMATCH

    def test_unrecognised_text_returns_unknown_not_a_guess(self):
        assert diagnosis_solution_verdict("حاجة غريبة", "اعمل حاجة").verdict == UNKNOWN
        assert diagnosis_solution_verdict("", "").verdict == UNKNOWN

    def test_mismatch_scores_below_consistent(self):
        good = diagnosis_solution_verdict("البوجيهات اتأكلت", "غير طقم بوجيهات")
        bad = diagnosis_solution_verdict("بطارية ضعيفة", "غير تيل الفرامل")
        assert good.score > bad.score
        assert bad.score < 0.2

    def test_reason_is_populated(self):
        v = diagnosis_solution_verdict("بطارية ضعيفة", "غير تيل الفرامل")
        assert "battery" in v.reason and "brake_pads" in v.reason

    def test_expected_repair_targets_expand(self):
        assert "battery" in expected_repair_targets({"battery"})
        assert "brake_discs" in expected_repair_targets({"brake_pads"})

    def test_vectorised_evaluation_matches_scalar(self, synthetic_frame):
        out = evaluate_diagnosis_solution(synthetic_frame)
        assert out.loc[3, "diagnosis_solution_consistency"] == MISMATCH
        assert out.loc[4, "diagnosis_solution_consistency"] == PARTIAL_MISMATCH
        assert out.loc[5, "diagnosis_solution_consistency"] == CONSISTENT


class TestProblemDiagnosisPlausibility:
    def test_matching_system_is_plausible(self, synthetic_frame):
        out = evaluate_problem_diagnosis(synthetic_frame, _families(synthetic_frame))
        assert out.loc[0, "problem_diagnosis_plausibility"] == PLAUSIBLE

    def test_gearbox_cannot_explain_overheating(self, synthetic_frame):
        out = evaluate_problem_diagnosis(synthetic_frame, _families(synthetic_frame))
        assert out.loc[6, "problem_diagnosis_plausibility"] == IMPLAUSIBLE
        assert "cooling" in out.loc[6, "problem_diagnosis_reason"]

    def test_unknown_family_yields_unknown_not_implausible(self):
        frame = pd.DataFrame(
            [record("A", "النهاردة الجو حلو", "البطارية نامت", "غير البطارية",
                    ELECTRICIAN)]
        )
        out = evaluate_problem_diagnosis(frame, _families(frame))
        assert out.loc[0, "problem_diagnosis_plausibility"] == UNKNOWN


class TestServiceTypeValidation:
    def test_electrical_diagnosis_with_electrical_label_is_ok(self, synthetic_frame):
        out = evaluate_service_type(synthetic_frame)
        assert out.loc[0, "service_type_consistency"] == SERVICE_TYPE_OK

    def test_alternator_labelled_mechanical_is_suspicious(self, synthetic_frame):
        out = evaluate_service_type(synthetic_frame)
        assert out.loc[7, "service_type_consistency"] == SERVICE_TYPE_SUSPICIOUS

    def test_brakes_labelled_mechanical_is_ok(self, synthetic_frame):
        out = evaluate_service_type(synthetic_frame)
        assert out.loc[4, "service_type_consistency"] == SERVICE_TYPE_OK

    def test_unknown_label_is_flagged_unknown(self):
        frame = pd.DataFrame(
            [record("A", "البطارية نامت", "البطارية نامت", "غير البطارية", "حاجة تانية")]
        )
        out = evaluate_service_type(frame)
        assert out.loc[0, "service_type_consistency"] == SERVICE_TYPE_UNKNOWN

    def test_unrecognised_diagnosis_is_unknown_not_suspicious(self):
        frame = pd.DataFrame(
            [record("A", "مشكلة", "حاجة غريبة", "اعمل حاجة", MECHANIC)]
        )
        out = evaluate_service_type(frame)
        assert out.loc[0, "service_type_consistency"] == SERVICE_TYPE_UNKNOWN

    def test_labels_are_never_rewritten(self, synthetic_frame):
        before = synthetic_frame.copy()
        evaluate_service_type(synthetic_frame)
        pd.testing.assert_frame_equal(before, synthetic_frame)


class TestPairFrequency:
    def test_expected_counts_follow_independence(self):
        frame = pd.DataFrame(
            [record("A", "p", "d1", "s1", MECHANIC)] * 8
            + [record("A", "p", "d1", "s2", MECHANIC)] * 1
            + [record("A", "p", "d2", "s2", MECHANIC)] * 1
        )
        per_row, table = pair_frequency_stats(frame, DEFAULT_THRESHOLDS)
        assert len(table) == 3
        assert per_row["pair_observed"].iloc[0] == 8
        assert (table["expected"] > 0).all()

    def test_rare_pair_is_flagged(self):
        frame = pd.DataFrame(
            [record("A", "p", "d1", "s1", MECHANIC)] * 200
            + [record("A", "p", "d2", "s2", MECHANIC)] * 200
            + [record("A", "p", "d1", "s2", MECHANIC)] * 1
        )
        _, table = pair_frequency_stats(frame, DEFAULT_THRESHOLDS)
        rare = table[table["is_rare"]]
        assert len(rare) == 1
        assert int(rare.iloc[0]["observed"]) == 1
