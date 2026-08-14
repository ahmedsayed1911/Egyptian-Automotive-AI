"""Row-level quality scoring."""

from __future__ import annotations

import pandas as pd

from src.data_quality.config import (
    DEFAULT_SCORING,
    DEFAULT_THRESHOLDS,
    QUALITY_GOOD,
    QUALITY_HIGH_RISK,
    QUALITY_REVIEW,
)
from src.data_quality.loader import load_dataset
from src.data_quality.audit import build_features
from src.data_quality.scoring import (
    ISSUE_DS_MISMATCH,
    ISSUE_EXACT_DUP,
    ISSUE_MISSING,
    ISSUE_PD_IMPLAUSIBLE,
    ISSUE_SERVICE_SUSPICIOUS,
    summarise_issue_codes,
)


def _score(xlsx):
    load = load_dataset(xlsx)
    features, *_ = build_features(load, DEFAULT_SCORING, DEFAULT_THRESHOLDS)
    return load, features


class TestScoreBounds:
    def test_scores_stay_within_range(self, synthetic_xlsx):
        _, f = _score(synthetic_xlsx)
        assert f["quality_score"].between(0, 100).all()

    def test_status_matches_thresholds(self, synthetic_xlsx):
        _, f = _score(synthetic_xlsx)
        s, cfg = f["quality_score"], DEFAULT_SCORING
        assert (f.loc[s >= cfg.good_threshold, "quality_status"] == QUALITY_GOOD).all()
        assert (
            f.loc[s < cfg.review_threshold, "quality_status"] == QUALITY_HIGH_RISK
        ).all()
        mid = (s >= cfg.review_threshold) & (s < cfg.good_threshold)
        assert (f.loc[mid, "quality_status"] == QUALITY_REVIEW).all()


class TestDeductions:
    def test_clean_row_scores_full_marks(self, synthetic_xlsx):
        _, f = _score(synthetic_xlsx)
        assert f.loc[5, "quality_score"] == 100
        assert f.loc[5, "quality_status"] == QUALITY_GOOD
        assert f.loc[5, "issue_codes"] == ""

    def test_exact_duplicate_is_penalised_and_never_good(self, synthetic_xlsx):
        _, f = _score(synthetic_xlsx)
        assert ISSUE_EXACT_DUP in f.loc[1, "issue_codes"]
        assert f.loc[1, "quality_status"] != QUALITY_GOOD

    def test_mismatch_is_penalised(self, synthetic_xlsx):
        _, f = _score(synthetic_xlsx)
        assert ISSUE_DS_MISMATCH in f.loc[3, "issue_codes"]
        assert f.loc[3, "quality_score"] <= 100 - DEFAULT_SCORING.diagnosis_solution_mismatch

    def test_implausible_diagnosis_is_penalised(self, synthetic_xlsx):
        _, f = _score(synthetic_xlsx)
        assert ISSUE_PD_IMPLAUSIBLE in f.loc[6, "issue_codes"]

    def test_suspicious_service_type_is_penalised(self, synthetic_xlsx):
        _, f = _score(synthetic_xlsx)
        assert ISSUE_SERVICE_SUSPICIOUS in f.loc[7, "issue_codes"]

    def test_missing_fields_are_penalised(self, synthetic_xlsx):
        _, f = _score(synthetic_xlsx)
        assert ISSUE_MISSING in f.loc[11, "issue_codes"]
        assert f.loc[11, "quality_status"] == QUALITY_HIGH_RISK

    def test_compounding_defects_lower_the_score(self, synthetic_xlsx):
        _, f = _score(synthetic_xlsx)
        assert f.loc[11, "quality_score"] < f.loc[3, "quality_score"]
        assert f.loc[3, "quality_score"] < f.loc[5, "quality_score"]

    def test_review_reason_explains_every_issue_code(self, synthetic_xlsx):
        _, f = _score(synthetic_xlsx)
        flagged = f[f["issue_codes"] != ""]
        assert (flagged["review_reason"].str.len() > 0).all()
        assert flagged["review_reason"].str.contains(r"\(-\d+\)").all()

    def test_issue_count_matches_codes(self, synthetic_xlsx):
        _, f = _score(synthetic_xlsx)
        for _, row in f.iterrows():
            codes = [c for c in row["issue_codes"].split("; ") if c]
            assert row["issue_count"] == len(codes)


class TestSummary:
    def test_issue_code_counts(self, synthetic_xlsx):
        _, f = _score(synthetic_xlsx)
        counts = summarise_issue_codes(f)
        assert isinstance(counts, pd.Series)
        assert counts.get(ISSUE_DS_MISMATCH, 0) >= 1
        assert (counts > 0).all()

    def test_no_rows_are_dropped(self, synthetic_xlsx):
        load, f = _score(synthetic_xlsx)
        assert len(f) == len(load.frame)


class TestDeterminism:
    def test_two_runs_produce_identical_scores(self, synthetic_xlsx):
        _, a = _score(synthetic_xlsx)
        _, b = _score(synthetic_xlsx)
        pd.testing.assert_series_equal(a["quality_score"], b["quality_score"])
        pd.testing.assert_series_equal(a["issue_codes"], b["issue_codes"])
