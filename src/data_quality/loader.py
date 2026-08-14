"""Read-only ingestion of the original Excel workbook.

The original file is *never* written to, moved or renamed. Its SHA-256 is
captured before and after the run so the audit can prove it was untouched.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from .config import (
    COL_CAR,
    COL_DIAGNOSIS,
    COL_PROBLEM,
    COL_SERVICE,
    COL_SOLUTION,
    EXPECTED_COLUMNS,
    TEXT_ENCODING,
)
from .normalize import (
    has_corrupted_characters,
    is_whitespace_only,
    normalize_whitespace_only,
)

#: Tolerated aliases for the five expected columns (case/space insensitive).
COLUMN_ALIASES: dict[str, str] = {
    "car name": COL_CAR,
    "car": COL_CAR,
    "carname": COL_CAR,
    "اسم السيارة": COL_CAR,
    "problem description": COL_PROBLEM,
    "problem": COL_PROBLEM,
    "وصف المشكلة": COL_PROBLEM,
    "diagnosis": COL_DIAGNOSIS,
    "التشخيص": COL_DIAGNOSIS,
    "how to fix the problem": COL_SOLUTION,
    "how to fix": COL_SOLUTION,
    "solution": COL_SOLUTION,
    "الحل": COL_SOLUTION,
    "service type": COL_SERVICE,
    "servicetype": COL_SERVICE,
    "نوع الخدمة": COL_SERVICE,
}


@dataclass(frozen=True)
class SourceManifest:
    """Provenance record for the untouched input workbook."""

    path: str
    absolute_path: str
    size_bytes: int
    sha256: str
    modified_utc: str
    sheet_name: str
    rows: int
    columns: list[str]
    read_at_utc: str

    def to_json(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False, indent=2)


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


class DatasetLoadError(RuntimeError):
    """Raised when the workbook cannot be interpreted as a fault dataset."""


def _canonicalize_columns(df: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, str]]:
    renames: dict[str, str] = {}
    for col in df.columns:
        raw = str(col)
        key = " ".join(raw.strip().lower().split())
        if raw in EXPECTED_COLUMNS:
            continue
        target = COLUMN_ALIASES.get(key)
        if target and target not in df.columns:
            renames[raw] = target
    if renames:
        df = df.rename(columns=renames)
    return df, renames


@dataclass
class LoadResult:
    raw: pd.DataFrame
    """Verbatim frame as pandas read it (before whitespace normalization)."""

    frame: pd.DataFrame
    """Whitespace-normalized string frame used by every downstream module."""

    manifest: SourceManifest
    renamed_columns: dict[str, str]
    missing_columns: list[str]
    extra_columns: list[str]
    #: Per-column counts computed on the *raw* frame, before normalization.
    raw_flags: pd.DataFrame


def load_dataset(input_path: Path, sheet: str | int | None = None) -> LoadResult:
    """Load the workbook read-only and return raw + whitespace-normalized views."""
    input_path = Path(input_path)
    if not input_path.exists():
        raise DatasetLoadError(f"Input file not found: {input_path}")

    excel = pd.ExcelFile(input_path)
    sheet_name = excel.sheet_names[0] if sheet is None else sheet
    raw = excel.parse(sheet_name, dtype=object)
    excel.close()

    manifest = SourceManifest(
        path=str(input_path),
        absolute_path=str(input_path.resolve()),
        size_bytes=input_path.stat().st_size,
        sha256=sha256_of(input_path),
        modified_utc=datetime.fromtimestamp(
            input_path.stat().st_mtime, tz=timezone.utc
        ).isoformat(),
        sheet_name=str(sheet_name),
        rows=int(len(raw)),
        columns=[str(c) for c in raw.columns],
        read_at_utc=datetime.now(timezone.utc).isoformat(),
    )

    frame, renames = _canonicalize_columns(raw.copy())
    missing = [c for c in EXPECTED_COLUMNS if c not in frame.columns]
    extra = [str(c) for c in frame.columns if c not in EXPECTED_COLUMNS]
    if missing:
        raise DatasetLoadError(
            f"Missing expected column(s): {missing}. Found: {list(frame.columns)}"
        )

    # Per-cell health flags must be read off the *raw* values, because
    # normalization is what hides whitespace-only and control-character damage.
    flags = pd.DataFrame(index=raw.index)
    for col in EXPECTED_COLUMNS:
        src = frame[col]
        flags[f"{col}__is_null"] = src.isna()
        flags[f"{col}__is_whitespace_only"] = src.map(is_whitespace_only)
        flags[f"{col}__is_empty_string"] = src.map(lambda v: v == "")
        flags[f"{col}__has_corruption"] = src.map(has_corrupted_characters)

    for col in EXPECTED_COLUMNS:
        frame[col] = frame[col].map(normalize_whitespace_only)
    frame = frame[EXPECTED_COLUMNS + [c for c in frame.columns
                                      if c not in EXPECTED_COLUMNS]]

    return LoadResult(
        raw=raw,
        frame=frame,
        manifest=manifest,
        renamed_columns=renames,
        missing_columns=missing,
        extra_columns=extra,
        raw_flags=flags,
    )


def write_manifest(manifest: SourceManifest, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(manifest.to_json(), encoding=TEXT_ENCODING)


def verify_unchanged(manifest: SourceManifest) -> tuple[bool, str]:
    """Re-hash the source file and compare against the manifest."""
    path = Path(manifest.path)
    if not path.exists():
        return False, "source file disappeared"
    current = sha256_of(path)
    if current != manifest.sha256:
        return False, f"sha256 changed: {manifest.sha256} -> {current}"
    return True, current
