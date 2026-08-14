"""Multi-symptom extraction.

A driver rarely reports one thing:

    العربية بتنتش وفي ريحة بنزين ولمبة الموتور منورة

That is three independent findings — a misfire, a fuel smell and a warning
lamp — and the fuel smell is the one that matters. Collapsing the sentence into
its single nearest symptom would lose it, which is why extraction runs over the
whole utterance and returns every concept it finds.

``match_confidence`` on each finding describes **how confidently the wording was
matched**, not how likely the fault is. The two are different quantities and
this module only produces the first.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from src.data_quality.ontology import _synonym_pattern  # noqa: PLC2701
from src.knowledge.symptom_ontology import (
    CONCEPT_BY_KEY,
    PART_ALIASES,
    SYMPTOM_CONCEPTS,
)

from .normalizer import normalize_user_input
from .schemas import DetectedSymptom

# --------------------------------------------------------------------------
# Alias index
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class _AliasEntry:
    concept: str
    phrase: str
    pattern: re.Pattern[str]
    length: int
    kind: str


def _build_index() -> list[_AliasEntry]:
    entries: list[_AliasEntry] = []
    for concept in SYMPTOM_CONCEPTS:
        for phrase in concept.phrases:
            entries.append(_AliasEntry(
                concept.key, phrase, re.compile(_synonym_pattern(phrase)),
                len(phrase), "concept"))
    for component, aliases in PART_ALIASES.items():
        for phrase in aliases:
            entries.append(_AliasEntry(
                f"part:{component}", phrase, re.compile(_synonym_pattern(phrase)),
                len(phrase), "part"))
    # Longest phrases first so "موتور الإزاز" beats "موتور".
    entries.sort(key=lambda e: -e.length)
    return entries


_INDEX = _build_index()

#: A longer, more specific phrase is stronger evidence that we understood the
#: driver. These are matching confidences, not fault likelihoods.
_LONG_PHRASE_CHARS = 12
_MEDIUM_PHRASE_CHARS = 6


def _confidence(entry: _AliasEntry, exact_span: str) -> float:
    if entry.length >= _LONG_PHRASE_CHARS:
        base = 0.95
    elif entry.length >= _MEDIUM_PHRASE_CHARS:
        base = 0.88
    else:
        base = 0.82
    # A part name on its own is weaker evidence of a *symptom* than a symptom
    # phrase: "البطارية" could be a question about the battery, not a fault.
    if entry.kind == "part":
        base -= 0.15
    if exact_span.strip() == entry.phrase.strip():
        base = min(1.0, base + 0.05)
    return round(base, 3)


def extract_symptoms(text: object) -> list[DetectedSymptom]:
    """Every concept and component named in the utterance, most confident first.

    Overlapping spans are resolved longest-first so a specific phrase consumes
    its own words and a shorter alias cannot re-report them.
    """
    normalized = normalize_user_input(text)
    key = normalized.comparison_text
    if not key:
        return []

    taken: list[tuple[int, int]] = []
    found: dict[str, DetectedSymptom] = {}

    for entry in _INDEX:
        for match in entry.pattern.finditer(key):
            span = (match.start(), match.end())
            if any(span[0] < t_end and span[1] > t_start
                   for t_start, t_end in taken):
                continue
            taken.append(span)
            confidence = _confidence(entry, match.group(0))
            existing = found.get(entry.concept)
            if existing is None or confidence > existing.match_confidence:
                found[entry.concept] = DetectedSymptom(
                    concept=entry.concept,
                    match_confidence=confidence,
                    evidence_span=match.group(0).strip(),
                    source="alias" if entry.kind == "concept" else "component",
                )

    return sorted(found.values(),
                  key=lambda s: (-s.match_confidence, s.concept))


def concept_labels(symptoms: list[DetectedSymptom]) -> list[str]:
    """Human-readable Arabic labels, for traces and clarification prompts."""
    labels: list[str] = []
    for symptom in symptoms:
        concept = CONCEPT_BY_KEY.get(symptom.concept)
        labels.append(concept.label_ar if concept else symptom.concept)
    return labels


def matched_alias_phrases(text: object) -> list[str]:
    return [s.evidence_span for s in extract_symptoms(text)]


def is_vague(text: object, min_content_tokens: int = 2) -> bool:
    """True when the utterance carries too little to retrieve on.

    "العربية فيها صوت" names a vehicle and a noise but no location, system or
    behaviour — the engine should ask where the noise comes from rather than
    guess a family.
    """
    normalized = normalize_user_input(text)
    if len(normalized.tokens) < min_content_tokens:
        return True
    symptoms = extract_symptoms(text)
    if not symptoms:
        return True
    # Only weak, generic component mentions were found.
    # A named symptom concept is enough to retrieve on. Only a bare component
    # mention ("الفتيس") leaves the engine without a behaviour to work from.
    strong = [s for s in symptoms if s.source == "alias"]
    return not strong
