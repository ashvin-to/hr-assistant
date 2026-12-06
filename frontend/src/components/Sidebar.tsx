import {
  CalendarDays,
  History,
  House,
  LogOut,
  Moon,
  Sun,
  UserRound,
  X,
} from "lucide-react";
import type { EmployeeProfileDTO, View } from "../types";
import { initials } from "../utils";

const NAV_ITEMS: Array<{ view: View; label: string; icon: React.ReactNode }> = [
  { view: "home", label: "Home", icon: <House size={17} /> },
  { view: "profile", label: "My Profile", icon: <UserRound size={17} /> },
  { view: "balance", label: "Leave Balance", icon: <CalendarDays size={17} /> },
  { view: "history", label: "Leave History", icon: <History size={17} /> },
];

function Brand() {
  return (
    <div className="flex items-center gap-3 px-2">
      <span
        aria-hidden="true"
        className="flex h-9 w-9 items-center justify-center rounded-[10px] bg-accent font-serif text-lg font-semibold text-accent-ink"
      >
        A
      </span>
      <span>
        <span className="block text-[15px] leading-tight font-semibold tracking-tight text-ink">Acme Software</span>
        <span className="block text-[11px] tracking-[0.14em] text-muted uppercase">Employee portal</span>
      </span>
    </div>
  );
}

interface SidebarProps {
  profile: EmployeeProfileDTO;
  view: View;
  onNavigate: (view: View) => void;
  onLogout: () => void;
  dark: boolean;
  onToggleTheme: () => void;
  mobileOpen: boolean;
  onCloseMobile: () => void;
}

function SidebarContent({ profile, view, onNavigate, onLogout, dark, onToggleTheme, onCloseMobile }: Omit<SidebarProps, "mobileOpen">) {
  return (
    <div className="flex h-full flex-col">
      <div className="flex items-center justify-between px-5 pt-6 pb-2">
        <Brand />
        <button
          type="button"
          onClick={onCloseMobile}
          aria-label="Close navigation"
          className="flex h-9 w-9 items-center justify-center rounded-lg text-muted hover:bg-paper hover:text-ink lg:hidden"
        >
          <X size={18} />
        </button>
      </div>

      <nav aria-label="Primary" className="mt-4 flex-1 space-y-1 overflow-y-auto px-3">
        {NAV_ITEMS.map((item) => {
          const active = view === item.view;
          return (
            <button
              key={item.view}
              type="button"
              onClick={() => {
                onNavigate(item.view);
                onCloseMobile();
              }}
              aria-current={active ? "page" : undefined}
              className={`flex h-10 w-full items-center gap-3 rounded-xl px-3 text-sm font-medium transition-colors ${
                active
                  ? "bg-accent-soft text-accent"
                  : "text-ink-soft hover:bg-paper hover:text-ink"
              }`}
            >
              <span aria-hidden="true">{item.icon}</span>
              {item.label}
            </button>
          );
        })}
      </nav>

      <div className="border-t border-border px-4 py-4">
        <div className="flex items-center gap-3">
          <span
            aria-hidden="true"
            className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-accent-soft text-xs font-semibold text-accent"
          >
            {initials(profile.full_name)}
          </span>
          <div className="min-w-0 flex-1">
            <p className="truncate text-sm font-medium text-ink">{profile.full_name}</p>
            <p className="tabular truncate text-xs text-muted">{profile.employee_code}</p>
          </div>
          <button
            type="button"
            onClick={onToggleTheme}
            aria-label={dark ? "Switch to light theme" : "Switch to dark theme"}
            aria-pressed={dark}
            className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg text-muted hover:bg-paper hover:text-ink"
          >
            {dark ? <Sun size={16} /> : <Moon size={16} />}
          </button>
          <button
            type="button"
            onClick={onLogout}
            aria-label="Sign out"
            title="Sign out"
            className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg text-muted hover:bg-paper hover:text-accent"
          >
            <LogOut size={16} />
          </button>
        </div>
      </div>
    </div>
  );
}

export function Sidebar(props: SidebarProps) {
  return (
    <>
      {/* Desktop sidebar */}
      <aside className="sticky top-0 hidden h-dvh w-64 shrink-0 border-r border-border bg-surface lg:block">
        <SidebarContent {...props} />
      </aside>

      {/* Mobile drawer */}
      {props.mobileOpen && (
        <div className="fixed inset-0 z-40 lg:hidden" data-testid="mobile-nav">
          <button
            type="button"
            aria-label="Close navigation"
            onClick={props.onCloseMobile}
            className="absolute inset-0 bg-black/40"
          />
          <aside className="drawer-in absolute inset-y-0 left-0 w-72 max-w-[85vw] border-r border-border bg-surface shadow-xl">
            <SidebarContent {...props} />
          </aside>
        </div>
      )}
    </>
  );
}
