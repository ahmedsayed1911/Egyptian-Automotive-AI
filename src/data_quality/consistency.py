"""Diagnosis <-> Solution, Problem <-> Diagnosis and Service Type checks.

Everything here is deterministic and reproducible: no external API, no
embedding model, no randomness. Signals are combined explicitly so a reviewer
can see *why* a row was flagged.

Signals used for diagnosis <-> solution:

``component``   the repair must touch a part the diagnosis licenses
                (``ontology.EXPECTED_REPAIR``)
``system``      softer fallback - same system but the wrong part
``lexical``     token-set Jaccard, a model-free similarity floor
``frequency``   how often this exact pair occurs vs. what independence
                would predict (catches one-off random pairings)
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .config import (
    COL_DIAGNOSIS,
    COL_PROBLEM,
    COL_SERVICE,
    COL_SOLUTION,
    CONSISTENT,
    IMPLAUSIBLE,
    MISMATCH,
    PARTIAL_MISMATCH,
    PLAUSIBLE,
    SERVICE_TYPE_OK,
    SERVICE_TYPE_SUSPICIOUS,
    SERVICE_TYPE_UNKNOWN,
    ThresholdConfig,
    UNKNOWN,
)
from .normalize import jaccard, token_set
from .ontology import (
    BOTH,
    EXPECTED_REPAIR,
    UNKNOWN_FAMILY,
    extract_components,
    plausible_systems_for_family,
    service_domains_of,
    service_type_domain,
    specific_components,
    systems_of,
)


# --------------------------------------------------------------------------
# Diagnosis <-> Solution
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class PairVerdict:
    verdict: str
    score: float
    reason: str


def expected_repair_targets(diagnosis_components: set[str]) -> set[str]:
    targets: set[str] = set()
    for comp in diagnosis_components:
        targets |= EXPECTED_REPAIR.get(comp, {comp})
    return targets


def diagnosis_solution_verdict(diagnosis: str, solution: str) -> PairVerdict:
    """Classify one diagnosis/solution pair.

    ``UNKNOWN`` is returned whenever the ontology cannot see a component on
    either side — silence is preferred over a fabricated verdict.
    """
    diag_all = extract_components(diagnosis)
    sol_all = extract_components(solution)
    diag = specific_components(diag_all)
    sol = specific_components(sol_all)

    lex = jaccard(token_set(diagnosis), token_set(solution))

    if not diag and not sol:
        return PairVerdict(UNKNOWN, 0.5, "no component recognised on either side")
    if not diag:
        return PairVerdict(UNKNOWN, 0.5, "no component recognised in diagnosis")
    if not sol:
        return PairVerdict(UNKNOWN, 0.5, "no component recognised in solution")

    targets = expected_repair_targets(diag)
    if sol & targets:
        shared = sorted(sol & targets)
        return PairVerdict(
            CONSISTENT,
            min(1.0, 0.75 + 0.25 * lex),
            f"repair targets a licensed component: {shared}",
        )

    diag_systems = systems_of(diag)
    sol_systems = systems_of(sol)
    if diag_systems & sol_systems:
        return PairVerdict(
            PARTIAL_MISMATCH,
            0.45 + 0.1 * lex,
            "same system but the repair does not address the diagnosed part: "
            f"diagnosis={sorted(diag)} solution={sorted(sol)}",
        )

    return PairVerdict(
        MISMATCH,
        max(0.0, 0.1 * lex),
        f"unrelated systems: diagnosis={sorted(diag)} ({sorted(diag_systems)}) "
        f"vs solution={sorted(sol)} ({sorted(sol_systems)})",
    )


def evaluate_diagnosis_solution(frame: pd.DataFrame) -> pd.DataFrame:
    """Vectorised over unique pairs; the dataset repeats them heavily."""
    pairs = frame[[COL_DIAGNOSIS, COL_SOLUTION]].drop_duplicates()
    cache = {
        (d, s): diagnosis_solution_verdict(d, s)
        for d, s in pairs.itertuples(index=False, name=None)
    }
    keys = list(zip(frame[COL_DIAGNOSIS], frame[COL_SOLUTION]))
    out = pd.DataFrame(index=frame.index)
    out["diagnosis_solution_consistency"] = [cache[k].verdict for k in keys]
    out["diagnosis_solution_score"] = [round(cache[k].score, 4) for k in keys]
    out["diagnosis_solution_reason"] = [cache[k].reason for k in keys]
    out["diagnosis_solution_lexical"] = [
        round(jaccard(token_set(d), token_set(s)), 4) for d, s in keys
    ]
    return out


# --------------------------------------------------------------------------
# Pair frequency / rarity
# --------------------------------------------------------------------------
def pair_frequency_stats(
    frame: pd.DataFrame,
    thresholds: ThresholdConfig,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Observed vs. expected-under-independence counts for each pair.

    A pair that is both *rare in absolute terms* and *far below* its
    independence expectation is a candidate one-off mis-pairing.
    """
    diag_counts = frame[COL_DIAGNOSIS].value_counts()
    sol_counts = frame[COL_SOLUTION].value_counts()
    total = len(frame)

    pair_counts = (
        frame.groupby([COL_DIAGNOSIS, COL_SOLUTION]).size().rename("observed")
    )
    table = pair_counts.reset_index()
    table["expected"] = (
        table[COL_DIAGNOSIS].map(diag_counts) * table[COL_SOLUTION].map(sol_counts)
    ) / max(total, 1)
    table["obs_over_exp"] = table["observed"] / table["expected"].replace(0, np.nan)
    table["is_rare"] = (table["observed"] <= thresholds.rare_pair_min_count) & (
        table["obs_over_exp"].fillna(0) < thresholds.rare_pair_ratio
    )

    lookup = {
        (r[COL_DIAGNOSIS], r[COL_SOLUTION]): (
            int(r["observed"]),
            float(r["expected"]),
            float(r["obs_over_exp"]) if pd.notna(r["obs_over_exp"]) else float("nan"),
            bool(r["is_rare"]),
        )
        for _, r in table.iterrows()
    }
    keys = list(zip(frame[COL_DIAGNOSIS], frame[COL_SOLUTION]))
    per_row = pd.DataFrame(index=frame.index)
    per_row["pair_observed"] = [lookup[k][0] for k in keys]
    per_row["pair_expected"] = [round(lookup[k][1], 3) for k in keys]
    per_row["pair_obs_over_exp"] = [round(lookup[k][2], 4) for k in keys]
    per_row["pair_is_rare"] = [lookup[k][3] for k in keys]
    return per_row, table.sort_values("observed", ascending=False).reset_index(drop=True)


# --------------------------------------------------------------------------
# Problem <-> Diagnosis
# --------------------------------------------------------------------------
def evaluate_problem_diagnosis(
    frame: pd.DataFrame,
    symptom_family: pd.Series,
) -> pd.DataFrame:
    """Does the diagnosed system plausibly explain the reported symptom?"""
    verdicts, reasons = [], []
    cache: dict[tuple[str, str], tuple[str, str]] = {}

    for diagnosis, family in zip(frame[COL_DIAGNOSIS], symptom_family):
        key = (diagnosis, family)
        if key not in cache:
            comps = specific_components(extract_components(diagnosis))
            allowed = plausible_systems_for_family(family)
            if family == UNKNOWN_FAMILY or not allowed:
                cache[key] = (UNKNOWN, "symptom family not recognised")
            elif not comps:
                cache[key] = (UNKNOWN, "no component recognised in diagnosis")
            else:
                got = systems_of(comps)
                if got & allowed:
                    cache[key] = (
                        PLAUSIBLE,
                        f"{sorted(got & allowed)} can cause '{family}' symptoms",
                    )
                else:
                    cache[key] = (
                        IMPLAUSIBLE,
                        f"symptom family '{family}' expects {sorted(allowed)} "
                        f"but diagnosis points at {sorted(got)} ({sorted(comps)})",
                    )
        v, r = cache[key]
        verdicts.append(v)
        reasons.append(r)

    out = pd.DataFrame(index=frame.index)
    out["problem_diagnosis_plausibility"] = verdicts
    out["problem_diagnosis_reason"] = reasons
    return out


# --------------------------------------------------------------------------
# Service type
# --------------------------------------------------------------------------
def evaluate_service_type(frame: pd.DataFrame) -> pd.DataFrame:
    """Compare the declared Service Type against the diagnosed component.

    Labels are never overwritten; only flagged.
    """
    verdicts, reasons = [], []
    cache: dict[tuple[str, str], tuple[str, str]] = {}

    for diagnosis, service in zip(frame[COL_DIAGNOSIS], frame[COL_SERVICE]):
        key = (diagnosis, service)
        if key not in cache:
            declared = service_type_domain(service)
            comps = specific_components(extract_components(diagnosis))
            domains = service_domains_of(comps)
            if not declared:
                cache[key] = (
                    SERVICE_TYPE_UNKNOWN,
                    f"unrecognised service label: {service!r}",
                )
            elif not comps or not domains:
                cache[key] = (
                    SERVICE_TYPE_UNKNOWN,
                    "no component recognised in diagnosis",
                )
            elif declared in domains or BOTH in domains:
                cache[key] = (
                    SERVICE_TYPE_OK,
                    f"'{service}' matches {sorted(comps)} ({sorted(domains)})",
                )
            else:
                cache[key] = (
                    SERVICE_TYPE_SUSPICIOUS,
                    f"'{service}' -> {declared}, but diagnosis {sorted(comps)} "
                    f"is {sorted(domains)}",
                )
        v, r = cache[key]
        verdicts.append(v)
        reasons.append(r)

    out = pd.DataFrame(index=frame.index)
    out["service_type_consistency"] = verdicts
    out["service_type_reason"] = reasons
    return out


def evaluate_problem_service_type(
    frame: pd.DataFrame,
    symptom_family: pd.Series,
) -> pd.Series:
    """Secondary check: does the *symptom family* agree with the service label?"""
    from .ontology import FAMILY_BY_KEY

    out = []
    for family, service in zip(symptom_family, frame[COL_SERVICE]):
        declared = service_type_domain(service)
        fam = FAMILY_BY_KEY.get(family)
        if not declared or fam is None:
            out.append(SERVICE_TYPE_UNKNOWN)
        elif fam.service_domain in (declared, BOTH):
            out.append(SERVICE_TYPE_OK)
        else:
            out.append(SERVICE_TYPE_SUSPICIOUS)
    return pd.Series(out, index=frame.index, dtype=object)


# --------------------------------------------------------------------------
# Problem <-> Solution (weak, informational)
# --------------------------------------------------------------------------
def problem_solution_lexical(frame: pd.DataFrame) -> pd.Series:
    return pd.Series(
        [
            round(jaccard(token_set(p), token_set(s)), 4)
            for p, s in zip(frame[COL_PROBLEM], frame[COL_SOLUTION])
        ],
        index=frame.index,
    )
