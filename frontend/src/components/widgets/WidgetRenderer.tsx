import { AlertTriangle } from "lucide-react";
import type { EmployeeProfileDTO, LeaveBalanceDTO, LeaveHistoryDTO, WidgetType } from "../../types";
import { EmployeeProfileCard } from "./EmployeeProfileCard";
import { LeaveBalanceWidget } from "./LeaveBalanceWidget";
import { LeaveHistoryWidget } from "./LeaveHistoryWidget";

/**
 * Renders a widget exclusively from the validated structured payload.
 * A type/payload mismatch (which validation should already reject) renders
 * a safe fallback instead of guessing from message text.
 */
interface WidgetRendererProps {
  widgetType: WidgetType;
  payload: EmployeeProfileDTO | LeaveBalanceDTO | LeaveHistoryDTO | null;
}

export function WidgetRenderer({ widgetType, payload }: WidgetRendererProps) {
  if (widgetType === "NONE") return null;
  if (widgetType === "PROFILE" && payload && "employee_code" in payload) {
    return <EmployeeProfileCard profile={payload} />;
  }
  if (widgetType === "LEAVE_BALANCE" && payload && "items" in payload && "total_remaining_days" in payload) {
    return <LeaveBalanceWidget balance={payload} />;
  }
  if (widgetType === "LEAVE_HISTORY" && payload && "items" in payload && !("total_remaining_days" in payload)) {
    return <LeaveHistoryWidget history={payload} />;
  }
  return (
    <p
      role="alert"
      data-testid="widget-error"
      className="flex items-center gap-2 rounded-xl border border-warning/40 bg-warning-soft px-4 py-3 text-sm text-warning"
    >
      <AlertTriangle size={16} aria-hidden="true" />
      This information could not be displayed. Please try asking again.
    </p>
  );
}
