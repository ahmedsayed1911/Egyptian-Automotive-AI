"""Symptom concept ontology for Egyptian Arabic, MSA, English and mixed text.

Two distinct layers, kept apart on purpose:

``SYMPTOM_CONCEPTS``
    machine-side concepts (``weak_acceleration``, ``no_crank_click``) with the
    surface phrases a driver actually says. The concept is the anchor a future
    retrieval layer resolves to; the phrases are never rewritten.

``PART_ALIASES``
    transcription-robust spellings of component names. Speech-to-text will
    produce ``كتينة`` for ``كاتينة`` and ``دينمو`` for ``دينامو``; these are
    listed explicitly rather than matched fuzzily, because fuzzy matching
    across Arabic roots confuses unrelated parts (``مارش`` / ``مرش`` is a real
    pair, ``بوجيه`` / ``بوجي`` is not worth the collision risk elsewhere).

Normalization is reused from Phase 1 (``src.data_quality.normalize``) rather
than reimplemented — the dialect-preservation guarantees are already tested
there.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from src.data_quality.normalize import normalize_text

# Phase 1's matcher primitives: boundary-aware Arabic clitic handling.
from src.data_quality.ontology import _synonym_pattern  # noqa: PLC2701


def _norm(text: str) -> str:
    """Comparison form used throughout this module."""
    return normalize_text(text, fold_teh_marbuta=True, fold_hamza_seats=True)


@dataclass(frozen=True)
class SymptomConcept:
    key: str
    label_ar: str
    label_en: str
    #: Surface phrases, Egyptian colloquial first. Preserved verbatim.
    phrases: tuple[str, ...]


def _s(key, ar, en, *phrases) -> SymptomConcept:
    return SymptomConcept(key, ar, en, tuple(phrases))


# --------------------------------------------------------------------------
# Symptom concepts
# --------------------------------------------------------------------------
SYMPTOM_CONCEPTS: tuple[SymptomConcept, ...] = (
    # ---- engine performance -------------------------------------------------
    _s("misfire", "نتشة / تقطيع في المحرك", "engine misfire",
       "بتنتش", "نتشة", "في نتشة", "بتقطع", "تقطيعة", "بتنفض", "نفضة",
       "الموتور بينفض", "غرفة مش شغالة", "قايم على 3 غرف", "بيرعش",
       "تهتز عند التسارع", "اهتزاز عند التسارع", "ترتج",
       "misfire", "engine misfire", "rough running", "engine hesitates",
       "hesitation", "car jerks", "engine stutters"),
    _s("weak_acceleration", "ضعف في السحب", "weak acceleration",
       "مش بتسحب", "مابتسحبش", "السحب ضعيف", "سحبها قل", "مش بتجمع",
       "مابتجمعش", "مابتجمعش سحب", "العربية مخنوقة", "فقدت عزمها",
       "weak acceleration", "poor acceleration", "loss of power"),
    _s("rough_idle", "سلانسيه غير منتظم", "rough idle",
       "مش ممسكة سلانسيه", "السلانسيه بيهبط", "مبرجلة", "برجلة", "بتتلتل",
       "هبدة في السلانسيه", "بتتكتك على السلانسيه",
       "rough idle", "unstable idle"),
    _s("engine_knock", "ركبة أو خبط في المحرك", "engine knocking",
       "ركبة", "فيه ركبة", "بيخبط", "بيلت", "رجة جامدة", "صوت الموتور عالي",
       "knocking", "engine knock", "pinging"),
    _s("stall_at_idle", "المحرك بيموت على السلانسيه", "stalls at idle",
       "بتموت في الزحمة", "بتتخنق وتموت", "بيموت أول ما أهدي", "بيكتم ويموت",
       "بتفصل وأنا واقف", "بتموت وأنا واقف", "بتموت واقف",
       "بتوقف في الزحمة", "بتطفي في الزحمة",
       "stalls at idle", "dies at idle"),
    _s("stall_while_driving", "المحرك بيفصل وأنا ماشي", "stalls while driving",
       "بتبطل وأنا سايق", "بتقطع وتبطل", "بتفصل خالص وأنا ماشي",
       "المكنة بتقطع وتبطل", "stalls while driving", "cuts out"),
    _s("engine_revs_no_drive", "المحرك بيعلّى من غير حركة",
       "engine revs without moving",
       "الموتور صوته يعلى بس مابتتحركش", "بيعرق أر بي إم عالي",
       "rpm عالي والعربية مابتنقلش", "engine revs no movement"),
    _s("hard_start_cranks", "بتدور بس مش بتقوم", "cranks but will not start",
       "الكهرباء واصلة بس مش بيلقط", "بتلف ومش بتشتغل", "بتدور ومش بتقوم",
       "cranks but doesn't start", "crank no start"),

    # ---- starting & charging ------------------------------------------------
    # "تكتكة" is shared with `brake_clunk` on purpose: the word alone is
    # ambiguous in Egyptian Arabic. Both concepts are reported and the profile
    # classifier resolves it from surrounding context.
    _s("no_crank_click", "تكتكة من غير دوران", "clicking, no crank",
       "بتكتك ومبتدورش", "تكة واحدة", "تكتكة", "صوت تكتكة", "تكتكة سريعة",
       "بتكتك", "مرش بيتك على الفاضي", "تكتكتك", "clicking", "click no crank",
       "clicking sound when starting", "just clicks"),
    _s("no_crank_silent", "مفيش أي استجابة عند الدوران", "no crank, silent",
       "مبتنطقش", "مفيش أي استجابة", "المفتاح بيلف على الفاضي", "مكلبشة",
       "مش عايزة تدور خالص", "مبتدورش", "مابتدورش", "مش بتدور",
       "لا يدور", "لا تدور", "المحرك لا يدور", "لا يعمل",
       "no crank", "no response", "will not start", "wont start",
       "does not start", "car will not start", "dead car"),
    _s("slow_crank", "المارش بيدور ببطء", "slow cranking",
       "المرش بيدور ببطء", "بتدور بتقل", "الدوران تقيل", "slow crank",
       "cranking slowly"),
    _s("battery_drains", "البطارية بتفضى بسرعة", "battery goes flat",
       "البطارية نامت", "البطارية بتنام", "مابتجمعش شحن", "الشحن بيهرب",
       "بتخلص قوام", "لازم آخد وصلة", "بتفضى بسرعة",
       "battery dies", "battery drains", "flat battery",
       "battery keeps dying", "battery goes flat", "dead battery"),
    _s("charge_warning_lamp", "لمبة البطارية/الشحن منورة",
       "battery warning lamp on",
       "لمبة البطارية قادت", "علامة البطارية", "لمبة الدينامو",
       "علامة شحن البطارية منورة", "battery light", "charging light"),
    _s("jump_start_needed", "محتاجة وصلة عشان تدور", "needs a jump start",
       "بآخد وصلة", "بوصّل من عربية تانية", "jump start", "boost"),

    # ---- cooling ------------------------------------------------------------
    _s("overheating", "الحرارة بتعلى", "overheating",
       "بتسخن", "الحرارة بترفع", "الحرارة بتعلى", "بتعلى", "سخونية",
       "الحرارة عالية", "بتسخن نار", "ارتفاع درجة الحرارة",
       "ارتفاع في درجة حرارة المحرك", "حرارة المحرك مرتفعة",
       "overheating", "running hot", "engine overheating",
       "car is overheating"),
    _s("temp_gauge_red", "مؤشر الحرارة في المنطقة الحمراء",
       "temperature gauge in the red",
       "المنطقة الحمرا", "المنطقة الحمراء", "الحرارة في الأحمر",
       "الحرارة دخلت الأحمر", "دخلت الأحمر", "دخل في المنطقة الحمراء",
       "الحرارة وصلت لآخر العداد", "لمبة السخونية قادت",
       "temperature red zone", "temp gauge in the red"),
    _s("boiling_over", "العربية غليت", "coolant boiling over",
       "غليت", "بتغلي", "جابت مية", "طلعت مية من الرادياتير",
       "boiling", "boiling over"),
    _s("coolant_loss", "مية التبريد بتنقص", "losing coolant",
       "مية الرادياتير بتنقص", "المياه بتنقص", "الكولنت بينقص",
       "losing coolant", "coolant loss"),
    _s("fan_not_working", "مروحة التبريد مش شغالة", "cooling fan not running",
       "المروحة مش ملاحقة", "مروحة التبريد مش بتلف", "cooling fan not working"),

    # ---- smoke & smells -----------------------------------------------------
    _s("black_smoke", "دخان أسود", "black smoke",
       "دخان أسود", "بتهبب", "هباب", "دخان أسود من الشكمان", "black smoke"),
    _s("blue_smoke", "دخان أزرق", "blue smoke",
       "دخنة زرقاء", "بتاكل زيت وبتدخن", "blue smoke", "burning oil"),
    _s("white_smoke", "دخان أبيض", "white smoke",
       "دخان أبيض", "دخنة بيضا", "white smoke"),
    _s("smoke_from_bonnet", "دخان من تحت الكبوت", "smoke from under the bonnet",
       "دخان من الكبوت", "دخان طالع من الكبوت", "smoke from bonnet"),
    _s("burning_smell", "ريحة شياط أو حريق", "burning smell",
       "ريحة شياط", "ريحة حريق", "ريحة غريبة", "شياط",
       "burning smell", "smell of burning"),
    _s("fuel_smell", "ريحة بنزين", "fuel smell",
       "ريحة بنزين", "بنزين بيهرب", "ريحة بنزين قوية", "fuel smell", "smell of petrol", "petrol smell",
       "smell of fuel", "gasoline smell"),

    # ---- electrical & lighting ---------------------------------------------
    _s("lights_flicker", "الإضاءة بترعش", "lights flickering",
       "بترعش", "بتعشق", "بتنور وتطفي", "بتسقط إضاءة", "بترقص",
       "flickering", "lights flicker", "dimming"),
    _s("dash_lights_unstable", "إضاءة التابلوه مش مستقرة",
       "dashboard lighting unstable",
       "التابلوه بيعشق", "العدادات بتلعب", "التابلوه يظلم", "الكهرباء مهيسة",
       "dashboard flicker"),
    _s("check_engine_lamp", "لمبة فحص المحرك منورة", "check engine light on",
       "لمبة التشيك", "تشيك إنجن", "لمبة الأعطال", "علامة الموتور الصفراء",
       "علامة فحص المحرك", "check engine", "engine light", "mil"),
    _s("window_dead", "الزجاج الكهربائي مش شغال", "power window dead",
       "الشبابيك مابتنطقش", "الكهرباء مابتصلش", "زرار الإزاز مش شغال",
       "الشبابيك قفشت", "power window not working", "window not working",
       "electric window dead", "الشباك مش بيتحرك", "الشباك واقف",
       "الإزاز مش بيتحرك"),
    _s("window_slow_or_stuck", "الزجاج بطيء أو معلق", "window slow or stuck",
       "بيتحرك ببطء", "بيعلق", "بيطلع حتة", "علق مفتوح", "ساقط جوه الباب",
       "window slow", "window stuck"),

    # ---- brakes -------------------------------------------------------------
    _s("brake_squeal", "الفرامل بتصفر", "brake squeal",
       "بتصفر", "تزييق", "صفارة", "صريخ", "بتزأر", "تصفير",
       "صرير", "صوت صرير", "brake squeal", "squealing brakes", "brakes squeak",
       "squeaky brakes", "brakes making noise"),
    _s("brake_grinding", "صوت حكة حديد في الفرامل", "brake grinding",
       "حكة حديد في حديد", "كشط حديد", "خروشة", "صوت كشط",
       "grinding", "metal on metal"),
    _s("brake_pedal_soft", "دواسة الفرامل طرية", "soft brake pedal",
       "الدواسة طرية", "بتنزل للأخر", "زي السفنج", "بتغرق", "مفيهاش عصب",
       "بتبلع لتحت", "الفرامل هربت", "soft pedal", "spongy pedal", "brake pedal goes to the floor",
       "pedal sinks", "no brake pressure"),
    _s("brake_pedal_hard", "دواسة الفرامل محجرة", "hard brake pedal",
       "الدواسة متحجرة", "ناشفة", "زي الحيطة", "محجرة", "قفشت",
       "hard pedal", "stiff pedal"),
    _s("brake_judder", "رجرجة مع الفرملة", "brake judder",
       "رجرجة", "غربلة", "بترعش", "رعشة", "بتهتز", "تنطيط", "بترج",
       "judder", "brake vibration", "shudder"),
    _s("brake_clunk", "خبط أو تكتكة في الفرامل", "brake clunk or rattle",
       "بتخبط", "تكتكة", "كركبة", "ونة", "brake clunk", "rattle"),
    _s("brake_pull", "العربية بتسحب لجنب مع الفرملة", "car pulls when braking",
       "الطارة تلعب يمين وشمال", "بتسحب لجنب", "brake pull", "pulling"),

    # ---- transmission & clutch ---------------------------------------------
    _s("hard_shift", "النقل تقيل", "hard gear shift",
       "العصاية تقيلة", "محجرة", "بتعشق بصعوبة", "عاصي", "بعافر",
       "الفتيس محجر", "hard to shift", "notchy"),
    _s("gear_grinding", "التروس بتقرمش", "gear grinding",
       "بيقرمش تروس", "بيقرقش", "التروس بتجرح", "حكة حديد", "بيعض",
       "بتقرمش", "بتقرقش", "بتجرح", "بتخبط في بعضها",
       "grinding gears", "crunching"),
    _s("clutch_slipping", "الدبرياج بيزحلق", "clutch slipping",
       "بتزحلق", "بيزحلق", "بيتزحلق", "مش محمل على الموتور",
       "بيفوت ومبتسحبش", "بيفلت", "clutch slip", "slipping", "transmission slipping",
       "gearbox slipping", "revs but no speed"),
    _s("auto_delayed_shift", "الفتيس بيتأخر في النقل", "delayed gear change",
       "بيتأخر في النقلات", "بياخد وقت", "بيطول عشان ينقل", "النقلة معلقة",
       "تأخير في الاستجابة", "يتأخر في نقل السرعات", "تأخر في النقل",
       "delayed shift", "slow to change"),
    _s("auto_harsh_shift", "نقلة قاسية", "harsh gear change",
       "خبط في النقل", "عضة", "قفشة", "بتخبط في بعضها",
       "harsh shift", "hard shift bang"),
    _s("transmission_overheat", "حرارة الفتيس عالية", "transmission overheating",
       "الفتيس بيسخن", "لمبة حرارة الفتيس", "حرارة الفتيس رافعة",
       "transmission overheating"),

    # ---- steering / chassis -------------------------------------------------
    _s("heavy_steering", "الدركسيون تقيل", "heavy steering",
       "الدركسيون تقل", "الدركسيون تقيل", "الدريكسيون تقيل", "الدريكسيون تقل",
       "الطارة تقلت", "فصلت باور", "heavy steering", "steering hard"),
    _s("steering_wander", "الطارة بتلعب", "steering play or wander",
       "الطارة تلعب في إيدي", "الدركسيون بيحدف", "steering play"),
    _s("wheel_vibration", "رعشة في العجل", "wheel vibration",
       "رعشة في العجل", "تنطيط في العجل", "wheel vibration", "wobble"),
    _s("bearing_noise", "ونة أو زنة من العجل", "wheel bearing noise",
       "في ونة", "في زنة", "صوت ونة", "humming", "wheel bearing noise"),
)

CONCEPT_BY_KEY: dict[str, SymptomConcept] = {c.key: c for c in SYMPTOM_CONCEPTS}
CONCEPT_KEYS: frozenset[str] = frozenset(CONCEPT_BY_KEY)


# --------------------------------------------------------------------------
# Transcription-robust part aliases
# --------------------------------------------------------------------------
#: Component -> spellings a speech-to-text layer or a typing user may produce.
#: Listed explicitly; no edit-distance matching, which would happily map
#: "مارش" onto "مرشدير" (reverse gear) and "بوجيه" onto "بوجي".
PART_ALIASES: dict[str, tuple[str, ...]] = {
    "spark_plugs": ("بوجيه", "بوجيهات", "البوجيه", "البوجيهات", "بوجيهات العربية",
                    "شمعات", "شمعات الاحتراق", "شمعة الإشعال",
                    "spark plug", "spark plugs", "plugs"),
    "ignition_coil": ("كويل", "كويلات", "الكويل", "بوبينة", "بوبينه", "موبينة",
                      "موبينه", "الموبينة", "ignition coil", "coil"),
    "timing_belt": ("كاتينة", "كتينة", "الكاتينة", "سير كاتينة", "سير الكاتينة",
                    "تايمن", "التايمن", "timing belt", "timing chain"),
    "alternator": ("دينامو", "الدينامو", "دينمو", "الدينمو", "دنيمو",
                   "alternator", "dynamo"),
    "starter": ("مارش", "المارش", "مرش", "المرش", "سلف", "السلف",
                "starter", "starter motor"),
    "battery": ("بطارية", "البطارية", "بطاريه", "battery"),
    "radiator": ("رادياتير", "الرادياتير", "ردياتير", "الردياتير", "radiator"),
    "thermostat": ("ترموستات", "الترموستات", "طرموستات", "thermostat"),
    "water_pump": ("طلمبة المياه", "طرمبة المياه", "طلمبة الميه", "water pump"),
    "fuel_pump": ("طلمبة البنزين", "طرمبة البنزين", "طلمبه البنزين",
                  "fuel pump"),
    "injectors": ("بخاخات", "البخاخات", "رشاشات", "حاقن", "injector",
                  "injectors"),
    "maf_sensor": ("حساس الهوا", "حساس الهواء", "ماف", "maf", "mass air flow"),
    "map_sensor": ("حساس الضغط", "ماب", "map", "map sensor"),
    "oxygen_sensor": ("حساس الأكسجين", "حساس الاوكسجين", "بوجية الأكسجين",
                      "o2 sensor", "oxygen sensor", "lambda"),
    "brake_pads": ("تيل", "التيل", "تيل الفرامل", "brake pad", "brake pads"),
    "brake_discs": ("طنابير", "الطنابير", "طنبورة", "هوبات", "ديسك الفرامل",
                    "brake disc", "rotor", "rotors"),
    "brake_fluid": ("زيت الفرامل", "الباكم", "باكم", "brake fluid"),
    "clutch": ("دبرياج", "الدبرياج", "ديسك", "طقم الدبرياج", "clutch"),
    "transmission": ("فتيس", "الفتيس", "جير", "الجير", "ناقل الحركة",
                     "gearbox", "transmission"),
    "power_steering": ("باور", "الباور", "دركسيون", "دريكسيون", "الطارة",
                       "power steering", "steering"),
    "window_motor": ("مكنة الإزاز", "موتور الإزاز", "مكنة الازاز",
                     "window motor", "window regulator"),
    "catalytic_converter": ("علبة البيئة", "الشكمان", "المحول الحفاز",
                            "catalytic converter", "cat"),
    "abs": ("إيه بي إس", "ابس", "abs"),
}

#: Reverse index built once: normalized alias -> component key.
_ALIAS_INDEX: dict[str, str] = {}
for _component, _aliases in PART_ALIASES.items():
    for _alias in _aliases:
        _ALIAS_INDEX.setdefault(_norm(_alias), _component)


def resolve_part(text: str) -> str:
    """Exact (normalized) alias lookup. Returns ``""`` when unknown."""
    return _ALIAS_INDEX.get(_norm(text), "")


# --------------------------------------------------------------------------
# Concept detection
# --------------------------------------------------------------------------
_CONCEPT_PATTERNS: list[tuple[str, list[re.Pattern[str]]]] = [
    (c.key, [re.compile(_synonym_pattern(p)) for p in c.phrases])
    for c in SYMPTOM_CONCEPTS
]

_PART_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (component, re.compile(_synonym_pattern(alias)))
    for component, aliases in PART_ALIASES.items()
    for alias in aliases
]


def detect_concepts(text: object) -> list[str]:
    """Concept keys present in a free-text symptom description, sorted."""
    key = _norm(str(text or ""))
    if not key:
        return []
    return sorted(
        concept
        for concept, patterns in _CONCEPT_PATTERNS
        if any(p.search(key) for p in patterns)
    )


def detect_parts(text: object) -> list[str]:
    """Component keys named in the text, sorted and de-duplicated."""
    key = _norm(str(text or ""))
    if not key:
        return []
    return sorted({c for c, pattern in _PART_PATTERNS if pattern.search(key)})


def concept_phrases(concept_key: str) -> tuple[str, ...]:
    concept = CONCEPT_BY_KEY.get(concept_key)
    return concept.phrases if concept else ()


def build_alias_groups() -> dict[str, list[str]]:
    """Alias export: concept key -> surface phrases, plus part spellings.

    Part groups are prefixed ``part:`` so a consumer can tell a *symptom*
    concept from a *component* name without a second lookup.
    """
    groups: dict[str, list[str]] = {
        c.key: list(c.phrases) for c in SYMPTOM_CONCEPTS
    }
    for component, aliases in PART_ALIASES.items():
        groups[f"part:{component}"] = list(aliases)
    return dict(sorted(groups.items()))
