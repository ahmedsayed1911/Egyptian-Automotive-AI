export type SafetyLevel = "normal" | "caution" | "urgent" | "critical" | string;

export interface ApiErrorDetail {
  code: string;
  message: string;
  retryable: boolean;
  request_id: string;
  details: Record<string, unknown>;
}

export interface Session {
  session_id: string;
  created_at: string;
  updated_at: string;
  expires_at: string;
  turn: number;
  vehicle: Record<string, string>;
}

export interface VehicleInput {
  make?: string;
  model?: string;
  year?: string;
  engine?: string;
  fuel_type?: string;
  transmission?: string;
  mileage?: string;
}

export interface DiagnosticQuestion {
  id: string;
  text_ar: string;
  options_ar: string[];
}

export interface Cause {
  id: string;
  name_ar: string;
  rank: number;
  confidence_band: string;
  likelihood: string;
  reasons: string[];
  service_type: string;
}

export interface SafeCheck {
  id: string;
  description_ar: string;
  difficulty: string;
  safety_note_ar: string;
}

export interface DiagnosticResponse {
  decision_type: string;
  message_ar: string;
  question: DiagnosticQuestion | null;
  safety: {
    level: SafetyLevel;
    stop_driving: boolean;
    red_flags: string[];
    codes: string[];
  };
  possible_causes: Cause[];
  user_safe_checks: SafeCheck[];
  service_routes: string[];
  match_quality: string;
  knowledge_status: string;
  session_id: string;
  turn: number;
  debug: Record<string, unknown> | null;
}

export interface VoiceResponse {
  status: string;
  session_id: string;
  original_transcript: string;
  normalized_transcript: string;
  transcript_confidence: number | null;
  decision: DiagnosticResponse | null;
  response_audio_url: string | null;
  response_audio_expires_in: number | null;
  error: { code: string; message: string; retryable: boolean } | null;
  debug?: Record<string, unknown> | null;
}

export type ChatEntry =
  | { id: string; role: "user"; text: string; source: "text" | "voice" }
  | {
      id: string;
      role: "assistant";
      diagnostic: DiagnosticResponse;
      audioUrl?: string;
    };
