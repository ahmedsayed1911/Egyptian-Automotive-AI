"""Strict schema for a knowledge-base entry.

Plain dataclasses rather than a validation library: the schema has to survive a
JSON round-trip *and* flatten cleanly into Excel for a mechanic to review, and
adding a runtime dependency buys nothing here. Structural validation lives in
``validators.py`` so the schema stays a data definition.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

# --------------------------------------------------------------------------
# Controlled vocabularies
# --------------------------------------------------------------------------
LIKELIHOODS = ("common", "possible", "less_common")
"""Ordinal likelihood. Deliberately not numeric: no probability in this KB is
backed by real incidence data, and a fabricated percentage reads as evidence."""

LIKELIHOOD_ORDER = {"common": 0, "possible": 1, "less_common": 2}

SAFETY_LEVELS = ("normal", "attention", "urgent", "critical")
SAFETY_ORDER = {"normal": 0, "attention": 1, "urgent": 2, "critical": 3}

DIFFICULTIES = ("easy", "moderate", "workshop")

SOURCE_TYPES = (
    "automotive_domain_rule",
    "existing_dataset_supported",
    "existing_dataset_rejected",
    "manual_review_required",
)

CONFIDENCE_LEVELS = ("curated", "provisional", "needs_review")

REVIEW_PRIORITIES = ("P0", "P1", "P2", "P3")


# --------------------------------------------------------------------------
# Nested records
# --------------------------------------------------------------------------
@dataclass
class CauseRef:
    """A single entry in a symptom's differential diagnosis."""

    cause_id: str
    likelihood: str
    #: Findings that would *strengthen* this cause. Free text, Arabic.
    evidence_for: list[str] = field(default_factory=list)
    #: Findings that would *weaken* it.
    evidence_against: list[str] = field(default_factory=list)
    requires_professional_check: bool = True
    source_type: str = "automotive_domain_rule"
    note_ar: str = ""


@dataclass
class FollowUpQuestion:
    question_id: str
    question_ar: str
    purpose: str
    #: Cause IDs this answer helps discriminate between.
    discriminates: list[str] = field(default_factory=list)


@dataclass
class DiagnosticCheck:
    check_id: str
    description_ar: str
    difficulty: str
    user_safe: bool
    #: Why the check is unsafe for an untrained user, when it is.
    safety_note_ar: str = ""
    tools_ar: str = ""

    # Phase 2.5 hazard profile, carried through to the exported KB so a
    # downstream layer can filter checks without re-reading the Arabic text.
    requires_engine_running: bool = False
    requires_vehicle_lifting: bool = False
    requires_hot_engine_access: bool = False
    requires_electrical_measurement: bool = False
    requires_fuel_system_access: bool = False
    requires_brake_disassembly: bool = False
    engine_must_be_cold: bool = False


@dataclass
class RecommendedAction:
    action_id: str
    action_ar: str
    urgency: str
    service_type: str
    #: no_movement | tow_required | roadside_assistance | drive_ok
    mobility: str = "drive_ok"


@dataclass
class SafetyMessage:
    safety_code: str
    level: str
    stop_driving: bool
    message_ar: str


# --------------------------------------------------------------------------
# Top-level entry
# --------------------------------------------------------------------------
@dataclass
class KBEntry:
    symptom_id: str
    symptom: str
    normalized_symptom: str
    family: str
    secondary_family: str = ""
    subsystem: list[str] = field(default_factory=list)

    profile_id: str = ""
    aliases: list[str] = field(default_factory=list)
    concepts: list[str] = field(default_factory=list)

    possible_causes: list[CauseRef] = field(default_factory=list)
    follow_up_questions: list[FollowUpQuestion] = field(default_factory=list)
    diagnostic_checks: list[DiagnosticCheck] = field(default_factory=list)
    recommended_actions: list[RecommendedAction] = field(default_factory=list)

    service_type: list[str] = field(default_factory=list)
    safety_level: str = "normal"
    stop_driving: bool = False
    safety_codes: list[str] = field(default_factory=list)

    vehicle_specificity: str = "generic"
    confidence: str = "curated"
    review_priority: str = "P3"
    review_reason: str = ""

    #: Provenance back to Phase 1 — evidence, never authority.
    dataset_frequency: int = 0
    dataset_example_cars: list[str] = field(default_factory=list)
    dataset_labels_rejected: int = 0
    source_notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    # ---- convenience -----------------------------------------------------
    @property
    def cause_ids(self) -> list[str]:
        return [c.cause_id for c in self.possible_causes]

    def causes_by_likelihood(self, likelihood: str) -> list[CauseRef]:
        return [c for c in self.possible_causes if c.likelihood == likelihood]


@dataclass
class KnowledgeBase:
    version: str
    generated_at_utc: str
    source: dict[str, Any]
    entries: list[KBEntry] = field(default_factory=list)
    safety_messages: list[SafetyMessage] = field(default_factory=list)
    statistics: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "generated_at_utc": self.generated_at_utc,
            "source": self.source,
            "statistics": self.statistics,
            "safety_messages": [asdict(m) for m in self.safety_messages],
            "entries": [e.to_dict() for e in self.entries],
        }

    def by_id(self, symptom_id: str) -> KBEntry | None:
        for entry in self.entries:
            if entry.symptom_id == symptom_id:
                return entry
        return None
