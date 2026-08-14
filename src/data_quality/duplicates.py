"""Duplicate and conflict detection.

Four distinct notions of "duplicate" are tracked, because collapsing them
would destroy information the RAG layer will need:

1. **Exact duplicates** - identical values across all five source columns.
2. **Normalized duplicates** - identical after comparison-key normalization.
3. **Problem duplicates** - same symptom text, possibly different labels.
4. **Conflict groups** - same symptom mapped to different diagnoses. These are
   split into ``MULTI_CAUSE_SYMPTOM`` (legitimate: one symptom, several real
   causes in the same system) and ``LIKELY_DATA_ERROR`` (the diagnosis points
   at a system that cannot produce the symptom).
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from .config import (
    COL_CAR,
    COL_DIAGNOSIS,
    COL_PROBLEM,
    COL_SERVICE,
    COL_SOLUTION,
    LIKELY_DATA_ERROR,
    MULTI_CAUSE_SYMPTOM,
    NO_CONFLICT,
)
from .normalize import comparison_key
from .ontology import (
    UNKNOWN_FAMILY,
    extract_components,
    plausible_systems_for_family,
    specific_components,
    systems_of,
)

KEY_COLUMNS = [COL_CAR, COL_PROBLEM, COL_DIAGNOSIS, COL_SOLUTION, COL_SERVICE]


def add_comparison_keys(frame: pd.DataFrame) -> pd.DataFrame:
    """Attach the internal comparison keys used by every duplicate check."""
    out = frame.copy()
    out["_key_car"] = out[COL_CAR].map(comparison_key)
    out["_key_problem"] = out[COL_PROBLEM].map(comparison_key)
    out["_key_diagnosis"] = out[COL_DIAGNOSIS].map(comparison_key)
    out["_key_solution"] = out[COL_SOLUTION].map(comparison_key)
    out["_key_service"] = out[COL_SERVICE].map(comparison_key)
    out["_key_row"] = (
        out["_key_car"]
        + " ||| "
        + out["_key_problem"]
        + " ||| "
        + out["_key_diagnosis"]
        + " ||| "
        + out["_key_solution"]
        + " ||| "
        + out["_key_service"]
    )
    return out


def detect_exact_duplicates(frame: pd.DataFrame) -> pd.Series:
    """True for every row that is byte-identical to an earlier row."""
    return frame[KEY_COLUMNS].duplicated(keep="first")


def detect_normalized_duplicates(frame_with_keys: pd.DataFrame) -> pd.Series:
    """True for every row identical to an earlier row after normalization."""
    return frame_with_keys["_key_row"].duplicated(keep="first")


def duplicate_group_sizes(frame_with_keys: pd.DataFrame) -> pd.Series:
    """Size of the normalized-duplicate group each row belongs to."""
    return frame_with_keys.groupby("_key_row")["_key_row"].transform("size")


def detect_problem_duplicates(frame_with_keys: pd.DataFrame) -> pd.DataFrame:
    """Per-row view of how often a symptom text repeats and how it varies."""
    grp = frame_with_keys.groupby("_key_problem")
    out = pd.DataFrame(index=frame_with_keys.index)
    out["problem_occurrences"] = grp["_key_problem"].transform("size")
    out["problem_distinct_diagnoses"] = grp["_key_diagnosis"].transform("nunique")
    out["problem_distinct_solutions"] = grp["_key_solution"].transform("nunique")
    out["problem_distinct_service_types"] = grp["_key_service"].transform("nunique")
    out["problem_distinct_cars"] = grp["_key_car"].transform("nunique")
    out["problem_duplicate"] = out["problem_occurrences"] > 1
    return out


# --------------------------------------------------------------------------
# Conflict groups
# --------------------------------------------------------------------------
@dataclass
class ConflictGroup:
    problem_key: str
    problem_example: str
    occurrences: int
    distinct_diagnoses: int
    distinct_solutions: int
    distinct_service_types: int
    symptom_family: str
    plausible_diagnoses: int
    implausible_diagnoses: int
    verdict: str
    diagnosis_breakdown: str
    implausible_examples: str


def build_conflict_groups(
    frame_with_keys: pd.DataFrame,
    symptom_family: pd.Series,
) -> tuple[pd.DataFrame, pd.Series]:
    """Group rows by symptom and classify each group's diagnosis spread.

    Returns ``(groups_frame, per_row_verdict)``.

    A group is only ``LIKELY_DATA_ERROR`` when at least one of its diagnoses
    names a system that cannot produce the symptom. Multiple *plausible*
    diagnoses stay ``MULTI_CAUSE_SYMPTOM`` — one symptom legitimately has many
    causes and collapsing them would be a modelling error, not a fix.
    """
    work = frame_with_keys.copy()
    work["_family"] = symptom_family.values

    groups: list[ConflictGroup] = []
    row_verdict = pd.Series(NO_CONFLICT, index=work.index, dtype=object)

    for problem_key, sub in work.groupby("_key_problem", sort=True):
        n_diag = sub["_key_diagnosis"].nunique()
        family = sub["_family"].mode().iat[0] if len(sub) else UNKNOWN_FAMILY
        plausible_systems = plausible_systems_for_family(family)

        plausible, implausible = 0, 0
        implausible_texts: list[str] = []
        diag_counts = sub[COL_DIAGNOSIS].value_counts()

        for diagnosis in diag_counts.index:
            comps = specific_components(extract_components(diagnosis))
            if not comps or not plausible_systems:
                continue
            if systems_of(comps) & plausible_systems:
                plausible += 1
            else:
                implausible += 1
                if len(implausible_texts) < 3:
                    implausible_texts.append(str(diagnosis))

        if n_diag <= 1 and implausible == 0:
            verdict = NO_CONFLICT
        elif implausible > 0:
            verdict = LIKELY_DATA_ERROR
        else:
            verdict = MULTI_CAUSE_SYMPTOM

        if verdict != NO_CONFLICT:
            groups.append(
                ConflictGroup(
                    problem_key=problem_key,
                    problem_example=str(sub[COL_PROBLEM].iat[0]),
                    occurrences=int(len(sub)),
                    distinct_diagnoses=int(n_diag),
                    distinct_solutions=int(sub["_key_solution"].nunique()),
                    distinct_service_types=int(sub["_key_service"].nunique()),
                    symptom_family=family,
                    plausible_diagnoses=plausible,
                    implausible_diagnoses=implausible,
                    verdict=verdict,
                    diagnosis_breakdown=" | ".join(
                        f"{d} (x{c})" for d, c in diag_counts.items()
                    )[:2000],
                    implausible_examples=" | ".join(implausible_texts),
                )
            )
        row_verdict.loc[sub.index] = verdict

    groups_frame = pd.DataFrame([g.__dict__ for g in groups])
    if not groups_frame.empty:
        groups_frame = groups_frame.sort_values(
            ["implausible_diagnoses", "occurrences"], ascending=False
        ).reset_index(drop=True)
    return groups_frame, row_verdict
