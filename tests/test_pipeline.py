"""Loader, encoding round-trips, generation probes and the CLI."""

from __future__ import annotations

import json
import shutil

import numpy as np
import pandas as pd
import pytest

from src.data_quality.audit import CLEANED_COLUMNS, main, run_audit
from src.data_quality.config import (
    COL_DIAGNOSIS,
    COL_PROBLEM,
    COL_SOLUTION,
    CSV_ENCODING,
    NEEDS_MAJOR_REWORK,
    PathConfig,
)
from src.data_quality.generation import (
    analyse_generation_patterns,
    chi_square,
    contingency,
    entity_vocabulary,
    normalized_mutual_information,
    repair_correctness_test,
    skeleton,
)
from src.data_quality.loader import (
    DatasetLoadError,
    load_dataset,
    sha256_of,
    verify_unchanged,
)

from .conftest import MECHANIC, record


class TestLoader:
    def test_reads_expected_columns(self, synthetic_xlsx):
        load = load_dataset(synthetic_xlsx)
        assert load.missing_columns == []
        assert len(load.frame) == 12

    def test_normalizes_whitespace_in_the_working_view(self, synthetic_xlsx):
        load = load_dataset(synthetic_xlsx)
        assert load.frame.loc[11, "Car Name"] == ""
        assert load.frame.loc[11, "How to Fix the Problem"] == ""

    def test_raw_flags_see_the_damage_normalization_hides(self, synthetic_xlsx):
        load = load_dataset(synthetic_xlsx)
        flags = load.raw_flags
        assert bool(flags.loc[11, "Car Name__is_whitespace_only"]) is True
        assert bool(flags.loc[11, "Diagnosis__is_null"]) is True

    def test_manifest_hash_matches_the_file(self, synthetic_xlsx):
        load = load_dataset(synthetic_xlsx)
        assert load.manifest.sha256 == sha256_of(synthetic_xlsx)
        assert load.manifest.rows == 12

    def test_rejects_a_workbook_without_the_expected_columns(self, tmp_path):
        path = tmp_path / "wrong.xlsx"
        pd.DataFrame({"a": [1], "b": [2]}).to_excel(path, index=False)
        with pytest.raises(DatasetLoadError):
            load_dataset(path)

    def test_accepts_column_aliases(self, tmp_path, synthetic_frame):
        renamed = synthetic_frame.rename(
            columns={"Problem Description": "problem", "How to Fix the Problem": "solution"}
        )
        path = tmp_path / "aliased.xlsx"
        renamed.to_excel(path, index=False)
        load = load_dataset(path)
        assert load.missing_columns == []
        assert "Problem Description" in load.frame.columns

    def test_verify_unchanged_detects_tampering(self, synthetic_xlsx, tmp_path):
        load = load_dataset(synthetic_xlsx)
        ok, _ = verify_unchanged(load.manifest)
        assert ok is True
        shutil.copy(tmp_path / "synthetic_faults.xlsx", tmp_path / "backup.xlsx")
        pd.DataFrame({"x": [1]}).to_excel(synthetic_xlsx, index=False)
        ok, detail = verify_unchanged(load.manifest)
        assert ok is False and "sha256 changed" in detail


class TestGenerationProbes:
    def test_mutual_information_is_zero_for_independent_columns(self):
        a = pd.Series(["x", "y"] * 100)
        b = pd.Series(["p", "p", "q", "q"] * 50)
        assert normalized_mutual_information(contingency(a, b)) == pytest.approx(
            0.0, abs=1e-9
        )

    def test_mutual_information_is_one_for_a_deterministic_mapping(self):
        a = pd.Series(["x", "y", "z"] * 50)
        b = a.map({"x": "p", "y": "q", "z": "r"})
        assert normalized_mutual_information(contingency(a, b)) == pytest.approx(1.0)

    def test_chi_square_dof(self):
        table = np.array([[10.0, 10.0], [10.0, 10.0]])
        stat, dof = chi_square(table)
        assert dof == 1
        assert stat == pytest.approx(0.0)

    def test_skeleton_masks_entity_tokens(self):
        entities = entity_vocabulary(pd.Series(["Toyota Corolla 2018"]))
        # skeletons are built on the comparison key, which folds ة -> ه
        assert skeleton("العربية toyota بتنتش", entities) == "العربيه <E> بتنتش"

    def test_permutation_test_detects_a_perfect_pairing(self):
        rows = [
            record("A", "العربية مش عايزة تدور", "البطارية نامت وماتت خالص",
                   "غير البطارية بواحدة جديدة", MECHANIC),
            record("A", "العربية مش عايزة تدور", "المرش باظ ومش بيلقط دارة",
                   "غير المارش أو اعمله عمرة", MECHANIC),
        ] * 25
        frame = pd.DataFrame(rows)
        result = repair_correctness_test(
            frame, pd.Series([], dtype=object), permutations=50
        )
        assert result.observed_rate == pytest.approx(1.0)
        assert result.excess_points > 20

    def test_permutation_test_is_deterministic(self, synthetic_frame):
        a = repair_correctness_test(
            synthetic_frame, pd.Series([], dtype=object), permutations=25
        )
        b = repair_correctness_test(
            synthetic_frame, pd.Series([], dtype=object), permutations=25
        )
        assert a.to_dict() == b.to_dict()

    def test_evidence_reports_cartesian_coverage(self, synthetic_frame):
        families = pd.Series(["x"] * len(synthetic_frame))
        ev = analyse_generation_patterns(
            synthetic_frame,
            families,
            pd.Series([], dtype=object),
            permutations=20,
        )
        assert ev.rows == len(synthetic_frame)
        assert 0 < ev.diagnosis_solution_cartesian_coverage <= 1.0
        assert ev.verdict in {
            "SYNTHETIC_CARTESIAN_COMBINATION",
            "HEAVILY_TEMPLATED",
            "LIKELY_CURATED",
        }


class TestEndToEnd:
    def test_run_audit_writes_every_artefact(self, synthetic_xlsx, tmp_path):
        root = tmp_path / "project"
        result = run_audit(synthetic_xlsx, root, make_figures=False)
        paths = PathConfig(root=root)
        for path in (
            paths.cleaned_xlsx,
            paths.cleaned_csv,
            paths.manual_review_xlsx,
            paths.audit_report_md,
            paths.audit_stats_json,
            paths.source_manifest,
        ):
            assert path.exists(), path
        assert len(result.cleaned) == 12

    def test_cleaned_schema(self, synthetic_xlsx, tmp_path):
        result = run_audit(synthetic_xlsx, tmp_path, make_figures=False, write=False)
        assert list(result.cleaned.columns) == [
            c for c in CLEANED_COLUMNS if c in result.cleaned.columns
        ]
        for required in (
            "record_id",
            "problem_original",
            "problem_normalized",
            "diagnosis_original",
            "diagnosis_normalized",
            "solution_original",
            "solution_normalized",
            "safety_level",
            "quality_score",
            "quality_status",
            "review_reason",
        ):
            assert required in result.cleaned.columns

    def test_no_rows_are_removed(self, synthetic_xlsx, tmp_path):
        result = run_audit(synthetic_xlsx, tmp_path, make_figures=False, write=False)
        assert len(result.cleaned) == len(result.load.frame)
        assert result.cleaned["record_id"].is_unique

    def test_original_workbook_is_untouched(self, synthetic_xlsx, tmp_path):
        before = sha256_of(synthetic_xlsx)
        run_audit(synthetic_xlsx, tmp_path, make_figures=False)
        assert sha256_of(synthetic_xlsx) == before

    def test_arabic_survives_the_excel_round_trip(self, synthetic_xlsx, tmp_path):
        root = tmp_path / "project"
        result = run_audit(synthetic_xlsx, root, make_figures=False)
        reloaded = pd.read_excel(PathConfig(root=root).cleaned_xlsx)
        assert (
            reloaded["problem_original"].tolist()
            == result.cleaned["problem_original"].tolist()
        )
        assert "البطارية" in reloaded.loc[0, "problem_original"]

    def test_arabic_survives_the_csv_round_trip(self, synthetic_xlsx, tmp_path):
        root = tmp_path / "project"
        run_audit(synthetic_xlsx, root, make_figures=False)
        reloaded = pd.read_csv(
            PathConfig(root=root).cleaned_csv, encoding=CSV_ENCODING
        )
        assert "البطارية" in reloaded.loc[0, "problem_original"]

    def test_report_and_stats_are_valid(self, synthetic_xlsx, tmp_path):
        root = tmp_path / "project"
        run_audit(synthetic_xlsx, root, make_figures=False)
        paths = PathConfig(root=root)
        report = paths.audit_report_md.read_text(encoding="utf-8")
        assert "# Automotive Fault Dataset" in report
        assert "Recommendation" in report
        stats = json.loads(paths.audit_stats_json.read_text(encoding="utf-8"))
        assert stats["overview"]["rows"] == 12
        assert stats["source"]["unchanged_after_run"] is True

    def test_manual_review_contains_only_flagged_rows(self, synthetic_xlsx, tmp_path):
        result = run_audit(synthetic_xlsx, tmp_path, make_figures=False, write=False)
        flagged = int((result.cleaned["issue_codes"] != "").sum())
        assert len(result.manual_review) == flagged
        assert (result.manual_review["issue_type"] != "").all()

    def test_manual_review_is_ordered_by_risk(self, synthetic_xlsx, tmp_path):
        result = run_audit(synthetic_xlsx, tmp_path, make_figures=False, write=False)
        ranks = result.manual_review["risk_rank"].tolist()
        assert ranks == sorted(ranks, reverse=True)

    def test_deterministic_across_runs(self, synthetic_xlsx, tmp_path):
        a = run_audit(synthetic_xlsx, tmp_path, make_figures=False, write=False)
        b = run_audit(synthetic_xlsx, tmp_path, make_figures=False, write=False)
        pd.testing.assert_frame_equal(a.cleaned, b.cleaned)
        assert (
            a.stats["generation"]["repair_correctness"]
            == b.stats["generation"]["repair_correctness"]
        )

    def test_cli_runs(self, synthetic_xlsx, tmp_path, capsys):
        exit_code = main(
            [
                "--input",
                str(synthetic_xlsx),
                "--output-dir",
                str(tmp_path / "cli"),
                "--no-figures",
            ]
        )
        assert exit_code == 0
        out = capsys.readouterr().out
        assert "rows" in out and "recommendation" in out

    def test_cli_dry_run_writes_nothing(self, synthetic_xlsx, tmp_path):
        root = tmp_path / "dry"
        main(
            [
                "--input",
                str(synthetic_xlsx),
                "--output-dir",
                str(root),
                "--no-figures",
                "--dry-run",
            ]
        )
        assert not PathConfig(root=root).cleaned_xlsx.exists()


class TestRecommendation:
    def test_broken_dataset_is_not_declared_ready(self, tmp_path):
        """A dataset with randomly re-paired labels must never pass."""
        rng = np.random.default_rng(7)
        diagnoses = [
            "البطارية نامت وماتت خالص",
            "المرش باظ ومش بيلقط دارة",
            "تيل الفرامل اتأكل وخلصان",
            "طلمبة البنزين ضعفت وبتموت",
        ]
        solutions = [
            "غير البطارية بواحدة جديدة",
            "غير المارش أو اعمله عمرة",
            "غير تيل الفرامل وامسح الطنابير",
            "غير قلب طلمبة البنزين",
        ]
        rows = [
            record(
                f"Car {i % 40}",
                "العربية مش عايزة تدور خالص ومبتنطقش",
                diagnoses[rng.integers(0, 4)],
                solutions[rng.integers(0, 4)],
                MECHANIC,
            )
            for i in range(400)
        ]
        path = tmp_path / "random.xlsx"
        pd.DataFrame(rows).to_excel(path, index=False)
        result = run_audit(path, tmp_path, make_figures=False, write=False)
        assert result.stats["recommendation"]["verdict"] == NEEDS_MAJOR_REWORK
        assert result.stats["recommendation"]["blockers"]
