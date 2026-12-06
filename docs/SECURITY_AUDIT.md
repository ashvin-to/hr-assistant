# Security & Integration Audit

**Scope:** the completed application (including the bubble/rate-limit fixes):
FastAPI backend (`backend/app/**`, migrations, scripts), React frontend (`frontend/src/**`),
configuration (`.env.example`, Vite proxy), and both test suites.
**Method:** code inspection of every backend module and the frontend API/render path;
targeted greps (employee-id flow, fetch usage, logging, secrets, CORS/debug flags);
live reproduction of the chat rate-limit behaviour; new regression tests for every
confirmed issue. No browser automation was used (per instruction); frontend behaviour
was verified with component tests and mocked fetch, **not** in a real browser.
**Rule compliance:** no paid APIs/fallbacks, no new features or endpoints, no schema
changes, no Playwright, all tests offline with the mock provider.

> This application is **not** claimed to be completely secure. Findings below separate
> *verified vulnerabilities* (reproduced/inspected in code, now fixed + regression-tested)
> from *theoretical/residual risks* (documented, mitigations noted).

## Findings by severity

### Critical — none confirmed
No direct compromise of employee data or application control was found. Employee-data
isolation held in every reproduction attempt (see Verified-safe list).

### High — none confirmed
No authentication bypass or practical unauthorized-access path was found. The core guarantees (session-only identity, parameterized ORM, enum-only LLM
output, no employee data to the LLM) verified intact under the security tests
with two distinct accounts.

### Medium (verified, fixed)

**M1 — Login had no throttling, and account existence leaked via timing.**
Pre-fix: `/auth/login` had no rate limiter (unbounded online guessing, slowed only by
Argon2id cost), and unknown/inactive accounts skipped password verification entirely
(short-circuit `or`), so response time revealed whether an email exists despite the
generic error body.
*Fix:* per-(IP,email) limiter (5/min) **and** per-IP limiter (20/min), checked before
credential work, 429 + `Retry-After`; exactly one Argon2id verify on every path via a
dummy hash for unknown accounts (`verify_password_or_dummy`).
*Tests:* `test_login_throttling_per_email`, `test_login_throttling_per_ip`,
`test_verify_or_dummy_rejects_unknown_without_crashing` (+ all pre-existing auth tests).
*Residual:* limiters are in-memory/single-process; peer IP only (X-Forwarded-For is
deliberately not trusted), so behind a proxy all clients may share one bucket — see I2.

**M2 — Request bodies were unbounded.**
Pre-fix: no body-size limit anywhere; a multi-MB JSON body would be fully buffered by
Starlette before Pydantic length validation rejected the oversized field.
*Fix:* `BodySizeLimitMiddleware` rejects `POST /chat` and `POST /auth/login` bodies
> 8192 bytes with 413 before parsing (schemas need < 1 KB).
*Tests:* `test_oversized_bodies_rejected_413`.
*Residual:* relies on `Content-Length`; a chunked-encoding client without the header
bypasses the pre-check but still hits Pydantic/field limits after buffering — a reverse
proxy body limit is the production answer.

### Low (verified, fixed)

**L1 — JWTs carried no issuer/audience.** Any token signed with the same secret (e.g. a
future second service) would have been accepted. *Fix:* `iss=acme-hr-assistant`,
`aud=acme-hr-api` minted and required on decode (`require exp/iat/sub/iss/aud`);
algorithm remains server-pinned to HS256. *Tests:* missing-iss, wrong-aud, expired, and
`alg=none` confusion tokens all → 401.

**L2 — Frontend runtime validators accepted impossible data.** Dates were only checked
non-empty (e.g. `2021-13-40` passed), and negative/inconsistent balance numbers passed.
Backend guarantees these today, but the frontend is the last rendering gate.
*Fix:* strict calendar-date validation, non-negative integer checks, quota =
used + remaining consistency, `days > 0`, start ≤ end. *Tests:* 5 new malformed-payload
cases in `api.test.ts`.

**L3 — Default database path depended on process CWD.** `sqlite:///./acme_hr.db` meant
starting the backend or running scripts from another directory silently used a different
(stray, empty) database. *Fix:* absolute default under `backend/` in app config; relative
`sqlite:///./…` URLs are resolved against the backend directory in Alembic env,
`scripts/reset_db.py`, and `scripts/seed.py`. *Test:* `test_database_url_default_is_absolute_backend_path`.

**L4 — Classifier output length unbounded for Gemini.** Groq requests cap `max_tokens`;
Gemini had no equivalent cap when parsing. *Fix:* classifier text > 10,000 chars is
malformed. *Test:* `test_classifier_oversized_output_rejected`.

### Informational / residual risks (documented, not "fixed" — with rationale)

- **I1 — Stateless JWT survives logout until expiry (verified by test).** Logout clears
  the cookie; a copied token remains usable for up to 60 min. Accepted for this demo's
  threat model because: TTL is short (60 min), every request reloads the employee from
  the DB (deactivation/deletion kills a token immediately — tested), and the
  data is fictional demo data. Immediate revocation would require a server-side
  denylist/session store — disproportionate here; revisit before any real deployment.
  Test: `test_stateless_jwt_survives_logout_until_expiry_documented` (pins the behaviour
  so a future change is deliberate).
- **I2 — All rate limiters are in-memory, single-process** (chat 60/min per employee —
  justified: humans can't type that fast; the original 20/min was exhausted by *page
  navigation* firing multiple chat calls, now mitigated by frontend dedup + session
  cache; login 5/min per IP+email, 20/min per IP). Multi-instance deployments need a
  shared store (e.g. Redis). Unauthenticated chat attempts don't consume chat quota
  (auth runs first) but do hit the login limiter surface on `/auth/login`.
- **I3 — The regex prompt-injection guard is heuristic defence-in-depth only.** Novel
  phrasings can evade it. The actual boundaries, all verified: identity only from the
  session; repositories only ever called with that id; LLM output restricted to the
  Intent enum + a leave-type string (which can only *narrow* the caller's own balance
  query — tested with a manipulated `leave_type_code="ACM-001"`); no SQL/tool surface
  reachable from model output; employee data never sent to the classifier (asserted);
  policy summarization receives only retrieved excerpts and is numeric-guarded with
  excerpt fallback (tested invented-number and grounded-number cases).
- **I4 — `COOKIE_SECURE` defaults to `false`** (required for local HTTP dev). Production
  over HTTPS **must** set `COOKIE_SECURE=true`; the app does not force it because the
  assessed deployment is local HTTP. SameSite=Lax + HttpOnly + Path=/ + Max-Age aligned
  to token expiry verified in the `Set-Cookie` header.
- **I5 — No CORS middleware exists; deployment is same-origin by design.** Dev: Vite
  proxy (`localhost:5173` is in the trusted-Origin allow-list). Prod: serve the built
  frontend from the same origin via a reverse proxy, or set `CORS_ALLOWED_ORIGINS` to
  the exact frontend origin. The Vite proxy does not weaken the backend Origin check —
  the browser's real Origin is forwarded and validated.
- **I6 — Live Groq/Gemini calls remain unverified without real keys** (all adapter tests
  use mocked transports). Gemini response parsing is defensive across documented shapes;
  Groq strict structured-output mode is request-shaped but unproven live. Mock mode is
  the tested path and the assessment default.
- **I7 — Server logs**: no message bodies, names, passwords, or provider keys are logged
  (verified by grep; logs carry request-ids, intent outcomes, error *types*). One
  exception to note: `logger.exception` on DB errors prints the SQLAlchemy traceback,
  which may include bound parameter *ids* — logs must be access-controlled like any
  server log. No audit trail of successful logins/data accesses exists (noted earlier).
- **I8 — Frontend data-page cache is session-scoped**: Home/Profile/Balance/History
  answers are cached until logout/session-expiry (then cleared — tested by switching
  accounts: Priya's cached Sick balance does not leak into Sneha's session). Chat is
  never cached. Staleness within a session is a documented trade-off, not a leak.
- **I9 — Policy content is seed data.** "Indirect injection via policy text" is only
  theoretical here because `leave_policies` rows are first-party demo content; if
  policies ever become user-editable, the untrusted-content handling in the summarizer
  prompt + numeric guard must be revisited.

## Verified-safe areas (evidence)

- **Data isolation (WS3):** every employee-data repository query filters
  `employee_id == session employee` in-query; joins (balance↔type, request↔type) keep
  the filter; manager is loaded only to render the caller's own manager's *name*.
  Reproduced attempts — other-employee phrasing (guard + own-name exception), forged
  `employee_id` in body/query/headers (422 or ignored; identity always the session's),
  `/employees/{id}`-style URLs (404), two-account value isolation (Priya Sick=9 vs
  Sneha Annual=0) — all correctly scoped. FK pragma = ON on app *and* Alembic
  connections; CHECK/UNIQUE constraints tested.
- **Auth (WS1):** Argon2id (t=3, 64 MiB) hashes only; generic 401 body for unknown/
  wrong/inactive; pinned HS256; expiry enforced; inactive/deleted employees rejected
  per-request from DB state; secret fail-fast ≥32 chars at startup.
- **CSRF/Origin (WS2):** mutating cookie requests require an allow-listed Origin
  (Referer only as fallback); `null`, look-alike hosts (`localhost:5173.evil.com`,
  `localhost:5173@evil.com`), malformed, missing-with-cookie, and untrusted values all
  → 403 (tested). The only `fetch` in the frontend is the centralized client (grep);
  `localStorage` holds only the theme preference.
- **LLM boundary (WS4):** classifier receives the raw user message only; strict output
  schema rejects extra fields (`sql: …`), bad enums, non-string codes, empty/non-JSON
  (tested); unknown/ambiguous → `UNKNOWN` with **no** DB access; provider timeout/429/5xx/
  400/401/safety behaviours tested offline incl. Retry-After honoured and bounded
  retries (400/401 not retried); mock provider is deterministic and network-free.
- **Validation/XSS (WS5):** empty/whitespace/>500-char messages → 422; strict
  `extra=forbid` schemas; unknown leave types → explicit not-found (distinct from
  genuine zero, tested at API level); script-like and unicode input is inert (backend
  never echoes it as HTML; frontend renders text only — tested that no `<script>`
  element is created); no `dangerouslySetInnerHTML` exists in the codebase (grep).
- **Resilience (WS6):** DB errors → generic structured failure, no fabricated facts,
  no exception leak (tested with a sabotaged tool); provider failures degrade to
  deterministic templates/`UNKNOWN`; employee facts never depend on any provider.
- **Config (WS8):** only `.env.example` exists (no committed `.env`, no private keys or
  provider keys anywhere — grep); no CORS middleware, no debug mode, no wildcard
  origins; `uv.lock --check` passes; `package-lock` present, `npm ls` clean (no
  Playwright — removed, and no browser automation was used in this audit).

## Tests added

- Backend `tests/test_security.py` (**23 tests**): JWT alg/iss/aud/expiry,
  documented stateless-logout behaviour, dummy-verify, Origin variants (5) + Referer
  fallback, header/query identity manipulation, two-account isolation values,
  classifier leave-type manipulation, policy-summary grounding (invented → fallback,
  grounded → used, no employee data forwarded), 413 body limits (chat+login), login
  throttling (per-email default + per-IP override), script/unicode inertness,
  oversized classifier output, Groq 400 no-retry, absolute DB-path default.
- Frontend (**+7 tests → 40**): impossible date / negative & inconsistent balances /
  zero-day history / end-before-start rejection; account-switch cache clearing
  (logout → other account sees only own data); script-like message creates no element.

## Remaining untested / out of scope

Real-browser behaviour (visual layout, actual cookie handling in a browser, HMR),
live Groq/Gemini calls (no keys), multi-instance rate limiting, production HTTPS/
reverse-proxy topology, PostgreSQL, and pen-testing beyond the in-repo test battery.
The seeded demo database file and demo password are public-by-design fictional data.
