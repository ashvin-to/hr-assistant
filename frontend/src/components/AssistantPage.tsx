import { useCallback, useEffect, useRef, useState } from "react";
import { AlertCircle, RotateCcw, SendHorizonal } from "lucide-react";
import { ApiError, userFacingError } from "../api";
import { GlassButton } from "./liquid-glass/glass-button";
import { GlassCard } from "./liquid-glass/glass-card";
import { useHoverPill } from "../hooks/useHoverPill";
import type { ChatResponse } from "../types";
import { WidgetRenderer } from "./widgets/WidgetRenderer";

interface Message {
  id: number;
  role: "user" | "assistant";
  text: string;
  widgetType?: ChatResponse["widget_type"];
  widgetPayload?: ChatResponse["widget_payload"];
  pending?: boolean;
  errorText?: string | null;
  retryText?: string | null;
}

const QUICK_ACTIONS = ["My leave balance", "My leave history", "Show my profile", "Casual leave policy"] as const;

function errorMessageFor(err: unknown): string {
  return userFacingError(err, "Something went wrong. Please try again.");
}

export function AssistantPage({
  employeeFirstName,
  ask,
  onUnauthorized,
  pendingQuestion,
}: {
  employeeFirstName: string;
  ask: (message: string) => Promise<ChatResponse>;
  onUnauthorized: () => void;
  pendingQuestion: { text: string; nonce: number } | null;
}) {
  const [messages, setMessages] = useState<Message[]>([
    {
      id: 0,
      role: "assistant",
      text: `Hi ${employeeFirstName} — I can show your profile, leave balances, and leave history, or answer leave policy questions. What would you like to know?`,
    },
  ]);
  const [draft, setDraft] = useState("");
  const [sending, setSending] = useState(false);
  const { containerRef: chipsRef, pillStyle: chipPillStyle, handlePointerOver, handleFocus, handlePointerLeave } = useHoverPill<string>();
  const nextId = useRef(1);
  const scrollRef = useRef<HTMLDivElement>(null);
  const handledNonce = useRef<number | null>(null);

  useEffect(() => {
    const el = scrollRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [messages]);

  const performRequest = useCallback(
    async (text: string, assistantId: number) => {
      setSending(true);
      try {
        const response = await ask(text);
        setMessages((prev) =>
          prev.map((m) =>
            m.id === assistantId
              ? {
                  id: assistantId,
                  role: "assistant",
                  text: response.message,
                  widgetType: response.widget_type,
                  widgetPayload: response.widget_payload,
                  pending: false,
                }
              : m,
          ),
        );
      } catch (err) {
        if (err instanceof ApiError && err.status === 401) {
          onUnauthorized();
          return;
        }
        setMessages((prev) =>
          prev.map((m) =>
            m.id === assistantId
              ? { ...m, pending: false, errorText: errorMessageFor(err), retryText: text, text: "" }
              : m,
          ),
        );
      } finally {
        setSending(false);
      }
    },
    [ask, onUnauthorized],
  );

  const send = useCallback(
    (raw: string) => {
      const text = raw.trim();
      if (!text || sending) return;
      const userId = nextId.current++;
      const assistantId = nextId.current++;
      setMessages((prev) => [
        ...prev,
        { id: userId, role: "user", text },
        { id: assistantId, role: "assistant", text: "", pending: true },
      ]);
      setDraft("");
      void performRequest(text, assistantId);
    },
    [performRequest, sending],
  );

  const retry = useCallback(
    (message: Message) => {
      if (sending || !message.retryText) return;
      setMessages((prev) =>
        prev.map((m) => (m.id === message.id ? { ...m, pending: true, errorText: null, retryText: null } : m)),
      );
      void performRequest(message.retryText, message.id);
    },
    [performRequest, sending],
  );

  // Quick actions / deep links from Home navigate here with a pending question.
  useEffect(() => {
    if (pendingQuestion && handledNonce.current !== pendingQuestion.nonce) {
      handledNonce.current = pendingQuestion.nonce;
      send(pendingQuestion.text);
    }
  }, [pendingQuestion, send]);

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div
        ref={scrollRef}
        className="scroll-thin min-h-0 flex-1 overflow-y-auto"
        aria-label="Conversation"
      >
        <div className="mx-auto w-full max-w-3xl space-y-5 px-4 py-6 sm:px-6" role="log" aria-live="polite" aria-label="Messages">
          {messages.map((message) => {
            if (message.role === "user") {
              return (
                <div key={message.id} className="message-in flex justify-end">
                  <p className="max-w-[85%] rounded-2xl rounded-br-md bg-accent px-4 py-2.5 text-sm leading-relaxed text-accent-ink sm:max-w-[70%]">
                    {message.text}
                  </p>
                </div>
              );
            }
            return (
              <div key={message.id} className="message-in max-w-full sm:max-w-[85%]">
                {message.pending ? (
                  <div className="inline-flex items-center gap-1.5 rounded-2xl rounded-bl-md border border-border bg-surface px-4 py-3 shadow-sm" role="status">
                    <span className="sr-only">Assistant is replying…</span>
                    <span className="typing-dot h-1.5 w-1.5 rounded-full bg-muted" aria-hidden="true" />
                    <span className="typing-dot h-1.5 w-1.5 rounded-full bg-muted" aria-hidden="true" />
                    <span className="typing-dot h-1.5 w-1.5 rounded-full bg-muted" aria-hidden="true" />
                  </div>
                ) : message.errorText ? (
                  <div role="alert" className="rounded-2xl rounded-bl-md border border-danger/30 bg-danger-soft px-4 py-3 shadow-sm">
                    <p className="flex items-start gap-2 text-sm text-danger">
                      <AlertCircle size={16} className="mt-0.5 shrink-0" aria-hidden="true" />
                      {message.errorText}
                    </p>
                    {message.retryText && (
                      <button
                        type="button"
                        onClick={() => retry(message)}
                        disabled={sending}
                        className="mt-2.5 inline-flex items-center gap-1.5 rounded-lg border border-danger/40 bg-surface px-3 py-1.5 text-xs font-semibold text-danger hover:bg-raised disabled:opacity-60"
                      >
                        <RotateCcw size={13} aria-hidden="true" /> Retry
                      </button>
                    )}
                  </div>
                ) : (
                  <div className="space-y-3">
                    <p className="rounded-2xl rounded-bl-md border border-border bg-surface px-4 py-3 text-sm leading-relaxed whitespace-pre-wrap text-ink shadow-sm">
                      {message.text}
                    </p>
                    {message.widgetType && (
                      <div className="max-w-xl">
                        <WidgetRenderer widgetType={message.widgetType} payload={message.widgetPayload ?? null} />
                      </div>
                    )}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </div>

      <div className="border-t border-border bg-paper">
        <div className="mx-auto w-full max-w-3xl px-4 pt-3 sm:px-6">
          <div
            ref={chipsRef}
            className="scroll-thin relative flex gap-2 overflow-x-auto pb-1"
            aria-label="Quick actions"
            onPointerOver={handlePointerOver}
            onPointerLeave={handlePointerLeave}
            onFocusCapture={handleFocus}
          >
            <span
              aria-hidden="true"
              data-testid="hover-pill"
              className="pointer-events-none absolute top-0 left-0 z-0 rounded-full bg-accent/25 shadow-sm backdrop-blur-md transition-all duration-300 ease-[cubic-bezier(0.34,1.4,0.64,1)] motion-reduce:transition-none dark:bg-white/15"
              style={chipPillStyle}
            />
            {QUICK_ACTIONS.map((action) => (
              <GlassButton
                key={action}
                size="sm"
                onClick={() => send(action)}
                disabled={sending}
                data-action={action}
                className="relative z-10 shrink-0"
              >
                {action}
              </GlassButton>
            ))}
          </div>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              send(draft);
            }}
            className="mt-2 pb-4"
          >
            <label htmlFor="chat-input" className="sr-only">
              Message the HR assistant
            </label>
            <GlassCard className="flex items-end gap-2 p-2 focus-within:border-accent focus-within:shadow-[0_0_0_3px_var(--accent-soft)]">
              <textarea
                id="chat-input"
                rows={2}
                maxLength={500}
                value={draft}
                onChange={(e) => setDraft(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && !e.shiftKey) {
                    e.preventDefault();
                    send(draft);
                  }
                }}
                placeholder="Ask about your profile, leave balance, history, or policy…"
                className="max-h-28 min-h-11 flex-1 resize-none bg-transparent px-2.5 py-2 text-sm text-ink placeholder:text-muted focus:outline-none"
              />
              <GlassButton
                type="submit"
                material="tinted"
                size="sm"
                disabled={!draft.trim() || sending}
                aria-label="Send message"
                className="shrink-0 bg-accent text-accent-ink"
                icon={<SendHorizonal size={17} aria-hidden="true" />}
              />
            </GlassCard>
            <p className="tabular mt-1.5 text-right text-[11px] text-muted" aria-live="off">
              {draft.length}/500
            </p>
          </form>
        </div>
      </div>
    </div>
  );
}
