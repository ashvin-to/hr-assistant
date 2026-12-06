import { useState } from "react";
import { AlertCircle, CalendarRange, Eye, EyeOff, FileText, KeyRound, Loader2, Mail, UserRound } from "lucide-react";
import { GlassButton } from "./liquid-glass/glass-button";
import { liquidPointerLeave, liquidPointerMove } from "../utils";

const DEMO_EMAIL = "priya.sharma@acme.example";
const DEMO_PASSWORD = "demo-password-2026";

export function Login({
  onLogin,
  sessionError,
}: {
  onLogin: (email: string, password: string) => Promise<void>;
  sessionError?: string | null;
}) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await onLogin(email.trim(), password);
    } catch (err) {
      const message = err instanceof Error ? err.message : "Sign-in failed. Please try again.";
      setError(/invalid credentials/i.test(message) ? "Invalid email or password." : message);
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="flex min-h-dvh gap-4 p-4">
      {/* Brand panel — frosted deep spruce glass over the backdrop */}
      <aside
        className="liquid-glass relative hidden w-[42%] flex-col justify-between rounded-3xl border border-white/25 bg-accent-strong/80 p-10 text-accent-ink shadow-2xl backdrop-blur-xl lg:flex"
        aria-hidden="true"
        onPointerMove={liquidPointerMove}
        onPointerLeave={liquidPointerLeave}
      >
        <div>
          <p className="text-sm font-semibold tracking-[0.18em] uppercase opacity-80">Acme Software</p>
          <h1 className="mt-10 max-w-md text-4xl leading-tight font-semibold tracking-tight">
            Your HR answers, from the record.
          </h1>
          <p className="mt-4 max-w-md text-[15px] leading-relaxed opacity-80">
            Profile, leave balances, leave history, and policy — answered from the company database, never guessed.
          </p>
        </div>
        <ul className="space-y-3 text-sm opacity-90">
          <li className="flex items-center gap-3">
            <UserRound size={16} /> Your employee profile
          </li>
          <li className="flex items-center gap-3">
            <CalendarRange size={16} /> Leave balances and history
          </li>
          <li className="flex items-center gap-3">
            <FileText size={16} /> Company leave policy
          </li>
        </ul>
      </aside>

      <main className="flex flex-1 items-center justify-center px-2 py-8">
        <div
          className="liquid-glass relative w-full max-w-md rounded-3xl border border-border bg-surface p-7 shadow-2xl backdrop-blur-xl sm:p-8"
          onPointerMove={liquidPointerMove}
          onPointerLeave={liquidPointerLeave}
        >
          <p className="text-sm font-semibold tracking-[0.18em] text-accent uppercase lg:hidden">Acme Software</p>
          <h2 className="mt-2 text-2xl font-semibold tracking-tight text-ink">Sign in to the employee portal</h2>
          <p className="mt-1.5 text-sm text-ink-soft">Use your Acme account to continue.</p>

          {(error || sessionError) && (
            <p
              role="alert"
              className="mt-5 flex items-start gap-2.5 rounded-xl border border-danger/30 bg-danger-soft px-4 py-3 text-sm text-danger"
            >
              <AlertCircle size={16} className="mt-0.5 shrink-0" aria-hidden="true" />
              <span>{error ?? sessionError}</span>
            </p>
          )}

          <form onSubmit={handleSubmit} className="mt-6 space-y-4" noValidate={false}>
            <div>
              <label htmlFor="email" className="mb-1.5 block text-sm font-medium text-ink">
                Email
              </label>
              <div className="relative">
                <Mail size={16} className="pointer-events-none absolute top-1/2 left-3.5 -translate-y-1/2 text-muted" aria-hidden="true" />
                <input
                  id="email"
                  name="email"
                  type="email"
                  autoComplete="username"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="you@acme.example"
                  className="h-11 w-full rounded-xl border border-border-strong bg-surface pr-3 pl-10 text-sm text-ink placeholder:text-muted focus:border-accent"
                />
              </div>
            </div>
            <div>
              <label htmlFor="password" className="mb-1.5 block text-sm font-medium text-ink">
                Password
              </label>
              <div className="relative">
                <KeyRound size={16} className="pointer-events-none absolute top-1/2 left-3.5 -translate-y-1/2 text-muted" aria-hidden="true" />
                <input
                  id="password"
                  name="password"
                  type={showPassword ? "text" : "password"}
                  autoComplete="current-password"
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Your password"
                  className="h-11 w-full rounded-xl border border-border-strong bg-surface pr-11 pl-10 text-sm text-ink placeholder:text-muted focus:border-accent"
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((v) => !v)}
                  aria-label={showPassword ? "Hide password" : "Show password"}
                  aria-pressed={showPassword}
                  className="absolute top-1/2 right-2 flex h-8 w-8 -translate-y-1/2 items-center justify-center rounded-lg text-muted hover:text-ink"
                >
                  {showPassword ? <EyeOff size={16} /> : <Eye size={16} />}
                </button>
              </div>
            </div>
            <GlassButton
              type="submit"
              material="tinted"
              size="lg"
              disabled={submitting}
              className="w-full bg-accent text-accent-ink"
            >
              {submitting ? (
                <>
                  <Loader2 size={16} className="animate-spin" aria-hidden="true" /> Signing in…
                </>
              ) : (
                "Sign in"
              )}
            </GlassButton>
          </form>

          <div className="mt-6 rounded-xl border border-dashed border-border-strong bg-surface px-4 py-3.5">
            <p className="text-xs font-semibold tracking-wide text-muted uppercase">Demo account</p>
            <p className="tabular mt-1 text-sm text-ink-soft">
              {DEMO_EMAIL} · {DEMO_PASSWORD}
            </p>
            <button
              type="button"
              onClick={() => {
                setEmail(DEMO_EMAIL);
                setPassword(DEMO_PASSWORD);
                setError(null);
              }}
              className="mt-2 text-sm font-medium text-accent hover:text-accent-strong hover:underline"
            >
              Fill demo credentials
            </button>
          </div>
        </div>
      </main>
    </div>
  );
}
