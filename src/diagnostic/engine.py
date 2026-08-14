"""The diagnostic engine: one pipeline, one decision per turn.

    input → normalize → intent → symptoms → RED FLAGS → retrieval
          → profile → evidence → cause scoring → question or answer

Red flags run before retrieval, not after: if a driver mentions a fuel smell
while describing a misfire, the engine must not spend a turn asking about
spark plugs. Everything downstream is deterministic — the same session replayed
produces the same decisions.

The engine never invents. Causes, checks, questions, safety wording and service
routes all come from the curated KB; this module only chooses between them.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path

from src.knowledge.families import FAMILY_BY_KEY

from . import response
from .cause_scoring import ScoringInput, contenders, dominance, ruled_out, score_causes
from .check_selector import checks_for_causes, select_checks
from .config import DEFAULT_CONFIG, EngineConfig, index_dir, kb_path
from .intent import classify_intent
from .knowledge_policy import KnowledgeBaseView, KnowledgeEntry, load_knowledge
from .normalizer import normalize_user_input
from .question_effects import EFFECTS_BY_QUESTION, parse_answer, question_options
from .question_selector import select_question, should_stop_asking
from .retrieval import HybridRetriever
from .safety_engine import evaluate as evaluate_safety
from .safety_engine import primary_safety_message, red_flag_labels
from .schemas import Decision, Evidence, SessionState
from .symptom_matcher import concept_labels, extract_symptoms, is_vague
from .trace import TurnTrace

def _has_distinctive_cue(option, text: str) -> bool:
    """True when the text matches a cue unique to this option.

    Generic affirmation and negation are excluded: they belong to whichever
    question was actually on the table.
    """
    import re as _re

    from src.data_quality.ontology import _synonym_pattern  # noqa: PLC2701

    from .question_effects import _NO_CUES, _UNKNOWN_CUES, _YES_CUES

    generic = set(_YES_CUES) | set(_NO_CUES) | set(_UNKNOWN_CUES)
    key = normalize_user_input(text).comparison_text
    for cue in option.cues:
        if cue in generic or len(cue) < 4:
            continue
        if _re.search(_synonym_pattern(cue), key):
            return True
    return False


#: Phrases that mean "stop asking and tell me what you think".
_WRAP_UP_CUES = ("خلاص", "قولي", "ايه رايك", "إيه رأيك", "كفاية", "بص",
                 "just tell me", "what do you think", "enough")


@dataclass
class DiagnosticEngine:
    """Stateless across sessions; state lives in ``SessionState``."""

    view: KnowledgeBaseView
    retriever: HybridRetriever
    config: EngineConfig = field(default_factory=lambda: DEFAULT_CONFIG)
    sessions: dict[str, SessionState] = field(default_factory=dict)
    index_reason: str = ""

    # ---- construction ----------------------------------------------------
    @classmethod
    def create(cls, root: Path | None = None,
               config: EngineConfig | None = None,
               force_rebuild: bool = False) -> "DiagnosticEngine":
        config = config or DEFAULT_CONFIG
        root = root or Path.cwd()
        view = load_knowledge(kb_path(root), config.policy)
        retriever, reason = HybridRetriever.load_or_build(
            view, config, index_dir(root), force_rebuild=force_rebuild)
        return cls(view=view, retriever=retriever, config=config,
                   index_reason=reason)

    # ---- session ---------------------------------------------------------
    def start_session(self) -> str:
        state = SessionState()
        self.sessions[state.session_id] = state
        return state.session_id

    def get_session(self, session_id: str) -> SessionState:
        if session_id not in self.sessions:
            raise KeyError(f"unknown session {session_id!r}")
        return self.sessions[session_id]

    def end_session(self, session_id: str) -> None:
        self.sessions.pop(session_id, None)

    # ---- main entry point ------------------------------------------------
    def process(self, session_id: str, user_text: str) -> Decision:
        state = self.get_session(session_id)
        state.turn += 1
        state.utterances.append(user_text)
        trace = TurnTrace(turn=state.turn, original_text=user_text)
        started = time.perf_counter()

        normalized = normalize_user_input(user_text)
        trace.normalized_text = normalized.normalized_text
        trace.language_mix = normalized.detected_language_mix
        trace.timings_ms["normalize"] = (time.perf_counter() - started) * 1000

        # A critical safety floor belongs to one incident, not forever to the
        # browser session. Only a confident match to a clearly unrelated
        # symptom family opens a fresh diagnostic context. Pending answers,
        # vague turns, and related families always keep the safety floor.
        detected = extract_symptoms(user_text)
        if self._starts_clearly_new_incident(state, user_text, detected):
            self._clear_diagnostic_context(state)

        # 1. An answer to a pending question is evidence, not a new complaint.
        if state.pending_question_id:
            self._record_answer(state, user_text, trace)

        # 2. Intent gate — only on the opening turn, so a terse "اه" mid-flow
        #    is not misread as a greeting.
        if state.turn == 1 or not state.active_profile_id:
            intent, evidence = classify_intent(user_text)
            trace.intent = intent
            state.intent = intent
            if intent in ("OUT_OF_SCOPE", "MAINTENANCE_QUERY", "GREETING"):
                return self._non_diagnostic(state, intent, trace)
        else:
            trace.intent = state.intent

        # 3. Symptoms and red flags — before any retrieval.
        symptom_start = time.perf_counter()
        for symptom in detected:
            if symptom.concept not in [s.concept for s in state.detected_symptoms]:
                state.detected_symptoms.append(symptom)
        trace.matched_aliases = [s.to_dict() for s in state.detected_symptoms]
        trace.timings_ms["symptoms"] = (time.perf_counter() - symptom_start) * 1000

        entry = (self.view.by_symptom_id(state.active_symptom_id)
                 if state.active_symptom_id else None)
        verdict = evaluate_safety(user_text, entry, state.effective_safety,
                                  state.stop_driving)
        state.effective_safety = verdict.effective_safety
        state.stop_driving = verdict.stop_driving
        for flag in verdict.red_flags:
            if flag not in state.red_flags:
                state.red_flags.append(flag)
        trace.red_flags = list(state.red_flags)
        trace.safety = verdict.to_dict()

        # 4. Safety pre-empts the conversation when it demands action now.
        if verdict.demands_immediate_response:
            self._remember_critical_incident_family(
                state, user_text, detected)
            return self._safety_alert(state, verdict, trace)

        # 5. Retrieval.
        retrieval_start = time.perf_counter()
        result = None
        if not state.active_symptom_id or detected:
            context_families = tuple(
                {c.family for c in state.candidate_profiles})
            context_profiles = tuple(
                {c.profile_id for c in state.candidate_profiles})
            result = self.retriever.retrieve(
                user_text, self.config, detected,
                context_families=context_families,
                context_profiles=context_profiles)
            trace.retrieval = result.to_dict()
        trace.timings_ms["retrieval"] = (
            time.perf_counter() - retrieval_start) * 1000

        if result is not None and result.candidates:
            if not state.active_symptom_id:
                # Commit only on a confident match. Vagueness is a fallback
                # signal: it decides borderline cases, but it does not veto a
                # retrieval result the whole index already agrees on.
                confident = result.match_quality == "high_match"
                if confident or (result.match_quality == "ambiguous"
                                 and not is_vague(
                                     user_text,
                                     self.config.thresholds.min_content_tokens)
                                 and len(result.competing_families) == 1
                                 and result.top_score
                                 >= self.config.thresholds.ambiguous):
                    best = result.best
                    state.active_symptom_id = best.symptom_id
                    state.active_profile_id = best.profile_id
                    state.candidate_profiles = list(result.candidates)
                else:
                    state.candidate_profiles = list(result.candidates)
                    return self._insufficient_match(state, result, trace)

        if not state.active_symptom_id:
            return self._insufficient_match(state, result, trace)

        entry = self.view.by_symptom_id(state.active_symptom_id)
        if entry is None:
            return self._insufficient_match(state, result, trace)

        trace.selected_symptom_id = entry.symptom_id
        trace.selected_profile_id = entry.profile_id

        # Re-evaluate safety now that a profile is committed.
        verdict = evaluate_safety(user_text, entry, state.effective_safety,
                                  state.stop_driving)
        state.effective_safety = verdict.effective_safety
        state.stop_driving = verdict.stop_driving
        trace.safety = verdict.to_dict()
        if verdict.demands_immediate_response:
            self._remember_critical_incident_family(
                state, user_text, detected)
            return self._safety_alert(state, verdict, trace)

        # 6. Score causes against the evidence gathered so far.
        ranked = score_causes(
            ScoringInput(
                causes=list(entry.raw.get("possible_causes", [])),
                evidence=list(state.evidence),
                answers=dict(state.answers),
            ),
            self.config.scoring,
        )
        state.candidate_causes = ranked
        state.ruled_out_causes = ruled_out(ranked)
        trace.cause_scores = [c.to_dict() for c in ranked]
        trace.evidence_applied = [e.to_dict() for e in state.evidence]

        # 7. Ask, or answer.
        live = contenders(ranked, self.config.scoring)
        question_ids = [str(q.get("question_id", ""))
                        for q in entry.raw.get("follow_up_questions", [])]
        candidate = select_question(
            question_ids, live, state.asked_questions,
            state.effective_safety,
            [c.family for c in state.candidate_profiles][:3],
            self.config.questions,
        )
        if candidate is not None:
            trace.question_candidates = [{
                "question_id": candidate.question_id,
                "value": candidate.value,
                "separation": candidate.separation,
                "safety_value": candidate.safety_value,
            }]

        stop = should_stop_asking(
            state.asked_questions, live, dominance(ranked),
            state.effective_safety, candidate, self.config.questions,
            user_requested=self._wants_wrap_up(user_text),
        )
        trace.stop_reason = stop.reason

        if not stop.should_stop and candidate is not None:
            return self._ask(state, candidate, verdict, trace, started,
                             ranked)
        return self._differential(state, entry, ranked, verdict, trace, started)

    # ---- decision builders -----------------------------------------------
    def _ask(self, state, candidate, verdict, trace, started,
             ranked=None) -> Decision:
        state.pending_question_id = candidate.question_id
        state.asked_questions.append(candidate.question_id)
        trace.question_chosen = candidate.question_id
        trace.decision_type = "ASK_QUESTION"
        trace.knowledge_status = self.view.status_for([state.active_symptom_id])

        options = question_options(candidate.question_id)
        decision = Decision(
            type="ASK_QUESTION",
            question_id=candidate.question_id,
            question_ar=candidate.question.question_ar,
            options_ar=options,
            message_ar=response.render_question(
                candidate.question.question_ar, options, state.turn),
            effective_safety=state.effective_safety,
            stop_driving=state.stop_driving,
            red_flags=list(state.red_flags),
            safety_codes=list(verdict.safety_codes),
            possible_causes=list(ranked or state.candidate_causes),
            symptom_id=state.active_symptom_id,
            profile_id=state.active_profile_id,
            match_quality="high_match",
            match_confidence=self._match_confidence(state),
            knowledge_status=trace.knowledge_status,
        )
        return self._finish(state, decision, trace, started)

    def _differential(self, state, entry, ranked, verdict, trace,
                      started) -> Decision:
        state.pending_question_id = ""
        state.resolved = True

        live = [c for c in ranked if c.confidence_band != "ruled_out"]
        check_ids = [str(c.get("check_id", ""))
                     for c in entry.raw.get("diagnostic_checks", [])]
        ordered = checks_for_causes([c.cause_id for c in live[:2]], check_ids)
        split = select_checks(ordered)

        service_route = [str(s) for s in entry.raw.get("service_type", [])]
        knowledge_status = self.view.status_for([entry.symptom_id])

        decision_type = "DIFFERENTIAL"
        if not split.user_checks and split.workshop_checks:
            decision_type = "REFER_TO_WORKSHOP"

        trace.decision_type = decision_type
        trace.knowledge_status = knowledge_status

        decision = Decision(
            type=decision_type,
            message_ar=response.render_differential(
                ranked, split.user_checks, split.workshop_checks,
                service_route, knowledge_status),
            effective_safety=state.effective_safety,
            stop_driving=state.stop_driving,
            red_flags=list(state.red_flags),
            safety_codes=list(verdict.safety_codes),
            possible_causes=ranked,
            recommended_checks=split.all,
            service_route=service_route,
            symptom_id=entry.symptom_id,
            profile_id=entry.profile_id,
            match_quality="high_match",
            match_confidence=self._match_confidence(state),
            knowledge_status=knowledge_status,
        )
        return self._finish(state, decision, trace, started)

    def _safety_alert(self, state, verdict, trace) -> Decision:
        state.pending_question_id = ""
        trace.decision_type = "SAFETY_ALERT"
        trace.knowledge_status = "UNVALIDATED"
        message = response.render_safety_alert(
            primary_safety_message(verdict), verdict.stop_driving,
            red_flag_labels(verdict.red_flags))
        decision = Decision(
            type="SAFETY_ALERT",
            message_ar=message,
            effective_safety=verdict.effective_safety,
            stop_driving=verdict.stop_driving,
            red_flags=list(verdict.red_flags),
            safety_codes=list(verdict.safety_codes),
            service_route=self._recovery_route(verdict),
            symptom_id=state.active_symptom_id,
            profile_id=state.active_profile_id,
            match_quality="high_match" if state.active_symptom_id else "ambiguous",
            knowledge_status=self.view.status_for(
                [state.active_symptom_id] if state.active_symptom_id else []),
        )
        return self._finish(state, decision, trace, time.perf_counter())

    def _insufficient_match(self, state, result, trace) -> Decision:
        quality = result.match_quality if result else "no_match"
        families = (result.competing_families if result else [])[:3]

        vague = is_vague(state.utterances[-1] if state.utterances else "",
                         self.config.thresholds.min_content_tokens)

        if quality == "ambiguous" and len(families) > 1:
            decision_type = "NEEDS_MORE_INFORMATION"
            labels = [FAMILY_BY_KEY[f].label_ar
                      for f in families if f in FAMILY_BY_KEY]
            message = response.render_clarification(labels)
        elif vague:
            # The retrieval score is beside the point: the driver has not said
            # enough for any match to mean anything.
            decision_type = "NEEDS_MORE_INFORMATION"
            message = response.render_needs_more_information(
                concept_labels(state.detected_symptoms))
        elif quality in ("low_information", "no_match"):
            decision_type = "NEEDS_MORE_INFORMATION"
            message = response.render_needs_more_information(
                concept_labels(state.detected_symptoms))
        else:
            decision_type = "LOW_CONFIDENCE_MATCH"
            message = response.render_low_confidence("")

        trace.decision_type = decision_type
        trace.knowledge_status = "UNVALIDATED"
        decision = Decision(
            type=decision_type,
            message_ar=message,
            effective_safety=state.effective_safety,
            stop_driving=state.stop_driving,
            red_flags=list(state.red_flags),
            match_quality=quality,
            match_confidence=result.top_score if result else 0.0,
            knowledge_status="UNVALIDATED",
        )
        return self._finish(state, decision, trace, time.perf_counter())

    def _non_diagnostic(self, state, intent, trace) -> Decision:
        mapping = {
            "OUT_OF_SCOPE": ("OUT_OF_SCOPE", response.render_out_of_scope()),
            "MAINTENANCE_QUERY": ("MAINTENANCE_QUERY",
                                  response.render_maintenance_query()),
            "GREETING": ("NEEDS_MORE_INFORMATION", response.render_greeting()),
        }
        decision_type, message = mapping[intent]
        trace.decision_type = decision_type
        decision = Decision(
            type=decision_type,
            message_ar=message,
            effective_safety=state.effective_safety,
            match_quality="no_match",
            knowledge_status="UNVALIDATED",
        )
        return self._finish(state, decision, trace, time.perf_counter())

    # ---- helpers ---------------------------------------------------------
    def _starts_clearly_new_incident(self, state: SessionState, user_text: str,
                                     detected) -> bool:
        """Return true only for a strong, ontology-disjoint topic change.

        A safety alert often returns before a profile is committed. The
        incident-family anchor recorded on that alert lets a later standalone
        complaint be compared without weakening continuation safety. Retrieval
        must independently agree on one family and its plausible subsystems
        must have negligible overlap with every incident anchor.
        """
        if (not state.stop_driving
                or state.effective_safety != "critical"
                or state.pending_question_id
                or not state.critical_incident_families
                or not any(item.source == "alias" for item in detected)):
            return False
        result = self.retriever.retrieve(
            user_text, self.config, detected,
            context_families=(), context_profiles=())
        if (result.match_quality != "high_match"
                or len(result.competing_families) != 1
                or result.best is None):
            return False
        new_family = result.best.family
        if new_family in state.critical_incident_families:
            return False
        new = FAMILY_BY_KEY.get(new_family)
        if new is None:
            return False
        for family_key in state.critical_incident_families:
            previous = FAMILY_BY_KEY.get(family_key)
            if previous is None:
                return False
            shared = (previous.plausible_subsystems
                      & new.plausible_subsystems)
            combined = (previous.plausible_subsystems
                        | new.plausible_subsystems)
            if shared and len(shared) / max(1, len(combined)) > 0.10:
                return False
        return True

    def _remember_critical_incident_family(self, state: SessionState,
                                            user_text: str, detected) -> None:
        """Anchor a critical incident only when retrieval strongly agrees."""
        result = self.retriever.retrieve(
            user_text, self.config, detected,
            context_families=(), context_profiles=())
        if (result.match_quality != "high_match"
                or len(result.competing_families) != 1
                or result.best is None):
            return
        family = result.best.family
        if family not in state.critical_incident_families:
            state.critical_incident_families.append(family)

    @staticmethod
    def _clear_diagnostic_context(state: SessionState) -> None:
        """Clear one incident while preserving session identity and vehicle."""
        state.detected_symptoms.clear()
        state.red_flags.clear()
        state.candidate_profiles.clear()
        state.candidate_causes.clear()
        state.asked_questions.clear()
        state.pending_question_id = ""
        state.answers.clear()
        state.evidence.clear()
        state.ruled_out_causes.clear()
        state.active_symptom_id = ""
        state.active_profile_id = ""
        state.effective_safety = "normal"
        state.stop_driving = False
        state.critical_incident_families.clear()
        state.knowledge_status = "UNVALIDATED"
        state.intent = "FAULT_DIAGNOSIS"
        state.resolved = False

    def _record_answer(self, state: SessionState, user_text: str,
                       trace: TurnTrace) -> None:
        question_id = state.pending_question_id
        value, option = parse_answer(question_id, user_text)
        state.pending_question_id = ""
        if value == "unparsed":
            # Not an answer to *this* question — but it may plainly answer a
            # different one, so scan before giving up. Guessing is still
            # forbidden; only distinctive vocabulary counts.
            self._capture_volunteered_answers(state, user_text)
            return
        state.answers[question_id] = value
        effects = EFFECTS_BY_QUESTION.get(question_id)
        feature = effects.feature if effects else question_id
        feature_value = option.feature_value if option else value
        state.evidence.append(Evidence(
            feature=feature,
            value=feature_value,
            source="user_answer",
            question_id=question_id,
            raw_answer=user_text,
            turn=state.turn,
        ))
        if effects and effects.collects_context and option is not None:
            setattr(state.vehicle, effects.collects_context, str(option.value))
        self._capture_volunteered_answers(state, user_text)

    def _capture_volunteered_answers(self, state: SessionState,
                                     user_text: str) -> None:
        """Record answers the driver volunteered to questions we did not ask.

        People answer ahead: asked whether the dash lights hold, they reply
        "yes, it starts with a jump". Only *distinctive* option vocabulary is
        matched — a bare "أه" stays with the question that was actually asked.
        """
        entry = (self.view.by_symptom_id(state.active_symptom_id)
                 if state.active_symptom_id else None)
        if entry is None:
            return
        for raw in entry.raw.get("follow_up_questions", []):
            question_id = str(raw.get("question_id", ""))
            if question_id in state.answers:
                continue
            effects = EFFECTS_BY_QUESTION.get(question_id)
            if effects is None:
                continue
            value, option = parse_answer(question_id, user_text)
            if option is None or value in ("unparsed", "unknown"):
                continue
            if not _has_distinctive_cue(option, user_text):
                continue
            state.answers[question_id] = value
            state.evidence.append(Evidence(
                feature=effects.feature,
                value=option.feature_value,
                source="user_statement",
                question_id=question_id,
                raw_answer=user_text,
                turn=state.turn,
            ))

    def _wants_wrap_up(self, text: str) -> bool:
        key = normalize_user_input(text).comparison_text
        return any(cue in key for cue in _WRAP_UP_CUES)

    def _match_confidence(self, state: SessionState) -> float:
        if not state.candidate_profiles:
            return 0.0
        return state.candidate_profiles[0].score

    def _recovery_route(self, verdict) -> list[str]:
        routes: list[str] = []
        for code in verdict.immediate_action_codes:
            from src.knowledge.question_bank import ACTION_BY_ID

            action = ACTION_BY_ID.get(code)
            if action and action.service_type not in routes:
                routes.append(action.service_type)
        return routes or (["towing"] if verdict.stop_driving else [])

    def _finish(self, state: SessionState, decision: Decision,
                trace: TurnTrace, started: float) -> Decision:
        decision.session_id = state.session_id
        decision.turn = state.turn
        trace.timings_ms["turn_total"] = (time.perf_counter() - started) * 1000
        state.knowledge_status = decision.knowledge_status
        if self.config.collect_trace:
            decision.trace = trace.to_dict()
            decision.trace["_render"] = trace.render()
        return decision
