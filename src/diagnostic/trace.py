"""Developer-facing diagnostic trace.

Records how a turn reached its decision: what matched, what was retrieved, what
red flags fired, how causes scored and why a question was chosen. This is the
first thing to read when the engine does something surprising.

Never rendered to a user, and never persisted unless the caller explicitly asks
for it — traces contain the driver's own words.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class TurnTrace:
    turn: int = 0
    original_text: str = ""
    normalized_text: str = ""
    language_mix: str = ""
    intent: str = ""

    matched_aliases: list[dict[str, Any]] = field(default_factory=list)
    red_flags: list[str] = field(default_factory=list)
    safety: dict[str, Any] = field(default_factory=dict)

    retrieval: dict[str, Any] = field(default_factory=dict)
    selected_symptom_id: str = ""
    selected_profile_id: str = ""

    cause_scores: list[dict[str, Any]] = field(default_factory=list)
    evidence_applied: list[dict[str, Any]] = field(default_factory=list)

    question_candidates: list[dict[str, Any]] = field(default_factory=list)
    question_chosen: str = ""
    stop_reason: str = ""

    decision_type: str = ""
    knowledge_status: str = ""
    timings_ms: dict[str, float] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "turn": self.turn,
            "original_text": self.original_text,
            "normalized_text": self.normalized_text,
            "language_mix": self.language_mix,
            "intent": self.intent,
            "matched_aliases": self.matched_aliases,
            "red_flags": self.red_flags,
            "safety": self.safety,
            "retrieval": self.retrieval,
            "selected_symptom_id": self.selected_symptom_id,
            "selected_profile_id": self.selected_profile_id,
            "cause_scores": self.cause_scores,
            "evidence_applied": self.evidence_applied,
            "question_candidates": self.question_candidates,
            "question_chosen": self.question_chosen,
            "stop_reason": self.stop_reason,
            "decision_type": self.decision_type,
            "knowledge_status": self.knowledge_status,
            "timings_ms": {k: round(v, 2) for k, v in self.timings_ms.items()},
        }

    def render(self) -> str:
        """Compact human-readable form for the CLI's ``--trace`` mode."""
        lines = [
            f"── trace · turn {self.turn} ─────────────────────────────",
            f"input      : {self.original_text}",
            f"normalized : {self.normalized_text}  [{self.language_mix}]",
            f"intent     : {self.intent}",
        ]
        if self.matched_aliases:
            spans = ", ".join(
                f"{a['concept']}({a['match_confidence']})"
                for a in self.matched_aliases)
            lines.append(f"symptoms   : {spans}")
        lines.append(f"red flags  : {self.red_flags or '—'}")
        if self.safety:
            lines.append(
                f"safety     : {self.safety.get('effective_safety')} "
                f"stop={self.safety.get('stop_driving')} "
                f"source={self.safety.get('source')}")
        if self.retrieval:
            lines.append(
                f"retrieval  : {self.retrieval.get('match_quality')} "
                f"top={self.retrieval.get('top_score')} "
                f"margin={self.retrieval.get('margin')}")
            for candidate in self.retrieval.get("candidates", [])[:3]:
                lines.append(
                    f"   {candidate['symptom_id']} {candidate['profile_id']:<26}"
                    f" {candidate['score']:.3f} {candidate['signals']}")
        if self.selected_profile_id:
            lines.append(
                f"profile    : {self.selected_profile_id} "
                f"({self.selected_symptom_id})")
        if self.cause_scores:
            lines.append("causes     :")
            for cause in self.cause_scores[:5]:
                lines.append(
                    f"   {cause['rank']}. {cause['cause_id']:<32}"
                    f" {cause['score']:>3}  {cause['confidence_band']}")
        if self.evidence_applied:
            lines.append("evidence   :")
            for item in self.evidence_applied:
                lines.append(f"   {item['feature']} = {item['value']}")
        if self.question_candidates:
            lines.append("questions  :")
            for candidate in self.question_candidates[:3]:
                lines.append(
                    f"   {candidate['question_id']:<32} value="
                    f"{candidate['value']:.2f} sep={candidate['separation']:.2f}"
                    f" safety={candidate['safety_value']:.1f}")
        if self.question_chosen:
            lines.append(f"asking     : {self.question_chosen}")
        if self.stop_reason:
            lines.append(f"stopped    : {self.stop_reason}")
        lines.append(
            f"decision   : {self.decision_type}  "
            f"knowledge={self.knowledge_status}")
        if self.timings_ms:
            timings = "  ".join(f"{k}={v:.1f}ms"
                                for k, v in self.timings_ms.items())
            lines.append(f"timing     : {timings}")
        lines.append("─" * 58)
        return "\n".join(lines)
