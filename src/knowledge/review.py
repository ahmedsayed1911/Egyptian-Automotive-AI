"""Automated pre-review of every KB entry, per axis, with stable enums.

This produces a *structured opinion*, not an approval. The distinction matters
enough to be enforced in code: ``approval_status`` starts at ``UNREVIEWED`` and
nothing in this module can set it to ``APPROVED``. Only a human writing into
the mechanic workbook can do that.

Each entry is reviewed on six independent axes so a mechanic can see which part
of an entry is questionable rather than being handed a single opaque verdict.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

from .cause_ontology import CAUSE_BY_ID
from .families import NON_DRIVING_SERVICES
from .question_bank import CHECK_BY_ID, QUESTION_BY_ID
from .safety_rules import SAFETY_RULE_BY_CODE
from .schemas import KBEntry, SAFETY_ORDER

# --------------------------------------------------------------------------
# Controlled vocabularies
# --------------------------------------------------------------------------
AUTOMATED_REVIEW_STATUSES = (
    "AUTO_VALIDATED",
    "PLAUSIBLE_NEEDS_MECHANIC",
    "MECHANIC_CONFIRMATION_REQUIRED",
    "SAFETY_REVIEW_REQUIRED",
    "STRUCTURAL_ERROR",
)

AXIS_RESULTS = ("PASS", "PASS_WITH_NOTES", "FAIL", "NOT_APPLICABLE")

APPROVAL_STATES = (
    "UNREVIEWED",
    "APPROVED",
    "APPROVED_WITH_CHANGES",
    "REJECTED",
    "NEEDS_SPECIALIST",
)

#: Issue codes this module can raise. Kept stable so the report can be diffed.
ISSUE_CODES = (
    "UNDER_ESCALATION",
    "OVER_ESCALATION",
    "STOP_DRIVING_CONTRADICTION",
    "UNSAFE_CHECK_EXPOSED",
    "HOT_COOLANT_RISK",
    "CAUSE_RANKING_FLAT",
    "CAUSE_RANKING_WIDE",
    "CAUSE_COMPONENT_DUPLICATE",
    "QUESTION_ORDER_SUBOPTIMAL",
    "QUESTION_NO_DISCRIMINATION",
    "SERVICE_ROUTE_MISSING_TOW",
    "SERVICE_ROUTE_UNREACHABLE",
    "SAFETY_MESSAGE_MISSING",
)


@dataclass
class ReviewDecision:
    symptom_id: str
    profile_id: str
    family: str
    safety_level: str
    stop_driving: bool
    review_priority: str

    automated_review_status: str = "PLAUSIBLE_NEEDS_MECHANIC"
    safety_review: str = "PASS"
    cause_review: str = "PASS"
    questions_review: str = "PASS"
    checks_review: str = "PASS"
    service_review: str = "PASS"

    issues: list[str] = field(default_factory=list)
    review_notes: list[str] = field(default_factory=list)
    requires_mechanic: bool = True

    #: Human sign-off. Never written by this module.
    approval_status: str = "UNREVIEWED"
    mechanic_status: str = ""
    mechanic_notes: str = ""
    mechanic_name: str = ""
    review_date: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _worst(*results: str) -> str:
    order = {"PASS": 0, "NOT_APPLICABLE": 0, "PASS_WITH_NOTES": 1, "FAIL": 2}
    return max(results, key=lambda r: order.get(r, 0))


# --------------------------------------------------------------------------
# Per-axis reviews
# --------------------------------------------------------------------------
def review_safety(entry: KBEntry) -> tuple[str, list[str], list[str]]:
    """Under- and over-escalation, stop-driving coherence, message coverage."""
    issues: list[str] = []
    notes: list[str] = []
    result = "PASS"

    hazard_causes = {
        "CAUSE_BRAKE_FLUID_LEAK", "CAUSE_BRAKE_MASTER_CYLINDER",
        "CAUSE_BRAKE_HOSE", "CAUSE_OIL_PRESSURE_LOSS",
        "CAUSE_FUEL_SYSTEM_LEAK",
    }
    common = {c.cause_id for c in entry.possible_causes if c.likelihood == "common"}

    # ---- under-escalation --------------------------------------------------
    if common & hazard_causes and entry.safety_level not in ("urgent", "critical"):
        issues.append("UNDER_ESCALATION")
        notes.append(
            f"Common cause(s) {sorted(common & hazard_causes)} can remove braking "
            f"or destroy the engine, but the entry is '{entry.safety_level}'.")
        result = "FAIL"
    if entry.family == "brakes" and entry.safety_level == "normal":
        issues.append("UNDER_ESCALATION")
        notes.append("A brake complaint is never 'normal'.")
        result = "FAIL"

    # ---- over-escalation ---------------------------------------------------
    benign_families = {"windows_accessories", "lighting",
                       "dashboard_instrumentation", "air_conditioning"}
    if entry.family in benign_families and entry.stop_driving:
        issues.append("OVER_ESCALATION")
        notes.append(
            f"'{entry.family}' is a comfort/convenience family; telling the "
            "driver to stop invites alert fatigue.")
        result = "FAIL"
    if entry.family in benign_families and entry.safety_level == "critical":
        issues.append("OVER_ESCALATION")
        notes.append(f"'{entry.family}' marked critical without a danger sign.")
        result = "FAIL"

    # ---- stop-driving coherence -------------------------------------------
    if entry.stop_driving != (entry.safety_level == "critical"):
        issues.append("STOP_DRIVING_CONTRADICTION")
        notes.append(
            f"stop_driving={entry.stop_driving} but safety_level="
            f"'{entry.safety_level}'; the two must move together.")
        result = "FAIL"

    # ---- message coverage --------------------------------------------------
    if entry.safety_level in ("urgent", "critical") and not entry.safety_codes:
        issues.append("SAFETY_MESSAGE_MISSING")
        notes.append(
            f"'{entry.safety_level}' entry carries no safety message template, "
            "so the assistant would have to improvise the wording.")
        result = _worst(result, "PASS_WITH_NOTES")
    for code in entry.safety_codes:
        rule = SAFETY_RULE_BY_CODE.get(code)
        if rule and SAFETY_ORDER[rule.level] > SAFETY_ORDER[entry.safety_level]:
            issues.append("UNDER_ESCALATION")
            notes.append(
                f"Safety code {code} is '{rule.level}' but the entry is "
                f"'{entry.safety_level}'.")
            result = "FAIL"

    return result, issues, notes


def review_causes(entry: KBEntry) -> tuple[str, list[str], list[str]]:
    """Ranking sanity: flat differentials, over-wide lists, aliased duplicates."""
    issues: list[str] = []
    notes: list[str] = []
    result = "PASS"

    causes = entry.possible_causes
    commons = [c for c in causes if c.likelihood == "common"]

    if not commons:
        issues.append("CAUSE_RANKING_FLAT")
        notes.append(
            "No cause is ranked 'common'. Acceptable only when the opening "
            "question genuinely has to run first; confirm the ordering.")
        result = _worst(result, "PASS_WITH_NOTES")
    if len(commons) > 4:
        issues.append("CAUSE_RANKING_WIDE")
        notes.append(
            f"{len(commons)} causes ranked 'common' — a differential this flat "
            "at the top gives the conversation little to narrow.")
        result = _worst(result, "PASS_WITH_NOTES")
    if len(causes) >= 7:
        issues.append("CAUSE_RANKING_WIDE")
        notes.append(f"{len(causes)} causes total; confirm the tail is useful.")
        result = _worst(result, "PASS_WITH_NOTES")

    # Two causes that resolve to the same physical component read to a user as
    # the same answer twice.
    components: dict[str, list[str]] = {}
    for cref in causes:
        cause = CAUSE_BY_ID.get(cref.cause_id)
        if cause:
            components.setdefault(cause.component, []).append(cref.cause_id)
    for component, ids in components.items():
        if len(ids) > 1:
            issues.append("CAUSE_COMPONENT_DUPLICATE")
            notes.append(
                f"{ids} all resolve to component '{component}'; confirm they are "
                "distinct failure modes and not the same answer twice.")
            result = _worst(result, "PASS_WITH_NOTES")

    return result, issues, notes


def review_questions(entry: KBEntry) -> tuple[str, list[str], list[str]]:
    issues: list[str] = []
    notes: list[str] = []
    result = "PASS"

    if not entry.follow_up_questions:
        return "FAIL", ["QUESTION_NO_DISCRIMINATION"], ["No questions at all."]

    first = QUESTION_BY_ID.get(entry.follow_up_questions[0].question_id)
    types = [QUESTION_BY_ID[q.question_id].qtype
             for q in entry.follow_up_questions
             if q.question_id in QUESTION_BY_ID]

    if entry.safety_level == "critical" and (not first or first.qtype != "safety"):
        issues.append("QUESTION_ORDER_SUBOPTIMAL")
        notes.append(
            "A critical entry must open with a safety question, not a "
            "differential one.")
        result = "FAIL"
    elif first and first.qtype == "history" and {"safety", "triage"} & set(types):
        issues.append("QUESTION_ORDER_SUBOPTIMAL")
        notes.append(
            f"Opens with the service-history question {first.question_id} while a "
            "higher-value triage question is available.")
        result = _worst(result, "PASS_WITH_NOTES")

    if entry.safety_level in ("urgent", "critical") and "safety" not in types:
        issues.append("QUESTION_ORDER_SUBOPTIMAL")
        notes.append(
            f"'{entry.safety_level}' entry has no safety question anywhere in "
            "its list.")
        result = _worst(result, "PASS_WITH_NOTES")

    for q in entry.follow_up_questions:
        bank = QUESTION_BY_ID.get(q.question_id)
        if bank and bank.qtype in ("differential", "triage") and not q.discriminates:
            issues.append("QUESTION_NO_DISCRIMINATION")
            notes.append(
                f"{q.question_id} names no causes it separates, so the answer "
                "cannot move the differential.")
            result = _worst(result, "PASS_WITH_NOTES")

    return result, issues, notes


def review_checks(entry: KBEntry) -> tuple[str, list[str], list[str]]:
    """No hazardous procedure may reach the user as a casual DIY step."""
    issues: list[str] = []
    notes: list[str] = []
    result = "PASS"

    for check in entry.diagnostic_checks:
        bank = CHECK_BY_ID.get(check.check_id)
        if bank is None:
            continue
        hard_hazards = (
            bank.requires_hot_engine_access
            or bank.requires_vehicle_lifting
            or bank.requires_brake_disassembly
            or (bank.requires_fuel_system_access and bank.requires_engine_running)
        )
        if hard_hazards and bank.user_safe:
            issues.append("UNSAFE_CHECK_EXPOSED")
            notes.append(
                f"{bank.check_id} involves {list(bank.hazards)} but is marked "
                "user_safe.")
            result = "FAIL"
        if bank.requires_engine_running and not bank.safety_note_ar:
            issues.append("UNSAFE_CHECK_EXPOSED")
            notes.append(
                f"{bank.check_id} runs the engine with no safety note.")
            result = "FAIL"
        if bank.engine_must_be_cold and "بارد" not in (
                bank.safety_note_ar + bank.description_ar):
            issues.append("HOT_COOLANT_RISK")
            notes.append(
                f"{bank.check_id} is cold-engine-only but never says so in "
                "Arabic.")
            result = "FAIL"

    return result, issues, notes


def review_service(entry: KBEntry) -> tuple[str, list[str], list[str]]:
    """A stop-driving entry must route somewhere the car does not drive to."""
    issues: list[str] = []
    notes: list[str] = []
    result = "PASS"

    mobilities = {a.urgency for a in entry.recommended_actions}
    routes = set(entry.service_type)

    if entry.stop_driving:
        if not routes & NON_DRIVING_SERVICES:
            issues.append("SERVICE_ROUTE_MISSING_TOW")
            notes.append(
                "stop_driving is true but no towing / roadside / emergency route "
                f"is offered (routes: {sorted(routes)}).")
            result = "FAIL"
        if "immediate" not in mobilities:
            issues.append("SERVICE_ROUTE_MISSING_TOW")
            notes.append("stop_driving is true with no immediate action.")
            result = "FAIL"

    cause_services = {
        CAUSE_BY_ID[c.cause_id].service_type
        for c in entry.possible_causes
        if c.cause_id in CAUSE_BY_ID
    }
    # Emergency routes are situational, not derived from a cause.
    diagnostic_routes = routes - NON_DRIVING_SERVICES
    if diagnostic_routes and not diagnostic_routes & cause_services:
        issues.append("SERVICE_ROUTE_UNREACHABLE")
        notes.append(
            f"Routes {sorted(diagnostic_routes)} match none of the services "
            f"implied by the causes {sorted(cause_services)}.")
        result = _worst(result, "PASS_WITH_NOTES")

    return result, issues, notes


# --------------------------------------------------------------------------
# Orchestration
# --------------------------------------------------------------------------
def review_entry(entry: KBEntry) -> ReviewDecision:
    safety, s_issues, s_notes = review_safety(entry)
    causes, c_issues, c_notes = review_causes(entry)
    questions, q_issues, q_notes = review_questions(entry)
    checks, k_issues, k_notes = review_checks(entry)
    service, v_issues, v_notes = review_service(entry)

    issues = list(dict.fromkeys(
        s_issues + c_issues + q_issues + k_issues + v_issues))
    notes = s_notes + c_notes + q_notes + k_notes + v_notes

    if "FAIL" in (safety, checks):
        status = "SAFETY_REVIEW_REQUIRED"
    elif "FAIL" in (causes, questions, service):
        status = "STRUCTURAL_ERROR"
    elif entry.safety_level in ("urgent", "critical") or entry.stop_driving:
        # Nothing that can tell a driver to stop is ever "auto validated".
        status = "MECHANIC_CONFIRMATION_REQUIRED"
    elif issues:
        status = "PLAUSIBLE_NEEDS_MECHANIC"
    else:
        status = "AUTO_VALIDATED"

    if status == "AUTO_VALIDATED":
        notes.append(
            "Passes every automated axis. 'AUTO_VALIDATED' means no rule "
            "objected — it is not a mechanic's approval.")

    return ReviewDecision(
        symptom_id=entry.symptom_id,
        profile_id=entry.profile_id,
        family=entry.family,
        safety_level=entry.safety_level,
        stop_driving=entry.stop_driving,
        review_priority=entry.review_priority,
        automated_review_status=status,
        safety_review=safety,
        cause_review=causes,
        questions_review=questions,
        checks_review=checks,
        service_review=service,
        issues=issues,
        review_notes=notes,
        # Everything requires a mechanic. The only question is how urgently.
        requires_mechanic=True,
        approval_status="UNREVIEWED",
    )


def review_all(entries) -> list[ReviewDecision]:
    return [review_entry(e) for e in entries]


def summarise(decisions) -> dict[str, Any]:
    decisions = list(decisions)
    statuses: dict[str, int] = {}
    issue_counts: dict[str, int] = {}
    for d in decisions:
        statuses[d.automated_review_status] = (
            statuses.get(d.automated_review_status, 0) + 1)
        for code in d.issues:
            issue_counts[code] = issue_counts.get(code, 0) + 1
    return {
        "entries_reviewed": len(decisions),
        "by_status": dict(sorted(statuses.items())),
        "by_issue": dict(sorted(issue_counts.items(), key=lambda kv: -kv[1])),
        "requiring_mechanic": sum(1 for d in decisions if d.requires_mechanic),
        "approved": sum(1 for d in decisions
                        if d.approval_status.startswith("APPROVED")),
        "blocking": sum(1 for d in decisions if d.automated_review_status
                        in ("SAFETY_REVIEW_REQUIRED", "STRUCTURAL_ERROR")),
    }
