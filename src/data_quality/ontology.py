"""Lightweight automotive component ontology for Egyptian Arabic / MSA / English.

Scope note: this is deliberately *not* a complete automotive ontology. It only
needs to be good enough to (a) tag which physical component a free-text string
talks about, and (b) expose obvious contradictions between a symptom, a
diagnosis and a repair.

Three layers:

``COMPONENTS``
    canonical component -> synonyms (Egyptian colloquial first), owning system,
    service domain, and intrinsic safety weight.

``EXPECTED_REPAIR``
    diagnosed component -> components a *correct* repair is allowed to touch.
    This is what turns "battery is dead" + "replace the brake pads" into a
    hard mismatch instead of a fuzzy similarity score.

``SYMPTOM_FAMILIES``
    surface symptom cues -> the systems that can plausibly cause them. Used to
    check the problem->diagnosis direction.

Matching is boundary-aware and longest-phrase-first, so ``مكنة الإزاز``
(window regulator motor) is never swallowed by ``مكنة`` (engine).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable

from .config import SAFETY_ATTENTION, SAFETY_CRITICAL, SAFETY_NORMAL
from .normalize import normalize_text

MECHANICAL = "mechanical"
ELECTRICAL = "electrical"
BOTH = "both"


@dataclass(frozen=True)
class Component:
    key: str
    system: str
    service_domain: str
    safety: str
    synonyms: tuple[str, ...]


def _c(key: str, system: str, domain: str, safety: str, *synonyms: str) -> Component:
    return Component(key, system, domain, safety, tuple(synonyms))


# --------------------------------------------------------------------------
# Component inventory
# --------------------------------------------------------------------------
COMPONENTS: tuple[Component, ...] = (
    # ---- starting & charging ------------------------------------------------
    _c("battery", "starting_charging", ELECTRICAL, SAFETY_NORMAL,
       "بطارية", "بطاريه", "بطاريات", "البطاريه", "battery"),
    _c("alternator", "starting_charging", ELECTRICAL, SAFETY_NORMAL,
       "دينامو", "دينمو", "الدينمو", "مولد الكهرباء", "alternator", "dynamo"),
    _c("charging_system", "starting_charging", ELECTRICAL, SAFETY_NORMAL,
       "دورة الشحن", "نظام الشحن", "دايرة الشحن", "charging system", "charging circuit"),
    _c("starter", "starting_charging", ELECTRICAL, SAFETY_NORMAL,
       "مارش", "المارش", "مرش", "المرش", "سلف", "بادئ الحركة", "starter", "starter motor"),
    _c("ignition_switch", "starting_charging", ELECTRICAL, SAFETY_NORMAL,
       "كونتاكت", "الكونتاكت", "سويتش الكونتاكت", "ignition switch"),

    # ---- vehicle electrics --------------------------------------------------
    _c("wiring", "electrical", ELECTRICAL, SAFETY_ATTENTION,
       "ضفيرة الكهرباء", "ضفيرة", "الضفيره", "سلك", "سلوك", "اسلاك", "أسلاك",
       "توصيلات", "التوصيلات", "وصلات", "روابط", "تلامس", "wiring", "harness",
       "wiring harness", "loose wire", "short circuit", "قفلة", "شورت"),
    _c("fuse", "electrical", ELECTRICAL, SAFETY_NORMAL,
       "فيوز", "فيوزات", "الفيوز", "المصهر", "fuse"),
    _c("ground", "electrical", ELECTRICAL, SAFETY_NORMAL,
       "ارضي", "الارضي", "مساس ارضي", "ground", "earth"),
    _c("window_motor", "body_electrical", ELECTRICAL, SAFETY_NORMAL,
       "موتور مكنة الازاز", "موتور مكنه الازاز",
       "مكنة الازاز", "مكنه الازاز", "موتور الازاز", "مكنة الشباك",
       "موتور الشباك", "زجاج الباب", "الزجاج الكهربا", "الزجاج الكهرباء",
       "الشباك", "الشبابيك", "ازاز",
       "window motor", "window regulator", "power window"),
    _c("lights", "lighting", ELECTRICAL, SAFETY_ATTENTION,
       "فوانيس", "الفوانيس", "كشافات", "الكشافات", "انوار", "الانوار",
       "الاضاءه", "اضاءة", "لمبات", "لمبه", "لمبة", "نور العربيه",
       "headlight", "headlights", "lamp", "lights"),
    _c("dashboard", "instrumentation", ELECTRICAL, SAFETY_NORMAL,
       "تابلوه", "التابلوه", "عدادات", "العدادات", "لوحة العدادات",
       "dashboard", "cluster", "instrument cluster"),
    _c("ecu", "engine_management", ELECTRICAL, SAFETY_NORMAL,
       "كمبيوتر العربيه", "كمبيوتر", "الكمبيوتر", "ecu", "ecm",
       "لمبة التشيك", "تشيك انجن", "check engine", "لمبة الاعطال",
       "علامة فحص المحرك", "فحص المحرك"),
    _c("sensors", "engine_management", ELECTRICAL, SAFETY_NORMAL,
       "حساس", "حساسات", "الحساس", "سنسور", "سنسورات", "sensor", "sensors"),
    _c("oxygen_sensor", "engine_management", ELECTRICAL, SAFETY_NORMAL,
       "حساس الاكسجين", "حساس الاوكسجين", "بوجية الاكسجين",
       "oxygen sensor", "o2 sensor", "lambda"),
    _c("maf_sensor", "engine_management", ELECTRICAL, SAFETY_NORMAL,
       "حساس الهوا", "حساس الهواء", "عداد الهوا", "maf", "mass air flow"),
    _c("map_sensor", "engine_management", ELECTRICAL, SAFETY_NORMAL,
       "حساس ضغط الهوا", "حساس المانيفولد", "map sensor"),

    # ---- ignition & fuel ----------------------------------------------------
    _c("spark_plugs", "ignition", MECHANICAL, SAFETY_NORMAL,
       "بوجيه", "بوجيهات", "البوجيهات", "بوجيهه", "شمعات الاحتراق", "شمعات",
       "شمعة الاشعال", "spark plug", "spark plugs", "plugs"),
    _c("ignition_coil", "ignition", MECHANICAL, SAFETY_NORMAL,
       "موبينه", "موبينة", "الموبينه", "موبينة الاشعال", "بوبينة", "بوبينه",
       "كويل", "كويلات", "الكويل", "ignition coil", "coil pack"),
    _c("fuel_pump", "fuel_system", MECHANICAL, SAFETY_ATTENTION,
       "طلمبة البنزين", "طرمبة البنزين", "طلمبه البنزين", "طلمبة الوقود",
       "قلب الطلمبه", "قلب طلمبة البنزين", "fuel pump"),
    _c("injectors", "fuel_system", MECHANICAL, SAFETY_NORMAL,
       "بخاخات", "البخاخات", "رشاشات", "حاقن", "حاقنات", "injector", "injectors"),
    _c("fuel_filter", "fuel_system", MECHANICAL, SAFETY_NORMAL,
       "فلتر البنزين", "فلتر الوقود", "fuel filter"),
    _c("fuel_system", "fuel_system", MECHANICAL, SAFETY_ATTENTION,
       "دورة البنزين", "خط البنزين", "تنك البنزين", "خزان الوقود",
       "تسريب بنزين", "تسريب وقود", "fuel line", "fuel leak"),
    _c("air_filter", "air_intake", MECHANICAL, SAFETY_NORMAL,
       "فلتر الهوا", "فلتر الهواء", "air filter"),

    # ---- engine core --------------------------------------------------------
    _c("timing_belt", "engine", MECHANICAL, SAFETY_ATTENTION,
       "كاتينه", "كاتينة", "الكاتينه", "سير الكاتينه", "سير الكاتينة",
       "سير كاتينه", "تايمن", "التايمن", "timing belt", "timing chain", "cambelt"),
    _c("engine", "engine", MECHANICAL, SAFETY_ATTENTION,
       "موتور", "الموتور", "مكينه", "المكينه", "ماكينه", "الماكينه",
       "محرك", "المحرك", "engine", "motor", "صبابات", "الصبابات", "غرف"),
    _c("engine_oil", "engine", MECHANICAL, SAFETY_ATTENTION,
       "زيت الموتور", "زيت المكينه", "زيت المحرك", "engine oil", "oil"),
    _c("exhaust", "exhaust", MECHANICAL, SAFETY_ATTENTION,
       "شكمان", "الشكمان", "علبة البيئه", "علبه البيئه", "علبة البيئة",
       "العادم", "عادم", "المحول الحفاز", "exhaust", "catalytic converter",
       "catalyst", "muffler"),

    # ---- cooling ------------------------------------------------------------
    _c("radiator", "cooling", MECHANICAL, SAFETY_ATTENTION,
       "رادياتير", "الرادياتير", "ردياتير", "الردياتير", "radiator"),
    _c("thermostat", "cooling", MECHANICAL, SAFETY_ATTENTION,
       "ترموستات", "الترموستات", "بيت الترموستات", "thermostat"),
    _c("water_pump", "cooling", MECHANICAL, SAFETY_ATTENTION,
       "طلمبة المياه", "طرمبة المياه", "طلمبة الميه", "طلمبه الميه", "water pump"),
    _c("cooling_fan", "cooling", ELECTRICAL, SAFETY_ATTENTION,
       "مروحة التبريد", "مروحه التبريد", "المروحه", "مروحة الرادياتير",
       "cooling fan", "radiator fan"),
    _c("coolant", "cooling", MECHANICAL, SAFETY_ATTENTION,
       "مية التبريد", "ميه التبريد", "مية الرادياتير", "ميه الرادياتير",
       "كولنت", "الكولنت", "coolant", "antifreeze"),
    _c("cooling_system", "cooling", MECHANICAL, SAFETY_ATTENTION,
       "دورة التبريد", "دائرة التبريد", "نظام التبريد", "cooling system"),

    # ---- brakes -------------------------------------------------------------
    _c("brake_pads", "brakes", MECHANICAL, SAFETY_CRITICAL,
       "تيل الفرامل", "تيل", "التيل", "تيل فرامل", "قماش الفرامل",
       "brake pad", "brake pads", "pads"),
    _c("brake_discs", "brakes", MECHANICAL, SAFETY_CRITICAL,
       "طنابير", "الطنابير", "طنبوره", "طنبورة", "الطنبوره", "هوبات",
       "ديسك الفرامل", "اقراص الفرامل", "brake disc", "brake discs",
       "rotor", "rotors", "drum", "drums"),
    _c("brake_fluid", "brakes", MECHANICAL, SAFETY_CRITICAL,
       "زيت الفرامل", "زيت فرامل", "الباكم", "باكم", "brake fluid", "dot4"),
    _c("brake_master", "brakes", MECHANICAL, SAFETY_CRITICAL,
       "ماستر الفرامل", "الماستر", "ماستر", "الاسطوانه الرئيسيه",
       "master cylinder", "brake master"),
    _c("brake_hoses", "brakes", MECHANICAL, SAFETY_CRITICAL,
       "خراطيم الفرامل", "مواسير الفرامل", "brake hose", "brake line"),
    _c("brakes", "brakes", MECHANICAL, SAFETY_CRITICAL,
       "فرامل", "الفرامل", "الفرمله", "دواسة الفرامل", "دوسة الفرامل",
       "المكابح", "brake", "brakes", "abs"),

    # ---- transmission & clutch ---------------------------------------------
    _c("transmission_oil", "transmission", MECHANICAL, SAFETY_NORMAL,
       "زيت الفتيس", "زيت الجير", "زيت ناقل الحركه", "transmission fluid",
       "gearbox oil", "atf"),
    _c("transmission_gears", "transmission", MECHANICAL, SAFETY_ATTENTION,
       "تروس الفتيس", "تروس", "التروس", "ترس", "بوش جوه الفتيس",
       "gears", "gear teeth"),
    _c("transmission_solenoid", "transmission", MECHANICAL, SAFETY_NORMAL,
       "سولينويد", "السولينويد", "بلوف الفتيس", "بلف الفتيس", "سولينويد الفتيس",
       "solenoid", "shift solenoid"),
    _c("transmission", "transmission", MECHANICAL, SAFETY_ATTENTION,
       "فتيس", "الفتيس", "ناقل الحركه", "ناقل الحركة", "جير بوكس", "الجير",
       "عصاية الفتيس", "عصايه الفتيس", "العصايه", "gearbox", "transmission",
       "شنبر", "المرشدير"),
    _c("clutch", "transmission", MECHANICAL, SAFETY_ATTENTION,
       "دبرياج", "الدبرياج", "طقم الدبرياج", "ديسك وسطوانه", "ديسك واسطوانه",
       "ديسك", "اسطوانه الدبرياج", "بلية دبرياج", "بليه دبرياج",
       "clutch", "clutch kit", "pressure plate"),

    # ---- chassis ------------------------------------------------------------
    # Intrinsically `attention`, not `critical`: Egyptian phrasing mentions the
    # steering wheel constantly ("أكسر دريكسيون" = turn the wheel). Genuine
    # steering *failure* is escalated by the cues in SAFETY_CRITICAL_CUES.
    _c("steering", "steering", MECHANICAL, SAFETY_ATTENTION,
       "دريكسيون", "الدريكسيون", "الطاره", "الطارة", "عجلة القياده",
       "الباور", "باور ستيرنج", "steering", "steering wheel", "power steering"),
    _c("suspension", "suspension", MECHANICAL, SAFETY_ATTENTION,
       "مساعدين", "المساعدين", "مقصات", "المقصات", "عفشه", "العفشه",
       "بلي عجل", "رمانة بلي", "suspension", "shock absorber", "control arm"),
    # Same reasoning: "العجل بيصفر" is a brake noise, not a wheel failure.
    _c("tires", "wheels", MECHANICAL, SAFETY_ATTENTION,
       "كاوتش", "الكاوتش", "اطارات", "الاطارات", "عجله", "العجل",
       "جنط", "الجنط", "tire", "tires", "tyre", "wheel"),

    # ---- comfort ------------------------------------------------------------
    _c("ac", "hvac", BOTH, SAFETY_NORMAL,
       "تكييف", "التكييف", "مكيف", "المكيف", "كمبروسر التكييف",
       "air conditioning", "a/c", "ac"),
)

COMPONENT_BY_KEY: dict[str, Component] = {c.key: c for c in COMPONENTS}
SYSTEM_OF: dict[str, str] = {c.key: c.system for c in COMPONENTS}
SERVICE_DOMAIN_OF: dict[str, str] = {c.key: c.service_domain for c in COMPONENTS}
SAFETY_OF: dict[str, str] = {c.key: c.safety for c in COMPONENTS}

#: Components whose name is generic enough that a more specific sibling should
#: win when both match (e.g. "تيل الفرامل" -> brake_pads, not brakes).
_GENERIC_COMPONENTS = {"brakes", "engine", "transmission", "fuel_system",
                       "cooling_system", "sensors", "wiring"}


# --------------------------------------------------------------------------
# Matching
# --------------------------------------------------------------------------
_ARABIC_LETTER = "؀-ۿ"
#: Optional Arabic proclitics (و/ف/ب/ل/ك + definite article) before a term.
_AR_PREFIX = r"(?:[وف]?(?:بال|وال|فال|كال|لل|ال|ب|ل|ك)?)"
#: Optional Arabic enclitics after a term.
_AR_SUFFIX = r"(?:ات|ين|ان|ها|هم|هما|كم|نا|ه|ي|ة|ه)?"


def _synonym_pattern(term: str) -> str:
    term = normalize_text(term, fold_teh_marbuta=True, fold_hamza_seats=True)
    escaped = re.escape(term).replace(r"\ ", r"\s+")
    if re.search(f"[{_ARABIC_LETTER}]", term):
        return (
            f"(?<![{_ARABIC_LETTER}])"
            f"{_AR_PREFIX}{escaped}{_AR_SUFFIX}"
            f"(?![{_ARABIC_LETTER}])"
        )
    return rf"(?<![A-Za-z0-9]){escaped}(?![A-Za-z0-9])"


def _build_matchers() -> list[tuple[str, str, re.Pattern[str]]]:
    """(component_key, synonym, compiled regex), longest synonym first."""
    entries: list[tuple[str, str]] = []
    for comp in COMPONENTS:
        for syn in comp.synonyms:
            entries.append((comp.key, syn))
    entries.sort(key=lambda kv: len(kv[1]), reverse=True)
    return [(k, s, re.compile(_synonym_pattern(s))) for k, s in entries]


_MATCHERS = _build_matchers()


def extract_components(text: object) -> list[str]:
    """Return the canonical components mentioned in ``text``.

    Longest synonym wins and its span is consumed, so overlapping terms such as
    ``مكنة الإزاز`` vs ``مكنة`` cannot both fire. Results are sorted for
    deterministic output.
    """
    key = normalize_text(text, fold_teh_marbuta=True, fold_hamza_seats=True)
    if not key:
        return []

    # Collect every candidate span, then keep a maximal non-overlapping set,
    # preferring longer spans. This is what makes "موتور الإزاز" win over the
    # bare "موتور" instead of both firing.
    spans: list[tuple[int, int, int, str]] = []  # (-length, start, end, key)
    for comp_key, _syn, pattern in _MATCHERS:
        for m in pattern.finditer(key):
            spans.append((-(m.end() - m.start()), m.start(), m.end(), comp_key))
    spans.sort()

    taken: list[tuple[int, int]] = []
    found: set[str] = set()
    for _neg_len, start, end, comp_key in spans:
        if any(start < t_end and end > t_start for t_start, t_end in taken):
            continue
        taken.append((start, end))
        found.add(comp_key)
    return sorted(found)


def specific_components(components: Iterable[str]) -> set[str]:
    """Drop generic umbrella tags when a specific sibling is also present.

    Free text routinely name-drops ``الموتور`` / ``الفرامل`` as scene-setting
    ("change the catalytic converter so the *engine* breathes"). Keeping those
    umbrella tags would let unrelated strings appear to agree, so they are
    discarded whenever a concrete part was also named.
    """
    comps = set(components)
    specific = comps - _GENERIC_COMPONENTS
    return specific or comps


def primary_component(components: Iterable[str]) -> str:
    """Pick the most specific component from a set (generic ones lose)."""
    comps = list(components)
    if not comps:
        return ""
    specific = [c for c in comps if c not in _GENERIC_COMPONENTS]
    pool = specific or comps
    return sorted(pool)[0]


def systems_of(components: Iterable[str]) -> set[str]:
    return {SYSTEM_OF[c] for c in components if c in SYSTEM_OF}


def service_domains_of(components: Iterable[str]) -> set[str]:
    return {SERVICE_DOMAIN_OF[c] for c in components if c in SERVICE_DOMAIN_OF}


# --------------------------------------------------------------------------
# Diagnosis -> acceptable repair targets
# --------------------------------------------------------------------------
#: What a technically coherent fix is allowed to touch for a given diagnosis.
#: Deliberately generous (diagnostic follow-ups on the same circuit are fine)
#: so that anything flagged as MISMATCH is a strong signal.
EXPECTED_REPAIR: dict[str, set[str]] = {
    "battery": {"battery", "charging_system", "ground", "wiring"},
    "alternator": {"alternator", "charging_system", "battery"},
    "charging_system": {"charging_system", "alternator", "battery", "wiring", "ground"},
    "starter": {"starter", "battery", "ignition_switch", "wiring"},
    "ignition_switch": {"ignition_switch", "wiring", "starter"},

    "wiring": {"wiring", "fuse", "ground", "lights", "dashboard"},
    "fuse": {"fuse", "wiring"},
    "ground": {"ground", "wiring"},
    "window_motor": {"window_motor", "wiring", "fuse"},
    "lights": {"lights", "wiring", "fuse"},
    "dashboard": {"dashboard", "wiring", "fuse"},
    "ecu": {"ecu", "sensors", "wiring"},
    "sensors": {"sensors", "oxygen_sensor", "maf_sensor", "map_sensor", "wiring", "ecu"},
    "oxygen_sensor": {"oxygen_sensor", "sensors", "exhaust", "ecu"},
    "maf_sensor": {"maf_sensor", "sensors", "air_filter", "ecu"},
    "map_sensor": {"map_sensor", "sensors", "ecu"},

    "spark_plugs": {"spark_plugs", "ignition_coil", "ignition"},
    "ignition_coil": {"ignition_coil", "spark_plugs"},
    "fuel_pump": {"fuel_pump", "fuel_filter", "fuel_system"},
    "injectors": {"injectors", "fuel_filter", "fuel_system"},
    "fuel_filter": {"fuel_filter", "fuel_system", "fuel_pump"},
    "fuel_system": {"fuel_system", "fuel_pump", "fuel_filter", "injectors"},
    "air_filter": {"air_filter", "maf_sensor"},

    "timing_belt": {"timing_belt", "engine"},
    "engine": {"engine", "engine_oil", "timing_belt", "spark_plugs",
               "ignition_coil", "injectors"},
    "engine_oil": {"engine_oil", "engine"},
    "exhaust": {"exhaust", "oxygen_sensor"},

    "radiator": {"radiator", "coolant", "cooling_system", "cooling_fan"},
    "thermostat": {"thermostat", "coolant", "cooling_system"},
    "water_pump": {"water_pump", "coolant", "cooling_system", "timing_belt"},
    "cooling_fan": {"cooling_fan", "cooling_system", "wiring", "fuse"},
    "coolant": {"coolant", "cooling_system", "radiator"},
    "cooling_system": {"cooling_system", "radiator", "thermostat", "water_pump",
                       "coolant", "cooling_fan"},

    "brake_pads": {"brake_pads", "brake_discs", "brakes"},
    "brake_discs": {"brake_discs", "brake_pads", "brakes"},
    "brake_fluid": {"brake_fluid", "brake_hoses", "brake_master", "brakes"},
    "brake_master": {"brake_master", "brake_fluid", "brake_hoses", "brakes"},
    "brake_hoses": {"brake_hoses", "brake_fluid", "brakes"},
    "brakes": {"brakes", "brake_pads", "brake_discs", "brake_fluid",
               "brake_master", "brake_hoses"},

    "transmission_oil": {"transmission_oil", "transmission"},
    "transmission_gears": {"transmission_gears", "transmission", "transmission_oil"},
    "transmission_solenoid": {"transmission_solenoid", "transmission",
                              "transmission_oil"},
    "transmission": {"transmission", "transmission_oil", "transmission_gears",
                     "transmission_solenoid", "clutch"},
    "clutch": {"clutch", "transmission"},

    "steering": {"steering", "suspension", "tires"},
    "suspension": {"suspension", "tires", "steering"},
    "tires": {"tires", "suspension"},
    "ac": {"ac", "cooling_fan", "wiring"},
}


# --------------------------------------------------------------------------
# Symptom families (problem-side)
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class SymptomFamily:
    key: str
    #: Regex cues over the normalized problem text.
    cues: tuple[str, ...]
    #: Systems that can plausibly produce this symptom.
    plausible_systems: frozenset[str]
    service_domain: str
    base_safety: str
    priority: int = 0


SYMPTOM_FAMILIES: tuple[SymptomFamily, ...] = (
    SymptomFamily(
        "brakes",
        ("فرامل", "فرمل", "تيل", "طنابير", "طنبور", "الدواسه", "دواسه",
         "دوسه", "بهدي", "بفرمل", "المكابح", "brake"),
        frozenset({"brakes"}),
        MECHANICAL, SAFETY_CRITICAL, priority=9,
    ),
    SymptomFamily(
        "cooling_overheating",
        ("سخن", "بتسخن", "سخونيه", "حراره", "الحراره", "رادياتير", "ردياتير",
         "غليت", "غلي", "مروحة التبريد", "التبريد", "المنطقه الحمرا",
         "الكبوت", "overheat", "temperature"),
        frozenset({"cooling", "engine"}),
        MECHANICAL, SAFETY_CRITICAL, priority=8,
    ),
    SymptomFamily(
        "transmission",
        # "اوتوماتيك" is deliberately absent: in Egyptian workshop slang it also
        # names the starter solenoid ("شربون وأوتوماتيك"). "فتيس" already
        # covers "الفتيس الأوتوماتيك".
        ("فتيس", "الفتيس", "غيار", "غيارات", "تروس", "عصايه", "دبرياج",
         "نقله", "نقلات", "مرشدير", "ينقل", "التموير",
         "gear", "transmission", "clutch"),
        frozenset({"transmission"}),
        MECHANICAL, SAFETY_ATTENTION, priority=7,
    ),
    SymptomFamily(
        "body_electrical_windows",
        ("ازاز", "الازاز", "زجاج", "الزجاج", "شباك", "شبابيك", "مكنة الازاز",
         "زرار الازاز", "window"),
        frozenset({"body_electrical", "electrical"}),
        ELECTRICAL, SAFETY_NORMAL, priority=7,
    ),
    SymptomFamily(
        "exhaust_emissions",
        ("دخان", "دخنه", "تدخن", "بتدخن", "شكمان", "هباب", "عادم",
         "ريحه", "ريحة حريق", "smoke", "exhaust"),
        frozenset({"exhaust", "engine", "fuel_system", "ignition"}),
        MECHANICAL, SAFETY_ATTENTION, priority=6,
    ),
    SymptomFamily(
        "starting_charging",
        ("بطاريه", "البطاريه", "شحن", "دينامو", "مارش", "مرش", "تدور",
         "مبتدورش", "مابتدورش", "داره", "بتلقط", "وصله", "كونتاكت",
         "تكتكه", "بتكتك", "مفتاح", "نطق", "تنطق", "مبتنطقش", "مكلبشه",
         "الدوران", "start", "battery", "charge"),
        frozenset({"starting_charging", "electrical"}),
        ELECTRICAL, SAFETY_ATTENTION, priority=5,
    ),
    SymptomFamily(
        "lighting_dashboard",
        ("انوار", "الانوار", "فوانيس", "كشافات", "تابلوه", "العدادات",
         "اضاءه", "الاضاءه", "لمبه", "لمبات", "ترعش", "نور", "النور",
         "فلاشر", "فلاشات", "light", "dashboard"),
        frozenset({"lighting", "instrumentation", "electrical",
                   "starting_charging"}),
        ELECTRICAL, SAFETY_NORMAL, priority=4,
    ),
    SymptomFamily(
        "engine_performance",
        ("بتنتش", "نتشه", "بتقطع", "تقطيعه", "بترج", "رعشه", "برجله",
         "غرف", "سحب", "عزم", "سلانسيه", "بتموت", "بتبطل", "بطلت", "بتفصل",
         "تشيك انجن", "check engine", "لمبة الاعطال", "فحص المحرك",
         "الموتور", "المكينه", "الماكينه", "rpm", "ار بي ام", "misfire"),
        frozenset({"engine", "ignition", "fuel_system", "air_intake",
                   "engine_management", "exhaust"}),
        MECHANICAL, SAFETY_ATTENTION, priority=3,
    ),
    SymptomFamily(
        "steering_suspension",
        ("دريكسيون", "الطاره", "باور", "مساعدين", "مقصات", "عفشه",
         "كاوتش", "الجنط", "steering", "suspension"),
        frozenset({"steering", "suspension", "wheels", "brakes"}),
        MECHANICAL, SAFETY_CRITICAL, priority=2,
    ),
)

FAMILY_BY_KEY = {f.key: f for f in SYMPTOM_FAMILIES}
UNKNOWN_FAMILY = "unknown"

_FAMILY_PATTERNS: list[tuple[SymptomFamily, list[re.Pattern[str]]]] = [
    (f, [re.compile(_synonym_pattern(c)) for c in f.cues]) for f in SYMPTOM_FAMILIES
]


def classify_symptom_family(text: object) -> tuple[str, int]:
    """Return ``(family_key, cue_hits)`` for a problem description.

    Ties are broken by the family's declared priority, so a text mentioning
    both brakes and a warning lamp is filed under brakes.
    """
    key = normalize_text(text, fold_teh_marbuta=True, fold_hamza_seats=True)
    if not key:
        return UNKNOWN_FAMILY, 0
    scored: list[tuple[int, int, str]] = []
    for family, patterns in _FAMILY_PATTERNS:
        hits = sum(1 for p in patterns if p.search(key))
        if hits:
            scored.append((hits, family.priority, family.key))
    if not scored:
        return UNKNOWN_FAMILY, 0
    scored.sort(reverse=True)
    hits, _prio, fam = scored[0]
    return fam, hits


def plausible_systems_for_family(family: str) -> frozenset[str]:
    fam = FAMILY_BY_KEY.get(family)
    return fam.plausible_systems if fam else frozenset()


# --------------------------------------------------------------------------
# Service-type vocabulary present in the dataset
# --------------------------------------------------------------------------
#: Raw service-type label -> internal domain. Extend as new labels appear.
SERVICE_TYPE_DOMAIN: dict[str, str] = {
    "ميكانيكي": MECHANICAL,
    "ميكانيكا": MECHANICAL,
    "ميكانيكي سيارات": MECHANICAL,
    "mechanic": MECHANICAL,
    "mechanical": MECHANICAL,
    "كهربائي سيارات": ELECTRICAL,
    "كهربائي": ELECTRICAL,
    "كهرباء سيارات": ELECTRICAL,
    "كهرباء": ELECTRICAL,
    "electrician": ELECTRICAL,
    "electrical": ELECTRICAL,
    "سمكري": "body",
    "سمكرة": "body",
    "دهان": "body",
    "body": "body",
    "تكييف": "hvac",
    "ac": "hvac",
}


def service_type_domain(label: object) -> str:
    """Map a raw Service Type cell to an internal domain, or ``""`` if unknown."""
    key = normalize_text(label, fold_teh_marbuta=True, fold_hamza_seats=True)
    if not key:
        return ""
    for raw, domain in SERVICE_TYPE_DOMAIN.items():
        if normalize_text(raw, fold_teh_marbuta=True, fold_hamza_seats=True) == key:
            return domain
    return ""


# --------------------------------------------------------------------------
# Safety cues that are not tied to a single component
# --------------------------------------------------------------------------
SAFETY_CRITICAL_CUES: tuple[str, ...] = (
    "حريق", "بتولع", "ولعت", "نار", "شياط", "ريحة حريق", "ريحة شياط",
    "دخان من الكبوت", "تسريب بنزين", "ريحة بنزين", "بنزين بيهرب",
    "الفرامل هربت", "مافيش فرامل", "مابتوقفش", "الفرامل مش ماسكه",
    "المنطقه الحمرا", "الحراره وصلت لاخر العداد", "بتسخن نار",
    "الدريكسيون تقل", "الطاره تقلت", "فقدت السيطره", "الدريكسيون اتقفل",
    "burning smell", "fire", "brake failure",
)

SAFETY_ATTENTION_CUES: tuple[str, ...] = (
    "بتبطل وانا سايق", "بتفصل وانا سايق", "بتموت فجاه", "بتقف فجاه",
    "لمبة التشيك", "تشيك انجن", "check engine", "لمبة الاعطال",
    "بتدخن", "دخنه", "دخان", "بتسخن", "سخونيه", "الحراره عاليه",
    "بتزحلق", "بتفلت", "صوت خبط", "رجرجه", "بترعش",
)
