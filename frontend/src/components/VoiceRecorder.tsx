import { Mic, Square, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";

interface VoiceRecorderProps {
  disabled?: boolean;
  onAudio: (blob: Blob, filename: string) => Promise<void>;
  onError: (message: string) => void;
}

const MIN_RECORDING_MS = 400;

function recordingFormat(): { mimeType?: string; extension: string } {
  const candidates = [
    ["audio/webm;codecs=opus", "webm"],
    ["audio/mp4", "m4a"],
    ["audio/ogg;codecs=opus", "ogg"],
  ] as const;
  for (const [mimeType, extension] of candidates) {
    if (typeof MediaRecorder !== "undefined" && MediaRecorder.isTypeSupported(mimeType)) {
      return { mimeType, extension };
    }
  }
  return { extension: "webm" };
}

export function extensionForMimeType(mimeType: string): string {
  const value = mimeType.toLowerCase();
  if (value.includes("mp4") || value.includes("m4a")) return "m4a";
  if (value.includes("ogg")) return "ogg";
  if (value.includes("wav")) return "wav";
  return "webm";
}

export function VoiceRecorder({ disabled = false, onAudio, onError }: VoiceRecorderProps) {
  const [recording, setRecording] = useState(false);
  const [seconds, setSeconds] = useState(0);
  const recorder = useRef<MediaRecorder | null>(null);
  const stream = useRef<MediaStream | null>(null);
  const chunks = useRef<Blob[]>([]);
  const cancelled = useRef(false);
  const startedAt = useRef(0);

  useEffect(() => {
    if (!recording) return;
    const timer = window.setInterval(() => setSeconds((value) => value + 1), 1000);
    return () => window.clearInterval(timer);
  }, [recording]);

  useEffect(
    () => () => {
      stream.current?.getTracks().forEach((track) => track.stop());
    },
    [],
  );

  const start = async () => {
    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
      onError("التسجيل الصوتي مش متاح في المتصفح ده. اكتب وصف المشكلة بدلًا منه.");
      return;
    }
    try {
      const media = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, channelCount: 1 },
      });
      stream.current = media;
      const format = recordingFormat();
      const activeRecorder = new MediaRecorder(
        media,
        format.mimeType ? { mimeType: format.mimeType } : undefined,
      );
      recorder.current = activeRecorder;
      chunks.current = [];
      cancelled.current = false;
      startedAt.current = performance.now();
      setSeconds(0);
      activeRecorder.ondataavailable = (event) => {
        if (event.data.size > 0) chunks.current.push(event.data);
      };
      activeRecorder.onstop = async () => {
        media.getTracks().forEach((track) => track.stop());
        stream.current = null;
        setRecording(false);
        if (cancelled.current) return;
        const actualMimeType =
          activeRecorder.mimeType || chunks.current[0]?.type || format.mimeType || "audio/webm";
        const blob = new Blob(chunks.current, {
          type: actualMimeType,
        });
        if (blob.size === 0) {
          onError("التسجيل طلع فاضي. جرّب تاني أو اكتب وصف المشكلة.");
          return;
        }
        if (performance.now() - startedAt.current < MIN_RECORDING_MS) {
          onError("التسجيل قصير جدًا. سجّل وصف أطول شوية وجرب تاني.");
          return;
        }
        await onAudio(blob, `recording.${extensionForMimeType(actualMimeType)}`);
      };
      activeRecorder.start(250);
      setRecording(true);
    } catch (error) {
      const denied = error instanceof DOMException && error.name === "NotAllowedError";
      const unsupported = error instanceof DOMException && error.name === "NotSupportedError";
      onError(
        denied
          ? "محتاج تسمح باستخدام الميكروفون علشان تسجّل رسالة صوتية."
          : unsupported
            ? "صيغة التسجيل الصوتي مش مدعومة في المتصفح ده. استخدم الكتابة مؤقتًا."
            : "ماقدرناش نبدأ التسجيل. جرّب الكتابة أو راجع إعدادات الميكروفون.",
      );
    }
  };

  const stop = () => {
    if (recorder.current?.state === "recording") recorder.current.stop();
  };

  const cancel = () => {
    cancelled.current = true;
    stop();
  };

  if (recording) {
    return (
      <div className="recording-controls" role="status" aria-live="polite">
        <span className="recording-dot" aria-hidden="true" />
        <span>بيسجّل {seconds} ث</span>
        <button type="button" className="recording-stop" onClick={stop} aria-label="إنهاء التسجيل">
          <Square size={15} fill="currentColor" aria-hidden="true" />
          إرسال
        </button>
        <button type="button" className="icon-button" onClick={cancel} aria-label="إلغاء التسجيل">
          <X size={19} aria-hidden="true" />
        </button>
      </div>
    );
  }

  return (
    <button
      type="button"
      className="voice-button"
      onClick={start}
      disabled={disabled}
      aria-label="سجّل وصف المشكلة بالصوت"
      title="رسالة صوتية"
    >
      <Mic size={21} aria-hidden="true" />
    </button>
  );
}
