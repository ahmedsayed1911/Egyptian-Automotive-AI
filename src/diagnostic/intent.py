"""Intent gating: is this a fault at all?

Not every sentence is a fault report. Forcing "إمتى أغير زيت الفتيس؟" into a
transmission-failure profile would be a fabricated diagnosis, and "التكييف في
البيت بايظ" is not a car at all.

This runs before retrieval so those cases exit the pipeline cleanly instead of
being answered with the nearest vector.
"""

from __future__ import annotations

import re

from src.data_quality.ontology import _synonym_pattern  # noqa: PLC2701

from .normalizer import normalize_user_input

# --------------------------------------------------------------------------
# Cue sets
# --------------------------------------------------------------------------
#: Asking about servicing intervals or procedures, not reporting a fault.
MAINTENANCE_CUES: tuple[str, ...] = (
    "امتى اغير", "امتي اغير", "عاوز اغير", "عايز اغير", "اغير زيت",
    "امتي المفروض", "كل كام كيلو", "كل كام شهر", "كل قد ايه", "ميعاد التغيير",
    "موعد الصيانة", "الصيانة الدورية", "افضل نوع", "احسن نوع", "انهي نوع",
    "اي نوع زيت", "نوع الزيت", "سعر", "بكام", "تكلفة", "بيتغير كل",
    "how often", "when should i change", "service interval", "which oil",
    "best oil", "how much does",
)

#: Explicitly not a vehicle.
OUT_OF_SCOPE_CUES: tuple[str, ...] = (
    "في البيت", "بتاع البيت", "الشقة", "التلاجة", "الغسالة", "الموبايل",
    "اللابتوب", "التكييف في البيت", "السخان", "الكمبيوتر بتاعي",
    "at home", "my fridge", "washing machine", "my laptop", "my phone",
)

GREETING_CUES: tuple[str, ...] = (
    "السلام عليكم", "صباح الخير", "مساء الخير", "ازيك", "ازيكم", "اهلا",
    "hello", "hi", "good morning", "thanks", "شكرا", "متشكر",
)

#: Anything naming a vehicle system keeps the utterance in scope even when a
#: maintenance cue is also present.
VEHICLE_CONTEXT_CUES: tuple[str, ...] = (
    "العربية", "العربيه", "الموتور", "المكينة", "المحرك", "الفتيس", "الفرامل",
    "البطارية", "الدينامو", "المارش", "الرادياتير", "الشكمان", "الكاوتش",
    "الدركسيون", "التابلوه", "car", "engine", "gearbox", "brakes", "battery",
)


def _compile(cues: tuple[str, ...]) -> list[re.Pattern[str]]:
    return [re.compile(_synonym_pattern(c)) for c in cues]


_MAINTENANCE = _compile(MAINTENANCE_CUES)
_OUT_OF_SCOPE = _compile(OUT_OF_SCOPE_CUES)
_GREETING = _compile(GREETING_CUES)
_VEHICLE = _compile(VEHICLE_CONTEXT_CUES)


def classify_intent(text: object) -> tuple[str, str]:
    """Return ``(intent, evidence)``.

    ``FAULT_DIAGNOSIS`` is the default: the engine's own retrieval confidence
    decides whether it can actually help, so this gate only removes cases that
    are clearly something else.
    """
    normalized = normalize_user_input(text)
    key = normalized.comparison_text
    if not key:
        return "UNCLEAR", "empty input"

    for pattern, cue in zip(_OUT_OF_SCOPE, OUT_OF_SCOPE_CUES):
        if pattern.search(key):
            return "OUT_OF_SCOPE", cue

    maintenance_hit = next(
        (cue for pattern, cue in zip(_MAINTENANCE, MAINTENANCE_CUES)
         if pattern.search(key)), "")
    if maintenance_hit:
        return "MAINTENANCE_QUERY", maintenance_hit

    # A bare greeting only counts when there is nothing else in the sentence.
    greeting_hit = next(
        (cue for pattern, cue in zip(_GREETING, GREETING_CUES)
         if pattern.search(key)), "")
    if greeting_hit and len(normalized.tokens) <= 4:
        has_vehicle = any(p.search(key) for p in _VEHICLE)
        if not has_vehicle:
            return "GREETING", greeting_hit

    return "FAULT_DIAGNOSIS", ""


def mentions_vehicle(text: object) -> bool:
    key = normalize_user_input(text).comparison_text
    return any(p.search(key) for p in _VEHICLE)
