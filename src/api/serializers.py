"""Privacy-aware conversion from engine dataclasses to public contracts."""

from __future__ import annotations

from typing import Any

from src.diagnostic.schemas import Decision, ScoredCause, SessionState

from .schemas import (
    CauseResponse,
    CheckResponse,
    DiagnosticResponse,
    DiagnosticStateResponse,
    QuestionResponse,
    SafetyResponse,
)


def cause_response(cause: ScoredCause) -> CauseResponse:
    return CauseResponse(
        id=cause.cause_id,
        name_ar=cause.name_ar,
        rank=cause.rank,
        confidence_band=cause.confidence_band,
        likelihood=cause.likelihood,
        reasons=list(cause.reasons),
        service_type=cause.service_type,
    )


def decision_response(decision: Decision, *, include_debug: bool = False) -> DiagnosticResponse:
    question = None
    if decision.question_ar:
        question = QuestionResponse(
            id=decision.question_id,
            text_ar=decision.question_ar,
            options_ar=list(decision.options_ar),
        )
    debug: dict[str, Any] | None = None
    if include_debug:
        debug = {
            "symptom_id": decision.symptom_id,
            "profile_id": decision.profile_id,
            "match_confidence": round(decision.match_confidence, 4),
            "trace": decision.trace,
        }
    return DiagnosticResponse(
        decision_type=decision.type,
        message_ar=decision.message_ar,
        question=question,
        safety=SafetyResponse(
            level=decision.effective_safety,
            stop_driving=decision.stop_driving,
            red_flags=list(decision.red_flags),
            codes=list(decision.safety_codes),
        ),
        possible_causes=[cause_response(cause) for cause in decision.possible_causes],
        user_safe_checks=[
            CheckResponse(
                id=check.check_id,
                description_ar=check.description_ar,
                difficulty=check.difficulty,
                safety_note_ar=check.safety_note_ar,
            )
            for check in decision.recommended_checks
            if check.user_safe
        ],
        service_routes=list(decision.service_route),
        match_quality=decision.match_quality,
        knowledge_status=decision.knowledge_status,
        session_id=decision.session_id,
        turn=decision.turn,
        debug=debug,
    )


def state_response(state: SessionState, *, include_debug: bool = False) -> DiagnosticStateResponse:
    debug = None
    if include_debug:
        debug = {
            "active_symptom_id": state.active_symptom_id,
            "active_profile_id": state.active_profile_id,
            "asked_question_ids": list(state.asked_questions),
        }
    return DiagnosticStateResponse(
        session_id=state.session_id,
        turn=state.turn,
        vehicle=state.vehicle.known_fields(),
        effective_safety=state.effective_safety,
        stop_driving=state.stop_driving,
        red_flags=list(state.red_flags),
        pending_question=bool(state.pending_question_id),
        detected_symptoms=[item.concept for item in state.detected_symptoms],
        candidate_causes=[cause_response(cause) for cause in state.candidate_causes],
        knowledge_status=state.knowledge_status,
        resolved=state.resolved,
        debug=debug,
    )
