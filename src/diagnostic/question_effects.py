"""What each answer means for the differential.

Phase 2 questions already declare *which causes they discriminate between*.
This module adds the missing half: which way each answer pushes.

The adjustments are ordinal labels (``strongly_support`` … ``exclude``), not
probabilities, and they map to the integers in ``config.ScoringConfig``. No
number here claims to be a real-world likelihood — Phase 1 exists precisely
because that kind of fabricated precision is dangerous.

Answers are parsed into a small closed set of values rather than free text, so
the same evidence can be replayed, tested and traced.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from src.data_quality.ontology import _synonym_pattern  # noqa: PLC2701
from src.knowledge.question_bank import QUESTION_BY_ID

from .normalizer import normalize_user_input

# --------------------------------------------------------------------------
# Answer parsing
# --------------------------------------------------------------------------
YES = "yes"
NO = "no"
UNKNOWN = "unknown"

_YES_CUES = ("اه", "ايوه", "أيوه", "ايوة", "نعم", "اكيد", "أكيد", "طبعا",
             "صح", "مظبوط", "بالظبط", "yes", "yeah", "yep", "sure",
             "correct", "true")
_NO_CUES = ("لا", "لأ", "لاء", "مش", "ابدا", "أبدا", "خالص لا", "no", "nope",
            "not", "never", "false")
_UNKNOWN_CUES = ("مش عارف", "معرفش", "مش متأكد", "ماعرفش", "مش فاكر",
                 "i don't know", "dont know", "not sure", "unsure", "maybe")

_YES = [re.compile(_synonym_pattern(c)) for c in _YES_CUES]
_NO = [re.compile(_synonym_pattern(c)) for c in _NO_CUES]
_UNKNOWN_P = [re.compile(_synonym_pattern(c)) for c in _UNKNOWN_CUES]


@dataclass(frozen=True)
class AnswerOption:
    """One recognised answer to a question."""

    value: str
    label_ar: str
    cues: tuple[str, ...] = ()
    strongly_support: tuple[str, ...] = ()
    support: tuple[str, ...] = ()
    weaken: tuple[str, ...] = ()
    strongly_weaken: tuple[str, ...] = ()
    exclude: tuple[str, ...] = ()
    #: Feature value recorded in the evidence log.
    feature_value: object = None


@dataclass(frozen=True)
class QuestionEffects:
    question_id: str
    feature: str
    options: tuple[AnswerOption, ...]
    #: Free-text questions (make/model) collect context, not cause evidence.
    collects_context: str = ""

    @property
    def option_labels(self) -> list[str]:
        return [o.label_ar for o in self.options if o.label_ar]


def _o(value, label, cues=(), **effects) -> AnswerOption:
    return AnswerOption(
        value=value,
        label_ar=label,
        cues=tuple(cues),
        strongly_support=tuple(effects.get("strongly_support", ())),
        support=tuple(effects.get("support", ())),
        weaken=tuple(effects.get("weaken", ())),
        strongly_weaken=tuple(effects.get("strongly_weaken", ())),
        exclude=tuple(effects.get("exclude", ())),
        feature_value=effects.get("feature_value", value),
    )


def _yn(qid, feature, *, yes=None, no=None) -> QuestionEffects:
    """Binary question. ``yes``/``no`` may carry extra ``cues`` of their own.

    Egyptian answers are often descriptive rather than affirmative — the reply
    to "do the dash lights hold?" is "الأنوار بتضعف", a clear no with no
    negation particle anywhere in it.
    """
    yes = dict(yes or {})
    no = dict(no or {})
    yes_cues = _YES_CUES + tuple(yes.pop("cues", ()))
    no_cues = _NO_CUES + tuple(no.pop("cues", ()))
    return QuestionEffects(qid, feature, (
        _o(YES, "أه", yes_cues, feature_value=True, **yes),
        _o(NO, "لأ", no_cues, feature_value=False, **no),
        _o(UNKNOWN, "مش متأكد", _UNKNOWN_CUES, feature_value=None),
    ))


# --------------------------------------------------------------------------
# Effects
# --------------------------------------------------------------------------
EFFECTS: tuple[QuestionEffects, ...] = (
    # ---- starting: the highest-value split in the whole KB -----------------
    QuestionEffects("Q_START_CRANK_SOUND", "crank_sound", (
        _o("cranks", "المارش بيلف",
           ("بيلف", "بيدور", "بيدير", "بيلف عادي", "بيدور عادي", "بيلف كويس",
            "cranks", "turns over", "it turns"),
           strongly_support=("CAUSE_FUEL_PUMP", "CAUSE_SPARK_PLUGS",
                             "CAUSE_CRANK_SENSOR", "CAUSE_IGNITION_COIL"),
           strongly_weaken=("CAUSE_STARTER_MOTOR", "CAUSE_STARTER_SOLENOID"),
           weaken=("CAUSE_BATTERY_END_OF_LIFE",)),
        _o("click_only", "بيتك تكة بس",
           ("تكة", "تكتكة", "بيتك", "بتكتك", "بيكتك", "تكتك", "تكة واحدة",
            "click", "clicking", "just clicks"),
           strongly_support=("CAUSE_STARTER_SOLENOID",
                             "CAUSE_BATTERY_END_OF_LIFE",
                             "CAUSE_BATTERY_TERMINALS"),
           weaken=("CAUSE_IGNITION_SWITCH",)),
        _o("silent", "مفيش صوت خالص",
           ("مفيش صوت", "سكوت", "مفيش حاجة", "مبينطقش", "مفيش أي حاجة",
            "silent", "nothing", "no sound", "no noise"),
           strongly_support=("CAUSE_IGNITION_SWITCH",
                             "CAUSE_NEUTRAL_SAFETY_SWITCH",
                             "CAUSE_BATTERY_END_OF_LIFE"),
           weaken=("CAUSE_STARTER_MOTOR",)),
    )),
    _yn("Q_START_DASH_LIGHTS", "dash_lights_hold",
        yes={"cues": ("بتنور طبيعي", "طبيعي", "عادي", "بتنور عادي", "ثابتة",
                      "normal", "stay bright"),
             "support": ("CAUSE_STARTER_MOTOR", "CAUSE_STARTER_SOLENOID",
                         "CAUSE_IGNITION_SWITCH"),
             "weaken": ("CAUSE_BATTERY_END_OF_LIFE",)},
        no={"cues": ("بتضعف", "بتخفت", "بتقل", "بتنطفي", "ضعيفة", "ضعيفه",
                     "dim", "dims", "weak"),
            "strongly_support": ("CAUSE_BATTERY_END_OF_LIFE",
                                 "CAUSE_BATTERY_TERMINALS"),
            "weaken": ("CAUSE_STARTER_MOTOR",)}),
    _yn("Q_START_JUMP_WORKS", "starts_on_jump",
        yes={"cues": ("بتدور بوصلة", "بوصلة", "بالوصلة", "بتشتغل بوصلة",
                      "with a jump", "jump works"),
             "strongly_support": ("CAUSE_BATTERY_END_OF_LIFE",
                                  "CAUSE_BATTERY_TERMINALS"),
             "strongly_weaken": ("CAUSE_STARTER_MOTOR",
                                 "CAUSE_IGNITION_SWITCH")},
        no={"support": ("CAUSE_STARTER_MOTOR", "CAUSE_IGNITION_SWITCH"),
            "weaken": ("CAUSE_BATTERY_END_OF_LIFE",)}),
    _yn("Q_START_INTERMITTENT", "intermittent",
        yes={"support": ("CAUSE_BATTERY_TERMINALS", "CAUSE_IGNITION_SWITCH",
                         "CAUSE_STARTER_SOLENOID")},
        no={"support": ("CAUSE_BATTERY_END_OF_LIFE", "CAUSE_STARTER_MOTOR")}),
    _yn("Q_START_GEAR_POSITION", "starts_in_other_gear",
        yes={"strongly_support": ("CAUSE_NEUTRAL_SAFETY_SWITCH",),
             "strongly_weaken": ("CAUSE_STARTER_MOTOR",
                                 "CAUSE_BATTERY_END_OF_LIFE")},
        no={"weaken": ("CAUSE_NEUTRAL_SAFETY_SWITCH",)}),
    _yn("Q_START_FUEL_PRIME_SOUND", "fuel_pump_primes",
        yes={"weaken": ("CAUSE_FUEL_PUMP",)},
        no={"strongly_support": ("CAUSE_FUEL_PUMP", "CAUSE_RELAY")}),
    _yn("Q_START_FUEL_LEVEL", "has_fuel",
        yes={}, no={"strongly_weaken": ("CAUSE_FUEL_PUMP",)}),
    _yn("Q_START_IMMOBILIZER_LAMP", "immobilizer_flashing",
        yes={"strongly_support": ("CAUSE_IMMOBILIZER",)},
        no={"weaken": ("CAUSE_IMMOBILIZER",)}),

    # ---- battery / charging ------------------------------------------------
    QuestionEffects("Q_BAT_AGE", "battery_age", (
        _o("old", "أكتر من 3 سنين",
           ("3 سنين", "اربع سنين", "أربع سنين", "خمس سنين", "قديمة", "قديمه",
            "old", "years"),
           strongly_support=("CAUSE_BATTERY_END_OF_LIFE",),
           weaken=("CAUSE_PARASITIC_DRAW",)),
        _o("new", "جديدة",
           ("جديدة", "جديده", "قريب", "من شهر", "new", "recent"),
           strongly_support=("CAUSE_PARASITIC_DRAW", "CAUSE_ALTERNATOR"),
           strongly_weaken=("CAUSE_BATTERY_END_OF_LIFE",)),
        _o(UNKNOWN, "مش عارف", _UNKNOWN_CUES),
    )),
    QuestionEffects("Q_BAT_DRAIN_TIMING", "drain_speed", (
        _o("overnight", "بين يوم وليلة",
           ("يوم وليلة", "بليل", "الصبح", "overnight", "one night"),
           strongly_support=("CAUSE_PARASITIC_DRAW",)),
        _o("days", "بعد كام يوم",
           ("كام يوم", "يومين", "تلات ايام", "days", "few days"),
           support=("CAUSE_BATTERY_END_OF_LIFE", "CAUSE_SHORT_TRIP_USAGE"),
           weaken=("CAUSE_PARASITIC_DRAW",)),
        _o(UNKNOWN, "مش عارف", _UNKNOWN_CUES),
    )),
    _yn("Q_BAT_ACCESSORIES", "aftermarket_accessories",
        yes={"cues": ("صوتيات", "إنذار", "انذار", "كاميرات", "مركب"),
             "strongly_support": ("CAUSE_PARASITIC_DRAW",)},
        no={"weaken": ("CAUSE_PARASITIC_DRAW",)}),
    _yn("Q_BAT_TRIP_LENGTH", "short_trips",
        yes={"support": ("CAUSE_SHORT_TRIP_USAGE",)},
        no={"weaken": ("CAUSE_SHORT_TRIP_USAGE",)}),
    QuestionEffects("Q_CHG_LAMP_BEHAVIOUR", "charge_lamp_behaviour", (
        _o("steady", "ثابتة منورة",
           ("ثابتة", "ثابته", "منورة طول الوقت", "steady", "constant"),
           support=("CAUSE_ALTERNATOR", "CAUSE_VOLTAGE_REGULATOR")),
        _o("flickers", "بتنور وتطفي",
           ("بتنور وتطفي", "بترعش", "مع دوسة البنزين", "flickers", "flashing"),
           strongly_support=("CAUSE_ACCESSORY_BELT",),
           support=("CAUSE_ALTERNATOR",)),
        _o(UNKNOWN, "مش متأكد", _UNKNOWN_CUES),
    )),
    _yn("Q_CHG_STEERING_HEAVY", "steering_heavy_with_lamp",
        yes={"cues": ("تقل", "تقيل", "اتقل"),
             "strongly_support": ("CAUSE_ACCESSORY_BELT",),
             "weaken": ("CAUSE_ALTERNATOR",)},
        no={"cues": ("عادي", "طبيعي", "مش تقيل"),
            "weaken": ("CAUSE_ACCESSORY_BELT",)}),
    _yn("Q_CHG_BELT_NOISE", "belt_noise_before",
        yes={"cues": ("صفير", "سمعت صفير", "ضربة"),
             "strongly_support": ("CAUSE_ACCESSORY_BELT",)},
        no={"cues": ("مسمعتش", "مفيش صوت"),
            "weaken": ("CAUSE_ACCESSORY_BELT",)}),

    # ---- engine performance -------------------------------------------------
    QuestionEffects("Q_ENG_WHEN_MISFIRE", "misfire_temperature", (
        _o("cold", "والعربية باردة",
           ("باردة", "بارده", "الصبح", "cold", "when cold"),
           support=("CAUSE_MAF_SENSOR", "CAUSE_VACUUM_LEAK",
                    "CAUSE_SPARK_PLUGS")),
        _o("hot", "بعد ما تسخن",
           ("سخنة", "سخنه", "بعد ما تسخن", "hot", "when hot", "warm"),
           strongly_support=("CAUSE_IGNITION_COIL",),
           weaken=("CAUSE_VACUUM_LEAK",)),
        _o("both", "في الحالتين",
           ("الحالتين", "الاتنين", "دايما", "both", "always"),
           support=("CAUSE_SPARK_PLUGS", "CAUSE_FUEL_INJECTOR")),
    )),
    _yn("Q_ENG_UNDER_LOAD", "worse_under_load",
        yes={"cues": ("مع دوسة البنزين", "لما أدوس بنزين", "تحت الحمل",
                      "طالع عقبة", "بتزيد"),
             "strongly_support": ("CAUSE_SPARK_PLUGS", "CAUSE_IGNITION_COIL"),
             "support": ("CAUSE_FUEL_PUMP", "CAUSE_FUEL_FILTER")},
        no={"weaken": ("CAUSE_IGNITION_COIL", "CAUSE_FUEL_PUMP"),
            "support": ("CAUSE_VACUUM_LEAK", "CAUSE_IDLE_AIR_CONTROL")}),
    _yn("Q_ENG_FUEL_CONSUMPTION", "fuel_consumption_up",
        yes={"support": ("CAUSE_OXYGEN_SENSOR", "CAUSE_MAF_SENSOR",
                         "CAUSE_FUEL_INJECTOR")},
        no={"weaken": ("CAUSE_OXYGEN_SENSOR",)}),
    _yn("Q_ENG_AFTER_REFUEL", "started_after_refuel",
        yes={"cues": ("بعد آخر تعبئة", "بعد ما فولت", "بعد التعبئة"),
             "strongly_support": ("CAUSE_EVAP_FUEL_CAP",
                                  "CAUSE_POOR_FUEL_QUALITY")},
        no={"weaken": ("CAUSE_EVAP_FUEL_CAP", "CAUSE_POOR_FUEL_QUALITY")}),
    QuestionEffects("Q_ENG_LAST_SERVICE", "service_overdue", (
        _o("overdue", "بقالها كتير",
           ("بقالها", "من زمان", "مش فاكر", "معملتش", "overdue", "long time"),
           strongly_support=("CAUSE_SPARK_PLUGS", "CAUSE_AIR_FILTER",
                             "CAUSE_FUEL_FILTER")),
        _o("recent", "قريب",
           ("قريب", "من شهر", "جديدة", "recently", "just did"),
           strongly_weaken=("CAUSE_SPARK_PLUGS", "CAUSE_AIR_FILTER")),
        _o(UNKNOWN, "مش عارف", _UNKNOWN_CUES),
    )),
    QuestionEffects("Q_ENG_STALL_CONTEXT", "stall_context", (
        _o("idle", "وأنا واقف",
           ("واقف", "واقفة", "السلانسيه", "الزحمة", "idle", "stopped"),
           strongly_support=("CAUSE_IDLE_AIR_CONTROL", "CAUSE_THROTTLE_BODY",
                             "CAUSE_VACUUM_LEAK"),
           weaken=("CAUSE_CRANK_SENSOR",)),
        _o("driving", "وأنا ماشي",
           ("ماشي", "سايق", "على السريع", "driving", "moving"),
           strongly_support=("CAUSE_CRANK_SENSOR", "CAUSE_FUEL_PUMP"),
           weaken=("CAUSE_IDLE_AIR_CONTROL", "CAUSE_THROTTLE_BODY")),
    )),
    _yn("Q_ENG_RESTART_AFTER_STALL", "needs_cooldown",
        yes={"cues": ("لازم أستنى", "بستنى", "استنى شوية", "لازم تبرد"),
             "strongly_support": ("CAUSE_CRANK_SENSOR",),
             "support": ("CAUSE_FUEL_PUMP",)},
        no={"weaken": ("CAUSE_CRANK_SENSOR",)}),
    _yn("Q_ENG_AC_ON", "worse_with_ac",
        yes={"cues": ("مع التكييف", "لما أشغل التكييف", "التكييف"),
             "strongly_support": ("CAUSE_IDLE_AIR_CONTROL",
                                  "CAUSE_AC_COMPRESSOR_LOAD"),
             "support": ("CAUSE_THROTTLE_BODY",)},
        no={"weaken": ("CAUSE_AC_COMPRESSOR_LOAD",)}),
    _yn("Q_ENG_VIBRATION_AT_REST", "vibration_drops_in_neutral",
        yes={"strongly_support": ("CAUSE_ENGINE_MOUNTS",),
             "weaken": ("CAUSE_SPARK_PLUGS",)},
        no={"weaken": ("CAUSE_ENGINE_MOUNTS",)}),
    _yn("Q_ENG_OIL_LEVEL", "oil_level_ok",
        yes={"weaken": ("CAUSE_ENGINE_OIL_LEVEL",)},
        no={"strongly_support": ("CAUSE_ENGINE_OIL_LEVEL",)}),

    # ---- cooling -------------------------------------------------------------
    QuestionEffects("Q_COOL_WHEN_HOT", "overheat_context", (
        _o("traffic", "في الزحمة بس",
           ("الزحمة", "الزحمه", "واقف", "traffic", "idling", "stationary"),
           strongly_support=("CAUSE_COOLING_FAN", "CAUSE_FAN_RELAY_FUSE"),
           weaken=("CAUSE_THERMOSTAT", "CAUSE_WATER_PUMP")),
        _o("highway", "حتى على الطريق",
           ("على الطريق", "السريع", "وانا ماشي", "highway", "at speed"),
           strongly_support=("CAUSE_THERMOSTAT", "CAUSE_WATER_PUMP",
                             "CAUSE_COOLANT_LOW"),
           weaken=("CAUSE_COOLING_FAN",)),
    )),
    _yn("Q_COOL_FAN_RUNS", "fan_runs",
        yes={"cues": ("بتلف", "بتشتغل", "شغالة", "بتدور"),
             "strongly_weaken": ("CAUSE_COOLING_FAN", "CAUSE_FAN_RELAY_FUSE")},
        no={"cues": ("مش بتلف", "مابتلفش", "مش شغالة", "مش بتشتغل",
                     "مش ملاحقة"),
            "strongly_support": ("CAUSE_COOLING_FAN",
                                 "CAUSE_FAN_RELAY_FUSE")}),
    _yn("Q_COOL_LEVEL_DROPS", "coolant_dropping",
        yes={"cues": ("بتنقص", "بينقص", "بزوّد", "بزود مياه", "ناقصة"),
             "strongly_support": ("CAUSE_COOLANT_LEAK", "CAUSE_HOSE_LEAK",
                                  "CAUSE_HEAD_GASKET")},
        no={"cues": ("مش بتنقص", "مابتنقصش", "ثابتة", "المياه كاملة"),
            "weaken": ("CAUSE_COOLANT_LEAK", "CAUSE_HEAD_GASKET")}),
    _yn("Q_COOL_VISIBLE_LEAK", "visible_leak",
        yes={"cues": ("في نقط", "بتنقط", "في تسريب", "نقط تحت العربية"),
             "strongly_support": ("CAUSE_COOLANT_LEAK", "CAUSE_HOSE_LEAK"),
             "weaken": ("CAUSE_HEAD_GASKET",)},
        no={"support": ("CAUSE_HEAD_GASKET",)}),
    _yn("Q_COOL_WHITE_SMOKE", "white_smoke_present",
        yes={"strongly_support": ("CAUSE_HEAD_GASKET",)},
        no={"weaken": ("CAUSE_HEAD_GASKET",)}),
    _yn("Q_COOL_HEATER_OUTPUT", "heater_hot",
        yes={"weaken": ("CAUSE_COOLANT_LOW", "CAUSE_AIR_IN_COOLING")},
        no={"strongly_support": ("CAUSE_COOLANT_LOW",
                                 "CAUSE_AIR_IN_COOLING")}),
    _yn("Q_COOL_WARMUP_SPEED", "heats_fast_from_cold",
        yes={"strongly_support": ("CAUSE_THERMOSTAT",)},
        no={"weaken": ("CAUSE_THERMOSTAT",)}),

    # ---- smoke ---------------------------------------------------------------
    QuestionEffects("Q_SMOKE_COLOUR", "smoke_colour", (
        _o("white", "أبيض",
           ("ابيض", "أبيض", "بيضا", "white"),
           strongly_support=("CAUSE_HEAD_GASKET",),
           strongly_weaken=("CAUSE_AIR_FILTER", "CAUSE_FUEL_INJECTOR")),
        _o("blue", "أزرق",
           ("ازرق", "أزرق", "زرقا", "blue"),
           strongly_support=("CAUSE_VALVE_STEM_SEALS", "CAUSE_PISTON_RINGS"),
           strongly_weaken=("CAUSE_HEAD_GASKET", "CAUSE_AIR_FILTER")),
        _o("black", "أسود",
           ("اسود", "أسود", "هباب", "black"),
           strongly_support=("CAUSE_AIR_FILTER", "CAUSE_FUEL_INJECTOR",
                             "CAUSE_MAF_SENSOR"),
           strongly_weaken=("CAUSE_HEAD_GASKET", "CAUSE_VALVE_STEM_SEALS")),
    )),
    QuestionEffects("Q_SMOKE_WHEN", "smoke_timing", (
        _o("cold_start", "أول التشغيل بس",
           ("اول التشغيل", "الصبح بس", "اول ما ادور", "cold start", "at start"),
           strongly_support=("CAUSE_VALVE_STEM_SEALS",
                             "CAUSE_COLD_START_CONDENSATION"),
           weaken=("CAUSE_PISTON_RINGS",)),
        _o("always", "طول الوقت",
           ("طول الوقت", "دايما", "كل الوقت", "always", "all the time"),
           strongly_support=("CAUSE_PISTON_RINGS", "CAUSE_HEAD_GASKET"),
           strongly_weaken=("CAUSE_COLD_START_CONDENSATION",)),
    )),
    _yn("Q_SMOKE_OIL_CONSUMPTION", "burns_oil",
        yes={"cues": ("بزوّد زيت", "بزود زيت", "بياكل زيت", "الزيت بينقص"),
             "strongly_support": ("CAUSE_PISTON_RINGS",
                                  "CAUSE_VALVE_STEM_SEALS")},
        no={"weaken": ("CAUSE_PISTON_RINGS",)}),

    # ---- electrical ----------------------------------------------------------
    _yn("Q_ELE_FLICKER_WITH_RPM", "flicker_follows_rpm",
        yes={"strongly_support": ("CAUSE_ALTERNATOR",
                                  "CAUSE_VOLTAGE_REGULATOR",
                                  "CAUSE_ACCESSORY_BELT")},
        no={"weaken": ("CAUSE_ALTERNATOR",)}),
    _yn("Q_ELE_FLICKER_WITH_LOAD", "flicker_with_load",
        yes={"strongly_support": ("CAUSE_ALTERNATOR", "CAUSE_GROUND_STRAP",
                                  "CAUSE_BATTERY_TERMINALS")},
        no={"weaken": ("CAUSE_GROUND_STRAP",)}),
    QuestionEffects("Q_ELE_SCOPE", "electrical_scope", (
        _o("all", "في كل الأنوار",
           ("كلها", "كل الانوار", "كل حاجة", "all", "everything"),
           strongly_support=("CAUSE_ALTERNATOR", "CAUSE_GROUND_STRAP",
                             "CAUSE_BATTERY_TERMINALS"),
           strongly_weaken=("CAUSE_BULB_FAILURE",)),
        _o("one", "في لمبة واحدة",
           ("واحدة", "واحده", "لمبة بس", "one", "single"),
           strongly_support=("CAUSE_BULB_FAILURE", "CAUSE_WIRING_HARNESS"),
           strongly_weaken=("CAUSE_ALTERNATOR",)),
    )),
    _yn("Q_ELE_WITH_BUMPS", "worse_on_bumps",
        yes={"strongly_support": ("CAUSE_WIRING_HARNESS",
                                  "CAUSE_GROUND_STRAP")},
        no={"weaken": ("CAUSE_WIRING_HARNESS",)}),

    # ---- windows -------------------------------------------------------------
    QuestionEffects("Q_WIN_MOTOR_SOUND", "window_motor_sound", (
        _o("sound", "بسمع صوت",
           ("بسمع صوت", "زنة", "طقطقة", "sound", "noise", "hum"),
           strongly_support=("CAUSE_WINDOW_REGULATOR", "CAUSE_WINDOW_TRACK"),
           strongly_weaken=("CAUSE_FUSE", "CAUSE_WINDOW_SWITCH")),
        _o("silent", "سكوت تام",
           ("سكوت", "مفيش صوت", "silent", "nothing", "no sound"),
           strongly_support=("CAUSE_FUSE", "CAUSE_WINDOW_SWITCH",
                             "CAUSE_DOOR_HARNESS"),
           weaken=("CAUSE_WINDOW_REGULATOR",)),
    )),
    QuestionEffects("Q_WIN_SCOPE", "window_scope", (
        _o("all", "كلها",
           ("كلها", "كل الشبابيك", "all", "all of them"),
           strongly_support=("CAUSE_FUSE", "CAUSE_RELAY"),
           strongly_weaken=("CAUSE_WINDOW_MOTOR", "CAUSE_WINDOW_REGULATOR")),
        _o("one", "واحد بس",
           ("واحد بس", "واحد", "شباك واحد", "one", "just one", "only one"),
           strongly_support=("CAUSE_WINDOW_MOTOR", "CAUSE_WINDOW_REGULATOR",
                             "CAUSE_WINDOW_SWITCH", "CAUSE_DOOR_HARNESS"),
           strongly_weaken=("CAUSE_FUSE",)),
    )),
    _yn("Q_WIN_GLASS_POSITION", "glass_dropped_inside",
        yes={"strongly_support": ("CAUSE_WINDOW_REGULATOR",),
             "strongly_weaken": ("CAUSE_WINDOW_MOTOR",)},
        no={"support": ("CAUSE_WINDOW_MOTOR",)}),

    # ---- brakes --------------------------------------------------------------
    QuestionEffects("Q_SAFETY_BRAKING_EFFECTIVE", "braking_effective", (
        _o("effective", "لسه بتوقف كويس",
           ("كويس", "عادي", "طبيعي", "بتوقف", "fine", "normal", "still stops"),
           weaken=("CAUSE_BRAKE_FLUID_LEAK", "CAUSE_BRAKE_MASTER_CYLINDER")),
        _o("reduced", "ضعفت",
           ("ضعفت", "مش زي الاول", "اضعف", "weaker", "reduced", "not as good"),
           strongly_support=("CAUSE_BRAKE_PADS", "CAUSE_BRAKE_DISCS"),
           support=("CAUSE_BRAKE_FLUID_OLD",)),
        _o("failing", "مش ماسكة",
           ("مش ماسكة", "مش ماسكه", "مابتوقفش", "بتنزل للاخر", "no brakes",
            "not stopping"),
           strongly_support=("CAUSE_BRAKE_FLUID_LEAK",
                             "CAUSE_BRAKE_MASTER_CYLINDER",
                             "CAUSE_AIR_IN_BRAKES")),
    )),
    _yn("Q_BRK_FLUID_LEVEL", "brake_fluid_low",
        yes={"strongly_support": ("CAUSE_BRAKE_FLUID_LEAK",
                                  "CAUSE_BRAKE_HOSE"),
             "support": ("CAUSE_BRAKE_PADS",)},
        no={"weaken": ("CAUSE_BRAKE_FLUID_LEAK",),
            "support": ("CAUSE_BRAKE_MASTER_CYLINDER",)}),
    _yn("Q_BRK_PEDAL_SINKS_STANDING", "pedal_sinks_steady",
        yes={"strongly_support": ("CAUSE_BRAKE_MASTER_CYLINDER",),
             "support": ("CAUSE_BRAKE_FLUID_LEAK",)},
        no={"weaken": ("CAUSE_BRAKE_MASTER_CYLINDER",)}),
    _yn("Q_BRK_PUMP_RECOVERS", "recovers_on_pumping",
        yes={"strongly_support": ("CAUSE_AIR_IN_BRAKES",
                                  "CAUSE_BRAKE_FLUID_LEAK"),
             "weaken": ("CAUSE_BRAKE_BOOSTER",)},
        no={"support": ("CAUSE_BRAKE_BOOSTER",)}),
    _yn("Q_BRK_ENGINE_OFF_TEST", "pedal_drops_on_start",
        yes={"strongly_weaken": ("CAUSE_BRAKE_BOOSTER",)},
        no={"strongly_support": ("CAUSE_BRAKE_BOOSTER",
                                 "CAUSE_VACUUM_LEAK")}),
    QuestionEffects("Q_BRK_NOISE_TIMING", "brake_noise_timing", (
        _o("first_only", "أول دوسة الصبح بس",
           ("اول دوسة", "الصبح بس", "اول مرة", "first", "morning only"),
           weaken=("CAUSE_BRAKE_PADS",),
           support=("CAUSE_GLAZED_PADS",)),
        _o("every_time", "مع كل فرملة",
           ("كل فرملة", "كل مرة", "دايما", "every time", "always"),
           strongly_support=("CAUSE_BRAKE_PADS",
                             "CAUSE_BRAKE_WEAR_INDICATOR")),
    )),
    QuestionEffects("Q_BRK_VIBRATION_LOCATION", "vibration_location", (
        _o("pedal", "في الدواسة",
           ("الدواسة", "الدواسه", "رجلي", "pedal"),
           strongly_support=("CAUSE_BRAKE_DISCS",)),
        _o("wheel", "في الطارة",
           ("الطارة", "الطاره", "الدركسيون", "steering", "wheel"),
           strongly_support=("CAUSE_BRAKE_DISCS", "CAUSE_WHEEL_BEARING")),
        _o("body", "في جسم العربية",
           ("جسم العربية", "العربية كلها", "body", "whole car"),
           support=("CAUSE_SUSPENSION_WORN", "CAUSE_WHEEL_BALANCE")),
    )),
    _yn("Q_BRK_VIBRATION_WITHOUT_BRAKING", "vibrates_without_braking",
        yes={"cues": ("موجودة من غير فرملة", "حتى من غير فرملة"),
             "strongly_support": ("CAUSE_WHEEL_BALANCE",
                                  "CAUSE_WHEEL_BEARING",
                                  "CAUSE_TIRE_CONDITION"),
             "strongly_weaken": ("CAUSE_BRAKE_DISCS",)},
        no={"strongly_support": ("CAUSE_BRAKE_DISCS",)}),
    QuestionEffects("Q_BRK_PAD_AGE", "pads_age", (
        _o("old", "بقالها كتير",
           ("بقالها", "من زمان", "مش فاكر", "معرفش", "old", "long time"),
           strongly_support=("CAUSE_BRAKE_PADS", "CAUSE_BRAKE_DISCS")),
        _o("recent", "اتغير قريب",
           ("قريب", "جديد", "من شهر", "recent", "new"),
           weaken=("CAUSE_BRAKE_PADS",),
           support=("CAUSE_GLAZED_PADS", "CAUSE_BRAKE_HARDWARE")),
        _o(UNKNOWN, "مش عارف", _UNKNOWN_CUES),
    )),
    _yn("Q_BRK_WHEEL_HOT", "one_wheel_hot",
        yes={"strongly_support": ("CAUSE_BRAKE_CALIPER_SEIZED",)},
        no={"weaken": ("CAUSE_BRAKE_CALIPER_SEIZED",)}),
    _yn("Q_BRK_ABS_EMERGENCY", "pulses_only_in_emergency",
        yes={"strongly_weaken": ("CAUSE_ABS_FAULT", "CAUSE_BRAKE_DISCS")},
        no={"support": ("CAUSE_ABS_FAULT", "CAUSE_BRAKE_DISCS")}),

    # ---- transmission --------------------------------------------------------
    QuestionEffects("Q_VEHICLE_TRANSMISSION", "transmission_type", (
        _o("manual", "مانيوال",
           ("مانيوال", "عادي", "manual", "stick"),
           strongly_support=("CAUSE_CLUTCH_WORN", "CAUSE_CLUTCH_HYDRAULICS",
                             "CAUSE_SYNCHROS", "CAUSE_GEARBOX_OIL"),
           exclude=("CAUSE_ATF_LEVEL", "CAUSE_ATF_DEGRADED",
                    "CAUSE_SHIFT_SOLENOID", "CAUSE_VALVE_BODY",
                    "CAUSE_TORQUE_CONVERTER", "CAUSE_TRANS_CLUTCH_PACKS")),
        _o("automatic", "أوتوماتيك",
           ("اوتوماتيك", "أوتوماتيك", "automatic", "auto"),
           strongly_support=("CAUSE_ATF_LEVEL", "CAUSE_ATF_DEGRADED",
                             "CAUSE_SHIFT_SOLENOID"),
           exclude=("CAUSE_CLUTCH_WORN", "CAUSE_CLUTCH_HYDRAULICS",
                    "CAUSE_SYNCHROS", "CAUSE_CLUTCH_CABLE_ADJUST",
                    "CAUSE_RELEASE_BEARING")),
        _o(UNKNOWN, "مش عارف", _UNKNOWN_CUES),
    ), collects_context="transmission"),
    _yn("Q_TRN_RPM_VS_SPEED", "revs_without_speed",
        yes={"cues": ("بيعلى من غير سرعة", "بيعلى", "الموتور بيعلى",
                      "revs", "rpm goes up"),
             "strongly_support": ("CAUSE_CLUTCH_WORN",
                                  "CAUSE_TRANS_CLUTCH_PACKS",
                                  "CAUSE_TORQUE_CONVERTER")},
        no={"weaken": ("CAUSE_CLUTCH_WORN",)}),
    QuestionEffects("Q_TRN_FLUID_STATE", "trans_fluid_state", (
        _o("burnt", "ريحته شياط",
           ("شياط", "محروق", "غامق", "اسود", "burnt", "dark"),
           strongly_support=("CAUSE_ATF_DEGRADED",)),
        _o("low", "ناقص",
           ("ناقص", "قليل", "تحت العلامة", "low", "below"),
           strongly_support=("CAUSE_ATF_LEVEL", "CAUSE_GEARBOX_OIL")),
        _o("ok", "مظبوط",
           ("مظبوط", "كويس", "عادي", "fine", "normal", "ok"),
           weaken=("CAUSE_ATF_LEVEL", "CAUSE_ATF_DEGRADED")),
        _o(UNKNOWN, "مش عارف", _UNKNOWN_CUES),
    )),
    QuestionEffects("Q_TRN_COLD_OR_HOT", "trans_temperature", (
        _o("cold", "والعربية باردة",
           ("باردة", "الصبح", "cold"),
           strongly_support=("CAUSE_GEARBOX_OIL",),
           weaken=("CAUSE_TRANS_CLUTCH_PACKS",)),
        _o("hot", "بعد ما تسخن",
           ("سخنة", "بعد ما تسخن", "hot"),
           strongly_support=("CAUSE_TRANS_CLUTCH_PACKS", "CAUSE_ATF_DEGRADED")),
    )),
    QuestionEffects("Q_TRN_WHICH_GEAR", "affected_gears", (
        _o("one", "نقلة واحدة",
           ("نقلة واحدة", "غيار واحد", "التاني", "one gear", "second"),
           strongly_support=("CAUSE_SYNCHROS", "CAUSE_SHIFT_SOLENOID")),
        _o("all", "كل النقلات",
           ("كلها", "كل النقلات", "all gears", "everything"),
           strongly_support=("CAUSE_CLUTCH_HYDRAULICS", "CAUSE_ATF_LEVEL"),
           weaken=("CAUSE_SYNCHROS",)),
    )),
    _yn("Q_TRN_CLUTCH_BITE_POINT", "high_bite_point",
        yes={"cues": ("من فوق", "قريبة من فوق", "عالية"),
             "strongly_support": ("CAUSE_CLUTCH_WORN",)},
        no={"weaken": ("CAUSE_CLUTCH_WORN",)}),
    _yn("Q_TRN_CLUTCH_PEDAL_FEEL", "clutch_pedal_collapsed",
        yes={"strongly_support": ("CAUSE_CLUTCH_HYDRAULICS",),
             "weaken": ("CAUSE_CLUTCH_WORN",)},
        no={"weaken": ("CAUSE_CLUTCH_HYDRAULICS",)}),
    _yn("Q_TRN_ENGINE_OFF_SHIFT", "shifts_easily_engine_off",
        yes={"cues": ("بتدخل بسهولة", "بسهولة", "كلها بتدخل"),
             "strongly_support": ("CAUSE_CLUTCH_HYDRAULICS",),
             "weaken": ("CAUSE_SYNCHROS", "CAUSE_SHIFT_LINKAGE")},
        no={"strongly_support": ("CAUSE_SHIFT_LINKAGE", "CAUSE_SYNCHROS")}),
    _yn("Q_TRN_TOWING_LOAD", "tows_or_overloads",
        yes={"strongly_support": ("CAUSE_TRANS_COOLER", "CAUSE_ATF_DEGRADED")},
        no={"weaken": ("CAUSE_TRANS_COOLER",)}),

    # ---- steering / chassis --------------------------------------------------
    _yn("Q_STR_ASSIST_LOST_SUDDEN", "assist_lost_suddenly",
        yes={"strongly_support": ("CAUSE_ACCESSORY_BELT",)},
        no={"support": ("CAUSE_POWER_STEERING",),
            "weaken": ("CAUSE_ACCESSORY_BELT",)}),
    _yn("Q_STR_NOISE_ON_TURN", "whine_on_lock",
        yes={"strongly_support": ("CAUSE_POWER_STEERING",)},
        no={"weaken": ("CAUSE_POWER_STEERING",)}),
    _yn("Q_CHS_NOISE_SPEED_DEPENDENT", "noise_follows_speed",
        yes={"strongly_support": ("CAUSE_WHEEL_BEARING",)},
        no={"weaken": ("CAUSE_WHEEL_BEARING",)}),
    QuestionEffects("Q_CHS_TIRE_STATE", "tyre_state", (
        _o("bad", "قديم أو ضغطه مش مظبوط",
           ("قديم", "قديمة", "مش مظبوط", "ناقص", "old", "worn", "low"),
           strongly_support=("CAUSE_TIRE_CONDITION", "CAUSE_WHEEL_BALANCE")),
        _o("good", "جديد ومظبوط",
           ("جديد", "جديدة", "مظبوط", "new", "fine"),
           weaken=("CAUSE_TIRE_CONDITION",)),
        _o(UNKNOWN, "مش عارف", _UNKNOWN_CUES),
    )),

    # ---- universal safety / context -----------------------------------------
    _yn("Q_SAFETY_FUEL_OR_SMOKE", "fuel_or_smoke_present",
        yes={"strongly_support": ("CAUSE_FUEL_SYSTEM_LEAK",
                                  "CAUSE_WIRING_HARNESS")},
        no={"weaken": ("CAUSE_FUEL_SYSTEM_LEAK",)}),
    _yn("Q_SAFETY_VEHICLE_STOPPED", "vehicle_stopped"),
    _yn("Q_SAFETY_OCCUPANTS_CLEAR", "occupants_clear"),
    _yn("Q_SAFETY_STEERING_CONTROL", "steering_controllable",
        yes={"weaken": ("CAUSE_TIE_ROD",)},
        no={"strongly_support": ("CAUSE_TIE_ROD", "CAUSE_POWER_STEERING")}),
    _yn("Q_SAFETY_RED_WARNING_LAMP", "red_lamp_on",
        yes={"strongly_support": ("CAUSE_OIL_PRESSURE_LOSS",
                                  "CAUSE_COOLANT_LOW")}),
    _yn("Q_WARNING_LAMP_ON", "warning_lamp_on",
        yes={"support": ("CAUSE_SPARK_PLUGS", "CAUSE_IGNITION_COIL",
                         "CAUSE_OXYGEN_SENSOR", "CAUSE_MAF_SENSOR")},
        no={"weaken": ("CAUSE_OXYGEN_SENSOR", "CAUSE_MAF_SENSOR")}),
    _yn("Q_RECENT_WORK", "recent_workshop_visit",
        yes={"strongly_support": ("CAUSE_AIR_IN_BRAKES",
                                  "CAUSE_AIR_IN_COOLING",
                                  "CAUSE_WIRING_HARNESS")}),
    QuestionEffects("Q_WHEN_STARTED", "onset", (
        _o("sudden", "فجأة", ("فجاة", "فجأة", "مرة واحدة", "sudden", "suddenly")),
        _o("gradual", "بالتدريج",
           ("بالتدريج", "شوية شوية", "بيزيد", "gradual", "slowly")),
    )),
    QuestionEffects("Q_BRK_PULL_SIDE", "pull_side", (
        _o("consistent", "ناحية واحدة ثابتة",
           ("اليمين", "الشمال", "يمين", "شمال", "right", "left"),
           strongly_support=("CAUSE_BRAKE_CALIPER_SEIZED", "CAUSE_BRAKE_HOSE")),
        _o("both", "مش ناحية معينة",
           ("مش ناحية", "مرة كده ومرة كده", "الاتنين", "either", "both"),
           weaken=("CAUSE_BRAKE_CALIPER_SEIZED",),
           support=("CAUSE_TIRE_CONDITION", "CAUSE_SUSPENSION_WORN")),
        _o(UNKNOWN, "مش متأكد", _UNKNOWN_CUES),
    )),
    _yn("Q_WIN_MASTER_SWITCH", "works_from_master",
        yes={"strongly_support": ("CAUSE_WINDOW_SWITCH",)},
        no={"weaken": ("CAUSE_WINDOW_SWITCH",)}),
)

EFFECTS_BY_QUESTION: dict[str, QuestionEffects] = {
    e.question_id: e for e in EFFECTS}

#: Questions that exist in the KB but have no scoring effect yet. Answering
#: them still records evidence; it simply does not move any cause.
UNMAPPED_QUESTIONS: frozenset[str] = frozenset(
    QUESTION_BY_ID) - frozenset(EFFECTS_BY_QUESTION)


# --------------------------------------------------------------------------
# Parsing
# --------------------------------------------------------------------------
def parse_answer(question_id: str, answer: object) -> tuple[str, AnswerOption | None]:
    """Map a free-text answer onto one of the question's declared options.

    Returns ``(value, option)``. ``value`` is ``"unparsed"`` when nothing
    matched, which the engine treats as "ask again or move on" rather than
    inventing an interpretation.
    """
    effects = EFFECTS_BY_QUESTION.get(question_id)
    text = normalize_user_input(answer).comparison_text
    if not text:
        return "unparsed", None
    if effects is None:
        return _parse_yes_no(text), None

    # Option-specific cues first: they are more specific than a bare yes/no.
    # A cue that is directly negated does not count — "مش موجودة من غير فرملة"
    # is the opposite of "موجودة من غير فرملة", and matching the substring
    # would invert the driver's answer.
    best: tuple[int, AnswerOption | None] = (0, None)
    for option in effects.options:
        for cue in option.cues:
            if cue in _NEGATOR_SAFE_CUES:
                continue
            match = re.search(_synonym_pattern(cue), text)
            if match is None or len(cue) <= best[0]:
                continue
            if _is_negated(text, match.start()):
                continue
            best = (len(cue), option)
    if best[1] is not None:
        return best[1].value, best[1]

    # Fall back to yes/no for binary questions.
    fallback = _parse_yes_no(text)
    for option in effects.options:
        if option.value == fallback:
            return fallback, option
    return "unparsed", None


#: Negation particles that invert whatever follows them.
_NEGATORS = ("مش", "لا", "لأ", "ما", "مب", "not", "no", "isnt", "doesnt",
             "dont", "never")
#: Cues that *are* negators themselves; skipping the negation check for them
#: keeps "مش شغالة" usable as a `no` cue.
_NEGATOR_SAFE_CUES = frozenset(_NO_CUES)
#: How far back to look for a negator, in characters.
_NEGATION_WINDOW = 12


def _is_negated(text: str, start: int) -> bool:
    """True when a negation particle sits immediately before ``start``."""
    prefix = text[max(0, start - _NEGATION_WINDOW):start]
    tokens = [t for t in prefix.split(" ") if t]
    return bool(tokens) and tokens[-1] in _NEGATORS


def _parse_yes_no(text: str) -> str:
    if any(p.search(text) for p in _UNKNOWN_P):
        return UNKNOWN
    # Negation is checked first: "مش ماسكة" contains "مش".
    if any(p.search(text) for p in _NO):
        return NO
    if any(p.search(text) for p in _YES):
        return YES
    return "unparsed"


def question_options(question_id: str) -> list[str]:
    effects = EFFECTS_BY_QUESTION.get(question_id)
    return effects.option_labels if effects else ["أه", "لأ", "مش متأكد"]
