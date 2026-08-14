"""Phase 2.5 artefacts: mechanic workbook, review sample, changelog, report.

Separate from ``export.py`` so the Phase 2 writers stay untouched and the
Phase 2.5 deliverables can be regenerated on their own.

Nothing here writes an approval. Every mechanic-facing column ships empty.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pandas as pd

from .cause_ontology import CAUSES, CAUSE_BY_ID
from .export import _bullets, cause_lines
from .families import SERVICE_TYPES
from .question_bank import CHECK_BY_ID, CHECKS, QUESTION_BY_ID
from .red_flags import RED_FLAGS
from .review import APPROVAL_STATES, ReviewDecision
from .safety_rules import SAFETY_RULES
from .schemas import KBEntry, SAFETY_ORDER

if TYPE_CHECKING:  # pragma: no cover
    from .builder import BuildResult

TEXT_ENCODING = "utf-8"

#: Column order the mechanic sees. The last four are theirs to fill.
WORKBOOK_COLUMNS = [
    "symptom_id", "symptom_ar", "family", "safety_level", "stop_driving",
    "possible_causes", "cause_rankings", "follow_up_questions",
    "diagnostic_checks", "recommended_action", "service_type",
    "automated_review_status", "automated_review_notes",
    "mechanic_status", "mechanic_notes", "mechanic_name", "review_date",
]


@dataclass(frozen=True)
class Phase25Paths:
    root: Path
    knowledge_dir: Path = field(init=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "knowledge_dir", self.root / "data" / "knowledge")

    def ensure(self) -> None:
        self.knowledge_dir.mkdir(parents=True, exist_ok=True)

    @property
    def workbook(self) -> Path:
        return self.knowledge_dir / "mechanic_validation_workbook.xlsx"

    @property
    def review_sample(self) -> Path:
        return self.knowledge_dir / "review_sample.xlsx"

    @property
    def changelog(self) -> Path:
        return self.knowledge_dir / "KB_CHANGELOG.md"

    @property
    def validation_report(self) -> Path:
        return self.knowledge_dir / "PHASE_2_5_VALIDATION_REPORT.md"

    @property
    def review_json(self) -> Path:
        return self.knowledge_dir / "automated_review.json"


# --------------------------------------------------------------------------
# Row builders
# --------------------------------------------------------------------------
def _entry_row(entry: KBEntry, decision: ReviewDecision) -> dict[str, Any]:
    return {
        "symptom_id": entry.symptom_id,
        "symptom_ar": entry.symptom,
        "family": entry.family,
        "safety_level": entry.safety_level,
        "stop_driving": entry.stop_driving,
        "possible_causes": _bullets(
            CAUSE_BY_ID[c.cause_id].canonical_name_ar
            if c.cause_id in CAUSE_BY_ID else c.cause_id
            for c in entry.possible_causes),
        "cause_rankings": _bullets(cause_lines(entry)),
        "follow_up_questions": _bullets(
            f"{i + 1}. {q.question_ar}"
            for i, q in enumerate(entry.follow_up_questions)),
        "diagnostic_checks": _bullets(
            c.description_ar + ("" if c.user_safe else "  ⚠ ورشة فقط")
            for c in entry.diagnostic_checks),
        "recommended_action": _bullets(
            f"[{a.mobility}] {a.action_ar}" for a in entry.recommended_actions),
        "service_type": ", ".join(
            SERVICE_TYPES.get(s, s) for s in entry.service_type),
        "automated_review_status": decision.automated_review_status,
        "automated_review_notes": _bullets(decision.review_notes),
        # Deliberately blank — a mechanic fills these in.
        "mechanic_status": "",
        "mechanic_notes": "",
        "mechanic_name": "",
        "review_date": "",
    }


def _write_sheet(writer, frame: pd.DataFrame, sheet: str,
                 wide: tuple[str, ...] = ()) -> None:
    frame.to_excel(writer, index=False, sheet_name=sheet)
    ws = writer.sheets[sheet]
    from openpyxl.styles import Alignment, Font, PatternFill

    header_fill = PatternFill("solid", fgColor="1F3B57")
    header_font = Font(color="FFFFFF", bold=True)
    for idx, col in enumerate(frame.columns, start=1):
        cell = ws.cell(row=1, column=idx)
        cell.fill = header_fill
        cell.font = header_font
        letter = cell.column_letter
        if col in wide:
            ws.column_dimensions[letter].width = 55
        else:
            sample = frame[col].astype(str).head(300)
            longest = int(sample.str.len().max() or 12)
            ws.column_dimensions[letter].width = min(38, max(12, longest + 2))
    for row in ws.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = Alignment(wrap_text=True, vertical="top")
    ws.freeze_panes = "B2"


# --------------------------------------------------------------------------
# Mechanic workbook
# --------------------------------------------------------------------------
def write_workbook(result: "BuildResult", paths: Phase25Paths) -> Path:
    entries = {e.symptom_id: e for e in result.kb.entries}
    decisions = {d.symptom_id: d for d in result.decisions}

    rows = [_entry_row(entries[sid], decisions[sid]) for sid in entries]
    frame = pd.DataFrame(rows, columns=WORKBOOK_COLUMNS)
    frame["_priority"] = [decisions[s].review_priority for s in entries]
    frame["_safety"] = frame["safety_level"].map(SAFETY_ORDER).fillna(0)

    p0 = frame[frame["_priority"] == "P0"]
    p0_critical = p0[p0["stop_driving"]].sort_values("symptom_id")
    p0_other = p0[~p0["stop_driving"]].sort_values(
        ["_safety", "symptom_id"], ascending=[False, True])
    p1 = frame[frame["_priority"] == "P1"].sort_values(
        ["_safety", "symptom_id"], ascending=[False, True])
    rest = frame[~frame["_priority"].isin(["P0", "P1"])].sort_values(
        ["_priority", "_safety", "symptom_id"], ascending=[True, False, True])

    wide = ("symptom_ar", "possible_causes", "cause_rankings",
            "follow_up_questions", "diagnostic_checks", "recommended_action",
            "automated_review_notes", "mechanic_notes")

    safety_rows = [
        {
            "safety_code": r.safety_code,
            "level": r.level,
            "stop_driving": r.stop_driving,
            "message_ar": r.message_ar,
            "summary_en": r.summary_en,
            "mechanic_status": "",
            "mechanic_notes": "",
        }
        for r in sorted(SAFETY_RULES,
                        key=lambda r: (-SAFETY_ORDER[r.level], r.safety_code))
    ]
    red_flag_rows = [
        {
            "red_flag_id": f.red_flag_id,
            "label_ar": f.label_ar,
            "label_en": f.label_en,
            "severity": f.severity,
            "stop_driving": f.stop_driving,
            "immediate_action_code": f.immediate_action_code,
            "safety_code": f.safety_code,
            "aliases": " | ".join(f.aliases),
            "note": f.note,
            "mechanic_status": "",
            "mechanic_notes": "",
        }
        for f in sorted(RED_FLAGS,
                        key=lambda f: (-SAFETY_ORDER[f.severity], f.red_flag_id))
    ]
    cause_rows = [
        {
            "cause_id": c.cause_id,
            "canonical_name_ar": c.canonical_name_ar,
            "canonical_name_en": c.canonical_name_en,
            "component": c.component,
            "subsystem": c.subsystem,
            "service_type": SERVICE_TYPES.get(c.service_type, c.service_type),
            "default_safety_level": c.default_safety_level,
            "mechanism_ar": c.mechanism_ar,
            "used_by_symptoms": sum(
                1 for e in result.kb.entries if c.cause_id in e.cause_ids),
            "mechanic_status": "",
            "mechanic_notes": "",
        }
        for c in CAUSES
    ]
    check_rows = [
        {
            "check_id": c.check_id,
            "description_ar": c.description_ar,
            "difficulty": c.difficulty,
            "user_safe": c.user_safe,
            "hazards": ", ".join(c.hazards) or "—",
            "engine_must_be_cold": c.engine_must_be_cold,
            "safety_note_ar": c.safety_note_ar,
            "mechanic_status": "",
            "mechanic_notes": "",
        }
        for c in sorted(CHECKS, key=lambda c: (c.user_safe, c.check_id))
    ]

    summary = _summary_frame(result)

    with pd.ExcelWriter(paths.workbook, engine="openpyxl") as writer:
        _write_sheet(writer, summary, "Review_Summary", ("value", "note"))
        _write_sheet(writer, p0_critical.drop(columns=["_priority", "_safety"]),
                     "P0_Critical", wide)
        _write_sheet(writer, p0_other.drop(columns=["_priority", "_safety"]),
                     "P0_Other", wide)
        _write_sheet(writer, p1.drop(columns=["_priority", "_safety"]),
                     "P1", wide)
        _write_sheet(writer, rest.drop(columns=["_priority", "_safety"]),
                     "P2_P3", wide)
        _write_sheet(writer, pd.DataFrame(safety_rows), "Safety_Rules",
                     ("message_ar", "summary_en", "mechanic_notes"))
        _write_sheet(writer, pd.DataFrame(red_flag_rows), "Red_Flags",
                     ("aliases", "note", "mechanic_notes"))
        _write_sheet(writer, pd.DataFrame(cause_rows), "Cause_Ontology",
                     ("mechanism_ar", "mechanic_notes"))
        _write_sheet(writer, pd.DataFrame(check_rows), "Diagnostic_Checks",
                     ("description_ar", "safety_note_ar", "mechanic_notes"))
    return paths.workbook


def _summary_frame(result: "BuildResult") -> pd.DataFrame:
    entries = result.kb.entries
    review = result.coverage.get("automated_review", {})
    counts = {lvl: sum(1 for e in entries if e.safety_level == lvl)
              for lvl in ("normal", "attention", "urgent", "critical")}
    prio = {p: sum(1 for d in result.decisions if d.review_priority == p)
            for p in ("P0", "P1", "P2", "P3")}
    rows = [
        ("KB version", result.kb.version, ""),
        ("Phase", result.kb.source.get("phase", ""), ""),
        ("Approval status", result.kb.source.get("approval_status", ""),
         "No entry in this workbook has been approved by a mechanic."),
        ("Symptoms", len(entries), ""),
        ("Critical / stop-driving", counts["critical"],
         "Review these first — they tell the driver to stop."),
        ("Urgent", counts["urgent"], ""),
        ("Attention", counts["attention"], ""),
        ("Normal", counts["normal"], ""),
        ("P0 review queue", prio["P0"], "Safety-critical review priority."),
        ("P1 review queue", prio["P1"], ""),
        ("P2 review queue", prio["P2"], ""),
        ("P3 review queue", prio["P3"], ""),
        ("Red flags", len(RED_FLAGS),
         "Detected independently of the primary symptom."),
        ("Safety message templates", len(SAFETY_RULES), ""),
        ("Cause ontology", len(CAUSES), ""),
        ("Diagnostic checks", len(CHECKS), ""),
        ("Checks flagged workshop-only",
         sum(1 for c in CHECKS if not c.user_safe), ""),
        ("Automated blocking issues", review.get("blocking", 0),
         "Must be zero before mechanic review starts."),
        ("Entries requiring a mechanic", review.get("requiring_mechanic", 0),
         "All of them, by policy."),
        ("Entries approved", review.get("approved", 0),
         "Always zero until a mechanic signs off."),
        ("Allowed mechanic_status values", " | ".join(APPROVAL_STATES),
         "Leave blank until reviewed."),
    ]
    return pd.DataFrame(rows, columns=["metric", "value", "note"])


# --------------------------------------------------------------------------
# Review sample
# --------------------------------------------------------------------------
def write_review_sample(result: "BuildResult", paths: Phase25Paths,
                        per_level: int = 6) -> Path:
    """A small balanced slice for a fast human sanity pass before full review.

    Deterministic: entries are picked by sorted symptom_id, spread across
    families so one family cannot dominate a level's quota.
    """
    entries = sorted(result.kb.entries, key=lambda e: e.symptom_id)
    decisions = {d.symptom_id: d for d in result.decisions}

    picked: list[KBEntry] = []
    for level in ("critical", "urgent", "attention", "normal"):
        pool = [e for e in entries if e.safety_level == level]
        seen_families: set[str] = set()
        chosen: list[KBEntry] = []
        # First pass: one per family, so the sample spans the KB.
        for entry in pool:
            if entry.family not in seen_families:
                seen_families.add(entry.family)
                chosen.append(entry)
            if len(chosen) == per_level:
                break
        # Second pass: top up if the level has fewer families than the quota.
        for entry in pool:
            if len(chosen) >= per_level:
                break
            if entry not in chosen:
                chosen.append(entry)
        picked.extend(chosen)

    rows = [_entry_row(e, decisions[e.symptom_id]) for e in picked]
    frame = pd.DataFrame(rows, columns=WORKBOOK_COLUMNS)
    frame.insert(0, "sample_rank", range(1, len(frame) + 1))

    with pd.ExcelWriter(paths.review_sample, engine="openpyxl") as writer:
        _write_sheet(writer, frame, "review_sample",
                     ("symptom_ar", "possible_causes", "cause_rankings",
                      "follow_up_questions", "diagnostic_checks",
                      "recommended_action", "automated_review_notes",
                      "mechanic_notes"))
    return paths.review_sample


def write_review_json(result: "BuildResult", paths: Phase25Paths) -> Path:
    payload = {
        "kb_version": result.kb.version,
        "phase": result.kb.source.get("phase"),
        "approval_status": result.kb.source.get("approval_status"),
        "summary": result.coverage.get("automated_review", {}),
        "decisions": [d.to_dict() for d in result.decisions],
    }
    paths.review_json.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding=TEXT_ENCODING)
    return paths.review_json
