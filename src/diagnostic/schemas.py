"""Structured types for the diagnostic engine.

Three kinds of confidence appear in this system and they are deliberately kept
apart, with three different names:

``match_confidence``  how sure we are we understood the words        (retrieval)
``confidence_band``   how a cause ranks against its siblings          (ranking)
``knowledge_status``  whether a mechanic has approved the knowledge   (approval)

Mixing them would let "we matched the text well" read as "this is the fault",
which is the failure mode this whole project exists to avoid.
"""

from __future__ import annotations

import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any

# --------------------------------------------------------------------------
# Controlled vocabularies
# --------------------------------------------------------------------------
DECISION_TYPES = (
    "SAFETY_ALERT",
    "ASK_QUESTION",
    "SUGGEST_CHECK",
    "DIFFERENTIAL",
    "REFER_TO_WORKSHOP",
    "NEEDS_MORE_INFORMATION",
    "LOW_CONFIDENCE_MATCH",
    "OUT_OF_SCOPE",
    "MAINTENANCE_QUERY",
)

MATCH_QUALITIES = ("high_match", "ambiguous", "low_information", "no_match")

CONFIDENCE_BANDS = ("most_likely", "more_likely", "possible", "less_likely",
                    "ruled_out")

KNOWLEDGE_STATUSES = ("VALIDATED", "UNVALIDATED", "PARTIALLY_VALIDATED")

EVIDENCE_SOURCES = ("user_answer", "user_statement", "red_flag",
                    "check_result", "vehicle_context")

EVIDENCE_STRENGTHS = ("strongly_support", "support", "neutral", "weaken",
                      "strongly_weaken", "exclude")

INTENTS = ("FAULT_DIAGNOSIS", "MAINTENANCE_QUERY", "OUT_OF_SCOPE",
           "GREETING", "UNCLEAR")


# --------------------------------------------------------------------------
# Input understanding
# --------------------------------------------------------------------------
@dataclass
class NormalizedInput:
    original_text: str
    normalized_text: str
    comparison_text: str
    detected_language_mix: str
    matched_aliases: list[str] = field(default_factory=list)
    tokens: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class DetectedSymptom:
    """One symptom found in the utterance.

    ``match_confidence`` describes how confidently the *words* were matched.
    It says nothing about how likely the fault is.
    """

    concept: str
    match_confidence: float
    evidence_span: str
    source: str = "alias"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class RetrievalSignals:
    alias: float = 0.0
    lexical: float = 0.0
    semantic: float = 0.0
    family: float = 0.0
    context: float = 0.0

    def to_dict(self) -> dict[str, float]:
        return {k: round(v, 4) for k, v in asdict(self).items()}


@dataclass
class RetrievalCandidate:
    symptom_id: str
    profile_id: str
    family: str
    symptom: str
    score: float
    signals: RetrievalSignals = field(default_factory=RetrievalSignals)
    knowledge_status: str = "UNVALIDATED"
    approval_status: str = "UNREVIEWED"

    def to_dict(self) -> dict[str, Any]:
        return {
            "symptom_id": self.symptom_id,
            "profile_id": self.profile_id,
            "family": self.family,
            "symptom": self.symptom,
            "score": round(self.score, 4),
            "signals": self.signals.to_dict(),
            "knowledge_status": self.knowledge_status,
            "approval_status": self.approval_status,
        }


@dataclass
class RetrievalResult:
    candidates: list[RetrievalCandidate] = field(default_factory=list)
    match_quality: str = "no_match"
    top_score: float = 0.0
    margin: float = 0.0
    competing_families: list[str] = field(default_factory=list)

    @property
    def best(self) -> RetrievalCandidate | None:
        return self.candidates[0] if self.candidates else None

    def to_dict(self) -> dict[str, Any]:
        return {
            "match_quality": self.match_quality,
            "top_score": round(self.top_score, 4),
            "margin": round(self.margin, 4),
            "competing_families": self.competing_families,
            "candidates": [c.to_dict() for c in self.candidates],
        }


# --------------------------------------------------------------------------
# Evidence and scoring
# --------------------------------------------------------------------------
@dataclass
class Evidence:
    feature: str
    value: Any
    source: str
    question_id: str = ""
    raw_answer: str = ""
    turn: int = 0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ScoredCause:
    cause_id: str
    score: int
    base_score: int
    rank: int = 0
    confidence_band: str = "possible"
    likelihood: str = "possible"
    reasons: list[str] = field(default_factory=list)
    name_ar: str = ""
    service_type: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


# --------------------------------------------------------------------------
# Vehicle and session state
# --------------------------------------------------------------------------
@dataclass
class VehicleContext:
    make: str = ""
    model: str = ""
    year: str = ""
    engine: str = ""
    fuel_type: str = ""
    transmission: str = ""
    mileage: str = ""

    def known_fields(self) -> dict[str, str]:
        return {k: v for k, v in asdict(self).items() if v}

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class SessionState:
    session_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    created_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat())
    turn: int = 0

    vehicle: VehicleContext = field(default_factory=VehicleContext)
    utterances: list[str] = field(default_factory=list)

    detected_symptoms: list[DetectedSymptom] = field(default_factory=list)
    red_flags: list[str] = field(default_factory=list)
    candidate_profiles: list[RetrievalCandidate] = field(default_factory=list)
    candidate_causes: list[ScoredCause] = field(default_factory=list)

    asked_questions: list[str] = field(default_factory=list)
    pending_question_id: str = ""
    answers: dict[str, str] = field(default_factory=dict)
    evidence: list[Evidence] = field(default_factory=list)
    ruled_out_causes: list[str] = field(default_factory=list)

    active_symptom_id: str = ""
    active_profile_id: str = ""
    effective_safety: str = "normal"
    stop_driving: bool = False
    critical_incident_families: list[str] = field(default_factory=list)
    knowledge_status: str = "UNVALIDATED"
    intent: str = "FAULT_DIAGNOSIS"
    resolved: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "session_id": self.session_id,
            "created_at": self.created_at,
            "turn": self.turn,
            "vehicle": self.vehicle.to_dict(),
            "utterances": list(self.utterances),
            "detected_symptoms": [s.to_dict() for s in self.detected_symptoms],
            "red_flags": list(self.red_flags),
            "candidate_profiles": [c.to_dict() for c in self.candidate_profiles],
            "candidate_causes": [c.to_dict() for c in self.candidate_causes],
            "asked_questions": list(self.asked_questions),
            "pending_question_id": self.pending_question_id,
            "answers": dict(self.answers),
            "evidence": [e.to_dict() for e in self.evidence],
            "ruled_out_causes": list(self.ruled_out_causes),
            "active_symptom_id": self.active_symptom_id,
            "active_profile_id": self.active_profile_id,
            "effective_safety": self.effective_safety,
            "stop_driving": self.stop_driving,
            "critical_incident_families": list(
                self.critical_incident_families),
            "knowledge_status": self.knowledge_status,
            "intent": self.intent,
            "resolved": self.resolved,
        }


# --------------------------------------------------------------------------
# Engine output
# --------------------------------------------------------------------------
@dataclass
class RecommendedCheckView:
    check_id: str
    description_ar: str
    user_safe: bool
    difficulty: str
    safety_note_ar: str = ""
    hazards: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Decision:
    type: str
    message_ar: str = ""
    question_id: str = ""
    question_ar: str = ""
    options_ar: list[str] = field(default_factory=list)

    effective_safety: str = "normal"
    stop_driving: bool = False
    red_flags: list[str] = field(default_factory=list)
    safety_codes: list[str] = field(default_factory=list)

    possible_causes: list[ScoredCause] = field(default_factory=list)
    recommended_checks: list[RecommendedCheckView] = field(default_factory=list)
    service_route: list[str] = field(default_factory=list)

    match_confidence: float = 0.0
    match_quality: str = "no_match"
    knowledge_status: str = "UNVALIDATED"

    symptom_id: str = ""
    profile_id: str = ""
    session_id: str = ""
    turn: int = 0
    #: Developer-facing only. Never rendered to a user.
    trace: dict[str, Any] = field(default_factory=dict)

    def to_dict(self, include_trace: bool = False) -> dict[str, Any]:
        payload = {
            "type": self.type,
            "message_ar": self.message_ar,
            "question_id": self.question_id,
            "question_ar": self.question_ar,
            "options_ar": list(self.options_ar),
            "effective_safety": self.effective_safety,
            "stop_driving": self.stop_driving,
            "red_flags": list(self.red_flags),
            "safety_codes": list(self.safety_codes),
            "possible_causes": [c.to_dict() for c in self.possible_causes],
            "recommended_checks": [c.to_dict() for c in self.recommended_checks],
            "service_route": list(self.service_route),
            "match_confidence": round(self.match_confidence, 4),
            "match_quality": self.match_quality,
            "knowledge_status": self.knowledge_status,
            "symptom_id": self.symptom_id,
            "profile_id": self.profile_id,
            "session_id": self.session_id,
            "turn": self.turn,
        }
        if include_trace:
            payload["trace"] = self.trace
        return payload
