"""Score fusion across the retrieval signals.

Weighted sum of five signals, all on a 0..1 scale before weighting:

``alias``    the driver used a phrase the KB knows verbatim
``lexical``  BM25 token overlap
``semantic`` dense similarity
``family``   the symptom concepts detected point at this document's family
``context``  the conversation is already inside this family or profile

The weights live in ``config.RetrievalWeights`` and are passed in, never
imported at the point of use, so an evaluation run can sweep them without
touching this module.
"""

from __future__ import annotations

from dataclasses import dataclass

from src.knowledge.families import FAMILY_BY_KEY, plausible_subsystems
from src.knowledge.symptom_ontology import CONCEPT_BY_KEY

from .config import RetrievalWeights
from .documents import RetrievalDocument
from .schemas import DetectedSymptom, RetrievalSignals

#: Which family a detected symptom concept points at. Concepts are curated in
#: Phase 2, so this is a lookup, not a guess.
CONCEPT_FAMILY_HINTS: dict[str, tuple[str, ...]] = {
    "misfire": ("engine_performance", "ignition"),
    "weak_acceleration": ("engine_performance", "fuel_system"),
    "rough_idle": ("engine_performance", "engine_noise"),
    "engine_knock": ("engine_noise", "engine_performance"),
    "stall_at_idle": ("engine_stalling",),
    "stall_while_driving": ("engine_stalling",),
    "engine_revs_no_drive": ("engine_performance", "transmission"),
    "hard_start_cranks": ("starting",),
    "no_crank_click": ("starting", "battery_charging"),
    "no_crank_silent": ("starting", "battery_charging"),
    "slow_crank": ("starting", "battery_charging"),
    "battery_drains": ("battery_charging",),
    "charge_warning_lamp": ("battery_charging", "dashboard_instrumentation"),
    "jump_start_needed": ("battery_charging", "starting"),
    "overheating": ("overheating", "cooling"),
    "temp_gauge_red": ("overheating", "cooling"),
    "boiling_over": ("cooling", "overheating"),
    "coolant_loss": ("cooling", "fluid_leaks"),
    "fan_not_working": ("cooling", "overheating"),
    "black_smoke": ("smell_smoke", "exhaust"),
    "blue_smoke": ("smell_smoke", "exhaust"),
    "white_smoke": ("smell_smoke", "cooling"),
    "smoke_from_bonnet": ("smell_smoke", "overheating"),
    "burning_smell": ("smell_smoke",),
    "fuel_smell": ("smell_smoke", "fuel_system"),
    "lights_flicker": ("lighting", "electrical"),
    "dash_lights_unstable": ("dashboard_instrumentation", "electrical"),
    "check_engine_lamp": ("engine_performance", "dashboard_instrumentation"),
    "window_dead": ("windows_accessories",),
    "window_slow_or_stuck": ("windows_accessories",),
    "brake_squeal": ("brakes",),
    "brake_grinding": ("brakes",),
    "brake_pedal_soft": ("brakes",),
    "brake_pedal_hard": ("brakes",),
    "brake_judder": ("brakes", "suspension"),
    "brake_clunk": ("brakes", "suspension"),
    "brake_pull": ("brakes", "steering"),
    "hard_shift": ("transmission",),
    "gear_grinding": ("transmission", "clutch"),
    "clutch_slipping": ("transmission", "clutch"),
    "auto_delayed_shift": ("transmission",),
    "auto_harsh_shift": ("transmission",),
    "transmission_overheat": ("transmission", "overheating"),
    "heavy_steering": ("steering", "battery_charging"),
    "steering_wander": ("steering", "suspension"),
    "wheel_vibration": ("tires_wheels", "brakes"),
    "bearing_noise": ("tires_wheels", "brakes"),
}


@dataclass
class FusionInput:
    alias: dict[int, float]
    lexical: dict[int, float]
    semantic: dict[int, float]
    documents: list[RetrievalDocument]
    detected_symptoms: list[DetectedSymptom]
    context_families: tuple[str, ...] = ()
    context_profiles: tuple[str, ...] = ()


def family_scores(documents: list[RetrievalDocument],
                  detected: list[DetectedSymptom]) -> dict[int, float]:
    """How well each document's family matches the concepts we detected."""
    hinted: dict[str, float] = {}
    for symptom in detected:
        for rank, family in enumerate(
                CONCEPT_FAMILY_HINTS.get(symptom.concept, ())):
            # The first hint is the primary family; later ones are secondary.
            weight = symptom.match_confidence * (1.0 if rank == 0 else 0.6)
            hinted[family] = max(hinted.get(family, 0.0), weight)
    if not hinted:
        return {}

    scores: dict[int, float] = {}
    for position, doc in enumerate(documents):
        score = hinted.get(doc.family, 0.0)
        if doc.secondary_family:
            score = max(score, 0.7 * hinted.get(doc.secondary_family, 0.0))
        if score > 0:
            scores[position] = round(score, 4)
    return scores


def context_scores(documents: list[RetrievalDocument],
                   families: tuple[str, ...],
                   profiles: tuple[str, ...]) -> dict[int, float]:
    """Continuity bonus: stay in the conversation we are already having."""
    if not families and not profiles:
        return {}
    scores: dict[int, float] = {}
    for position, doc in enumerate(documents):
        score = 0.0
        if doc.profile_id in profiles:
            score = 1.0
        elif doc.family in families:
            score = 0.6
        elif doc.secondary_family and doc.secondary_family in families:
            score = 0.4
        if score:
            scores[position] = score
    return scores


def fuse(data: FusionInput, weights: RetrievalWeights
         ) -> list[tuple[int, float, RetrievalSignals]]:
    """Combine the signals into one ranked list, most relevant first."""
    family = family_scores(data.documents, data.detected_symptoms)
    context = context_scores(data.documents, data.context_families,
                             data.context_profiles)

    positions = (set(data.alias) | set(data.lexical) | set(data.semantic)
                 | set(family) | set(context))
    total_weight = sum(weights.as_dict().values()) or 1.0

    fused: list[tuple[int, float, RetrievalSignals]] = []
    for position in positions:
        signals = RetrievalSignals(
            alias=data.alias.get(position, 0.0),
            lexical=data.lexical.get(position, 0.0),
            semantic=data.semantic.get(position, 0.0),
            family=family.get(position, 0.0),
            context=context.get(position, 0.0),
        )
        score = (
            weights.alias * signals.alias
            + weights.lexical * signals.lexical
            + weights.semantic * signals.semantic
            + weights.family * signals.family
            + weights.context * signals.context
        ) / total_weight
        fused.append((position, round(score, 6), signals))

    # Deterministic: score desc, then symptom_id asc via document order.
    fused.sort(key=lambda item: (-item[1], data.documents[item[0]].symptom_id))
    return fused


def subsystem_agreement(family: str, subsystems: list[str]) -> float:
    """Fraction of a document's subsystems its family can actually produce.

    Used as a sanity signal in the trace: a document whose own family cannot
    explain its subsystems would indicate KB drift, not a retrieval problem.
    """
    if not subsystems or family not in FAMILY_BY_KEY:
        return 1.0
    allowed = plausible_subsystems(family)
    if not allowed:
        return 1.0
    return sum(1 for s in subsystems if s in allowed) / len(subsystems)


def concept_family_hint(concept: str) -> tuple[str, ...]:
    if concept in CONCEPT_FAMILY_HINTS:
        return CONCEPT_FAMILY_HINTS[concept]
    if concept.startswith("part:"):
        return ()
    return () if concept not in CONCEPT_BY_KEY else ()
