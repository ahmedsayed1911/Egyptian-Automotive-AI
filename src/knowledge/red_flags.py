"""Red flags: danger signs that outrank whatever symptom the driver led with.

The 220-symptom inventory was harvested from one dataset, so it has blind
spots. It contains no oil-pressure lamp, no fuel smell, no steering lock and no
wheel-detachment complaint — yet a real user will say those things, often as an
aside to something else:

    "العربية بتنتش وفي ريحة بنزين"

Routing that to the misfire profile and discussing spark plugs would be a
serious failure. Red flags are therefore matched **independently of the symptom
classifier**, over the driver's whole utterance, and the effective safety level
is the maximum of the two.

This module is knowledge and rules only — no conversation, no generation.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from src.data_quality.normalize import normalize_text
from src.data_quality.ontology import _synonym_pattern  # noqa: PLC2701

from .schemas import SAFETY_ORDER


def _norm(text: object) -> str:
    return normalize_text(str(text or ""), fold_teh_marbuta=True,
                          fold_hamza_seats=True)


@dataclass(frozen=True)
class RedFlag:
    red_flag_id: str
    label_ar: str
    label_en: str
    severity: str
    stop_driving: bool
    immediate_action_code: str
    #: Safety-message code from ``safety_rules`` that carries the wording.
    safety_code: str
    aliases: tuple[str, ...]
    #: Causes this red flag makes relevant regardless of the primary symptom.
    implicated_causes: tuple[str, ...] = ()
    note: str = ""
    #: Order-free patterns: the flag fires when *every* group has a hit
    #: somewhere in the utterance. Contiguous aliases cannot survive Arabic
    #: word order ("دخان طالع من تحت الكبوت" vs "دخان من الكبوت") or English
    #: phrasing, and a danger sign must not depend on how the driver arranged
    #: their sentence.
    co_occurrence: tuple[tuple[tuple[str, ...], ...], ...] = ()


def _rf(rid, ar, en, severity, stop, action, safety_code, aliases,
        causes=(), note="", co_occurrence=()) -> RedFlag:
    return RedFlag(rid, ar, en, severity, stop, action, safety_code,
                   tuple(aliases), tuple(causes), note,
                   tuple(tuple(tuple(g) for g in pattern)
                         for pattern in co_occurrence))


RED_FLAGS: tuple[RedFlag, ...] = (
    # ---- fire and fuel -----------------------------------------------------
    _rf("RF_ACTIVE_FIRE", "لهب أو حريق في العربية", "active fire",
        "critical", True, "ACT_EVACUATE_AND_CALL", "ELECTRICAL_BURNING",
        ("نار", "لهب", "حريق", "بتولع", "ولعت", "العربية اتحرقت",
         "fire", "flames", "burning"),
        note="أعلى أولوية على الإطلاق — إخلاء قبل أي كلام تشخيصي."),
    _rf("RF_FUEL_SMELL", "ريحة بنزين قوية", "strong fuel smell",
        "critical", True, "ACT_EVACUATE_AND_CALL", "FUEL_SMELL",
        ("ريحة بنزين", "ريحة سولار", "ريحة وقود", "بنزين بيهرب",
         "تسريب بنزين", "بنزين بينقط", "fuel smell", "petrol smell",
         "smell of fuel", "fuel leak"),
        ("CAUSE_FUEL_SYSTEM_LEAK",),
        note="ريحة البنزين ممكن تسبق حريق. ممنوع أي فحص قريب من دائرة الوقود "
             "والمحرك شغال.",
        co_occurrence=(
            (("ريحه", "ريحة", "smell", "smells", "smelling"),
             ("بنزين", "سولار", "وقود", "petrol", "fuel", "gasoline", "gas")),
            (("تسريب", "بيهرب", "بينقط", "leak", "leaking", "dripping"),
             ("بنزين", "سولار", "وقود", "petrol", "fuel", "gasoline")),
        )
        ),
    _rf("RF_ENGINE_BAY_SMOKE", "دخان من تحت الكبوت", "smoke from the engine bay",
        "critical", True, "ACT_EVACUATE_AND_CALL", "SMOKE_FROM_BONNET",
        ("دخان من الكبوت", "دخان من تحت الكبوت", "دخان طالع من الكبوت",
         "دخان من الموتور", "الكبوت بيطلع دخان", "smoke from bonnet",
         "smoke from the engine", "engine bay smoke"),
        note="دخان الكبوت غير دخان الشكمان تماماً — ده احتمال حريق، مش عادم.",
        co_occurrence=(
            (("دخان", "دخنه", "دخنة", "بخار", "smoke", "steam"),
             ("الكبوت", "الكابوت", "الموتور", "المحرك", "bonnet", "hood",
              "engine bay", "engine")),
        )
        ),
    _rf("RF_ELECTRICAL_BURNING", "ريحة كهربا محروقة", "electrical burning smell",
        "critical", True, "ACT_EVACUATE_AND_CALL", "ELECTRICAL_BURNING",
        ("ريحة كهربا محروقه", "ريحة سلك محروق", "ريحة بلاستيك محروق",
         "دخان من التابلوه", "قفلة كهربا", "burning plastic",
         "electrical burning"),
        ("CAUSE_WIRING_HARNESS",),
        co_occurrence=(
            (("ريحه", "ريحة", "smell"),
             ("كهربا محروقه", "سلك محروق", "بلاستيك محروق", "كهربا",
              "burning plastic", "burning wire", "electrical burning")),
        )
        ),

    # ---- braking -----------------------------------------------------------
    _rf("RF_BRAKE_FAILURE", "الفرامل مش ماسكة", "loss of braking",
        "critical", True, "ACT_STOP_AND_TOW", "BRAKE_PEDAL_TO_FLOOR",
        ("الفرامل مش ماسكه", "الفرامل مش شغاله", "مفيش فرامل",
         "الفرامل راحت", "الفرامل فصلت", "مابتوقفش", "مش بتقف",
         "الدواسه بتنزل للاخر", "brake failure", "no brakes",
         "brakes not working"),
        ("CAUSE_BRAKE_FLUID_LEAK", "CAUSE_BRAKE_MASTER_CYLINDER"),
        co_occurrence=(
            (("الفرامل", "الدواسه", "دواسة الفرامل", "brake", "brakes",
              "brake pedal", "pedal"),
             ("مش ماسكه", "مابتوقفش", "بتنزل للاخر", "للاخر", "راحت",
              "فصلت", "مش شغاله", "to the floor", "goes to the floor",
              "sinks", "no pressure", "not working", "failure", "failed")),
        )
        ),
    _rf("RF_BRAKE_FLUID_LOSS", "فقد زيت فرامل", "brake fluid loss",
        "critical", True, "ACT_STOP_AND_TOW", "BRAKE_FLUID_LEAK",
        ("زيت الفرامل بينقص", "تسريب زيت فرامل", "الباكم بينقص",
         "الباكم فاضي", "brake fluid leak", "losing brake fluid"),
        ("CAUSE_BRAKE_FLUID_LEAK",)),

    # ---- steering and wheels -----------------------------------------------
    _rf("RF_STEERING_LOCK", "الدركسيون اتقفل أو فقدت التحكم",
        "steering locked or loss of control",
        "critical", True, "ACT_STOP_AND_TOW", "STEERING_ASSIST_LOSS",
        ("الدركسيون قفل", "الدريكسيون اتقفل", "الطاره اتقفلت",
         "فقدت السيطره", "مش قادر اوجه", "العربيه بتروح لوحدها",
         "steering locked", "lost control", "cannot steer"),
        ("CAUSE_TIE_ROD", "CAUSE_POWER_STEERING"),
        co_occurrence=(
            (("الدركسيون", "الدريكسيون", "الطاره", "steering"),
             ("قفل", "اتقفل", "قافل", "مش بيلف", "locked", "seized",
              "will not turn")),
        )
        ),
    _rf("RF_WHEEL_INSTABILITY", "العجلة بتتهز بعنف أو صوت خبط شديد",
        "violent wheel wobble or heavy knocking with loss of control",
        "critical", True, "ACT_STOP_AND_TOW", "WHEEL_INSTABILITY",
        ("العجله بتتهز جامد", "العجله هتقع", "العجله بتخبط",
         "صوت خبط شديد", "خبط جامد من العجل", "الجنط بيتحرك",
         "wheel wobble", "wheel about to fall", "loose wheel"),
        ("CAUSE_WHEEL_BEARING", "CAUSE_TIRE_CONDITION"),
        co_occurrence=(
            (("العجله", "العجل", "الجنط", "wheel"),
             ("بتتهز جامد", "هتقع", "بتخبط", "اتفكت", "بتلعب",
              "wobble", "wobbling", "about to fall", "loose")),
        )
        ),

    # ---- engine ------------------------------------------------------------
    _rf("RF_OIL_PRESSURE_LAMP", "لمبة ضغط الزيت الحمرا منورة",
        "red oil pressure warning lamp",
        "critical", True, "ACT_STOP_AND_TOW", "OIL_PRESSURE_LOSS",
        ("لمبة الزيت الحمرا", "لمبة الزيت منوره", "علامة الزيت الحمرا",
         "ضغط الزيت", "لمبة ضغط الزيت", "oil pressure light",
         "red oil light", "oil light on"),
        ("CAUSE_OIL_PRESSURE_LOSS", "CAUSE_ENGINE_OIL_LEVEL"),
        note="لمبة ضغط الزيت مش تذكير صيانة — الاستمرار في التشغيل بيدمّر "
             "المحرك خلال ثواني.",
        co_occurrence=(
            (("لمبة", "لمبه", "علامة", "علامه", "light", "lamp", "warning"),
             ("الزيت", "ضغط الزيت", "oil", "oil pressure")),
        )
        ),
    _rf("RF_TEMP_RED_ZONE", "مؤشر الحرارة في المنطقة الحمرا",
        "temperature gauge in the red",
        "critical", True, "ACT_STOP_AND_COOL", "OVERHEATING_RED_ZONE",
        ("المنطقه الحمرا", "الحراره في الاحمر", "الحراره وصلت لاخر العداد",
         "لمبة السخونيه", "العربيه غليت", "بتغلي",
         "temperature red", "overheating red zone"),
        ("CAUSE_COOLANT_LOW", "CAUSE_COOLANT_LEAK"),
        co_occurrence=(
            (("الحراره", "مؤشر الحراره", "عداد الحراره", "temperature",
              "temp gauge", "temp"),
             ("الاحمر", "الحمرا", "الحمراء", "المنطقه الحمرا", "red",
              "red zone")),
        )
        ),

    # ---- attention-level flags --------------------------------------------
    # These do not stop the car, but they must survive being mentioned as an
    # aside to a lower-risk complaint.
    _rf("RF_STALL_IN_TRAFFIC", "المحرك بيفصل وأنا ماشي",
        "engine cuts out while driving",
        "urgent", False, "ACT_ROADSIDE_ASSIST", "STALL_WHILE_DRIVING",
        ("بتفصل وانا سايق", "بتقف وانا ماشي", "بتموت وانا ماشي",
         "بتبطل على السريع", "stalls while driving", "cuts out while driving"),
        ("CAUSE_CRANK_SENSOR", "CAUSE_FUEL_PUMP"),
        co_occurrence=(
            (("بتفصل", "بتقف", "بتموت", "بتبطل", "بتطفي", "stalls",
              "cuts out", "shuts off", "dies"),
             ("وانا سايق", "وانا ماشي", "على السريع", "في الطريق",
              "اثناء السواقه", "while driving", "on the highway",
              "when driving")),
        )
        ),
    _rf("RF_BURNING_SMELL", "ريحة شياط", "burning smell",
        "urgent", False, "ACT_ROADSIDE_ASSIST", "BURNING_SMELL",
        ("ريحة شياط", "ريحة حريقه", "ريحة احتكاك", "شياط",
         "burning rubber", "burning smell"),
        ("CAUSE_ATF_DEGRADED", "CAUSE_BRAKE_CALIPER_SEIZED")),
)

RED_FLAG_BY_ID: dict[str, RedFlag] = {r.red_flag_id: r for r in RED_FLAGS}
RED_FLAG_IDS: frozenset[str] = frozenset(RED_FLAG_BY_ID)

_PATTERNS: list[tuple[str, str, re.Pattern[str]]] = [
    (flag.red_flag_id, alias, re.compile(_synonym_pattern(alias)))
    for flag in RED_FLAGS
    for alias in flag.aliases
]

#: (red_flag_id, [ [compiled terms for group 1], [group 2], ... ])
_CO_PATTERNS: list[tuple[str, list[list[tuple[str, re.Pattern[str]]]]]] = [
    (flag.red_flag_id,
     [[(term, re.compile(_synonym_pattern(term))) for term in group]
      for group in pattern])
    for flag in RED_FLAGS
    for pattern in flag.co_occurrence
]

# A positive danger phrase must not fire inside an explicit denial.  Aliases
# which contain their own negation (for example "الفرامل مش ماسكة") remain
# positive red flags; this guard only rejects negation outside a positive term.
_NEGATORS = frozenset(("مش", "مفيش", "مافيش", "لا", "لأ", "لاء", "بدون", "غير",
                       "not", "no", "without", "isnt", "isn't"))
_DENIAL_PREDICATES = (
    "منور", "منوره", "موجود", "موجوده", "عالي", "عاليه",
    "في الاحمر", "داخل الاحمر", "شغال", "شغاله", "ظاهر", "ظاهره",
    "on", "present", "high", "in the red", "active",
)


def _is_negator_token(token: str) -> bool:
    if token in _NEGATORS:
        return True
    # Egyptian conjunctions are commonly attached: "ومفيش" / "فمش".
    return len(token) > 2 and token[0] in "وف" and token[1:] in _NEGATORS


def _match_is_negated(text: str, match: re.Match[str], term: str) -> bool:
    term_tokens = set(_norm(term).split())
    if any(_is_negator_token(token) for token in term_tokens):
        return False
    before = text[:match.start()].split()[-3:]
    after = text[match.end():].split()[:3]
    # "مفيش ريحة بنزين" / "no fuel smell"
    if any(_is_negator_token(token) for token in before):
        return True
    # Entity-first Egyptian phrasing: "لمبة الزيت مش منورة" and
    # "الحرارة مش في الأحمر".
    negator_positions = [i for i, token in enumerate(after)
                         if _is_negator_token(token)]
    if negator_positions:
        tail = " ".join(after[negator_positions[0] + 1:])
        if any(predicate in tail for predicate in _DENIAL_PREDICATES):
            return True
    return False


def _positive_match(pattern: re.Pattern[str], term: str,
                    text: str) -> bool:
    return any(not _match_is_negated(text, match, term)
               for match in pattern.finditer(text))


def detect_red_flags(text: object) -> list[RedFlag]:
    """Red flags present anywhere in a free-text utterance, most severe first.

    Runs over the *whole* utterance, not just the part the classifier matched —
    that is the entire point.
    """
    key = _norm(text)
    if not key:
        return []
    found = {fid for fid, term, pattern in _PATTERNS
             if _positive_match(pattern, term, key)}
    for flag_id, groups in _CO_PATTERNS:
        if flag_id in found:
            continue
        if all(any(_positive_match(pattern, term, key)
                   for term, pattern in group) for group in groups):
            found.add(flag_id)
    flags = [RED_FLAG_BY_ID[f] for f in found]
    return sorted(
        flags,
        key=lambda f: (-SAFETY_ORDER.get(f.severity, 0), f.red_flag_id),
    )


def red_flag_ids(text: object) -> list[str]:
    return [f.red_flag_id for f in detect_red_flags(text)]


def effective_safety(primary_level: str, text: object) -> str:
    """``max(primary_symptom_safety, detected_red_flag_safety)``.

    The rule the whole module exists for: a red flag can only ever raise the
    level, never lower it.
    """
    level = primary_level if primary_level in SAFETY_ORDER else "normal"
    for flag in detect_red_flags(text):
        if SAFETY_ORDER.get(flag.severity, 0) > SAFETY_ORDER[level]:
            level = flag.severity
    return level


def effective_stop_driving(primary_stop: bool, text: object) -> bool:
    return bool(primary_stop) or any(f.stop_driving for f in detect_red_flags(text))


@dataclass(frozen=True)
class SafetyAssessment:
    """The complete safety verdict for an utterance + its matched symptom."""

    primary_safety_level: str
    primary_stop_driving: bool
    red_flags: tuple[str, ...]
    effective_safety_level: str
    effective_stop_driving: bool
    immediate_action_codes: tuple[str, ...]
    safety_codes: tuple[str, ...]

    @property
    def overridden(self) -> bool:
        """True when a red flag raised the verdict above the symptom's own."""
        return (
            SAFETY_ORDER.get(self.effective_safety_level, 0)
            > SAFETY_ORDER.get(self.primary_safety_level, 0)
            or (self.effective_stop_driving and not self.primary_stop_driving)
        )


def assess(text: object, primary_safety_level: str = "normal",
           primary_stop_driving: bool = False) -> SafetyAssessment:
    """Combine a matched symptom's safety with red flags found in the text."""
    flags = detect_red_flags(text)
    level = primary_safety_level if primary_safety_level in SAFETY_ORDER else "normal"
    stop = bool(primary_stop_driving)
    for flag in flags:
        if SAFETY_ORDER.get(flag.severity, 0) > SAFETY_ORDER[level]:
            level = flag.severity
        stop = stop or flag.stop_driving
    return SafetyAssessment(
        primary_safety_level=primary_safety_level,
        primary_stop_driving=bool(primary_stop_driving),
        red_flags=tuple(f.red_flag_id for f in flags),
        effective_safety_level=level,
        effective_stop_driving=stop,
        immediate_action_codes=tuple(
            dict.fromkeys(f.immediate_action_code for f in flags)),
        safety_codes=tuple(dict.fromkeys(f.safety_code for f in flags)),
    )
