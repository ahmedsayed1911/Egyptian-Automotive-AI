import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { VoiceRecorder } from "./VoiceRecorder";

function installBrowserRecorder(actualMimeType = "audio/webm;codecs=opus") {
  const stopTrack = vi.fn();
  const media = { getTracks: () => [{ stop: stopTrack }] } as unknown as MediaStream;
  Object.defineProperty(navigator, "mediaDevices", {
    configurable: true,
    value: { getUserMedia: vi.fn().mockResolvedValue(media) },
  });

  class BrowserMediaRecorder {
    static isTypeSupported(mimeType: string) {
      return mimeType === "audio/webm;codecs=opus";
    }

    mimeType = actualMimeType;
    state: RecordingState = "inactive";
    ondataavailable: ((event: BlobEvent) => void) | null = null;
    onstop: ((event: Event) => void) | null = null;

    start() {
      this.state = "recording";
    }

    stop() {
      this.state = "inactive";
      this.ondataavailable?.({
        data: new Blob(["browser-media-recorder-audio"], { type: this.mimeType }),
      } as BlobEvent);
      this.onstop?.(new Event("stop"));
    }
  }

  vi.stubGlobal("MediaRecorder", BrowserMediaRecorder);
  return { stopTrack };
}

describe("VoiceRecorder", () => {
  it("uploads the actual browser MIME type with its matching extension", async () => {
    installBrowserRecorder("audio/ogg;codecs=opus");
    let now = 1_000;
    vi.spyOn(performance, "now").mockImplementation(() => now);
    const onAudio = vi.fn().mockResolvedValue(undefined);
    const user = userEvent.setup();
    render(<VoiceRecorder onAudio={onAudio} onError={vi.fn()} />);

    await user.click(screen.getByRole("button", { name: "سجّل وصف المشكلة بالصوت" }));
    now = 1_700;
    await user.click(screen.getByRole("button", { name: "إنهاء التسجيل" }));

    await waitFor(() => expect(onAudio).toHaveBeenCalledOnce());
    const [blob, filename] = onAudio.mock.calls[0] as [Blob, string];
    expect(blob.type).toBe("audio/ogg;codecs=opus");
    expect(filename).toBe("recording.ogg");
    expect(blob.size).toBeGreaterThan(0);
  });

  it("rejects a nonempty but too-short recording before upload", async () => {
    installBrowserRecorder();
    let now = 2_000;
    vi.spyOn(performance, "now").mockImplementation(() => now);
    const onAudio = vi.fn().mockResolvedValue(undefined);
    const onError = vi.fn();
    const user = userEvent.setup();
    render(<VoiceRecorder onAudio={onAudio} onError={onError} />);

    await user.click(screen.getByRole("button", { name: "سجّل وصف المشكلة بالصوت" }));
    now = 2_100;
    await user.click(screen.getByRole("button", { name: "إنهاء التسجيل" }));

    expect(onAudio).not.toHaveBeenCalled();
    expect(onError).toHaveBeenCalledWith(expect.stringContaining("قصير جدًا"));
  });
});
