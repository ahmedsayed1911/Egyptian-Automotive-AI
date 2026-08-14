"""Deterministic mapping from a free-text symptom to a clinical profile.

Scoring is intentionally boring and inspectable:

1. A profile is eliminated if any of its ``anti_cues`` match.
2. Otherwise it scores the number of distinct ``cues`` that match.
3. Ties break on ``priority`` (higher wins), then on ``profile_id`` so the
   result never depends on dict ordering or dataset order.

No fuzzy matching and no embeddings — a symptom that matches nothing returns
``None`` and is surfaced by the validator rather than silently bucketed. The
alternative (a family-level fallback) would hide gaps in the cue lexicon, which
is exactly the failure mode Phase 1 was built to catch.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from src.data_quality.normalize import normalize_text
from src.data_quality.ontology import _synonym_pattern  # noqa: PLC2701

from .profiles import PROFILES, Profile


def _norm(text: object) -> str:
    return normalize_text(str(text or ""), fold_teh_marbuta=True,
                          fold_hamza_seats=True)


def _compile(phrases: tuple[str, ...]) -> list[tuple[str, re.Pattern[str]]]:
    return [(p, re.compile(_synonym_pattern(p))) for p in phrases]


_CUES: dict[str, list[tuple[str, re.Pattern[str]]]] = {
    p.profile_id: _compile(p.cues) for p in PROFILES
}
_ANTI_CUES: dict[str, list[tuple[str, re.Pattern[str]]]] = {
    p.profile_id: _compile(p.anti_cues) for p in PROFILES
}


@dataclass(frozen=True)
class Match:
    profile: Profile
    score: int
    matched_cues: tuple[str, ...]
    runner_up: str = ""
    runner_up_score: int = 0

    @property
    def ambiguous(self) -> bool:
        """True when a competing profile matched just as many cues.

        Ambiguous matches still resolve deterministically, but they are worth
        a mechanic's attention because the tie was broken by priority rather
        than by evidence.
        """
        return bool(self.runner_up) and self.runner_up_score >= self.score


def classify(text: object) -> Match | None:
    key = _norm(text)
    if not key:
        return None

    scored: list[tuple[int, int, str, tuple[str, ...]]] = []
    for profile in PROFILES:
        if any(pat.search(key) for _, pat in _ANTI_CUES[profile.profile_id]):
            continue
        hits = tuple(
            cue for cue, pat in _CUES[profile.profile_id] if pat.search(key)
        )
        if hits:
            # Negative profile_id ordering is not meaningful, so sort on the
            # positive key and reverse only the numeric components.
            scored.append((len(hits), profile.priority, profile.profile_id, hits))

    if not scored:
        return None

    scored.sort(key=lambda s: (-s[0], -s[1], s[2]))
    best = scored[0]
    runner_up, runner_up_score = ("", 0)
    if len(scored) > 1:
        runner_up, runner_up_score = scored[1][2], scored[1][0]

    profile = next(p for p in PROFILES if p.profile_id == best[2])
    return Match(profile, best[0], best[3], runner_up, runner_up_score)


def classify_all(texts) -> dict[str, Match | None]:
    """Classify an iterable of symptom strings, preserving input values as keys."""
    return {str(t): classify(t) for t in texts}


def unmatched(texts) -> list[str]:
    return [str(t) for t in texts if classify(t) is None]
