"""Evidence-based detection of templated / synthetically generated records.

The goal is not to *assert* that a dataset is synthetic but to produce numbers
a reader can check. Five independent probes are computed:

1. **Vocabulary compression** - how many distinct strings back N rows.
2. **Cartesian coverage** - observed distinct pairs vs. the full product.
3. **Statistical independence** - normalized mutual information and a
   chi-square test between Diagnosis and Solution, globally and *within each
   symptom family* (the family is the natural block: comparing across families
   would find structure that a generator with per-family pools also produces).
4. **Repair-correctness permutation test** - the decisive probe. Take the
   observed share of rows whose repair actually addresses their own diagnosis,
   then shuffle the Solution column *within each problem description* and
   recompute. If the real data scores no better than the shuffle, the
   diagnosis/solution pairing carries no information about correctness. This
   is deterministic: the RNG is seeded from ``config.RANDOM_SEED``.
5. **Cross-model reuse** - the same exact (diagnosis, solution) pair appearing
   across unrelated makes/models.
6. **Template skeletons** - sentences that are identical once entity-like
   tokens are masked.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

import numpy as np
import pandas as pd

from .config import (
    COL_CAR,
    COL_DIAGNOSIS,
    COL_PROBLEM,
    COL_SERVICE,
    COL_SOLUTION,
    CONSISTENT,
    RANDOM_SEED,
)
from .normalize import comparison_key


# --------------------------------------------------------------------------
# Information-theoretic helpers (implemented locally to avoid a scipy/sklearn
# dependency for four formulas).
# --------------------------------------------------------------------------
def contingency(a: pd.Series, b: pd.Series) -> np.ndarray:
    return pd.crosstab(a, b).to_numpy(dtype=float)


def _entropy(p: np.ndarray) -> float:
    p = p[p > 0]
    return float(-(p * np.log(p)).sum())


def mutual_information(table: np.ndarray) -> float:
    total = table.sum()
    if total <= 0:
        return 0.0
    pxy = table / total
    px = pxy.sum(axis=1, keepdims=True)
    py = pxy.sum(axis=0, keepdims=True)
    with np.errstate(divide="ignore", invalid="ignore"):
        ratio = np.where(pxy > 0, pxy / (px @ py), 1.0)
        terms = np.where(pxy > 0, pxy * np.log(ratio), 0.0)
    return float(terms.sum())


def normalized_mutual_information(table: np.ndarray) -> float:
    """MI divided by min(H(X), H(Y)); 0 = independent, 1 = deterministic."""
    total = table.sum()
    if total <= 0:
        return 0.0
    pxy = table / total
    hx = _entropy(pxy.sum(axis=1))
    hy = _entropy(pxy.sum(axis=0))
    denom = min(hx, hy)
    if denom <= 0:
        return 0.0
    return float(mutual_information(table) / denom)


def chi_square(table: np.ndarray) -> tuple[float, int]:
    """Pearson chi-square statistic and degrees of freedom."""
    total = table.sum()
    if total <= 0:
        return 0.0, 0
    row = table.sum(axis=1, keepdims=True)
    col = table.sum(axis=0, keepdims=True)
    expected = row @ col / total
    with np.errstate(divide="ignore", invalid="ignore"):
        contrib = np.where(expected > 0, (table - expected) ** 2 / expected, 0.0)
    dof = (table.shape[0] - 1) * (table.shape[1] - 1)
    return float(contrib.sum()), int(dof)


def chi_square_critical_999(dof: int) -> float:
    """Wilson-Hilferty approximation of the 99.9th percentile of chi2(dof).

    Good enough to answer "is this statistic anywhere near the critical value",
    which is all the report claims.
    """
    if dof <= 0:
        return 0.0
    z = 3.0902  # Phi^-1(0.999)
    a = 2.0 / (9.0 * dof)
    return float(dof * (1 - a + z * np.sqrt(a)) ** 3)


# --------------------------------------------------------------------------
# Repair-correctness permutation test
# --------------------------------------------------------------------------
@dataclass
class PermutationTest:
    observed_rate: float
    null_mean: float
    null_sd: float
    null_p99: float
    null_max: float
    excess_points: float
    z_score: float
    p_value: float
    permutations: int
    seed: int
    interpretation: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def repair_correctness_test(
    frame: pd.DataFrame,
    ds_verdict: pd.Series,
    *,
    permutations: int = 1000,
    seed: int = RANDOM_SEED,
) -> PermutationTest:
    """Is the observed repair-correctness rate better than random re-pairing?

    The null model keeps every symptom's set of solutions intact and only
    reshuffles which row gets which — so it controls for symptom family,
    marginal frequencies and block sizes. Only the *pairing* is destroyed.
    """
    diag_codes, diag_levels = pd.factorize(frame[COL_DIAGNOSIS])
    sol_codes, sol_levels = pd.factorize(frame[COL_SOLUTION])
    prob_codes, _ = pd.factorize(frame[COL_PROBLEM])

    # Correctness lookup for every (diagnosis, solution) combination that could
    # arise under permutation, not just the ones present in the data.
    from .consistency import diagnosis_solution_verdict

    correct = np.zeros((len(diag_levels), len(sol_levels)), dtype=bool)
    for i, d in enumerate(diag_levels):
        for j, s in enumerate(sol_levels):
            correct[i, j] = diagnosis_solution_verdict(d, s).verdict == CONSISTENT

    observed = float(correct[diag_codes, sol_codes].mean())

    order = np.argsort(prob_codes, kind="stable")
    boundaries = np.flatnonzero(np.diff(prob_codes[order])) + 1
    blocks = np.split(order, boundaries)

    rng = np.random.default_rng(seed)
    null = np.empty(permutations, dtype=float)
    for k in range(permutations):
        shuffled = sol_codes.copy()
        for block in blocks:
            shuffled[block] = rng.permutation(sol_codes[block])
        null[k] = correct[diag_codes, shuffled].mean()

    sd = float(null.std())
    z = float((observed - null.mean()) / sd) if sd > 0 else 0.0
    p = float((null >= observed).sum() / permutations)
    excess = (observed - float(null.mean())) * 100

    if excess < 5:
        interpretation = (
            "The real pairing is indistinguishable in magnitude from randomly "
            "re-pairing repairs within the same symptom: the Solution column "
            "carries essentially no information about the Diagnosis it sits next "
            "to."
        )
    elif excess < 20:
        interpretation = (
            "The pairing beats random re-pairing, but only weakly; a substantial "
            "share of rows is effectively arbitrary."
        )
    else:
        interpretation = (
            "The pairing is clearly informative: repairs track their diagnoses "
            "far better than chance."
        )

    return PermutationTest(
        observed_rate=round(observed, 6),
        null_mean=round(float(null.mean()), 6),
        null_sd=round(sd, 6),
        null_p99=round(float(np.percentile(null, 99)), 6),
        null_max=round(float(null.max()), 6),
        excess_points=round(excess, 3),
        z_score=round(z, 3),
        p_value=p,
        permutations=permutations,
        seed=seed,
        interpretation=interpretation,
    )


def family_independence(
    frame: pd.DataFrame, symptom_family: pd.Series
) -> list[dict[str, Any]]:
    """Per-symptom-family chi-square independence of Diagnosis vs Solution."""
    rows: list[dict[str, Any]] = []
    work = frame.assign(_family=symptom_family.values)
    for family, sub in work.groupby("_family", sort=True):
        tbl = contingency(sub[COL_DIAGNOSIS], sub[COL_SOLUTION])
        chi2, dof = chi_square(tbl)
        crit = chi_square_critical_999(dof)
        rows.append(
            {
                "symptom_family": family,
                "rows": int(len(sub)),
                "unique_diagnoses": int(sub[COL_DIAGNOSIS].nunique()),
                "unique_solutions": int(sub[COL_SOLUTION].nunique()),
                "nmi": round(normalized_mutual_information(tbl), 5),
                "chi2": round(chi2, 2),
                "dof": dof,
                "chi2_critical_999": round(crit, 2),
                "independent": bool(chi2 < crit),
            }
        )
    return sorted(rows, key=lambda r: -r["rows"])


# --------------------------------------------------------------------------
# Template skeletons
# --------------------------------------------------------------------------
def skeleton(text: object, entities: set[str]) -> str:
    """Replace known entity tokens with ``<E>`` to expose sentence templates."""
    key = comparison_key(text)
    if not key:
        return ""
    return " ".join("<E>" if tok in entities else tok for tok in key.split(" "))


def entity_vocabulary(series: pd.Series) -> set[str]:
    """Tokens that occur in the Car Name column (makes, models, years)."""
    vocab: set[str] = set()
    for value in series.dropna().unique():
        vocab.update(comparison_key(value).split(" "))
    vocab.discard("")
    return vocab


# --------------------------------------------------------------------------
# Report object
# --------------------------------------------------------------------------
@dataclass
class GenerationEvidence:
    rows: int
    unique_cars: int
    unique_problems: int
    unique_diagnoses: int
    unique_solutions: int
    unique_service_types: int

    rows_per_unique_problem: float
    rows_per_unique_diagnosis: float
    rows_per_unique_solution: float

    observed_diagnosis_solution_pairs: int
    possible_diagnosis_solution_pairs: int
    diagnosis_solution_cartesian_coverage: float

    observed_problem_diagnosis_pairs: int
    possible_problem_diagnosis_pairs: int
    problem_diagnosis_cartesian_coverage: float

    diagnosis_solution_nmi: float
    diagnosis_solution_mi: float
    diagnosis_solution_chi2: float
    diagnosis_solution_chi2_dof: int
    diagnosis_solution_chi2_critical_999: float
    diagnosis_solution_independent: bool

    problem_diagnosis_nmi: float
    car_diagnosis_nmi: float

    repair_correctness: dict[str, Any]
    family_independence: list[dict[str, Any]]
    families_independent: int
    families_total: int
    pairs_per_diagnosis: float

    pairs_reused_across_models: int
    max_models_per_pair: int
    median_models_per_pair: float

    problem_template_count: int
    problem_templates_covering_half: int
    diagnosis_template_count: int

    verdict: str
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def analyse_generation_patterns(
    frame: pd.DataFrame,
    symptom_family: pd.Series,
    ds_verdict: pd.Series,
    *,
    permutations: int = 1000,
) -> GenerationEvidence:
    n = len(frame)
    u_car = frame[COL_CAR].nunique()
    u_prob = frame[COL_PROBLEM].nunique()
    u_diag = frame[COL_DIAGNOSIS].nunique()
    u_sol = frame[COL_SOLUTION].nunique()
    u_svc = frame[COL_SERVICE].nunique()

    ds_pairs = frame.groupby([COL_DIAGNOSIS, COL_SOLUTION]).size()
    pd_pairs = frame.groupby([COL_PROBLEM, COL_DIAGNOSIS]).size()

    ds_table = contingency(frame[COL_DIAGNOSIS], frame[COL_SOLUTION])
    ds_nmi = normalized_mutual_information(ds_table)
    ds_mi = mutual_information(ds_table)
    ds_chi2, ds_dof = chi_square(ds_table)
    ds_crit = chi_square_critical_999(ds_dof)

    pd_nmi = normalized_mutual_information(
        contingency(frame[COL_PROBLEM], frame[COL_DIAGNOSIS])
    )
    cd_nmi = normalized_mutual_information(
        contingency(frame[COL_CAR], frame[COL_DIAGNOSIS])
    )

    perm = repair_correctness_test(frame, ds_verdict, permutations=permutations)
    fam_indep = family_independence(frame, symptom_family)

    models_per_pair = frame.groupby([COL_DIAGNOSIS, COL_SOLUTION])[COL_CAR].nunique()

    entities = entity_vocabulary(frame[COL_CAR])
    prob_skeletons = frame[COL_PROBLEM].map(lambda t: skeleton(t, entities))
    diag_skeletons = frame[COL_DIAGNOSIS].map(lambda t: skeleton(t, entities))
    skel_counts = prob_skeletons.value_counts()
    cumulative = skel_counts.cumsum()
    covering_half = int((cumulative < n / 2).sum() + 1) if len(skel_counts) else 0

    notes: list[str] = []
    if u_diag <= 50 and n / max(u_diag, 1) > 50:
        notes.append(
            f"{u_diag} distinct diagnoses back {n:,} rows "
            f"({n / u_diag:.0f} rows per diagnosis) - a curated workshop log "
            "would show a long tail of one-off wordings."
        )
    if ds_pairs.size < u_diag * u_sol:
        notes.append(
            f"{ds_pairs.size} of {u_diag * u_sol} possible diagnosis/solution "
            f"combinations occur ({ds_pairs.size / max(u_diag * u_sol, 1):.1%})."
        )
    independent = ds_chi2 < ds_crit
    indep_families = sum(1 for r in fam_indep if r["independent"])
    pairs_per_diag = ds_pairs.size / max(u_diag, 1)

    notes.append(
        f"Repair-correctness permutation test: {perm.observed_rate:.1%} of rows "
        f"have a repair that addresses their own diagnosis, versus "
        f"{perm.null_mean:.1%} when repairs are reshuffled at random within the "
        f"same symptom ({perm.permutations} permutations, seed {perm.seed}). "
        f"The real data beats random re-pairing by only "
        f"{perm.excess_points:.2f} percentage points. {perm.interpretation}"
    )
    if indep_families:
        names = [r["symptom_family"] for r in fam_indep if r["independent"]]
        notes.append(
            f"{indep_families} of {len(fam_indep)} symptom families fail to reject "
            f"independence between Diagnosis and Solution at 99.9% ({names}): "
            "inside those families the two columns were combined at random."
        )
    if pairs_per_diag > 3:
        notes.append(
            f"Each diagnosis is attached to {pairs_per_diag:.1f} different "
            "solutions on average. Real fault records converge on one or two "
            "canonical repairs per diagnosis."
        )
    if models_per_pair.max() > 100:
        notes.append(
            f"A single diagnosis/solution pair is attached to up to "
            f"{models_per_pair.max()} distinct car models "
            f"(median {models_per_pair.median():.0f}), i.e. the fault text is "
            "independent of the vehicle it is filed under."
        )

    score = 0
    score += 1 if n / max(u_diag, 1) > 50 else 0
    score += 1 if n / max(u_prob, 1) > 10 else 0
    score += 1 if perm.excess_points < 5 else 0
    score += 1 if pairs_per_diag > 3 else 0
    score += 1 if models_per_pair.median() > 50 else 0

    if score >= 4:
        verdict = "SYNTHETIC_CARTESIAN_COMBINATION"
    elif score >= 2:
        verdict = "HEAVILY_TEMPLATED"
    else:
        verdict = "LIKELY_CURATED"

    return GenerationEvidence(
        rows=n,
        unique_cars=int(u_car),
        unique_problems=int(u_prob),
        unique_diagnoses=int(u_diag),
        unique_solutions=int(u_sol),
        unique_service_types=int(u_svc),
        rows_per_unique_problem=round(n / max(u_prob, 1), 2),
        rows_per_unique_diagnosis=round(n / max(u_diag, 1), 2),
        rows_per_unique_solution=round(n / max(u_sol, 1), 2),
        observed_diagnosis_solution_pairs=int(ds_pairs.size),
        possible_diagnosis_solution_pairs=int(u_diag * u_sol),
        diagnosis_solution_cartesian_coverage=round(
            ds_pairs.size / max(u_diag * u_sol, 1), 4
        ),
        observed_problem_diagnosis_pairs=int(pd_pairs.size),
        possible_problem_diagnosis_pairs=int(u_prob * u_diag),
        problem_diagnosis_cartesian_coverage=round(
            pd_pairs.size / max(u_prob * u_diag, 1), 4
        ),
        diagnosis_solution_nmi=round(ds_nmi, 6),
        diagnosis_solution_mi=round(ds_mi, 6),
        diagnosis_solution_chi2=round(ds_chi2, 3),
        diagnosis_solution_chi2_dof=ds_dof,
        diagnosis_solution_chi2_critical_999=round(ds_crit, 3),
        diagnosis_solution_independent=bool(independent),
        problem_diagnosis_nmi=round(pd_nmi, 6),
        car_diagnosis_nmi=round(cd_nmi, 6),
        repair_correctness=perm.to_dict(),
        family_independence=fam_indep,
        families_independent=indep_families,
        families_total=len(fam_indep),
        pairs_per_diagnosis=round(pairs_per_diag, 2),
        pairs_reused_across_models=int((models_per_pair > 1).sum()),
        max_models_per_pair=int(models_per_pair.max()) if len(models_per_pair) else 0,
        median_models_per_pair=float(models_per_pair.median())
        if len(models_per_pair)
        else 0.0,
        problem_template_count=int(prob_skeletons.nunique()),
        problem_templates_covering_half=covering_half,
        diagnosis_template_count=int(diag_skeletons.nunique()),
        verdict=verdict,
        notes=notes,
    )
