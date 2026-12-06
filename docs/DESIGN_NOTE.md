# Design Note — Acme HR Assistant

## What was built

A grounded HR chatbot for fictional Acme Software: a FastAPI backend (SQLite +
Alembic, cookie JWT auth, deterministic chat orchestration, guardrails) and a
React 19 + TypeScript employee portal with a persistent assistant panel, typed
widgets, and quick-action chips. Gemini is supported through the same provider
interface as Groq/local/OpenAI-compatible endpoints; the default `mock`
provider keeps the app fully functional offline.

## Architecture

`api/ → services/ → repositories/ → models/`, with `llm/` imported only by the
chat orchestrator. Endpoints: `GET /health`, `POST /auth/login`,
`POST /auth/logout`, `GET /auth/me`, `POST /chat` (returns
`{request_id, success, intent, message, widget_type, widget_payload}`).

The design is **deterministic-first**: a regex intent router covers the common
questions entirely in Python. The LLM is consulted only for ambiguous intent
(enum-only output) and optional policy summarisation. Every data path ends in a
predefined, parameterised repository tool that receives the employee ID from
the authenticated session object.

## Hallucination control

- Employee facts are rendered from DB DTOs in Python; the model never authors
  numbers, dates, names, or widget payloads.
- Remaining days are computed server-side (`quota − used`); a **missing**
  balance record is reported distinctly from a genuine **zero**.
- Policy answers quote only retrieved `leave_policies` rows; below the
  retrieval threshold the bot says it does not know and suggests HR.
- LLM-phrased text passes a numeric/date guard against the tool DTO; on any
  mismatch the deterministic template is used instead.
- Output is validated against a Pydantic discriminated union before it leaves
  the backend; the frontend renders widgets only from that DTO.

## Access control

- Identity comes solely from the HttpOnly, SameSite JWT cookie; the employee is
  reloaded from the DB on every request (deactivation takes effect immediately).
- The chat request schema forbids extra fields (`extra="forbid"`), so no
  `employee_id` can be supplied; repositories always filter by the session
  employee.
- A deterministic pre-filter refuses requests for another employee's data
  (possessives, employee codes, third-person phrasing, manager leave data),
  prompt injection, secret extraction, admin-mode and SQL attempts.

## Guardrails, validation, and failure handling

- Input: 500-char chat cap, empty-message rejection, 8 KB body limit, per-user
  rate limiting (login is throttled per IP+email and IP).
- Output: schema validation, React text-only rendering, no
  `dangerouslySetInnerHTML`; malformed widget payloads are rejected client-side.
- Gemini/provider failures (timeout, 429, 5xx, malformed, safety block) get
  bounded retries with backoff, then a friendly template fallback; there is no
  paid-provider failover. Provider errors never crash the chat.
- Structured logs carry request IDs, intent, provider outcome and errors, but
  never message bodies, PII, or secrets.

## Tests

160 backend tests (fully offline; LLM HTTP mocked, mock provider forced) cover
repositories, auth/JWT/CSRF, authorization, intent routing, guard/injection
battery, orchestration with zero-LLM assertions, provider failure modes, and
validation. 45 frontend Vitest tests cover login/session/logout, widgets,
quick actions, malformed payloads, 401/429 handling, and navigation.

## A bug found while taking screenshots, and fixed

"How many leaves does Rahul have?" was initially answered with the signed-in
user's own balance instead of a refusal (the guard only matched possessives).
Fixed by adding third-person ("does Rahul have…") and manager-data patterns to
`backend/app/guard.py`, with regression tests in `backend/tests/test_intent.py`.

## Known limitations (honest)

- Chat is single-turn; the transcript lives in the frontend.
- Rate limiters are in-memory, so they are per-process (multi-instance needs a
  shared store such as Redis).
- JWTs are stateless: logout clears the cookie, but a copied token stays valid
  until expiry (deactivating the employee kills it immediately).
- SQLite by default (models/migrations are PostgreSQL-compatible).
- The LLM is optional; with `mock` there is no live model call.
- No streaming responses.

## With more time

PostgreSQL + Redis, refresh-token rotation/revocation, streaming replies,
a scored evaluation harness, a leave-application flow with an explicit
confirmation widget, a manager view with correct authorization, Playwright
end-to-end tests, and CI running the full suite (CI was added after this note's
first draft).
