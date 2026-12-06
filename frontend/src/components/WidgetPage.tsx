import { useCallback, useEffect, useState } from "react";
import { AlertCircle, RotateCcw } from "lucide-react";
import { userFacingError } from "../api";
import type { ChatResponse, WidgetType } from "../types";
import { WidgetRenderer } from "./widgets/WidgetRenderer";

type Ask = (message: string) => Promise<ChatResponse>;

/**
 * Standalone pages (Profile / Balance / History) reuse the chat API with a
 * fixed question — no new backend endpoints — and render the same widgets.
 */
export function WidgetPage({
  title,
  description,
  message,
  expectedWidget,
  ask,
  onUnauthorized,
}: {
  title: string;
  description: string;
  message: string;
  expectedWidget: Exclude<WidgetType, "NONE">;
  ask: Ask;
  onUnauthorized: () => void;
}) {
  const [response, setResponse] = useState<ChatResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [reloadKey, setReloadKey] = useState(0);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const result = await ask(message);
      if (result.widget_type !== expectedWidget || result.widget_payload === null) {
        throw new Error("Malformed backend response: expected widget missing");
      }
      setResponse(result);
    } catch (err) {
      const status = (err as { status?: number }).status;
      if (status === 401) {
        onUnauthorized();
        return;
      }
      setError(userFacingError(err));
    } finally {
      setLoading(false);
    }
  }, [ask, expectedWidget, message, onUnauthorized]);

  useEffect(() => {
    void load();
  }, [load, reloadKey]);

  return (
    <div className="mx-auto w-full max-w-3xl px-4 py-6 sm:px-6 sm:py-8">
      <header>
        <h1 className="text-2xl font-semibold tracking-tight text-ink">{title}</h1>
        <p className="mt-1 text-sm text-ink-soft">{description}</p>
      </header>

      <div className="mt-6" aria-busy={loading}>
        {loading ? (
          <div aria-hidden="true" className="space-y-3">
            <div className="h-24 animate-pulse rounded-2xl border border-border bg-surface" />
            <div className="h-24 animate-pulse rounded-2xl border border-border bg-surface" />
            <span className="sr-only" role="status">
              Loading…
            </span>
          </div>
        ) : error ? (
          <div role="alert" className="rounded-2xl border border-danger/30 bg-danger-soft px-5 py-4">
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
        ) : response ? (
          <div className="space-y-4">
            <p className="text-sm leading-relaxed text-ink-soft">{response.message}</p>
            <WidgetRenderer widgetType={response.widget_type} payload={response.widget_payload} />
          </div>
        ) : null}
      </div>
    </div>
  );
}
