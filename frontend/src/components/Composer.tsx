import { ArrowUp, LoaderCircle } from "lucide-react";
import { useState } from "react";
import { VoiceRecorder } from "./VoiceRecorder";

interface ComposerProps {
  disabled?: boolean;
  busy?: boolean;
  onSend: (message: string) => Promise<void>;
  onAudio: (blob: Blob, filename: string) => Promise<void>;
  onError: (message: string) => void;
}

export function Composer({ disabled, busy, onSend, onAudio, onError }: ComposerProps) {
  const [message, setMessage] = useState("");

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    const text = message.trim();
    if (!text || disabled || busy) return;
    setMessage("");
    await onSend(text);
  };

  return (
    <div className="composer-shell">
      <form className="composer" onSubmit={submit}>
        <label className="sr-only" htmlFor="diagnostic-message">
          اوصف المشكلة اللي بتحصل في العربية
        </label>
        <textarea
          id="diagnostic-message"
          value={message}
          onChange={(event) => setMessage(event.target.value)}
          placeholder="اوصف اللي بيحصل… الصوت، اللمبة، الريحة وإمتى المشكلة بتظهر"
          rows={1}
          maxLength={2000}
          disabled={disabled}
          onKeyDown={(event) => {
            if (event.key === "Enter" && !event.shiftKey) {
              event.preventDefault();
              event.currentTarget.form?.requestSubmit();
            }
          }}
        />
        <VoiceRecorder disabled={disabled || busy} onAudio={onAudio} onError={onError} />
        <button
          className="send-button"
          type="submit"
          disabled={disabled || busy || !message.trim()}
          aria-label="إرسال الرسالة"
        >
          {busy ? (
            <LoaderCircle className="spin" size={20} aria-hidden="true" />
          ) : (
            <ArrowUp size={21} aria-hidden="true" />
          )}
        </button>
      </form>
      <p className="composer-hint">ما تعتمدش على المساعد لوحده في قرار إصلاح أو استمرار السواقة.</p>
    </div>
  );
}
