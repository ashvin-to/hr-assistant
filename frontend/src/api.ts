import type { ChatResponse, EmployeeProfileDTO } from "./types";
import { validateChatResponse, validateProfile } from "./validation";

/**
 * Centralized typed API client.
 * - Cookie auth only (`credentials: "include"`); no token ever touches
 *   localStorage/sessionStorage, and no employee id is ever sent.
 * - Only the four documented endpoints are called.
 * - Errors surface as ApiError with the HTTP status; bodies are treated
 *   as untrusted and only broadly interpreted.
 */

export class ApiError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

async function readJson(response: Response): Promise<unknown> {
  try {
    return await response.json();
  } catch {
    return null;
  }
}

async function request(path: string, init: RequestInit = {}): Promise<unknown> {
  let response: Response;
  try {
    response = await fetch(path, {
      credentials: "include",
      headers: { "Content-Type": "application/json", ...(init.headers ?? {}) },
      ...init,
    });
  } catch {
    throw new ApiError(0, "Network error — please check your connection and try again.");
  }
  const body = await readJson(response);
  if (!response.ok) {
    const detail =
      body && typeof body === "object" && "detail" in body && typeof (body as { detail: unknown }).detail === "string"
        ? ((body as { detail: string }).detail as string)
        : `Request failed (${response.status}).`;
    throw new ApiError(response.status, detail);
  }
  return body;
}

/** User-facing explanation for a failed request — never leaks internals. */
export function userFacingError(err: unknown, fallback = "Couldn't load this information. Please try again."): string {
  if (err instanceof ApiError) {
    if (err.status === 429) return "You're sending requests too quickly. Please wait a moment, then try again.";
    if (err.status === 401) return "Your session has expired. Please sign in again.";
    if (err.status === 403) return "That request was blocked by a security check. If you think this is a mistake, sign in again.";
    if (err.status === 422) return "Please check your message and try again — it may be empty or too long.";
    if (err.status === 0) return "Couldn't reach the server. Check that the backend is running, then try again.";
    if (err.status >= 500) return "Something went wrong on the server. Please try again.";
    return fallback;
  }
  if (err instanceof Error && /Malformed backend response/.test(err.message)) {
    return "The response couldn't be displayed safely. Please try again.";
  }
  return fallback;
}

// In-flight dedup: identical concurrent chat requests (e.g. React StrictMode
// double effects in dev, or Home + a data page asking the same question)
// share one HTTP call instead of burning rate-limit quota twice.
const inflightChat = new Map<string, Promise<ChatResponse>>();

export const api = {
  async me(): Promise<EmployeeProfileDTO> {
    return validateProfile(await request("/auth/me", { method: "GET" }));
  },

  async login(email: string, password: string): Promise<EmployeeProfileDTO> {
    return validateProfile(
      await request("/auth/login", {
        method: "POST",
        body: JSON.stringify({ email, password }),
      }),
    );
  },

  async logout(): Promise<void> {
    await request("/auth/logout", { method: "POST" });
  },

  chat(message: string): Promise<ChatResponse> {
    const existing = inflightChat.get(message);
    if (existing) return existing;
    const promise = (async () =>
      validateChatResponse(
        await request("/chat", {
          method: "POST",
          body: JSON.stringify({ message }),
        }),
      ))();
    inflightChat.set(message, promise);
    const cleanup = () => {
      if (inflightChat.get(message) === promise) inflightChat.delete(message);
    };
    void promise.then(cleanup, cleanup);
    return promise;
  },
};
