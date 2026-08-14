import type {
  ApiErrorDetail,
  DiagnosticResponse,
  Session,
  VehicleInput,
  VoiceResponse,
} from "../types";

const configuredBase = import.meta.env.VITE_API_BASE_URL?.replace(/\/$/, "") ?? "";

export class ApiClientError extends Error {
  code: string;
  requestId: string;
  retryable: boolean;
  status: number;

  constructor(status: number, detail: ApiErrorDetail) {
    super(detail.message);
    this.name = "ApiClientError";
    this.status = status;
    this.code = detail.code;
    this.requestId = detail.request_id;
    this.retryable = detail.retryable;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${configuredBase}${path}`, {
    ...init,
    headers: {
      ...(init?.body instanceof FormData ? {} : { "Content-Type": "application/json" }),
      ...init?.headers,
    },
  });
  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as
      | { error?: ApiErrorDetail }
      | null;
    const detail: ApiErrorDetail = body?.error ?? {
      code: "NETWORK_RESPONSE_ERROR",
      message: "تعذّر إكمال الطلب.",
      retryable: response.status >= 500,
      request_id: response.headers.get("X-Request-ID") ?? "",
      details: {},
    };
    throw new ApiClientError(response.status, detail);
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

export const api = {
  createSession: () =>
    request<Session>("/api/v1/sessions", { method: "POST", body: "{}" }),

  getSession: (sessionId: string) =>
    request<Session>(`/api/v1/sessions/${encodeURIComponent(sessionId)}`),

  resetSession: (sessionId: string) =>
    request<{ replaced_session_id: string; session: Session }>(
      `/api/v1/sessions/${encodeURIComponent(sessionId)}/reset`,
      { method: "POST", body: "{}" },
    ),

  updateVehicle: (sessionId: string, vehicle: VehicleInput) =>
    request<Session>(`/api/v1/sessions/${encodeURIComponent(sessionId)}/vehicle`, {
      method: "PATCH",
      body: JSON.stringify(vehicle),
    }),

  chat: (sessionId: string, message: string, debug = false) =>
    request<DiagnosticResponse>(
      `/api/v1/sessions/${encodeURIComponent(sessionId)}/chat?debug=${debug}`,
      { method: "POST", body: JSON.stringify({ message }) },
    ),

  voice: (
    sessionId: string,
    audio: Blob,
    filename: string,
    debug = false,
    synthesize = false,
  ) => {
    const form = new FormData();
    form.append("audio", audio, filename);
    form.append("synthesize", String(synthesize));
    return request<VoiceResponse>(
      `/api/v1/sessions/${encodeURIComponent(sessionId)}/voice?debug=${debug}`,
      { method: "POST", body: form },
    );
  },

  audioUrl: (path: string) => `${configuredBase}${path}`,
};
