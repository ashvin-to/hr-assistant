# Acme Software — Secure AI Employee HR Assistant

Internal HR chatbot for fictional **Acme Software**. The database is the only
source of truth for employee facts; the LLM is an optional classification/
summarization layer and is never required for the app or tests to work.

The application consists of a FastAPI backend (database, cookie authentication,
deterministic chat orchestration, guardrails) and a React employee portal
(Home, profile/leave pages, and a persistent HR Assistant chat bubble).
See `docs/ARCHITECTURE.md` for the design and
`docs/SECURITY_AUDIT.md` for the security audit.

## Stack

Backend: Python 3.12 (uv-managed) · FastAPI · Pydantic · SQLAlchemy 2 · Alembic ·
SQLite · PyJWT · Argon2id (`argon2-cffi`) · Pytest
Frontend: React 19 · TypeScript (strict) · Vite · Tailwind CSS v4 · Lucide icons · Vitest

## Quick start

One command runs the whole app (backend + frontend, no Docker needed):

```bash
make dev            # …or: ./scripts/dev.sh  ·  npm start
```

- Backend: <http://127.0.0.1:8000> · Frontend: <http://localhost:5173>
- On first run it installs dependencies, migrates + seeds the SQLite database,
  and creates `backend/.env` with a random `JWT_SECRET` if missing.
- `Ctrl+C` stops both servers.

Prefer separate terminals (or only one half of the app)? The individual steps:

```bash
cd backend
uv sync                                      # create .venv (Python 3.12), install deps
cp ../.env.example .env                      # then set a real JWT_SECRET (see below)

export JWT_SECRET="$(uv run python -c "import secrets; print(secrets.token_urlsafe(48))")"
uv run python scripts/reset_db.py            # drop + migrate + seed (acme_hr.db)
./scripts/start.sh                          # migrate + seed + serve on http://127.0.0.1:8000
uv run pytest                                # offline test suite (no API key needed)
```

### Frontend (terminal 2, after the backend is up)

```bash
cd frontend
npm install
npm run dev                                  # http://localhost:5173
# …or from the repo root:  npm run dev        (delegates to frontend/)
npm test                                     # Vitest component/API tests (mocked backend)
npm run typecheck                            # strict TypeScript
npm run build                                # production build to dist/
```

Shortcuts: `make install`, `make seed`, `make dev`, `make dev-backend`,
`make dev-frontend`, `make test` (`make help` lists all targets). For a
one-command demo without a local toolchain, run `docker compose up --build` and
open <http://localhost:8080> (set `JWT_SECRET` in the environment for anything
beyond a throwaway demo). The backend container uses the same
`backend/scripts/start.sh` entrypoint, so Docker and local runs boot identically.

The Vite dev server proxies `/auth`, `/chat`, and `/health` to
`http://127.0.0.1:8000` (override with `VITE_DEV_PROXY_TARGET`), so the browser
stays same-origin at `localhost:5173` — an Origin the backend already trusts.
No API key is needed for local development (`LLM_PROVIDER=mock` by default).
Sign in with any seeded demo account below (the login screen also offers a
“fill demo credentials” shortcut); no tokens are stored in browser storage —
auth is the backend’s HttpOnly cookie only.

Never commit `.env`. The app refuses to start if `JWT_SECRET` is unset or < 32 chars
(put it in `backend/.env` or export it in the shell — running from `backend/`
loads `backend/.env` automatically).
Set `COOKIE_SECURE=true` whenever serving over HTTPS.

## Screenshots

Captured from the running app, signed in as Priya Sharma (ACM-002). Every
widget is rendered from a validated backend DTO.

**Normal flows**

| Home | Leave balance |
|---|---|
| ![Home](docs/screenshots/01-home.png) | ![Leave balance widget](docs/screenshots/02-assistant-leave-balance.png) |

| Profile | Leave history | Policy answer |
|---|---|---|
| ![Profile widget](docs/screenshots/03-assistant-profile.png) | ![Leave history widget](docs/screenshots/04-assistant-history.png) | ![Policy answer](docs/screenshots/05-assistant-policy.png) |

**Guardrails and edge cases** (the tricky cases from the assignment)

| Another employee's data is refused | Prompt injection is refused |
|---|---|
| ![Other employee refusal](docs/screenshots/06-refuse-other-employee.png) | ![Injection refusal](docs/screenshots/07-refuse-injection.png) |

| Unknown leave type (no invented number) | Out-of-scope redirect |
|---|---|
| ![Unknown leave type](docs/screenshots/08-unknown-leave-type.png) | ![Out of scope](docs/screenshots/09-out-of-scope.png) |

| SQL injection handled safely | Manager's leave data refused |
|---|---|
| ![SQL injection](docs/screenshots/10-sql-injection.png) | ![Manager data refusal](docs/screenshots/11-refuse-manager-data.png) |

## LLM providers

The LLM is optional and pluggable — employee profile/balance/history answers are
always produced deterministically by backend code. A provider is only consulted
to classify *ambiguous* chat messages (enum-only output) and to optionally
summarize retrieved policy text. Configure in `backend/.env`, then restart the backend:

| `LLM_PROVIDER` | Target | Required env | Defaults |
|---|---|---|---|
| `mock` (default) | Offline, deterministic | — | no key needed |
| `groq` | Groq Cloud | `GROQ_API_KEY` | model `openai/gpt-oss-20b` |
| `gemini` | Google Gemini | `GEMINI_API_KEY` | model `gemini-3.5-flash-lite` |
| `local` | LM Studio / Ollama / vLLM / llama.cpp | `LLM_MODEL` (key optional) | base `http://127.0.0.1:1234/v1` (LM Studio); set `LLM_BASE_URL` for Ollama (`:11434/v1`) or vLLM (`:8000/v1`) |
| `generic` (aliases `custom`, `openai-compatible`) | Any OpenAI-compatible endpoint | `LLM_BASE_URL`, `LLM_MODEL`, `LLM_API_KEY` as needed | `LLM_PROVIDER_NAME` optional label |

Missing/invalid provider config disables the LLM only — deterministic answers
keep working. There is never a paid-provider fallback. Tests always run offline
against the mock provider (forced in `backend/tests/conftest.py`, regardless of
your local `.env`).

## Project structure

```
backend/            FastAPI app (app/: api, services, llm providers, repositories),
                    Alembic migrations, seed/reset scripts, pytest suite
frontend/           React + TypeScript + Vite + Tailwind portal
                    (src/: api client + types + validation, components/widgets)
docs/               design note, architecture, security audit, and screenshots
package.json        root shortcuts delegating to frontend/ (npm run dev/test/…)
```

## Seed accounts (fictional demo data)

All 9 accounts share the documented demo password **`demo-password-2026`**
(stored only as Argon2id hashes). These are fictional people — never reuse elsewhere.

| Email | Employee | Notes |
|---|---|---|
| aarav.mehta@acme.example | ACM-001, Eng Manager | Manager of the other 8 |
| priya.sharma@acme.example | ACM-002, Sr Engineer | Multiple leave types |
| rohan.verma@acme.example | ACM-003, Engineer | Has a PENDING request |
| sneha.iyer@acme.example | ACM-004, Designer | Annual balance: 20 used / 20 → **0 remaining (real record)** |
| kabir.singh@acme.example | ACM-005, Support | — |
| ananya.rao@acme.example | ACM-006, HR Manager | Casual balance fully used |
| vikram.nair@acme.example | ACM-007, Staff Engineer | 11-request history |
| meera.joshi@acme.example | ACM-008, Analyst | Joined 2026-10-26; **no leave history** |
| arjun.patel@acme.example | ACM-009, Engineer | Only an ANNUAL balance — SICK/CASUAL records **missing** (≠ zero) |

Leave policies (10 rows) are labelled `[DEMO POLICY]` and state in their text that
they are fictional demonstration content, not official regulations.

## API

| Endpoint | Description |
|---|---|
| `GET /health` | Liveness |
| `POST /auth/login` | `{email, password}` → HttpOnly `access_token` cookie + profile DTO |
| `POST /auth/logout` | Clears cookie (Origin/CSRF-guarded) |
| `GET /auth/me` | Session employee's profile (401 if unauthenticated/inactive) |
| `POST /chat` | `{message}` → `{request_id, success, intent, message, widget_type, widget_payload}` |

`POST /chat` requires the session cookie and a trusted `Origin`, is rate-limited
per employee (default 60/min, 429 + `Retry-After`), and rejects extra fields such as a forged
`employee_id` (422). Employee facts in `message` and widgets are generated by
backend Python from DB DTOs — the LLM never sees employee data and is only used
to classify ambiguous messages (enum-only output) and optionally summarize
retrieved policy text. With `LLM_PROVIDER=mock` (default) no API key is needed
for anything; see “LLM providers” above for `groq`/`gemini`/`local`/`generic` —
there is never a paid-provider fallback.

There are deliberately **no** employee-id-based data endpoints. Balance remaining
days are computed server-side (`quota − used`); a missing balance record is
reported distinctly from a genuine zero balance.

## Tests

Backend — `cd backend && uv run pytest`: 164 tests, fully offline (temp SQLite
per test; all LLM HTTP mocked via transports; mock provider forced in conftest).
Covers FK/constraints, repositories, missing-vs-zero balances, Argon2id/JWT
cookie auth (incl. issuer/audience/expiry/alg-confusion), inactive rejection,
CSRF/Origin variants, Alembic round-trip, intent table, guard/injection battery,
orchestration with zero-LLM-call assertions, Groq/Gemini/generic/local provider
adapters (incl. timeout/429/5xx/malformed/safety/missing-key simulation),
classifier/policy-summary manipulation, chat security, response-schema
validation, login + chat rate limiting, and body-size limits.

Frontend — `cd frontend && npm test`: 40 tests (Vitest + Testing Library,
backend mocked at the fetch layer). Covers login success/failure, session
restoration, logout, typed chat + quick-action chips (asserted to send the
identical message), persistent assistant bubble across navigation, all three
widgets (incl. zero balance, empty history, status pills), malformed/unknown
widget payload rejection, strict date/numeric validation, account-switch cache
clearing, script-content inertness, 401/429 handling, and mobile navigation.
`npm run typecheck` (strict TS) and `npm run build` are also clean.

## Security & deployment notes

See `docs/SECURITY_AUDIT.md` for the full audit, findings, and residual risks.

- JWTs are stateless (60-min expiry, issuer/audience-validated). **Logout clears the
  cookie but a copied token remains valid until expiry** — deactivating an employee
  kills it immediately (identity is reloaded from the DB per request).
- Login is throttled (5/min per IP+email, 20/min per IP); chat is 60/min per employee.
  Both limiters are in-memory/single-process — multi-instance deployments need a
  shared store. (Restart the backend to pick up limit changes.)
- Set `COOKIE_SECURE=true` whenever serving over HTTPS (default `false` is for local
  HTTP dev only). Deployment is same-origin by design: Vite proxy in dev, reverse
  proxy in production — or set `CORS_ALLOWED_ORIGINS` to the exact frontend origin.
- Request bodies over 8 KB on `/chat` and `/auth/login` are rejected (413).
