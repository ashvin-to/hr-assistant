import type { ChatResponse, EmployeeProfileDTO, Intent, LeaveBalanceDTO, LeaveHistoryDTO, WidgetType } from "./types";

/**
 * Runtime validation of backend payloads. Widgets are never rendered from
 * assistant message text, and a payload that does not match its declared
 * widget_type (or is missing fields) is rejected wholesale — the caller
 * shows an error state instead of a half-rendered widget.
 */

const INTENTS: ReadonlySet<string> = new Set([
  "EMPLOYEE_PROFILE",
  "LEAVE_BALANCE",
  "LEAVE_HISTORY",
  "LEAVE_POLICY",
  "OUT_OF_SCOPE",
  "UNAUTHORIZED_REQUEST",
  "UNKNOWN",
]);

const WIDGET_TYPES: ReadonlySet<string> = new Set(["PROFILE", "LEAVE_BALANCE", "LEAVE_HISTORY", "NONE"]);

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function isInt(value: unknown): value is number {
  return typeof value === "number" && Number.isInteger(value);
}

function isString(value: unknown): value is string {
  return typeof value === "string";
}

function malformed(reason: string): Error {
  return new Error(`Malformed backend response: ${reason}`);
}

function isNonNegativeInt(value: unknown): value is number {
  return isInt(value) && value >= 0;
}

/** Strict YYYY-MM-DD calendar-date check (rejects e.g. 2021-13-40, 2021-02-30). */
function isValidDateString(value: unknown): value is string {
  if (typeof value !== "string") return false;
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(value);
  if (!match) return false;
  const y = Number(match[1]);
  const m = Number(match[2]);
  const d = Number(match[3]);
  const date = new Date(Date.UTC(y, m - 1, d));
  return date.getUTCFullYear() === y && date.getUTCMonth() === m - 1 && date.getUTCDate() === d;
}

export function validateProfilePayload(value: unknown): EmployeeProfileDTO {
  if (!isRecord(value)) throw malformed("profile payload is not an object");
  const fields = ["employee_code", "full_name", "department", "designation", "work_location"] as const;
  for (const field of fields) {
    if (!isString(value[field]) || (value[field] as string).length === 0) {
      throw malformed(`profile payload missing string field ${field}`);
    }
  }
  if (!isValidDateString(value.joining_date)) {
    throw malformed("profile payload joining_date is not a valid date");
  }
  if (!(value.manager_name === null || isString(value.manager_name))) {
    throw malformed("profile payload manager_name must be string or null");
  }
  return value as unknown as EmployeeProfileDTO;
}

export function validateBalancePayload(value: unknown): LeaveBalanceDTO {
  if (!isRecord(value)) throw malformed("leave balance payload is not an object");
  if (!isInt(value.leave_year) || value.leave_year <= 0 || !isNonNegativeInt(value.total_remaining_days) || !isNonNegativeInt(value.record_count) || !Array.isArray(value.items)) {
    throw malformed("leave balance payload has invalid summary fields");
  }
  for (const item of value.items) {
    if (!isRecord(item)) throw malformed("leave balance item is not an object");
    if (!isString(item.leave_type_code) || !isString(item.leave_type_name)) throw malformed("leave balance item missing type");
    if (!isInt(item.leave_year) || item.leave_year <= 0 || !isNonNegativeInt(item.annual_quota_days) || !isNonNegativeInt(item.used_days) || !isNonNegativeInt(item.remaining_days)) {
      throw malformed("leave balance item numeric fields invalid");
    }
    if (item.used_days + item.remaining_days !== item.annual_quota_days) {
      throw malformed("leave balance item quota/used/remaining inconsistent");
    }
  }
  if (value.record_count !== value.items.length) throw malformed("leave balance record_count mismatch");
  return value as unknown as LeaveBalanceDTO;
}

export function validateHistoryPayload(value: unknown): LeaveHistoryDTO {
  if (!isRecord(value) || !Array.isArray(value.items)) throw malformed("leave history payload invalid");
  for (const item of value.items) {
    if (!isRecord(item)) throw malformed("leave history item is not an object");
    if (!isString(item.leave_type_code) || !isString(item.leave_type_name) || !isString(item.status)) {
      throw malformed("leave history item missing string fields");
    }
    if (!isValidDateString(item.start_date) || !isValidDateString(item.end_date)) {
      throw malformed("leave history item dates invalid");
    }
    if (!isString(item.start_date) || !isString(item.end_date) || item.start_date > item.end_date) {
      throw malformed("leave history item start after end");
    }
    if (!isInt(item.days) || item.days <= 0) throw malformed("leave history item days invalid");
  }
  return value as unknown as LeaveHistoryDTO;
}

export function validateChatResponse(value: unknown): ChatResponse {
  if (!isRecord(value)) throw malformed("chat response is not an object");
  if (!isString(value.request_id) || typeof value.success !== "boolean" || !isString(value.message)) {
    throw malformed("chat response missing core fields");
  }
  if (!isString(value.intent) || !INTENTS.has(value.intent)) throw malformed("chat response intent invalid");
  if (!isString(value.widget_type) || !WIDGET_TYPES.has(value.widget_type)) throw malformed("chat response widget_type invalid");

  const widgetType = value.widget_type as WidgetType;
  const payload = value.widget_payload ?? null;
  if (widgetType === "NONE") {
    if (payload !== null) throw malformed("NONE widget must carry a null payload");
  } else if (widgetType === "PROFILE") {
    validateProfilePayload(payload);
  } else if (widgetType === "LEAVE_BALANCE") {
    validateBalancePayload(payload);
  } else {
    validateHistoryPayload(payload);
  }

  return {
    request_id: value.request_id as string,
    success: value.success as boolean,
    intent: value.intent as Intent,
    message: value.message as string,
    widget_type: widgetType,
    widget_payload: payload as ChatResponse["widget_payload"],
  };
}

export function validateProfile(value: unknown): EmployeeProfileDTO {
  return validateProfilePayload(value);
}
