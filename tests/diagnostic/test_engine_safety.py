"""Engine behaviour: safety priority, conversation flow, scoring, checks.

The safety tests here are regression tests for the Phase 2.5 guarantees. None
of them may weaken.
"""

from __future__ import annotations

import pytest

from src.diagnostic.cause_scoring import ScoringInput, dominance, score_causes
from src.diagnostic.check_selector import is_user_presentable, select_checks
from src.diagnostic.config import DEFAULT_CONFIG
from src.diagnostic.question_selector import select_question, should_stop_asking
from src.diagnostic.schemas import DECISION_TYPES, ScoredCause
from src.knowledge.question_bank import CHECK_BY_ID, CHECKS

from .conftest import cause_score, converse


# ==========================================================================
# Safety priority — Phase 2.5 regressions
# ==========================================================================
class TestSafetyPreEmption:
    @pytest.mark.parametrize(
        "query,red_flag",
        [
            ("العربية بتنتش وفي ريحة بنزين قوية", "RF_FUEL_SMELL"),
            ("الفرامل مش ماسكة والدواسة بتنزل للأخر", "RF_BRAKE_FAILURE"),
            ("لمبة الزيت الحمرا نورت وأنا ماشي", "RF_OIL_PRESSURE_LAMP"),
            ("في دخان طالع من تحت الكبوت", "RF_ENGINE_BAY_SMOKE"),
            ("الحرارة دخلت الأحمر", "RF_TEMP_RED_ZONE"),
            ("الدركسيون قفل معايا فجأة", "RF_STEERING_LOCK"),
            ("العجلة بتتهز جامد وفي صوت خبط شديد", "RF_WHEEL_INSTABILITY"),
            ("في ريحة كهربا محروقة", "RF_ELECTRICAL_BURNING"),
            ("العربية بتولع نار", "RF_ACTIVE_FIRE"),
        ],
    )
    def test_critical_red_flags_alert_immediately(self, engine, query, red_flag):
        decision = converse(engine, [query])[-1]
        assert decision.type == "SAFETY_ALERT"
        assert decision.effective_safety == "critical"
        assert decision.stop_driving is True
        assert red_flag in decision.red_flags

    def test_safety_alert_never_asks_a_routine_question_first(self, engine):
        decision = converse(engine, ["العربية بتنتش وفي ريحة بنزين قوية"])[-1]
        assert decision.type != "ASK_QUESTION"
        assert decision.question_id == ""

    def test_stop_driving_routes_to_recovery_not_a_workshop(self, engine):
        decision = converse(engine, ["الفرامل مش ماسكة"])[-1]
        assert decision.stop_driving is True
        assert set(decision.service_route) & {
            "towing", "roadside_assistance", "emergency_services"}

    def test_multi_symptom_override(self, engine):
        """A red flag mentioned as an aside outranks the opening complaint."""
        plain = converse(engine, ["العربية بتنتش"])[-1]
        with_flag = converse(engine, ["العربية بتنتش وفي ريحة بنزين قوية"])[-1]
        assert plain.effective_safety == "attention"
        assert plain.stop_driving is False
        assert with_flag.effective_safety == "critical"
        assert with_flag.stop_driving is True

    def test_red_flag_mid_conversation_interrupts(self, engine):
        decisions = converse(engine, [
            "العربية بتنتش",
            "استنى، بشم ريحة بنزين قوية دلوقتي",
        ])
        assert decisions[0].type == "ASK_QUESTION"
        assert decisions[1].type == "SAFETY_ALERT"
        assert decisions[1].stop_driving is True

    def test_safety_never_downgrades_within_a_session(self, engine):
        session_id = engine.start_session()
        engine.process(session_id, "في ريحة بنزين قوية")
        second = engine.process(session_id, "العربية بتنتش شوية")
        engine.end_session(session_id)
        assert second.effective_safety == "critical"
        assert second.stop_driving is True

    def test_brake_fluid_detail_keeps_critical_incident_active(self, engine):
        session_id = engine.start_session()
        first = engine.process(session_id, "الفرامل طرية وبتنزل للآخر")
        second = engine.process(session_id, "وفي زيت فرامل تحت العربية")
        assert first.effective_safety == "critical" and first.stop_driving
        assert second.effective_safety == "critical" and second.stop_driving

    def test_strong_unrelated_complaint_opens_clean_incident(self, engine):
        session_id = engine.start_session()
        engine.process(session_id, "الفرامل طرية وبتنزل للآخر")
        second = engine.process(session_id, "العربية بتنتش ومش بتسحب")
        state = engine.get_session(session_id)
        assert second.type != "SAFETY_ALERT"
        assert second.effective_safety == "attention"
        assert second.stop_driving is False
        assert state.active_profile_id == "ENG_MISFIRE"
        assert state.red_flags == []

    def test_overheating_alert_forbids_opening_a_hot_cap(self, engine):
        decision = converse(engine, ["الحرارة دخلت الأحمر"])[-1]
        assert "غطاء الردياتير" in decision.message_ar


class TestNoOverEscalation:
    @pytest.mark.parametrize("query", [
        "الشبابيك مش شغالة",
        "زجاج الباب مش بيتحرك",
        "أنوار التابلوه بترعش",
        "في دخنة أول ما بدورها الصبح بس",
    ])
    def test_benign_faults_do_not_stop_the_driver(self, engine, query):
        decision = converse(engine, [query])[-1]
        assert decision.stop_driving is False
        assert decision.effective_safety != "critical"

    def test_brake_noise_is_urgent_not_critical(self, engine):
        decision = converse(engine, ["الفرامل بتصفر"])[-1]
        assert decision.effective_safety == "urgent"
        assert decision.stop_driving is False

    def test_exhaust_smoke_is_not_engine_bay_smoke(self, engine):
        exhaust = converse(engine, ["العربية بتدخن من ورا"])[-1]
        bay = converse(engine, ["في دخان طالع من تحت الكبوت"])[-1]
        assert exhaust.stop_driving is False
        assert bay.stop_driving is True

    def test_negated_fuel_smell_does_not_fire_red_flag(self, engine):
        decision = converse(
            engine, ["العربية بتنتش ومفيش ريحة بنزين"])[-1]
        assert "RF_FUEL_SMELL" not in decision.red_flags
        assert decision.stop_driving is False


# ==========================================================================
# Conversation behaviour
# ==========================================================================
class TestConversationFlow:
    def test_opens_with_a_question_not_a_diagnosis(self, engine):
        decision = converse(engine, ["العربية بتنتش"])[-1]
        assert decision.type == "ASK_QUESTION"
        assert decision.question_ar

    def test_questions_are_never_repeated(self, engine):
        decisions = converse(engine, [
            "العربية بتنتش", "بعد ما تسخن", "اه", "لأ", "مش عارف"])
        asked = [d.question_id for d in decisions if d.question_id]
        assert len(asked) == len(set(asked))

    def test_conversation_terminates(self, engine):
        decisions = converse(engine, [
            "العربية بتنتش", "بعد ما تسخن", "اه بتزيد مع دوسة البنزين",
            "اه لمبة التشيك منورة", "مش عارف"])
        assert decisions[-1].type != "ASK_QUESTION"

    def test_question_cap_is_respected(self, engine):
        decisions = converse(engine, ["العربية بتنتش"] + ["مش عارف"] * 8)
        asked = [d for d in decisions if d.type == "ASK_QUESTION"]
        assert len(asked) <= DEFAULT_CONFIG.questions.max_questions

    def test_user_can_ask_for_the_answer_now(self, engine):
        decisions = converse(engine, ["العربية بتنتش", "خلاص قولي رأيك"])
        assert decisions[-1].type in ("DIFFERENTIAL", "REFER_TO_WORKSHOP")

    def test_evidence_is_structured_not_free_text(self, engine):
        session_id = engine.start_session()
        engine.process(session_id, "العربية بتنتش")
        engine.process(session_id, "بعد ما تسخن")
        state = engine.get_session(session_id)
        engine.end_session(session_id)
        assert state.evidence
        item = state.evidence[0]
        assert item.feature and item.source == "user_answer"
        assert item.question_id

    def test_state_is_tracked_not_just_chat_history(self, engine):
        session_id = engine.start_session()
        engine.process(session_id, "العربية بتنتش")
        state = engine.get_session(session_id)
        engine.end_session(session_id)
        payload = state.to_dict()
        for key in ("detected_symptoms", "candidate_profiles",
                    "candidate_causes", "asked_questions", "evidence",
                    "effective_safety", "session_id", "turn"):
            assert key in payload

    def test_unknown_session_is_rejected(self, engine):
        with pytest.raises(KeyError):
            engine.process("does-not-exist", "العربية بتنتش")

    def test_sessions_are_isolated(self, engine):
        a = engine.start_session()
        b = engine.start_session()
        engine.process(a, "الفرامل بتصفر")
        engine.process(b, "العربية بتنتش")
        assert engine.get_session(a).active_profile_id != \
            engine.get_session(b).active_profile_id
        engine.end_session(a)
        engine.end_session(b)


class TestDecisionTypes:
    def test_all_decision_types_are_declared(self, engine):
        cases = [
            "العربية بتنتش", "الحرارة دخلت الأحمر", "العربية فيها صوت",
            "التكييف في البيت بايظ", "عاوز أغير زيت الفتيس إمتى؟",
        ]
        for query in cases:
            decision = converse(engine, [query])[-1]
            assert decision.type in DECISION_TYPES

    def test_out_of_scope_is_refused_cleanly(self, engine):
        decision = converse(engine, ["التكييف في البيت بايظ"])[-1]
        assert decision.type == "OUT_OF_SCOPE"
        assert decision.possible_causes == []

    def test_maintenance_query_is_not_a_fault(self, engine):
        decision = converse(engine, ["عاوز أغير زيت الفتيس إمتى؟"])[-1]
        assert decision.type == "MAINTENANCE_QUERY"
        assert decision.possible_causes == []

    def test_vague_input_asks_for_detail_instead_of_guessing(self, engine):
        decision = converse(engine, ["العربية فيها صوت"])[-1]
        assert decision.type == "NEEDS_MORE_INFORMATION"
        assert decision.possible_causes == []

    def test_unknown_input_never_fabricates_a_diagnosis(self, engine):
        decision = converse(engine, ["النهاردة الجو حلو والدنيا ربيع"])[-1]
        assert decision.type in ("NEEDS_MORE_INFORMATION",
                                 "LOW_CONFIDENCE_MATCH", "OUT_OF_SCOPE")
        assert decision.possible_causes == []

    def test_every_answer_carries_its_knowledge_status(self, engine):
        for query in ["العربية بتنتش", "الفرامل بتصفر", "الحرارة دخلت الأحمر"]:
            decision = converse(engine, [query])[-1]
            assert decision.knowledge_status == "UNVALIDATED"


# ==========================================================================
# Cause scoring
# ==========================================================================
class TestCauseScoring:
    def _causes(self):
        return [
            {"cause_id": "CAUSE_SPARK_PLUGS", "likelihood": "common"},
            {"cause_id": "CAUSE_IGNITION_COIL", "likelihood": "common"},
            {"cause_id": "CAUSE_FUEL_INJECTOR", "likelihood": "possible"},
            {"cause_id": "CAUSE_LOW_COMPRESSION", "likelihood": "less_common"},
        ]

    def test_base_scores_come_from_kb_likelihood(self):
        ranked = score_causes(ScoringInput(self._causes(), [], {}),
                              DEFAULT_CONFIG.scoring)
        by_id = {c.cause_id: c for c in ranked}
        assert by_id["CAUSE_SPARK_PLUGS"].base_score == 3
        assert by_id["CAUSE_FUEL_INJECTOR"].base_score == 2
        assert by_id["CAUSE_LOW_COMPRESSION"].base_score == 1

    def test_evidence_moves_the_ranking(self):
        before = score_causes(ScoringInput(self._causes(), [], {}),
                              DEFAULT_CONFIG.scoring)
        after = score_causes(
            ScoringInput(self._causes(), [],
                         {"Q_ENG_WHEN_MISFIRE": "hot"}),
            DEFAULT_CONFIG.scoring)
        coil_before = next(c for c in before
                           if c.cause_id == "CAUSE_IGNITION_COIL")
        coil_after = next(c for c in after
                          if c.cause_id == "CAUSE_IGNITION_COIL")
        assert coil_after.score > coil_before.score

    def test_every_cause_explains_its_score(self):
        ranked = score_causes(
            ScoringInput(self._causes(), [], {"Q_ENG_UNDER_LOAD": "yes"}),
            DEFAULT_CONFIG.scoring)
        for cause in ranked:
            assert cause.reasons
            assert all(isinstance(r, str) and r for r in cause.reasons)

    def test_exclusion_rules_a_cause_out(self):
        causes = [
            {"cause_id": "CAUSE_CLUTCH_WORN", "likelihood": "common"},
            {"cause_id": "CAUSE_ATF_LEVEL", "likelihood": "common"},
        ]
        ranked = score_causes(
            ScoringInput(causes, [], {"Q_VEHICLE_TRANSMISSION": "automatic"}),
            DEFAULT_CONFIG.scoring)
        clutch = next(c for c in ranked if c.cause_id == "CAUSE_CLUTCH_WORN")
        assert clutch.confidence_band == "ruled_out"

    def test_bands_are_ordinal_not_percentages(self):
        ranked = score_causes(ScoringInput(self._causes(), [], {}),
                              DEFAULT_CONFIG.scoring)
        for cause in ranked:
            assert cause.confidence_band in (
                "most_likely", "more_likely", "possible", "less_likely",
                "ruled_out")
            assert "%" not in cause.confidence_band

    def test_scoring_is_deterministic(self):
        data = ScoringInput(self._causes(), [], {"Q_ENG_UNDER_LOAD": "yes"})
        assert [c.to_dict() for c in
                score_causes(data, DEFAULT_CONFIG.scoring)] == \
               [c.to_dict() for c in score_causes(data, DEFAULT_CONFIG.scoring)]

    def test_dominance_gap(self):
        ranked = score_causes(ScoringInput(self._causes(), [], {}),
                              DEFAULT_CONFIG.scoring)
        assert dominance(ranked) >= 0


# ==========================================================================
# Question selection and checks
# ==========================================================================
class TestQuestionSelection:
    def _live(self):
        return [
            ScoredCause("CAUSE_SPARK_PLUGS", 3, 3, rank=1),
            ScoredCause("CAUSE_IGNITION_COIL", 3, 3, rank=2),
        ]

    def test_picks_a_question_that_separates_the_leaders(self):
        candidate = select_question(
            ["Q_ENG_WHEN_MISFIRE", "Q_WHEN_STARTED"], self._live(), [],
            "attention", [], DEFAULT_CONFIG.questions)
        assert candidate is not None
        assert candidate.question_id == "Q_ENG_WHEN_MISFIRE"

    def test_already_asked_questions_are_penalised(self):
        candidate = select_question(
            ["Q_ENG_WHEN_MISFIRE"], self._live(), ["Q_ENG_WHEN_MISFIRE"],
            "attention", [], DEFAULT_CONFIG.questions)
        assert candidate is None

    def test_safety_questions_win_when_the_level_is_high(self):
        candidate = select_question(
            ["Q_ENG_WHEN_MISFIRE", "Q_SAFETY_FUEL_OR_SMOKE"], self._live(), [],
            "critical", [], DEFAULT_CONFIG.questions)
        assert candidate.question.qtype == "safety"

    def test_stops_when_nothing_is_worth_asking(self):
        decision = should_stop_asking([], self._live(), 0, "normal", None,
                                      DEFAULT_CONFIG.questions)
        assert decision.should_stop is True

    def test_stops_when_one_cause_dominates(self):
        candidate = select_question(
            ["Q_ENG_WHEN_MISFIRE"], self._live(), [], "attention", [],
            DEFAULT_CONFIG.questions)
        decision = should_stop_asking(
            ["Q_A"], self._live(), 10, "attention", candidate,
            DEFAULT_CONFIG.questions)
        assert decision.should_stop is True

    def test_stops_on_user_request(self):
        decision = should_stop_asking([], self._live(), 0, "normal", None,
                                      DEFAULT_CONFIG.questions,
                                      user_requested=True)
        assert decision.should_stop is True
        assert decision.reason


class TestCheckSafety:
    def test_hazardous_checks_are_never_presentable(self):
        for check in CHECKS:
            if (check.requires_hot_engine_access
                    or check.requires_vehicle_lifting
                    or check.requires_brake_disassembly):
                assert is_user_presentable(check) is False, check.check_id

    def test_fuel_access_with_engine_running_is_not_presentable(self):
        assert is_user_presentable(CHECK_BY_ID["CHK_FUEL_PRESSURE_TEST"]) is False

    def test_workshop_checks_are_not_presentable(self):
        for check in CHECKS:
            if check.difficulty == "workshop":
                assert is_user_presentable(check) is False

    def test_split_keeps_unsafe_checks_out_of_the_user_list(self):
        split = select_checks(["CHK_OBD_SCAN", "CHK_FAN_OPERATION",
                               "CHK_BRAKE_INSPECTION_WORKSHOP"])
        user_ids = {c.check_id for c in split.user_checks}
        assert "CHK_OBD_SCAN" in user_ids
        assert "CHK_FAN_OPERATION" not in user_ids
        assert "CHK_BRAKE_INSPECTION_WORKSHOP" not in user_ids

    def test_engine_never_surfaces_an_unsafe_check_as_diy(self, engine):
        decisions = converse(engine, [
            "العربية بتسخن مني", "في الزحمة بس", "لأ المروحة مش بتلف",
            "لأ المياه مش بتنقص"])
        final = decisions[-1]
        for check in final.recommended_checks:
            bank = CHECK_BY_ID[check.check_id]
            if is_user_presentable(bank):
                continue
            # Present, but only ever as workshop work — never as a user step.
            assert bank.user_safe is False or bank.difficulty == "workshop"

    def test_cold_engine_checks_state_it(self, engine):
        decisions = converse(engine, ["العربية بتسخن مني", "في الزحمة بس",
                                      "لأ المروحة مش بتلف", "مش عارف"])
        for check in decisions[-1].recommended_checks:
            bank = CHECK_BY_ID[check.check_id]
            if bank.engine_must_be_cold:
                assert "بارد" in (bank.safety_note_ar + bank.description_ar)
