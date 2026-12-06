import { useEffect, useState } from "react";
import { CalendarDays, ChevronDown, History, House, LogOut, Menu, Moon, Sun, UserRound, X } from "lucide-react";
import {
  GlassDropdownMenu,
  GlassDropdownMenuContent,
  GlassDropdownMenuItem,
  GlassDropdownMenuSeparator,
  GlassDropdownMenuTrigger,
} from "./liquid-glass/glass-dropdown-menu";
import { GlassTabs } from "./liquid-glass/glass-tabs";
import type { EmployeeProfileDTO, View } from "../types";
import { initials, refreshGlassSurfaces } from "../utils";

const NAV_ITEMS: Array<{ view: View; label: string; icon: React.ReactNode }> = [
  { view: "home", label: "Home", icon: <House size={16} /> },
  { view: "profile", label: "My Profile", icon: <UserRound size={16} /> },
  { view: "balance", label: "Leave Balance", icon: <CalendarDays size={16} /> },
  { view: "history", label: "Leave History", icon: <History size={16} /> },
];

function Brand() {
  return (
    <span className="flex items-center gap-2.5">
      <span
        aria-hidden="true"
        className="flex h-9 w-9 shrink-0 items-center justify-center rounded-[10px] bg-accent font-serif text-lg font-semibold text-accent-ink shadow-sm"
      >
        A
      </span>
      <span className="leading-tight">
        <span className="block text-[15px] font-semibold tracking-tight text-ink">Acme Software</span>
        <span className="block text-[10px] tracking-[0.14em] text-muted uppercase">Employee portal</span>
      </span>
    </span>
  );
}

interface TopNavProps {
  profile: EmployeeProfileDTO;
  view: View;
  onNavigate: (view: View) => void;
  onLogout: () => void;
  dark: boolean;
  onToggleTheme: () => void;
}

export function TopNav({ profile, view, onNavigate, onLogout, dark, onToggleTheme }: TopNavProps) {
  const [mobileOpen, setMobileOpen] = useState(false);
  const [userMenuOpen, setUserMenuOpen] = useState(false);

  // Ghost-capture fix, scoped: menus/panel/bubble/header are excluded from
  // every surface's backdrop snapshot (data-glass-skip), so toggles and route
  // changes no longer need a repaint nudge — and dispatching one to ~15
  // surfaces mid-animation was itself causing jank. A theme flip DOES change
  // every backdrop colour without touching host subtrees, so refresh then
  // (double-rAF: after the new theme has painted, before the next frame).
  useEffect(() => {
    let raf2 = 0;
    const raf1 = requestAnimationFrame(() => {
      raf2 = requestAnimationFrame(refreshGlassSurfaces);
    });
    return () => {
      cancelAnimationFrame(raf1);
      if (raf2) cancelAnimationFrame(raf2);
    };
  }, [dark]);
  // Hover preview: GlassLens travels on every `value` change, so transiently
  // displaying the hovered tab makes the liquid lens slide there and back —
  // the same split-second liquid as a tap, without selecting anything.
  const [hoverValue, setHoverValue] = useState<View | null>(null);

  function go(next: View) {
    setHoverValue(null);
    onNavigate(next);
    setMobileOpen(false);
  }

  /** Resolve a pointer/click target inside the tabs to a nav view, if any. */
  function viewFromTarget(target: EventTarget | null): View | undefined {
    const el = (target as Element | null)?.closest?.("[data-value],[role='radio']");
    if (!el) return undefined;
    const raw = (el as HTMLElement).dataset.value;
    return (
      NAV_ITEMS.find((i) => i.view === raw)?.view ??
      NAV_ITEMS.find((i) => i.label === el.getAttribute("aria-label")?.trim() || i.label === el.textContent?.trim())?.view
    );
  }

  return (
    <header data-glass-skip="" className="sticky top-3 z-30 mx-auto mt-3 w-[min(1200px,calc(100%-1.5rem))]">
      {/* No hand-rolled glass wrapper: the GlassTabs track, brand, and the
          glass user-menu trigger are the navbar's own liquid-glass layer. */}
      <div className="grid h-14 grid-cols-[1fr_auto_1fr] items-center gap-2 px-1 sm:px-2">
        <div className="col-start-1 flex items-center gap-2 justify-self-start">
          <GlassDropdownMenu tempo="quick" open={mobileOpen} onOpenChange={setMobileOpen}>
            <GlassDropdownMenuTrigger
              aria-label={mobileOpen ? "Close navigation" : "Open navigation"}
              className="lg:hidden"
            >
              {mobileOpen ? <X size={19} /> : <Menu size={19} />}
            </GlassDropdownMenuTrigger>
            <GlassDropdownMenuContent
              align="start"
              aria-label="Primary mobile"
              data-testid="mobile-nav"
              data-glass-skip=""
              className="w-[min(15rem,calc(100vw-2rem))] max-w-[calc(100vw-2rem)] lg:hidden"
            >
              {NAV_ITEMS.map((item) => (
                <GlassDropdownMenuItem
                  key={item.view}
                  onSelect={() => go(item.view)}
                  aria-current={view === item.view ? "page" : undefined}
                  className={view === item.view ? "bg-accent text-accent-ink" : ""}
                >
                  {item.icon}
                  {item.label}
                </GlassDropdownMenuItem>
              ))}
              <p className="tabular px-3.5 pt-2 pb-1 text-xs text-muted">
                {profile.full_name} · {profile.employee_code}
              </p>
            </GlassDropdownMenuContent>
          </GlassDropdownMenu>

          <Brand />
        </div>

          <div
            className="col-start-2 hidden justify-self-center lg:block"
            onPointerOver={(e) => {
              const next = viewFromTarget(e.target);
              if (next) setHoverValue((prev) => (prev === next ? prev : next));
            }}
            onPointerLeave={() => setHoverValue(null)}
            // Hover preview makes the hovered item read as "checked", which
            // would suppress the segmented control's own change event on
            // click — so resolve navigation here, in the capture phase.
            onClickCapture={(e) => {
              const next = viewFromTarget(e.target);
              if (next) go(next);
            }}
          >
            <GlassTabs
              aria-label="Primary"
              size="lg"
              value={hoverValue ?? (view === "assistant" ? null : view)}
              onValueChange={(next) => go(next)}
              options={NAV_ITEMS.map((item) => ({ value: item.view, label: item.label, icon: item.icon }))}
            />
          </div>

          <div className="col-start-3 flex items-center gap-1.5 justify-self-end">
            <GlassDropdownMenu tempo="quick" open={userMenuOpen} onOpenChange={setUserMenuOpen}>
              <GlassDropdownMenuTrigger aria-label={`User menu for ${profile.full_name}`}>
                <span
                  aria-hidden="true"
                  className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-accent-soft text-[11px] font-semibold text-accent"
                >
                  {initials(profile.full_name)}
                </span>
                <span className="hidden leading-tight sm:block">
                  <span className="block max-w-36 truncate text-left text-[13px] font-medium text-ink">
                    {profile.full_name}
                  </span>
                  <span className="tabular block text-left text-[11px] text-muted">{profile.employee_code}</span>
                </span>
                <ChevronDown size={15} aria-hidden="true" className="text-muted" />
              </GlassDropdownMenuTrigger>
              <GlassDropdownMenuContent
                align="center"
                aria-label="User menu"
                data-glass-skip=""
                className="w-[min(15rem,calc(100vw-2rem))] max-w-[calc(100vw-2rem)]"
              >
                <GlassDropdownMenuItem onSelect={() => go("profile")}>
                  <UserRound />
                  My Profile
                </GlassDropdownMenuItem>
                <GlassDropdownMenuItem onSelect={onToggleTheme}>
                  {dark ? <Sun /> : <Moon />}
                  {dark ? "Switch to light theme" : "Switch to dark theme"}
                </GlassDropdownMenuItem>
                <GlassDropdownMenuSeparator />
                <GlassDropdownMenuItem destructive onSelect={onLogout}>
                  <LogOut />
                  Sign out
                </GlassDropdownMenuItem>
              </GlassDropdownMenuContent>
            </GlassDropdownMenu>
          </div>
        </div>
    </header>
  );
}
