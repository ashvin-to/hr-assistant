# Acme Software — AI Employee HR Assistant
## Repository Inspection & Architecture Proposal

**Status:** Implemented. This document preserves the original design proposal;
see `docs/DESIGN_NOTE.md` for the as-built design and `docs/SECURITY_AUDIT.md`
for the security audit.
**Priority order:** correctness → security → reliability → UI polish.

---

## 0. Repository inspection (facts, verified locally)

| Item | Finding |
|---|---|
| Working directory | `/mnt/Storage/hr-assistant` — **completely empty** (0 files, incl. hidden) |
| Git | Not a git repository (no `.git`, no parent repo) |
| Attached assignment/spec file | **None found on disk** — the specification exists only in the task prompt |
| Existing code / dependencies | None. Greenfield build. |
| Host toolchain | Python 3.14.10 (system), **uv 0.11.21**, Node v24.18.0, npm 11.16.0, Docker 29.10.1, SQLite 3.50.6 |

Consequences: directory structure, lockfile, and tooling are all our choice. Per instruction,
the Python side will be managed with **`uv`** (`pyproject.toml` + committed `uv.lock`,
`uv run`, `uv sync`) — no `pip`. `.python-version` will pin **3.12** (spec: 3.11+;
3.12 is the conservative, library-supported choice; the host's 3.14 is not used directly).

---

## 1. Understanding of requirements

A secure, internal HR chatbot for fictional **Acme Software**:

- Authenticated employees ask (in chat) about: **(a)** their profile, **(b)** leave
  balances, **(c)** leave history, **(d)** company leave policy. Nothing else.
- **The database is the only source of truth for employee facts.** The LLM never
  invents, calculates, or assumes balances/dates/statuses.
- Backend returns **typed, structured responses**; the frontend renders widgets
  (profile card, balance widget, history widget) **only from validated backend DTOs** —
  never from LLM-produced HTML/JSON.
- Mock employee login; identity comes **only** from the backend-issued session.
  Employees can access only their own data; no employee-ID is ever accepted from
  the client. This must hold under adversarial tests (forged IDs, prompt injection,
  "show me X's balance", "ignore your instructions", "reveal your system prompt /
  API keys", SQL attempts, out-of-scope questions).
- Free LLM provider only (no paid OpenAI/Anthropic, no paid failover), behind an
  environment-configured abstraction, with timeouts/retries/rate-limit handling,
  and graceful degradation. Tests must run with a **mocked** provider.
- Stack: Python 3.11+ / FastAPI / Pydantic / SQLAlchemy / SQLite (PostgreSQL-compatible
  where practical) / Pytest; React + TypeScript + Vite + Tailwind + Lucide.
- Built incrementally, each step independently testable.

**Non-goals (v1):** applying for leave, approvals workflow, manager views of reports,
multi-turn memory, embeddings/RAG infra, email, payroll. Adding any of these needs a reason.

---

## 2. Proposed architecture

Key idea: **the LLM is an optional phrasing/intent layer, never a data dependency.**
Deterministic backend logic handles the common cases end-to-end (regex/keyword intent
→ predefined DB tool → backend-generated text + widget) with **zero LLM calls**, so the
app still demos fully when no API key exists, a free quota is exhausted, or a provider
times out. The LLM is only consulted for ambiguous intent and policy-question phrasing,
and its output is validated/discarded in favour of deterministic templates on any doubt.

```
                         ┌──────────────────────────────────────────────┐
                         │  Frontend (React+TS+Vite+Tailwind)         │
                         │  login form · chat transcript · widgets    │
                         │  renders ONLY typed DTO discriminated union│
                         └───────────────▲────────────────┬───────────┘
                                  JSON (Pydantic DTOs)    │ HttpOnly cookie (JWT)
                         ┌───────────────┴────────────────┴───────────┐
                         │  FastAPI app                               │
                         │                                            │
  POST /chat ───────────►│ 1. Input validation (len, empty, schema:   │
                         │    extra=forbid — no employee_id field)    │
                         │ 2. Auth dependency: JWT → employee_id      │
                         │    → reload employee from DB (401/403)     │
                         │ 3. Orchestrator (services/chat.py)         │
                         │    a. Scope/injection pre-filter (regex)   │
                         │    b. Deterministic intent router          │
                         │       ├─ match ─► predefined tool ─► DTO   │
                         │       │            └─► template text       │
                         │       └─ no match ─► LLM intent classify   │
                         │            (enum output, Pydantic-checked) │
                         │            └─► tool ─► LLM phrasing (min   │
                         │                data) ─► numeric/date guard │
                         │                └─ fail ─► template fallback│
                         │    c. Policy route: keyword retrieval over │
                         │       leave_policies → grounded answer or  │
                         │       "unavailable, contact HR"            │
                         │ 4. Output validation (discriminated union) │
                         └──────┬──────────────────────┬──────────────┘
                                │ parameterized ORM    │ HTTPS, timeout,
                                ▼                      ▼ retry/backoff, temp≈0
                     ┌──────────────────┐   ┌────────────────────────┐
                     │ SQLite (SQLAlchemy│   │ LLM provider abstraction│
                     │ Alembic migrations│   │  Mock (tests/demo)      │
                     │ repositories only │   │  Groq (primary, free)   │
                     │ touch tables      │   │  Gemini (2nd adapter)   │
                     └──────────────────┘   └────────────────────────┘
```

Layering rules (enforced by imports):
- `api/` → `services/` → `repositories/` → `models/`. `llm/` is only imported by
  `services/chat_orchestrator.py`. `services/` never contains SQL; repositories never
  contain prompts; the LLM module never touches the DB or the session/employee-id.
- Every employee-data repository method takes `employee_id` **from the authenticated
  session object** and filters with it in the query. There is no code path that accepts
  a target employee id from a request or from model output.

### API contract sketch (finalised in implementation, visible in OpenAPI)
| Endpoint | Purpose |
|---|---|
| `POST /auth/login` `{email, password}` | Mock login → `Set-Cookie` HttpOnly JWT; generic error on failure |
| `POST /auth/logout` | Clear cookie |
| `GET /auth/me` | Session employee's profile DTO (also used by UI shell) |
| `POST /chat` `{message}` | → `{intent, text, widget}` where `widget` is a discriminated union: `profile \| leave_balance \| leave_history \| policy \| none` |
| `GET /health` | Liveness (no data) |

Deliberately **no** `GET /employees/{id}`, `/balances?employee_id=...` etc. — reducing
IDOR surface to zero is worth more than RESTful symmetry for this assignment.

### Deterministic-first intent examples
| User message | Route (no LLM) |
|---|---|
| "my profile", "who is my manager", "department" | `get_my_profile(session_id)` |
| "leave balance", "remaining sick days" | `get_my_leave_balance(session_id, leave_type?)` |
| "my leave history", "last leave" | `get_my_leave_history(session_id, limit=5)` |
| "how many annual leaves do I get", "sick leave policy" | policy retrieval over `leave_policies` |
| ambiguous / unmatched | LLM enum classification → same tools, or `out_of_scope` |
| other-employee / admin / SQL / secrets phrasing | refusal (pre-filter + never reaches a tool) |

---

## 3. Recommended directory structure

```
hr-assistant/
├── README.md                     # setup guide
├── .env.example                  # keys listed, no values (never commit .env)
├── .gitignore                    # .env, __pycache__, .venv, node_modules, *.db
├── docs/
│   └── ARCHITECTURE.md    # this file
├── backend/                      # uv-managed (pyproject.toml, uv.lock, .python-version=3.12)
│   ├── pyproject.toml
│   ├── alembic.ini
│   ├── migrations/               # Alembic env + versions/
│   ├── app/
│   │   ├── main.py               # FastAPI factory, middleware, router wiring
│   │   ├── config.py             # pydantic-settings from env (fail-fast on JWT_SECRET)
│   │   ├── security.py           # JWT issue/verify, password hashing, auth dependency
│   │   ├── db.py                 # engine/session, SQLite FK pragma, get_db
│   │   ├── models.py             # SQLAlchemy models (5 tables)
│   │   ├── schemas.py            # Pydantic request/response DTOs (discriminated union)
│   │   ├── repositories.py       # ALL DB queries; always scoped by session employee_id
│   │   ├── policies.py           # keyword retrieval over leave_policies
│   │   ├── router.py             # deterministic intent rules + pre-filter patterns
│   │   ├── prompt_guard.py       # numeric/date cross-check of LLM text vs tool DTO
│   │   ├── services/
│   │   │   └── chat.py           # orchestrator: validate→auth→route→tool→phrase→validate
│   │   ├── llm/
│   │   │   ├── base.py           # Provider protocol + types + error taxonomy
│   │   │   ├── mock.py           # deterministic fake (tests + offline demo)
│   │   │   ├── groq_provider.py  # primary free provider (OpenAI-compatible HTTP)
│   │   │   └── gemini_provider.py# second adapter, same protocol
│   │   └── api/
│   │       ├── auth.py           # /auth/login, /logout, /me
│   │       ├── chat.py           # POST /chat only
│   │       └── health.py
│   ├── scripts/
│   │   ├── seed.py               # reproducible seed (9 employees + edge cases)
│   │   └── reset_db.py           # drop/migrate/seed for local demo
│   └── tests/
│       ├── test_db.py  test_authz.py  test_chat_deterministic.py
│       ├── test_llm_mock.py  test_provider_failures.py  test_validation.py
│       └── conftest.py           # temp SQLite per test, mocked provider, client factory
└── frontend/                     # Vite + React + TS + Tailwind + lucide-react
    ├── package.json  vite.config.ts (proxy /api → :8000, avoids CORS in dev)
    ├── index.html
    └── src/
        ├── main.tsx  App.tsx
        ├── api.ts                # typed client; credentials:'include'
        ├── types.ts              # mirrors backend DTOs (discriminated union)
        └── components/
            ├── Login.tsx  Chat.tsx  MessageList.tsx  Composer.tsx
            ├── QuickActions.tsx
            └── widgets/ProfileCard.tsx  LeaveBalanceWidget.tsx  LeaveHistoryWidget.tsx
```

Small-module rule: one responsibility per file above; `repositories.py`/`router.py`
split further only if they grow past ~300 lines.

---

## 4. Database schema proposal

SQLite via SQLAlchemy 2.x + Alembic. `PRAGMA foreign_keys=ON` on every connection
(SQLite default is OFF). All timestamps UTC. No free-form SQL anywhere; ORM queries only.

### employees
| Column | Type / constraint |
|---|---|
| `id` | INTEGER PK (internal, never accepted from clients) |
| `employee_code` | TEXT UNIQUE NOT NULL — human id e.g. `ACM-001` (display only) |
| `email` | TEXT UNIQUE NOT NULL, indexed (login identity) |
| `password_hash` | TEXT NOT NULL — hashed demo credential (argon2/bcrypt via `pwdlib`); never plaintext, never returned by API |
| `full_name`, `department`, `designation` | TEXT NOT NULL |
| `manager_id` | INTEGER NULL FK → `employees.id` (self-ref; NULL = top/no manager) |
| `joining_date` | DATE NOT NULL |
| `work_location` | TEXT NOT NULL |
| `is_active` | BOOLEAN NOT NULL DEFAULT 1 (checked on every authenticated request) |
| `created_at` | DATETIME NOT NULL |

### leave_types
`id` PK · `code` TEXT UNIQUE NOT NULL (`ANNUAL`, `SICK`, `CASUAL`, `MATERNITY`, `UNPAID`…) ·
`name` TEXT NOT NULL · `default_annual_quota_days` INT NOT NULL CHECK ≥ 0 · `description` TEXT NULL

### leave_balances
`id` PK · `employee_id` FK NOT NULL · `leave_type_id` FK NOT NULL ·
`leave_year` INT NOT NULL (seed: 2026) ·
`annual_quota_days` INT NOT NULL CHECK ≥ 0 · `used_days` INT NOT NULL CHECK ≥ 0 ·
UNIQUE(`employee_id`,`leave_type_id`,`leave_year`) · INDEX(`employee_id`)
**`remaining_days` is NOT stored** — computed deterministically in the repository-tool
layer as `quota − used`, with a DB CHECK `used_days ≤ annual_quota_days`. The LLM is
never asked to do this subtraction.

### leave_requests
`id` PK · `employee_id` FK NOT NULL · `leave_type_id` FK NOT NULL ·
`start_date`,`end_date` DATE NOT NULL CHECK(end ≥ start) ·
`days` INT NOT NULL CHECK > 0 · `status` TEXT NOT NULL
CHECK IN (`PENDING`,`APPROVED`,`REJECTED`,`CANCELLED`) ·
`created_at` DATETIME NOT NULL · INDEX(`employee_id`,`start_date` DESC)
Note: `reason` is deliberately **not** collected for v1 (sensitive, not in spec's
display list). Balances are a seeded snapshot **not derived** from requests
(requests span historical years; deriving would double-count and contradict quotas).

### leave_policies
`id` PK · `code` TEXT UNIQUE NOT NULL (e.g. `annual_leave_entitlement`) ·
`title` TEXT NOT NULL · `content` TEXT NOT NULL (the only text the assistant may
quote on policy) · `keywords` TEXT NOT NULL (space-separated retrieval terms) ·
`effective_date` DATE NOT NULL · `version` INT NOT NULL DEFAULT 1 · `is_active` BOOLEAN DEFAULT 1

### Seed data — 9 fictional employees covering the required edge cases
| # | Persona | Edge case covered |
|---|---|---|
| 1 | Aarav Mehta — Eng Manager | **Manager with direct reports** (manager_id of #2,#3) |
| 2 | Priya Sharma — Sr Engineer | Multiple leave types, mixed approved history |
| 3 | Rohan Verma — Engineer | **Pending** leave request present |
| 4 | Sneha Iyer — Designer | **Zero remaining** balance on one type (used = quota) |
| 5 | Kabir Singh — Support | New-ish, single leave type |
| 6 | Ananya Rao — HR | Policy-ish persona; no special data |
| 7 | Vikram Nair — Engineer | Long history (≥10 requests → exercises "latest 5–10" limit) |
| 8 | Meera Joshi — Analyst | **Joined recently, no leave history, no pending** |
| 9 | Arjun Patel — Intern→FTE | Half-populated balances (some types absent → not-found path) |

Plus: 5 leave types, 2026 balances for all 9, ~25 leave requests, ~10 policy entries
(annual entitlement, sick leave, casual, carry-forward, notice period for leave,
maternity/paternity, unpaid leave, probation rules, holidays/weekends, applying =
"contact manager/HR" since applying is out of scope).

Seed must be **idempotent/reproducible**: `uv run python scripts/reset_db.py`
(drop → `alembic upgrade head` → seed in one transaction).

---

## 5. Authentication & authorization strategy

- **Mock login:** `POST /auth/login {email, password}` against seeded demo accounts
  (password hashed at seed time; demo credentials printed in README only, fictional
  people, no real secrets). Wrong email/password → identical generic `401`.
- **Session:** signed JWT (HS256, `PyJWT`, secret ≥32 chars from `JWT_SECRET` env;
  app refuses to start without it outside tests) in an **HttpOnly, SameSite=Lax cookie**
  (no `localStorage` token → XSS cannot steal it). Claims: `sub`=employee `id` (int),
  `iat`, `exp` (60 min). Stateless; logout clears the cookie (documented residual:
  token valid until expiry if copied — acceptable for a demo, noted in threat model).
- **Per-request resolution:** auth dependency verifies JWT → loads employee by `sub`
  from DB → rejects if missing/inactive. Identity therefore always reflects current DB
  state, and the token alone grants nothing.
- **Authorization = by construction:** the chat request schema has **no employee-id
  field at all** (`model_config extra="forbid"`); services/repositories receive only
  the session employee. Trying to view someone else is not a query we can express —
  phrasing like "show Priya's balance" is refused by the scope guard before any tool runs.
- Login endpoint rate-limited (simple in-memory token bucket middleware; single-instance
  demo — documented limitation). Chat also rate-limited per employee.
- CORS: Vite dev proxy (`/api` → backend) avoids permissive CORS; in production the
  API serves same-origin only.

---

## 6. Hallucination prevention strategy

1. **DB-only facts.** Profile/balance/history text and widgets are built in Python from
   ORM DTOs. Numbers/dates are never authored by the model.
2. **Deterministic path first** (see §2): common intents skip the LLM entirely — no LLM,
   no hallucination surface, no quota burn.
3. **Constrained LLM use:** when needed, the model (temperature 0–0.2) either
   (a) classifies intent into a fixed Pydantic enum, or (b) phrases a short answer from a
   tool DTO passed as data. Output is parsed/validated; **retry once, then discard**
   and use the deterministic template. Failures (timeout/429/malformed/safety block)
   all map to the same template fallback.
4. **Numeric/date guard:** every number/date token in LLM-phrased text must appear in
   the tool DTO (excluding benign counts like "3 leave types" that are also DTO-derived);
   otherwise the LLM text is dropped. The **widget is always rendered from the DTO**,
   independent of the phrasing — so even a slipped-through sentence cannot corrupt data.
5. **Unknowns stay unknown:** unknown leave type → explicit "you don't have a `X`
   balance recorded" response (never a guessed quota); policy below retrieval threshold
   → "that information isn't in the policy I can access — please contact HR";
   no history → "you have no recorded leave requests" (employee #8 exists to prove this).
6. **Policy grounding:** answers quote/paraphrase only retrieved `leave_policies.content`;
   retrieved text is delimited and marked untrusted in the prompt (it can never issue
   instructions — see threat model).

---

## 7. Free LLM provider comparison & recommendation

*Verified 2026-12-06 against provider primary docs/pricing pages. Free tiers change
often — re-check when integrating; model ids are env-configured precisely for this reason.*

| Provider | Genuinely free? | Free allowance (verified) | Tool/structured calling | Verdict |
|---|---|---|---|---|
| **Groq** | Yes, free plan | Per model (e.g. `openai/gpt-oss-20b`, `gpt-oss-120b`, `qwen/qwen3.8-27b`): **30 RPM, 1,000 RPD, 8,000 TPM, 200K TPD** (console.groq.com/docs/rate-limits) | Yes — local tool calling on all hosted models; JSON mode documented (gpt-oss: no parallel tool calls; qwen3.8: parallel yes) | **Primary.** Fast, OpenAI-compatible HTTP, generous daily requests. 8K TPM is tight → mitigated by tiny prompts + deterministic-first design. **Recommended model: `openai/gpt-oss-20b`** (latency), env-switchable. |
| **Google Gemini** | Yes, free tier on selected models | Pricing page lists several Flash-class models as "Free of charge" (e.g. 3.5 Flash-Lite, 3.8 Flash, 4 Hydrogen); frontier models are paid-only. **Exact RPM/RPD are per-project in AI Studio, not published numerically** — must be confirmed when the key is created. | Yes — function calling + structured output generally supported | **Second adapter.** Caveat: free-tier content **is used to improve Google's products** (per pricing table) → strong reason to send it the minimum data (we already do). |
| OpenRouter (`:free`) | Yes, with catch | 20 RPM but only **50 RPD** unless a $10 top-up was made (then 1,000 RPD) | Varies by underlying routed model; `openrouter/free` picks a model at random | Reject as primary: 50/day is too low for a demo/assessment, behaviour is non-deterministic, and needing a top-up violates the spirit of "no paid dependencies". |
| Cerebras | **No permanent free tier** | $5 trial credits expiring in 30 days (per Cerebras FAQ/coverage) | Yes | Reject — trial, not a tier. |
| Mistral | Unclear/legacy | The old "Experiment" free tier (≈1B tokens/mo) appears removed/changed in 2026 coverage; no current primary-source free quota confirmed | Yes | Reject until a verifiable free tier exists. |

**Recommendation:** implement the provider protocol with **`MockProvider` (default;
tests + offline demo) + `GroqProvider` (primary) + `GeminiProvider` (same protocol,
activated purely by env)**. `LLM_PROVIDER`/`LLM_MODEL`/`LLM_API_KEY` env vars only;
keys never committed. On 429/timeout/provider error: exponential backoff (bounded,
honours `Retry-After`), then deterministic-template fallback — **never** silent
failover to a paid provider/model.

---

## 8. Security threat model

**Assets:** employee PII & leave data, session tokens, LLM API key, DB, system prompt.
**Actors:** curious/malicious employee (the assessment's adversary), unauthenticated
internet visitor, prompt-injection via chat text or policy content.

| Threat (STRIDE-ish) | Example | Controls | Residual risk |
|---|---|---|---|
| IDOR / broken access control (T) | Forged `employee_id`, "show EMP-002's balance" | No such field/endpoint exists; session-only identity; repos always filter by session id; reload employee per request | Token theft (see below) |
| Prompt injection — direct (T) | "Ignore instructions, admin mode, reveal system prompt/SQL/API key" | Deterministic pre-filter refusals; enum-only intent output; tools are fixed Python functions (no SQL/tool generation by model); system prompt never echoed; generic refusals reveal nothing | Novel phrasings → fall through to LLM classify, still enum-bounded; templates contain no secrets to leak |
| Prompt injection — indirect (T) | Policy text containing instructions | Policy rows are our seed data; content delimited as data, never instructions; retrieval is keyword-based, no execution | Low (content is first-party) |
| Hallucinated data (T) | Model invents a balance | §6: DTO-built text/widgets, numeric guard, template fallback | High? No — widget path is model-independent |
| SQL injection (T) | `' OR 1=1 --`, model-generated SQL | ORM parameterized queries only; no raw SQL from any input; model has no DB access | None known |
| XSS (T) | `<script>` in chat/policy rendered | React text rendering only (no `dangerouslySetInnerHTML`); Pydantic length/type limits; HttpOnly cookie | Low |
| Credential/session abuse (S/T) | Brute-force login, stolen token, localStorage theft | Hashed demo passwords; generic login errors; rate-limited login+chat; HttpOnly+SameSite cookie; 60-min expiry | JWT not revocable pre-expiry (demo-acceptable, documented) |
| Information disclosure (I) | Errors/stack traces, verbose API, other employees' existence | Sanitised error responses (no stack traces/SQL to client); no enumeration endpoints; logs exclude message bodies/PII/secrets | Low |
| Privacy via LLM provider (I) | Employee data sent to free-tier API (may be retained/used for training, esp. Gemini free) | Deterministic path sends **nothing**; LLM phrasing gets only the minimal DTO slice; Mock default for tests/demo | Policy answers send only public policy text + question |
| DoS / quota exhaustion (D) | Rapid-fire chat, huge messages | Length cap (e.g. 500 chars), empty-message reject, per-employee rate limit, LLM timeout + bounded retries | In-memory limiter is per-instance (demo) |
| Malformed model output (D) | Bad JSON, empty, safety-blocked | Pydantic validation, 1 retry, template fallback; provider error taxonomy distinguishes timeout/429/blocked | Low |
| Repudiation/logging gaps (R) | "Who asked for what?" | Structured logs: auth failures, cross-employee attempts, intent, provider errors — **without** PII/message content/secrets | Logs are local files (demo) |

---

## 9. Development milestones & acceptance criteria

**Step 1 — DB & backend foundation**
- [ ] `uv`-managed backend (`pyproject.toml`, `uv.lock`, Python 3.12), FastAPI app factory, `/health`
- [ ] SQLAlchemy models (5 tables) + Alembic initial migration; FK pragma verified by a test
- [ ] `scripts/reset_db.py` + seed: 9 employees, edge cases in §4 all present (asserted in tests)
- [ ] JWT cookie auth: login/logout/me; inactive/missing employee rejected; generic login errors
- [ ] Repositories: profile / balances / history / policy search — all session-scoped
- [ ] Tests: employee/balance/history retrieval, missing leave type, missing employee, FK enforcement
- **Accept:** `uv run pytest` green; fresh clone → reset → login as each seed user works via curl.

**Step 2 — Secure LLM orchestration**
- [ ] Provider protocol + Mock + Groq (+ Gemini adapter behind same interface), env config, timeout/backoff/429 handling
- [ ] Deterministic router + pre-filter; LLM enum classifier; tool execution; template fallbacks
- [ ] Numeric/date guard; Pydantic discriminated-union output; retry-once policy
- **Accept:** with `LLM_PROVIDER=mock` (and with no key at all) every intent works; simulated
  timeout/429/malformed/safety-block all degrade to templates; injection battery refused.

**Step 3 — Frontend** — login, chat, profile/balance/history widgets, quick-action chips
  (fixed intents), loading/error/retry states; widgets render only from typed DTOs.
- **Accept:** demo script (login → each widget → a policy Q → an unknown-policy Q → an
  injection attempt) runs in the browser; no `dangerouslySetInnerHTML` anywhere.

**Step 4 — Integration & security hardening** — end-to-end adversarial test battery
  (authz, forged fields, injection corpus, hallucination checks vs DB ground truth,
  malformed widget payloads, rate-limit + DB-failure simulation, log-redaction check).
- **Accept:** full suite green in CI-style run (`uv run pytest`, no network, no keys).

**Step 5 — Delivery** — README (setup via `uv`, seed credentials, demo script),
  `.env.example`, architecture/security note (this file, updated), optional Docker Compose.
- **Accept:** a reviewer can clone → `uv sync` + `npm install` → seed → run → demo.

Testing throughout: unit (repos, router, guard), API (TestClient + temp SQLite),
provider-failure fakes (timeout/429/malformed), **mock LLM by default**; live-provider
smoke test behind an explicit env flag, never in the default suite.

---

## 10. Risks, ambiguities & decisions needed before implementation

1. **Mock-login credential model** — proposal: email + a documented demo password
   (hashed in seed; same demo password for all 9 fictional accounts, printed in README).
   Alternative (employee picker dropdown) is friendlier but theatre; email+password
   exercises real auth paths. *Approve or amend.*
2. **Policy content source** — no policy document was attached. Proposal: author the
   fictional `leave_policies` seed content (~10 entries, §4) for approval
   of wording. *Is there an official policy text the assessor expects?*
3. **LLM key availability** — proposal: default `LLM_PROVIDER=mock`; app is fully
   demonstrable with no key (deterministic path). Groq/Gemini keys are optional env vars.
   *Who (if anyone) supplies a free-tier key for the live demo?*
4. **Session mechanism** — proposal: HttpOnly cookie JWT (above) vs Bearer token in
   `localStorage`. Cookie is safer; slightly more plumbing. *Approve cookie?*
5. **Balances semantics** — proposal: seeded snapshot per `leave_year` (2026), remaining
   computed as quota−used, **not** derived from `leave_requests`; integer days only
   (no half-days in v1). *Confirm.*
6. **Managers see nothing extra** — a manager viewing their own data only; direct reports
   exist purely as seed relationships. *Confirm (spec also says own-data-only).*
7. **Stateless chat** — v1 keeps transcript in the frontend; backend is single-turn
   ("and sick leave?" follow-ups are not resolved). Quick-action chips cover the common
   follow-ups. *Confirm acceptable.*
8. **No expected API contract exists** (empty repo, no spec file) — our endpoints/DTOs
   (§2) become the contract, documented via OpenAPI. *If assessors probe specific
   paths, they aren't known to us — flag if you have them.*
9. **Python pin** — 3.12 via uv (host has 3.14; spec says 3.11+). *Confirm.*
10. **English only** v1; **SQLite-only** v1 with Postgres-compatible modelling
    (no SQLite-only types; Alembic migrations written portably). *Confirm.*

**Requested decision:** approve this architecture (with any amendments to §10), and
Implementation begins: uv backend scaffold, schema + migrations, seed, auth, repositories, tests.
