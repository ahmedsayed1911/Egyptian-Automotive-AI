"""Build the curated knowledge base from the Phase 1 symptom inventory.

    python -m src.knowledge.builder --input data/processed/automotive_faults_cleaned.xlsx

Phase 1 supplies exactly three things and nothing else:

* the canonical symptom strings (the valuable Egyptian-Arabic phrasing),
* how often each was reported and on which cars,
* an *evidence* signal about whether the old labels agreed with the new
  curation — recorded, never obeyed.

The diagnostic content itself comes from ``profiles.py`` / ``cause_ontology.py``
and is authored as domain rules. The build is deterministic: same input file,
byte-identical JSON output.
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

from src.data_quality.normalize import normalize_text

from .cause_ontology import CAUSE_BY_ID, service_types_of
from .classifier import Match, classify
from .families import FAMILY_BY_KEY, SERVICE_TYPES
from .profiles import Profile
from .question_bank import ACTION_BY_ID, CHECK_BY_ID, QUESTION_BY_ID
from .safety_rules import escalate, level_for_codes, stop_driving_for_codes
from .schemas import (
    CauseRef,
    DiagnosticCheck,
    FollowUpQuestion,
    KBEntry,
    KnowledgeBase,
    RecommendedAction,
    SAFETY_ORDER,
)
from .symptom_ontology import build_alias_groups, detect_concepts

KB_VERSION = "2.5.0"
SCHEMA_VERSION = "2.5"
PHASE = "2.5"
#: Nothing in this pipeline may set this to anything else. Only a human writing
#: into the mechanic workbook can change an entry's approval state.
APPROVAL_STATUS = "UNVALIDATED_BY_MECHANIC"

#: Columns the builder reads from the Phase 1 cleaned dataset.
COL_SYMPTOM = "problem_original"
COL_CAR = "car_name"
COL_DIAG_COMPONENTS = "diagnosis_components"
COL_PD_PLAUSIBILITY = "problem_diagnosis_plausibility"
COL_DS_CONSISTENCY = "diagnosis_solution_consistency"


@dataclass
class BuildResult:
    kb: KnowledgeBase
    inventory: pd.DataFrame
    issues: list
    coverage: dict[str, Any]
    unmatched: list[str]
    #: Phase 2.5 automated pre-review, one record per entry.
    decisions: list = field(default_factory=list)
    written: list[Path] = None  # type: ignore[assignment]


# --------------------------------------------------------------------------
# Symptom inventory
# --------------------------------------------------------------------------
def extract_inventory(frame: pd.DataFrame) -> pd.DataFrame:
    """One row per distinct symptom string, with Phase 1 provenance attached.

    IDs are assigned after sorting on the *normalized* text so they do not
    depend on row order in the source workbook.
    """
    work = frame.copy()
    work["_normalized"] = work[COL_SYMPTOM].map(
        lambda t: normalize_text(t, fold_teh_marbuta=True, fold_hamza_seats=True)
    )

    rows: list[dict[str, Any]] = []
    for symptom, sub in work.groupby(COL_SYMPTOM, sort=True):
        cars = sorted(sub[COL_CAR].dropna().astype(str).unique())
        components: set[str] = set()
        if COL_DIAG_COMPONENTS in sub.columns:
            for value in sub[COL_DIAG_COMPONENTS].dropna().astype(str):
                components.update(c for c in value.split(", ") if c)
        implausible = 0
        if COL_PD_PLAUSIBILITY in sub.columns:
            implausible = int((sub[COL_PD_PLAUSIBILITY] == "IMPLAUSIBLE").sum())
        inconsistent = 0
        if COL_DS_CONSISTENCY in sub.columns:
            inconsistent = int((sub[COL_DS_CONSISTENCY] != "CONSISTENT").sum())
        rows.append({
            "symptom_original": str(symptom),
            "symptom_normalized": sub["_normalized"].iat[0],
            "frequency": int(len(sub)),
            "distinct_cars": len(cars),
            "example_car_names": ", ".join(cars[:5]),
            "phase1_diagnosis_components": ", ".join(sorted(components)),
            "phase1_implausible_rows": implausible,
            "phase1_inconsistent_rows": inconsistent,
        })

    inventory = pd.DataFrame(rows).sort_values(
        "symptom_normalized", kind="stable"
    ).reset_index(drop=True)
    inventory.insert(0, "symptom_id",
                     [f"SYM{i + 1:04d}" for i in range(len(inventory))])
    return inventory


# --------------------------------------------------------------------------
# Entry assembly
# --------------------------------------------------------------------------
def _review_priority(profile: Profile, safety_level: str, stop_driving: bool,
                     match: Match, n_causes: int) -> tuple[str, str]:
    """Escalate the profile's baseline priority with per-symptom evidence."""
    reasons: list[str] = []
    priority = profile.review_priority
    if profile.review_reason:
        reasons.append(profile.review_reason)

    if safety_level == "critical" or stop_driving:
        priority = "P0"
        reasons.append("Safety-critical: the entry tells the driver to stop.")
    elif safety_level == "urgent" and priority not in ("P0",):
        priority = min(priority, "P1")
        reasons.append("Urgent safety level.")

    if match.ambiguous:
        priority = min(priority, "P1")
        reasons.append(
            f"Symptom wording matched '{profile.profile_id}' and "
            f"'{match.runner_up}' equally well; the tie was broken by priority, "
            "not by evidence."
        )
    if n_causes >= 7:
        priority = min(priority, "P1")
        reasons.append(f"Wide differential ({n_causes} causes).")
    if profile.vehicle_specificity != "generic":
        priority = min(priority, "P1")
        reasons.append("Vehicle-specific knowledge involved.")

    if priority == "P2" and safety_level == "normal" and n_causes <= 4:
        priority = "P3"

    return priority, " ".join(dict.fromkeys(reasons)) or "Routine curation review."


def build_entry(row: pd.Series, match: Match) -> KBEntry:
    profile = match.profile

    dataset_components = {
        c for c in str(row["phase1_diagnosis_components"]).split(", ") if c
    }

    causes: list[CauseRef] = []
    for pc in profile.causes:
        cause = CAUSE_BY_ID[pc.cause_id]
        supported = cause.component in dataset_components
        causes.append(CauseRef(
            cause_id=pc.cause_id,
            likelihood=pc.likelihood,
            evidence_for=list(pc.evidence_for),
            evidence_against=list(pc.evidence_against),
            requires_professional_check=pc.requires_professional_check,
            source_type=("existing_dataset_supported" if supported
                         else "automotive_domain_rule"),
            note_ar=cause.mechanism_ar,
        ))

    questions = [
        FollowUpQuestion(
            question_id=q.question_id,
            question_ar=q.question_ar,
            purpose=q.purpose,
            discriminates=list(q.discriminates),
        )
        for q in (QUESTION_BY_ID[qid] for qid in profile.questions)
    ]
    checks = [
        DiagnosticCheck(
            check_id=c.check_id,
            description_ar=c.description_ar,
            difficulty=c.difficulty,
            user_safe=c.user_safe,
            safety_note_ar=c.safety_note_ar,
            tools_ar=c.tools_ar,
            requires_engine_running=c.requires_engine_running,
            requires_vehicle_lifting=c.requires_vehicle_lifting,
            requires_hot_engine_access=c.requires_hot_engine_access,
            requires_electrical_measurement=c.requires_electrical_measurement,
            requires_fuel_system_access=c.requires_fuel_system_access,
            requires_brake_disassembly=c.requires_brake_disassembly,
            engine_must_be_cold=c.engine_must_be_cold,
        )
        for c in (CHECK_BY_ID[cid] for cid in profile.checks)
    ]
    actions = [
        RecommendedAction(
            action_id=a.action_id,
            action_ar=a.action_ar,
            urgency=a.urgency,
            service_type=a.service_type,
            mobility=a.mobility,
        )
        for a in (ACTION_BY_ID[aid] for aid in profile.actions)
    ]

    # Safety is the maximum of three independent floors, never a single source.
    safety_level = profile.safety_level
    safety_level = escalate(safety_level, level_for_codes(profile.safety_codes))
    for cref in causes:
        if cref.likelihood == "common":
            safety_level = escalate(
                safety_level, CAUSE_BY_ID[cref.cause_id].default_safety_level)
    stop_driving = profile.stop_driving or stop_driving_for_codes(
        profile.safety_codes)
    if stop_driving:
        safety_level = escalate(safety_level, "critical")

    service_type = service_types_of([c.cause_id for c in causes])
    for action in actions:
        if action.service_type not in service_type:
            service_type.append(action.service_type)

    priority, reason = _review_priority(
        profile, safety_level, stop_driving, match, len(causes))

    source_notes = list(profile.notes)
    if int(row["phase1_implausible_rows"]):
        source_notes.append(
            f"existing_dataset_rejected: {int(row['phase1_implausible_rows'])} of "
            f"{int(row['frequency'])} Phase 1 rows for this symptom carried a "
            "diagnosis from a system that cannot produce it."
        )
    supported = sum(
        1 for c in causes if c.source_type == "existing_dataset_supported")
    if supported:
        source_notes.append(
            f"{supported} curated cause(s) happen to coincide with components "
            "the Phase 1 labels named for this symptom (agreement noted, not "
            "relied upon)."
        )
    if match.ambiguous:
        source_notes.append(
            f"manual_review_required: wording also matched '{match.runner_up}'."
        )

    return KBEntry(
        symptom_id=str(row["symptom_id"]),
        symptom=str(row["symptom_original"]),
        normalized_symptom=str(row["symptom_normalized"]),
        family=profile.family,
        secondary_family=profile.secondary_family,
        subsystem=list(profile.subsystems),
        profile_id=profile.profile_id,
        aliases=sorted(set(match.matched_cues)),
        concepts=detect_concepts(row["symptom_original"]),
        possible_causes=causes,
        follow_up_questions=questions,
        diagnostic_checks=checks,
        recommended_actions=actions,
        service_type=service_type,
        safety_level=safety_level,
        stop_driving=stop_driving,
        safety_codes=list(profile.safety_codes),
        vehicle_specificity=profile.vehicle_specificity,
        confidence="curated",
        review_priority=priority,
        review_reason=reason,
        dataset_frequency=int(row["frequency"]),
        dataset_example_cars=[
            c for c in str(row["example_car_names"]).split(", ") if c],
        dataset_labels_rejected=int(row["phase1_implausible_rows"]),
        source_notes=source_notes,
    )


def build_knowledge_base(input_path: Path) -> BuildResult:
    from .safety_rules import safety_messages
    from .validators import coverage_report, validate_all

    frame = pd.read_excel(input_path)
    missing = [c for c in (COL_SYMPTOM, COL_CAR) if c not in frame.columns]
    if missing:
        raise ValueError(
            f"{input_path} is missing required column(s) {missing}. "
            "Run the Phase 1 audit first."
        )

    inventory = extract_inventory(frame)

    entries: list[KBEntry] = []
    unmatched: list[str] = []
    profiles_used: list[str] = []
    matched_flags: list[str] = []
    for _, row in inventory.iterrows():
        match = classify(row["symptom_original"])
        if match is None:
            unmatched.append(str(row["symptom_original"]))
            profiles_used.append("")
            matched_flags.append("UNMATCHED")
            continue
        entries.append(build_entry(row, match))
        profiles_used.append(match.profile.profile_id)
        matched_flags.append("AMBIGUOUS" if match.ambiguous else "OK")

    inventory["profile_id"] = profiles_used
    inventory["match_status"] = matched_flags
    inventory["family"] = [
        next((e.family for e in entries if e.symptom_id == sid), "")
        for sid in inventory["symptom_id"]
    ]
    inventory["subsystem"] = [
        ", ".join(next((e.subsystem for e in entries if e.symptom_id == sid), []))
        for sid in inventory["symptom_id"]
    ]
    inventory["safety_candidate"] = [
        next((e.safety_level for e in entries if e.symptom_id == sid), "unknown")
        for sid in inventory["symptom_id"]
    ]
    inventory["notes"] = [
        next((e.review_reason for e in entries if e.symptom_id == sid), "")
        for sid in inventory["symptom_id"]
    ]

    issues = validate_all(entries)
    coverage = coverage_report(entries, len(inventory))

    from .red_flags import RED_FLAGS
    from .review import review_all, summarise

    decisions = review_all(entries)
    coverage["automated_review"] = summarise(decisions)
    coverage["red_flags"] = len(RED_FLAGS)

    kb = KnowledgeBase(
        version=KB_VERSION,
        generated_at_utc=datetime.now(timezone.utc).isoformat(),
        source={
            "input_file": str(input_path),
            "phase": PHASE,
            "schema_version": SCHEMA_VERSION,
            "kb_version": KB_VERSION,
            "approval_status": APPROVAL_STATUS,
            "policy": (
                "Phase 1 Diagnosis / How to Fix the Problem columns are treated "
                "as unverified evidence only. All diagnostic content here is "
                "authored as automotive domain rules and is pending mechanic "
                "review. No entry in this file has been approved by a "
                "qualified mechanic."
            ),
        },
        entries=entries,
        safety_messages=safety_messages(),
        statistics=coverage,
    )
    return BuildResult(kb, inventory, issues, coverage, unmatched,
                       decisions=decisions)


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------
def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m src.knowledge.builder",
        description="Build the Phase 2 automotive diagnostic knowledge base.",
    )
    parser.add_argument(
        "--input", type=Path,
        default=Path("data/processed/automotive_faults_cleaned.xlsx"),
        help="Phase 1 cleaned dataset (read-only).")
    parser.add_argument(
        "--output-dir", type=Path, default=None,
        help="Project root containing data/. Defaults to the current directory.")
    parser.add_argument(
        "--dry-run", action="store_true",
        help="Validate and report without writing any artefact.")
    parser.add_argument(
        "--allow-issues", action="store_true",
        help="Write artefacts even when blocking issues are present. Intended "
             "for inspecting a failing build, never for shipping one.")
    return parser


def main(argv: list[str] | None = None) -> int:
    from .export import KnowledgePaths, write_all
    from .validators import blocking_issues

    args = build_arg_parser().parse_args(argv)
    root = args.output_dir or Path.cwd()
    if root.name == "data":
        root = root.parent if str(root.parent) else Path(".")

    result = build_knowledge_base(args.input)
    blocking = blocking_issues(result.issues)

    print(f"symptoms in inventory   : {len(result.inventory)}")
    print(f"KB entries built        : {len(result.kb.entries)}")
    print(f"unmatched symptoms      : {len(result.unmatched)}")
    print(f"coverage                : {result.coverage['coverage_pct']}%")
    print(f"distinct causes used    : {result.coverage['distinct_causes_used']}")
    print(f"avg causes per symptom  : {result.coverage['avg_causes_per_symptom']}")
    print(f"blocking issues         : {len(blocking)}")
    warnings = [i for i in result.issues if i.severity == "WARNING"]
    print(f"warnings                : {len(warnings)}")

    for issue in blocking[:25]:
        print(f"  {issue}")
    if len(blocking) > 25:
        print(f"  ... and {len(blocking) - 25} more")

    if blocking and not args.allow_issues:
        print("\nBuild FAILED: blocking issues must be resolved. "
              "Nothing was written.")
        return 1

    if args.dry_run:
        print("\nDry run — nothing written.")
        return 0

    from .phase25_export import (
        Phase25Paths,
        write_review_json,
        write_review_sample,
        write_workbook,
    )
    from .phase25_report import write_reports

    paths = KnowledgePaths(root=root)
    result.written = write_all(result, paths)

    p25 = Phase25Paths(root=root)
    p25.ensure()
    result.written.extend([
        write_workbook(result, p25),
        write_review_sample(result, p25),
        write_review_json(result, p25),
        *write_reports(result, p25),
    ])

    review = result.coverage.get("automated_review", {})
    print(f"red flags               : {result.coverage.get('red_flags', 0)}")
    print(f"review: mechanic needed : {review.get('requiring_mechanic', 0)}")
    print(f"review: approved        : {review.get('approved', 0)}")
    print(f"artefacts written       : {len(result.written)}")
    print(f"report                  : {paths.build_report_md}")
    print(f"phase 2.5 report        : {p25.validation_report}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
