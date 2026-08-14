"""Central configuration: paths, column names, thresholds, enums.

Everything that a reviewer might want to tune lives here so the analysis
modules stay free of magic numbers.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

# --------------------------------------------------------------------------
# Source columns as they appear in the original Excel workbook
# --------------------------------------------------------------------------
COL_CAR = "Car Name"
COL_PROBLEM = "Problem Description"
COL_DIAGNOSIS = "Diagnosis"
COL_SOLUTION = "How to Fix the Problem"
COL_SERVICE = "Service Type"

EXPECTED_COLUMNS = [COL_CAR, COL_PROBLEM, COL_DIAGNOSIS, COL_SOLUTION, COL_SERVICE]

#: Columns whose emptiness makes a record unusable for retrieval.
CORE_TEXT_COLUMNS = [COL_PROBLEM, COL_DIAGNOSIS, COL_SOLUTION]

# --------------------------------------------------------------------------
# Verdict vocabularies (kept as plain strings so they survive Excel round-trips)
# --------------------------------------------------------------------------
OK = "OK"
SUSPICIOUS = "SUSPICIOUS"
UNKNOWN = "UNKNOWN"

CONSISTENT = "CONSISTENT"
PARTIAL_MISMATCH = "PARTIAL_MISMATCH"
MISMATCH = "MISMATCH"

SERVICE_TYPE_OK = "SERVICE_TYPE_OK"
SERVICE_TYPE_SUSPICIOUS = "SERVICE_TYPE_SUSPICIOUS"
SERVICE_TYPE_UNKNOWN = "SERVICE_TYPE_UNKNOWN"

MULTI_CAUSE_SYMPTOM = "MULTI_CAUSE_SYMPTOM"
LIKELY_DATA_ERROR = "LIKELY_DATA_ERROR"
NO_CONFLICT = "NO_CONFLICT"

PLAUSIBLE = "PLAUSIBLE"
IMPLAUSIBLE = "IMPLAUSIBLE"

SAFETY_NORMAL = "normal"
SAFETY_ATTENTION = "attention"
SAFETY_CRITICAL = "critical"
SAFETY_UNKNOWN = "unknown"

QUALITY_GOOD = "GOOD"
QUALITY_REVIEW = "REVIEW"
QUALITY_HIGH_RISK = "HIGH_RISK"

READY_FOR_RAG = "READY_FOR_RAG"
NEEDS_CLEANING = "NEEDS_CLEANING"
NEEDS_MAJOR_REWORK = "NEEDS_MAJOR_REWORK"


@dataclass(frozen=True)
class ScoringConfig:
    """Point deductions applied to the row-level quality score (starts at 100)."""

    missing_core_field: int = 30
    missing_car_name: int = 8
    missing_service_type: int = 8
    placeholder_text: int = 25
    corrupted_characters: int = 15
    too_short_problem: int = 12
    too_short_diagnosis: int = 8
    # Deductions are calibrated so that any single *substantive* defect drops a
    # row below `good_threshold`. A row that is a duplicate, or whose repair
    # does not address the diagnosed part, must never be labelled GOOD.
    exact_duplicate: int = 25
    normalized_duplicate: int = 22

    diagnosis_solution_mismatch: int = 35
    diagnosis_solution_partial: int = 25
    diagnosis_solution_unknown: int = 5

    problem_diagnosis_implausible: int = 30
    problem_diagnosis_unknown: int = 5

    service_type_suspicious: int = 15
    service_type_unknown: int = 5

    conflict_likely_error: int = 15
    rare_pair: int = 8

    #: quality_score >= good_threshold  -> GOOD
    good_threshold: int = 80
    #: quality_score >= review_threshold -> REVIEW, below -> HIGH_RISK
    review_threshold: int = 50


@dataclass(frozen=True)
class ThresholdConfig:
    """Detection thresholds."""

    #: Minimum characters for a problem description to be considered informative.
    min_problem_chars: int = 12
    min_diagnosis_chars: int = 6

    #: Token-set Jaccard above which two problems count as "near identical".
    near_duplicate_jaccard: float = 0.85

    #: A diagnosis/solution pair whose observed count is below this AND whose
    #: observed/expected ratio is below `rare_pair_ratio` is treated as rare.
    rare_pair_min_count: int = 5
    rare_pair_ratio: float = 0.35

    #: Manual-review file is capped so it stays humanly reviewable.
    manual_review_max_rows: int = 4000


@dataclass(frozen=True)
class PathConfig:
    """Output layout. `root` is the project working directory."""

    root: Path
    data_dir: Path = field(init=False)
    raw_dir: Path = field(init=False)
    processed_dir: Path = field(init=False)
    reports_dir: Path = field(init=False)
    figures_dir: Path = field(init=False)

    def __post_init__(self) -> None:  # pragma: no cover - trivial plumbing
        object.__setattr__(self, "data_dir", self.root / "data")
        object.__setattr__(self, "raw_dir", self.data_dir / "raw")
        object.__setattr__(self, "processed_dir", self.data_dir / "processed")
        object.__setattr__(self, "reports_dir", self.data_dir / "reports")
        object.__setattr__(self, "figures_dir", self.data_dir / "reports" / "figures")

    def ensure(self) -> None:
        for p in (
            self.raw_dir,
            self.processed_dir,
            self.reports_dir,
            self.figures_dir,
        ):
            p.mkdir(parents=True, exist_ok=True)

    # ---- concrete artefacts -------------------------------------------------
    @property
    def source_manifest(self) -> Path:
        return self.raw_dir / "SOURCE_MANIFEST.json"

    @property
    def cleaned_xlsx(self) -> Path:
        return self.processed_dir / "automotive_faults_cleaned.xlsx"

    @property
    def cleaned_csv(self) -> Path:
        return self.processed_dir / "automotive_faults_cleaned.csv"

    @property
    def cleaned_parquet(self) -> Path:
        return self.processed_dir / "automotive_faults_cleaned.parquet"

    @property
    def manual_review_xlsx(self) -> Path:
        return self.reports_dir / "manual_review.xlsx"

    @property
    def manual_review_csv(self) -> Path:
        return self.reports_dir / "manual_review.csv"

    @property
    def conflict_groups_xlsx(self) -> Path:
        return self.reports_dir / "conflict_groups.xlsx"

    @property
    def audit_report_md(self) -> Path:
        return self.reports_dir / "DATA_AUDIT_REPORT.md"

    @property
    def audit_stats_json(self) -> Path:
        return self.reports_dir / "audit_statistics.json"


DEFAULT_SCORING = ScoringConfig()
DEFAULT_THRESHOLDS = ThresholdConfig()

#: Deterministic seed for anything that samples (report examples, figures).
RANDOM_SEED = 20260814

#: Encoding used for every text artefact written by this package.
TEXT_ENCODING = "utf-8"
#: CSV encoding — utf-8-sig so Excel on Windows opens Arabic correctly.
CSV_ENCODING = "utf-8-sig"
