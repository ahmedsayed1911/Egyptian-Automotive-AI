import {
  Bug,
  Car,
  Headphones,
  Plus,
  RefreshCw,
  ShieldAlert,
  Volume2,
  X,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api, ApiClientError } from "./api/client";
import { Composer } from "./components/Composer";
import { DecisionPanel } from "./components/DecisionPanel";
import { VehiclePanel } from "./components/VehiclePanel";
import { Welcome } from "./components/Welcome";
import type { ChatEntry, DiagnosticResponse, Session, VehicleInput } from "./types";

const SESSION_KEY = "automotive.session_id";
const PREFERENCES_KEY = "automotive.preferences";

interface Preferences {
  debug: boolean;
  synthesize: boolean;
}

function loadPreferences(): Preferences {
  try {
    const value = JSON.parse(localStorage.getItem(PREFERENCES_KEY) ?? "{}") as Partial<Preferences>;
    return { debug: Boolean(value.debug), synthesize: Boolean(value.synthesize) };
  } catch {
    return { debug: false, synthesize: false };
  }
}

function friendlyError(error: unknown): string {
  if (error instanceof ApiClientError) {
    const known: Record<string, string> = {
      SESSION_NOT_FOUND: "الجلسة انتهت. فتحنا جلسة جديدة علشان تكمّل.",
      MESSAGE_TOO_LONG: "الرسالة طويلة قوي. اختصر الوصف وجرب تاني.",
      AUDIO_TOO_LARGE: "التسجيل أطول أو أكبر من الحد المسموح. سجّل مقطع أقصر.",
      AUDIO_TOO_LONG: "التسجيل طويل. جرّب وصف مختصر للمشكلة.",
      EMPTY_AUDIO: "التسجيل طلع فاضي. سجّل مقطع جديد.",
      AUDIO_TOO_SHORT: "التسجيل قصير جدًا. سجّل وصف أطول شوية وجرب تاني.",
      UNSUPPORTED_AUDIO_FORMAT: "صيغة التسجيل مش مدعومة. جرّب متصفح مختلف أو اكتب الوصف.",
      UNSUPPORTED_AUDIO_CODEC: "ترميز التسجيل مش مدعوم. جرّب متصفح مختلف أو استخدم الكتابة.",
      AUDIO_TYPE_MISMATCH: "المتصفح بعت صيغة صوت غير متوقعة. جرّب الكتابة بدل التسجيل.",
      RATE_LIMITED: "في طلبات كتير بسرعة. استنى لحظة وجرب تاني.",
      CORE_UNAVAILABLE: "خدمة التشخيص مش جاهزة دلوقتي. جرّب بعد شوية.",
    };
    return known[error.code] ?? `حصلت مشكلة في الاتصال. جرّب تاني. ${error.requestId ? `(رقم الطلب: ${error.requestId})` : ""}`;
  }
  return "الاتصال بالخدمة وقف للحظة. راجع إن الخدمة شغالة وجرب تاني.";
}

function voiceFailureMessage(code?: string): string {
  const messages: Record<string, string> = {
    NO_SPEECH_DETECTED: "ماسمعناش كلام واضح في التسجيل. اتأكد إن الميكروفون شغال وجرب تاني.",
    EMPTY_AUDIO: "التسجيل طلع فاضي. سجّل مقطع جديد.",
    AUDIO_TOO_SHORT: "التسجيل قصير جدًا. سجّل وصف أطول شوية وجرب تاني.",
    VOICE_TRANSCRIPTION_FAILED: "ماقدرناش نفهم التسجيل. جرّب مكان أهدى أو اكتب الوصف.",
    LOW_TRANSCRIPTION_CONFIDENCE: "الصوت اتسمع لكن الكلام مش واضح كفاية. جرّب تاني أو اكتب الوصف.",
    STT_UNAVAILABLE: "تحويل الصوت مش متاح دلوقتي. استخدم الكتابة مؤقتًا.",
    STT_MODEL_UNAVAILABLE: "تحويل الصوت مش متاح دلوقتي. استخدم الكتابة مؤقتًا.",
    UNSUPPORTED_AUDIO_FORMAT: "صيغة التسجيل مش مدعومة. جرّب متصفح مختلف أو اكتب الوصف.",
    UNSUPPORTED_AUDIO_CODEC: "ترميز التسجيل مش مدعوم. استخدم الكتابة مؤقتًا.",
    CORRUPTED_AUDIO: "التسجيل وصل بشكل غير سليم. سجّل مقطع جديد.",
  };
  return messages[code ?? ""] ?? "ماقدرناش نعالج الرسالة الصوتية. جرّب تاني أو استخدم الكتابة.";
}

function id(prefix: string): string {
  return `${prefix}-${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

export default function App() {
  const [session, setSession] = useState<Session | null>(null);
  const [entries, setEntries] = useState<ChatEntry[]>([]);
  const [busy, setBusy] = useState(false);
  const [initializing, setInitializing] = useState(true);
  const [error, setError] = useState("");
  const [preferences, setPreferences] = useState<Preferences>(loadPreferences);
  const sessionRef = useRef<Session | null>(null);
  const sessionPromise = useRef<Promise<Session> | null>(null);
  const feedEnd = useRef<HTMLDivElement | null>(null);

  const rememberSession = useCallback((next: Session) => {
    sessionRef.current = next;
    setSession(next);
    localStorage.setItem(SESSION_KEY, next.session_id);
    return next;
  }, []);

  const createSession = useCallback(async () => {
    const next = await api.createSession();
    return rememberSession(next);
  }, [rememberSession]);

  const ensureSession = useCallback(async (): Promise<Session> => {
    if (sessionRef.current) return sessionRef.current;
    if (sessionPromise.current) return sessionPromise.current;
    sessionPromise.current = (async () => {
      const stored = localStorage.getItem(SESSION_KEY);
      if (stored) {
        try {
          return rememberSession(await api.getSession(stored));
        } catch {
          localStorage.removeItem(SESSION_KEY);
        }
      }
      return createSession();
    })();
    try {
      return await sessionPromise.current;
    } finally {
      sessionPromise.current = null;
    }
  }, [createSession, rememberSession]);

  useEffect(() => {
    let active = true;
    ensureSession()
      .catch((cause) => {
        if (active) setError(friendlyError(cause));
      })
      .finally(() => {
        if (active) setInitializing(false);
      });
    return () => {
      active = false;
    };
  }, [ensureSession]);

  useEffect(() => {
    feedEnd.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [entries, busy]);

  useEffect(() => {
    localStorage.setItem(PREFERENCES_KEY, JSON.stringify(preferences));
  }, [preferences]);

  const requestDiagnosis = useCallback(
    async (message: string): Promise<DiagnosticResponse> => {
      let activeSession = await ensureSession();
      try {
        return await api.chat(activeSession.session_id, message, preferences.debug);
      } catch (cause) {
        if (cause instanceof ApiClientError && cause.code === "SESSION_NOT_FOUND") {
          sessionRef.current = null;
          activeSession = await createSession();
          return api.chat(activeSession.session_id, message, preferences.debug);
        }
        throw cause;
      }
    },
    [createSession, ensureSession, preferences.debug],
  );

  const sendText = useCallback(
    async (message: string) => {
      if (busy) return;
      setError("");
      setBusy(true);
      setEntries((current) => [...current, { id: id("user"), role: "user", text: message, source: "text" }]);
      try {
        const diagnostic = await requestDiagnosis(message);
        setEntries((current) => [...current, { id: id("assistant"), role: "assistant", diagnostic }]);
      } catch (cause) {
        setError(friendlyError(cause));
      } finally {
        setBusy(false);
      }
    },
    [busy, requestDiagnosis],
  );

  const sendVoice = useCallback(
    async (blob: Blob, filename: string) => {
      if (busy) return;
      setError("");
      setBusy(true);
      try {
        let activeSession = await ensureSession();
        let result;
        try {
          result = await api.voice(
            activeSession.session_id,
            blob,
            filename,
            preferences.debug,
            preferences.synthesize,
          );
        } catch (cause) {
          if (cause instanceof ApiClientError && cause.code === "SESSION_NOT_FOUND") {
            sessionRef.current = null;
            activeSession = await createSession();
            result = await api.voice(
              activeSession.session_id,
              blob,
              filename,
              preferences.debug,
              preferences.synthesize,
            );
          } else {
            throw cause;
          }
        }
        if (result.original_transcript) {
          setEntries((current) => [
            ...current,
            {
              id: id("voice-user"),
              role: "user",
              text: result.original_transcript,
              source: "voice",
            },
          ]);
        }
        if (result.decision) {
          setEntries((current) => [
            ...current,
            {
              id: id("voice-assistant"),
              role: "assistant",
              diagnostic: result.decision!,
              audioUrl: result.response_audio_url
                ? api.audioUrl(result.response_audio_url)
                : undefined,
            },
          ]);
        }
        if (result.error && !result.decision) setError(voiceFailureMessage(result.error.code));
        if (result.error?.code === "TTS_UNAVAILABLE") {
          setError("الرد النصي جاهز، لكن تشغيله بالصوت مش متاح دلوقتي.");
        }
      } catch (cause) {
        setError(friendlyError(cause));
      } finally {
        setBusy(false);
      }
    },
    [busy, createSession, ensureSession, preferences.debug, preferences.synthesize],
  );

  const reset = async () => {
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      const current = await ensureSession();
      const result = await api.resetSession(current.session_id);
      rememberSession(result.session);
      setEntries([]);
    } catch (cause) {
      sessionRef.current = null;
      try {
        await createSession();
        setEntries([]);
      } catch (retryCause) {
        setError(friendlyError(retryCause ?? cause));
      }
    } finally {
      setBusy(false);
    }
  };

  const saveVehicle = async (vehicle: VehicleInput) => {
    try {
      const current = await ensureSession();
      rememberSession(await api.updateVehicle(current.session_id, vehicle));
    } catch (cause) {
      setError(friendlyError(cause));
    }
  };

  const latestDiagnostic = useMemo(
    () =>
      [...entries]
        .reverse()
        .find((entry): entry is Extract<ChatEntry, { role: "assistant" }> => entry.role === "assistant")
        ?.diagnostic,
    [entries],
  );
  const stopDriving = Boolean(latestDiagnostic?.safety.stop_driving);

  return (
    <div className="app-shell">
      <a className="skip-link" href="#conversation">
        تخطّي للمحادثة
      </a>

      {stopDriving && (
        <div className="global-emergency" role="alert">
          <ShieldAlert size={19} aria-hidden="true" />
          <strong>ما تسوقش العربية.</strong>
          <span>قف في مكان آمن واطلب مساعدة متخصصة.</span>
        </div>
      )}

      <header className="topbar">
        <div className="topbar__inner">
          <a className="brand" href="#conversation" aria-label="اطمّن على عربيتك، الرئيسية">
            <span className="brand__mark" aria-hidden="true">
              <Car size={24} strokeWidth={2.2} />
            </span>
            <span>
              <strong>اطمّن على عربيتك</strong>
              <small>مساعد تشخيص مبدئي</small>
            </span>
          </a>
          <div className="topbar__actions">
            <label className="preference-toggle" title="إظهار معلومات تقنية مفيدة للتطوير">
              <Bug size={16} aria-hidden="true" />
              <span>وضع المطوّر</span>
              <input
                type="checkbox"
                checked={preferences.debug}
                onChange={(event) =>
                  setPreferences((current) => ({ ...current, debug: event.target.checked }))
                }
              />
            </label>
            <label className="preference-toggle preference-toggle--audio" title="محاولة نطق الرد لو الخدمة متاحة">
              <Volume2 size={16} aria-hidden="true" />
              <span>رد صوتي</span>
              <input
                type="checkbox"
                checked={preferences.synthesize}
                onChange={(event) =>
                  setPreferences((current) => ({ ...current, synthesize: event.target.checked }))
                }
              />
            </label>
            <button className="new-session" type="button" onClick={reset} disabled={busy}>
              <Plus size={17} aria-hidden="true" />
              محادثة جديدة
            </button>
          </div>
        </div>
      </header>

      <div className="review-notice" role="note">
        <ShieldAlert size={17} aria-hidden="true" />
        <span>
          قاعدة المعرفة <strong>غير مراجَعة من ميكانيكي مؤهل</strong> حتى الآن. النتائج إرشاد
          مبدئي وليست تشخيصًا مؤكدًا.
        </span>
      </div>

      <main id="conversation" className="workspace">
        <div className="conversation-card">
          <div className="conversation-heading">
            <div>
              <p className="eyebrow">محادثة خاصة مؤقتة</p>
              <h1>خلّينا نفهم العَرَض خطوة بخطوة</h1>
            </div>
            <span className="session-status">
              <span className={initializing || error ? "status-dot status-dot--idle" : "status-dot"} />
              {initializing ? "بنوصل بالخدمة…" : error ? "الاتصال محتاج مراجعة" : "جاهز"}
            </span>
          </div>

          <VehiclePanel vehicle={session?.vehicle ?? {}} onSave={saveVehicle} disabled={busy || initializing} />

          {error && (
            <div className="error-banner" role="alert">
              <AlertContent message={error} />
              <button type="button" onClick={() => setError("")} aria-label="إغلاق التنبيه">
                <X size={18} aria-hidden="true" />
              </button>
            </div>
          )}

          <section className="feed" aria-label="محادثة التشخيص" aria-busy={busy}>
            {entries.length === 0 && !initializing && <Welcome onSuggestion={sendText} />}
            {initializing && (
              <div className="initial-loader" role="status">
                <RefreshCw className="spin" size={23} aria-hidden="true" />
                <span>بنجهّز المحادثة…</span>
              </div>
            )}
            {entries.map((entry) =>
              entry.role === "user" ? (
                <div className="message-row message-row--user" key={entry.id}>
                  <div className="user-message">
                    {entry.source === "voice" && (
                      <span className="voice-transcript-label">
                        <Headphones size={13} aria-hidden="true" /> نص التسجيل
                      </span>
                    )}
                    <p>{entry.text}</p>
                  </div>
                </div>
              ) : (
                <div className="message-row message-row--assistant" key={entry.id}>
                  <span className="assistant-avatar" aria-hidden="true">
                    <Car size={18} />
                  </span>
                  <DecisionPanel
                    diagnostic={entry.diagnostic}
                    audioUrl={entry.audioUrl}
                    onAnswer={sendText}
                    disabled={busy}
                  />
                </div>
              ),
            )}
            {busy && (
              <div className="thinking" role="status" aria-live="polite">
                <span />
                <span />
                <span />
                <em>بنراجع وصفك بحذر…</em>
              </div>
            )}
            <div ref={feedEnd} />
          </section>

          <Composer
            disabled={initializing}
            busy={busy}
            onSend={sendText}
            onAudio={sendVoice}
            onError={setError}
          />
        </div>

        <footer className="app-footer">
          <p>المحادثة بتتحفظ في الذاكرة مؤقتًا وبتنتهي تلقائيًا. الصوت والنص مش بيتخزنوا.</p>
          <p>في خطر فوري، ابعد عن العربية واتصل بخدمات الطوارئ المناسبة لمكانك.</p>
        </footer>
      </main>
    </div>
  );
}

function AlertContent({ message }: { message: string }) {
  return (
    <span>
      <ShieldAlert size={19} aria-hidden="true" />
      {message}
    </span>
  );
}
