import type { DiagnosticResponse, Session } from "../types";

export const session: Session = {
  session_id: "session-test-123",
  created_at: "2026-08-14T12:00:00+00:00",
  updated_at: "2026-08-14T12:00:00+00:00",
  expires_at: "2026-08-14T13:00:00+00:00",
  turn: 0,
  vehicle: {},
};

export const diagnostic: DiagnosticResponse = {
  decision_type: "DIFFERENTIAL",
  message_ar: "الأعراض ليها أكتر من سبب محتمل.\nهنمشي خطوة بخطوة.",
  question: {
    id: "Q_TEST",
    text_ar: "المشكلة بتحصل والعربية باردة؟",
    options_ar: ["أيوه", "لأ", "مش عارف"],
  },
  safety: {
    level: "caution",
    stop_driving: false,
    red_flags: [],
    codes: [],
  },
  possible_causes: [
    {
      id: "CAUSE_BATTERY",
      name_ar: "البطارية ضعيفة",
      rank: 1,
      confidence_band: "most_likely",
      likelihood: "common",
      reasons: [],
      service_type: "auto_electrician",
    },
  ],
  user_safe_checks: [
    {
      id: "CHECK_LIGHTS",
      description_ar: "بص على قوة نور التابلوه من غير ما تفك أي حاجة",
      difficulty: "easy",
      safety_note_ar: "",
    },
  ],
  service_routes: ["auto_electrician"],
  match_quality: "high_match",
  knowledge_status: "UNVALIDATED",
  session_id: session.session_id,
  turn: 1,
  debug: null,
};

export const criticalDiagnostic: DiagnosticResponse = {
  ...diagnostic,
  decision_type: "SAFETY_ALERT",
  message_ar: "ريحة بنزين قوية معناها احتمال تسريب وقود.",
  question: null,
  safety: {
    level: "critical",
    stop_driving: true,
    red_flags: ["RF_FUEL_SMELL"],
    codes: ["FUEL_SMELL"],
  },
  possible_causes: [],
  user_safe_checks: [],
  service_routes: ["emergency_services"],
};
