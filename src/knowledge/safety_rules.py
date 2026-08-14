"""Safety triage rules and reusable safety-message assets.

These are *knowledge assets*, not chatbot responses. The future assistant will
compose user-facing wording from them; here they only need to be correct,
reusable and unambiguous.

Two guarantees the rest of the pipeline relies on:

1. ``escalate`` is monotonic — a symptom's level is the maximum over its own
   presentation and every cause attached to it. Adding a cause can raise the
   level, never lower it.
2. ``stop_driving`` is implied by ``critical`` and by an explicit safety code.
   It is never inferred from a cause alone, because "this *could* be a brake
   fluid leak" is not the same claim as "stop the car now".
"""

from __future__ import annotations

from dataclasses import dataclass

from .schemas import SAFETY_LEVELS, SAFETY_ORDER, SafetyMessage


@dataclass(frozen=True)
class SafetyRule:
    safety_code: str
    level: str
    stop_driving: bool
    message_ar: str
    #: Short English gloss for reviewers who do not read Arabic.
    summary_en: str


SAFETY_RULES: tuple[SafetyRule, ...] = (
    SafetyRule(
        "BRAKE_PEDAL_TO_FLOOR",
        "critical",
        True,
        "الفرامل مش آمنة. لو الدواسة بتنزل للأخر أو بقت طرية، متكملش سواقة. "
        "أوقف في مكان آمن واطلب ونش أو فني يفحص دائرة الفرامل قبل ما تتحرك.",
        "Pedal sinking or spongy — hydraulic brake failure. Do not drive.",
    ),
    SafetyRule(
        "BRAKE_FLUID_LEAK",
        "critical",
        True,
        "لو في تسريب في زيت الفرامل، الفرامل ممكن تفصل تماماً من غير إنذار. "
        "متكملش سواقة واطلب ونش.",
        "Brake fluid leak — total brake loss possible without warning.",
    ),
    SafetyRule(
        "BRAKE_METAL_CONTACT",
        "urgent",
        False,
        "صوت حديد في حديد معناه إن التيل خلص تماماً والفرملة بقت ضعيفة "
        "والطنابير بتتأذى. قلّل السرعة وروح لأقرب ورشة فوراً.",
        "Metal-on-metal braking — pads fully worn, braking distance increased.",
    ),
    SafetyRule(
        "BRAKE_HARD_PEDAL",
        "urgent",
        False,
        "الدواسة المحجرة معناها إن مساعد الفرامل مش شغال، فمسافة الوقوف "
        "بتطول جداً. سُق بحذر شديد وبسرعة قليلة لأقرب ورشة.",
        "Hard pedal — no brake assist, greatly increased stopping distance.",
    ),
    SafetyRule(
        "OVERHEATING_RED_ZONE",
        "critical",
        True,
        "أوقف العربية في مكان آمن واطفئ المحرك. لا تفتح غطاء الردياتير أو "
        "قربة المياه والمحرك ساخن — البخار المضغوط بيسبب حروق. استنى المحرك "
        "يبرد تماماً قبل أي فحص.",
        "Temperature in the red — stop, switch off, do not open the cap hot.",
    ),
    SafetyRule(
        "OVERHEATING_GENERAL",
        "urgent",
        False,
        "ارتفاع الحرارة المتكرر بيبوّظ وش السلندر والمحرك. متكملش مشاوير طويلة "
        "واكشف على مستوى المياه والمروحة في أقرب وقت.",
        "Repeated overheating risks head gasket and engine damage.",
    ),
    SafetyRule(
        "SMOKE_FROM_BONNET",
        "critical",
        True,
        "دخان من تحت الكبوت ممكن يكون بخار مياه أو زيت على أجزاء ساخنة أو "
        "بداية حريق. أوقف بعيد عن الطريق، اطفي المحرك، وانزل من العربية. "
        "متفتحش الكبوت لو شايف لهب أو ريحة حريق قوية.",
        "Smoke from bonnet — possible fire. Stop, switch off, exit the vehicle.",
    ),
    SafetyRule(
        "BURNING_SMELL",
        "urgent",
        False,
        "ريحة شياط أو حريق معناها احتكاك أو تسخين زايد في مكان ما. أوقف في "
        "مكان آمن وافحص قبل ما تكمل.",
        "Burning smell — overheating component or electrical fault.",
    ),
    SafetyRule(
        "FUEL_SMELL",
        "critical",
        True,
        "ريحة بنزين قوية معناها احتمال تسريب وقود. أوقف بعيد عن أي مصدر نار، "
        "متشغلش ومتطفيش أي حاجة كهربائية، وابعد عن العربية واطلب متخصص.",
        "Fuel smell — possible leak, fire risk. Stop away from ignition sources.",
    ),
    SafetyRule(
        "ELECTRICAL_BURNING",
        "critical",
        True,
        "ريحة كهربا محروقة أو دخان من التابلوه معناها قفلة كهربائية. افصل "
        "الكونتاكت فوراً وأوقف، وافصل طرف البطارية لو تقدر بأمان.",
        "Electrical burning smell — short circuit, fire risk.",
    ),
    SafetyRule(
        "STEERING_ASSIST_LOSS",
        "urgent",
        False,
        "لو الدركسيون تقل فجأة وأنت ماشي، مسك الطارة بإيديك الاتنين وقلّل "
        "السرعة تدريجياً وأوقف في مكان آمن. التوجيه هيفضل شغال بس محتاج "
        "مجهود أكبر بكتير.",
        "Sudden loss of steering assist — still steerable but much heavier.",
    ),
    SafetyRule(
        "BELT_FAILURE_COMBO",
        "critical",
        True,
        "لمبة الشحن + الدركسيون التقيل مع بعض غالباً معناها إن سير الكماليات "
        "اتقطع. السير ده بيدير الدينامو والباور وفي كتير من العربيات طلمبة "
        "المياه كمان — يعني المحرك هيسخن بسرعة. أوقف في أقرب مكان آمن.",
        "Charge lamp + heavy steering = broken accessory belt; overheating "
        "follows quickly on engines where it also drives the water pump.",
    ),
    SafetyRule(
        "STALL_WHILE_DRIVING",
        "urgent",
        False,
        "توقف المحرك فجأة وأنت ماشي بيفقّدك الباور والفرامل المساعدة. لو حصل، "
        "أشّر واخرج بالعربية لجنب الطريق. متأجلش الفحص — ده عطل خطر على "
        "الطريق السريع.",
        "Stalling in traffic — loses power steering and brake assist.",
    ),
    SafetyRule(
        "TRANSMISSION_OVERHEAT",
        "urgent",
        False,
        "حرارة الفتيس العالية أو ريحة شياط الزيت بتوصل لتلف داخلي سريع. "
        "أوقف وسيبه يبرد، ومتجرش أو تحمّل العربية لحد ما يتفحص.",
        "Transmission overheating — rapid internal damage if driving continues.",
    ),
    SafetyRule(
        "WHITE_SMOKE_COOLANT",
        "urgent",
        False,
        "دخان أبيض كثيف ومستمر مع نقص في المياه ممكن يكون مياه بتدخل غرفة "
        "الاحتراق. متكملش سواقة كتير — ده بيبوّظ المحرك.",
        "Persistent white smoke + coolant loss — possible head gasket failure.",
    ),
    # ---- Phase 2.5 additions ---------------------------------------------
    # Every `urgent` entry needs wording of its own. Without these the
    # assistant would have to improvise on exactly the entries where improvised
    # wording is most dangerous.
    SafetyRule(
        "BRAKE_PERFORMANCE_REDUCED",
        "urgent",
        False,
        "الفرامل لسه شغالة بس كفاءتها أقل من الطبيعي. سُق بسرعة أقل وسيب مسافة "
        "أكبر قدامك، وافحص الفرامل في أقرب وقت — متأجلهاش.",
        "Braking still works but is degraded; slow down, extend following "
        "distance, inspect soon.",
    ),
    SafetyRule(
        "CHARGING_FAILURE_LIMITED_RANGE",
        "urgent",
        False,
        "العربية دلوقتي شغالة على البطارية لوحدها، يعني ممكن تقف في أي مكان "
        "خلال وقت قصير. اطفي أي حمل كهربائي مش ضروري وروح لأقرب مكان فحص، "
        "ومتخرجش بيها مشوار طويل.",
        "Running on the battery alone — limited range, could stop anywhere.",
    ),
    SafetyRule(
        "DRIVE_LOSS_RISK",
        "urgent",
        False,
        "نقل الحركة ممكن يفقد السحب فجأة وأنت ماشي. متجرش ومتحمّلش العربية، "
        "وابعد عن الطرق السريعة لحد ما تتفحص.",
        "Drive may be lost without warning; avoid loading and high-speed roads.",
    ),
    # No symptom string in the inventory mentions these, but the red-flag layer
    # needs wording for them the moment a driver volunteers one.
    SafetyRule(
        "OIL_PRESSURE_LOSS",
        "critical",
        True,
        "لمبة ضغط الزيت الحمرا معناها إن الزيت مش واصل لأجزاء المحرك. اطفي "
        "المحرك فوراً في أقرب مكان آمن ومتشغلوش تاني — كل ثانية تشغيل زيادة "
        "بتزوّد التلف. اطلب ونش.",
        "Red oil pressure lamp — shut the engine down now, do not restart, tow.",
    ),
    SafetyRule(
        "WHEEL_INSTABILITY",
        "critical",
        True,
        "لو العجلة بتتهز بعنف أو بتسمع خبط قوي منها، قلّل السرعة بالتدريج "
        "وأوقف في مكان آمن. متكملش سواقة — العجلة ممكن تفلت.",
        "Violent wheel wobble or knocking — stop; the wheel may detach.",
    ),
    SafetyRule(
        "WARNING_LAMP_DIAGNOSTIC",
        "attention",
        False,
        "لمبة التحذير معناها إن الكمبيوتر سجّل كود عطل. اعمل فحص OBD الأول — "
        "تغيير قطع من غير قراءة الكود بيضيع فلوس ووقت.",
        "Warning lamp — read the stored code before replacing anything.",
    ),
)

SAFETY_RULE_BY_CODE: dict[str, SafetyRule] = {r.safety_code: r for r in SAFETY_RULES}
SAFETY_CODES: frozenset[str] = frozenset(SAFETY_RULE_BY_CODE)


def escalate(current: str, candidate: str) -> str:
    """Return the more severe of two safety levels."""
    if current not in SAFETY_ORDER:
        return candidate if candidate in SAFETY_ORDER else "normal"
    if candidate not in SAFETY_ORDER:
        return current
    return current if SAFETY_ORDER[current] >= SAFETY_ORDER[candidate] else candidate


def level_for_codes(codes) -> str:
    level = "normal"
    for code in codes:
        rule = SAFETY_RULE_BY_CODE.get(code)
        if rule:
            level = escalate(level, rule.level)
    return level


def stop_driving_for_codes(codes) -> bool:
    return any(
        SAFETY_RULE_BY_CODE[c].stop_driving
        for c in codes
        if c in SAFETY_RULE_BY_CODE
    )


def is_valid_safety_level(level: str) -> bool:
    return level in SAFETY_LEVELS


def safety_messages() -> list[SafetyMessage]:
    """Export the rule set as schema objects for the KB payload."""
    return [
        SafetyMessage(r.safety_code, r.level, r.stop_driving, r.message_ar)
        for r in SAFETY_RULES
    ]
