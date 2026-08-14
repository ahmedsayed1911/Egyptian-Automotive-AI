"""Structural, referential and contradiction validation for the knowledge base.

Three tiers, because they fail for different reasons and deserve different
responses:

``ERROR``    the KB is structurally broken (dangling cause id, duplicate
             symptom id, invalid enum). The build fails.
``CONTRADICTION`` the KB is well-formed but says something a mechanic would
             reject (an overheating symptom whose only causes are window
             regulators; a brake failure marked ``normal``). The build fails —
             this is the class of defect Phase 1 was built to catch, and
             shipping it would be worse than shipping nothing.
``WARNING``  something worth a human's eye but not wrong (an unused cause, an
             ambiguous classification).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from .cause_ontology import CAUSE_BY_ID, CAUSES, is_valid_cause
from .families import (
    NON_DRIVING_SERVICES,
    is_valid_family,
    is_valid_service_type,
    is_valid_subsystem,
    is_valid_vehicle_specificity,
    plausible_subsystems,
)
from .question_bank import ACTION_BY_ID, CHECK_BY_ID, QUESTION_BY_ID
from .safety_rules import SAFETY_CODES, SAFETY_RULE_BY_CODE
from .schemas import (
    CONFIDENCE_LEVELS,
    DIFFICULTIES,
    KBEntry,
    LIKELIHOODS,
    REVIEW_PRIORITIES,
    SAFETY_LEVELS,
    SAFETY_ORDER,
    SOURCE_TYPES,
)

ERROR = "ERROR"
CONTRADICTION = "CONTRADICTION"
WARNING = "WARNING"

BLOCKING = (ERROR, CONTRADICTION)


@dataclass(frozen=True)
class Issue:
    severity: str
    code: str
    symptom_id: str
    message: str

    def __str__(self) -> str:  # pragma: no cover - display only
        return f"[{self.severity}] {self.code} {self.symptom_id}: {self.message}"


# --------------------------------------------------------------------------
# Structural / referential
# --------------------------------------------------------------------------
def validate_entry(entry: KBEntry) -> list[Issue]:
    issues: list[Issue] = []

    def err(code: str, message: str) -> None:
        issues.append(Issue(ERROR, code, entry.symptom_id, message))

    def bad(code: str, message: str) -> None:
        issues.append(Issue(CONTRADICTION, code, entry.symptom_id, message))

    # ---- identity and vocabulary ----------------------------------------
    if not entry.symptom_id:
        err("MISSING_ID", "symptom_id is empty")
    if not entry.symptom.strip():
        err("MISSING_SYMPTOM", "symptom text is empty")
    if not is_valid_family(entry.family):
        err("BAD_FAMILY", f"unknown family {entry.family!r}")
    if entry.secondary_family and not is_valid_family(entry.secondary_family):
        err("BAD_FAMILY", f"unknown secondary_family {entry.secondary_family!r}")
    if entry.secondary_family == entry.family:
        err("BAD_FAMILY", "secondary_family duplicates family")
    for sub in entry.subsystem:
        if not is_valid_subsystem(sub):
            err("BAD_SUBSYSTEM", f"unknown subsystem {sub!r}")
    for svc in entry.service_type:
        if not is_valid_service_type(svc):
            err("BAD_SERVICE_TYPE", f"unknown service_type {svc!r}")
    if entry.safety_level not in SAFETY_LEVELS:
        err("BAD_SAFETY_LEVEL", f"unknown safety_level {entry.safety_level!r}")
    if not is_valid_vehicle_specificity(entry.vehicle_specificity):
        err("BAD_SPECIFICITY",
            f"unknown vehicle_specificity {entry.vehicle_specificity!r}")
    if entry.confidence not in CONFIDENCE_LEVELS:
        err("BAD_CONFIDENCE", f"unknown confidence {entry.confidence!r}")
    if entry.review_priority not in REVIEW_PRIORITIES:
        err("BAD_REVIEW_PRIORITY",
            f"unknown review_priority {entry.review_priority!r}")

    # ---- causes ----------------------------------------------------------
    if not entry.possible_causes:
        err("NO_CAUSES", "entry has no possible causes")
    seen_causes: set[str] = set()
    for cause in entry.possible_causes:
        if not is_valid_cause(cause.cause_id):
            err("BAD_CAUSE_REF", f"unknown cause_id {cause.cause_id!r}")
            continue
        if cause.cause_id in seen_causes:
            err("DUPLICATE_CAUSE", f"cause {cause.cause_id} listed twice")
        seen_causes.add(cause.cause_id)
        if cause.likelihood not in LIKELIHOODS:
            err("BAD_LIKELIHOOD",
                f"{cause.cause_id} has likelihood {cause.likelihood!r}")
        if cause.source_type not in SOURCE_TYPES:
            err("BAD_SOURCE_TYPE",
                f"{cause.cause_id} has source_type {cause.source_type!r}")
    if len(entry.possible_causes) > 8:
        issues.append(Issue(
            WARNING, "TOO_MANY_CAUSES", entry.symptom_id,
            f"{len(entry.possible_causes)} causes — a differential this wide is "
            "hard to narrow by conversation",
        ))

    # ---- questions / checks / actions ------------------------------------
    seen_q: set[str] = set()
    for q in entry.follow_up_questions:
        if q.question_id in seen_q:
            err("DUPLICATE_QUESTION", f"question {q.question_id} listed twice")
        seen_q.add(q.question_id)
        if q.question_id not in QUESTION_BY_ID:
            err("BAD_QUESTION_REF", f"unknown question_id {q.question_id!r}")
        if not q.question_ar.strip():
            err("EMPTY_QUESTION", f"{q.question_id} has no Arabic text")
        for cid in q.discriminates:
            if not is_valid_cause(cid):
                err("BAD_CAUSE_REF",
                    f"question {q.question_id} discriminates unknown {cid!r}")

    seen_c: set[str] = set()
    for c in entry.diagnostic_checks:
        if c.check_id in seen_c:
            err("DUPLICATE_CHECK", f"check {c.check_id} listed twice")
        seen_c.add(c.check_id)
        if c.check_id not in CHECK_BY_ID:
            err("BAD_CHECK_REF", f"unknown check_id {c.check_id!r}")
        if c.difficulty not in DIFFICULTIES:
            err("BAD_DIFFICULTY", f"{c.check_id} has difficulty {c.difficulty!r}")
        if not c.user_safe and not c.safety_note_ar.strip():
            bad("UNSAFE_CHECK_NO_NOTE",
                f"{c.check_id} is marked unsafe but carries no safety note")
        if c.difficulty == "workshop" and c.user_safe:
            bad("WORKSHOP_CHECK_MARKED_SAFE",
                f"{c.check_id} is a workshop procedure but marked user_safe")

    seen_a: set[str] = set()
    for a in entry.recommended_actions:
        if a.action_id in seen_a:
            err("DUPLICATE_ACTION", f"action {a.action_id} listed twice")
        seen_a.add(a.action_id)
        if a.action_id not in ACTION_BY_ID:
            err("BAD_ACTION_REF", f"unknown action_id {a.action_id!r}")
        if not is_valid_service_type(a.service_type):
            err("BAD_SERVICE_TYPE",
                f"action {a.action_id} routes to unknown {a.service_type!r}")

    for code in entry.safety_codes:
        if code not in SAFETY_CODES:
            err("BAD_SAFETY_CODE", f"unknown safety_code {code!r}")

    if not entry.follow_up_questions:
        issues.append(Issue(WARNING, "NO_QUESTIONS", entry.symptom_id,
                            "no follow-up questions — cannot narrow by dialogue"))
    if not entry.diagnostic_checks:
        issues.append(Issue(WARNING, "NO_CHECKS", entry.symptom_id,
                            "no diagnostic checks"))

    return issues


# --------------------------------------------------------------------------
# Contradiction detection
# --------------------------------------------------------------------------
#: Safety codes whose presence forbids a level below the stated floor.
_CODE_FLOOR = {code: rule.level for code, rule in SAFETY_RULE_BY_CODE.items()}


def detect_contradictions(entry: KBEntry) -> list[Issue]:
    """Catch entries that are well-formed but mechanically indefensible."""
    issues: list[Issue] = []

    def bad(code: str, message: str) -> None:
        issues.append(Issue(CONTRADICTION, code, entry.symptom_id, message))

    valid_causes = [c for c in entry.possible_causes if is_valid_cause(c.cause_id)]
    if not valid_causes:
        return issues

    # 1. Every cause must sit in a subsystem the family can plausibly involve.
    allowed = plausible_subsystems(entry.family)
    if allowed:
        for cause in valid_causes:
            subsystem = CAUSE_BY_ID[cause.cause_id].subsystem
            if subsystem not in allowed:
                bad("CAUSE_SUBSYSTEM_IMPLAUSIBLE",
                    f"{cause.cause_id} is in subsystem '{subsystem}', which "
                    f"cannot produce '{entry.family}' symptoms "
                    f"(allowed: {sorted(allowed)})")

    # 2. The entry's level must not sit below any `common` cause's own floor,
    #    nor below the floor implied by its safety codes.
    entry_rank = SAFETY_ORDER.get(entry.safety_level, 0)
    for cause in valid_causes:
        if cause.likelihood != "common":
            continue
        floor = CAUSE_BY_ID[cause.cause_id].default_safety_level
        if SAFETY_ORDER.get(floor, 0) > entry_rank:
            bad("SAFETY_BELOW_CAUSE_FLOOR",
                f"safety_level '{entry.safety_level}' is below the '{floor}' "
                f"floor of common cause {cause.cause_id}")
    for code in entry.safety_codes:
        floor = _CODE_FLOOR.get(code)
        if floor and SAFETY_ORDER.get(floor, 0) > entry_rank:
            bad("SAFETY_BELOW_CODE_FLOOR",
                f"safety_level '{entry.safety_level}' is below the '{floor}' "
                f"floor of safety code {code}")

    # 3. stop_driving must be consistent in both directions. `critical` in this
    #    product's vocabulary means "there is danger now", so an entry cannot be
    #    critical while also telling the driver to carry on to a workshop.
    if entry.stop_driving and entry.safety_level != "critical":
        bad("STOP_DRIVING_NOT_CRITICAL",
            f"stop_driving is true but safety_level is '{entry.safety_level}'")
    if entry.safety_level == "critical" and not entry.stop_driving:
        bad("CRITICAL_WITHOUT_STOP_DRIVING",
            "safety_level is 'critical' but the entry still lets the driver "
            "continue — use 'urgent' for faults that are serious but drivable")
    for code in entry.safety_codes:
        rule = SAFETY_RULE_BY_CODE.get(code)
        if rule and rule.stop_driving and not entry.stop_driving:
            bad("STOP_DRIVING_NOT_PROPAGATED",
                f"safety code {code} requires stop_driving but the entry says "
                "it is safe to continue")

    # 4. Named hazard classes can never be `normal`.
    hazard_families = {"brakes"}
    if entry.family in hazard_families and entry.safety_level == "normal":
        bad("HAZARD_FAMILY_MARKED_NORMAL",
            f"family '{entry.family}' can never be safety_level 'normal'")
    hazard_causes = {
        "CAUSE_BRAKE_FLUID_LEAK", "CAUSE_BRAKE_MASTER_CYLINDER",
        "CAUSE_BRAKE_HOSE", "CAUSE_HEAD_GASKET", "CAUSE_ACCESSORY_BELT",
    }
    named = {c.cause_id for c in valid_causes} & hazard_causes
    if named and entry.safety_level == "normal":
        bad("HAZARD_CAUSE_MARKED_NORMAL",
            f"safety_level 'normal' with hazard causes {sorted(named)}")

    # 5. Service routing must be reachable from the causes.
    cause_services = {CAUSE_BY_ID[c.cause_id].service_type for c in valid_causes}
    if entry.service_type and not set(entry.service_type) & cause_services:
        bad("SERVICE_TYPE_UNREACHABLE",
            f"service_type {entry.service_type} matches none of the services "
            f"implied by the causes {sorted(cause_services)}")

    # 6. A `critical` entry must offer an immediate action.
    if entry.safety_level == "critical":
        urgencies = {a.urgency for a in entry.recommended_actions}
        if "immediate" not in urgencies:
            bad("CRITICAL_WITHOUT_IMMEDIATE_ACTION",
                "safety_level 'critical' but no action with urgency 'immediate'")

    # ---- Phase 2.5 rules ---------------------------------------------------
    # 7. A stop-driving entry must never also tell the driver to drive.
    if entry.stop_driving:
        for action in entry.recommended_actions:
            if action.mobility == "drive_ok":
                bad("STOP_DRIVING_SAYS_DRIVE",
                    f"stop_driving is true but action {action.action_id} has "
                    "mobility 'drive_ok' — the entry tells the driver both to "
                    "stop and to carry on")
        if not set(entry.service_type) & NON_DRIVING_SERVICES:
            bad("STOP_DRIVING_WITHOUT_RECOVERY",
                "stop_driving is true but no towing / roadside / emergency "
                f"route is offered (routes: {sorted(entry.service_type)})")

    # 8. Hazardous procedures may never reach the user as casual DIY steps.
    for check in entry.diagnostic_checks:
        bank = CHECK_BY_ID.get(check.check_id)
        if bank is None:
            continue
        blocking_hazards = [
            name for name, on in (
                ("hot engine access", bank.requires_hot_engine_access),
                ("vehicle lifting", bank.requires_vehicle_lifting),
                ("brake disassembly", bank.requires_brake_disassembly),
            ) if on
        ]
        if blocking_hazards and bank.user_safe:
            bad("HAZARDOUS_CHECK_MARKED_SAFE",
                f"{bank.check_id} requires {blocking_hazards} but is marked "
                "user_safe")
        if (bank.requires_fuel_system_access and bank.requires_engine_running
                and bank.user_safe):
            bad("FUEL_CHECK_WITH_ENGINE_RUNNING",
                f"{bank.check_id} opens the fuel system with the engine running "
                "and is marked user_safe")
        if bank.requires_engine_running and not bank.safety_note_ar.strip():
            bad("ENGINE_RUNNING_CHECK_NO_NOTE",
                f"{bank.check_id} runs the engine without a safety note")
        if bank.engine_must_be_cold and "بارد" not in (
                bank.safety_note_ar + bank.description_ar):
            bad("COLD_ENGINE_NOT_STATED",
                f"{bank.check_id} is only valid and safe on a cold engine but "
                "never says so in Arabic")

    # 9. Cooling entries must not expose a hot-system check at all.
    if entry.family in ("cooling", "overheating"):
        for check in entry.diagnostic_checks:
            bank = CHECK_BY_ID.get(check.check_id)
            if bank and bank.requires_hot_engine_access and bank.user_safe:
                bad("HOT_COOLANT_EXPOSED",
                    f"{bank.check_id} touches a hot cooling system and is "
                    "offered to the user")

    # 10. Question ordering: safety before curiosity.
    if entry.follow_up_questions:
        first = QUESTION_BY_ID.get(entry.follow_up_questions[0].question_id)
        if entry.safety_level == "critical" and (
                first is None or first.qtype != "safety"):
            bad("CRITICAL_NOT_LED_BY_SAFETY_QUESTION",
                "a critical entry must open with a safety question, not "
                f"{entry.follow_up_questions[0].question_id}")

    return issues


# --------------------------------------------------------------------------
# Collection-level
# --------------------------------------------------------------------------
def validate_collection(entries: Iterable[KBEntry]) -> list[Issue]:
    entries = list(entries)
    issues: list[Issue] = []

    seen: dict[str, str] = {}
    for entry in entries:
        if entry.symptom_id in seen:
            issues.append(Issue(ERROR, "DUPLICATE_SYMPTOM_ID", entry.symptom_id,
                                f"already used by {seen[entry.symptom_id]!r}"))
        seen[entry.symptom_id] = entry.symptom

    texts: dict[str, str] = {}
    for entry in entries:
        key = entry.normalized_symptom
        if key and key in texts:
            issues.append(Issue(WARNING, "DUPLICATE_SYMPTOM_TEXT",
                                entry.symptom_id,
                                f"normalizes identically to {texts[key]}"))
        texts[key] = entry.symptom_id

    # A cause may legitimately be reachable only through the red-flag layer:
    # the inventory has no oil-pressure or fuel-leak symptom, but a driver can
    # still volunteer one mid-conversation.
    from .red_flags import RED_FLAGS

    used = {c.cause_id for e in entries for c in e.possible_causes}
    red_flag_causes = {c for f in RED_FLAGS for c in f.implicated_causes}
    for cause in CAUSES:
        if cause.cause_id not in used and cause.cause_id not in red_flag_causes:
            issues.append(Issue(WARNING, "UNUSED_CAUSE", "-",
                                f"{cause.cause_id} is not referenced by any "
                                "symptom or red flag"))

    used_q = {q.question_id for e in entries for q in e.follow_up_questions}
    for qid in QUESTION_BY_ID:
        if qid not in used_q:
            issues.append(Issue(WARNING, "UNUSED_QUESTION", "-",
                                f"{qid} is not used by any symptom"))
    used_c = {c.check_id for e in entries for c in e.diagnostic_checks}
    for cid in CHECK_BY_ID:
        if cid not in used_c:
            issues.append(Issue(WARNING, "UNUSED_CHECK", "-",
                                f"{cid} is not used by any symptom"))

    return issues


def validate_all(entries: Iterable[KBEntry]) -> list[Issue]:
    entries = list(entries)
    issues: list[Issue] = []
    for entry in entries:
        issues.extend(validate_entry(entry))
        issues.extend(detect_contradictions(entry))
    issues.extend(validate_collection(entries))
    return issues


def blocking_issues(issues: Iterable[Issue]) -> list[Issue]:
    return [i for i in issues if i.severity in BLOCKING]


def coverage_report(entries: Iterable[KBEntry], expected_symptoms: int) -> dict:
    entries = list(entries)
    n = len(entries)
    causes = sum(len(e.possible_causes) for e in entries)
    questions = sum(len(e.follow_up_questions) for e in entries)
    checks = sum(len(e.diagnostic_checks) for e in entries)
    return {
        "symptoms_expected": expected_symptoms,
        "symptoms_covered": n,
        "coverage_pct": round(100 * n / max(expected_symptoms, 1), 2),
        "symptoms_missing_causes": sum(1 for e in entries if not e.possible_causes),
        "symptoms_missing_questions": sum(
            1 for e in entries if not e.follow_up_questions),
        "symptoms_missing_checks": sum(
            1 for e in entries if not e.diagnostic_checks),
        "symptoms_missing_actions": sum(
            1 for e in entries if not e.recommended_actions),
        "total_cause_mappings": causes,
        "avg_causes_per_symptom": round(causes / max(n, 1), 2),
        "avg_questions_per_symptom": round(questions / max(n, 1), 2),
        "avg_checks_per_symptom": round(checks / max(n, 1), 2),
        "distinct_causes_used": len({
            c.cause_id for e in entries for c in e.possible_causes}),
        "distinct_families": len({e.family for e in entries}),
        "safety_critical_symptoms": sum(
            1 for e in entries if e.safety_level == "critical"),
        "stop_driving_symptoms": sum(1 for e in entries if e.stop_driving),
    }
