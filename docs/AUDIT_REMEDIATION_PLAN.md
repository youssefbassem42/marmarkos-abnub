# Audit Remediation Plan — Marmarkos ABNUB Platform

Companion to `docs/CODEBASE_AUDIT_REPORT.md` (report ID `AUDIT-2026-10-26-FULL`, 73 findings).

**Goal:** eliminate every finding in the audit **without breaking the running system**.
**Method:** additive-first, dual-read windows, feature flags with safe defaults, expand/contract migrations, test-first, one concern per PR, formatting never mixed with behaviour.

**Legend:** `[ ]` todo · `[~]` in progress · `[x]` done · `[!]` blocked (needs a human with provider access)

---

## Phase 0 — Stop the bleeding (secrets, test safety, docs)

| # | Item | Finding | Status | Notes |
|---|---|---|---|---|
| 0.1 | Rotate every production secret in the platform secret store | SEC-001 | `[!]` | Requires provider access (Neon, Google Cloud, Cloudinary, Gmail, Brevo, Telegram). Recipe R-01 in the report. **Not started — needs a human.** |
| 0.2 | Empty `backend/.env` in the working copy; keep only `.env.example` | SEC-001 | `[!]` | Blocked until 0.1 is done (otherwise the app stops working). **Not started — needs a human.** |
| 0.3 | Make the test suite hermetic (no third-party credentials) | SEC-002 | `[x]` | `backend/tests/conftest.py` blanks every integration credential before `app.config` is imported. |
| 0.4 | Refuse to run the suite against a non-test database | SEC-003 | `[x]` | `tests/conftest.py` raises unless the database name contains `test`. |
| 0.5 | Block outbound sockets during tests | SEC-002 | `[x]` | Autouse `_no_outbound_network` fixture fails loudly on any external call. |
| 0.6 | `.gitignore`: `*.env.local`, `frontend/coverage/`, cache dirs | SEC-001 | `[x]` | `.gitignore` updated. |
| 0.7 | Document where secrets come from and how to rotate them | SEC-001 | `[x]` | `backend/README.md` — "Secrets & rotation" section. |
| 0.8 | Verify `.env.example` holds placeholders only | SEC-001 | `[x]` | Verified: `change-me` / `USER:PASSWORD@HOST` / empty third-party fields. |
| 0.9 | Verify no secrets in git history | SEC-001 | `[x]` | `git log --all --full-history -- backend/.env` → empty. |

## Phase 1 — Make the pipeline truthful (all four backend gates green)

### 1.1 Ruff (`ruff check .`) — 35 errors → 0

| # | Item | Finding | Status |
|---|---|---|---|
| 1.1.1 | Delete the dead `quiz_summary_query` (F821 `QuizSummaryResponse`) + unused DTOs | CODE-001 | `[x]` |
| 1.1.2 | Remove the 17 unused imports (`F401`) | CODE-002 | `[x]` |
| 1.1.3 | Fix the 9 `E501` long lines | CODE-002 | `[x]` |
| 1.1.4 | Sort the 8 `I001` import blocks | CODE-002 | `[x]` |
| 1.1.5 | `ruff check .` is clean | — | `[x]` |

### 1.2 Formatter (`ruff format --check .`) — 39 files → 0

| # | Item | Finding | Status |
|---|---|---|---|
| 1.2.1 | `ruff format .` (formatting-only commit, no logic change) | CODE-003 | `[x]` |

### 1.3 Mypy (`mypy app`) — 100 errors → 0

| # | Item | Finding | Status |
|---|---|---|---|
| 1.3.1 | 10 × `no-untyped-def` — add return annotations | CODE-004 | `[x]` |
| 1.3.2 | 7 × `operator` — explicit `Optional` handling | CODE-004 | `[x]` |
| 1.3.3 | 4 × `return-value` + 2 × `assignment` — repository signatures | CODE-004 | `[x]` |
| 1.3.4 | 54 × `arg-type` — narrow repository/query signatures | CODE-004 | `[x]` |
| 1.3.5 | 21 × `call-overload` + 2 remaining — SQLAlchemy/SQL typing | CODE-004 | `[x]` |
| 1.3.6 | `mypy app` is clean | — | `[x]` |

### 1.4 Tests (`pytest`) — 8 failures → 0

| # | Item | Finding | Status |
|---|---|---|---|
| 1.4.1 | `test_settings_defaults` — assert `DEBUG is False` (hardened default) | QA-002 (test #1) | `[x]` |
| 1.4.2 | Blog-post subject — assert the Arabic subject (platform is Arabic-only) | QA-002 (test #2) | `[x]` |
| 1.4.3 | Week-close boundary — assert the exclusive `00:00` bound + the property it protects | QA-002 (test #3) | `[x]` |
| 1.4.4 | Monthly attendance rate — assert the BR-4 per-meeting denominator | QA-002 (test #4) | `[x]` |
| 1.4.5 | Publication outbox — drain the registration event before publishing | QA-002 (test #5) | `[x]` |
| 1.4.6 | Analytics `month` — API accepts `YYYY-MM` **and** legacy `year`+`month` | ARCH-003 | `[x]` |
| 1.4.7 | Analytics `month` — tests use the canonical shape | QA-002 (tests #6/#7) | `[x]` |
| 1.4.8 | Avatar upload — force the "Cloudinary not configured" path explicitly | SEC-002 (test #8) | `[x]` |
| 1.4.9 | `pytest` is green | — | `[x]` |
| 1.4.10 | **Extra**: two production bugs found and fixed by the contract fix (`cast(float)` TypeError + `round(double precision, int)` undefined function in the monthly analytics queries) | ARCH-003 | `[x]` |
| 1.4.11 | **Extra**: flaky double-publication race in the scheduler fixed (claim lease + row lock) + regression test | QA-008 | `[x]` |

## Phase 2 — Security hardening

| # | Item | Finding | Status | Notes |
|---|---|---|---|---|
| 2.1 | Rate-limit the auth endpoints (login / forgot / resend / register) | SEC-007 | `[x]` | Failures only for the login, every attempt for the e-mail endpoints, 429 + `Retry-After`, never a lockout. |
| 2.2 | Refresh tokens → HMAC-SHA-256 + `v2:` prefix, dual read, column widen | SEC-005 | `[x]` | Keyed with `JWT_REFRESH_SECRET`; migration `b2e5c7a91d34` widens the two columns. |
| 2.3 | Attendance-PIN pepper: fail fast in production, loud warning | SEC-006 | `[x]` | `Settings` refuses to start with `APP_ENV=production` and no pepper. |
| 2.4 | Dependency patches: axios ≥ 1.20, zod 4, PyJWT, drop `passlib` | SEC-008 / DEP-005 | `[x]` | axios 1.20, zod 4.6.7, vitest 4.1.12, PyJWT 2.15; `npm audit` and `pip-audit` are clean. |
| 2.5 | Security headers + CSP (report-only → enforce) | SEC-009 | `[x]` | Additive middleware; `CSP_REPORT_ONLY` stages the rollout. |
| 2.6 | OpenAPI accuracy for the public anonymous-message route | SEC-010 | `[x]` | The optional token is read from the header, so the route declares no security; the cron secret is a scheme. |
| 2.7 | Uniform auth responses (anti-enumeration) | SEC-013 | `[x]` | 202 + one body everywhere; the mails are sent in the background, so the timing is uniform too. |
| 2.8 | `frontend/.env.example` → same-origin `/api/v1` | SEC-012 | `[x]` | Local dev can no longer write to production. |
| 2.9 | Request-id middleware + `/metrics` counters | SEC-014 / OPS-004 | `[x]` | `X-Request-ID` on every response, the id in every log line, counters behind the internal guard. |
| 2.10 | Deprecated `starlette.HTTP_422_UNPROCESSABLE_ENTITY` → `HTTP_422_UNPROCESSABLE_CONTENT` | DEP-003 | `[x]` | Same 422, no warning. |
| 2.11 | Deprecated httpx per-request `cookies=` → client jar | DEP-004 | `[x]` | Test-only change. |

## Phase 3 — Contract, performance and client-side session security

| # | Item | Finding | Status |
|---|---|---|---|
| 3.1 | Analytics: deprecate `year`, canonical `month=YYYY-MM` | ARCH-003 | `[~]` | Both shapes accepted, `year` marked deprecated; the legacy branch is removed one release later. The frontend only sends the canonical shape. |
| 3.2 | Frontend client + wiring for `/quiz-analytics/*` | ARCH-003 | `[x]` | New `src/modules/analytics` module (types, client, hooks, keys); the monthly page and the quiz analytics page are real pages now, not placeholders. |
| 3.3 | Remove the N+1 in `GET /quizzes` + query-count guard | PERF-001 | `[x]` | 2N+1 → 3 statements for the whole page; the guard asserts that the statement count does **not** grow with the page size. |
| 3.4 | Memory-first access token behind `VITE_AUTH_PERSISTENCE` | SEC-004 | `[x]` | The token lives in the memory of the page; the session is restored from the HttpOnly refresh cookie before the router renders. Rollback: `VITE_AUTH_PERSISTENCE=local`. |
| 3.5 | Explicit connection-pool sizing | PERF-003 | `[x]` | `DB_POOL_SIZE` / `DB_MAX_OVERFLOW` / `DB_POOL_TIMEOUT_SECONDS` / `DB_POOL_RECYCLE_SECONDS`, same effective values as before; `NullPool` in the tests. |
| 3.6 | `Cache-Control` on public read endpoints | PERF-004 | `[x]` | The feed is authenticated, so it is `private, max-age=30` (browser only); the endpoints with personal data are `no-store`. Off with one setting. |

## Phase 4 — Architecture & maintainability

| # | Item | Finding | Status | Notes |
|---|---|---|---|---|
| 4.1 | `app/shared/contracts/` + re-exports (no call-site changes) | ARCH-001/002 | `[x]` | `AttendanceStatus`, `AttemptStatus`, `QuizStatus`, `RoleName`, `UserStatus` live in `app/shared/contracts/`; every old path re-exports the same object (identity kept, no migration). |
| 4.2 | Break `attendance ↔ notifications` | ARCH-001 | `[x]` | The notifications module speaks the attendance status from the shared kernel. The mail client moved to `app/shared/infrastructure/email` (with re-export shims), so the auth and users modules do not depend on the notifications module any more. |
| 4.3 | Break `bible ↔ quiz` (read-model port) | ARCH-001 | `[x]` | `app/shared/contracts/quiz_read.py` + `QuizReadRepository`: the bible module asks the quiz module for the conditions and reads through the port. **Fixed a real bug**: the attempt map was keyed by verse id while the badge asked for the quiz id, so the feed never showed "in progress"/"completed". |
| 4.4 | Domain ports speak domain objects (module by module) | ARCH-005 | `[ ]` | The last import cycle (`auth ↔ users`, through the layers: the route guard returns the ORM model) is the remainder. The ports of the quiz and the read model are done. |
| 4.5 | One `UnitOfWork` lifecycle | ARCH-004 | `[x]` | `UnitOfWork.from_session()` is the one way to wrap a foreign session; the direct construction still works but warns (removed next release). New guard: no route may ask for the session and the unit of work at the same time. |
| 4.6 | Frontend direction handling (`useDirection`) + drop dead `"en"` arms | ARCH-007 | `[x]` | 138 redundant `dir="rtl"`/`lang="ar"` attributes removed (the document root carries both), the dead `lang: "ar" \| "en"` prop deleted from 17 auth components, `src/i18n/direction.ts` added, guard test included. |
| 4.7 | Replace `assert` guards in request paths with explicit errors | CODE-006 | `[x]` | Five asserts → `NotFoundError` / `RuntimeError`. The five `isinstance` narrowing asserts in the repositories stay (they narrow a type, they do not guard a request). |
| 4.8 | Implement or remove the `TODO(phase-blog)` branch | CODE-007 | `[x]` | The blog module has only its data layer (no publish command exists), so the consumer ships dormant on purpose — it is finished and tested. The marker is replaced by the truth. |
| 4.9 | `pyproject.toml` as the single dependency source + generated lock | DEP-002 | `[x]` | `scripts/sync_requirements.py` writes `requirements.txt` from `pyproject.toml`; a test fails when the two drift. The file stays in the repository: the serverless deployment reads it. |
| 4.10 | Repo hygiene: LFS/external for design PNGs, drop the stray `.lovable-backup` file | OPS-006 / DOC-002 | `[x]` | The 44 design images are WebP now: **52 MB → 4.5 MB** (`.gitattributes` marks them binary, the folder has a README). The history still holds the PNG — rewriting it is a decision of the team, not of a remediation. |

## Phase 5 — CI/CD, frontend quality and test depth

| # | Item | Finding | Status | Notes |
|---|---|---|---|---|
| 5.1 | `npm ci` + lint + `npm audit` + real test gate in frontend CI | CI-002 | `[x]` | `npm ci` (the lockfile decides), format check, `lint --max-warnings 0`, `tsc -b`, `npm audit --audit-level=high`, the tests with coverage, the build. `continue-on-error` is gone: the pipeline can no longer be red and green. |
| 5.2 | `pip-audit` + `gitleaks` + `alembic check` + coverage gates in backend CI | CI-003/004/005/007 | `[x]` | `pip-audit --skip-editable`, gitleaks 8.28.0 (pinned by digest) with an allowlist for the fake test secret, `alembic upgrade head` + `alembic check`, the coverage floor at 77 %. |
| 5.3 | Frontend formatting + the `exhaustive-deps` warnings + `--max-warnings 0` | CODE-005 | `[x]` | Prettier over the whole frontend; the thresholds only ever go up. |
| 5.4 | Frontend coverage 17.97 % → ≥ 70 % (quiz/attendance hooks first) | QA-001 | `[x]` | **Reached: 72.10 % statements / 61.36 % branches / 65.54 % functions / 74.10 % lines** (328 unit tests in 56 files + 5 E2E). The first half covered the logic (the clients, the hooks, the shared library), the second half the **markup** (one render test per screen), the third the **shell**, the forms of the administration and the board of the attendance, and the last the **contract**: every answer of the API is now checked with a schema at the edge, and every type of the frontend is the inference of that schema. The floor followed the measurement at every step and only ever went up: 27 → 61 → 64 → 65 → 66 → 68 → 69 → 70 → 71 → 72. The render tests found **thirteen real defects** (bugs 13–25 of the feedback document) and the contract work found **nine more** (bugs 26–34). |
| 5.5 | E2E golden paths (Playwright) | QA-001 | `[x]` | Three journeys, five tests, **all green**: signing in (3), taking a quiz (1), the check-in of a member with the PIN (1). The run is hermetic: the database `marmarkos_e2e` is **rebuilt from the migrations** before every run (only a database whose name says "e2e" is ever dropped) and the seed refuses any other database. The step runs in the pipeline (`.github/workflows/e2e-ci.yml`). It found **five real bugs** in the first run. |
| 5.6 | OpenAPI contract test (`schemathesis`) | QA-005 | `[x]` | The schema now describes the real answers (401/403/400/429 added, `Allow` header on 405, the rate-limited routes marked). **3 466 cases, 0 failures**; the step runs in the backend pipeline. |
| 5.7 | Multi-stage production frontend image (nginx) | OPS-001 | `[x]` | node build → nginx 1.27 runtime, SPA fallback, the API upstream resolved per request, a healthcheck, the security headers in a snippet. |
| 5.8 | Non-root containers, healthchecks, advisory-locked migrations | OPS-002/003/005 | `[x]` | uid 10001 for the backend, healthchecks on both images, the migrations behind a PostgreSQL advisory lock (two replicas → one migration). |
| 5.9 | Dependency-update policy (Renovate, patches auto-merge) | DEP-001 | `[x]` | Patches auto-merge after three days, minors and majors need a human, a security advisory is always its own PR. |
| 5.10 | `docs/business-rules.md` mapping every `BR-xx` / `D-xx` identifier | REUSE-005 | `[x]` | The catalogue lists every rule of every module; four guard tests keep it in step with the code (the rule exists, the identifier is unique, the file is mentioned in the catalogue, the catalogue has no dead link). |
| 5.11 | The answers of the API are checked at the edge, and the contract is guarded on both sides | QA-001 / ARCH-005 | `[x]` | Every client accepts a **schema** for its answer: an answer that does not have the expected shape becomes an `ApiError` and the page shows its error state instead of crashing on `undefined.toFixed()`. The schemas mirror the DTOs of the backend, and **three guard tests** keep the two sides in step: the URLs of the frontend must be routes of the backend (69 calls), the schemas of the frontend must not require a field the DTO does not declare (32 endpoints), and every DTO call must only pass the fields the DTO declares. The types of every module are now the inference of the schemas — a field that the server does not send is a **compile error**. It found **nine real defects** (bugs 26–34 of the feedback document), among them the page of the points (three 404 and four wrong field names — the page showed the empty state to every member). |

---

## Progress log

Newest first. Full detail in `docs/AUDIT_REMEDIATION_FEEDBACK.md`.

### 2026-10-29 — The quiz of the member: the clock, the way back to the verse, the toast

| Item | Result |
|---|---|
| The countdown | The timer compared the **clock of the device** with the **clock of the server**: a wrong clock expired the quiz the moment it opened, the panel of the time being up appeared by itself, and the attempt was submitted with **every answer empty**. The countdown is now anchored on the answer of the server when it arrives, and the two clocks are never compared. Reproduced with a browser whose clock was an hour ahead (before: `00:00` and the panel, after: the real budget) |
| The way back to the verse | The button of the result built the address with the id of the **quiz**: the page of the verse expects the id of the verse, so the button led to a 404. The answer of the attempt carries the `verse_id` |
| The buttons that say what they do | The button of the panel of the time being up said "عرض النقاط" ("view the points") while it **submits** the attempt: it says "تسليم الإجابات" now. The button of the result says "العودة إلى الآية" ("back to the verse") |
| The end of the quiz (decision of the product) | When the time is up, the attempt is submitted **by itself** — the server refuses every answer once the budget is exhausted, so an attempt that is not submitted would stay in progress for ever. The member is warned **in the last ten seconds** with a toast |
| The gate of the secrets | The scan of the history found the **fake** secrets of the pipeline and of the end-to-end run: the gate would have been red on every run. The exception now matches the **value** of the secret and not a path (an allowlist of a path hides every secret under it) |

### 2026-10-29 — The contract of the API is checked at the edge (Phase 5.11)

| Item | Result |
|---|---|
| The answers are checked | Every client of every module accepts a **schema** for its answer. An answer that does not have the expected shape becomes an `ApiError` (code `invalid_response`): the page shows its error state instead of reading `undefined`. The schemas live in `frontend/src/lib/schemas/` and mirror the DTOs of the backend. The unknown fields are **kept** (`looseObject`): the check never removes a field the page reads. |
| The types | Every type of every module is now the **inference of the schema** of the answer (`z.infer`). A field that the server does not send is a compile error, not a mystery at runtime. |
| Three guards | `test_frontend_routes_match.py` (69 calls of the frontend must be routes of the backend), `test_frontend_schemas_match_dto.py` (32 schemas must not require a field the DTO does not declare), `test_dto_fields_are_declared.py` (a DTO call must only pass the fields the DTO declares — pydantic drops the others silently). |
| The defects | **Nine** real defects (bugs 26–34 of the feedback document): the page of the points was dead (three 404, four wrong field names), the archive of a quiz called a route that does not exist, the review of the attempt was never shown (the field is `review`, not `questions`), the bars of the points showed the score three times, the picker of the quiz builder showed "undefined · undefined:undefined", the notification of a published verse crashed the list of the notifications, the row of a notification crashed on a type of the future, the card of the feed showed a date of 1970, and the radio group of a question switched from uncontrolled to controlled. |
| The coverage | **72.10 % statements / 61.36 % branches / 65.54 % functions / 74.10 % lines** — 328 unit tests in 56 files, 5 end-to-end tests. The floor only ever went up: 70 → 71 → 72. |
| The contract that became visible | Two endpoints had no model at all: the overview of the quizzes and the list of the members of a month. Their answers are now declared (`QuizAnalyticsOverview`, `Page[MonthlyUserItem]`). |

### 2026-10-27 — The end-to-end tests: five real bugs in one afternoon

The item 5.5 was the last chance to prove the golden paths of the platform. The
three journeys were written, run against a real browser — and they failed
**five times in a row**, each time on a real defect that no unit test had seen.

| # | What the browser found | The fix | Commit |
|---|---|---|---|
| 8 | A member with a session could not be deleted: the ORM nullified the foreign key of the refresh tokens, the column is NOT NULL | `passive_deletes=True` on every cascading relationship of the member | `7854887` + `49f6928` |
| 9 | The API was always the same origin: the built bundle asked `http://localhost:8000/api/v1` — the member's own machine — and the HttpOnly cookie never came back | The base URL is relative by default (`/api/v1`); a test reads the built bundle | `3e6d72a` |
| 10 | A reload logged the member out: two parallel restores used the same rotated refresh token, the second answer was a 401 | The restore is single-flight (one shared promise) | `060498a` |
| 11 | A member could not answer a quiz at all: the page asked the manager endpoint, which is reserved for the servants (403) | A member path `GET /quizzes/{id}/take` — without the correctness of the options | `a552102` |
| 12 | The page of the attempt waited for ever: the remount lost the id of the attempt, the second start answered 409, and the 409 was swallowed | The attempt is remembered outside React; the 409 is a resume signal (D-4) | `88948ad` |

The answers of the member are now kept in a draft (`localStorage`) and the page
**resumes on the last question he solved** after a refresh. The server stays the
source of truth: the draft holds no credential and the result belongs to the
server.

The lesson of the phase: the unit tests measured the pieces, the browser
measured the product. Every one of the five defects was invisible to a green
pipeline of 462 tests.

### 2026-10-27 — Phase 4 + Phase 5 (architecture, CI, operations) complete except 4.4 / 5.4 / 5.10

| Item | Result |
|---|---|
| Shared kernel | `app/shared/contracts/` (the vocabulary), `app/shared/infrastructure/email/` (the mail client), `app/shared/security/` (the password rules, the token codec). Every old import path re-exports the same objects — no call site outside the moved files changed. |
| Import cycles | **Three of five cycles broken** (attendance ↔ notifications, bible ↔ quiz, auth ↔ notifications). One remains (auth ↔ users, through the layers) and is on the list of item 4.4. A new test scans the module graph on every run: a **new** cycle fails the build. |
| Fifth real bug | The attempt map of the member feed was keyed by verse id while the badge asked for the quiz id — the quiz badge never showed "in progress" or "completed". Fixed with the read-model port; four new tests. |
| Unit of Work | One lifecycle: `from_session()` for a foreign session, `create()` for an owned one; the direct construction warns for one release. A route may no longer ask for two sessions. |
| Frontend direction | 138 redundant `dir="rtl"` / `lang="ar"` attributes removed (the document root carries both), the dead `lang: "ar" \| "en"` prop deleted, `useDirection()` added, guard test included. |
| Asserts | The five asserts in the request paths are explicit errors now (an assert vanishes under `python -O`). |
| Dependencies | One list: `pyproject.toml`. `requirements.txt` is generated, and a test fails when it drifts. |
| Design images | 52 MB → **4.5 MB** (WebP, quality 86, same 44 screens). |
| OpenAPI contract | The schema describes the real answers; **3 466 schemathesis cases, 0 failures**; the step is in the pipeline. |
| CI | `npm ci`, real lint/test gates, `npm audit`, `pip-audit`, gitleaks, `alembic check`, coverage floors, Renovate. |
| Operations | nginx production image, non-root containers, healthchecks, advisory-locked migrations. |

New gates: **449 backend tests** (was 431), **75 frontend tests** (was 71), `mypy` 0 (412 files), `ruff` 0, `tsc` 0, `eslint --max-warnings 0` 0, `npm audit` 0, `pip-audit` 0, `alembic check` clean.

### 2026-10-26 — Phase 3 complete (contract, performance, client session)

| Item | Result |
|---|---|
| Analytics contract | The frontend sends `month=YYYY-MM` only; the deprecated `?year=&month=` pair stays accepted on the server for one release |
| Analytics client | New `src/modules/analytics` (types mirroring the backend DTOs, API client, react-query hooks, key factory) and two real pages instead of "coming soon" placeholders |
| N+1 (`GET /quizzes`) | 2N+1 → 3 statements per page (list, verse references, grouped question counts). The guard tests that the statement count does not grow with the page size |
| Access token | Memory-first (`VITE_AUTH_PERSISTENCE`, default `memory`): the token is out of web storage; the session is restored from the HttpOnly refresh cookie before the router renders |
| Connection pool | Explicit `DB_POOL_SIZE` / `DB_MAX_OVERFLOW` / timeouts / recycle, `pool_pre_ping` kept; `NullPool` in the tests |
| Cache headers | `private, max-age=30` on the member feed (it is authenticated and carries the viewer's flags), `no-store` on the endpoints with personal or administrative data |

New gates: **431 backend tests** (was 421), **71 frontend tests** (was 52).

### 2026-10-26 — Phase 2 complete (security hardening)

| Item | Result |
|---|---|
| Auth rate limits | Login counts **failures** only (per IP and per account), the e-mail endpoints count every attempt, 429 + `Retry-After`, never a lockout |
| Token hashes | HMAC-SHA-256 keyed with `JWT_REFRESH_SECRET`, `v2:` marker, dual read with the legacy SHA-256, columns widened to `VARCHAR(128)` |
| PIN pepper | A production deployment without `ATTENDANCE_PIN_PEPPER` no longer starts |
| Dependencies | `npm audit`: 0 findings · `pip-audit`: 0 findings (python-jose, ecdsa, certifi and the whole axios/zod/vitest chain are gone) |
| Security headers | `nosniff`, `DENY`, referrer, permissions, COOP/CORP, a strict CSP (`default-src 'none'`), HSTS over TLS only |
| OpenAPI | The public route declares no security, the cron secret is a scheme, and `/openapi.json` is hidden in production (it used to be served) |
| Anti-enumeration | Register / reset / resend answer 202 with one body; the mails are sent in the background, so the timing is uniform too |
| Observability | `X-Request-ID` on every response, the id in every log line, `/api/v1/internal/metrics` behind the cron/admin guard |

New gates: **421 backend tests** (was 386), **52 frontend tests** (was 48), `mypy` 0, `ruff` 0, `npm audit` 0, `pip-audit` 0.

### 2026-10-26 — Phase 0 + Phase 1 complete (backend), frontend formatting done

| Gate | Before | After |
|---|---|---|
| `ruff check .` | 35 errors | **0** ✅ |
| `ruff format --check .` | 39 files | **0** ✅ |
| `mypy app` | 100 errors / 10 files | **0** ✅ |
| `pytest` | 373 passed / 8 failed | **386 passed / 0 failed** ✅ |
| `npm run lint` | 820 problems | **0** ✅ (even with `--max-warnings 0`) |
| `npm run test:run` | 48 passed | **48 passed** ✅ |
| `npm run build` | pass | **pass** ✅ |

Bugs found and fixed while making the gates green: the monthly-analytics
`cast(float)` TypeError, the PostgreSQL `round(double precision, int)` failure,
the double-publication race in the scheduler, the `ExportTooLargeError` message
that returned the row limit instead of a sentence, and the `points_awarded`
double-labelled column.

### 2026-10-28 — The last of Phase 5.4 and a hermetic end-to-end run

| Item | Result |
|---|---|
| Frontend coverage | **65.11 % statements / 54.93 % branches / 59.77 % functions / 67.05 % lines** — 277 unit tests in 44 files. The first half of the phase covered the logic (the clients, the hooks, the library), the second half covered the **markup**: one render test per screen. The floor followed the measurement at every step and only ever went up: 27 → 61 → 64 → 65. |
| The render tests | They found **six real defects** (the English page of "not found", the entrance that needed `IntersectionObserver`, the timer of the attempt that showed `00:00` and locked the answers, the skeleton that flashed twice, the result page that read `window.location.search`, the panel of the readiness that read `validation.rules` without a guard). They are bugs 13–18 of the feedback document. |
| The end-to-end run | The database of the run is now **rebuilt from the migrations** before every run (only a database whose name says "e2e" is ever dropped). The cleanup of the previous run could not delete a servant who had recorded an attendance — the schema protects that record — so the run died before the first test. The five tests are green with the stack started by Playwright itself. |
| Still open | Phase 4.4 (the last import cycle), the last 5 % of the frontend coverage (the scanner of the QR code, the schedule of the verses, the shell), Phase 3.1 (the end of the deprecation window) and the rotation of the secrets (a human with the consoles). |

### 2026-10-29 — The session that does not die, and the plan of `TODO.md`

| Item | Result |
|---|---|
| The auto-logout | The access token now **refreshes itself** before it expires (80 % of its life, with one request in flight at a time because the refresh token is rotated). A failure that is **not** a refusal (the network, the timeout, a 5xx, a rate limit) **keeps the session alive**; only a 401/403 ends it. The restore of the session retries twice (15 s). |
| The life of the session | The refresh token is a **cookie of the session** by default (it dies with the window) and it becomes **persistent** only when the member ticks "remember me" (`remember_me` → the column `persistent` → the `Max-Age` of the cookie; the refresh keeps the nature of the token). |
| The plan of `TODO.md` | `docs/PRODUCT_PLAN_TODO.md` — the seven points of `TODO.md` in **19 phases** (plus the phase 0 of the foundations), with the requirements, the tasks, the sub-tasks, the files, the acceptance of each phase, the order, the **nine decisions** that need the word of the owner, and the definition of "done" that is the same for every phase. It is built on the state of the codebase: what exists, what is missing, and the facts that were checked while it was written (the blog module is a scaffold without a router, the notification type `BLOG_POST` already exists, the scheduler tick already publishes the scheduled verses, the carousel of the platform already exists, the gallery has no content at all). |
| The gates | Backend **593 tests** (the coverage 77.58 %), frontend **343 tests** (the coverage 72.98 %), the end-to-end **6 tests**, `ruff`/`mypy`/`eslint`/`tsc`/`prettier`/`npm audit`/`alembic check`/`gitleaks` green. |

### 2026-10-29 — The wave of the subagents: the phases of the plan, one after another

| Item | Result |
|---|---|
| The fleet | **Eleven subagents**, each in its own worktree, its own branch and its own database; the reviewer (the orchestrator) reads the diff, runs the gates and lands the work **one concern per commit**. The briefs carry the house rules (one concern per commit, the Arabic only, the design system, the schemas at the edge, the business rules with their identifiers, the report at the end). |
| The phases that landed | The gallery goes away (3.1) · the page "من نحن" (1.1) · the links of the landing page (4.1) · the slider of the landing page and its administration (4.2, 4.3, 4.4) · the points per quiz, the backend and the table (2.1, 2.2) · the report of the analytics (5.1) · the analysis of a quiz (5.2) · the way back of the member pages and of the administration (6.1, 6.2) · the backend of the blog (7.1, 7.2) |
| The defects the review found | **Six** (the feedback §4.4): the parents of the attendance swapped (a member would land on a 403), the scheduled post of the blog that never went live, the deployment that refused to start without the pepper of the PIN, the production database three migrations behind, the symlink of the environment committed by an agent, and the three annotations that the newer mypy refuses |
| The deployment | The API answers **200** again. Two things were missing in the platform and not in the code: the variable `ATTENDANCE_PIN_PEPPER` and the migrations. Both are now in place, and the code makes the adoption of the pepper safe for the members |
| The gates | Backend **647 tests** (the coverage 77.88 %), frontend **407 tests** (the coverage 73.44 %), `ruff`/`mypy`/`eslint`/`tsc`/`prettier`/`npm audit`/`pip-audit`/`alembic check`/`gitleaks` green |
| The rule that changed | The agent commits with `git add -A`: the ignore rules must cover the **symlinks** as well, not only the directories |

### 2026-10-29 — The second wave: the editor, the screens of the blog, the way back of the administration

| Item | Result |
|---|---|
| The editor | **TipTap** is pinned and the **shared** editor of the platform (`modules/blog/components/RichTextEditor.tsx`) is landed: the posts and the comments use the same one (the decision D-5). The `npm audit` is green. |
| The screens of the blog | The **public list** (the cards, the tag, the search, the pagination, the empty state, the skeleton, the error state) and the **page of a post** (the body is the HTML the server sanitises) are landed. A visitor reads without signing in. |
| The way back | The pages of the **administration** carry the way back too: the dashboard, the members, the notifications, the messages, the verses, the quizzes, the builder, the form of a question, the analytics. The screens of a section go back to the **list of the section** (the map of the parents decides it, the components do not guess). |
| The exports | The two exports of the analytics now answer **what the screen shows** (the old ones called an unpaged endpoint) and the file carries the month and the title. The helper of the CSV is shared (the BOM, the escaping). |
| The notification of a published post | The event of the publication has a consumer: every member gets a notification, the members who asked for it get the mail, the author gets neither, and a repeated event creates nothing twice. |
| The defects of the review | Two more: the switch of the theme spoke **English** (#48), and the exports disagreed with the screen (#49) |
| The lessons of the fleet | The provider of the models refuses more than **two agents at a time** (a 429), and the worktrees cannot live in `/tmp` (the system cleaned it and the work of four agents was lost — the commits survived) |
| The gates | Backend **676 tests** (the coverage 78.00 %), frontend **446 tests** (the coverage 73.77 %), the end-to-end **6 tests**, `ruff`/`mypy`/`eslint`/`tsc`/`prettier`/`npm audit`/`pip-audit` green |

### 2026-11-23 — The third wave: the blog reaches the members, the dead code goes, the colours obey the design system

| Item | Result |
|---|---|
| The plan of `TODO.md` | **The eighteen phases are done.** The last ones: the likes (the button and the number of the server), the frontend of the comments (the tree, the reply, the edit, the removal), the month that the member chooses (the choice lives in the URL: `?month=YYYY-MM`) |
| The blog | The **administration** (the list of every post with its state, the form with the TipTap editor, the cover of 1 MB, the tags, the schedule, the archive) and the **comments** (the tree, the replies, the 500 words, the sanitizer of bleach, the notification of the owner of the post) are landed |
| The dead code | The placeholder page, the two entries of the admin menu that led nowhere, the string of the placeholder: gone |
| The design system | The **141 raw colours of Tailwind** of 26 files are now the tokens of `index.css`. The count of the raw palette is **zero** (outside the shadcn set, which carries its own colours) |
| The defects of the review | Five more (#50…#54): the notification of a comment without an accent, a link inside a link in the menu, the refetch that made the number of the likes jump backwards, a test that imported a type from the wrong module, the raw colours |
| The gates | Backend **714 tests** (the coverage 77.79 %, the floor 77.7), frontend **469 tests** (the coverage 74.63 %, the floors 74/64/67/76), `ruff`/`mypy`/`eslint`/`tsc`/`prettier`/`npm audit`/`pip-audit` green |
| What is still open | The **frontend of the production** answers `DEPLOYMENT_NOT_FOUND` (the alias of Vercel has no deployment), the **rotation of the secrets** (a human), the **journeys of the end-to-end run** (the agent of the wave is writing them) |

---

## The fourth wave (2026-11-25) — the blog of the owner

The owner gave eight changes to the blog in one instruction and
answered the seven questions of the clarification in the same day. The
wave ran with two agents at a time and four branches; the integrator
finished the editor and landed the whole thing.

| The concern | What it is | Where it lives |
|---|---|---|
| The blog leaves the administration panel | The admin and the servant write, publish, schedule, edit and archive from `/blog`; the panel has no blog any more (BR-88) | `backend/app/modules/blog/presentation/router.py`, `frontend/src/router.tsx` |
| The member never widens his view | A member (or an anonymous reader) receives the published posts only, whatever the lifecycle filter says (BR-89) | `backend/app/modules/blog/application/queries/post_queries.py` |
| The tiny link of our own | Every post carries a stable code of eight characters; `/p/<code>` opens the post; the share button copies it (BR-90) | `backend/app/modules/blog/…`, `frontend/src/modules/blog/components/ShareButton.tsx` |
| The counts on the cards | Every card shows the number of the likes and the number of the comments before the post is opened | `BlogCard.tsx`, `BlogListRow.tsx` |
| The three points of the author | A published post pays its author three points, once; a scheduled post pays when it is published; archiving never takes them back (BR-85) | `backend/app/modules/points/application/services/blog_post_points_service.py` |
| The web notifications only | The publication sends no mail any more; a like on a post or on a comment notifies its author once, and nobody notifies themself (BR-74, BR-91) | `backend/app/modules/notifications/…` |
| The like of a comment | Every comment and every reply carries a like button with its count (BR-92) | `frontend/src/modules/blog/components/CommentLikeButton.tsx` |
| The deletion takes the replies | Deleting a comment removes it and its whole subtree from the database (BR-80) | `backend/app/modules/comments/application/commands/comment_commands.py` |
| The autosave of the editor | The draft is saved on the server ten seconds after the writer stops typing; it never publishes (BR-93) | `frontend/src/modules/blog/pages/blog/BlogPostFormPage.tsx` |
| The pictures of the body | A post carries two kinds of images: the cover (1 MB) and the pictures of the body (2 MB) (BR-94) | `frontend/src/modules/blog/components/RichTextEditor.tsx` |
| The defects of the review | Four more (#59…#62): two writing surfaces, the rule identifiers that collided, the import cycle, the two namings of the lookup | The gates of the house caught them |
| The gates | Backend **742 tests**, frontend **496 tests**, the end-to-end run **11 journeys**, `ruff`/`mypy`/`eslint`/`tsc`/`prettier`/`npm audit`/`pip-audit` green | — |

---

## The fifth wave (2026-11-25) — the session that dies at every reload, and the images that never arrive

The owner reported two defects from the production: **every refresh of the
page signed the member out** (with `{"detail":{"code":"unauthorized","message":"Not authenticated"}}`),
and **the cover of a blog post was refused with a 422**.

| The concern | What it is | Where it lives |
|---|---|---|
| The session survives the reload | The frontend of the platform is served from one site and the API from another, so the browser calls the API **cross-site**: a `SameSite=lax` cookie is never sent back and the silent refresh answers "Not authenticated". The cookie now follows the shape of the call (`lax` same-site, `none` + `Secure` cross-site), and the shape can be forced with `COOKIE_SAMESITE` / `COOKIE_SECURE` (BR-96) | `backend/app/modules/auth/presentation/cookies.py` |
| The images of the platform | Every image (the avatars, the verse covers, the slides, the cover and the pictures of a blog post) accepts **5 MB** and **any format**: the limit was 1 MB for the cover and 2 MB for the body, and the format was screened against JPEG/PNG/WebP alone (BR-95) | `backend/app/shared/infrastructure/services/image_upload.py` |
| The errors say what happened | The member sees a real Arabic sentence for every failure — the code of the API, the status, and the known reason of the server — and knows whether the fault is his or ours | `frontend/src/lib/errorMessages.ts`, `frontend/src/hooks/useApiError.ts` |
| The upload says what happened | The image that is too big is refused **before** it leaves the browser, with a clear Arabic sentence, and the real reason of the server replaces the generic "failed" | `frontend/src/modules/blog/pages/blog/BlogPostFormPage.tsx` and the other upload surfaces |
| The journey of the reload | The end-to-end suite now proves that a member who signs in is still signed in after a reload of the page — the journey that was missing when the defect was reported | `frontend/e2e/auth.spec.ts` |

## The sixth wave (2026-11-26) — the Google sign-in and the comment that vanished

The owner reported two defects from the production: **the sign-in with
Google does not work**, and **a comment that was posted does not
appear** — and the database holds nothing. The owner also asked to run
the migrations: the production database is already at the head
(`a7b8c9d0e1f2`), `alembic check` finds no drift, and **there was
nothing to migrate and no schema to fix**.

| The concern | What it is | Where it lives |
|---|---|---|
| The Google sign-in finishes | Google sends the browser to the callback of the **API domain**, but the state cookie lives on the **frontend origin** (the browser stored it there), and a cookie of one domain is never sent to another one: the callback always answered `invalid_state` and the sign-in never finished. The callback now hands the browser back to the origin that started the sign-in — once, so a missing cookie cannot loop — and the redirect URI of the Google Console stays the same (BR-97) | `backend/app/modules/auth/presentation/router.py` |
| The Google sign-in says what happened | An expired attempt, a cancelled attempt, a closed account and a missing configuration have four different Arabic sentences instead of one generic failure | `frontend/src/pages/auth/google-callback/GoogleCallbackPage.tsx` |
| A comment on a draft tells the truth | Only a published and due post accepts comments (the tree of a draft is not public). The author of the post and the administration are told the truth ("The post is not published yet", 409); every other member keeps the answer of a post that does not exist, so a draft cannot be discovered (BR-98) | `backend/app/modules/comments/application/commands/comment_commands.py` |
| A comment on a draft explains itself | The comment box is shown only for a published post (the others are told when the comments arrive), and the reason of a refused comment is shown in a toast instead of vanishing | `frontend/src/modules/blog/components/CommentSection.tsx` |
| The image service is never silenced | The reason Cloudinary gives is written in the log of the deployment and translated into an answer that tells the member whose fault it is: a reason about the file stays a 422, a reason about the service (the credentials, the quota) is a 503 - the fault is ours. The copy-paste mistake of the credentials (the API secret that repeats the API key) is caught before the call (BR-99) | `backend/app/shared/infrastructure/services/image_upload.py` |

## The seventh wave (2026-11-26) — the blog of the owner: the hard delete, the amber archive and the way home

The owner asked for five changes in one message: a **hard delete**
button for the posts, the **archive** as a **yellow** button, a button
to **return to the landing page** from the blog, another one in the
**administration panel**, and a **clickable logo** that leads to the
landing page.

| The concern | What it is | Where it lives |
|---|---|---|
| The hard delete of a post | The archive keeps the post (the row stays, the member does not see it); the **hard delete** removes it for good. The new route `DELETE /blog/posts/{post_id}/permanent` removes the post **and everything that belongs to it** — its comments, their likes, the likes of the post, its categories and the notifications about it (the schema cascades; the relationships now defer to the database instead of loading every row). The audit trail keeps the record of the deletion; the pictures stay in the storage of the provider (the platform keeps their addresses and not their identity there) (BR-100) | `backend/app/modules/blog/application/commands/post_commands.py`, `backend/app/modules/blog/presentation/router.py` |
| The archive wears the amber | The archive is a **cautious** action (the post can be published again), the hard delete is a **destructive** one (it cannot). The palette had no yellow, so both wore the red. The design system now carries a **brand amber** (light and dark) and a `warning` variant of the button | `frontend/src/index.css`, `frontend/src/components/ui/button.tsx` |
| The hard delete is a button of its own | The management of a post carries the archive (amber) and the hard delete (red) with its **own confirmation**, which says what goes with the post | `frontend/src/modules/blog/components/BlogPostManagement.tsx`, `frontend/src/modules/blog/pages/blog/BlogListPage.tsx` |
| The way back to the landing page | The blog and the administration had no way home: the header of the administration, the page of the blog and the logo of the footer now lead to `/` | `frontend/src/components/layout/AdminTopbar.tsx`, `frontend/src/modules/blog/pages/blog/BlogListPage.tsx`, `frontend/src/components/layout/Footer.tsx` |
| The logo is the way home | The logo of the footer and the logo of the administration are links to the landing page, like the logo of the header already was | `frontend/src/components/layout/Footer.tsx`, `frontend/src/components/layout/AdminSidebar.tsx` |

## The eighth wave (2026-11-27) — the pictures of a removed post, and the post that belongs to its author

Three notes from the owner after the seventh wave:

> *"post delete: we need to delete images from cloudinary too"*
> *"cloudinary secret solved i changed secret value from vercel env and it's fine now"*
> *"post delete/archieve/editing/...etc is by post owner only, no one can change anything only post owner, posts only allowed to post by servant/admin this is an old rule keep it"*

| The concern | What it is | Where it lives |
|---|---|---|
| The pictures of a removed post go with it | The hard delete removes the **files** of the pictures from Cloudinary, not only the addresses: the identity of a picture is read from its address (the shape Cloudinary builds is known), and only the folders of the blog are touched - a picture of another site and the avatar of a member are never ours to remove. A picture that another post still shows stays, and a refusal of the service is written in the log: the post is gone either way. **The archive keeps its pictures** - it can be published again, so it must keep its face (BR-100) | `backend/app/shared/infrastructure/services/image_upload.py`, `backend/app/modules/blog/application/commands/post_commands.py` |
| The post belongs to the one who wrote it | The old rule let an admin or a servant change the post of another one (the check asked "is the actor an admin or a servant" and answered yes for every one of them, so the author did not matter). Now **only the author** may edit, publish, schedule, archive or remove a post; the administration still reads every post, and the right to write a post stays with the servants and the admins (BR-61, BR-62) | `backend/app/modules/blog/application/commands/post_commands.py` |
| The buttons of a post belong to its author | The interface does not offer what the server refuses: the actions of a post are shown for the posts of the signed-in member alone, and the refusal of the server has its own Arabic sentence | `frontend/src/modules/blog/pages/blog/BlogListPage.tsx` |
