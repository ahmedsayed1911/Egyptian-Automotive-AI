import { BatteryCharging, Gauge, MessageCircle, ThermometerSun } from "lucide-react";

interface WelcomeProps {
  onSuggestion: (message: string) => void;
}

const suggestions = [
  { icon: Gauge, label: "الفرامل طرية وبتنزل للآخر" },
  { icon: ThermometerSun, label: "العربية بتسخن في الزحمة" },
  { icon: BatteryCharging, label: "العربية مش بتدور والبطارية نايمة" },
];

export function Welcome({ onSuggestion }: WelcomeProps) {
  return (
    <section className="welcome" aria-labelledby="welcome-title">
      <span className="welcome__mark" aria-hidden="true">
        <MessageCircle size={28} />
      </span>
      <p className="eyebrow">ابدأ من اللي لاحظته</p>
      <h2 id="welcome-title">إيه اللي متغيّر في عربيتك؟</h2>
      <p>
        احكي بالعامية زي ما تحب. قول إمتى المشكلة بتظهر، في صوت أو ريحة أو لمبة،
        وهل العربية واقفة في مكان آمن دلوقتي.
      </p>
      <div className="suggestions" aria-label="أمثلة سريعة">
        {suggestions.map(({ icon: Icon, label }) => (
          <button type="button" key={label} onClick={() => onSuggestion(label)}>
            <Icon size={18} aria-hidden="true" />
            {label}
          </button>
        ))}
      </div>
    </section>
  );
}
