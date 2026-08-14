import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";
import { criticalDiagnostic, diagnostic, session } from "./test/fixtures";

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json", "X-Request-ID": "request-test-123" },
  });
}

describe("App", () => {
  beforeEach(() => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        if (url.endsWith("/api/v1/sessions") && init?.method === "POST") {
          return jsonResponse(session, 201);
        }
        if (url.includes("/chat")) return jsonResponse(diagnostic);
        return jsonResponse(session);
      }),
    );
  });

  it("creates a temporary session and completes a text turn", async () => {
    const user = userEvent.setup();
    render(<App />);
    expect(await screen.findByText("إيه اللي متغيّر في عربيتك؟")).toBeInTheDocument();
    const textbox = screen.getByLabelText("اوصف المشكلة اللي بتحصل في العربية");
    await user.type(textbox, "العربية مش بتدور");
    await user.click(screen.getByRole("button", { name: "إرسال الرسالة" }));
    expect(await screen.findByText("البطارية ضعيفة")).toBeInTheDocument();
    expect(screen.getByText("العربية مش بتدور")).toBeInTheDocument();
    expect(localStorage.getItem("automotive.session_id")).toBe(session.session_id);
    expect(Object.keys(localStorage).sort()).toEqual([
      "automotive.preferences",
      "automotive.session_id",
    ]);
  });

  it("keeps the mechanic-review limitation visible before any interaction", async () => {
    render(<App />);
    expect(await screen.findByText(/قاعدة المعرفة/)).toBeInTheDocument();
    expect(screen.getByText(/غير مراجَعة من ميكانيكي مؤهل/)).toBeInTheDocument();
  });

  it("promotes a critical result to the global stop-driving bar", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        if (url.endsWith("/api/v1/sessions") && init?.method === "POST") {
          return jsonResponse(session, 201);
        }
        if (url.includes("/chat")) return jsonResponse(criticalDiagnostic);
        return jsonResponse(session);
      }),
    );
    const user = userEvent.setup();
    render(<App />);
    await screen.findByText("إيه اللي متغيّر في عربيتك؟");
    await user.click(screen.getByRole("button", { name: /الفرامل طرية/ }));
    await waitFor(() => {
      expect(screen.getAllByText("ما تسوقش العربية.").length).toBeGreaterThan(0);
    });
  });

  it("new conversation replaces the backend session and clears critical UI state", async () => {
    const replacement = { ...session, session_id: "session-test-replacement" };
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.endsWith("/api/v1/sessions") && init?.method === "POST") {
        return jsonResponse(session, 201);
      }
      if (url.includes("/chat")) return jsonResponse(criticalDiagnostic);
      if (url.endsWith(`/api/v1/sessions/${session.session_id}/reset`)) {
        return jsonResponse({ replaced_session_id: session.session_id, session: replacement });
      }
      return jsonResponse(session);
    });
    vi.stubGlobal("fetch", fetchMock);

    const user = userEvent.setup();
    render(<App />);
    await screen.findByText("إيه اللي متغيّر في عربيتك؟");
    await user.click(screen.getByRole("button", { name: /الفرامل طرية/ }));
    await screen.findAllByText("ما تسوقش العربية.");

    await user.click(screen.getByRole("button", { name: "محادثة جديدة" }));
    await waitFor(() => {
      expect(localStorage.getItem("automotive.session_id")).toBe(replacement.session_id);
      expect(screen.queryByText("ما تسوقش العربية.")).not.toBeInTheDocument();
    });
    expect(fetchMock).toHaveBeenCalledWith(
      `/api/v1/sessions/${session.session_id}/reset`,
      expect.objectContaining({ method: "POST" }),
    );
  });
});
