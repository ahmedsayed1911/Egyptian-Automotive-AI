"""Schema validation, contradiction detection and safety rules."""

from __future__ import annotations

import pytest

from src.knowledge.profiles import PROFILES, PROFILE_BY_ID
from src.knowledge.question_bank import (
    ACTION_BY_ID,
    ACTIONS,
    CHECK_BY_ID,
    CHECKS,
    QUESTIONS,
    QUESTION_BY_ID,
)
from src.knowledge.safety_rules import (
    SAFETY_RULES,
    SAFETY_RULE_BY_CODE,
    escalate,
    level_for_codes,
    safety_messages,
    stop_driving_for_codes,
)
from src.knowledge.schemas import (
    CauseRef,
    DiagnosticCheck,
    LIKELIHOODS,
    RecommendedAction,
    SAFETY_LEVELS,
)
from src.knowledge.validators import (
    CONTRADICTION,
    ERROR,
    blocking_issues,
    detect_contradictions,
    validate_all,
    validate_collection,
    validate_entry,
)

from .conftest import make_entry


def codes(issues) -> set[str]:
    return {i.code for i in issues}


class TestSchemaValidation:
    def test_a_well_formed_entry_passes(self):
        assert blocking_issues(validate_entry(make_entry())) == []

    def test_unknown_family_is_an_error(self):
        issues = validate_entry(make_entry(family="not_a_family"))
        assert "BAD_FAMILY" in codes(issues)

    def test_secondary_family_cannot_duplicate_primary(self):
        issues = validate_entry(
            make_entry(secondary_family="engine_performance"))
        assert "BAD_FAMILY" in codes(issues)

    def test_entry_without_causes_is_an_error(self):
        issues = validate_entry(make_entry(possible_causes=[]))
        assert "NO_CAUSES" in codes(issues)

    def test_dangling_cause_reference_is_an_error(self):
        issues = validate_entry(
            make_entry(possible_causes=[CauseRef("CAUSE_DOES_NOT_EXIST", "common")]))
        assert "BAD_CAUSE_REF" in codes(issues)

    def test_duplicate_cause_ids_are_an_error(self):
        issues = validate_entry(make_entry(possible_causes=[
            CauseRef("CAUSE_SPARK_PLUGS", "common"),
            CauseRef("CAUSE_SPARK_PLUGS", "possible"),
        ]))
        assert "DUPLICATE_CAUSE" in codes(issues)

    def test_invalid_likelihood_is_an_error(self):
        issues = validate_entry(make_entry(
            possible_causes=[CauseRef("CAUSE_SPARK_PLUGS", "82%")]))
        assert "BAD_LIKELIHOOD" in codes(issues)

    def test_invalid_safety_level_is_an_error(self):
        issues = validate_entry(make_entry(safety_level="a bit dangerous"))
        assert "BAD_SAFETY_LEVEL" in codes(issues)

    def test_invalid_service_type_is_an_error(self):
        issues = validate_entry(make_entry(service_type=["wizard"]))
        assert "BAD_SERVICE_TYPE" in codes(issues)

    def test_unknown_safety_code_is_an_error(self):
        issues = validate_entry(make_entry(safety_codes=["NOT_A_CODE"]))
        assert "BAD_SAFETY_CODE" in codes(issues)

    def test_duplicate_question_ids_are_an_error(self):
        from src.knowledge.schemas import FollowUpQuestion

        issues = validate_entry(make_entry(follow_up_questions=[
            FollowUpQuestion("Q_ENG_UNDER_LOAD", "س", "p"),
            FollowUpQuestion("Q_ENG_UNDER_LOAD", "س", "p"),
        ]))
        assert "DUPLICATE_QUESTION" in codes(issues)

    def test_duplicate_check_ids_are_an_error(self):
        issues = validate_entry(make_entry(diagnostic_checks=[
            DiagnosticCheck("CHK_OBD_SCAN", "ف", "easy", True),
            DiagnosticCheck("CHK_OBD_SCAN", "ف", "easy", True),
        ]))
        assert "DUPLICATE_CHECK" in codes(issues)

    def test_unsafe_check_must_carry_a_note(self):
        issues = validate_entry(make_entry(diagnostic_checks=[
            DiagnosticCheck("CHK_FAN_OPERATION", "ف", "moderate", False)]))
        assert "UNSAFE_CHECK_NO_NOTE" in codes(issues)

    def test_workshop_check_cannot_be_user_safe(self):
        issues = validate_entry(make_entry(diagnostic_checks=[
            DiagnosticCheck("CHK_COMPRESSION_TEST", "ف", "workshop", True)]))
        assert "WORKSHOP_CHECK_MARKED_SAFE" in codes(issues)


class TestContradictionDetection:
    def test_the_brief_example_is_caught(self):
        """An overheating symptom whose only cause is a window regulator."""
        entry = make_entry(
            family="overheating",
            possible_causes=[CauseRef("CAUSE_WINDOW_REGULATOR", "common")],
            safety_level="urgent",
        )
        assert "CAUSE_SUBSYSTEM_IMPLAUSIBLE" in codes(detect_contradictions(entry))

    def test_brake_failure_cannot_be_normal(self):
        entry = make_entry(
            family="brakes",
            subsystem=["brakes"],
            possible_causes=[CauseRef("CAUSE_BRAKE_FLUID_LEAK", "common")],
            service_type=["mechanic"],
            safety_level="normal",
        )
        found = codes(detect_contradictions(entry))
        assert "HAZARD_FAMILY_MARKED_NORMAL" in found
        assert "HAZARD_CAUSE_MARKED_NORMAL" in found
        assert "SAFETY_BELOW_CAUSE_FLOOR" in found

    def test_fuel_leak_code_cannot_be_normal(self):
        entry = make_entry(safety_level="normal", safety_codes=["FUEL_SMELL"])
        found = codes(detect_contradictions(entry))
        assert "SAFETY_BELOW_CODE_FLOOR" in found
        assert "STOP_DRIVING_NOT_PROPAGATED" in found

    def test_critical_must_tell_the_driver_to_stop(self):
        """'Critical' plus 'carry on to a workshop' is contradictory advice."""
        entry = make_entry(safety_level="critical", stop_driving=False)
        assert "CRITICAL_WITHOUT_STOP_DRIVING" in codes(detect_contradictions(entry))

    def test_stop_driving_requires_critical(self):
        entry = make_entry(stop_driving=True, safety_level="attention")
        assert "STOP_DRIVING_NOT_CRITICAL" in codes(detect_contradictions(entry))

    def test_safety_code_stop_driving_must_propagate(self):
        entry = make_entry(
            safety_level="critical",
            safety_codes=["BRAKE_PEDAL_TO_FLOOR"],
            stop_driving=False,
        )
        assert "STOP_DRIVING_NOT_PROPAGATED" in codes(detect_contradictions(entry))

    def test_level_cannot_sit_below_a_common_cause_floor(self):
        entry = make_entry(
            family="brakes",
            subsystem=["brakes"],
            service_type=["mechanic"],
            possible_causes=[CauseRef("CAUSE_BRAKE_PADS", "common")],
            safety_level="attention",
        )
        assert "SAFETY_BELOW_CAUSE_FLOOR" in codes(detect_contradictions(entry))

    def test_less_common_cause_does_not_force_escalation(self):
        """A remote possibility must not inflate a routine symptom."""
        entry = make_entry(
            possible_causes=[
                CauseRef("CAUSE_SPARK_PLUGS", "common"),
                CauseRef("CAUSE_LOW_COMPRESSION", "less_common"),
            ],
            safety_level="attention",
        )
        assert "SAFETY_BELOW_CAUSE_FLOOR" not in codes(detect_contradictions(entry))

    def test_critical_entry_needs_an_immediate_action(self):
        entry = make_entry(
            safety_level="critical",
            stop_driving=True,
            recommended_actions=[
                RecommendedAction("ACT_MONITOR", "راقب", "planned", "mechanic")],
        )
        assert "CRITICAL_WITHOUT_IMMEDIATE_ACTION" in codes(
            detect_contradictions(entry))

    def test_service_type_must_be_reachable_from_the_causes(self):
        entry = make_entry(
            possible_causes=[CauseRef("CAUSE_SPARK_PLUGS", "common")],
            service_type=["tire_shop"],
        )
        assert "SERVICE_TYPE_UNREACHABLE" in codes(detect_contradictions(entry))


class TestCollectionValidation:
    def test_duplicate_symptom_ids_are_caught(self):
        issues = validate_collection([make_entry(), make_entry()])
        assert "DUPLICATE_SYMPTOM_ID" in codes(issues)

    def test_unique_ids_pass(self):
        issues = validate_collection([
            make_entry(symptom_id="SYM0001", normalized_symptom="a"),
            make_entry(symptom_id="SYM0002", normalized_symptom="b"),
        ])
        assert "DUPLICATE_SYMPTOM_ID" not in codes(issues)

    def test_validate_all_combines_both_tiers(self):
        entry = make_entry(family="overheating",
                           possible_causes=[CauseRef("CAUSE_NOPE", "common")])
        found = codes(validate_all([entry]))
        assert "BAD_CAUSE_REF" in found


class TestSafetyRules:
    def test_codes_are_unique_and_levels_valid(self):
        assert len({r.safety_code for r in SAFETY_RULES}) == len(SAFETY_RULES)
        for rule in SAFETY_RULES:
            assert rule.level in SAFETY_LEVELS
            assert rule.message_ar.strip()
            assert rule.summary_en.strip()

    def test_escalate_takes_the_maximum(self):
        assert escalate("normal", "critical") == "critical"
        assert escalate("critical", "normal") == "critical"
        assert escalate("attention", "urgent") == "urgent"
        assert escalate("urgent", "urgent") == "urgent"

    def test_escalate_handles_unknown_values(self):
        assert escalate("nonsense", "urgent") == "urgent"
        assert escalate("urgent", "nonsense") == "urgent"

    def test_level_and_stop_driving_for_codes(self):
        assert level_for_codes(["OVERHEATING_RED_ZONE"]) == "critical"
        assert level_for_codes(["WARNING_LAMP_DIAGNOSTIC"]) == "attention"
        assert level_for_codes([]) == "normal"
        assert stop_driving_for_codes(["BRAKE_PEDAL_TO_FLOOR"]) is True
        assert stop_driving_for_codes(["BRAKE_METAL_CONTACT"]) is False

    def test_every_stop_driving_rule_is_critical(self):
        for rule in SAFETY_RULES:
            if rule.stop_driving:
                assert rule.level == "critical", rule.safety_code

    def test_overheating_message_warns_against_opening_the_cap(self):
        message = SAFETY_RULE_BY_CODE["OVERHEATING_RED_ZONE"].message_ar
        assert "غطاء الردياتير" in message
        assert "ساخن" in message

    def test_safety_messages_export_matches_the_rules(self):
        exported = safety_messages()
        assert len(exported) == len(SAFETY_RULES)
        assert {m.safety_code for m in exported} == set(SAFETY_RULE_BY_CODE)


class TestBanks:
    def test_question_ids_unique(self):
        ids = [q.question_id for q in QUESTIONS]
        assert len(ids) == len(set(ids))

    def test_check_ids_unique(self):
        ids = [c.check_id for c in CHECKS]
        assert len(ids) == len(set(ids))

    def test_action_ids_unique(self):
        ids = [a.action_id for a in ACTIONS]
        assert len(ids) == len(set(ids))

    def test_questions_are_arabic_and_purposeful(self):
        for q in QUESTIONS:
            assert q.question_ar.strip()
            assert q.purpose.strip()

    def test_question_discriminates_reference_real_causes(self):
        from src.knowledge.cause_ontology import is_valid_cause

        for q in QUESTIONS:
            for cid in q.discriminates:
                assert is_valid_cause(cid), f"{q.question_id} -> {cid}"

    def test_unsafe_checks_always_explain_why(self):
        for check in CHECKS:
            if not check.user_safe:
                assert check.safety_note_ar.strip(), check.check_id

    def test_hot_coolant_check_is_flagged(self):
        check = CHECK_BY_ID["CHK_COOLANT_LEVEL_COLD"]
        assert "ممنوع" in check.safety_note_ar

    def test_fuel_pressure_check_is_workshop_only(self):
        check = CHECK_BY_ID["CHK_FUEL_PRESSURE_TEST"]
        assert check.difficulty == "workshop"
        assert check.user_safe is False

    def test_actions_route_to_known_service_types(self):
        from src.knowledge.families import is_valid_service_type

        for action in ACTIONS:
            assert is_valid_service_type(action.service_type), action.action_id


class TestProfileIntegrity:
    def test_profile_ids_unique(self):
        ids = [p.profile_id for p in PROFILES]
        assert len(ids) == len(set(ids))

    def test_every_profile_reference_resolves(self):
        from src.knowledge.cause_ontology import is_valid_cause
        from src.knowledge.families import is_valid_family, is_valid_subsystem

        for profile in PROFILES:
            assert is_valid_family(profile.family), profile.profile_id
            if profile.secondary_family:
                assert is_valid_family(profile.secondary_family)
            for sub in profile.subsystems:
                assert is_valid_subsystem(sub), f"{profile.profile_id} {sub}"
            for cause in profile.causes:
                assert is_valid_cause(cause.cause_id), profile.profile_id
                assert cause.likelihood in LIKELIHOODS
            for qid in profile.questions:
                assert qid in QUESTION_BY_ID, f"{profile.profile_id} {qid}"
            for cid in profile.checks:
                assert cid in CHECK_BY_ID, f"{profile.profile_id} {cid}"
            for aid in profile.actions:
                assert aid in ACTION_BY_ID, f"{profile.profile_id} {aid}"

    def test_every_profile_has_a_differential_not_a_single_answer(self):
        for profile in PROFILES:
            assert len(profile.causes) >= 2, (
                f"{profile.profile_id} has a single cause — that is a diagnosis, "
                "not a differential"
            )
            assert len(profile.causes) <= 8, profile.profile_id

    def test_question_count_stays_useful(self):
        for profile in PROFILES:
            assert 2 <= len(profile.questions) <= 6, profile.profile_id

    def test_profiles_without_a_common_cause_explain_themselves(self):
        """A flat differential is allowed, but only deliberately.

        Some presentations genuinely have no leading candidate until a
        discriminating question is answered — "the car is smoking" is useless
        without the colour. Those profiles must say so in a note rather than
        promoting an arbitrary cause to `common`.
        """
        for profile in PROFILES:
            has_common = any(c.likelihood == "common" for c in profile.causes)
            assert has_common or profile.notes, (
                f"{profile.profile_id} has no common cause and no note "
                "explaining why the differential is flat"
            )

    def test_no_numeric_probabilities_anywhere(self):
        """Ordinal likelihoods only — a fabricated percentage reads as evidence."""
        for profile in PROFILES:
            for cause in profile.causes:
                assert cause.likelihood in LIKELIHOODS
                assert "%" not in cause.likelihood

    def test_cues_are_non_empty(self):
        for profile in PROFILES:
            assert profile.cues, profile.profile_id
            assert all(c.strip() for c in profile.cues)

    def test_anti_cues_do_not_overlap_own_cues(self):
        for profile in PROFILES:
            assert not (set(profile.cues) & set(profile.anti_cues)), \
                profile.profile_id
