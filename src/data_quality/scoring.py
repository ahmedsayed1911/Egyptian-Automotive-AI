"""Row-level quality scoring.

Every deduction is explicit and recorded in ``review_reason`` so a human
reviewer can see exactly why a record lost points. Rows are never dropped.
"""

from __future__ import annotations

import pandas as pd

from .config import (
    COL_CAR,
    COL_DIAGNOSIS,
    COL_PROBLEM,
    COL_SERVICE,
    COL_SOLUTION,
    CONSISTENT,
    IMPLAUSIBLE,
    LIKELY_DATA_ERROR,
    MISMATCH,
    PARTIAL_MISMATCH,
    QUALITY_GOOD,
    QUALITY_HIGH_RISK,
    QUALITY_REVIEW,
    SERVICE_TYPE_SUSPICIOUS,
    SERVICE_TYPE_UNKNOWN,
    ScoringConfig,
    ThresholdConfig,
    UNKNOWN,
)
from .normalize import has_corrupted_characters, is_placeholder

#: Machine-readable issue codes surfaced in the manual-review file.
ISSUE_MISSING = "MISSING_FIELD"
ISSUE_PLACEHOLDER = "PLACEHOLDER_TEXT"
ISSUE_CORRUPT = "CORRUPTED_CHARACTERS"
ISSUE_SHORT = "TOO_SHORT"
ISSUE_EXACT_DUP = "EXACT_DUPLICATE"
ISSUE_NORM_DUP = "NORMALIZED_DUPLICATE"
ISSUE_DS_MISMATCH = "DIAGNOSIS_SOLUTION_MISMATCH"
ISSUE_DS_PARTIAL = "DIAGNOSIS_SOLUTION_PARTIAL_MISMATCH"
ISSUE_DS_UNKNOWN = "DIAGNOSIS_SOLUTION_UNVERIFIABLE"
ISSUE_PD_IMPLAUSIBLE = "PROBLEM_DIAGNOSIS_IMPLAUSIBLE"
ISSUE_PD_UNKNOWN = "PROBLEM_DIAGNOSIS_UNVERIFIABLE"
ISSUE_SERVICE_SUSPICIOUS = "SERVICE_TYPE_SUSPICIOUS"
ISSUE_SERVICE_UNKNOWN = "SERVICE_TYPE_UNKNOWN"
ISSUE_CONFLICT = "CONFLICTING_LABELS_FOR_SAME_SYMPTOM"
ISSUE_RARE_PAIR = "RARE_DIAGNOSIS_SOLUTION_PAIR"


def score_rows(
    frame: pd.DataFrame,
    features: pd.DataFrame,
    raw_flags: pd.DataFrame,
    scoring: ScoringConfig,
    thresholds: ThresholdConfig,
) -> pd.DataFrame:
    """Compute ``quality_score``, ``quality_status``, ``issue_codes`` and reasons.

    ``frame``    whitespace-normalized source columns
    ``features`` per-row analysis columns produced by the other modules
    ``raw_flags`` per-cell health flags computed on the *raw* frame
    """
    n = len(frame)
    scores = pd.Series(100, index=frame.index, dtype="int64")
    codes: list[list[str]] = [[] for _ in range(n)]
    reasons: list[list[str]] = [[] for _ in range(n)]

    positions = {idx: i for i, idx in enumerate(frame.index)}

    def penalise(mask: pd.Series, points: int, code: str, reason: str) -> None:
        mask = mask.fillna(False).astype(bool)
        scores.loc[mask] -= points
        for idx in frame.index[mask]:
            p = positions[idx]
            codes[p].append(code)
            reasons[p].append(f"{reason} (-{points})")

    # ---- completeness -------------------------------------------------------
    for col in (COL_PROBLEM, COL_DIAGNOSIS, COL_SOLUTION):
        penalise(
            frame[col].map(lambda v: v == ""),
            scoring.missing_core_field,
            ISSUE_MISSING,
            f"'{col}' is empty",
        )
        penalise(
            frame[col].map(lambda v: v != "" and is_placeholder(v)),
            scoring.placeholder_text,
            ISSUE_PLACEHOLDER,
            f"'{col}' is placeholder text",
        )
    penalise(
        frame[COL_CAR].map(lambda v: v == ""),
        scoring.missing_car_name,
        ISSUE_MISSING,
        f"'{COL_CAR}' is empty",
    )
    penalise(
        frame[COL_SERVICE].map(lambda v: v == ""),
        scoring.missing_service_type,
        ISSUE_MISSING,
        f"'{COL_SERVICE}' is empty",
    )

    # ---- text health --------------------------------------------------------
    corrupt_cols = [c for c in raw_flags.columns if c.endswith("__has_corruption")]
    if corrupt_cols:
        penalise(
            raw_flags[corrupt_cols].any(axis=1),
            scoring.corrupted_characters,
            ISSUE_CORRUPT,
            "cell contains corrupted / control characters",
        )
    penalise(
        frame[COL_PROBLEM].map(
            lambda v: 0 < len(v) < thresholds.min_problem_chars
        ),
        scoring.too_short_problem,
        ISSUE_SHORT,
        f"problem shorter than {thresholds.min_problem_chars} chars",
    )
    penalise(
        frame[COL_DIAGNOSIS].map(
            lambda v: 0 < len(v) < thresholds.min_diagnosis_chars
        ),
        scoring.too_short_diagnosis,
        ISSUE_SHORT,
        f"diagnosis shorter than {thresholds.min_diagnosis_chars} chars",
    )

    # ---- duplicates ---------------------------------------------------------
    penalise(
        features["exact_duplicate"],
        scoring.exact_duplicate,
        ISSUE_EXACT_DUP,
        "identical to an earlier row",
    )
    penalise(
        features["normalized_duplicate"] & ~features["exact_duplicate"],
        scoring.normalized_duplicate,
        ISSUE_NORM_DUP,
        "identical to an earlier row after normalization",
    )

    # ---- diagnosis <-> solution --------------------------------------------
    ds = features["diagnosis_solution_consistency"]
    penalise(
        ds == MISMATCH,
        scoring.diagnosis_solution_mismatch,
        ISSUE_DS_MISMATCH,
        "solution repairs an unrelated system to the diagnosis",
    )
    penalise(
        ds == PARTIAL_MISMATCH,
        scoring.diagnosis_solution_partial,
        ISSUE_DS_PARTIAL,
        "solution touches the right system but not the diagnosed part",
    )
    penalise(
        ds == UNKNOWN,
        scoring.diagnosis_solution_unknown,
        ISSUE_DS_UNKNOWN,
        "diagnosis/solution pair could not be verified",
    )

    # ---- problem <-> diagnosis ---------------------------------------------
    pd_v = features["problem_diagnosis_plausibility"]
    penalise(
        pd_v == IMPLAUSIBLE,
        scoring.problem_diagnosis_implausible,
        ISSUE_PD_IMPLAUSIBLE,
        "diagnosed system cannot produce the reported symptom",
    )
    penalise(
        pd_v == UNKNOWN,
        scoring.problem_diagnosis_unknown,
        ISSUE_PD_UNKNOWN,
        "problem/diagnosis pair could not be verified",
    )

    # ---- service type -------------------------------------------------------
    st = features["service_type_consistency"]
    penalise(
        st == SERVICE_TYPE_SUSPICIOUS,
        scoring.service_type_suspicious,
        ISSUE_SERVICE_SUSPICIOUS,
        "service type disagrees with the diagnosed component",
    )
    penalise(
        st == SERVICE_TYPE_UNKNOWN,
        scoring.service_type_unknown,
        ISSUE_SERVICE_UNKNOWN,
        "service type could not be verified",
    )

    # ---- conflicts & rare pairs --------------------------------------------
    penalise(
        features["problem_conflict"] == LIKELY_DATA_ERROR,
        scoring.conflict_likely_error,
        ISSUE_CONFLICT,
        "same symptom carries a diagnosis from an unrelated system elsewhere",
    )
    penalise(
        features["pair_is_rare"],
        scoring.rare_pair,
        ISSUE_RARE_PAIR,
        "diagnosis/solution pair is rare and below its independence expectation",
    )

    scores = scores.clip(lower=0, upper=100)
    status = pd.Series(QUALITY_HIGH_RISK, index=frame.index, dtype=object)
    status[scores >= scoring.review_threshold] = QUALITY_REVIEW
    status[scores >= scoring.good_threshold] = QUALITY_GOOD

    out = pd.DataFrame(index=frame.index)
    out["quality_score"] = scores
    out["quality_status"] = status
    out["issue_codes"] = ["; ".join(sorted(set(c))) for c in codes]
    out["issue_count"] = [len(set(c)) for c in codes]
    out["review_reason"] = ["; ".join(r) for r in reasons]
    return out


def summarise_issue_codes(scored: pd.DataFrame) -> pd.Series:
    """Count how many rows carry each issue code."""
    exploded = (
        scored["issue_codes"]
        .str.split("; ")
        .explode()
        .replace("", pd.NA)
        .dropna()
    )
    return exploded.value_counts()
