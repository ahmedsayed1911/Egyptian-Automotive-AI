"""Provisional safety triage for each record.

Phase-1 scope: label the record so a later pipeline can route it. No
user-facing advice is generated here.

``safety_level``
    ``critical``  - a failure mode that can hurt someone now (braking loss,
                    fire / fuel leak / burning smell, severe overheating,
                    steering or wheel failure).
    ``attention`` - degradation that should not be ignored (stalling in
                    traffic, smoke, warning lamps, slipping transmission).
    ``normal``    - comfort / convenience faults.
    ``unknown``   - nothing recognisable; explicitly *not* "safe".
"""

from __future__ import annotations

import re

import pandas as pd

from .config import (
    COL_DIAGNOSIS,
    COL_PROBLEM,
    COL_SOLUTION,
    SAFETY_ATTENTION,
    SAFETY_CRITICAL,
    SAFETY_NORMAL,
    SAFETY_UNKNOWN,
)
from .normalize import normalize_text
from .ontology import (
    FAMILY_BY_KEY,
    SAFETY_ATTENTION_CUES,
    SAFETY_CRITICAL_CUES,
    SAFETY_OF,
    UNKNOWN_FAMILY,
    _synonym_pattern,
    extract_components,
)

_LEVEL_RANK = {
    SAFETY_UNKNOWN: 0,
    SAFETY_NORMAL: 1,
    SAFETY_ATTENTION: 2,
    SAFETY_CRITICAL: 3,
}
_RANK_LEVEL = {v: k for k, v in _LEVEL_RANK.items()}

_CRITICAL_PATTERNS = [(c, re.compile(_synonym_pattern(c))) for c in SAFETY_CRITICAL_CUES]
_ATTENTION_PATTERNS = [
    (c, re.compile(_synonym_pattern(c))) for c in SAFETY_ATTENTION_CUES
]

#: Safety-critical categories the product will eventually need to route on.
SAFETY_CATEGORIES: dict[str, tuple[str, ...]] = {
    "brakes": ("فرامل", "تيل", "طنابير", "الباكم", "ماستر الفرامل", "brake"),
    "loss_of_braking": ("الفرامل هربت", "مابتوقفش", "مش ماسكه", "بتنزل للاخر",
                        "بتبلع لتحت", "مفيش ضغط", "بتغرق معايا"),
    "fuel_leak": ("تسريب بنزين", "ريحة بنزين", "بنزين بيهرب", "fuel leak"),
    "engine_fire": ("حريق", "بتولع", "ولعت", "نار", "fire"),
    "burning_smell": ("ريحة شياط", "شياط", "ريحه غريبه", "ريحة حريق",
                      "burning smell"),
    "smoke": ("دخان", "دخنه", "بتدخن", "تدخن", "هباب", "smoke"),
    "severe_overheating": ("المنطقه الحمرا", "بتسخن نار", "غليت",
                           "الحراره وصلت لاخر العداد", "لمبة السخونيه",
                           "الحراره بتولع"),
    "overheating": ("بتسخن", "سخونيه", "الحراره عاليه", "overheat"),
    # Failure phrases only. Bare part names ("دريكسيون", "العجل") appear in
    # ordinary descriptions of driving and would flood the critical bucket.
    "steering_failure": ("الدريكسيون تقل", "فقدت السيطره", "الطاره تقلت",
                         "الدريكسيون اتقفل", "steering failure"),
    "wheel_tire_failure": ("الكاوتش فرقع", "انفجر الكاوتش", "العجله اتفكت",
                           "الجنط اتكسر", "blowout", "flat tire"),
    "electrical_burning": ("قفله", "شورت", "سلك محروق", "ريحة كهربا محروقه",
                           "short circuit"),
    "stall_while_driving": ("بتبطل وانا سايق", "بتفصل وانا سايق",
                            "بتموت فجاه", "بتقف فجاه", "قطعت وانا ماشي"),
}

_CATEGORY_PATTERNS = {
    name: [re.compile(_synonym_pattern(c)) for c in cues]
    for name, cues in SAFETY_CATEGORIES.items()
}

#: Categories that force ``critical`` regardless of other signals.
CRITICAL_CATEGORIES = frozenset(
    {
        "loss_of_braking",
        "fuel_leak",
        "engine_fire",
        "burning_smell",
        "severe_overheating",
        "steering_failure",
        "electrical_burning",
    }
)


def safety_categories(text: object) -> list[str]:
    """Which safety-critical categories the text touches (may be empty)."""
    key = normalize_text(text, fold_teh_marbuta=True, fold_hamza_seats=True)
    if not key:
        return []
    return sorted(
        name
        for name, patterns in _CATEGORY_PATTERNS.items()
        if any(p.search(key) for p in patterns)
    )


def classify_safety(
    problem: object,
    diagnosis: object = "",
    solution: object = "",
    symptom_family: str = UNKNOWN_FAMILY,
) -> tuple[str, list[str], str]:
    """Return ``(safety_level, categories, reason)``.

    The level is the maximum over every signal: cue phrases, safety-critical
    categories, the diagnosed component's intrinsic safety weight, and the
    symptom family's baseline.
    """
    blob = " ".join(str(t) for t in (problem, diagnosis, solution) if t)
    key = normalize_text(blob, fold_teh_marbuta=True, fold_hamza_seats=True)
    if not key:
        return SAFETY_UNKNOWN, [], "empty record"

    rank = _LEVEL_RANK[SAFETY_UNKNOWN]
    reasons: list[str] = []

    cats = safety_categories(blob)
    if cats:
        reasons.append(f"categories={cats}")
    if set(cats) & CRITICAL_CATEGORIES:
        rank = max(rank, _LEVEL_RANK[SAFETY_CRITICAL])
    elif cats:
        rank = max(rank, _LEVEL_RANK[SAFETY_ATTENTION])

    for cue, pattern in _CRITICAL_PATTERNS:
        if pattern.search(key):
            rank = max(rank, _LEVEL_RANK[SAFETY_CRITICAL])
            reasons.append(f"critical cue '{cue}'")
            break
    if rank < _LEVEL_RANK[SAFETY_CRITICAL]:
        for cue, pattern in _ATTENTION_PATTERNS:
            if pattern.search(key):
                rank = max(rank, _LEVEL_RANK[SAFETY_ATTENTION])
                reasons.append(f"attention cue '{cue}'")
                break

    comps = extract_components(blob)
    for comp in comps:
        rank = max(rank, _LEVEL_RANK.get(SAFETY_OF.get(comp, SAFETY_UNKNOWN), 0))
    if comps:
        reasons.append(f"components={sorted(comps)}")

    fam = FAMILY_BY_KEY.get(symptom_family)
    if fam is not None:
        rank = max(rank, _LEVEL_RANK[fam.base_safety])
        reasons.append(f"family={symptom_family}")

    level = _RANK_LEVEL[rank]
    return level, cats, "; ".join(reasons) or "no safety signal"


def evaluate_safety(frame: pd.DataFrame, symptom_family: pd.Series) -> pd.DataFrame:
    levels, cats, reasons = [], [], []
    cache: dict[tuple, tuple[str, list[str], str]] = {}
    for p, d, s, f in zip(
        frame[COL_PROBLEM], frame[COL_DIAGNOSIS], frame[COL_SOLUTION], symptom_family
    ):
        key = (p, d, s, f)
        if key not in cache:
            cache[key] = classify_safety(p, d, s, f)
        lvl, c, r = cache[key]
        levels.append(lvl)
        cats.append(", ".join(c))
        reasons.append(r)
    out = pd.DataFrame(index=frame.index)
    out["safety_level"] = levels
    out["safety_categories"] = cats
    out["safety_reason"] = reasons
    return out
