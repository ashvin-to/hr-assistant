import { CalendarRange, Info } from "lucide-react";
import { GlassCard } from "../liquid-glass/glass-card";
import type { LeaveBalanceDTO } from "../../types";
import { percentUsed } from "../../utils";

export function LeaveBalanceWidget({ balance }: { balance: LeaveBalanceDTO }) {
  if (balance.record_count === 0 || balance.items.length === 0) {
    return (
      <GlassCard role="region" aria-label="Leave balance" className="p-5">
        <p className="flex items-center gap-2 text-sm text-ink-soft">
          <Info size={16} className="text-muted" aria-hidden="true" />
          No leave balance records are recorded for {balance.leave_year}.
        </p>
      </GlassCard>
    );
  }

  return (
    <GlassCard role="region" aria-label="Leave balance" className="overflow-hidden">
      <header className="flex items-center justify-between border-b border-border px-5 py-4">
        <h3 className="flex items-center gap-2 text-sm font-semibold text-ink">
          <CalendarRange size={16} className="text-accent" aria-hidden="true" />
          Leave balance · <span className="tabular">{balance.leave_year}</span>
        </h3>
        <p className="text-sm text-muted">
          Total remaining{" "}
          <span className="tabular font-semibold text-ink" data-testid="total-remaining">
            {balance.total_remaining_days}
          </span>{" "}
          days
        </p>
      </header>
      <ul className="divide-y divide-border/70">
        {balance.items.map((item) => {
          const usedPercent = percentUsed(item.used_days, item.annual_quota_days);
          const exhausted = item.remaining_days === 0;
          return (
            <li key={item.leave_type_code} className="px-5 py-4">
              <div className="flex items-baseline justify-between gap-3">
                <div className="min-w-0">
                  <p className="truncate text-sm font-medium text-ink">{item.leave_type_name}</p>
                  <p className="tabular text-xs text-muted">
                    {item.used_days} used of {item.annual_quota_days} days
                  </p>
                </div>
                <p className="shrink-0 text-right">
                  <span
                    className={`tabular text-lg leading-none font-semibold ${exhausted ? "text-danger" : "text-ink"}`}
                    data-testid={`remaining-${item.leave_type_code}`}
                  >
                    {item.remaining_days}
                  </span>
                  <span className="block text-[11px] tracking-wide text-muted uppercase">
                    {exhausted ? "none left" : "remaining"}
                  </span>
                </p>
              </div>
              <div
                className="mt-3 h-1.5 overflow-hidden rounded-full bg-border/70"
                role="progressbar"
                aria-valuenow={usedPercent}
                aria-valuemin={0}
                aria-valuemax={100}
                aria-label={`${item.leave_type_name}: ${item.used_days} of ${item.annual_quota_days} days used`}
              >
                <div
                  className={`h-full rounded-full transition-[width] duration-300 ${exhausted ? "bg-danger" : "bg-accent"}`}
                  style={{ width: `${usedPercent}%` }}
                />
              </div>
            </li>
          );
        })}
      </ul>
    </GlassCard>
  );
}
