import {
  AlertTriangle,
  CheckCircle2,
  ChevronLeft,
  CircleHelp,
  Route,
  Wrench,
} from "lucide-react";
import type { DiagnosticResponse } from "../types";
import { SafetyBanner } from "./SafetyBanner";

const bandLabels: Record<string, string> = {
  most_likely: "الأقرب حسب الأعراض",
  more_likely: "احتمال أقوى",
  possible: "احتمال وارد",
  less_likely: "احتمال أضعف",
  ruled_out: "مستبعد حاليًا",
};

const routeLabels: Record<string, string> = {
  emergency_services: "مساعدة طوارئ أو ونش",
  general_mechanic: "ميكانيكي عام",
  auto_electrician: "كهربائي سيارات",
  brake_specialist: "متخصص فرامل",
  tire_specialist: "متخصص إطارات وعفشة",
  cooling_specialist: "متخصص تبريد",
  transmission_specialist: "متخصص فتيس",
  fuel_injection_specialist: "متخصص حقن ووقود",
  ac_specialist: "متخصص تكييف",
};

interface DecisionPanelProps {
  diagnostic: DiagnosticResponse;
  audioUrl?: string;
  onAnswer: (answer: string) => void;
  disabled?: boolean;
}

export function DecisionPanel({
  diagnostic,
  audioUrl,
  onAnswer,
  disabled = false,
}: DecisionPanelProps) {
  const paragraphs = diagnostic.message_ar.split("\n").filter(Boolean);

  return (
    <article className="assistant-card">
      <SafetyBanner diagnostic={diagnostic} />

      <div className="assistant-card__message">
        {paragraphs.map((paragraph, index) => (
          <p key={`${paragraph}-${index}`}>{paragraph}</p>
        ))}
      </div>

      {audioUrl && (
        <audio className="response-audio" controls src={audioUrl}>
          متصفحك لا يدعم تشغيل الصوت.
        </audio>
      )}

      {diagnostic.question && (
        <section className="decision-section decision-question">
          <div className="decision-section__title">
            <CircleHelp size={19} aria-hidden="true" />
            <h3>{diagnostic.question.text_ar}</h3>
          </div>
          <div className="answer-options" role="group" aria-label="اختيارات الإجابة">
            {diagnostic.question.options_ar.map((option) => (
              <button
                className="answer-chip"
                type="button"
                key={option}
                onClick={() => onAnswer(option)}
                disabled={disabled}
              >
                {option}
                <ChevronLeft size={16} aria-hidden="true" />
              </button>
            ))}
          </div>
        </section>
      )}

      {diagnostic.possible_causes.length > 0 && (
        <section className="decision-section">
          <div className="decision-section__title">
            <Wrench size={19} aria-hidden="true" />
            <h3>أسباب محتملة</h3>
          </div>
          <ol className="cause-list">
            {diagnostic.possible_causes.map((cause) => (
              <li key={cause.id}>
                <span className="cause-rank">{cause.rank}</span>
                <div>
                  <strong>{cause.name_ar}</strong>
                  <span className={`band band--${cause.confidence_band}`}>
                    {bandLabels[cause.confidence_band] ?? cause.confidence_band}
                  </span>
                </div>
              </li>
            ))}
          </ol>
          <p className="section-caveat">
            الترتيب مبدئي حسب وصفك، مش نسبة مؤكدة ولا بديل عن الفحص.
          </p>
        </section>
      )}

      {diagnostic.user_safe_checks.length > 0 && (
        <section className="decision-section">
          <div className="decision-section__title">
            <CheckCircle2 size={19} aria-hidden="true" />
            <h3>حاجات آمنة تقدر تراجعها</h3>
          </div>
          <ul className="check-list">
            {diagnostic.user_safe_checks.map((check) => (
              <li key={check.id}>
                <CheckCircle2 size={17} aria-hidden="true" />
                <div>
                  <span>{check.description_ar}</span>
                  {check.safety_note_ar && <small>{check.safety_note_ar}</small>}
                </div>
              </li>
            ))}
          </ul>
        </section>
      )}

      {diagnostic.service_routes.length > 0 && (
        <section className="decision-section decision-route">
          <div className="decision-section__title">
            <Route size={19} aria-hidden="true" />
            <h3>الجهة المناسبة للفحص</h3>
          </div>
          <div className="route-tags">
            {diagnostic.service_routes.map((route) => (
              <span key={route}>{routeLabels[route] ?? route.replaceAll("_", " ")}</span>
            ))}
          </div>
        </section>
      )}

      {diagnostic.knowledge_status !== "VALIDATED" && (
        <p className="knowledge-inline">
          <AlertTriangle size={15} aria-hidden="true" />
          المعلومات دي لسه غير مراجَعة من ميكانيكي مؤهل.
        </p>
      )}

      {diagnostic.debug && (
        <details className="debug-panel">
          <summary>تفاصيل المطوّر</summary>
          <pre dir="ltr">{JSON.stringify(diagnostic.debug, null, 2)}</pre>
        </details>
      )}
    </article>
  );
}
