import { useCallback, useEffect, useRef, useState } from "react";
import { MessagesSquare, X } from "lucide-react";
import { api, ApiError } from "./api";
import { AssistantPage } from "./components/AssistantPage";
import { HomePage } from "./components/HomePage";
import { Login } from "./components/Login";
import { TopNav } from "./components/TopNav";
import { WidgetPage } from "./components/WidgetPage";
import type { ChatResponse, EmployeeProfileDTO, View } from "./types";
import { GlassButton } from "./components/liquid-glass/glass-button";
import { GlassCard } from "./components/liquid-glass/glass-card";

function initialDark(): boolean {
  const stored = localStorage.getItem("acme-theme");
  if (stored) return stored === "dark";
  return window.matchMedia?.("(prefers-color-scheme: dark)").matches ?? false;
}

export default function App() {
  const [profile, setProfile] = useState<EmployeeProfileDTO | null>(null);
  const [authLoading, setAuthLoading] = useState(true);
  const [sessionError, setSessionError] = useState<string | null>(null);
  const [view, setView] = useState<View>("home");
  const [chatSessionKey, setChatSessionKey] = useState(0);
  const [assistantOpen, setAssistantOpen] = useState(false);
  // Session cache for data-page questions (Home / Profile / Balance / History):
  // navigating between pages re-renders the same fixed question, and refiring
  // it every time burned the chat rate limit. Chat itself never uses this.
  const dataCacheRef = useRef(new Map<string, ChatResponse>());
  const [pendingQuestion, setPendingQuestion] = useState<{ text: string; nonce: number } | null>(null);
  const [dark, setDark] = useState<boolean>(() => initialDark());
  const nonceRef = useRef(0);

  useEffect(() => {
    document.documentElement.classList.toggle("dark", dark);
    localStorage.setItem("acme-theme", dark ? "dark" : "light");
  }, [dark]);

  // Other glass surfaces snapshot the page behind them; when the assistant
  // panel opens/closes that backdrop changes. The panel itself is excluded
  // from those snapshots (data-glass-skip), and this nudge makes every
  // surface repaint its backdrop once the toggle settles — no stale traces.
  useEffect(() => {
    const t = window.setTimeout(() => {
      document
        .querySelectorAll("[data-glass-host]")
        .forEach((el) => el.dispatchEvent(new Event("glass-measure")));
    }, 220);
    return () => window.clearTimeout(t);
  }, [assistantOpen]);

  useEffect(() => {
    let cancelled = false;
    api
      .me()
      .then((me) => {
        if (!cancelled) setProfile(me);
      })
      .catch((err: unknown) => {
        if (cancelled) return;
        if (err instanceof ApiError && err.status === 401) {
          setProfile(null); // unauthenticated — login screen below; not an error to shout about
        } else {
          setSessionError("Couldn't verify your session. Please sign in.");
        }
      })
      .finally(() => {
        if (!cancelled) setAuthLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const handleSessionExpired = useCallback(() => {
    dataCacheRef.current.clear();
    setAssistantOpen(false);
    setProfile(null);
    setView("home");
    setChatSessionKey((k) => k + 1);
    setSessionError("Your session has expired. Please sign in again.");
  }, []);

  const handleLogin = useCallback(async (email: string, password: string) => {
    const me = await api.login(email, password);
    setSessionError(null);
    setProfile(me);
    setView("home");
  }, []);

  const handleLogout = useCallback(async () => {
    try {
      await api.logout();
    } catch {
      // Even if the network call fails, drop local state — the cookie is
      // HttpOnly and the next /auth/me check remains authoritative.
    }
    dataCacheRef.current.clear();
    setAssistantOpen(false);
    setProfile(null);
    setView("home");
    setChatSessionKey((k) => k + 1);
    setPendingQuestion(null);
  }, []);

  /** Open the persistent assistant bubble, optionally sending a question through it. */
  const openAssistantWith = useCallback((message?: string) => {
    if (message) {
      nonceRef.current += 1;
      setPendingQuestion({ text: message, nonce: nonceRef.current });
    }
    setAssistantOpen(true);
  }, []);

  const handleNavigate = useCallback(
    (next: View) => {
      if (next === "assistant") {
        openAssistantWith();
      } else {
        setView(next);
      }
    },
    [openAssistantWith],
  );

  const ask = useCallback((message: string) => api.chat(message), []);

  const askCached = useCallback(async (message: string): Promise<ChatResponse> => {
    const cached = dataCacheRef.current.get(message);
    if (cached) return cached;
    const response = await api.chat(message);
    dataCacheRef.current.set(message, response);
    return response;
  }, []);

  if (authLoading) {
    return (
      <div className="flex min-h-dvh items-center justify-center bg-paper" role="status" aria-label="Loading">
        <span className="flex h-11 w-11 items-center justify-center rounded-[12px] bg-accent font-serif text-xl font-semibold text-accent-ink" aria-hidden="true">
          A
        </span>
        <span className="sr-only">Loading your session…</span>
      </div>
    );
  }

  if (!profile) {
    return <Login onLogin={handleLogin} sessionError={sessionError} />;
  }

  const firstName = profile.full_name.split(/\s+/)[0] ?? profile.full_name;

  return (
    <div className="relative min-h-dvh text-ink">
      <TopNav
        profile={profile}
        view={assistantOpen ? "assistant" : view}
        onNavigate={handleNavigate}
        onLogout={() => void handleLogout()}
        dark={dark}
        onToggleTheme={() => setDark((v) => !v)}
      />

      <div className="flex min-w-0 flex-1 flex-col">

        <main className="flex min-h-0 flex-1 flex-col">
          {view === "home" && (
            <HomePage profile={profile} ask={askCached} onAskInAssistant={openAssistantWith} onUnauthorized={handleSessionExpired} />
          )}
          {/* "assistant" is not a routed view anymore: it lives in the persistent bubble panel below. */}
          {view === "profile" && (
            <WidgetPage
              title="My Profile"
              description="Your employee record, as held in the company database."
              message="Show my profile"
              expectedWidget="PROFILE"
              ask={askCached}
              onUnauthorized={handleSessionExpired}
            />
          )}
          {view === "balance" && (
            <WidgetPage
              title="Leave Balance"
              description="Your recorded leave quotas, usage, and remaining days for the current leave year."
              message="What is my leave balance?"
              expectedWidget="LEAVE_BALANCE"
              ask={askCached}
              onUnauthorized={handleSessionExpired}
            />
          )}
          {view === "history" && (
            <WidgetPage
              title="Leave History"
              description="Your most recent leave requests and their statuses."
              message="Show my leave history"
              expectedWidget="LEAVE_HISTORY"
              ask={askCached}
              onUnauthorized={handleSessionExpired}
            />
          )}
        </main>
      </div>

      {/* Persistent HR Assistant bubble + panel: mounted on every page
          (including Home) and kept mounted when closed, so the conversation
          survives navigation. */}
      <GlassButton
        material="tinted"
        size="lg"
        data-glass-skip=""
        icon={<MessagesSquare size={18} aria-hidden="true" />}
        iconPosition="start"
        onClick={() => setAssistantOpen((v) => !v)}
        aria-expanded={assistantOpen}
        aria-controls="assistant-panel"
        aria-label="HR Assistant chat"
        className="fixed right-4 bottom-4 z-50 bg-accent text-accent-ink shadow-xl sm:right-5 sm:bottom-5"
      >
        HR Assistant
      </GlassButton>

      <GlassCard
        id="assistant-panel"
        role="dialog"
        aria-label="HR Assistant"
        data-glass-skip=""
        live
        inert={!assistantOpen}
        aria-hidden={!assistantOpen || undefined}
        className={`fixed inset-x-3 bottom-20 z-40 flex h-[min(640px,calc(100dvh-7.5rem))] origin-bottom-right flex-col overflow-hidden rounded-3xl shadow-2xl transition-all duration-200 ease-[cubic-bezier(0.34,1.4,0.64,1)] motion-reduce:transition-none sm:inset-x-auto sm:right-5 sm:bottom-24 sm:h-[min(640px,calc(100dvh-8.5rem))] sm:w-[400px] ${
          assistantOpen
            ? "visible translate-y-0 scale-100 opacity-100"
            : "invisible pointer-events-none translate-y-2 scale-[0.92] opacity-0"
        }`}
      >
        <div className="flex shrink-0 items-center justify-between border-b border-border bg-surface px-4 py-3">
          <div>
            <p className="text-sm font-semibold text-ink">HR Assistant</p>
            <p className="text-xs text-muted">Profile · Leave · Policy</p>
          </div>
          <button
            type="button"
            onClick={() => setAssistantOpen(false)}
            aria-label="Close assistant"
            className="flex h-9 w-9 items-center justify-center rounded-lg text-muted hover:bg-paper hover:text-ink"
          >
            <X size={17} />
          </button>
        </div>
        <AssistantPage
          key={chatSessionKey}
          employeeFirstName={firstName}
          ask={ask}
          onUnauthorized={handleSessionExpired}
          pendingQuestion={pendingQuestion}
        />
      </GlassCard>
    </div>
  );
}
