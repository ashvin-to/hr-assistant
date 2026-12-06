import { describe, expect, it } from "vitest";
import { api, ApiError } from "./api";
import { validateChatResponse } from "./validation";
import { chatResponse, fail, installFetchStub, ok, PROFILE } from "./test/fixtures";

describe("runtime response validation", () => {
  it("accepts a well-formed chat response", () => {
    expect(validateChatResponse(chatResponse()).widget_type).toBe("LEAVE_BALANCE");
  });

  it.each([
    ["unknown widget type", { ...chatResponse(), widget_type: "EXPLODE" }],
    ["missing widget payload", { ...chatResponse(), widget_payload: null }],
    ["mismatched payload type", { ...chatResponse(), widget_type: "PROFILE" }],
    ["NONE with a payload", { ...chatResponse(), widget_type: "NONE" }],
    ["unknown intent", { ...chatResponse(), intent: "DELETE_ALL" }],
    ["non-object body", "just a string"],
    ["impossible joining date", { ...chatResponse(), widget_type: "PROFILE", intent: "EMPLOYEE_PROFILE", widget_payload: { ...PROFILE, joining_date: "2021-13-40" } }],
    ["negative remaining days", { ...chatResponse(), widget_payload: { leave_year: 2026, record_count: 1, total_remaining_days: -1, items: [{ leave_type_code: "SICK", leave_type_name: "Sick Leave", leave_year: 2026, annual_quota_days: 12, used_days: 3, remaining_days: -1 }] } }],
    ["inconsistent quota arithmetic", { ...chatResponse(), widget_payload: { leave_year: 2026, record_count: 1, total_remaining_days: 5, items: [{ leave_type_code: "SICK", leave_type_name: "Sick Leave", leave_year: 2026, annual_quota_days: 12, used_days: 3, remaining_days: 5 }] } }],
    ["zero-day history item", { ...chatResponse(), intent: "LEAVE_HISTORY", widget_type: "LEAVE_HISTORY", widget_payload: { items: [{ leave_type_code: "SICK", leave_type_name: "Sick Leave", start_date: "2026-02-11", end_date: "2026-02-12", days: 0, status: "APPROVED" }] } }],
    ["end before start", { ...chatResponse(), intent: "LEAVE_HISTORY", widget_type: "LEAVE_HISTORY", widget_payload: { items: [{ leave_type_code: "SICK", leave_type_name: "Sick Leave", start_date: "2026-02-12", end_date: "2026-02-11", days: 2, status: "APPROVED" }] } }],
  ])("rejects %s", (_label, body) => {
    expect(() => validateChatResponse(body)).toThrow(/Malformed backend response/);
  });

  it("rejects a balance item with non-numeric fields", () => {
    const body = chatResponse();
    const bad = {
      ...body,
      widget_payload: {
        leave_year: 2026,
        record_count: 1,
        total_remaining_days: 9,
        items: [{ leave_type_code: "SICK", leave_type_name: "Sick Leave", leave_year: 2026, annual_quota_days: "12", used_days: 3, remaining_days: 9 }],
      },
    };
    expect(() => validateChatResponse(bad)).toThrow(/Malformed/);
  });
});

describe("api client", () => {
  it("maps HTTP errors to ApiError with status", async () => {
    installFetchStub({ "/auth/me": () => fail(401, "Not authenticated") });
    await expect(api.me()).rejects.toMatchObject({ status: 401 });
    await expect(api.me()).rejects.toBeInstanceOf(ApiError);
  });

  it("maps network failures to status 0", async () => {
    installFetchStub({
      "/auth/me": () => {
        throw new TypeError("fetch failed");
      },
    });
    await expect(api.me()).rejects.toMatchObject({ status: 0 });
  });

  it("chat sends only the message (no employee id) with cookie credentials", async () => {
    const chat = installFetchStub({ "/chat": () => ok(chatResponse()) });
    await api.chat("My leave balance");
    const init = chat.mock.calls[0]?.[1] as RequestInit;
    expect(JSON.parse(String(init.body))).toEqual({ message: "My leave balance" });
    expect(init.credentials).toBe("include");
  });

  it("rejects a malformed chat payload instead of returning it", async () => {
    installFetchStub({ "/chat": () => ok({ ...chatResponse(), widget_payload: { nope: true } }) });
    await expect(api.chat("balance?")).rejects.toThrow(/Malformed/);
  });
});
