import { useCallback, useEffect, useRef, useState } from "react";
import { Menu, MessagesSquare, X } from "lucide-react";
import { api, ApiError } from "./api";
import { AssistantPage } from "./components/AssistantPage";
import { HomePage } from "./components/HomePage";
import { Login } from "./components/Login";
import { Sidebar } from "./components/Sidebar";
import { WidgetPage } from "./components/WidgetPage";
import type { ChatResponse, EmployeeProfileDTO, View } from "./types";

const VIEW_TITLES: Record<View, string> = {
  home: "Home",
  assistant: "HR Assistant",
  profile: "My Profile",
  balance: "Leave Balance",
  history: "Leave History",
};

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
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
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
    setMobileNavOpen(false);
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
    <div className="flex min-h-dvh bg-paper text-ink">
      <Sidebar
        profile={profile}
        view={assistantOpen ? "assistant" : view}
        onNavigate={handleNavigate}
        onLogout={() => void handleLogout()}
        dark={dark}
        onToggleTheme={() => setDark((v) => !v)}
        mobileOpen={mobileNavOpen}
        onCloseMobile={() => setMobileNavOpen(false)}
      />

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-14 shrink-0 items-center gap-3 border-b border-border bg-surface px-4 sm:px-6">
          <button
            type="button"
            onClick={() => setMobileNavOpen(true)}
            aria-label="Open navigation"
            aria-expanded={mobileNavOpen}
            className="flex h-9 w-9 items-center justify-center rounded-lg text-ink-soft hover:bg-paper lg:hidden"
          >
            <Menu size={19} />
          </button>
          <h1 className="text-[15px] font-semibold tracking-tight text-ink" aria-current="page">
            {VIEW_TITLES[view]}
          </h1>
          <span className="tabular ml-auto hidden text-xs text-muted sm:block">
            {profile.employee_code} · {profile.department}
          </span>
        </header>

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
      <button
        type="button"
        onClick={() => setAssistantOpen((v) => !v)}
        aria-expanded={assistantOpen}
        aria-controls="assistant-panel"
        aria-label="HR Assistant chat"
        className="fixed right-4 bottom-4 z-40 inline-flex h-12 items-center gap-2 rounded-full bg-accent px-4 text-sm font-semibold text-accent-ink shadow-lg transition-colors hover:bg-accent-strong sm:right-5 sm:bottom-5"
      >
        <MessagesSquare size={18} aria-hidden="true" />
        HR Assistant
      </button>

      <div
        id="assistant-panel"
        role="dialog"
        aria-label="HR Assistant"
        className={`fixed inset-x-3 bottom-20 z-40 flex h-[min(640px,calc(100dvh-7.5rem))] flex-col overflow-hidden rounded-2xl border border-border bg-paper shadow-2xl sm:inset-x-auto sm:right-5 sm:bottom-24 sm:h-[min(640px,calc(100dvh-8.5rem))] sm:w-[400px] ${
          assistantOpen ? "flex" : "hidden"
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
      </div>
    </div>
  );
}
