"""Reusable follow-up questions and diagnostic checks.

Kept in a bank rather than inline in each profile so that (a) IDs are unique by
construction, and (b) a mechanic reviewing the KB reviews each question once
instead of forty times.

A question earns its place only if the answer *moves* the differential — it
must name the causes it discriminates between. Questions that would be asked
out of politeness rather than diagnostic value are deliberately absent.
"""

from __future__ import annotations

from dataclasses import dataclass


#: What a question is *for*. Phase 2.5 addition — the conversational layer must
#: be able to lead with safety rather than curiosity, and that ordering has to
#: be expressed in the knowledge, not left to the caller.
QUESTION_TYPES = ("safety", "triage", "differential", "history")

#: How a recommended action expects the vehicle to move afterwards. Used to
#: prove that a `stop_driving` entry never also says "drive to a workshop".
MOBILITY = ("no_movement", "tow_required", "roadside_assistance", "drive_ok")


@dataclass(frozen=True)
class Question:
    question_id: str
    question_ar: str
    purpose: str
    discriminates: tuple[str, ...] = ()
    #: safety > triage > differential > history, used to order the dialogue.
    qtype: str = "differential"


@dataclass(frozen=True)
class Check:
    """A check the user may be asked to perform.

    The hazard flags are deliberately explicit rather than inferred from the
    Arabic text: an automated validator can enforce "hot engine access is never
    user_safe", but only if the hazard is a field rather than a sentence.
    """

    check_id: str
    description_ar: str
    difficulty: str
    user_safe: bool
    safety_note_ar: str = ""
    tools_ar: str = ""

    # ---- hazard profile ---------------------------------------------------
    requires_engine_running: bool = False
    requires_vehicle_lifting: bool = False
    requires_hot_engine_access: bool = False
    requires_electrical_measurement: bool = False
    requires_fuel_system_access: bool = False
    requires_brake_disassembly: bool = False
    #: True when the check is only valid — and only safe — on a cold engine.
    engine_must_be_cold: bool = False

    @property
    def hazards(self) -> tuple[str, ...]:
        names = (
            ("requires_engine_running", self.requires_engine_running),
            ("requires_vehicle_lifting", self.requires_vehicle_lifting),
            ("requires_hot_engine_access", self.requires_hot_engine_access),
            ("requires_electrical_measurement", self.requires_electrical_measurement),
            ("requires_fuel_system_access", self.requires_fuel_system_access),
            ("requires_brake_disassembly", self.requires_brake_disassembly),
        )
        return tuple(n for n, on in names if on)


@dataclass(frozen=True)
class Action:
    action_id: str
    action_ar: str
    urgency: str
    service_type: str
    #: How the vehicle is expected to move after this action.
    mobility: str = "drive_ok"


def _q(qid, ar, purpose, *discriminates, qtype: str = "differential") -> Question:
    return Question(qid, ar, purpose, tuple(discriminates), qtype)


# --------------------------------------------------------------------------
# Questions
# --------------------------------------------------------------------------
QUESTIONS: tuple[Question, ...] = (
    # ---- safety triage -----------------------------------------------------
    # These come first on any critical entry. They establish the driver's
    # current situation before the differential is touched: a car sitting in
    # the red zone does not need to be asked whether it overheats in traffic.
    _q("Q_SAFETY_VEHICLE_STOPPED",
       "العربية واقفة دلوقتي في مكان آمن والمحرك مطفي؟",
       "Establishes whether the danger is still active before anything else",
       qtype="safety"),
    _q("Q_SAFETY_OCCUPANTS_CLEAR",
       "إنت وأي حد معاك نزلتوا من العربية وبعيدين عنها؟",
       "Fire and smoke situations need people away from the vehicle first",
       qtype="safety"),
    _q("Q_SAFETY_BRAKING_EFFECTIVE",
       "الفرامل لسه بتوقف العربية بشكل طبيعي، ولا حاسس إنها ضعفت أو مش ماسكة؟",
       "Separates a brake *noise* from an actual loss of braking — the single "
       "most important split in the whole brake family",
       "CAUSE_BRAKE_PADS", "CAUSE_BRAKE_FLUID_LEAK",
       "CAUSE_BRAKE_MASTER_CYLINDER",
       qtype="safety"),
    _q("Q_SAFETY_FUEL_OR_SMOKE",
       "في ريحة بنزين أو ريحة حريق أو دخان مع المشكلة دي؟",
       "Cross-cutting red-flag probe: a fuel or fire sign outranks whatever "
       "the driver opened the conversation with",
       "CAUSE_FUEL_SYSTEM_LEAK", "CAUSE_WIRING_HARNESS",
       qtype="safety"),
    _q("Q_SAFETY_RED_WARNING_LAMP",
       "في لمبة حمراء منورة في التابلوه دلوقتي؟ (زيت، حرارة، فرامل، بطارية)",
       "A red lamp changes the urgency of almost any complaint; an oil-pressure "
       "lamp changes it immediately",
       "CAUSE_OIL_PRESSURE_LOSS", "CAUSE_COOLANT_LOW",
       "CAUSE_BRAKE_FLUID_LEAK",
       qtype="safety"),
    _q("Q_SAFETY_STEERING_CONTROL",
       "لسه قادر تتحكم في الطارة وتوجّه العربية عادي؟",
       "Distinguishes heavy steering (inconvenient) from loss of control "
       "(immediate danger)",
       "CAUSE_POWER_STEERING", "CAUSE_ACCESSORY_BELT", "CAUSE_TIE_ROD",
       qtype="safety"),

    # ---- universal ---------------------------------------------------------
    _q("Q_VEHICLE_TRANSMISSION", "العربية مانيوال ولا أوتوماتيك؟",
       "Manual and automatic share symptoms but not causes",
       "CAUSE_CLUTCH_WORN", "CAUSE_ATF_LEVEL", "CAUSE_SYNCHROS",
       "CAUSE_SHIFT_SOLENOID", qtype="triage"),
    _q("Q_WARNING_LAMP_ON", "في أي لمبة تحذير منورة في التابلوه دلوقتي؟",
       "A stored fault code narrows almost every differential",
       "CAUSE_ECU_FAULT", "CAUSE_MAF_SENSOR", "CAUSE_OXYGEN_SENSOR", qtype="triage"),
    _q("Q_WHEN_STARTED", "المشكلة بدأت فجأة ولا بتزيد بالتدريج؟",
       "Sudden onset points at a failed part; gradual points at wear", qtype="history"),
    _q("Q_RECENT_WORK", "العربية دخلت ورشة أو اتعمل فيها صيانة قريب؟",
       "Recent work reorders the differential toward what was disturbed",
       "CAUSE_AIR_IN_COOLING", "CAUSE_AIR_IN_BRAKES", "CAUSE_WIRING_HARNESS", qtype="history"),

    # ---- starting ----------------------------------------------------------
    _q("Q_START_CRANK_SOUND",
       "لما بتلف المفتاح: المارش بيلف ولا بتسمع تكة بس ولا مفيش صوت خالص؟",
       "The single highest-value starting question — splits the differential "
       "three ways before anything is touched",
       "CAUSE_BATTERY_END_OF_LIFE", "CAUSE_STARTER_SOLENOID",
       "CAUSE_STARTER_MOTOR", "CAUSE_IGNITION_SWITCH", qtype="triage"),
    _q("Q_START_DASH_LIGHTS",
       "أنوار التابلوه بتنور طبيعي وقت المحاولة ولا بتضعف وتخفت؟",
       "Lights collapsing under crank load indicates supply, not starter",
       "CAUSE_BATTERY_END_OF_LIFE", "CAUSE_BATTERY_TERMINALS",
       "CAUSE_STARTER_MOTOR"),
    _q("Q_START_JUMP_WORKS", "لما بتاخد وصلة بتدور عادي؟",
       "Starting on a jump isolates supply from starter and ignition",
       "CAUSE_BATTERY_END_OF_LIFE", "CAUSE_STARTER_MOTOR",
       "CAUSE_IGNITION_SWITCH"),
    _q("Q_START_INTERMITTENT",
       "بتحصل كل مرة ولا ساعات بتدور من أول مرة؟",
       "Intermittent points at connections and switches, constant at a dead part",
       "CAUSE_BATTERY_TERMINALS", "CAUSE_IGNITION_SWITCH",
       "CAUSE_STARTER_SOLENOID"),
    _q("Q_START_GEAR_POSITION",
       "جربت تدور والفتيس على N بدل P، أو تدوس الدبرياج للآخر؟",
       "A no-start that clears in another gear position is an interlock switch",
       "CAUSE_NEUTRAL_SAFETY_SWITCH"),
    _q("Q_START_FUEL_LEVEL",
       "في بنزين في التنك فعلاً، وعداد البنزين بيقرأ صح؟",
       "Rules out the cheapest cause before condemning a pump",
       "CAUSE_FUEL_PUMP"),
    _q("Q_START_FUEL_PRIME_SOUND",
       "لما بتفتح الكونتاكت من غير ما تدور، بتسمع زنة طلمبة البنزين لثانيتين؟",
       "A silent pump prime is direct evidence for a fuel supply fault",
       "CAUSE_FUEL_PUMP", "CAUSE_RELAY"),
    _q("Q_START_IMMOBILIZER_LAMP",
       "لمبة المفتاح/الإيموبيلايزر بتفضل بتقفل وتفتح في التابلوه؟",
       "Flashing key lamp is the immobilizer refusing, not a mechanical fault",
       "CAUSE_IMMOBILIZER"),

    # ---- battery / charging ------------------------------------------------
    _q("Q_BAT_AGE", "البطارية عمرها قد إيه؟ وتاريخ تركيبها معروف؟",
       "Most batteries fail at 3–5 years; age reorders the whole differential",
       "CAUSE_BATTERY_END_OF_LIFE", "CAUSE_PARASITIC_DRAW", qtype="triage"),
    _q("Q_BAT_DRAIN_TIMING",
       "بتفضى في كام ساعة؟ بين يوم وليلة ولا بتاخد كام يوم؟",
       "A heavy overnight drain is a parasitic draw; days point at capacity",
       "CAUSE_PARASITIC_DRAW", "CAUSE_BATTERY_END_OF_LIFE", qtype="triage"),
    _q("Q_BAT_TRIP_LENGTH",
       "مشاويرك اليومية قصيرة (أقل من ٢٠ دقيقة) ولا طويلة؟",
       "Short-trip usage never lets the alternator replace what starting used",
       "CAUSE_SHORT_TRIP_USAGE", "CAUSE_ALTERNATOR", qtype="history"),
    _q("Q_BAT_ACCESSORIES",
       "في حاجات مركبة زيادة (صوتيات، إنذار، كاميرات، إضاءة)؟",
       "Aftermarket wiring is the most common source of parasitic draw",
       "CAUSE_PARASITIC_DRAW", "CAUSE_WIRING_HARNESS", qtype="history"),
    _q("Q_CHG_LAMP_BEHAVIOUR",
       "لمبة الشحن ثابتة منورة، ولا بتنور وتطفي مع دوسة البنزين؟",
       "Flickering with engine speed points at the belt or diodes, not the unit",
       "CAUSE_ACCESSORY_BELT", "CAUSE_ALTERNATOR", "CAUSE_VOLTAGE_REGULATOR", qtype="triage"),
    _q("Q_CHG_STEERING_HEAVY",
       "الدركسيون تقل مع اللمبة في نفس اللحظة؟",
       "Charge lamp plus heavy steering together is a broken accessory belt "
       "until proven otherwise",
       "CAUSE_ACCESSORY_BELT", "CAUSE_POWER_STEERING", qtype="triage"),
    _q("Q_CHG_BELT_NOISE",
       "سمعت صوت صفير أو ضربة قبل ما المشكلة تحصل؟",
       "A squeal before failure supports belt or tensioner",
       "CAUSE_ACCESSORY_BELT"),

    # ---- engine performance -------------------------------------------------
    _q("Q_ENG_WHEN_MISFIRE",
       "النتشة بتحصل والعربية باردة، ولا بعد ما تسخن، ولا في الحالتين؟",
       "Cold-only points at mixture and sensors; hot-only at coils breaking down",
       "CAUSE_IGNITION_COIL", "CAUSE_MAF_SENSOR", "CAUSE_VACUUM_LEAK", qtype="triage"),
    _q("Q_ENG_UNDER_LOAD",
       "بتزيد وأنت طالع عقبة أو داعس بنزين، ولا بتحصل حتى وأنت واقف؟",
       "Load-dependent misfire points at ignition and fuel delivery under demand",
       "CAUSE_SPARK_PLUGS", "CAUSE_IGNITION_COIL", "CAUSE_FUEL_PUMP",
       "CAUSE_FUEL_FILTER"),
    _q("Q_ENG_FUEL_CONSUMPTION", "استهلاك البنزين زاد في الفترة الأخيرة؟",
       "Rising consumption supports mixture and sensor faults over mechanical",
       "CAUSE_OXYGEN_SENSOR", "CAUSE_MAF_SENSOR", "CAUSE_FUEL_INJECTOR"),
    _q("Q_ENG_AFTER_REFUEL", "المشكلة بدأت بعد آخر مرة فوّلت بنزين؟",
       "Ties the onset to fuel quality or a loose filler cap",
       "CAUSE_POOR_FUEL_QUALITY", "CAUSE_EVAP_FUEL_CAP", qtype="triage"),
    _q("Q_ENG_LAST_SERVICE",
       "آخر مرة اتغيرت فيها البوجيهات والفلاتر كانت إمتى؟",
       "Overdue service items lead the differential before anything is replaced",
       "CAUSE_SPARK_PLUGS", "CAUSE_AIR_FILTER", "CAUSE_FUEL_FILTER", qtype="history"),
    _q("Q_ENG_STALL_CONTEXT",
       "بتفصل وأنت واقف على السلانسيه ولا وأنت ماشي بسرعة؟",
       "Idle stalling and driving stalling have almost disjoint causes",
       "CAUSE_IDLE_AIR_CONTROL", "CAUSE_THROTTLE_BODY", "CAUSE_CRANK_SENSOR",
       "CAUSE_FUEL_PUMP", qtype="triage"),
    _q("Q_ENG_RESTART_AFTER_STALL",
       "بعد ما بتفصل، بتدور على طول ولا لازم تستنى شوية؟",
       "Needing a cool-down before restarting is classic of a crank sensor",
       "CAUSE_CRANK_SENSOR", "CAUSE_FUEL_PUMP"),
    _q("Q_ENG_AC_ON", "بتحصل مع تشغيل التكييف بالذات؟",
       "The AC compressor load exposes a weak idle circuit",
       "CAUSE_AC_COMPRESSOR_LOAD", "CAUSE_IDLE_AIR_CONTROL",
       "CAUSE_THROTTLE_BODY"),
    _q("Q_ENG_VIBRATION_AT_REST",
       "الرجة بتحس بيها والعربية واقفة على D/الفتيس داخل، وبتقل على N؟",
       "Vibration that disappears in neutral points at mounts, not combustion",
       "CAUSE_ENGINE_MOUNTS", "CAUSE_SPARK_PLUGS"),
    _q("Q_ENG_OIL_LEVEL", "مستوى زيت الموتور اتشاف قريب وكان مظبوط؟",
       "Low oil changes the urgency of every engine-noise differential",
       "CAUSE_ENGINE_OIL_LEVEL", "CAUSE_LOW_COMPRESSION"),

    # ---- cooling ------------------------------------------------------------
    _q("Q_COOL_WHEN_HOT",
       "الحرارة بتعلى في الزحمة والوقوف بس، ولا حتى وأنت ماشي على الطريق؟",
       "Hot only when stationary is airflow (fan); hot at speed is circulation",
       "CAUSE_COOLING_FAN", "CAUSE_FAN_RELAY_FUSE", "CAUSE_THERMOSTAT",
       "CAUSE_WATER_PUMP", qtype="triage"),
    _q("Q_COOL_FAN_RUNS",
       "مروحة الرادياتير بتلف لما الحرارة تعلى؟ (اسمع صوتها والعربية واقفة)",
       "Direct evidence for or against the whole fan branch",
       "CAUSE_COOLING_FAN", "CAUSE_FAN_RELAY_FUSE",
       "CAUSE_COOLANT_TEMP_SENSOR", qtype="triage"),
    _q("Q_COOL_LEVEL_DROPS", "مستوى المياه بينقص وبتزوّد كل فترة؟",
       "Consumption without a visible puddle raises head gasket suspicion",
       "CAUSE_COOLANT_LEAK", "CAUSE_HEAD_GASKET", "CAUSE_HOSE_LEAK"),
    _q("Q_COOL_VISIBLE_LEAK",
       "في نقط مياه تحت العربية بعد ما تركنها، ولونها إيه؟",
       "A visible external leak makes an internal leak much less likely",
       "CAUSE_COOLANT_LEAK", "CAUSE_HOSE_LEAK", "CAUSE_HEAD_GASKET", qtype="triage"),
    _q("Q_COOL_WHITE_SMOKE", "في دخان أبيض كثيف من الشكمان مع السخونية؟",
       "White smoke with coolant loss is the head gasket signature",
       "CAUSE_HEAD_GASKET"),
    _q("Q_COOL_HEATER_OUTPUT",
       "لما تشغل الدفاية بيطلع هوا سخن ولا فاتر؟",
       "A cold heater with a hot engine indicates low coolant or an air lock",
       "CAUSE_COOLANT_LOW", "CAUSE_AIR_IN_COOLING", "CAUSE_THERMOSTAT"),
    _q("Q_COOL_WARMUP_SPEED",
       "الحرارة بتعلى بسرعة غير طبيعية بعد التشغيل بدقايق؟",
       "Very fast rise from cold points at a stuck-closed thermostat",
       "CAUSE_THERMOSTAT", "CAUSE_COOLANT_LOW"),

    # ---- smoke --------------------------------------------------------------
    _q("Q_SMOKE_COLOUR", "الدخان لونه إيه بالظبط: أبيض، أزرق، ولا أسود؟",
       "Colour alone splits the smoke differential into three disjoint branches",
       "CAUSE_HEAD_GASKET", "CAUSE_VALVE_STEM_SEALS", "CAUSE_AIR_FILTER", qtype="triage"),
    _q("Q_SMOKE_WHEN", "الدخان بيظهر أول التشغيل بس ولا طول الوقت؟",
       "Cold-start-only smoke points at valve seals or plain condensation",
       "CAUSE_VALVE_STEM_SEALS", "CAUSE_COLD_START_CONDENSATION",
       "CAUSE_PISTON_RINGS", qtype="triage"),
    _q("Q_SMOKE_OIL_CONSUMPTION", "بتزوّد زيت موتور بين كل تغيير وتغيير؟",
       "Oil consumption separates seals and rings from fuelling faults",
       "CAUSE_VALVE_STEM_SEALS", "CAUSE_PISTON_RINGS", "CAUSE_PCV_VALVE"),

    # ---- electrical ---------------------------------------------------------
    _q("Q_ELE_FLICKER_WITH_RPM",
       "الرعشة بتزيد أو بتقل مع دوسة البنزين؟",
       "Following engine speed implicates the charging output",
       "CAUSE_ALTERNATOR", "CAUSE_VOLTAGE_REGULATOR", "CAUSE_ACCESSORY_BELT"),
    _q("Q_ELE_FLICKER_WITH_LOAD",
       "بتحصل لما تشغّل التكييف أو الصوتيات أو الأنوار العالية؟",
       "Load-triggered dimming points at supply capacity or a weak earth",
       "CAUSE_ALTERNATOR", "CAUSE_GROUND_STRAP", "CAUSE_BATTERY_TERMINALS"),
    _q("Q_ELE_SCOPE",
       "الرعشة في الأنوار كلها ولا في لمبة أو ناحية واحدة بس؟",
       "System-wide points at supply; localised points at that circuit",
       "CAUSE_ALTERNATOR", "CAUSE_WIRING_HARNESS", "CAUSE_BULB_FAILURE", qtype="triage"),
    _q("Q_ELE_WITH_BUMPS", "بتزيد لما تعدي على مطب أو طريق وحش؟",
       "Vibration-sensitive faults are loose connectors, not failed modules",
       "CAUSE_WIRING_HARNESS", "CAUSE_GROUND_STRAP"),

    # ---- windows ------------------------------------------------------------
    _q("Q_WIN_MOTOR_SOUND",
       "لما تدوس الزرار بتسمع صوت زنة أو طقطقة من الباب ولا سكوت تام؟",
       "Sound means the motor has power — the fault is mechanical, not electrical",
       "CAUSE_WINDOW_MOTOR", "CAUSE_WINDOW_REGULATOR", "CAUSE_WINDOW_SWITCH",
       "CAUSE_FUSE", qtype="triage"),
    _q("Q_WIN_SCOPE", "الشبابيك كلها واقفة ولا شباك واحد بس؟",
       "All windows means a shared fuse or master switch; one means that door",
       "CAUSE_FUSE", "CAUSE_WINDOW_SWITCH", "CAUSE_DOOR_HARNESS", qtype="triage"),
    _q("Q_WIN_MASTER_SWITCH",
       "جربت من زرار السواق (الماستر) ومن زرار الباب نفسه؟",
       "Working from one switch only localises the fault to the other switch",
       "CAUSE_WINDOW_SWITCH", "CAUSE_DOOR_HARNESS"),
    _q("Q_WIN_GLASS_POSITION",
       "الإزاز واقف مكانه ولا نازل جوه الباب خالص؟",
       "Glass dropped inside the door is a broken regulator cable, not a motor",
       "CAUSE_WINDOW_REGULATOR", "CAUSE_WINDOW_MOTOR"),

    # ---- brakes -------------------------------------------------------------
    _q("Q_BRK_FLUID_LEVEL",
       "مستوى زيت الفرامل في الخزان تحت العلامة الدنيا؟",
       "A dropping reservoir converts a comfort complaint into a safety stop",
       "CAUSE_BRAKE_FLUID_LEAK", "CAUSE_BRAKE_PADS",
       "CAUSE_BRAKE_MASTER_CYLINDER", qtype="triage"),
    _q("Q_BRK_PEDAL_SINKS_STANDING",
       "لو ضغطت على الدواسة ثابت وأنت واقف، بتنزل تحت رجلك بالتدريج؟",
       "A pedal that sinks under steady pressure is an internal master leak",
       "CAUSE_BRAKE_MASTER_CYLINDER", "CAUSE_BRAKE_FLUID_LEAK", qtype="triage"),
    _q("Q_BRK_PUMP_RECOVERS",
       "لما تضخ الدواسة كذا مرة بترجع تمسك أحسن؟",
       "Recovery on pumping is air or fluid loss, not a booster",
       "CAUSE_AIR_IN_BRAKES", "CAUSE_BRAKE_FLUID_LEAK", "CAUSE_BRAKE_BOOSTER"),
    _q("Q_BRK_ENGINE_OFF_TEST",
       "والعربية مطفية: دست الفرامل كذا مرة وبعدين شغلت — الدواسة نزلت شوية "
       "لوحدها؟",
       "The standard booster test; no drop means no vacuum assist",
       "CAUSE_BRAKE_BOOSTER", qtype="triage"),
    _q("Q_BRK_NOISE_TIMING",
       "الصوت بيطلع مع أول دوسة الصبح بس ولا مع كل فرملة؟",
       "First-of-the-day noise is usually surface rust, not worn pads",
       "CAUSE_BRAKE_PADS", "CAUSE_GLAZED_PADS", "CAUSE_BRAKE_DISCS"),
    _q("Q_BRK_VIBRATION_LOCATION",
       "الرجرجة بتحسها في الدواسة، ولا في الطارة، ولا في جسم العربية؟",
       "Pedal points at front discs, wheel at front, body at rear",
       "CAUSE_BRAKE_DISCS", "CAUSE_WHEEL_BEARING", "CAUSE_SUSPENSION_WORN", qtype="triage"),
    _q("Q_BRK_VIBRATION_WITHOUT_BRAKING",
       "الرعشة موجودة كمان وأنت ماشي من غير ما تفرمل؟",
       "Vibration present without braking is wheels or suspension, not discs",
       "CAUSE_WHEEL_BALANCE", "CAUSE_WHEEL_BEARING", "CAUSE_BRAKE_DISCS"),
    _q("Q_BRK_PAD_AGE", "التيل اتغير من إمتى وكام كيلو مشيت بعده؟",
       "Service history is the cheapest evidence in any brake differential",
       "CAUSE_BRAKE_PADS", "CAUSE_BRAKE_DISCS", qtype="history"),
    _q("Q_BRK_PULL_SIDE", "العربية بتسحب ناحية اليمين ولا الشمال مع الفرملة؟",
       "A consistent side isolates the seized caliper or collapsed hose",
       "CAUSE_BRAKE_CALIPER_SEIZED", "CAUSE_BRAKE_HOSE", qtype="triage"),
    _q("Q_BRK_WHEEL_HOT",
       "بعد شوية سواقة، في عجلة سخنة أكتر من التانية أو ريحة شياط منها؟",
       "One hot wheel is a dragging caliper",
       "CAUSE_BRAKE_CALIPER_SEIZED"),
    _q("Q_BRK_ABS_EMERGENCY",
       "النطنطة في الدواسة بتحصل في الفرملة القوية المفاجئة بس؟",
       "Pulsation only in emergency braking is ABS working, not a fault",
       "CAUSE_ABS_FAULT", "CAUSE_BRAKE_DISCS"),

    # ---- transmission -------------------------------------------------------
    _q("Q_TRN_FLUID_STATE",
       "زيت الفتيس مستواه مظبوط ولونه إيه وريحته فيها شياط؟",
       "Level, colour and burnt smell are the first three facts in any "
       "transmission differential",
       "CAUSE_ATF_LEVEL", "CAUSE_ATF_DEGRADED", "CAUSE_GEARBOX_OIL", qtype="triage"),
    _q("Q_TRN_WHICH_GEAR", "المشكلة في نقلة معينة ولا في كل النقلات؟",
       "One gear points at synchros or one solenoid; all gears at pressure",
       "CAUSE_SYNCHROS", "CAUSE_SHIFT_SOLENOID", "CAUSE_ATF_LEVEL"),
    _q("Q_TRN_COLD_OR_HOT", "بتحصل والعربية باردة، ولا بعد ما تسخن؟",
       "Cold-only points at oil viscosity; hot-only at internal wear",
       "CAUSE_GEARBOX_OIL", "CAUSE_ATF_DEGRADED", "CAUSE_TRANS_CLUTCH_PACKS", qtype="triage"),
    _q("Q_TRN_RPM_VS_SPEED",
       "الموتور بيعلّى (RPM بيزيد) من غير ما السرعة تزيد معاه؟",
       "The defining test for slip versus a mechanical drag",
       "CAUSE_CLUTCH_WORN", "CAUSE_TRANS_CLUTCH_PACKS",
       "CAUSE_TORQUE_CONVERTER", qtype="triage"),
    _q("Q_TRN_CLUTCH_BITE_POINT",
       "نقطة مسك الدبرياج بقت قريبة من فوق خالص؟",
       "A high bite point is the classic worn-disc indicator",
       "CAUSE_CLUTCH_WORN", "CAUSE_CLUTCH_CABLE_ADJUST"),
    _q("Q_TRN_CLUTCH_PEDAL_FEEL",
       "دوسة الدبرياج بقت خفيفة أو بتنزل للأخر من غير مقاومة؟",
       "A collapsed clutch pedal is hydraulic, not a worn disc",
       "CAUSE_CLUTCH_HYDRAULICS", "CAUSE_CLUTCH_CABLE_ADJUST"),
    _q("Q_TRN_ENGINE_OFF_SHIFT",
       "والعربية مطفية، العصاية بتدخل كل النقلات بسهولة؟",
       "Easy shifting with the engine off separates the clutch from the gearbox",
       "CAUSE_CLUTCH_HYDRAULICS", "CAUSE_SYNCHROS", "CAUSE_SHIFT_LINKAGE"),
    _q("Q_TRN_TOWING_LOAD",
       "بتجر مقطورة أو بتحمّل العربية فوق طاقتها؟",
       "Sustained overload is the commonest cause of transmission overheating",
       "CAUSE_TRANS_COOLER", "CAUSE_ATF_DEGRADED", qtype="history"),

    # ---- steering / chassis -------------------------------------------------
    _q("Q_STR_ASSIST_LOST_SUDDEN",
       "التقل حصل فجأة وأنت ماشي ولا بيزيد بالتدريج؟",
       "Sudden total loss is a belt or pump; gradual is fluid or wear",
       "CAUSE_ACCESSORY_BELT", "CAUSE_POWER_STEERING", qtype="triage"),
    _q("Q_STR_NOISE_ON_TURN", "بيطلع صوت أنين أو ونة وأنت بتكسر الطارة؟",
       "A whine on lock supports low fluid or a failing pump",
       "CAUSE_POWER_STEERING"),
    _q("Q_CHS_NOISE_SPEED_DEPENDENT",
       "الونة بتزيد مع السرعة وبتتغير لما تكسر يمين أو شمال؟",
       "Speed-dependent noise that changes with cornering load is a bearing",
       "CAUSE_WHEEL_BEARING", "CAUSE_TIRE_CONDITION"),
    _q("Q_CHS_TIRE_STATE", "الكاوتش عمره قد إيه وضغطه متظبط؟",
       "Tyre condition explains a large share of vibration complaints",
       "CAUSE_TIRE_CONDITION", "CAUSE_WHEEL_BALANCE", qtype="history"),
)

QUESTION_BY_ID: dict[str, Question] = {q.question_id: q for q in QUESTIONS}


# --------------------------------------------------------------------------
# Diagnostic checks
# --------------------------------------------------------------------------
CHECKS: tuple[Check, ...] = (
    Check("CHK_OBD_SCAN",
          "اعمل فحص OBD وسجّل أكواد الأعطال المخزنة قبل تغيير أي قطعة",
          "easy", True, tools_ar="جهاز OBD2 أو موبايل مع وصلة ELM327"),
    Check("CHK_DASH_LAMPS",
          "افتح الكونتاكت من غير تشغيل وشوف اللمبات اللي بتنور وبتطفي وأنهي "
          "لمبة فاضلة منورة",
          "easy", True),
    Check("CHK_BATTERY_VOLTAGE",
          "قيس جهد البطارية والعربية مطفية (المفروض حوالي 12.6 فولت) وبعدين "
          "وهي شغالة (المفروض 13.8–14.5 فولت)",
          "easy", True,
          safety_note_ar="متلمسش الطرفين ببعض ومتحطش أي حاجة معدنية فوق البطارية",
          tools_ar="أفوميتر",
          requires_electrical_measurement=True),
    Check("CHK_BATTERY_TERMINALS",
          "شوف أطراف البطارية: في تأكسد أبيض/أخضر؟ الكوس بيتحرك بإيدك؟",
          "easy", True,
          safety_note_ar="لو هتفك الأطراف، ابدأ بالطرف السالب وارجعه آخر حاجة"),
    Check("CHK_ALTERNATOR_OUTPUT",
          "قيس الجهد على البطارية والمحرك شغال، وشوف بيتغير إزاي لما تشغّل "
          "الأنوار والتكييف",
          "moderate", False,
          safety_note_ar="المحرك بيبقى شغال وفي أجزاء بتلف — خلي إيدك وهدومك بعيد "
                         "عن السيور والمروحة",
          tools_ar="أفوميتر",
          requires_engine_running=True,
          requires_electrical_measurement=True),
    Check("CHK_BELT_VISUAL",
          "بص على سير الكماليات والمحرك مطفي: موجود؟ متشقق؟ سايب؟",
          "easy", True,
          safety_note_ar="المحرك لازم يكون مطفي تماماً والمفتاح مسحوب"),
    Check("CHK_STARTER_CLICK",
          "خلي حد يلف المفتاح واسمع مصدر الصوت: تكة واحدة من ناحية المارش ولا "
          "تكتكة سريعة من ناحية البطارية",
          "easy", True,
          safety_note_ar="اتأكد إن الفتيس على N أو P وفرملة اليد مشدودة",
          requires_engine_running=True),
    Check("CHK_FUEL_PUMP_PRIME",
          "افتح الكونتاكت من غير تشغيل واسمع زنة طلمبة البنزين لثانيتين من "
          "ناحية التنك",
          "easy", True),
    Check("CHK_COOLANT_LEVEL_COLD",
          "اكشف على مستوى مياه التبريد في خزان التمدد والمحرك بارد تماماً",
          "easy", True,
          safety_note_ar="ممنوع تماماً فتح غطاء الرادياتير أو الخزان والمحرك سخن "
                         "— البخار المضغوط بيسبب حروق بالغة",
          engine_must_be_cold=True),
    Check("CHK_COOLANT_LEAK_VISUAL",
          "دور على آثار تسريب: نقط تحت العربية، خطوط بيضا/خضرا على الخراطيم، "
          "رطوبة حوالين الرادياتير",
          "easy", True,
          safety_note_ar="والمحرك بارد ومطفي فقط",
          engine_must_be_cold=True),
    Check("CHK_FAN_OPERATION",
          "سيب العربية شغالة على السلانسيه لحد ما الحرارة تعلى وشوف مروحة "
          "الرادياتير بتشتغل ولا لأ",
          "moderate", False,
          safety_note_ar="المروحة ممكن تشتغل فجأة من غير إنذار — خلي إيدك وأي "
                         "حاجة سايبة بعيدة تماماً عن حيز المروحة",
          requires_engine_running=True,
          requires_hot_engine_access=True),
    Check("CHK_HEATER_OUTPUT",
          "شغّل الدفاية على أعلى حرارة وشوف الهوا الخارج سخن ولا فاتر",
          "easy", True,
          requires_engine_running=True,
          safety_note_ar="المحرك بيبقى شغال — خلي إيدك وهدومك بعيد تماماً عن المروحة والسيور، ومتعملهاش في مكان مقفول"),
    Check("CHK_ENGINE_OIL_LEVEL",
          "اكشف على مستوى ولون زيت الموتور بالعصاية والعربية على أرض مستوية "
          "والمحرك بارد",
          "easy", True,
          engine_must_be_cold=True,
          safety_note_ar="والمحرك بارد ومطفي — عصاية الزيت بتوصل لحرارة عالية والمحرك الساخن بيدي قراءة غلط"),
    Check("CHK_BRAKE_FLUID_LEVEL",
          "اكشف على مستوى زيت الفرامل في الخزان وقارنه بعلامتي MIN وMAX",
          "easy", True,
          safety_note_ar="متفتحش الخزان من غير داعي — زيت الفرامل بيمتص رطوبة "
                         "من الهوا، وبيضر الدهان لو اتسكب"),
    Check("CHK_BRAKE_PEDAL_FEEL",
          "والعربية واقفة: اضغط على الدواسة ضغط ثابت لنص دقيقة وشوف بتنزل تحت "
          "رجلك بالتدريج ولا ثابتة",
          "easy", True),
    Check("CHK_BRAKE_BOOSTER_TEST",
          "والعربية مطفية دوس الفرامل ٥ مرات لحد ما الدواسة تتقل، وبعدين "
          "شغّل: المفروض الدواسة تنزل شوية لوحدها",
          "easy", True,
          requires_engine_running=True,
          safety_note_ar="اعملها والعربية واقفة وفرملة اليد مشدودة والفتيس على N أو P — الاختبار ده بيشغّل المحرك"),
    Check("CHK_BRAKE_PAD_VISUAL",
          "بص من خلال الجنط على سمك التيل — لو أقل من ٣ مم يبقى محتاج تغيير",
          "easy", True,
          safety_note_ar="بص بس من بره. متفكش عجلة ومترفعش العربية من غير "
                         "حوامل أمان مخصصة"),
    Check("CHK_BRAKE_DISC_VISUAL",
          "بص على سطح الطنبورة: في حزوز عميقة أو حافة بارزة أو لون أزرق من "
          "السخونية؟",
          "easy", True, safety_note_ar="من بره وبالعين فقط والعربية باردة",
          engine_must_be_cold=True),
    Check("CHK_WHEEL_HEAT_SMELL",
          "بعد مشوار قصير، قرّب إيدك (من غير ما تلمس) من كل جنط وقارن الحرارة، "
          "وشم لو في ريحة شياط",
          "moderate", False,
          safety_note_ar="الجنط والطنبورة بيوصلوا لحرارة بتحرق — متلمسهمش خالص",
          requires_hot_engine_access=True),
    Check("CHK_TIRE_PRESSURE",
          "اكشف على ضغط الإطارات الأربعة وقارنه بالملصق على عمود باب السواق",
          "easy", True, tools_ar="مقياس ضغط"),
    Check("CHK_TIRE_WEAR_VISUAL",
          "بص على تآكل الكاوتش: متساوي ولا آكل من ناحية واحدة؟ وفي انتفاخ أو "
          "تشققات؟",
          "easy", True),
    Check("CHK_ATF_LEVEL",
          "اكشف على مستوى ولون وريحة زيت الفتيس حسب طريقة الشركة (بعض "
          "العربيات بتتقاس والمحرك شغال وسخن)",
          "moderate", False,
          safety_note_ar="القياس أحياناً بيتطلب المحرك شغال — خلي الفتيس على P "
                         "وفرملة اليد مشدودة وابعد عن الأجزاء المتحركة",
          requires_engine_running=True,
          requires_hot_engine_access=True),
    Check("CHK_CLUTCH_BITE_TEST",
          "في مكان فاضي وآمن: من الغيار الأول، ارفع الدبرياج بالراحة وشوف "
          "نقطة المسك قريبة من فوق قد إيه",
          "moderate", True,
          requires_engine_running=True,
          safety_note_ar="العربية هتتحرك فعلاً — اعملها في مكان فاضي تماماً من الناس والعوائق، وحزام الأمان مربوط"),
    Check("CHK_ENGINE_OFF_GEAR_TEST",
          "والعربية مطفية، جرّب تدخل كل النقلات بالعصاية وشوف في مقاومة ولا لأ",
          "easy", True),
    Check("CHK_EXHAUST_SMOKE_COLOUR",
          "خلي حد يشغّل العربية وأنت واقف على جنب ولاحظ لون الدخان ووقت ظهوره",
          "easy", True,
          safety_note_ar="اوقف على جنب مش ورا العادم مباشرة، وفي مكان مفتوح "
                         "التهوية — غاز العادم سام",
          requires_engine_running=True),
    Check("CHK_FUSE_BOX",
          "افتح علبة الفيوزات وقارن الفيوز المشكوك فيه بالرسم على الغطا وشوف "
          "السلك اللي جواه مقطوع ولا لأ",
          "easy", True,
          safety_note_ar="بدّل الفيوز بنفس الأمبير بالظبط — فيوز أكبر بيسبب حريق"),
    Check("CHK_WINDOW_SWITCH_CROSS",
          "جرّب نفس الشباك من زرار السواق ومن زرار الباب، وجرّب باقي الشبابيك",
          "easy", True),
    Check("CHK_DOOR_HARNESS_FLEX",
          "افتح الباب وحرّك الكاوتش اللي بين الباب والجسم برفق وشوف الشباك "
          "بيشتغل متقطع",
          "easy", True),
    Check("CHK_GROUND_STRAP_VISUAL",
          "شوف سلك الأرضي بين البطارية والشاسيه والموتور: مربوط كويس ومش مأكسد؟",
          "easy", True, safety_note_ar="والمحرك مطفي والمفتاح مسحوب"),
    Check("CHK_VACUUM_HOSE_VISUAL",
          "بص على خراطيم الشفط الصغيرة حوالين المانيفولد: في خرطوم مقطوع أو "
          "فالت؟",
          "easy", True, safety_note_ar="والمحرك بارد ومطفي",
          engine_must_be_cold=True),
    Check("CHK_AIR_FILTER_VISUAL",
          "افتح علبة الفلتر وشوف فلتر الهوا متسخ أو مسدود قد إيه",
          "easy", True),
    Check("CHK_FUEL_CAP",
          "فك غطاء تنك البنزين وارجّعه لحد ما يطقطق كذا طقة، وشوف الجوان "
          "بتاعه سليم",
          "easy", True,
          requires_fuel_system_access=True,
          safety_note_ar="ابعد عن أي مصدر نار أو سجاير، ومتفتحش الغطا والمحرك شغال"),
    Check("CHK_COMPRESSION_TEST",
          "قياس ضغط الغرف لتحديد لو في غرفة ضعيفة",
          "workshop", False,
          safety_note_ar="إجراء ورشة — بيتطلب فك بوجيهات وتعطيل الحقن والإشعال",
          tools_ar="جهاز قياس ضغط",
          requires_electrical_measurement=True),
    Check("CHK_FUEL_PRESSURE_TEST",
          "قياس ضغط دائرة الوقود بالجهاز",
          "workshop", False,
          safety_note_ar="خطر — دائرة الوقود تحت ضغط عالي وأي رذاذ بنزين قابل "
                         "للاشتعال. ورشة فقط",
          tools_ar="مقياس ضغط وقود",
          requires_fuel_system_access=True,
          requires_engine_running=True),
    Check("CHK_PARASITIC_DRAW_TEST",
          "قياس التسريب الكهربائي بالأمبير على الطرف السالب بعد ما العربية "
          "تنام تماماً",
          "workshop", False,
          safety_note_ar="بيتطلب فك طرف البطارية وتوصيل الجهاز على التوالي — "
                         "غلطة في التوصيل بتحرق الجهاز",
          tools_ar="أفوميتر بخاصية قياس الأمبير",
          requires_electrical_measurement=True),
    Check("CHK_COOLING_PRESSURE_TEST",
          "اختبار ضغط دائرة التبريد لتحديد مكان التسريب",
          "workshop", False,
          safety_note_ar="ورشة فقط والمحرك بارد", tools_ar="جهاز ضغط دورة التبريد",
          engine_must_be_cold=True),
    Check("CHK_BRAKE_INSPECTION_WORKSHOP",
          "فحص كامل لدائرة الفرامل: تيل، طنابير، كاليبرات، خراطيم، وتسريب",
          "workshop", False,
          safety_note_ar="بيتطلب رفع العربية وفك عجلات — ورشة فقط",
          requires_vehicle_lifting=True,
          requires_brake_disassembly=True),
    # Plugging in a scan tool is not hazardous; it is "moderate" only because
    # it needs a tool that reads the transmission module, not just engine codes.
    Check("CHK_TRANS_SCAN",
          "فحص أكواد وحدة التحكم في الفتيس بجهاز يدعم موديل العربية",
          "moderate", True, tools_ar="جهاز فحص يدعم وحدة الفتيس"),
    Check("CHK_ENGINE_MOUNT_VISUAL",
          "خلي حد يدوس بنزين خفيف والفتيس على N ولاحظ حركة المحرك في مكانه",
          "moderate", False,
          safety_note_ar="خلي إيدك بعيدة تماماً عن حيز المحرك وهو شغال",
          requires_engine_running=True),
)

CHECK_BY_ID: dict[str, Check] = {c.check_id: c for c in CHECKS}


# --------------------------------------------------------------------------
# Recommended actions
# --------------------------------------------------------------------------
ACTIONS: tuple[Action, ...] = (
    Action("ACT_STOP_AND_TOW",
           "أوقف في مكان آمن ومتكملش سواقة — اطلب ونش (سطحة) ينقل العربية",
           "immediate", "towing", mobility="tow_required"),
    Action("ACT_STOP_AND_COOL",
           "أوقف في مكان آمن واطفي المحرك وسيبه يبرد تماماً قبل أي فحص",
           "immediate", "roadside_assistance", mobility="no_movement"),
    Action("ACT_EVACUATE_AND_CALL",
           "انزل إنت واللي معاك من العربية وابعدوا عنها، وبلّغ الطوارئ لو في "
           "لهب أو ريحة حريق قوية",
           "immediate", "emergency_services", mobility="no_movement"),
    Action("ACT_ROADSIDE_ASSIST",
           "اطلب مساعدة على الطريق — متحاولش تصلح المشكلة بنفسك في الشارع",
           "immediate", "roadside_assistance", mobility="roadside_assistance"),
    Action("ACT_DRIVE_GENTLY_TO_WORKSHOP",
           "قلّل السرعة وامشي لأقرب ورشة على طول من غير ما تحمّل العربية",
           "same_day", "mechanic"),
    Action("ACT_OBD_FIRST",
           "اعمل فحص OBD الأول واقرأ الكود قبل ما تغيّر أي قطعة",
           "soon", "diagnostic_center"),
    Action("ACT_ELECTRICAL_WORKSHOP",
           "اعرض العربية على كهربائي سيارات لفحص دائرة الشحن والتوصيلات",
           "soon", "auto_electrician"),
    Action("ACT_MECHANIC_INSPECTION",
           "اعرض العربية على ميكانيكي لفحص السبب وتحديد القطعة المطلوبة",
           "soon", "mechanic"),
    Action("ACT_BRAKE_SPECIALIST",
           "اعرض دائرة الفرامل على فني فرامل متخصص قبل ما تستخدم العربية "
           "بشكل عادي",
           "immediate", "brake_specialist", mobility="tow_required"),
    Action("ACT_TRANSMISSION_SPECIALIST",
           "اعرض العربية على فني فتيس متخصص — الفحص الداخلي محتاج ورشة",
           "soon", "transmission_specialist"),
    Action("ACT_TIRE_SHOP",
           "روح مركز إطارات لفحص الترصيص والميزان وحالة الكاوتش",
           "soon", "tire_shop", mobility="drive_ok"),
    Action("ACT_AC_TECHNICIAN",
           "اعرض دائرة التكييف على فني تكييف سيارات",
           "soon", "ac_technician"),
    Action("ACT_ROUTINE_SERVICE",
           "اعمل الصيانة الدورية المتأخرة (بوجيهات، فلاتر، زيوت) وشوف الأعراض "
           "اتغيرت ولا لأ",
           "planned", "mechanic"),
    Action("ACT_MONITOR",
           "راقب العرض وسجّل إمتى بيحصل بالظبط — ده بيوفر وقت وفلوس في الورشة",
           "planned", "mechanic"),
)

ACTION_BY_ID: dict[str, Action] = {a.action_id: a for a in ACTIONS}
