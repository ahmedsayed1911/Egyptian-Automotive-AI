"""Symptom families and vehicle subsystems.

Families describe *what the driver experiences*; subsystems describe *what the
mechanic works on*. They are deliberately separate — "the car overheats" is one
experience that can implicate the cooling, engine or lubrication subsystem.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Family:
    key: str
    label_ar: str
    label_en: str
    #: Subsystems that can plausibly produce symptoms in this family. Used by
    #: the contradiction checker.
    plausible_subsystems: frozenset[str]


# --------------------------------------------------------------------------
# Subsystems
# --------------------------------------------------------------------------
SUBSYSTEMS: dict[str, str] = {
    "starting": "دائرة بدء التشغيل",
    "charging": "دائرة الشحن",
    "battery": "البطارية",
    "ignition": "دائرة الإشعال",
    "fuel_system": "دائرة الوقود",
    "air_intake": "دخول الهواء",
    "engine_management": "إدارة المحرك والحساسات",
    "engine_mechanical": "ميكانيكا المحرك",
    "lubrication": "دائرة التزييت",
    "cooling": "دائرة التبريد",
    "exhaust": "دائرة العادم",
    "brakes": "الفرامل",
    "steering": "التوجيه",
    "suspension": "العفشة",
    "wheels": "العجل والإطارات",
    "transmission": "ناقل الحركة",
    "clutch": "الدبرياج",
    "electrical": "كهرباء السيارة",
    "lighting": "الإضاءة",
    "instrumentation": "لوحة العدادات",
    "body_electrical": "كهرباء الكابينة والأبواب",
    "hvac": "التكييف",
}


def _f(key, ar, en, *subsystems) -> Family:
    return Family(key, ar, en, frozenset(subsystems))


FAMILIES: tuple[Family, ...] = (
    _f("starting", "التشغيل", "starting",
       "starting", "battery", "charging", "electrical", "ignition",
       "fuel_system", "engine_mechanical", "engine_management"),
    _f("battery_charging", "البطارية والشحن", "battery & charging",
       "battery", "charging", "electrical", "starting", "steering"),
    _f("engine_performance", "أداء المحرك", "engine performance",
       "ignition", "fuel_system", "air_intake", "engine_management",
       "engine_mechanical", "exhaust", "transmission", "clutch",
       "lubrication"),
    _f("engine_stalling", "توقف المحرك", "engine stalling",
       "ignition", "fuel_system", "air_intake", "engine_management",
       "engine_mechanical", "electrical", "charging", "hvac", "clutch",
       "starting"),
    _f("engine_noise", "أصوات المحرك", "engine noise",
       "engine_mechanical", "ignition", "fuel_system", "exhaust",
       "engine_management", "lubrication"),
    _f("overheating", "ارتفاع الحرارة", "overheating",
       "cooling", "engine_mechanical", "lubrication", "electrical",
       "hvac", "transmission", "exhaust", "charging"),
    _f("cooling", "دائرة التبريد", "cooling",
       "cooling", "engine_mechanical", "electrical", "hvac",
       "engine_management"),
    _f("fuel_system", "دائرة الوقود", "fuel system",
       "fuel_system", "engine_management", "exhaust", "air_intake"),
    _f("ignition", "دائرة الإشعال", "ignition",
       "ignition", "engine_management", "electrical"),
    _f("electrical", "كهرباء السيارة", "electrical",
       "electrical", "charging", "battery", "lighting", "instrumentation",
       "body_electrical", "starting"),
    _f("lighting", "الإضاءة", "lighting",
       "lighting", "electrical", "charging", "battery", "instrumentation"),
    _f("dashboard_instrumentation", "لوحة العدادات", "dashboard",
       "instrumentation", "electrical", "charging", "battery",
       "engine_management", "cooling", "transmission", "brakes",
       "starting"),
    _f("brakes", "الفرامل", "brakes",
       "brakes", "wheels", "suspension", "steering", "air_intake"),
    _f("steering", "التوجيه", "steering",
       "steering", "suspension", "wheels", "brakes", "charging"),
    _f("suspension", "العفشة", "suspension",
       "suspension", "wheels", "steering", "brakes"),
    _f("tires_wheels", "العجل والإطارات", "tires & wheels",
       "wheels", "suspension", "brakes", "steering"),
    _f("transmission", "ناقل الحركة", "transmission",
       "transmission", "clutch", "engine_mechanical", "engine_management",
       "cooling"),
    _f("clutch", "الدبرياج", "clutch",
       "clutch", "transmission", "engine_mechanical"),
    _f("exhaust", "العادم", "exhaust",
       "exhaust", "engine_mechanical", "fuel_system", "engine_management"),
    _f("smell_smoke", "دخان وروائح", "smoke & smells",
       "engine_mechanical", "exhaust", "cooling", "fuel_system",
       "lubrication", "electrical", "brakes", "transmission",
       "air_intake", "engine_management", "ignition"),
    _f("fluid_leaks", "تسريب سوائل", "fluid leaks",
       "cooling", "lubrication", "brakes", "transmission", "fuel_system",
       "steering"),
    _f("air_conditioning", "التكييف", "air conditioning",
       "hvac", "electrical", "cooling", "engine_mechanical"),
    _f("windows_accessories", "الزجاج والكماليات", "windows & accessories",
       "body_electrical", "electrical", "battery"),
)

FAMILY_BY_KEY: dict[str, Family] = {f.key: f for f in FAMILIES}
FAMILY_KEYS: frozenset[str] = frozenset(FAMILY_BY_KEY)


def is_valid_family(key: str) -> bool:
    return key in FAMILY_BY_KEY


def is_valid_subsystem(key: str) -> bool:
    return key in SUBSYSTEMS


def plausible_subsystems(family: str) -> frozenset[str]:
    fam = FAMILY_BY_KEY.get(family)
    return fam.plausible_subsystems if fam else frozenset()


# --------------------------------------------------------------------------
# Service routing
# --------------------------------------------------------------------------
SERVICE_TYPES: dict[str, str] = {
    "mechanic": "ميكانيكي",
    "auto_electrician": "كهربائي سيارات",
    "brake_specialist": "فني فرامل",
    "transmission_specialist": "فني فتيس / أوتوماتيك",
    "ac_technician": "فني تكييف سيارات",
    "tire_shop": "فني إطارات وميزان",
    "diagnostic_center": "مركز فحص بالكمبيوتر (OBD)",
    # Phase 2.5: a stop-driving entry needs somewhere to route that is not a
    # workshop the driver has to reach under their own power.
    "towing": "ونش / سطحة",
    "roadside_assistance": "مساعدة على الطريق",
    "emergency_services": "الطوارئ",
}

#: Routes that mean "the vehicle does not drive itself anywhere".
NON_DRIVING_SERVICES: frozenset[str] = frozenset(
    {"towing", "roadside_assistance", "emergency_services"}
)


def is_valid_service_type(key: str) -> bool:
    return key in SERVICE_TYPES


# --------------------------------------------------------------------------
# Vehicle specificity
# --------------------------------------------------------------------------
VEHICLE_SPECIFICITY = ("generic", "partially_specific", "vehicle_specific")


def is_valid_vehicle_specificity(value: str) -> bool:
    return value in VEHICLE_SPECIFICITY
