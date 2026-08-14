"""Choosing the next question, and knowing when to stop.

Not a fixed script and not full Bayesian inference. A practical, deterministic
heuristic that a reviewer can read:

    value = cause_separation
          + safety_value
          + profile_disambiguation
          - repetition_penalty
          - user_difficulty_penalty

``cause_separation`` is the real work: a question is worth asking when its
answers pull the *currently competing* causes in different directions. Asking
about spark plugs when spark plugs already lead by four points teaches nothing.

Stopping matters as much as asking. Five questions is the hard cap and most
conversations should end well before it.
"""

from __future__ import annotations

from dataclasses import dataclass

from src.knowledge.question_bank import QUESTION_BY_ID, Question

from .config import QuestionConfig
from .question_effects import EFFECTS_BY_QUESTION
from .schemas import ScoredCause

#: How hard a question is for an ordinary driver to answer. Workshop-flavoured
#: questions are still allowed, just deprioritised.
_DIFFICULTY: dict[str, float] = {
    "Q_BRK_ENGINE_OFF_TEST": 1.0,
    "Q_BRK_PEDAL_SINKS_STANDING": 0.6,
    "Q_TRN_FLUID_STATE": 1.0,
    "Q_TRN_ENGINE_OFF_SHIFT": 0.8,
    "Q_START_FUEL_PRIME_SOUND": 0.6,
    "Q_COOL_FAN_RUNS": 0.6,
    "Q_ELE_FLICKER_WITH_RPM": 0.4,
    "Q_TRN_CLUTCH_BITE_POINT": 0.8,
    "Q_CHS_TIRE_STATE": 0.4,
}


@dataclass
class QuestionCandidate:
    question: Question
    value: float
    separation: float
    safety_value: float
    disambiguation: float
    difficulty: float

    @property
    def question_id(self) -> str:
        return self.question.question_id


def _separation(question_id: str, live: list[ScoredCause]) -> float:
    """How much this question's answers would split the live differential.

    A question scores when different answers move different causes. If every
    answer touches the same causes the same way, the ranking will not change.
    """
    effects = EFFECTS_BY_QUESTION.get(question_id)
    if effects is None or len(live) < 2:
        return 0.0

    live_ids = {c.cause_id for c in live}
    # Weight the causes that actually matter: the top of the differential.
    weights = {c.cause_id: max(1.0, 4.0 - (c.rank - 1)) for c in live}

    per_option: list[dict[str, int]] = []
    for option in effects.options:
        # "I don't know" moves nothing. Counting it as a third outcome would
        # make a two-way question look more informative than it is.
        if option.value == "unknown":
            continue
        moves: dict[str, int] = {}
        for cause_id in option.strongly_support:
            moves[cause_id] = moves.get(cause_id, 0) + 2
        for cause_id in option.support:
            moves[cause_id] = moves.get(cause_id, 0) + 1
        for cause_id in option.weaken:
            moves[cause_id] = moves.get(cause_id, 0) - 1
        for cause_id in option.strongly_weaken:
            moves[cause_id] = moves.get(cause_id, 0) - 2
        for cause_id in option.exclude:
            moves[cause_id] = moves.get(cause_id, 0) - 4
        per_option.append({k: v for k, v in moves.items() if k in live_ids})

    if not any(per_option):
        return 0.0

    # Disagreement between options, weighted by how much each cause matters.
    total = 0.0
    for index, first in enumerate(per_option):
        for second in per_option[index + 1:]:
            for cause_id in set(first) | set(second):
                delta = abs(first.get(cause_id, 0) - second.get(cause_id, 0))
                total += delta * weights.get(cause_id, 1.0)
    return round(total / 10.0, 4)


def _safety_value(question: Question, safety_level: str) -> float:
    if question.qtype != "safety":
        return 0.0
    # A safety question is most valuable while the situation is unresolved.
    return {"critical": 3.0, "urgent": 2.0,
            "attention": 1.0}.get(safety_level, 0.5)


def _disambiguation(question: Question, competing_families: list[str]) -> float:
    """Questions that separate families beat ones that separate parts."""
    if len(competing_families) < 2:
        return 0.0
    return 1.0 if question.qtype in ("triage", "safety") else 0.0


def select_question(
    question_ids: list[str],
    live_causes: list[ScoredCause],
    asked: list[str],
    safety_level: str,
    competing_families: list[str],
    config: QuestionConfig,
) -> QuestionCandidate | None:
    """Highest-value unasked question, or ``None`` when nothing is worth asking."""
    candidates: list[QuestionCandidate] = []

    for question_id in question_ids:
        question = QUESTION_BY_ID.get(question_id)
        if question is None:
            continue
        repetition = config.repetition_penalty if question_id in asked else 0.0
        separation = _separation(question_id, live_causes)
        safety = _safety_value(question, safety_level)
        disambiguation = _disambiguation(question, competing_families)
        difficulty = _DIFFICULTY.get(question_id, 0.0)

        value = (
            config.separation_weight * separation
            + config.safety_weight * safety
            + config.profile_disambiguation_weight * disambiguation
            - repetition
            - config.difficulty_penalty * difficulty
        )
        candidates.append(QuestionCandidate(
            question, round(value, 4), separation, safety, disambiguation,
            difficulty))

    if not candidates:
        return None
    # Deterministic ordering: value desc, then question_id for stable ties.
    candidates.sort(key=lambda c: (-c.value, c.question_id))
    best = candidates[0]
    # A question with no separation, no safety value and no disambiguation
    # teaches nothing — better to stop than to fill the conversation.
    if best.value <= 0:
        return None
    return best


@dataclass
class StopDecision:
    should_stop: bool
    reason: str


def should_stop_asking(
    asked: list[str],
    live_causes: list[ScoredCause],
    dominance_gap: int,
    safety_level: str,
    next_question: QuestionCandidate | None,
    config: QuestionConfig,
    user_requested: bool = False,
) -> StopDecision:
    """Whether the engine has learned enough to give an answer."""
    if user_requested:
        return StopDecision(True, "المستخدم طلب النتيجة دلوقتي")
    if next_question is None:
        return StopDecision(True, "مفيش أسئلة تانية هتفرق في التشخيص")
    if len(asked) >= config.max_questions:
        return StopDecision(True, f"وصلنا الحد الأقصى ({config.max_questions}) للأسئلة")
    if len(live_causes) <= 1:
        return StopDecision(True, "بقي احتمال واحد بس في الترشيح")
    if dominance_gap >= config.dominance_gap and len(asked) >= 1:
        return StopDecision(True, "في احتمال متقدم بفارق واضح عن اللي بعده")
    if (len(live_causes) <= config.min_contenders and len(asked) >= 2):
        return StopDecision(True, "الاحتمالات ضاقت لاتنين")
    return StopDecision(False, "")
