"""Which diagnostic checks may be shown, and to whom.

Phase 2.5 gave every check an explicit hazard profile. This module is the gate
that uses it: a check requiring hot-engine access, vehicle lifting, brake
disassembly, or fuel-system access with the engine running is **never**
surfaced as something the driver should do. Those are reported as workshop
work, with the reason.
"""

from __future__ import annotations

from dataclasses import dataclass

from src.knowledge.question_bank import CHECK_BY_ID, Check

from .schemas import RecommendedCheckView

#: Hazards that disqualify a check from ever being a user instruction.
BLOCKING_HAZARDS = (
    "requires_hot_engine_access",
    "requires_vehicle_lifting",
    "requires_brake_disassembly",
)


@dataclass
class CheckSplit:
    user_checks: list[RecommendedCheckView]
    workshop_checks: list[RecommendedCheckView]

    @property
    def all(self) -> list[RecommendedCheckView]:
        return self.user_checks + self.workshop_checks


def is_user_presentable(check: Check) -> bool:
    """True only when the check is safe for an untrained person to perform."""
    if not check.user_safe:
        return False
    if any(getattr(check, hazard, False) for hazard in BLOCKING_HAZARDS):
        return False
    if check.requires_fuel_system_access and check.requires_engine_running:
        return False
    if check.difficulty == "workshop":
        return False
    return True


def _view(check: Check) -> RecommendedCheckView:
    return RecommendedCheckView(
        check_id=check.check_id,
        description_ar=check.description_ar,
        user_safe=check.user_safe,
        difficulty=check.difficulty,
        safety_note_ar=check.safety_note_ar,
        hazards=list(check.hazards),
    )


def select_checks(check_ids: list[str], max_user_checks: int = 3,
                  max_workshop_checks: int = 2) -> CheckSplit:
    """Split a profile's checks into what the driver may do and what may not.

    Order is preserved from the KB, which puts the cheapest and most
    informative checks first.
    """
    user: list[RecommendedCheckView] = []
    workshop: list[RecommendedCheckView] = []

    for check_id in check_ids:
        check = CHECK_BY_ID.get(check_id)
        if check is None:
            continue
        if is_user_presentable(check):
            if len(user) < max_user_checks:
                user.append(_view(check))
        elif len(workshop) < max_workshop_checks:
            workshop.append(_view(check))

    return CheckSplit(user_checks=user, workshop_checks=workshop)


def checks_for_causes(cause_ids: list[str], check_ids: list[str]) -> list[str]:
    """Order a profile's checks by relevance to the leading causes.

    A check that mentions the top cause's component is worth more than a
    generic one, but the KB order is a good default so this only promotes.
    """
    from src.knowledge.cause_ontology import CAUSE_BY_ID

    wanted: list[str] = []
    for cause_id in cause_ids:
        cause = CAUSE_BY_ID.get(cause_id)
        if cause:
            wanted.extend(a for a in cause.aliases if len(a) >= 4)

    def relevance(check_id: str) -> int:
        check = CHECK_BY_ID.get(check_id)
        if check is None:
            return 0
        text = check.description_ar
        return sum(1 for alias in wanted if alias in text)

    return sorted(check_ids, key=lambda c: (-relevance(c), check_ids.index(c)))
