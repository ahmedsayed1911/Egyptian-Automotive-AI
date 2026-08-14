"""Phase 2.5 deliverables: workbook, review sample, changelog, report."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pandas as pd
import pytest

from src.knowledge.builder import main
from src.knowledge.phase25_export import WORKBOOK_COLUMNS, Phase25Paths
from src.knowledge.red_flags import RED_FLAGS
from src.knowledge.review import APPROVAL_STATES

from .conftest import PHASE1_DATASET

EXPECTED_SHEETS = {
    "Review_Summary", "P0_Critical", "P0_Other", "P1", "P2_P3",
    "Safety_Rules", "Red_Flags", "Cause_Ontology", "Diagnostic_Checks",
}


@pytest.fixture(scope="module")
def built_dir(tmp_path_factory):
    root = tmp_path_factory.mktemp("phase25")
    assert main(["--input", str(PHASE1_DATASET), "--output-dir", str(root)]) == 0
    return root


class TestWorkbook:
    def test_all_sheets_present(self, built_dir):
        book = pd.ExcelFile(Phase25Paths(root=built_dir).workbook)
        assert EXPECTED_SHEETS <= set(book.sheet_names)

    def test_symptom_sheets_cover_every_entry(self, built_dir):
        path = Phase25Paths(root=built_dir).workbook
        total = sum(
            len(pd.read_excel(path, sheet_name=s))
            for s in ("P0_Critical", "P0_Other", "P1", "P2_P3")
        )
        assert total == 220

    def test_columns_match_the_agreed_schema(self, built_dir):
        frame = pd.read_excel(Phase25Paths(root=built_dir).workbook,
                              sheet_name="P0_Critical")
        assert list(frame.columns) == WORKBOOK_COLUMNS

    def test_mechanic_columns_ship_empty(self, built_dir):
        path = Phase25Paths(root=built_dir).workbook
        for sheet in ("P0_Critical", "P0_Other", "P1", "P2_P3"):
            frame = pd.read_excel(path, sheet_name=sheet)
            for column in ("mechanic_status", "mechanic_notes",
                           "mechanic_name", "review_date"):
                assert frame[column].isna().all(), f"{sheet}.{column}"

    def test_p0_critical_holds_only_stop_driving_entries(self, built_dir):
        frame = pd.read_excel(Phase25Paths(root=built_dir).workbook,
                              sheet_name="P0_Critical")
        assert len(frame) == 14
        assert frame["stop_driving"].all()
        assert (frame["safety_level"] == "critical").all()

    def test_arabic_survives_the_workbook(self, built_dir):
        frame = pd.read_excel(Phase25Paths(root=built_dir).workbook,
                              sheet_name="P0_Critical")
        assert frame["symptom_ar"].str.contains("الفرامل|الحرارة|العربية").any()

    def test_red_flag_sheet_is_complete(self, built_dir):
        frame = pd.read_excel(Phase25Paths(root=built_dir).workbook,
                              sheet_name="Red_Flags")
        assert len(frame) == len(RED_FLAGS)
        assert frame["mechanic_status"].isna().all()

    def test_summary_states_nothing_is_approved(self, built_dir):
        frame = pd.read_excel(Phase25Paths(root=built_dir).workbook,
                              sheet_name="Review_Summary")
        values = dict(zip(frame["metric"], frame["value"].astype(str)))
        assert values["Entries approved"] == "0"
        assert values["Approval status"] == "UNVALIDATED_BY_MECHANIC"
        assert set(APPROVAL_STATES) <= set(
            values["Allowed mechanic_status values"].split(" | "))


class TestReviewSample:
    def test_covers_every_safety_level(self, built_dir):
        frame = pd.read_excel(Phase25Paths(root=built_dir).review_sample)
        assert set(frame["safety_level"]) == {
            "critical", "urgent", "attention", "normal"}

    def test_spans_multiple_families(self, built_dir):
        frame = pd.read_excel(Phase25Paths(root=built_dir).review_sample)
        assert frame["family"].nunique() >= 6

    def test_mechanic_columns_are_blank(self, built_dir):
        frame = pd.read_excel(Phase25Paths(root=built_dir).review_sample)
        assert frame["mechanic_status"].isna().all()

    def test_is_small_enough_for_a_quick_pass(self, built_dir):
        frame = pd.read_excel(Phase25Paths(root=built_dir).review_sample)
        assert 8 <= len(frame) <= 30

    def test_is_deterministic(self, tmp_path):
        a, b = tmp_path / "a", tmp_path / "b"
        for root in (a, b):
            main(["--input", str(PHASE1_DATASET), "--output-dir", str(root)])
        fa = pd.read_excel(Phase25Paths(root=a).review_sample)
        fb = pd.read_excel(Phase25Paths(root=b).review_sample)
        assert fa["symptom_id"].tolist() == fb["symptom_id"].tolist()


class TestReports:
    def test_changelog_records_changes_with_reasons(self, built_dir):
        text = Phase25Paths(root=built_dir).changelog.read_text(encoding="utf-8")
        assert "# Knowledge Base Changelog" in text
        assert "Phase 2.5" in text
        assert "motivated by" in text
        assert "old:" in text and "new:" in text

    def test_changelog_states_nothing_is_approved(self, built_dir):
        text = Phase25Paths(root=built_dir).changelog.read_text(encoding="utf-8")
        assert "No entry has been approved by a qualified mechanic" in text

    def test_validation_report_has_every_required_section(self, built_dir):
        text = Phase25Paths(root=built_dir).validation_report.read_text(
            encoding="utf-8")
        for heading in ("Review Scope", "Findings and Fixes",
                        "Safety Model After Hardening", "Red Flags",
                        "Diagnostic Check Safety",
                        "Automated Review Verdicts", "Service Routing",
                        "What Still Needs a Human", "Readiness"):
            assert heading in text, heading

    def test_report_gives_exactly_one_readiness_verdict(self, built_dir):
        text = Phase25Paths(root=built_dir).validation_report.read_text(
            encoding="utf-8")
        verdicts = [v for v in ("READY_FOR_MECHANIC_VALIDATION",
                                "SAFETY_VALIDATION_INCOMPLETE") if v in text]
        assert len(verdicts) == 1

    def test_report_never_claims_production_readiness(self, built_dir):
        text = Phase25Paths(root=built_dir).validation_report.read_text(
            encoding="utf-8")
        assert "READY_FOR_PRODUCTION" not in text
        assert "MECHANIC_APPROVED" not in text

    def test_review_json_is_valid_and_unapproved(self, built_dir):
        payload = json.loads(
            Phase25Paths(root=built_dir).review_json.read_text(encoding="utf-8"))
        assert payload["approval_status"] == "UNVALIDATED_BY_MECHANIC"
        assert len(payload["decisions"]) == 220
        assert all(d["approval_status"] == "UNREVIEWED"
                   for d in payload["decisions"])


class TestPhase1And2Untouched:
    PROTECTED = [
        "data/processed/automotive_faults_cleaned.xlsx",
        "data/reports/DATA_AUDIT_REPORT.md",
        "data/reports/manual_review.xlsx",
        "data/reports/conflict_groups.xlsx",
        "بيانات_أعطال_السيارات_بالعامية.xlsx",
    ]

    def test_phase1_evidence_is_untouched(self, tmp_path):
        root = PHASE1_DATASET.parents[2]
        before = {
            rel: hashlib.sha256((root / rel).read_bytes()).hexdigest()
            for rel in self.PROTECTED if (root / rel).exists()
        }
        assert before
        main(["--input", str(PHASE1_DATASET), "--output-dir", str(tmp_path)])
        for rel, digest in before.items():
            after = hashlib.sha256((root / rel).read_bytes()).hexdigest()
            assert after == digest, f"Phase 2.5 modified {rel}"
