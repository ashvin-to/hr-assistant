import { useCallback, useEffect, useState } from "react";
import { AlertCircle, ArrowUpRight, CalendarDays, FileText, History, RotateCcw, UserRound } from "lucide-react";
import { userFacingError } from "../api";
import { GlassCard } from "./liquid-glass/glass-card";
import { useHoverPill } from "../hooks/useHoverPill";
import type { ChatResponse, EmployeeProfileDTO, LeaveBalanceDTO, LeaveHistoryDTO } from "../types";
import { greeting } from "../utils";
import { LeaveBalanceWidget } from "./widgets/LeaveBalanceWidget";
import { LeaveHistoryWidget } from "./widgets/LeaveHistoryWidget";

type Ask = (message: string) => Promise<ChatResponse>;

const QUICK_ACTIONS: Array<{ label: string; message: string; description: string; icon: React.ReactNode }> = [
  { label: "My leave balance", message: "My leave balance", description: "Remaining quota by leave type", icon: <CalendarDays size={18} /> },
  { label: "My leave history", message: "My leave history", description: "Latest requests and their statuses", icon: <History size={18} /> },
  { label: "Show my profile", message: "Show my profile", description: "Your details, manager, and location", icon: <UserRound size={18} /> },
  { label: "Casual leave policy", message: "Casual leave policy", description: "How casual leave works at Acme", icon: <FileText size={18} /> },
];

function Skeleton({ className }: { className: string }) {
  return <div aria-hidden="true" className={`animate-pulse rounded-2xl border border-border bg-surface ${className}`} />;
}

export function HomePage({
  profile,
  ask,
  onAskInAssistant,
  onUnauthorized,
}: {
  profile: EmployeeProfileDTO;
  ask: Ask;
  onAskInAssistant: (message: string) => void;
  onUnauthorized: () => void;
}) {
  const [balance, setBalance] = useState<ChatResponse | null>(null);
  const [history, setHistory] = useState<ChatResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [reloadKey, setReloadKey] = useState(0);
  const { containerRef: actionsRef, pillStyle: actionPillStyle, handlePointerOver, handleFocus, handlePointerLeave } = useHoverPill<string>();

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [balanceResponse, historyResponse] = await Promise.all([
        ask("What is my leave balance?"),
        ask("Show my leave history"),
      ]);
      if (balanceResponse.widget_type !== "LEAVE_BALANCE" || balanceResponse.widget_payload === null) {
        throw new Error("Malformed backend response: balance widget missing");
      }
      if (historyResponse.widget_type !== "LEAVE_HISTORY" || historyResponse.widget_payload === null) {
        throw new Error("Malformed backend response: history widget missing");
      }
      setBalance(balanceResponse);
      setHistory(historyResponse);
    } catch (err) {
      const status = (err as { status?: number }).status;
      if (status === 401) {
        onUnauthorized();
        return;
      }
      setError(userFacingError(err, "Couldn't load your leave information. Please try again."));
    } finally {
      setLoading(false);
    }
  }, [ask, onUnauthorized]);

  useEffect(() => {
    void load();
  }, [load, reloadKey]);

  const firstName = profile.full_name.split(/\s+/)[0] ?? profile.full_name;
  const balancePayload: LeaveBalanceDTO | null =
    balance?.widget_type === "LEAVE_BALANCE" ? (balance.widget_payload as LeaveBalanceDTO | null) : null;
  const historyPayload: LeaveHistoryDTO | null =
    history?.widget_type === "LEAVE_HISTORY" ? (history.widget_payload as LeaveHistoryDTO | null) : null;
  const totalRemaining = balancePayload ? balancePayload.total_remaining_days : null;
  const usedThisYear = balancePayload
    ? balancePayload.items.reduce((sum, i) => sum + i.used_days, 0)
    : null;

  const stats: Array<{ label: string; value: string; hint: string }> = [
    {
      label: "Total remaining",
      value: totalRemaining === null ? "—" : `${totalRemaining} days`,
      hint: balancePayload ? `Across all leave types · ${balancePayload.leave_year}` : "Across all leave types",
    },
    {
      label: "Used this year",
      value: usedThisYear === null ? "—" : `${usedThisYear} days`,
      hint: "Taken from your recorded balances",
    },
    {
      label: "Department",
      value: profile.department,
      hint: profile.designation,
    },
  ];

  return (
    <div className="mx-auto w-full max-w-5xl px-4 py-6 sm:px-6 sm:py-8">
      <header>
        <h1 className="text-2xl font-semibold tracking-tight text-ink sm:text-[28px]">
          {greeting()}, {firstName}
        </h1>
        <p className="mt-1 text-sm text-ink-soft">
          {profile.designation} · {profile.department} · {profile.work_location}
        </p>
      </header>

      {error ? (
        <div role="alert" className="mt-6 rounded-2xl border border-danger/30 bg-danger-soft px-5 py-4">
          <p className="flex items-start gap-2 text-sm text-danger">
            <AlertCircle size={16} className="mt-0.5 shrink-0" aria-hidden="true" />
            {error}
          </p>
          <button
            type="button"
            onClick={() => setReloadKey((k) => k + 1)}
            className="mt-3 inline-flex items-center gap-1.5 rounded-lg border border-danger/40 bg-surface px-3 py-1.5 text-xs font-semibold text-danger hover:bg-raised"
          >
            <RotateCcw size={13} aria-hidden="true" /> Retry
          </button>
        </div>
      ) : (
        <>
          <div className="mt-6 grid grid-cols-1 gap-4 sm:grid-cols-3" aria-busy={loading}>
            {loading
              ? [0, 1, 2].map((i) => <Skeleton key={i} className="h-28" />)
              : stats.map((stat) => (
                  <GlassCard key={stat.label} className="px-5 py-4">
                    <p className="text-[11px] font-semibold tracking-wider text-muted uppercase">{stat.label}</p>
                    <p className="tabular mt-1.5 truncate text-[22px] leading-tight font-semibold text-ink">{stat.value}</p>
                    <p className="mt-0.5 truncate text-xs text-muted">{stat.hint}</p>
                  </GlassCard>
                ))}
          </div>

          <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-2" aria-busy={loading}>
            {loading ? (
              <>
                <Skeleton className="h-64" />
                <Skeleton className="h-64" />
              </>
            ) : (
              <>
                {balancePayload && <LeaveBalanceWidget balance={balancePayload} />}
                {historyPayload && <LeaveHistoryWidget history={historyPayload} />}
              </>
            )}
          </div>
        </>
      )}

      <section aria-label="Quick actions" className="mt-6">
        <h2 className="text-sm font-semibold tracking-wide text-ink">Quick actions</h2>
        <div
          ref={actionsRef}
          className="relative mt-3 grid grid-cols-2 gap-3 lg:grid-cols-4"
          onPointerOver={handlePointerOver}
          onPointerLeave={handlePointerLeave}
          onFocusCapture={handleFocus}
        >
          <span
            aria-hidden="true"
            data-testid="hover-pill-grid"
            className="pointer-events-none absolute top-0 left-0 z-0 rounded-xl bg-accent/20 shadow-sm backdrop-blur-md transition-all duration-300 ease-[cubic-bezier(0.34,1.4,0.64,1)] motion-reduce:transition-none dark:bg-white/15"
            style={actionPillStyle}
          />
          {QUICK_ACTIONS.map((action) => (
            <button
              key={action.label}
              type="button"
              data-action={action.label}
              onClick={() => onAskInAssistant(action.message)}
              className="group relative z-10 flex min-h-[7.5rem] flex-col items-start gap-3 overflow-hidden rounded-2xl border border-border bg-surface px-4 py-4 text-left shadow-sm transition-colors hover:border-accent/60 hover:shadow-md"
            >
              <span className="flex w-full items-start justify-between">
                <span
                  className="flex h-10 w-10 items-center justify-center rounded-xl bg-accent-soft text-accent transition-transform duration-200 group-hover:scale-105 motion-reduce:transition-none"
                  aria-hidden="true"
                >
                  {action.icon}
                </span>
                <ArrowUpRight
                  size={17}
                  aria-hidden="true"
                  className="text-muted opacity-0 transition-all duration-200 group-hover:translate-x-0.5 group-hover:-translate-y-0.5 group-hover:opacity-100 group-focus-visible:opacity-100 motion-reduce:transition-none"
                />
              </span>
              <span>
                <span className="block text-sm font-semibold text-ink">{action.label}</span>
                <span className="mt-0.5 block text-xs leading-snug text-muted">{action.description}</span>
              </span>
            </button>
          ))}
        </div>
      </section>
    </div>
  );
}
