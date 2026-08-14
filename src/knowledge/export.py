"""Artefact writers: JSON, Excel, Parquet, aliases, review queue, report.

The JSON keeps the nested structure a future retrieval layer will consume. The
Excel flattens it for a mechanic who will read it in a spreadsheet, not a
debugger — so nested lists become readable Arabic bullet text, and the two
columns the mechanic is meant to fill (``Approved``, ``Mechanic Notes``) are
left deliberately empty.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pandas as pd

from .cause_ontology import CAUSE_BY_ID, CAUSES
from .families import FAMILY_BY_KEY, SERVICE_TYPES, SUBSYSTEMS
from .question_bank import CHECKS, QUESTIONS
from .safety_rules import SAFETY_RULES
from .schemas import KBEntry, SAFETY_ORDER
from .symptom_ontology import SYMPTOM_CONCEPTS, build_alias_groups

if TYPE_CHECKING:  # pragma: no cover
    from .builder import BuildResult

TEXT_ENCODING = "utf-8"
CSV_ENCODING = "utf-8-sig"


@dataclass(frozen=True)
class KnowledgePaths:
    root: Path
    knowledge_dir: Path = field(init=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "knowledge_dir", self.root / "data" / "knowledge")

    def ensure(self) -> None:
        self.knowledge_dir.mkdir(parents=True, exist_ok=True)

    @property
    def symptoms_inventory(self) -> Path:
        return self.knowledge_dir / "symptoms_inventory.xlsx"

    @property
    def kb_json(self) -> Path:
        return self.knowledge_dir / "automotive_diagnostic_kb.json"

    @property
    def kb_xlsx(self) -> Path:
        return self.knowledge_dir / "automotive_diagnostic_kb.xlsx"

    @property
    def kb_parquet(self) -> Path:
        return self.knowledge_dir / "automotive_diagnostic_kb.parquet"

    @property
    def aliases_json(self) -> Path:
        return self.knowledge_dir / "symptom_aliases.json"

    @property
    def review_queue(self) -> Path:
        return self.knowledge_dir / "mechanic_review_queue.xlsx"

    @property
    def build_report_md(self) -> Path:
        return self.knowledge_dir / "KB_BUILD_REPORT.md"

    @property
    def validation_json(self) -> Path:
        return self.knowledge_dir / "kb_validation.json"


# --------------------------------------------------------------------------
# Flattening helpers
# --------------------------------------------------------------------------
def _bullets(items) -> str:
    return "\n".join(f"• {i}" for i in items)


def cause_lines(entry: KBEntry) -> list[str]:
    out = []
    for c in entry.possible_causes:
        cause = CAUSE_BY_ID.get(c.cause_id)
        name = cause.canonical_name_ar if cause else c.cause_id
        out.append(f"[{c.likelihood}] {name} ({c.cause_id})")
    return out


def flatten_entry(entry: KBEntry) -> dict[str, Any]:
    return {
        "symptom_id": entry.symptom_id,
        "symptom": entry.symptom,
        "normalized_symptom": entry.normalized_symptom,
        "family": entry.family,
        "family_ar": FAMILY_BY_KEY[entry.family].label_ar
        if entry.family in FAMILY_BY_KEY else "",
        "secondary_family": entry.secondary_family,
        "subsystem": ", ".join(entry.subsystem),
        "profile_id": entry.profile_id,
        "possible_causes": _bullets(cause_lines(entry)),
        "cause_ids": ", ".join(entry.cause_ids),
        "causes_common": ", ".join(
            c.cause_id for c in entry.causes_by_likelihood("common")),
        "n_causes": len(entry.possible_causes),
        "follow_up_questions": _bullets(
            q.question_ar for q in entry.follow_up_questions),
        "question_ids": ", ".join(q.question_id for q in entry.follow_up_questions),
        "diagnostic_checks": _bullets(
            f"{c.description_ar}"
            + ("" if c.user_safe else "  ⚠ غير آمن للمستخدم العادي")
            for c in entry.diagnostic_checks),
        "check_ids": ", ".join(c.check_id for c in entry.diagnostic_checks),
        "recommended_actions": _bullets(
            a.action_ar for a in entry.recommended_actions),
        "service_type": ", ".join(entry.service_type),
        "service_type_ar": ", ".join(
            SERVICE_TYPES.get(s, s) for s in entry.service_type),
        "safety_level": entry.safety_level,
        "stop_driving": entry.stop_driving,
        "safety_codes": ", ".join(entry.safety_codes),
        "vehicle_specificity": entry.vehicle_specificity,
        "confidence": entry.confidence,
        "review_priority": entry.review_priority,
        "review_reason": entry.review_reason,
        "concepts": ", ".join(entry.concepts),
        "dataset_frequency": entry.dataset_frequency,
        "dataset_example_cars": ", ".join(entry.dataset_example_cars),
        "dataset_labels_rejected": entry.dataset_labels_rejected,
        "source_notes": _bullets(entry.source_notes),
    }


def _write_excel(frame: pd.DataFrame, path: Path, sheet: str,
                 wide_columns=()) -> Path:
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        frame.to_excel(writer, index=False, sheet_name=sheet)
        ws = writer.sheets[sheet]
        from openpyxl.styles import Alignment

        for idx, col in enumerate(frame.columns, start=1):
            letter = ws.cell(row=1, column=idx).column_letter
            if col in wide_columns:
                ws.column_dimensions[letter].width = 60
            else:
                sample = frame[col].astype(str).head(300)
                longest = int(sample.str.len().max() or 12)
                ws.column_dimensions[letter].width = min(45, max(12, longest + 2))
        for row in ws.iter_rows(min_row=2):
            for cell in row:
                cell.alignment = Alignment(wrap_text=True, vertical="top")
        ws.freeze_panes = "B2"
    return path


# --------------------------------------------------------------------------
# Writers
# --------------------------------------------------------------------------
def write_kb_json(result: "BuildResult", paths: KnowledgePaths) -> Path:
    payload = result.kb.to_dict()
    payload["issues"] = [
        {"severity": i.severity, "code": i.code, "symptom_id": i.symptom_id,
         "message": i.message}
        for i in result.issues
    ]
    paths.kb_json.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=False),
        encoding=TEXT_ENCODING)
    return paths.kb_json


def write_kb_tables(result: "BuildResult", paths: KnowledgePaths) -> list[Path]:
    flat = pd.DataFrame([flatten_entry(e) for e in result.kb.entries])
    wide = ("symptom", "possible_causes", "follow_up_questions",
            "diagnostic_checks", "recommended_actions", "review_reason",
            "source_notes")
    written = [_write_excel(flat, paths.kb_xlsx, "knowledge_base", wide)]
    try:
        flat.to_parquet(paths.kb_parquet, index=False)
        written.append(paths.kb_parquet)
    except Exception as exc:  # pragma: no cover - optional engine
        print(f"[warn] parquet export skipped ({exc.__class__.__name__}: {exc})")
    return written


def write_inventory(result: "BuildResult", paths: KnowledgePaths) -> Path:
    columns = [
        "symptom_id", "symptom_original", "symptom_normalized", "frequency",
        "distinct_cars", "example_car_names", "family", "subsystem",
        "safety_candidate", "profile_id", "match_status",
        "phase1_diagnosis_components", "phase1_implausible_rows",
        "phase1_inconsistent_rows", "notes",
    ]
    inv = result.inventory[[c for c in columns if c in result.inventory.columns]]
    return _write_excel(inv, paths.symptoms_inventory, "symptoms",
                        ("symptom_original", "symptom_normalized", "notes",
                         "example_car_names"))


def write_aliases(paths: KnowledgePaths) -> Path:
    groups = build_alias_groups()
    payload = {
        "_meta": {
            "description": (
                "Surface phrasings grouped by machine concept. Keys without a "
                "prefix are symptom concepts; keys prefixed 'part:' are "
                "component names including transcription variants. Egyptian "
                "Arabic is listed first and is the primary asset — MSA and "
                "English are additions, not replacements."
            ),
            "languages": ["egyptian_arabic", "msa", "english", "mixed"],
            "concept_groups": len(SYMPTOM_CONCEPTS),
            "total_groups": len(groups),
        },
        "groups": groups,
    }
    paths.aliases_json.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding=TEXT_ENCODING)
    return paths.aliases_json


def write_review_queue(result: "BuildResult", paths: KnowledgePaths) -> Path:
    rows = []
    for entry in result.kb.entries:
        rows.append({
            "symptom_id": entry.symptom_id,
            "symptom": entry.symptom,
            "family": entry.family,
            "secondary_family": entry.secondary_family,
            "proposed_causes": _bullets(cause_lines(entry)),
            "follow_up_questions": _bullets(
                q.question_ar for q in entry.follow_up_questions),
            "diagnostic_checks": _bullets(
                c.description_ar for c in entry.diagnostic_checks),
            "recommended_actions": _bullets(
                a.action_ar for a in entry.recommended_actions),
            "safety_level": entry.safety_level,
            "stop_driving": entry.stop_driving,
            "service_type": ", ".join(
                SERVICE_TYPES.get(s, s) for s in entry.service_type),
            "vehicle_specificity": entry.vehicle_specificity,
            "review_priority": entry.review_priority,
            "review_reason": entry.review_reason,
            "dataset_frequency": entry.dataset_frequency,
            "Approved": "",
            "Mechanic Notes": "",
        })
    frame = pd.DataFrame(rows)
    frame["_rank"] = frame["review_priority"].map(
        {"P0": 0, "P1": 1, "P2": 2, "P3": 3}).fillna(9)
    frame["_safety"] = frame["safety_level"].map(SAFETY_ORDER).fillna(0)
    frame = frame.sort_values(
        ["_rank", "_safety", "dataset_frequency"],
        ascending=[True, False, False],
    ).drop(columns=["_rank", "_safety"]).reset_index(drop=True)
    return _write_excel(
        frame, paths.review_queue, "review",
        ("symptom", "proposed_causes", "follow_up_questions",
         "diagnostic_checks", "recommended_actions", "review_reason",
         "Mechanic Notes"))


def write_validation(result: "BuildResult", paths: KnowledgePaths) -> Path:
    by_severity: dict[str, list[dict[str, str]]] = {}
    for issue in result.issues:
        by_severity.setdefault(issue.severity, []).append({
            "code": issue.code,
            "symptom_id": issue.symptom_id,
            "message": issue.message,
        })
    paths.validation_json.write_text(
        json.dumps({"coverage": result.coverage, "issues": by_severity},
                   ensure_ascii=False, indent=2),
        encoding=TEXT_ENCODING)
    return paths.validation_json


# --------------------------------------------------------------------------
# Build report
# --------------------------------------------------------------------------
def _table(headers, rows) -> str:
    out = ["| " + " | ".join(headers) + " |",
           "|" + "|".join("---" for _ in headers) + "|"]
    for row in rows:
        out.append("| " + " | ".join(
            str(c).replace("|", "\\|").replace("\n", "<br>") for c in row) + " |")
    return "\n".join(out)


def build_report(result: "BuildResult", paths: KnowledgePaths) -> str:
    entries = result.kb.entries
    cov = result.coverage
    parts: list[str] = []
    add = parts.append

    def count(field: str) -> dict[str, int]:
        values = [getattr(e, field) for e in entries]
        return {v: values.count(v) for v in sorted(set(values))}

    add("# Phase 2 — Diagnostic Knowledge Base Build Report\n")
    add(f"Generated: `{result.kb.generated_at_utc}`  \n"
        f"KB version: `{result.kb.version}`  \n"
        f"Source inventory: `{result.kb.source['input_file']}`\n")
    add("> **Knowledge source policy.** The Phase 1 `Diagnosis` and "
        "`How to Fix the Problem` columns are *not* used as ground truth. They "
        "were shown to be randomly paired. Everything below is authored as "
        "automotive domain rules and is **pending mechanic review** — this KB "
        "is not certified.\n")

    add("## 1. Coverage\n")
    add(_table(["Metric", "Value"], [
        ("Canonical symptoms in inventory", cov["symptoms_expected"]),
        ("KB entries built", cov["symptoms_covered"]),
        ("Coverage", f"{cov['coverage_pct']}%"),
        ("Unmatched symptoms", len(result.unmatched)),
        ("Symptoms missing causes", cov["symptoms_missing_causes"]),
        ("Symptoms missing questions", cov["symptoms_missing_questions"]),
        ("Symptoms missing checks", cov["symptoms_missing_checks"]),
        ("Symptoms missing actions", cov["symptoms_missing_actions"]),
    ]))
    add("")

    add("## 2. Knowledge Size\n")
    add(_table(["Metric", "Value"], [
        ("Symptom families in use", cov["distinct_families"]),
        ("Cause ontology size", len(CAUSES)),
        ("Distinct causes actually used", cov["distinct_causes_used"]),
        ("Total possible-cause mappings", cov["total_cause_mappings"]),
        ("Average causes per symptom", cov["avg_causes_per_symptom"]),
        ("Average questions per symptom", cov["avg_questions_per_symptom"]),
        ("Average checks per symptom", cov["avg_checks_per_symptom"]),
        ("Question bank size", len(QUESTIONS)),
        ("Check bank size", len(CHECKS)),
        ("Safety message templates", len(SAFETY_RULES)),
        ("Alias groups", len(build_alias_groups())),
        ("Clinical profiles", len({e.profile_id for e in entries})),
    ]))
    add("")

    add("## 3. Family Distribution\n")
    fam_counts = count("family")
    add(_table(["Family", "Arabic", "Symptoms"], [
        (f, FAMILY_BY_KEY[f].label_ar if f in FAMILY_BY_KEY else "", n)
        for f, n in sorted(fam_counts.items(), key=lambda kv: -kv[1])
    ]))
    secondaries = {e.secondary_family for e in entries if e.secondary_family}
    add(f"\nSecondary families in use: `{sorted(secondaries)}`\n")

    add("## 4. Safety Distribution\n")
    safety = count("safety_level")
    add(_table(["safety_level", "Symptoms", "Share"], [
        (lvl, safety.get(lvl, 0),
         f"{100 * safety.get(lvl, 0) / max(len(entries), 1):.1f}%")
        for lvl in ("normal", "attention", "urgent", "critical")
    ]))
    stop = sum(1 for e in entries if e.stop_driving)
    add(f"\n`stop_driving = true`: **{stop}** symptoms.\n")
    add("**Stop-driving symptoms**\n")
    add(_table(["symptom_id", "Symptom", "Family", "Safety codes"], [
        (e.symptom_id, e.symptom, e.family, ", ".join(e.safety_codes))
        for e in entries if e.stop_driving
    ]))
    add("")

    add("## 5. Mechanic Review Queue\n")
    prio = count("review_priority")
    add(_table(["Priority", "Meaning", "Symptoms"], [
        ("P0", "Safety-critical — review first", prio.get("P0", 0)),
        ("P1", "Ambiguous, urgent or wide differential", prio.get("P1", 0)),
        ("P2", "Routine curation review", prio.get("P2", 0)),
        ("P3", "Low risk, narrow differential", prio.get("P3", 0)),
    ]))
    add("")

    add("## 6. Validation\n")
    sev: dict[str, int] = {}
    for issue in result.issues:
        sev[issue.severity] = sev.get(issue.severity, 0) + 1
    add(_table(["Severity", "Count"], sorted(sev.items())) if sev
        else "No issues raised.")
    codes: dict[str, int] = {}
    for issue in result.issues:
        codes[issue.code] = codes.get(issue.code, 0) + 1
    if codes:
        add("\n**Issue codes**\n")
        add(_table(["Code", "Count"],
                   sorted(codes.items(), key=lambda kv: -kv[1])))
    add("")

    add("## 7. Cause Ontology\n")
    used = {c.cause_id for e in entries for c in e.possible_causes}
    by_sub: dict[str, list[str]] = {}
    for cause in CAUSES:
        by_sub.setdefault(cause.subsystem, []).append(cause.cause_id)
    add(_table(["Subsystem", "Arabic", "Causes", "Used"], [
        (sub, SUBSYSTEMS.get(sub, ""), len(ids),
         sum(1 for i in ids if i in used))
        for sub, ids in sorted(by_sub.items())
    ]))
    unused = sorted(c.cause_id for c in CAUSES if c.cause_id not in used)
    if unused:
        add(f"\nDefined but unused by the current 220 symptoms: `{unused}`. "
            "Kept because the conversational layer will reach them through "
            "follow-up answers, not through the opening symptom.\n")

    add("## 8. What Phase 1 Contributed\n")
    rejected = sum(e.dataset_labels_rejected for e in entries)
    supported = sum(
        1 for e in entries for c in e.possible_causes
        if c.source_type == "existing_dataset_supported")
    total_mappings = cov["total_cause_mappings"]
    add(_table(["Contribution", "Value"], [
        ("Canonical Egyptian-Arabic symptom strings reused", len(entries)),
        ("Cause mappings the old labels happen to agree with",
         f"{supported} of {total_mappings} "
         f"({100 * supported / max(total_mappings, 1):.1f}%)"),
        ("Phase 1 rows whose diagnosis was rejected as implausible", rejected),
    ]))
    add("\nAgreement is *recorded*, not relied on: a cause is in this KB because "
        "the domain rule puts it there, and the old label agreeing is a "
        "coincidence worth noting rather than evidence.\n")

    add("## 9. Artefacts\n")
    add(_table(["File", "Contents"], [
        (f"`{paths.symptoms_inventory.relative_to(paths.root).as_posix()}`",
         "Canonical symptom inventory with stable IDs and provenance"),
        (f"`{paths.kb_json.relative_to(paths.root).as_posix()}`",
         "Full nested knowledge base"),
        (f"`{paths.kb_xlsx.relative_to(paths.root).as_posix()}`",
         "Flattened KB for spreadsheet review"),
        (f"`{paths.kb_parquet.relative_to(paths.root).as_posix()}`",
         "Flattened KB, Parquet (if pyarrow is available)"),
        (f"`{paths.aliases_json.relative_to(paths.root).as_posix()}`",
         "Symptom concept and component alias groups"),
        (f"`{paths.review_queue.relative_to(paths.root).as_posix()}`",
         "Mechanic review queue, P0 first, with blank Approved / Notes columns"),
        (f"`{paths.validation_json.relative_to(paths.root).as_posix()}`",
         "Machine-readable validation output"),
    ]))
    add("")

    add("## 10. Status\n")
    blocking = [i for i in result.issues if i.severity in ("ERROR",
                                                           "CONTRADICTION")]
    if blocking or result.unmatched or cov["coverage_pct"] < 100:
        add("### `KNOWLEDGE_BUILD_INCOMPLETE`\n")
        if result.unmatched:
            add(f"- {len(result.unmatched)} symptom(s) matched no profile.")
        if blocking:
            add(f"- {len(blocking)} blocking validation issue(s).")
    else:
        add("### `READY_FOR_MECHANIC_REVIEW`\n")
        add("Every canonical symptom has a differential, discriminating "
            "questions, checks with safety flags, a routed service type and a "
            "safety level. Structural validation and contradiction checks pass.\n")
        add("This is **not** production-ready. No entry has been validated by a "
            "qualified mechanic, and the safety-critical entries "
            f"({prio.get('P0', 0)} at P0) must be signed off before any of this "
            "reaches a user.")
    return "\n".join(parts) + "\n"


def write_report(result: "BuildResult", paths: KnowledgePaths) -> Path:
    paths.build_report_md.write_text(
        build_report(result, paths), encoding=TEXT_ENCODING)
    return paths.build_report_md


def write_all(result: "BuildResult", paths: KnowledgePaths) -> list[Path]:
    paths.ensure()
    written: list[Path] = [
        write_inventory(result, paths),
        write_kb_json(result, paths),
        *write_kb_tables(result, paths),
        write_aliases(paths),
        write_review_queue(result, paths),
        write_validation(result, paths),
        write_report(result, paths),
    ]
    return written
