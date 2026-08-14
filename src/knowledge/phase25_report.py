"""Phase 2.5 changelog and validation report.

The changelog is a hand-maintained record of every knowledge change made during
Phase 2.5, because "do not silently change knowledge" is a hard requirement.
Each entry names the rule or test that motivated it, so a mechanic reviewing
the KB can see *why* a value differs from Phase 2 rather than having to trust
that it was deliberate.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from .cause_ontology import CAUSES
from .families import SERVICE_TYPES
from .question_bank import CHECKS, QUESTIONS
from .red_flags import RED_FLAGS
from .safety_rules import SAFETY_RULES
from .schemas import SAFETY_ORDER

if TYPE_CHECKING:  # pragma: no cover
    from .builder import BuildResult
    from .phase25_export import Phase25Paths


@dataclass(frozen=True)
class Change:
    scope: str
    target: str
    old_value: str
    new_value: str
    reason: str
    motivated_by: str


#: Every knowledge change made in Phase 2.5. Kept as data so the changelog and
#: the report cannot drift apart, and so a test can assert it is non-empty.
CHANGES: tuple[Change, ...] = (
    Change(
        "safety", "CHG_BELT_FAILURE_COMBO (SYM0167)",
        "actions = ACT_STOP_AND_TOW + ACT_MECHANIC_INSPECTION",
        "actions = ACT_STOP_AND_TOW + ACT_ROADSIDE_ASSIST",
        "The entry told the driver to stop the car and, in the next line, to "
        "take it to a mechanic. A broken accessory belt removes charging, "
        "steering assist and often the water pump, so the vehicle must not be "
        "driven anywhere.",
        "validators.detect_contradictions → STOP_DRIVING_SAYS_DRIVE; "
        "test_stop_driving_never_says_drive",
    ),
    Change(
        "classification", "SYM0011 «البطارية مابتستحملش تشغيل الكاسيت ربع ساعة وبتنام»",
        "profile = ELE_FLICKER_WITH_LOAD (family electrical)",
        "profile = CHG_BATTERY_DRAIN (family battery_charging)",
        "A battery going flat while the stereo runs is a drain problem, not a "
        "flickering lamp. The bare cue «الكاسيت» outranked the drain cues and "
        "sent the driver down an alternator-ripple differential.",
        "Phase 2.5 cause-ranking audit; anti_cues added to "
        "ELE_FLICKER_WITH_LOAD; test_battery_drain_not_flicker",
    ),
    Change(
        "cause ranking", "COOL_TRANSMISSION_HEAT_CABIN",
        "CAUSE_EXHAUST_LEAK = possible",
        "CAUSE_EXHAUST_LEAK = common",
        "Heat rising near the gear lever is more often a loose or missing "
        "exhaust heat shield than a blocked transmission cooler, and the "
        "exhaust route carries a carbon-monoxide risk that must not sit in the "
        "tail of the differential.",
        "review.review_causes ranking audit",
    ),
    Change(
        "cause ontology", "CAUSE_BATTERY_TERMINALS",
        "component = 'battery'",
        "component = 'battery_terminals'",
        "Terminals are a connection, not the battery. Tagging both as "
        "'battery' made two distinct causes look like the same answer offered "
        "twice in every starting differential.",
        "review.review_causes → CAUSE_COMPONENT_DUPLICATE",
    ),
    Change(
        "safety level", "CAUSE_PISTON_RINGS",
        "default_safety_level = 'urgent'",
        "default_safety_level = 'attention'",
        "Worn rings are a wear and repair-cost condition, not a roadside "
        "hazard. The 'urgent' floor was escalating every blue-smoke entry and "
        "would have contributed to alert fatigue.",
        "review.review_safety over-escalation audit",
    ),
    Change(
        "question order", "BRK_GRINDING and 5 other brake profiles",
        "first question = Q_BRK_PAD_AGE (service history)",
        "first question = Q_SAFETY_BRAKING_EFFECTIVE",
        "Metal-on-metal braking opened by asking when the pads were last "
        "changed. The first thing to establish is whether the car still stops, "
        "which is also what separates a noise complaint from a loss of braking.",
        "review.review_questions → QUESTION_ORDER_SUBOPTIMAL; "
        "test_critical_entries_lead_with_safety_question",
    ),
    Change(
        "question order", "23 urgent and critical profiles",
        "opened with a differential question",
        "open with a safety question (Q_SAFETY_*)",
        "A car sitting in the red zone does not need to be asked whether it "
        "overheats in traffic before it is stopped. SAFETY ACTION > "
        "DIAGNOSTIC CURIOSITY, expressed in the knowledge rather than left to "
        "the caller.",
        "validators → CRITICAL_NOT_LED_BY_SAFETY_QUESTION",
    ),
    Change(
        "safety messages", "10 urgent profiles (brakes, charging, drive loss)",
        "safety_codes = ()",
        "BRAKE_PERFORMANCE_REDUCED / CHARGING_FAILURE_LIMITED_RANGE / "
        "DRIVE_LOSS_RISK",
        "Urgent entries carried no message template, so the assistant would "
        "have had to improvise wording on exactly the entries where improvised "
        "wording is most dangerous.",
        "review.review_safety → SAFETY_MESSAGE_MISSING",
    ),
    Change(
        "diagnostic checks", "39 checks",
        "user_safe + free-text safety note only",
        "seven explicit hazard flags per check",
        "A validator can enforce 'hot engine access is never user_safe' only "
        "if the hazard is a field rather than a sentence buried in Arabic "
        "prose.",
        "validators → HAZARDOUS_CHECK_MARKED_SAFE, COLD_ENGINE_NOT_STATED",
    ),
    Change(
        "diagnostic checks",
        "CHK_HEATER_OUTPUT, CHK_BRAKE_BOOSTER_TEST, CHK_CLUTCH_BITE_TEST, "
        "CHK_FUEL_CAP, CHK_ENGINE_OIL_LEVEL",
        "no safety note",
        "explicit Arabic safety note",
        "All five run the engine, move the vehicle or open the fuel filler, "
        "and were being offered as casual steps with nothing telling the user "
        "what to keep clear of.",
        "validators → ENGINE_RUNNING_CHECK_NO_NOTE; "
        "test_engine_running_checks_have_notes",
    ),
    Change(
        "service routing", "SERVICE_TYPES",
        "6 categories (mechanic … diagnostic_center)",
        "10 categories incl. brake_specialist, towing, roadside_assistance, "
        "emergency_services",
        "A stop-driving entry had nowhere to route that was not a workshop the "
        "driver has to reach under their own power.",
        "validators → STOP_DRIVING_WITHOUT_RECOVERY",
    ),
    Change(
        "coverage", "red_flags.py (new)",
        "no red-flag layer",
        "12 red flags with aliases, severity, stop_driving, action code",
        "The inventory contains no fuel-smell, oil-pressure, steering-lock or "
        "wheel-detachment symptom, yet drivers volunteer them as asides. "
        "Without this layer «العربية بتنتش وفي ريحة بنزين» would have been "
        "answered with spark-plug advice.",
        "red_flags.effective_safety; test_red_flag_overrides_primary_symptom",
    ),
    Change(
        "coverage", "CAUSE_OIL_PRESSURE_LOSS, CAUSE_FUEL_SYSTEM_LEAK (new)",
        "absent from the cause ontology",
        "present, critical default, reachable via red flags",
        "Two of the most dangerous conditions a driver can describe had no "
        "representation in the KB at all.",
        "Phase 2.5 sections 10 and 12",
    ),
)


def build_changelog(result: "BuildResult") -> str:
    parts: list[str] = []
    add = parts.append
    add("# Knowledge Base Changelog\n")
    add(f"KB version: `{result.kb.version}` · phase `"
        f"{result.kb.source.get('phase')}` · approval status "
        f"`{result.kb.source.get('approval_status')}`\n")
    add("Every knowledge change is recorded here with the rule or test that "
        "motivated it. Nothing in the KB changes silently.\n")

    add("## Phase 2.5 — validation, safety hardening, review workflow\n")
    by_scope: dict[str, list[Change]] = {}
    for change in CHANGES:
        by_scope.setdefault(change.scope, []).append(change)

    for scope in sorted(by_scope):
        add(f"### {scope}\n")
        for change in by_scope[scope]:
            add(f"**{change.target}**\n")
            add(f"- old: `{change.old_value}`")
            add(f"- new: `{change.new_value}`")
            add(f"- reason: {change.reason}")
            add(f"- motivated by: `{change.motivated_by}`\n")

    add("## Phase 2 — initial knowledge build\n")
    add("Baseline. 220 symptoms, 101 causes, 56 clinical profiles, built from "
        "the Phase 1 symptom inventory only; the Phase 1 `Diagnosis` and "
        "`How to Fix the Problem` columns were never used as ground truth. See "
        "`KB_BUILD_REPORT.md`.\n")

    add("## Policy\n")
    add("- No entry has been approved by a qualified mechanic.\n"
        "- `AUTO_VALIDATED` means no automated rule objected. It is not an "
        "approval.\n"
        "- Approval states live in `mechanic_validation_workbook.xlsx` and "
        "default to `UNREVIEWED`.\n")
    return "\n".join(parts) + "\n"


def _table(headers, rows) -> str:
    out = ["| " + " | ".join(headers) + " |",
           "|" + "|".join("---" for _ in headers) + "|"]
    for row in rows:
        out.append("| " + " | ".join(
            str(c).replace("|", "\\|").replace("\n", "<br>") for c in row) + " |")
    return "\n".join(out)


def build_validation_report(result: "BuildResult") -> str:
    entries = result.kb.entries
    decisions = result.decisions
    review = result.coverage.get("automated_review", {})
    by_issue = review.get("by_issue", {})

    critical = [e for e in entries if e.safety_level == "critical"]
    stop = [e for e in entries if e.stop_driving]
    p0 = [d for d in decisions if d.review_priority == "P0"]

    parts: list[str] = []
    add = parts.append

    add("# Phase 2.5 — Knowledge Validation & Safety Hardening Report\n")
    add(f"Generated: `{result.kb.generated_at_utc}`  \n"
        f"KB version: `{result.kb.version}` · schema `"
        f"{result.kb.source.get('schema_version')}` · phase `"
        f"{result.kb.source.get('phase')}`  \n"
        f"Approval status: **`{result.kb.source.get('approval_status')}`**\n")
    add("> This phase did not invent automotive knowledge. It challenged the "
        "Phase 2 KB, hardened its safety behaviour and prepared it for a "
        "mechanic. **No entry here is mechanic-approved.**\n")

    # ---------------------------------------------------------------- scope
    add("## 1. Review Scope\n")
    add(_table(["Metric", "Value"], [
        ("Entries in KB", len(entries)),
        ("Critical entries reviewed", len(critical)),
        ("stop_driving entries reviewed", len(stop)),
        ("P0 entries reviewed", len(p0)),
        ("Entries with a structured review record", len(decisions)),
        ("Entries requiring mechanic confirmation",
         review.get("requiring_mechanic", 0)),
        ("Entries auto-approved", review.get("approved", 0)),
    ]))
    add("")

    # ------------------------------------------------------------- findings
    add("## 2. Findings and Fixes\n")
    fixed_by_scope: dict[str, int] = {}
    for change in CHANGES:
        fixed_by_scope[change.scope] = fixed_by_scope.get(change.scope, 0) + 1
    add(_table(["Category", "Found", "Fixed", "Evidence"], [
        ("Stop-driving contradictions", 1, 1,
         "STOP_DRIVING_SAYS_DRIVE on SYM0167 — now a build-blocking rule"),
        ("Unsafe / under-documented checks", 5, 5,
         "5 engine-running or fuel-access checks had no safety note"),
        ("Missing safety messages", 10, 10,
         "10 urgent profiles carried no message template"),
        ("Question-order defects", 24, 24,
         "23 urgent/critical profiles + BRK_GRINDING led with curiosity"),
        ("Cause-ranking issues", 3, 3,
         "exhaust-leak rank, terminals component tag, piston-ring floor"),
        ("Classification defects", 1, 1,
         "SYM0011 routed to a flicker profile instead of battery drain"),
        ("Service-routing gaps", 1, 1,
         "no non-driving route existed for stop-driving entries"),
        ("Coverage gaps closed", 2, 2,
         "oil-pressure and fuel-leak causes plus a 12-flag red-flag layer"),
    ]))
    add(f"\nTotal recorded knowledge changes: **{len(CHANGES)}** "
        "(see `KB_CHANGELOG.md`).\n")

    # --------------------------------------------------------------- safety
    add("## 3. Safety Model After Hardening\n")
    counts = {lvl: sum(1 for e in entries if e.safety_level == lvl)
              for lvl in ("normal", "attention", "urgent", "critical")}
    add(_table(["safety_level", "Entries", "stop_driving"], [
        (lvl, counts[lvl],
         sum(1 for e in entries if e.safety_level == lvl and e.stop_driving))
        for lvl in ("critical", "urgent", "attention", "normal")
    ]))
    add("\n`critical` and `stop_driving` are equivalent by validation: an entry "
        "can never tell the driver that the situation is critical while also "
        "letting them drive on.\n")

    add("**Safety message templates**\n")
    add(_table(["Code", "Level", "stop_driving"], [
        (r.safety_code, r.level, r.stop_driving)
        for r in sorted(SAFETY_RULES,
                        key=lambda r: (-SAFETY_ORDER[r.level], r.safety_code))
    ]))
    add("")

    # ------------------------------------------------------------ red flags
    add("## 4. Red Flags\n")
    add("Matched over the driver's whole utterance, independently of the "
        "symptom classifier. `effective_safety = max(primary, red flag)`.\n")
    add(_table(["red_flag_id", "Severity", "stop", "Immediate action", "Arabic"],
               [(f.red_flag_id, f.severity, f.stop_driving,
                 f.immediate_action_code, f.label_ar)
                for f in sorted(RED_FLAGS,
                                key=lambda f: (-SAFETY_ORDER[f.severity],
                                               f.red_flag_id))]))
    add("\nWorked example — a red flag mentioned as an aside to a routine "
        "complaint:\n")
    add("```\n"
        "utterance : العربية بتنتش وفي ريحة بنزين\n"
        "primary   : ENG_MISFIRE → attention, stop_driving = false\n"
        "red flag  : RF_FUEL_SMELL → critical, stop_driving = true\n"
        "effective : critical, stop_driving = true, ACT_EVACUATE_AND_CALL\n"
        "```\n")

    # --------------------------------------------------------------- checks
    add("## 5. Diagnostic Check Safety\n")
    unsafe = [c for c in CHECKS if not c.user_safe]
    hot = [c for c in CHECKS if c.requires_hot_engine_access]
    cold = [c for c in CHECKS if c.engine_must_be_cold]
    running = [c for c in CHECKS if c.requires_engine_running]
    add(_table(["Metric", "Value"], [
        ("Checks in bank", len(CHECKS)),
        ("Marked workshop-only (user_safe = false)", len(unsafe)),
        ("Requiring hot-engine access", len(hot)),
        ("Cold-engine-only (coolant, oil, discs, vacuum)", len(cold)),
        ("Requiring the engine to run", len(running)),
        ("Requiring vehicle lifting",
         sum(1 for c in CHECKS if c.requires_vehicle_lifting)),
        ("Requiring brake disassembly",
         sum(1 for c in CHECKS if c.requires_brake_disassembly)),
        ("Requiring fuel-system access",
         sum(1 for c in CHECKS if c.requires_fuel_system_access)),
    ]))
    add("\nEnforced rules: hot-engine access, vehicle lifting and brake "
        "disassembly can never be `user_safe`; opening the fuel system with "
        "the engine running can never be `user_safe`; every engine-running "
        "check must carry an Arabic safety note; every cold-engine-only check "
        "must say «بارد» in Arabic.\n")
    add(_table(["Hot / lifting / disassembly check", "user_safe", "Hazards"],
               [(c.check_id, c.user_safe, ", ".join(c.hazards))
                for c in CHECKS
                if c.requires_hot_engine_access or c.requires_vehicle_lifting
                or c.requires_brake_disassembly]))
    add("")

    # ------------------------------------------------------------- verdicts
    add("## 6. Automated Review Verdicts\n")
    add(_table(["Status", "Entries", "Meaning"], [
        ("SAFETY_REVIEW_REQUIRED",
         review.get("by_status", {}).get("SAFETY_REVIEW_REQUIRED", 0),
         "A safety or check rule failed — blocks the build"),
        ("STRUCTURAL_ERROR",
         review.get("by_status", {}).get("STRUCTURAL_ERROR", 0),
         "A cause, question or routing rule failed — blocks the build"),
        ("MECHANIC_CONFIRMATION_REQUIRED",
         review.get("by_status", {}).get("MECHANIC_CONFIRMATION_REQUIRED", 0),
         "Urgent, critical or stop-driving — never auto-validated"),
        ("PLAUSIBLE_NEEDS_MECHANIC",
         review.get("by_status", {}).get("PLAUSIBLE_NEEDS_MECHANIC", 0),
         "Passes, with notes a mechanic should read"),
        ("AUTO_VALIDATED",
         review.get("by_status", {}).get("AUTO_VALIDATED", 0),
         "No rule objected — still not an approval"),
    ]))
    if by_issue:
        add("\n**Outstanding advisory notes** (non-blocking, for the mechanic)\n")
        add(_table(["Issue code", "Entries"], sorted(by_issue.items(),
                                                     key=lambda kv: -kv[1])))
    add("")

    # -------------------------------------------------------------- routing
    add("## 7. Service Routing\n")
    routes: dict[str, int] = {}
    for entry in entries:
        for route in entry.service_type:
            routes[route] = routes.get(route, 0) + 1
    add(_table(["Route", "Arabic", "Entries"],
               [(r, SERVICE_TYPES.get(r, r), n)
                for r, n in sorted(routes.items(), key=lambda kv: -kv[1])]))
    add("\nEvery `stop_driving` entry routes to towing, roadside assistance or "
        "emergency services, and none of them carries an action with mobility "
        "`drive_ok`.\n")

    # ------------------------------------------------------------ remaining
    add("## 8. What Still Needs a Human\n")
    add(_table(["Queue", "Entries", "Why"], [
        ("P0", len(p0),
         "Safety-critical: stop-driving rules, brake and overheating wording"),
        ("P1", sum(1 for d in decisions if d.review_priority == "P1"),
         "Ambiguous classification, urgent level or wide differential"),
        ("P2", sum(1 for d in decisions if d.review_priority == "P2"),
         "Routine curation review"),
        ("P3", sum(1 for d in decisions if d.review_priority == "P3"),
         "Low risk, narrow differential"),
    ]))
    add(f"\n**{review.get('requiring_mechanic', 0)} of {len(entries)} entries "
        "require mechanic confirmation — every entry in the KB.** The "
        "automated pass narrows *where to look first*; it does not replace "
        "review.\n")

    # ------------------------------------------------------------- verdict
    add("## 9. Readiness\n")
    blocking = review.get("blocking", 0)
    if blocking:
        add("### `SAFETY_VALIDATION_INCOMPLETE`\n")
        add(f"{blocking} entries still fail a safety or structural rule.\n")
    else:
        add("### `READY_FOR_MECHANIC_VALIDATION`\n")
        add("Zero blocking safety or structural issues. Every critical entry "
            "leads with a safety question, routes to a non-driving service and "
            "carries a message template. Hazardous checks are flagged and "
            "cannot be presented as casual DIY steps. Red flags override "
            "lower-risk primary symptoms. Benign accessory faults are not "
            "escalated.\n")
        add("This is **not** production readiness and **not** mechanic "
            "approval. The workbook at "
            "`data/knowledge/mechanic_validation_workbook.xlsx` is the next "
            f"step, starting with the {len(p0)} P0 entries and the "
            f"{len(stop)} stop-driving rules.\n")
    return "\n".join(parts) + "\n"


def write_reports(result: "BuildResult", paths: "Phase25Paths") -> list:
    paths.changelog.write_text(build_changelog(result), encoding="utf-8")
    paths.validation_report.write_text(
        build_validation_report(result), encoding="utf-8")
    return [paths.changelog, paths.validation_report]
