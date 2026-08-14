"""Transparent, ordinal cause ranking.

A cause starts at the base score its KB likelihood earns it, then every piece
of evidence nudges it. Each nudge is recorded, so a ranked cause can always
explain itself:

    CAUSE_IGNITION_COIL  score 6
      • سبب شائع لهذا العرض
      • النتشة بتزيد مع الحمل
      • لمبة التشيك منورة

Deliberately **not** probabilistic. The numbers order the differential; they do
not estimate how often this fault occurs in the world, and nothing in this
project has the data to make that claim.
"""

from __future__ import annotations

from dataclasses import dataclass

from src.knowledge.cause_ontology import CAUSE_BY_ID

from .config import ScoringConfig
from .question_effects import EFFECTS_BY_QUESTION, AnswerOption
from .schemas import Evidence, ScoredCause

#: Arabic reasons attached to a cause, so the trace and the mechanic workbook
#: speak the product's language.
_REASON_BASE = {
    "common": "سبب شائع للعرض ده",
    "possible": "سبب وارد للعرض ده",
    "less_common": "سبب أقل شيوعاً بس وارد",
}


@dataclass
class ScoringInput:
    """Everything the scorer needs, with no engine state leaking in."""

    causes: list[dict]           # raw possible_causes from the KB entry
    evidence: list[Evidence]
    answers: dict[str, str]      # question_id -> parsed answer value


def _base_score(likelihood: str, config: ScoringConfig) -> int:
    return {
        "common": config.base_common,
        "possible": config.base_possible,
        "less_common": config.base_less_common,
    }.get(likelihood, config.base_possible)


def _adjustments(option: AnswerOption, config: ScoringConfig
                 ) -> list[tuple[str, int, str]]:
    """(cause_id, delta, strength) triples for one answered option."""
    out: list[tuple[str, int, str]] = []
    for cause_id in option.strongly_support:
        out.append((cause_id, config.strongly_support, "strongly_support"))
    for cause_id in option.support:
        out.append((cause_id, config.support, "support"))
    for cause_id in option.weaken:
        out.append((cause_id, config.weaken, "weaken"))
    for cause_id in option.strongly_weaken:
        out.append((cause_id, config.strongly_weaken, "strongly_weaken"))
    for cause_id in option.exclude:
        out.append((cause_id, config.exclude, "exclude"))
    return out


def _band(score: int, top: int, config: ScoringConfig) -> str:
    if score <= config.ruled_out_at:
        return "ruled_out"
    gap = top - score
    if gap <= config.band_most_likely_gap:
        return "most_likely"
    if gap <= config.band_more_likely_gap:
        return "more_likely"
    if gap <= config.band_possible_gap:
        return "possible"
    return "less_likely"


def score_causes(data: ScoringInput, config: ScoringConfig) -> list[ScoredCause]:
    """Rank a profile's causes against the evidence gathered so far."""
    scored: dict[str, ScoredCause] = {}

    for raw in data.causes:
        cause_id = str(raw.get("cause_id", ""))
        if not cause_id:
            continue
        likelihood = str(raw.get("likelihood", "possible"))
        base = _base_score(likelihood, config)
        cause = CAUSE_BY_ID.get(cause_id)
        scored[cause_id] = ScoredCause(
            cause_id=cause_id,
            score=base,
            base_score=base,
            likelihood=likelihood,
            reasons=[_REASON_BASE.get(likelihood, "سبب وارد")],
            name_ar=cause.canonical_name_ar if cause else cause_id,
            service_type=cause.service_type if cause else "",
        )

    # Apply every answered question's declared effects, in answer order so the
    # trace reads chronologically.
    for question_id, value in data.answers.items():
        effects = EFFECTS_BY_QUESTION.get(question_id)
        if effects is None:
            continue
        option = next((o for o in effects.options if o.value == value), None)
        if option is None:
            continue
        label = _answer_reason(question_id, option)
        for cause_id, delta, strength in _adjustments(option, config):
            target = scored.get(cause_id)
            if target is None:
                # The effect names a cause outside this profile's differential.
                # That is normal — effects are shared across profiles.
                continue
            target.score += delta
            target.reasons.append(f"{label} ({_STRENGTH_AR[strength]})")

    ranked = sorted(scored.values(),
                    key=lambda c: (-c.score, c.cause_id))
    top = ranked[0].score if ranked else 0
    for position, cause in enumerate(ranked, start=1):
        cause.rank = position
        cause.confidence_band = _band(cause.score, top, config)
    return ranked


_STRENGTH_AR = {
    "strongly_support": "يرجّح بقوة",
    "support": "يرجّح",
    "weaken": "يقلل الاحتمال",
    "strongly_weaken": "يقلل الاحتمال بقوة",
    "exclude": "يستبعد",
}


def _answer_reason(question_id: str, option: AnswerOption) -> str:
    from src.knowledge.question_bank import QUESTION_BY_ID

    question = QUESTION_BY_ID.get(question_id)
    if question is None:
        return option.label_ar or option.value
    return f"«{question.question_ar}» → {option.label_ar or option.value}"


def contenders(ranked: list[ScoredCause], config: ScoringConfig
               ) -> list[ScoredCause]:
    """Causes still genuinely in the running."""
    return [c for c in ranked if c.confidence_band != "ruled_out"]


def ruled_out(ranked: list[ScoredCause]) -> list[str]:
    return [c.cause_id for c in ranked if c.confidence_band == "ruled_out"]


def dominance(ranked: list[ScoredCause]) -> int:
    """Score gap between the leader and the runner-up."""
    live = [c for c in ranked if c.confidence_band != "ruled_out"]
    if len(live) < 2:
        return 99
    return live[0].score - live[1].score
