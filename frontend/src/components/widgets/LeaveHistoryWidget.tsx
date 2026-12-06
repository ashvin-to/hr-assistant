import { CalendarDays } from "lucide-react";
import { GlassCard } from "../liquid-glass/glass-card";
import type { LeaveHistoryDTO, LeaveStatus } from "../../types";
import { formatDate } from "../../utils";

const STATUS_STYLES: Record<string, string> = {
  APPROVED: "border-success/30 bg-success-soft text-success",
  PENDING: "border-warning/30 bg-warning-soft text-warning",
  REJECTED: "border-danger/30 bg-danger-soft text-danger",
  CANCELLED: "border-border-strong bg-paper text-muted",
};

const STATUS_DOT: Record<string, string> = {
  APPROVED: "bg-success",
  PENDING: "bg-warning",
  REJECTED: "bg-danger",
  CANCELLED: "bg-muted",
};

function statusLabel(status: string): string {
  const known: LeaveStatus[] = ["PENDING", "APPROVED", "REJECTED", "CANCELLED"];
  return known.includes(status as LeaveStatus) ? status.charAt(0) + status.slice(1).toLowerCase() : status;
}

export function LeaveHistoryWidget({ history }: { history: LeaveHistoryDTO }) {
  if (history.items.length === 0) {
    return (
      <GlassCard role="region" aria-label="Leave history" className="p-5">
        <p className="flex items-center gap-2 text-sm text-ink-soft">
          <CalendarDays size={16} className="text-muted" aria-hidden="true" />
          You have no recorded leave requests.
        </p>
      </GlassCard>
    );
  }

  return (
    <GlassCard role="region" aria-label="Leave history" className="overflow-hidden">
      <header className="border-b border-border px-5 py-4">
        <h3 className="flex items-center gap-2 text-sm font-semibold text-ink">
          <CalendarDays size={16} className="text-accent" aria-hidden="true" />
          Recent leave requests
        </h3>
      </header>
      <ul className="divide-y divide-border/70">
        {history.items.map((item, index) => (
          <li key={`${item.leave_type_code}-${item.start_date}-${item.end_date}-${index}`} className="flex items-center gap-3 px-5 py-3.5">
            <div className="min-w-0 flex-1">
              <p className="truncate text-sm font-medium text-ink">{item.leave_type_name}</p>
              <p className="tabular truncate text-xs text-muted">
                {formatDate(item.start_date)} → {formatDate(item.end_date)} · {item.days} {item.days === 1 ? "day" : "days"}
              </p>
            </div>
            <span
              className={`inline-flex shrink-0 items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] font-semibold tracking-wide capitalize ${STATUS_STYLES[item.status] ?? STATUS_STYLES.CANCELLED}`}
              data-testid={`status-${item.status}`}
            >
              <span className={`h-1.5 w-1.5 rounded-full ${STATUS_DOT[item.status] ?? "bg-muted"}`} aria-hidden="true" />
              {statusLabel(item.status)}
            </span>
          </li>
        ))}
      </ul>
    </GlassCard>
  );
}
