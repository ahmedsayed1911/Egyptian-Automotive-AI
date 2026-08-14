"""Safety evaluation — runs before any diagnostic reasoning.

Reuses the Phase 2.5 red-flag layer verbatim; this module only sequences it and
combines it with the retrieved entry:

    effective_safety = max(primary_symptom_safety, red_flag_severity)

Nothing here re-derives a safety verdict. If a red flag says stop, the engine
stops, regardless of what the symptom classifier believed the conversation was
about.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from src.knowledge.red_flags import RED_FLAG_BY_ID, assess
from src.knowledge.safety_rules import SAFETY_RULE_BY_CODE
from src.knowledge.schemas import SAFETY_ORDER

from .knowledge_policy import KnowledgeEntry


@dataclass
class SafetyVerdict:
    effective_safety: str
    stop_driving: bool
    red_flags: list[str] = field(default_factory=list)
    safety_codes: list[str] = field(default_factory=list)
    immediate_action_codes: list[str] = field(default_factory=list)
    messages_ar: list[str] = field(default_factory=list)
    overridden: bool = False
    source: str = "symptom"

    @property
    def is_urgent_or_worse(self) -> bool:
        return SAFETY_ORDER.get(self.effective_safety, 0) >= SAFETY_ORDER["urgent"]

    @property
    def demands_immediate_response(self) -> bool:
        """Whether safety must pre-empt the diagnostic conversation."""
        return self.stop_driving or self.effective_safety == "critical"

    def to_dict(self) -> dict:
        return {
            "effective_safety": self.effective_safety,
            "stop_driving": self.stop_driving,
            "red_flags": list(self.red_flags),
            "safety_codes": list(self.safety_codes),
            "immediate_action_codes": list(self.immediate_action_codes),
            "overridden": self.overridden,
            "source": self.source,
        }


def evaluate(text: str, entry: KnowledgeEntry | None,
             prior_safety: str = "normal",
             prior_stop: bool = False) -> SafetyVerdict:
    """Combine the matched entry's safety with red flags found in the text.

    ``prior_safety`` carries the worst level seen earlier in the session, so a
    red flag raised on turn 1 is not forgotten on turn 3.
    """
    primary_level = entry.safety_level if entry else "normal"
    primary_stop = entry.stop_driving if entry else False

    # The session's worst-so-far is a floor, never a ceiling.
    if SAFETY_ORDER.get(prior_safety, 0) > SAFETY_ORDER.get(primary_level, 0):
        primary_level = prior_safety
    primary_stop = primary_stop or prior_stop

    assessment = assess(text, primary_level, primary_stop)

    codes: list[str] = []
    if entry:
        codes.extend(str(c) for c in entry.raw.get("safety_codes", []))
    for code in assessment.safety_codes:
        if code not in codes:
            codes.append(code)

    messages = [SAFETY_RULE_BY_CODE[c].message_ar
                for c in codes if c in SAFETY_RULE_BY_CODE]

    return SafetyVerdict(
        effective_safety=assessment.effective_safety_level,
        stop_driving=assessment.effective_stop_driving,
        red_flags=list(assessment.red_flags),
        safety_codes=codes,
        immediate_action_codes=list(assessment.immediate_action_codes),
        messages_ar=messages,
        overridden=assessment.overridden,
        source="red_flag" if assessment.overridden else "symptom",
    )


def red_flag_labels(red_flags: list[str]) -> list[str]:
    return [RED_FLAG_BY_ID[f].label_ar for f in red_flags if f in RED_FLAG_BY_ID]


def primary_safety_message(verdict: SafetyVerdict) -> str:
    """The single most severe message to lead with.

    Multiple codes can fire at once; the driver needs one clear instruction,
    not a list.
    """
    if not verdict.safety_codes:
        return ""
    ranked = sorted(
        (c for c in verdict.safety_codes if c in SAFETY_RULE_BY_CODE),
        key=lambda c: (-SAFETY_ORDER[SAFETY_RULE_BY_CODE[c].level], c),
    )
    return SAFETY_RULE_BY_CODE[ranked[0]].message_ar if ranked else ""
