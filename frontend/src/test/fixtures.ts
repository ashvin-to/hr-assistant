import { vi } from "vitest";
import type { ChatResponse, EmployeeProfileDTO } from "../types";

export const PROFILE: EmployeeProfileDTO = {
  employee_code: "ACM-002",
  full_name: "Priya Sharma",
  department: "Engineering",
  designation: "Senior Software Engineer",
  manager_name: "Aarav Mehta",
  joining_date: "2021-01-11",
  work_location: "Bengaluru",
};

export function chatResponse(overrides: Partial<ChatResponse> = {}): ChatResponse {
  return {
    request_id: "test-request-1",
    success: true,
    intent: "LEAVE_BALANCE",
    message: "Your 2026 leave balances — Sick Leave: 9 remaining (3 used of 12).",
    widget_type: "LEAVE_BALANCE",
    widget_payload: {
      leave_year: 2026,
      items: [
        {
          leave_type_code: "SICK",
          leave_type_name: "Sick Leave",
          leave_year: 2026,
          annual_quota_days: 12,
          used_days: 3,
          remaining_days: 9,
        },
      ],
      total_remaining_days: 9,
      record_count: 1,
    },
    ...overrides,
  };
}

function jsonResponse(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

export type FetchRoute = (url: string, init: RequestInit) => Response | Promise<Response>;

/**
 * Installs a fetch stub routing by URL path. Returns the mock for assertions.
 * `routes` maps path prefixes ("/auth/me") to handlers; unmatched → 404.
 */
export function installFetchStub(routes: Record<string, FetchRoute>) {
  const fetchMock = vi.fn(async (input: unknown, init?: RequestInit) => {
    const url = typeof input === "string" ? input : ((input as Request)?.url ?? String(input));
    const path = new URL(url, "http://localhost:5173").pathname;
    for (const [prefix, handler] of Object.entries(routes)) {
      if (path.startsWith(prefix)) return handler(path, init ?? {});
    }
    return jsonResponse(404, { detail: "Not found" });
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

export function ok(body: unknown): Response {
  return jsonResponse(200, body);
}

export function fail(status: number, detail = "Error"): Response {
  return jsonResponse(status, { detail });
}

export function standardRoutes(chatHandler: FetchRoute) {
  return {
    "/auth/me": () => ok(PROFILE),
    "/auth/login": () => ok(PROFILE),
    "/auth/logout": () => new Response(null, { status: 204 }),
    "/chat": chatHandler,
  };
}
