"""Egyptian Arabic rendering of engine decisions.

Templates only — no generation. The engine decides *what* to say; this module
decides how to word it, and every string is fixed text with slots. That is
deliberate: a template cannot invent a cause.

Tone: professional and plain. Enough dialect that it reads as a person from
Cairo, not so much that it reads as a caricature.
"""

from __future__ import annotations

from src.knowledge.cause_ontology import CAUSE_BY_ID
from src.knowledge.families import SERVICE_TYPES

from .schemas import Decision, RecommendedCheckView, ScoredCause

BAND_AR = {
    "most_likely": "الأقرب",
    "more_likely": "مرجّح",
    "possible": "وارد",
    "less_likely": "أقل احتمالاً",
    "ruled_out": "مستبعد",
}

SAFETY_AR = {
    "normal": "عادي",
    "attention": "محتاج انتباه",
    "urgent": "محتاج تصرف سريع",
    "critical": "خطر",
}


def render_question(question_ar: str, options: list[str], turn: int) -> str:
    opener = "محتاج أعرف حاجة الأول." if turn <= 1 else "تمام."
    body = f"{opener} {question_ar}"
    if options and len(options) > 2:
        body += "\n(" + " / ".join(options) + ")"
    return body


def render_safety_alert(message_ar: str, stop_driving: bool,
                        red_flag_labels: list[str]) -> str:
    lines: list[str] = []
    if stop_driving:
        lines.append("⚠️ الحالة دي ماينفعش تكمل بيها سواقة.")
    else:
        lines.append("⚠️ خد بالك — الموضوع ده محتاج تصرف سريع.")
    if message_ar:
        lines.append(message_ar)
    if red_flag_labels:
        lines.append("اللي خلاني أقول كده: " + "، ".join(red_flag_labels) + ".")
    lines.append("لما تبقى في مكان آمن، أقدر أساعدك نشوف السبب.")
    return "\n".join(lines)


def render_differential(causes: list[ScoredCause],
                        checks: list[RecommendedCheckView],
                        workshop_checks: list[RecommendedCheckView],
                        service_route: list[str],
                        knowledge_status: str) -> str:
    live = [c for c in causes if c.confidence_band != "ruled_out"][:4]
    lines = ["أقرب الاحتمالات دلوقتي حسب اللي وصفته:"]
    for cause in live:
        name = (CAUSE_BY_ID[cause.cause_id].canonical_name_ar
                if cause.cause_id in CAUSE_BY_ID else cause.cause_id)
        lines.append(f"{cause.rank}. {name} — {BAND_AR.get(cause.confidence_band, '')}")

    if checks:
        lines.append("")
        lines.append("حاجات تقدر تشوفها بنفسك بأمان:")
        for check in checks:
            line = f"• {check.description_ar}"
            if check.safety_note_ar:
                line += f"\n   ⚠️ {check.safety_note_ar}"
            lines.append(line)

    if workshop_checks:
        lines.append("")
        lines.append("والحاجات دي محتاجة ورشة، متعملهاش بنفسك:")
        for check in workshop_checks:
            lines.append(f"• {check.description_ar}")

    if service_route:
        labels = [SERVICE_TYPES.get(r, r) for r in service_route[:3]]
        lines.append("")
        lines.append("أقرب جهة تروح لها: " + "، ".join(labels) + ".")

    if knowledge_status != "VALIDATED":
        lines.append("")
        lines.append("ملحوظة: ده ترشيح أولي مبني على قاعدة معرفة لسه "
                     "ماتراجعتش من فني معتمد — يفضل تأكيد الفني قبل أي تغيير قطع.")
    return "\n".join(lines)


def render_needs_more_information(labels: list[str]) -> str:
    if labels:
        return ("محتاج تفاصيل أكتر عشان أقدر أساعدك. "
                "ممكن تقولي العرض بيحصل إمتى بالظبط وإيه اللي بيزوّده؟")
    return ("مش واصلني العرض بالظبط. ممكن توصف اللي بيحصل بالتفصيل؟ "
            "مثلاً: العربية بتعمل إيه، وإمتى بيحصل ده؟")


def render_clarification(families_ar: list[str]) -> str:
    if not families_ar:
        return render_needs_more_information([])
    options = "، ".join(families_ar)
    return f"قبل ما نكمل — المشكلة أقرب لأنهي حاجة: {options}؟"


def render_low_confidence(text: str) -> str:
    return ("مش قادر أحدد العرض من الوصف ده بدقة. "
            "ممكن توصفه بطريقة تانية؟ يهمني أعرف الصوت أو الإحساس جاي منين "
            "وإمتى بيظهر.")


def render_out_of_scope() -> str:
    return ("المساعد ده متخصص في أعطال السيارات بس. "
            "لو عندك مشكلة في العربية قولي عليها وأنا معاك.")


def render_maintenance_query() -> str:
    return ("سؤالك ده عن الصيانة الدورية مش عن عطل. "
            "الرجوع لكتالوج الشركة أو الورشة المعتمدة هو المصدر الصح للمواعيد "
            "والمواصفات. لو في عرض أو صوت مش طبيعي في العربية، قولي عليه.")


def render_greeting() -> str:
    return ("أهلاً بيك. قولي العربية بتعمل إيه بالظبط وأنا هساعدك نوصل "
            "لأقرب سبب.")


def render_refer_to_workshop(reason_ar: str) -> str:
    return ("الخطوة الجاية محتاجة أجهزة ورشة. " + reason_ar).strip()


def render(decision: Decision) -> str:
    """Single entry point used by the CLI and by tests."""
    if decision.message_ar:
        return decision.message_ar
    return ""
