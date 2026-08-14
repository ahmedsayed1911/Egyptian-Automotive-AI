import { AlertOctagon, AlertTriangle, ShieldCheck } from "lucide-react";
import type { DiagnosticResponse } from "../types";

interface SafetyBannerProps {
  diagnostic: DiagnosticResponse;
}

export function SafetyBanner({ diagnostic }: SafetyBannerProps) {
  const { safety } = diagnostic;
  const critical = safety.stop_driving || safety.level === "critical";
  const urgent = safety.level === "urgent";
  const Icon = critical ? AlertOctagon : urgent ? AlertTriangle : ShieldCheck;
  const title = critical
    ? "ما تسوقش العربية"
    : urgent
      ? "الحالة محتاجة تصرّف سريع"
      : "تنبيه أمان";

  if (!critical && !urgent && safety.level === "normal") return null;

  return (
    <section
      className={`safety-banner ${critical ? "safety-banner--critical" : "safety-banner--urgent"}`}
      role="alert"
      aria-label={title}
    >
      <span className="safety-banner__icon" aria-hidden="true">
        <Icon size={26} strokeWidth={2.2} />
      </span>
      <div>
        <strong>{title}</strong>
        <p>
          {critical
            ? "قف في مكان آمن واتبع تعليمات الأمان اللي تحت. اطلب مساعدة متخصصة بدل ما تتحرك بالعربية."
            : "قلّل استخدام العربية وخلي الفحص عند متخصص أولوية."}
        </p>
      </div>
    </section>
  );
}
