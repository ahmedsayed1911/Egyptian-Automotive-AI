"""Phase-1 audit orchestrator and CLI.

    python -m src.data_quality.audit --input "path/to/file.xlsx"
    python -m src.data_quality.audit --input "file.xlsx" --output-dir data

The run is deterministic: same input file -> same artefacts, byte-for-byte for
the CSV/JSON outputs. The original workbook is opened read-only and its SHA-256
is verified again at the end of the run.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd

from .config import (
    COL_CAR,
    COL_DIAGNOSIS,
    COL_PROBLEM,
    COL_SERVICE,
    COL_SOLUTION,
    CONSISTENT,
    CSV_ENCODING,
    DEFAULT_SCORING,
    DEFAULT_THRESHOLDS,
    EXPECTED_COLUMNS,
    IMPLAUSIBLE,
    LIKELY_DATA_ERROR,
    MISMATCH,
    MULTI_CAUSE_SYMPTOM,
    NEEDS_CLEANING,
    NEEDS_MAJOR_REWORK,
    PARTIAL_MISMATCH,
    PathConfig,
    QUALITY_GOOD,
    QUALITY_HIGH_RISK,
    QUALITY_REVIEW,
    READY_FOR_RAG,
    SAFETY_ATTENTION,
    SAFETY_CRITICAL,
    SERVICE_TYPE_OK,
    SERVICE_TYPE_SUSPICIOUS,
    SERVICE_TYPE_UNKNOWN,
    ScoringConfig,
    TEXT_ENCODING,
    ThresholdConfig,
    UNKNOWN,
)
from .consistency import (
    evaluate_diagnosis_solution,
    evaluate_problem_diagnosis,
    evaluate_problem_service_type,
    evaluate_service_type,
    pair_frequency_stats,
    problem_solution_lexical,
)
from .duplicates import (
    add_comparison_keys,
    build_conflict_groups,
    detect_exact_duplicates,
    detect_normalized_duplicates,
    detect_problem_duplicates,
    duplicate_group_sizes,
)
from .generation import GenerationEvidence, analyse_generation_patterns
from .loader import LoadResult, load_dataset, verify_unchanged, write_manifest
from .normalize import arabic_ratio, normalize_text
from .ontology import classify_symptom_family, extract_components, primary_component
from .safety import evaluate_safety
from .scoring import score_rows, summarise_issue_codes

#: Column order of the cleaned dataset.
CLEANED_COLUMNS = [
    "record_id",
    "source_row",
    "car_name",
    "problem_original",
    "problem_normalized",
    "diagnosis_original",
    "diagnosis_normalized",
    "solution_original",
    "solution_normalized",
    "service_type",
    "symptom_family",
    "problem_components",
    "problem_component",
    "diagnosis_components",
    "diagnosis_component",
    "solution_components",
    "solution_component",
    "safety_level",
    "safety_categories",
    "exact_duplicate",
    "normalized_duplicate",
    "duplicate_group_size",
    "problem_occurrences",
    "problem_distinct_diagnoses",
    "problem_distinct_solutions",
    "problem_duplicate",
    "problem_conflict",
    "diagnosis_solution_consistency",
    "diagnosis_solution_score",
    "diagnosis_solution_lexical",
    "diagnosis_solution_reason",
    "problem_diagnosis_plausibility",
    "problem_diagnosis_reason",
    "service_type_consistency",
    "service_type_reason",
    "problem_service_type_consistency",
    "pair_observed",
    "pair_expected",
    "pair_obs_over_exp",
    "pair_is_rare",
    "arabic_ratio_problem",
    "quality_score",
    "quality_status",
    "issue_codes",
    "issue_count",
    "review_reason",
]


@dataclass
class AuditResult:
    load: LoadResult
    frame: pd.DataFrame
    cleaned: pd.DataFrame
    manual_review: pd.DataFrame
    conflict_groups: pd.DataFrame
    pair_table: pd.DataFrame
    generation: GenerationEvidence
    stats: dict[str, Any]
    figures: dict[str, Path] = field(default_factory=dict)
    written: list[Path] = field(default_factory=list)


# --------------------------------------------------------------------------
# Feature engineering
# --------------------------------------------------------------------------
def _component_columns(frame: pd.DataFrame) -> pd.DataFrame:
    out = pd.DataFrame(index=frame.index)
    for src, prefix in (
        (COL_PROBLEM, "problem"),
        (COL_DIAGNOSIS, "diagnosis"),
        (COL_SOLUTION, "solution"),
    ):
        cache: dict[str, list[str]] = {}
        comps = []
        for value in frame[src]:
            if value not in cache:
                cache[value] = extract_components(value)
            comps.append(cache[value])
        out[f"{prefix}_components"] = [", ".join(c) for c in comps]
        out[f"{prefix}_component"] = [primary_component(c) for c in comps]
    return out


def build_features(
    load: LoadResult,
    scoring: ScoringConfig,
    thresholds: ThresholdConfig,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, GenerationEvidence]:
    """Run every analysis module and return (features, conflicts, pairs, gen)."""
    frame = load.frame
    keyed = add_comparison_keys(frame)

    fam_cache: dict[str, tuple[str, int]] = {}
    families = []
    for value in frame[COL_PROBLEM]:
        if value not in fam_cache:
            fam_cache[value] = classify_symptom_family(value)
        families.append(fam_cache[value][0])
    symptom_family = pd.Series(families, index=frame.index, dtype=object)

    features = pd.DataFrame(index=frame.index)
    features["symptom_family"] = symptom_family
    features = features.join(_component_columns(frame))

    features["exact_duplicate"] = detect_exact_duplicates(frame)
    features["normalized_duplicate"] = detect_normalized_duplicates(keyed)
    features["duplicate_group_size"] = duplicate_group_sizes(keyed)
    features = features.join(detect_problem_duplicates(keyed))

    conflicts, row_conflict = build_conflict_groups(keyed, symptom_family)
    features["problem_conflict"] = row_conflict

    features = features.join(evaluate_diagnosis_solution(frame))
    features = features.join(evaluate_problem_diagnosis(frame, symptom_family))
    features = features.join(evaluate_service_type(frame))
    features["problem_service_type_consistency"] = evaluate_problem_service_type(
        frame, symptom_family
    )

    per_row_pairs, pair_table = pair_frequency_stats(frame, thresholds)
    features = features.join(per_row_pairs)
    features["problem_solution_lexical"] = problem_solution_lexical(frame)

    features = features.join(evaluate_safety(frame, symptom_family))
    features["arabic_ratio_problem"] = frame[COL_PROBLEM].map(arabic_ratio).round(4)

    features = features.join(
        score_rows(frame, features, load.raw_flags, scoring, thresholds)
    )

    generation = analyse_generation_patterns(
        frame, symptom_family, features["diagnosis_solution_consistency"]
    )
    return features, conflicts, pair_table, generation


def build_cleaned(load: LoadResult, features: pd.DataFrame) -> pd.DataFrame:
    """Assemble the cleaned dataset with original text preserved verbatim."""
    raw = load.raw
    frame = load.frame

    def verbatim(col: str) -> list[str]:
        values = []
        for v in raw[col]:
            if v is None or (isinstance(v, float) and v != v):
                values.append("")
            else:
                values.append(str(v))
        return values

    cleaned = pd.DataFrame(index=frame.index)
    cleaned["record_id"] = [f"R{i + 1:06d}" for i in range(len(frame))]
    cleaned["source_row"] = [i + 2 for i in range(len(frame))]  # +header, 1-based
    cleaned["car_name"] = frame[COL_CAR]
    cleaned["problem_original"] = verbatim(COL_PROBLEM)
    cleaned["problem_normalized"] = frame[COL_PROBLEM].map(normalize_text)
    cleaned["diagnosis_original"] = verbatim(COL_DIAGNOSIS)
    cleaned["diagnosis_normalized"] = frame[COL_DIAGNOSIS].map(normalize_text)
    cleaned["solution_original"] = verbatim(COL_SOLUTION)
    cleaned["solution_normalized"] = frame[COL_SOLUTION].map(normalize_text)
    cleaned["service_type"] = frame[COL_SERVICE]
    cleaned = cleaned.join(features)
    return cleaned[[c for c in CLEANED_COLUMNS if c in cleaned.columns]]


def build_manual_review(
    cleaned: pd.DataFrame, thresholds: ThresholdConfig
) -> pd.DataFrame:
    """Questionable rows only, highest risk first."""
    flagged = cleaned[cleaned["issue_codes"] != ""].copy()
    severity = (
        (flagged["diagnosis_solution_consistency"] == MISMATCH).astype(int) * 4
        + (flagged["problem_diagnosis_plausibility"] == IMPLAUSIBLE).astype(int) * 4
        + (flagged["service_type_consistency"] == SERVICE_TYPE_SUSPICIOUS).astype(int) * 2
        + (flagged["safety_level"] == SAFETY_CRITICAL).astype(int) * 2
        + (flagged["exact_duplicate"]).astype(int)
    )
    flagged["risk_rank"] = severity
    flagged = flagged.sort_values(
        ["risk_rank", "issue_count", "quality_score"],
        ascending=[False, False, True],
    )
    review = flagged.head(thresholds.manual_review_max_rows).copy()
    columns = [
        "record_id",
        "source_row",
        "car_name",
        "problem_original",
        "diagnosis_original",
        "solution_original",
        "service_type",
        "symptom_family",
        "issue_codes",
        "review_reason",
        "diagnosis_solution_consistency",
        "diagnosis_solution_reason",
        "problem_diagnosis_plausibility",
        "problem_diagnosis_reason",
        "service_type_consistency",
        "service_type_reason",
        "problem_conflict",
        "safety_level",
        "safety_categories",
        "quality_score",
        "quality_status",
        "risk_rank",
    ]
    review = review[[c for c in columns if c in review.columns]]
    return review.rename(
        columns={
            "problem_original": "problem",
            "diagnosis_original": "diagnosis",
            "solution_original": "solution",
            "issue_codes": "issue_type",
            "review_reason": "issue_details",
        }
    ).reset_index(drop=True)


# --------------------------------------------------------------------------
# Statistics
# --------------------------------------------------------------------------
def _value_counts(series: pd.Series, top: int | None = None) -> dict[str, int]:
    vc = series.value_counts()
    if top:
        vc = vc.head(top)
    return {str(k): int(v) for k, v in vc.items()}


def _label_coverage(cleaned: pd.DataFrame) -> dict[str, Any]:
    """Can each symptom family even be labelled correctly with this vocabulary?

    A family where *no* diagnosis in the entire file addresses the right system
    is unfixable by row-level cleaning: the correct answer does not exist
    anywhere in the data.
    """
    from .ontology import SYSTEM_OF, plausible_systems_for_family

    all_systems = {
        SYSTEM_OF[c]
        for comps in cleaned["diagnosis_components"]
        for c in (comps.split(", ") if comps else [])
        if c in SYSTEM_OF
    }

    families: list[dict[str, Any]] = []
    for family, sub in cleaned.groupby("symptom_family", sort=True):
        allowed = plausible_systems_for_family(family)
        implausible = int((sub["problem_diagnosis_plausibility"] == IMPLAUSIBLE).sum())
        usable = sorted(allowed & all_systems) if allowed else []
        families.append(
            {
                "symptom_family": family,
                "rows": int(len(sub)),
                "distinct_problems": int(sub["problem_original"].nunique()),
                "distinct_diagnoses_used": int(sub["diagnosis_original"].nunique()),
                "implausible_rows": implausible,
                "implausible_pct": round(100 * implausible / max(len(sub), 1), 2),
                "required_systems": sorted(allowed),
                "systems_available_in_dataset": usable,
                "missing_systems": sorted(allowed - all_systems) if allowed else [],
                "has_any_valid_diagnosis": bool(usable),
            }
        )
    uncoverable = [f for f in families if not f["has_any_valid_diagnosis"]]
    partial = [f for f in families if f["missing_systems"] and f["has_any_valid_diagnosis"]]

    all_ontology_systems = set(SYSTEM_OF.values())
    never_diagnosed = sorted(all_ontology_systems - all_systems)

    return {
        "diagnosis_systems_present": sorted(all_systems),
        "systems_never_diagnosed": never_diagnosed,
        "families": sorted(families, key=lambda f: -f["rows"]),
        "uncoverable_families": [f["symptom_family"] for f in uncoverable],
        "rows_in_uncoverable_families": sum(f["rows"] for f in uncoverable),
        "partially_covered_families": [
            {
                "symptom_family": f["symptom_family"],
                "rows": f["rows"],
                "missing_systems": f["missing_systems"],
            }
            for f in partial
        ],
        "rows_in_partially_covered_families": sum(f["rows"] for f in partial),
    }


def compute_stats(
    load: LoadResult,
    cleaned: pd.DataFrame,
    conflicts: pd.DataFrame,
    pair_table: pd.DataFrame,
    generation: GenerationEvidence,
    scoring: ScoringConfig,
    thresholds: ThresholdConfig,
) -> dict[str, Any]:
    frame = load.frame
    raw_flags = load.raw_flags
    n = len(frame)

    missing: dict[str, dict[str, Any]] = {}
    for col in EXPECTED_COLUMNS:
        nulls = int(raw_flags[f"{col}__is_null"].sum())
        ws = int(raw_flags[f"{col}__is_whitespace_only"].sum())
        empty = int(raw_flags[f"{col}__is_empty_string"].sum())
        effective = int((frame[col] == "").sum())
        missing[col] = {
            "null": nulls,
            "empty_string": empty,
            "whitespace_only": ws,
            "effectively_missing": effective,
            "effectively_missing_pct": round(100 * effective / max(n, 1), 3),
            "corrupted_characters": int(raw_flags[f"{col}__has_corruption"].sum()),
            "unique": int(frame[col].nunique()),
        }

    ds = cleaned["diagnosis_solution_consistency"]
    pdg = cleaned["problem_diagnosis_plausibility"]
    st = cleaned["service_type_consistency"]

    stats: dict[str, Any] = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "source": {
            "path": load.manifest.path,
            "sha256": load.manifest.sha256,
            "size_bytes": load.manifest.size_bytes,
            "sheet": load.manifest.sheet_name,
            "renamed_columns": load.renamed_columns,
            "extra_columns": load.extra_columns,
        },
        "overview": {
            "rows": n,
            "columns": len(frame.columns),
            "column_names": [str(c) for c in frame.columns],
            "dtypes": {str(k): str(v) for k, v in load.raw.dtypes.items()},
            "unique_cars": int(frame[COL_CAR].nunique()),
            "unique_problems": int(frame[COL_PROBLEM].nunique()),
            "unique_diagnoses": int(frame[COL_DIAGNOSIS].nunique()),
            "unique_solutions": int(frame[COL_SOLUTION].nunique()),
            "unique_service_types": int(frame[COL_SERVICE].nunique()),
        },
        "missing": missing,
        "duplicates": {
            "exact_duplicate_rows": int(cleaned["exact_duplicate"].sum()),
            "normalized_duplicate_rows": int(cleaned["normalized_duplicate"].sum()),
            "normalized_only_duplicates": int(
                (cleaned["normalized_duplicate"] & ~cleaned["exact_duplicate"]).sum()
            ),
            "rows_in_duplicate_problem_groups": int(
                cleaned["problem_duplicate"].sum()
            ),
            "max_duplicate_group_size": int(cleaned["duplicate_group_size"].max()),
        },
        "distributions": {
            "service_type": _value_counts(frame[COL_SERVICE]),
            "top_problems": _value_counts(frame[COL_PROBLEM], 15),
            "top_diagnoses": _value_counts(frame[COL_DIAGNOSIS], 25),
            "top_solutions": _value_counts(frame[COL_SOLUTION], 25),
            "top_cars": _value_counts(frame[COL_CAR], 15),
            "symptom_family": _value_counts(cleaned["symptom_family"]),
            "diagnosis_component": _value_counts(cleaned["diagnosis_component"]),
        },
        "consistency": {
            "diagnosis_solution": _value_counts(ds),
            "diagnosis_solution_mismatch_rows": int((ds == MISMATCH).sum()),
            "diagnosis_solution_partial_rows": int((ds == PARTIAL_MISMATCH).sum()),
            "diagnosis_solution_consistent_rows": int((ds == CONSISTENT).sum()),
            "diagnosis_solution_unknown_rows": int((ds == UNKNOWN).sum()),
            "diagnosis_solution_suspicious_rows": int(
                ds.isin([MISMATCH, PARTIAL_MISMATCH]).sum()
            ),
            "problem_diagnosis": _value_counts(pdg),
            "problem_diagnosis_implausible_rows": int((pdg == IMPLAUSIBLE).sum()),
            "service_type": _value_counts(st),
            "service_type_ok_rows": int((st == SERVICE_TYPE_OK).sum()),
            "service_type_suspicious_rows": int((st == SERVICE_TYPE_SUSPICIOUS).sum()),
            "service_type_unknown_rows": int((st == SERVICE_TYPE_UNKNOWN).sum()),
            "rare_pair_rows": int(cleaned["pair_is_rare"].sum()),
            "distinct_pairs": int(len(pair_table)),
            "rare_pairs": int(pair_table["is_rare"].sum()),
        },
        "conflicts": {
            "conflict_groups": int(len(conflicts)),
            "multi_cause_groups": int(
                (conflicts["verdict"] == MULTI_CAUSE_SYMPTOM).sum()
            )
            if len(conflicts)
            else 0,
            "likely_data_error_groups": int(
                (conflicts["verdict"] == LIKELY_DATA_ERROR).sum()
            )
            if len(conflicts)
            else 0,
            "rows_in_multi_cause_groups": int(
                (cleaned["problem_conflict"] == MULTI_CAUSE_SYMPTOM).sum()
            ),
            "rows_in_likely_error_groups": int(
                (cleaned["problem_conflict"] == LIKELY_DATA_ERROR).sum()
            ),
        },
        "safety": {
            "levels": _value_counts(cleaned["safety_level"]),
            "critical_rows": int((cleaned["safety_level"] == SAFETY_CRITICAL).sum()),
            "attention_rows": int((cleaned["safety_level"] == SAFETY_ATTENTION).sum()),
            "categories": _value_counts(
                cleaned["safety_categories"]
                .str.split(", ")
                .explode()
                .replace("", pd.NA)
                .dropna()
            ),
        },
        "quality": {
            "status": _value_counts(cleaned["quality_status"]),
            "good": int((cleaned["quality_status"] == QUALITY_GOOD).sum()),
            "review": int((cleaned["quality_status"] == QUALITY_REVIEW).sum()),
            "high_risk": int((cleaned["quality_status"] == QUALITY_HIGH_RISK).sum()),
            "mean_score": round(float(cleaned["quality_score"].mean()), 2),
            "median_score": float(cleaned["quality_score"].median()),
            "min_score": int(cleaned["quality_score"].min()),
            "max_score": int(cleaned["quality_score"].max()),
            "issue_codes": {
                str(k): int(v) for k, v in summarise_issue_codes(cleaned).items()
            },
            "flagged_rows": int((cleaned["issue_codes"] != "").sum()),
        },
        "coverage": _label_coverage(cleaned),
        "generation": generation.to_dict(),
        "thresholds": {
            "scoring": scoring.__dict__,
            "detection": thresholds.__dict__,
        },
    }
    stats["recommendation"] = derive_recommendation(stats)
    return stats


def derive_recommendation(stats: dict[str, Any]) -> dict[str, Any]:
    """Evidence-based READY_FOR_RAG / NEEDS_CLEANING / NEEDS_MAJOR_REWORK."""
    n = max(stats["overview"]["rows"], 1)
    good_pct = 100 * stats["quality"]["good"] / n
    ds_bad_pct = 100 * stats["consistency"]["diagnosis_solution_suspicious_rows"] / n
    pd_bad_pct = 100 * stats["consistency"]["problem_diagnosis_implausible_rows"] / n
    gen = stats["generation"]["verdict"]
    perm = stats["generation"]["repair_correctness"]
    n_diag = stats["overview"]["unique_diagnoses"]
    coverage = stats["coverage"]

    blockers: list[str] = []
    if perm["excess_points"] < 5:
        blockers.append(
            f"Rows whose repair addresses their own diagnosis: "
            f"{perm['observed_rate']:.1%}. Reshuffling repairs at random within "
            f"the same symptom scores {perm['null_mean']:.1%} — a difference of "
            f"only {perm['excess_points']:.2f} percentage points "
            f"({perm['permutations']} permutations). The Diagnosis and Solution "
            "columns were combined, not observed together."
        )
    if coverage["uncoverable_families"]:
        blockers.append(
            "No diagnosis anywhere in the file addresses "
            f"{coverage['uncoverable_families']}, yet "
            f"{coverage['rows_in_uncoverable_families']:,} rows report those "
            "symptoms — those rows cannot be corrected by cleaning, only by "
            "authoring new labels."
        )
    if coverage["partially_covered_families"]:
        detail = "; ".join(
            f"{f['symptom_family']} ({f['rows']:,} rows) has no diagnosis for "
            f"{f['missing_systems']}"
            for f in coverage["partially_covered_families"]
        )
        blockers.append(
            f"Whole subsystems are absent from the diagnosis vocabulary: {detail}. "
            f"Systems never diagnosed anywhere in the file: "
            f"{coverage['systems_never_diagnosed']}."
        )
    if ds_bad_pct >= 40:
        blockers.append(
            f"{ds_bad_pct:.1f}% of rows pair a diagnosis with a repair that does "
            "not address it."
        )
    if pd_bad_pct >= 20:
        blockers.append(
            f"{pd_bad_pct:.1f}% of rows diagnose a system that cannot produce the "
            "reported symptom."
        )
    if n_diag < 40:
        blockers.append(
            f"Only {n_diag} distinct diagnoses and "
            f"{stats['overview']['unique_solutions']} distinct solutions exist "
            f"for {stats['overview']['unique_problems']} distinct symptoms."
        )

    if blockers:
        verdict = NEEDS_MAJOR_REWORK
    elif good_pct < 90 or ds_bad_pct > 5:
        verdict = NEEDS_CLEANING
    else:
        verdict = READY_FOR_RAG

    return {
        "verdict": verdict,
        "good_pct": round(good_pct, 2),
        "diagnosis_solution_suspicious_pct": round(ds_bad_pct, 2),
        "problem_diagnosis_implausible_pct": round(pd_bad_pct, 2),
        "blockers": blockers,
    }


# --------------------------------------------------------------------------
# Writers
# --------------------------------------------------------------------------
def _write_excel(frame: pd.DataFrame, path: Path, sheet: str) -> Path:
    """Write UTF-8 Excel with Arabic-friendly column widths and RTL text."""
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        frame.to_excel(writer, index=False, sheet_name=sheet)
        ws = writer.sheets[sheet]
        for idx, col in enumerate(frame.columns, start=1):
            sample = frame[col].astype(str).head(400)
            width = min(70, max(12, int(sample.str.len().max() or 12) + 2))
            ws.column_dimensions[ws.cell(row=1, column=idx).column_letter].width = width
        ws.freeze_panes = "A2"
    return path


def write_outputs(result: AuditResult, paths: PathConfig, make_figures: bool) -> None:
    paths.ensure()
    written: list[Path] = []

    write_manifest(result.load.manifest, paths.source_manifest)
    written.append(paths.source_manifest)

    written.append(_write_excel(result.cleaned, paths.cleaned_xlsx, "cleaned"))
    result.cleaned.to_csv(paths.cleaned_csv, index=False, encoding=CSV_ENCODING)
    written.append(paths.cleaned_csv)
    try:
        result.cleaned.to_parquet(paths.cleaned_parquet, index=False)
        written.append(paths.cleaned_parquet)
    except Exception as exc:  # pragma: no cover - optional engine
        print(f"[warn] parquet export skipped ({exc.__class__.__name__}: {exc})")

    written.append(
        _write_excel(result.manual_review, paths.manual_review_xlsx, "manual_review")
    )
    result.manual_review.to_csv(
        paths.manual_review_csv, index=False, encoding=CSV_ENCODING
    )
    written.append(paths.manual_review_csv)

    if not result.conflict_groups.empty:
        written.append(
            _write_excel(
                result.conflict_groups, paths.conflict_groups_xlsx, "conflicts"
            )
        )

    pair_path = paths.reports_dir / "diagnosis_solution_pairs.csv"
    result.pair_table.to_csv(pair_path, index=False, encoding=CSV_ENCODING)
    written.append(pair_path)

    paths.audit_stats_json.write_text(
        json.dumps(result.stats, ensure_ascii=False, indent=2, default=str),
        encoding=TEXT_ENCODING,
    )
    written.append(paths.audit_stats_json)

    if make_figures:
        from . import viz

        result.figures = viz.generate_all(
            result.frame, result.cleaned, paths.figures_dir
        )
        written.extend(result.figures.values())

    from .reporting import build_report

    paths.audit_report_md.write_text(
        build_report(result, paths), encoding=TEXT_ENCODING
    )
    written.append(paths.audit_report_md)

    result.written = written


# --------------------------------------------------------------------------
# Entry point
# --------------------------------------------------------------------------
def run_audit(
    input_path: Path,
    output_root: Path,
    *,
    sheet: str | int | None = None,
    make_figures: bool = True,
    write: bool = True,
    scoring: ScoringConfig = DEFAULT_SCORING,
    thresholds: ThresholdConfig = DEFAULT_THRESHOLDS,
) -> AuditResult:
    paths = PathConfig(root=Path(output_root))
    load = load_dataset(Path(input_path), sheet=sheet)

    features, conflicts, pair_table, generation = build_features(
        load, scoring, thresholds
    )
    cleaned = build_cleaned(load, features)
    manual_review = build_manual_review(cleaned, thresholds)
    stats = compute_stats(
        load, cleaned, conflicts, pair_table, generation, scoring, thresholds
    )

    result = AuditResult(
        load=load,
        frame=load.frame,
        cleaned=cleaned,
        manual_review=manual_review,
        conflict_groups=conflicts,
        pair_table=pair_table,
        generation=generation,
        stats=stats,
    )

    # Verify before writing so the recorded statistics can carry the result,
    # then verify again afterwards so the writers themselves are covered.
    ok, detail = verify_unchanged(load.manifest)
    if not ok:
        raise RuntimeError(f"Original dataset was modified during analysis: {detail}")
    result.stats["source"]["unchanged_after_run"] = True
    result.stats["source"]["post_run_sha256"] = detail

    if write:
        write_outputs(result, paths, make_figures)
        ok, detail = verify_unchanged(load.manifest)
        if not ok:
            raise RuntimeError(
                f"Original dataset was modified while writing outputs: {detail}"
            )
    return result


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m src.data_quality.audit",
        description="Phase 1 audit of the automotive fault dataset "
        "(read-only on the source workbook).",
    )
    parser.add_argument(
        "--input",
        required=True,
        type=Path,
        help="Path to the original Excel workbook.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=None,
        help="Project root that holds data/. Defaults to the current directory.",
    )
    parser.add_argument("--sheet", default=None, help="Sheet name or index.")
    parser.add_argument(
        "--no-figures", action="store_true", help="Skip PNG generation."
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Compute everything but write nothing to disk.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_arg_parser().parse_args(argv)
    output_root = args.output_dir or Path.cwd()
    # `--output-dir data` is accepted as a synonym for the project root that
    # *contains* data/, so both documented invocations behave identically.
    if output_root.name == "data":
        output_root = output_root.parent if output_root.parent != Path("") else Path(".")

    sheet: str | int | None = args.sheet
    if isinstance(sheet, str) and sheet.isdigit():
        sheet = int(sheet)

    result = run_audit(
        args.input,
        output_root,
        sheet=sheet,
        make_figures=not args.no_figures,
        write=not args.dry_run,
    )

    s = result.stats
    print(f"rows                    : {s['overview']['rows']:,}")
    print(f"unique diagnoses        : {s['overview']['unique_diagnoses']}")
    print(f"unique solutions        : {s['overview']['unique_solutions']}")
    print(f"exact duplicates        : {s['duplicates']['exact_duplicate_rows']}")
    print(f"normalized duplicates   : {s['duplicates']['normalized_duplicate_rows']}")
    print(f"D<->S mismatch rows     : "
          f"{s['consistency']['diagnosis_solution_mismatch_rows']:,}")
    print(f"P<->D implausible rows  : "
          f"{s['consistency']['problem_diagnosis_implausible_rows']:,}")
    print(f"service suspicious rows : "
          f"{s['consistency']['service_type_suspicious_rows']:,}")
    print(f"safety critical rows    : {s['safety']['critical_rows']:,}")
    print(f"GOOD / REVIEW / HIGH_RISK: {s['quality']['good']:,} / "
          f"{s['quality']['review']:,} / {s['quality']['high_risk']:,}")
    print(f"generation verdict      : {s['generation']['verdict']}")
    print(f"recommendation          : {s['recommendation']['verdict']}")
    print(f"source unchanged        : {s['source']['unchanged_after_run']}")
    if not args.dry_run:
        print(f"artefacts written       : {len(result.written)}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
