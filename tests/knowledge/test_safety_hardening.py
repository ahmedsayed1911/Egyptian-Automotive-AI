"""Phase 2.5: safety hardening, red flags, review workflow.

Deterministic, offline, no paid APIs. The negative tests matter as much as the
positive ones — a KB that shouts "critical" at a broken window regulator
trains users to ignore it.
"""

from __future__ import annotations

import pytest

from src.knowledge.cause_ontology import CAUSE_BY_ID
from src.knowledge.families import NON_DRIVING_SERVICES, SERVICE_TYPES
from src.knowledge.profiles import PROFILES
from src.knowledge.question_bank import (
    ACTIONS,
    CHECKS,
    CHECK_BY_ID,
    MOBILITY,
    QUESTIONS,
    QUESTION_BY_ID,
    QUESTION_TYPES,
)
from src.knowledge.red_flags import (
    RED_FLAGS,
    RED_FLAG_BY_ID,
    assess,
    detect_red_flags,
    effective_safety,
    effective_stop_driving,
    red_flag_ids,
)
from src.knowledge.review import (
    APPROVAL_STATES,
    AUTOMATED_REVIEW_STATUSES,
    AXIS_RESULTS,
    review_all,
    review_entry,
    summarise,
)
from src.knowledge.safety_rules import SAFETY_CODES, SAFETY_RULES, SAFETY_RULE_BY_CODE
from src.knowledge.schemas import SAFETY_ORDER

from .conftest import make_entry


# ==========================================================================
# 1. Critical entries and stop-driving consistency
# ==========================================================================
class TestCriticalEntries:
    def test_every_critical_entry_stops_the_driver(self, entries):
        for e in entries:
            assert e.stop_driving == (e.safety_level == "critical"), e.symptom_id

    def test_stop_driving_never_says_drive(self, entries):
        """The Phase 2.5 headline rule."""
        for e in entries:
            if not e.stop_driving:
                continue
            for action in e.recommended_actions:
                assert action.mobility != "drive_ok", (
                    f"{e.symptom_id} tells the driver to stop and then to "
                    f"drive via {action.action_id}")

    def test_stop_driving_routes_to_recovery(self, entries):
        for e in entries:
            if e.stop_driving:
                assert set(e.service_type) & NON_DRIVING_SERVICES, e.symptom_id

    def test_stop_driving_has_an_immediate_action(self, entries):
        for e in entries:
            if e.stop_driving:
                assert any(a.urgency == "immediate"
                           for a in e.recommended_actions), e.symptom_id

    def test_critical_entries_lead_with_safety_question(self, entries):
        for e in entries:
            if e.safety_level != "critical":
                continue
            first = QUESTION_BY_ID[e.follow_up_questions[0].question_id]
            assert first.qtype == "safety", (
                f"{e.symptom_id} opens with {first.question_id}")

    def test_critical_entries_carry_a_message_template(self, entries):
        for e in entries:
            if e.safety_level == "critical":
                assert e.safety_codes, e.symptom_id

    def test_every_urgent_entry_has_a_message_template(self, entries):
        for e in entries:
            if e.safety_level == "urgent":
                assert e.safety_codes, e.symptom_id

    def test_all_critical_entries_are_p0(self, entries):
        for e in entries:
            if e.safety_level == "critical":
                assert e.review_priority == "P0", e.symptom_id


# ==========================================================================
# 2. Domain-specific escalation
# ==========================================================================
class TestBrakeEscalation:
    def test_loss_of_braking_is_critical_and_stops(self, entries):
        soft = [e for e in entries if e.profile_id == "BRK_PEDAL_SOFT"]
        assert soft
        for e in soft:
            assert e.safety_level == "critical"
            assert e.stop_driving is True
            assert "BRAKE_PEDAL_TO_FLOOR" in e.safety_codes

    def test_brake_noise_is_urgent_not_critical(self, entries):
        """Noise must not be levelled up to loss of braking — alert fatigue."""
        noise = [e for e in entries
                 if e.profile_id in ("BRK_SQUEAL", "BRK_CLUNK")]
        assert noise
        for e in noise:
            assert e.safety_level == "urgent", e.symptom_id
            assert e.stop_driving is False, e.symptom_id

    def test_no_brake_entry_is_ever_normal(self, entries):
        for e in entries:
            if e.family == "brakes":
                assert e.safety_level != "normal", e.symptom_id

    def test_brake_family_routes_to_a_brake_specialist(self, entries):
        for e in entries:
            if e.family == "brakes":
                assert "brake_specialist" in e.service_type, e.symptom_id

    def test_reduced_braking_has_its_own_message(self):
        rule = SAFETY_RULE_BY_CODE["BRAKE_PERFORMANCE_REDUCED"]
        assert rule.level == "urgent"
        assert rule.stop_driving is False


class TestOverheatingEscalation:
    def test_red_zone_is_critical_and_stops(self, entries):
        red = [e for e in entries if e.profile_id == "COOL_TEMP_RED_ZONE"]
        assert red
        for e in red:
            assert e.safety_level == "critical"
            assert e.stop_driving is True
            assert "OVERHEATING_RED_ZONE" in e.safety_codes

    def test_general_overheating_is_urgent_not_critical(self, entries):
        gen = [e for e in entries if e.profile_id == "COOL_OVERHEAT_GENERAL"]
        assert gen
        for e in gen:
            assert e.safety_level == "urgent", e.symptom_id

    def test_red_zone_message_forbids_opening_a_hot_cap(self):
        message = SAFETY_RULE_BY_CODE["OVERHEATING_RED_ZONE"].message_ar
        assert "غطاء الردياتير" in message
        assert "ساخن" in message


class TestEngineBaySmokeVsExhaustSmoke:
    def test_engine_bay_smoke_is_critical(self, entries):
        bay = [e for e in entries if e.profile_id == "COOL_SMOKE_FROM_BONNET"]
        assert bay
        for e in bay:
            assert e.safety_level == "critical"
            assert e.stop_driving is True

    def test_exhaust_smoke_is_not_critical(self, entries):
        """Exhaust smoke and engine-bay smoke must never be conflated."""
        exhaust = [e for e in entries
                   if e.profile_id in ("SMK_BLACK", "SMK_BLUE",
                                       "SMK_COLD_START_ONLY", "SMK_GENERAL")]
        assert exhaust
        for e in exhaust:
            assert e.stop_driving is False, e.symptom_id
            assert e.safety_level != "critical", e.symptom_id

    def test_cold_start_condensation_is_not_alarming(self, entries):
        cold = [e for e in entries if e.profile_id == "SMK_COLD_START_ONLY"]
        assert cold
        for e in cold:
            assert e.safety_level in ("normal", "attention"), e.symptom_id


class TestOtherEscalations:
    def test_stalling_while_driving_is_urgent(self, entries):
        stall = [e for e in entries
                 if e.profile_id == "ENG_STALL_WHILE_DRIVING"]
        assert stall
        for e in stall:
            assert e.safety_level == "urgent"
            assert "STALL_WHILE_DRIVING" in e.safety_codes

    def test_belt_failure_combo_is_critical(self, entries):
        combo = [e for e in entries
                 if e.profile_id == "CHG_BELT_FAILURE_COMBO"]
        assert combo
        for e in combo:
            assert e.safety_level == "critical"
            assert e.stop_driving is True
            assert "towing" in e.service_type

    def test_transmission_overheat_is_urgent(self, entries):
        trn = [e for e in entries if e.profile_id == "TRN_OVERHEAT"]
        assert trn
        for e in trn:
            assert e.safety_level == "urgent"


# ==========================================================================
# 3. Negative safety tests — no alert fatigue
# ==========================================================================
class TestNoOverEscalation:
    BENIGN_PROFILES = ("WIN_DEAD", "WIN_MOTOR_HUM_NO_MOVE",
                       "WIN_SLOW_OR_STUCK", "ELE_HEADLIGHT_FLASH",
                       "ELE_DASH_FLICKER", "SMK_COLD_START_ONLY",
                       "TRN_COLD_SHIFT", "ENG_CHECK_LAMP_AFTER_REFUEL")

    def test_benign_faults_never_stop_the_driver(self, entries):
        for e in entries:
            if e.profile_id in self.BENIGN_PROFILES:
                assert e.stop_driving is False, e.symptom_id
                assert e.safety_level != "critical", e.symptom_id

    def test_window_regulator_failure_stays_normal(self, entries):
        windows = [e for e in entries if e.family == "windows_accessories"]
        assert windows
        for e in windows:
            assert e.safety_level == "normal", e.symptom_id
            assert e.stop_driving is False

    def test_comfort_families_are_never_critical(self, entries):
        benign = {"windows_accessories", "lighting",
                  "dashboard_instrumentation", "air_conditioning"}
        for e in entries:
            if e.family in benign:
                assert e.safety_level != "critical", e.symptom_id

    def test_most_entries_are_not_critical(self, entries):
        """A KB where everything is critical communicates nothing."""
        critical = sum(1 for e in entries if e.safety_level == "critical")
        assert critical / len(entries) < 0.15

    def test_review_flags_over_escalation(self):
        entry = make_entry(family="windows_accessories",
                           subsystem=["body_electrical"],
                           possible_causes=[],
                           safety_level="critical", stop_driving=True)
        from src.knowledge.schemas import CauseRef

        entry.possible_causes = [CauseRef("CAUSE_WINDOW_MOTOR", "common")]
        decision = review_entry(entry)
        assert "OVER_ESCALATION" in decision.issues


# ==========================================================================
# 4. Red flags and multi-symptom safety
# ==========================================================================
class TestRedFlags:
    def test_ids_unique_and_well_formed(self):
        ids = [f.red_flag_id for f in RED_FLAGS]
        assert len(ids) == len(set(ids))
        assert all(i.startswith("RF_") for i in ids)

    def test_every_flag_resolves_its_references(self):
        from src.knowledge.cause_ontology import is_valid_cause
        from src.knowledge.question_bank import ACTION_BY_ID

        for flag in RED_FLAGS:
            assert flag.severity in SAFETY_ORDER, flag.red_flag_id
            assert flag.safety_code in SAFETY_CODES, flag.red_flag_id
            assert flag.immediate_action_code in ACTION_BY_ID, flag.red_flag_id
            assert flag.aliases, flag.red_flag_id
            for cid in flag.implicated_causes:
                assert is_valid_cause(cid), f"{flag.red_flag_id} -> {cid}"

    def test_stop_driving_flags_are_critical(self):
        for flag in RED_FLAGS:
            if flag.stop_driving:
                assert flag.severity == "critical", flag.red_flag_id

    @pytest.mark.parametrize(
        "text,flag_id",
        [
            ("في ريحة بنزين قوية", "RF_FUEL_SMELL"),
            ("العربية بتولع نار", "RF_ACTIVE_FIRE"),
            ("في دخان من الكبوت", "RF_ENGINE_BAY_SMOKE"),
            ("الفرامل مش ماسكة", "RF_BRAKE_FAILURE"),
            ("الدركسيون قفل", "RF_STEERING_LOCK"),
            ("لمبة الزيت الحمرا نورت", "RF_OIL_PRESSURE_LAMP"),
            ("الحرارة في الأحمر", "RF_TEMP_RED_ZONE"),
            ("العجلة بتتهز جامد", "RF_WHEEL_INSTABILITY"),
            ("ريحة كهربا محروقة", "RF_ELECTRICAL_BURNING"),
        ],
    )
    def test_detection(self, text, flag_id):
        assert flag_id in red_flag_ids(text)

    def test_benign_text_raises_no_flag(self):
        assert detect_red_flags("زجاج الباب مش راضي يطلع ولا ينزل") == []
        assert detect_red_flags("الفرامل بتصفر صفرة خفيفة") == []
        assert detect_red_flags("") == []
        assert detect_red_flags(None) == []

    def test_results_are_sorted_by_severity(self):
        flags = detect_red_flags("في ريحة شياط ودخان من الكبوت")
        levels = [SAFETY_ORDER[f.severity] for f in flags]
        assert levels == sorted(levels, reverse=True)

    def test_detection_is_deterministic(self):
        text = "العربية بتنتش وفي ريحة بنزين"
        assert red_flag_ids(text) == red_flag_ids(text)


class TestMultiSymptomSafety:
    def test_fuel_smell_overrides_a_misfire(self):
        """The brief's worked example."""
        result = assess("العربية بتنتش وفي ريحة بنزين",
                        primary_safety_level="attention",
                        primary_stop_driving=False)
        assert result.effective_safety_level == "critical"
        assert result.effective_stop_driving is True
        assert result.overridden is True
        assert "RF_FUEL_SMELL" in result.red_flags
        assert "ACT_EVACUATE_AND_CALL" in result.immediate_action_codes

    def test_oil_lamp_overrides_a_routine_complaint(self):
        result = assess("العربية بتعمل صوت غريب ولمبة الزيت الحمرا نورت",
                        "normal", False)
        assert result.effective_safety_level == "critical"
        assert result.effective_stop_driving is True

    def test_red_flag_never_lowers_the_level(self):
        result = assess("الفرامل هربت لتحت", "critical", True)
        assert result.effective_safety_level == "critical"
        assert result.effective_stop_driving is True

    def test_no_flag_leaves_the_primary_untouched(self):
        result = assess("زجاج الباب مش بيتحرك", "normal", False)
        assert result.effective_safety_level == "normal"
        assert result.effective_stop_driving is False
        assert result.overridden is False

    def test_effective_safety_is_a_maximum(self):
        assert effective_safety("normal", "في ريحة بنزين") == "critical"
        assert effective_safety("urgent", "حاجة عادية") == "urgent"
        assert effective_safety("critical", "حاجة عادية") == "critical"
        assert effective_stop_driving(False, "الفرامل مش ماسكة") is True
        assert effective_stop_driving(False, "الشباك مش بيتحرك") is False

    def test_unknown_primary_level_degrades_safely(self):
        assert effective_safety("nonsense", "حاجة عادية") == "normal"


# ==========================================================================
# 5. Diagnostic check safety
# ==========================================================================
class TestCheckHazards:
    def test_hot_engine_access_is_never_user_safe(self):
        for c in CHECKS:
            if c.requires_hot_engine_access:
                assert c.user_safe is False, c.check_id

    def test_vehicle_lifting_is_never_user_safe(self):
        for c in CHECKS:
            if c.requires_vehicle_lifting:
                assert c.user_safe is False, c.check_id

    def test_brake_disassembly_is_never_user_safe(self):
        for c in CHECKS:
            if c.requires_brake_disassembly:
                assert c.user_safe is False, c.check_id

    def test_fuel_access_with_engine_running_is_never_user_safe(self):
        for c in CHECKS:
            if c.requires_fuel_system_access and c.requires_engine_running:
                assert c.user_safe is False, c.check_id

    def test_engine_running_checks_have_notes(self):
        for c in CHECKS:
            if c.requires_engine_running:
                assert c.safety_note_ar.strip(), c.check_id

    def test_cold_engine_checks_say_so_in_arabic(self):
        for c in CHECKS:
            if c.engine_must_be_cold:
                assert "بارد" in (c.safety_note_ar + c.description_ar), c.check_id

    def test_coolant_check_forbids_opening_a_hot_system(self):
        check = CHECK_BY_ID["CHK_COOLANT_LEVEL_COLD"]
        assert check.engine_must_be_cold is True
        assert "ممنوع" in check.safety_note_ar
        assert "غطاء الرادياتير" in check.safety_note_ar

    def test_no_cooling_entry_offers_a_hot_check(self, entries):
        for e in entries:
            if e.family not in ("cooling", "overheating"):
                continue
            for check in e.diagnostic_checks:
                bank = CHECK_BY_ID[check.check_id]
                if bank.requires_hot_engine_access:
                    assert bank.user_safe is False, (
                        f"{e.symptom_id} exposes {bank.check_id}")

    def test_workshop_checks_are_never_user_safe(self):
        for c in CHECKS:
            if c.difficulty == "workshop":
                assert c.user_safe is False, c.check_id

    def test_hazard_flags_survive_into_the_kb(self, entries):
        for e in entries:
            for check in e.diagnostic_checks:
                bank = CHECK_BY_ID[check.check_id]
                assert check.user_safe == bank.user_safe
                assert check.engine_must_be_cold == bank.engine_must_be_cold
                assert (check.requires_hot_engine_access
                        == bank.requires_hot_engine_access)


# ==========================================================================
# 6. Questions and routing
# ==========================================================================
class TestQuestionOrder:
    def test_question_types_are_valid(self):
        for q in QUESTIONS:
            assert q.qtype in QUESTION_TYPES, q.question_id

    def test_safety_questions_exist(self):
        assert any(q.qtype == "safety" for q in QUESTIONS)

    def test_urgent_and_critical_profiles_carry_a_safety_question(self):
        for p in PROFILES:
            if p.safety_level in ("urgent", "critical"):
                types = [QUESTION_BY_ID[q].qtype for q in p.questions]
                assert "safety" in types, p.profile_id

    def test_no_profile_opens_with_service_history(self):
        for p in PROFILES:
            first = QUESTION_BY_ID[p.questions[0]]
            assert first.qtype != "history", (
                f"{p.profile_id} opens with {first.question_id}")

    def test_brake_grinding_asks_about_braking_first(self):
        from src.knowledge.profiles import PROFILE_BY_ID

        assert (PROFILE_BY_ID["BRK_GRINDING"].questions[0]
                == "Q_SAFETY_BRAKING_EFFECTIVE")

    def test_question_count_stays_useful(self):
        for p in PROFILES:
            assert 2 <= len(p.questions) <= 6, p.profile_id


class TestServiceRouting:
    def test_all_routes_are_known(self, entries):
        for e in entries:
            for route in e.service_type:
                assert route in SERVICE_TYPES, f"{e.symptom_id} -> {route}"

    def test_action_mobility_values_are_valid(self):
        for a in ACTIONS:
            assert a.mobility in MOBILITY, a.action_id

    def test_recovery_actions_do_not_route_to_a_workshop(self):
        from src.knowledge.question_bank import ACTION_BY_ID

        for aid in ("ACT_STOP_AND_TOW", "ACT_EVACUATE_AND_CALL",
                    "ACT_ROADSIDE_ASSIST", "ACT_STOP_AND_COOL"):
            assert ACTION_BY_ID[aid].mobility != "drive_ok"

    def test_every_service_type_has_an_arabic_label(self):
        for key, label in SERVICE_TYPES.items():
            assert label.strip(), key


# ==========================================================================
# 7. Review workflow and approval states
# ==========================================================================
class TestReviewWorkflow:
    def test_every_entry_gets_a_decision(self, built, entries):
        assert len(built.decisions) == len(entries)
        assert {d.symptom_id for d in built.decisions} == {
            e.symptom_id for e in entries}

    def test_enums_are_stable(self, built):
        for d in built.decisions:
            assert d.automated_review_status in AUTOMATED_REVIEW_STATUSES
            assert d.approval_status in APPROVAL_STATES
            for axis in (d.safety_review, d.cause_review, d.questions_review,
                         d.checks_review, d.service_review):
                assert axis in AXIS_RESULTS

    def test_nothing_is_auto_approved(self, built):
        for d in built.decisions:
            assert d.approval_status == "UNREVIEWED", d.symptom_id
            assert d.mechanic_status == ""
            assert d.mechanic_name == ""
            assert d.requires_mechanic is True

    def test_critical_entries_are_never_auto_validated(self, built):
        for d in built.decisions:
            if d.stop_driving or d.safety_level in ("urgent", "critical"):
                assert d.automated_review_status != "AUTO_VALIDATED", d.symptom_id

    def test_no_blocking_review_status(self, built):
        blocking = [d for d in built.decisions
                    if d.automated_review_status in
                    ("SAFETY_REVIEW_REQUIRED", "STRUCTURAL_ERROR")]
        assert blocking == []

    def test_all_p0_entries_have_a_record(self, built):
        p0 = [d for d in built.decisions if d.review_priority == "P0"]
        assert p0
        for d in p0:
            assert d.symptom_id and d.automated_review_status

    def test_summary_counts_are_consistent(self, built):
        summary = summarise(built.decisions)
        assert summary["entries_reviewed"] == len(built.decisions)
        assert summary["approved"] == 0
        assert sum(summary["by_status"].values()) == len(built.decisions)

    def test_review_detects_under_escalation(self):
        from src.knowledge.schemas import CauseRef

        entry = make_entry(
            family="brakes", subsystem=["brakes"], service_type=["mechanic"],
            possible_causes=[CauseRef("CAUSE_BRAKE_FLUID_LEAK", "common")],
            safety_level="normal")
        decision = review_entry(entry)
        assert "UNDER_ESCALATION" in decision.issues
        assert decision.safety_review == "FAIL"
        assert decision.automated_review_status == "SAFETY_REVIEW_REQUIRED"

    def test_review_detects_stop_driving_contradiction(self):
        entry = make_entry(safety_level="attention", stop_driving=True)
        decision = review_entry(entry)
        assert "STOP_DRIVING_CONTRADICTION" in decision.issues

    def test_auto_validated_is_not_an_approval(self, built):
        auto = [d for d in built.decisions
                if d.automated_review_status == "AUTO_VALIDATED"]
        assert auto
        for d in auto:
            assert d.approval_status == "UNREVIEWED"
            assert d.requires_mechanic is True


# ==========================================================================
# 8. Versioning and provenance
# ==========================================================================
class TestVersioning:
    def test_kb_declares_phase_and_approval_status(self, built):
        source = built.kb.source
        assert source["phase"] == "2.5"
        assert source["schema_version"] == "2.5"
        assert source["approval_status"] == "UNVALIDATED_BY_MECHANIC"
        assert built.kb.version.startswith("2.5")

    def test_kb_never_claims_certification(self, built):
        blob = str(built.kb.source).lower()
        for forbidden in ("certified", "mechanic_approved", "production"):
            assert forbidden not in blob

    def test_statistics_include_the_review_summary(self, built):
        assert "automated_review" in built.kb.statistics
        assert built.kb.statistics["red_flags"] == len(RED_FLAGS)

    def test_changelog_records_every_change(self):
        from src.knowledge.phase25_report import CHANGES

        assert len(CHANGES) >= 10
        for change in CHANGES:
            assert change.target and change.reason and change.motivated_by
            assert change.old_value != change.new_value
