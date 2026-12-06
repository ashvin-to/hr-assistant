/**
 * TypeScript mirrors of the backend Pydantic schemas (verified against
 * backend/app/schemas.py). No extra fields are invented; the frontend
 * never sends an employee id anywhere.
 */

export interface EmployeeProfileDTO {
  employee_code: string;
  full_name: string;
  department: string;
  designation: string;
  manager_name: string | null;
  joining_date: string; // ISO date (YYYY-MM-DD)
  work_location: string;
}

export interface LeaveBalanceItemDTO {
  leave_type_code: string;
  leave_type_name: string;
  leave_year: number;
  annual_quota_days: number;
  used_days: number;
  remaining_days: number;
}

export interface LeaveBalanceDTO {
  leave_year: number;
  items: LeaveBalanceItemDTO[];
  total_remaining_days: number;
  record_count: number;
}

export type LeaveStatus = "PENDING" | "APPROVED" | "REJECTED" | "CANCELLED";

export interface LeaveHistoryItemDTO {
  leave_type_code: string;
  leave_type_name: string;
  start_date: string; // ISO date
  end_date: string; // ISO date
  days: number;
  status: string;
}

export interface LeaveHistoryDTO {
  items: LeaveHistoryItemDTO[];
}

export type Intent =
  | "EMPLOYEE_PROFILE"
  | "LEAVE_BALANCE"
  | "LEAVE_HISTORY"
  | "LEAVE_POLICY"
  | "OUT_OF_SCOPE"
  | "UNAUTHORIZED_REQUEST"
  | "UNKNOWN";

export type WidgetType = "PROFILE" | "LEAVE_BALANCE" | "LEAVE_HISTORY" | "NONE";

export interface ChatResponse {
  request_id: string;
  success: boolean;
  intent: Intent;
  message: string;
  widget_type: WidgetType;
  widget_payload: EmployeeProfileDTO | LeaveBalanceDTO | LeaveHistoryDTO | null;
}

export type View = "home" | "assistant" | "profile" | "balance" | "history";
