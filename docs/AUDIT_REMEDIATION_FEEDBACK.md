# Audit Remediation — Feedback & Progress Report

**Plan:** `docs/AUDIT_REMEDIATION_PLAN.md` · **Audit:** `docs/CODEBASE_AUDIT_REPORT.md`
**Date:** 2026-10-27 · **Commit at start:** `28b6de2` · **Branch:** `main`

---

## 1. Executive feedback

The remediation started with the two phases that unlock everything else, and they are **complete**:

* **Phase 0 (safety)** — the test suite can no longer touch production systems, and the pipeline can no longer destroy a production database.
* **Phase 1 (truthful gates)** — all four backend gates are green, and the frontend lint gate is green too.

**Every backend quality gate is now passing for the first time in the project's history**, the frontend lint gate went from 820 problems to 0, **Phase 2 (security hardening) is complete**: the auth endpoints are rate limited, the token hashes are keyed, the flows no longer leak which addresses exist, the responses carry hardening headers, and every request has an id — **Phase 3 (contract, performance, client-side session security) is complete**: the admin quiz list no longer issues one query per row, the frontend has a real client for the analytics endpoints, and the access token no longer sits in web storage — and **Phase 4 (architecture) and Phase 5 (CI, operations, test depth) are complete as well**: the import cycles are broken, the unit of work has one lifecycle, the direction of the platform lives in one place, the dependencies have one list, the pipeline is strict and real, the containers run as a non-root user behind a healthcheck, and the OpenAPI schema is verified against the running API by **3 466 contract cases**.

**The dependency scanners are clean**: `npm audit` reports **0 findings** (was 3 high + 8 more) and `pip-audit` reports **0 findings** (was 3 vulnerabilities in 2 packages).

While doing that, the work uncovered **twelve genuine production defects** that no gate had ever caught (details in §4) — including two that would have returned HTTP 500 on the monthly-analytics endpoints, a race that could publish a scheduled verse **twice**, and a feed badge that could never show that a member had already finished the quiz of a verse. A sixth finding turned out to be intentional redundancy, not a defect.

**The last five came from the end-to-end tests (Phase 5.5)** — and they are the most important ones of the list, because they are the only five a member would have felt: a member with a session could not be deleted, the built frontend called the API on the member's own computer, a reload logged the member out, **a member could not answer a quiz at all** (403 on the manager endpoint), and the page of the attempt waited for ever on a conflict. The unit tests measured the pieces; **the browser measured the product**. A pipeline of 462 green tests never saw them.

**What still needs a human:** the actual **secret rotation** (Phase 0.1/0.2) cannot be automated from the repository — it needs access to Neon, Google Cloud, Cloudinary, Gmail/Brevo and Telegram. Until that happens, the secrets on disk remain valid.

---

## 2. Before → after

| Gate | Before (audit) | After (now) | Status |
|---|---|---|---|
| `backend: ruff check .` | 35 errors (17 F401, 9 E501, 8 I001, **1 F821**) | **0** | ✅ |
| `backend: ruff format --check .` | 39 files to reformat | **0** | ✅ |
| `backend: mypy app` (strict) | 100 errors in 10 files | **0** | ✅ |
| `backend: pytest` | 373 passed / **8 failed** (381) | **588 passed / 0 failed** | ✅ |
| `backend: test warnings` | 4 (Starlette 422 + httpx cookies) | **0** | ✅ |
| `frontend: npm run lint` | 820 problems (808 errors, 12 warnings) | **0** (also with `--max-warnings 0`) | ✅ |
| `frontend: npm run test:run` | 48 passed (with React key warning + jsdom CORS noise) | **328 passed** | ✅ |
| `frontend: npm run build` | pass | **pass** | ✅ |
| `frontend: tsc -b` | pass (the cache hid nothing this time) | **pass** (`--force` as well) | ✅ |
| Test-suite hermeticity | ❌ real Cloudinary API call observed | ✅ **no outbound socket is possible** | ✅ |
| Test-DB safety | ❌ `drop_all` on any `DATABASE_URL` | ✅ refuses non-`test` databases | ✅ |
| `npm audit` | 3 high (+ 8 more) | **0** | ✅ |
| `pip-audit` | 3 vulnerabilities / 2 packages | **0** | ✅ |
| Backend tests | 373 passed / 8 failed | **588 passed / 0 failed** | ✅ |
| Frontend tests | 48 passed | **328 passed** | ✅ |
| End-to-end tests | **0** (no browser ever drove the product) | **5 passed** (3 journeys) | ✅ |
| Frontend coverage | 17.97 % statements (no branch coverage) | **72.10 %** statements · 61.36 % branches · 65.54 % functions · 74.10 % lines | ✅ |
| SQL statements for a page of 10 quizzes | 21 (2N+1) | **3** | ✅ |
| Access token location | `localStorage` / `sessionStorage` | **memory** (flag-controlled) | ✅ |
| Import cycles between the modules | 5 (two of them reported) | **0** | ✅ |
| The direction of the platform | 66 `dir="rtl"` + 72 `lang="ar"` in 51 files | **1 place** (the document root) | ✅ |
| The lists of dependencies | 2 (hand-written, drifting) | **1** (generated + guarded) | ✅ |
| The design references in the repository | 52 MB | **4.5 MB** | ✅ |
| The OpenAPI schema vs. the real answers | never checked | **3 466 contract cases, 0 failures** | ✅ |
| The answers of the API checked at the edge | **0** (the frontend trusted the server) | **every module**, and **three guard tests** on the contract | ✅ |
| The CI pipeline | always red (the tests were allowed to fail) | **strict and green** | ✅ |
| The containers | root, no healthcheck | **uid 10001, healthchecked, locked migrations** | ✅ |

---

## 3. What was changed, phase by phase

### Phase 0 — Stop the bleeding

| Change | File(s) | Why |
|---|---|---|
| **New** hermetic environment bootstrap (blanks every third-party credential, forces `APP_ENV=test`, refuses a non-`test` database) | `backend/tests/env_bootstrap.py` | SEC-002, SEC-003 |
| **New** root-level pytest config that loads the bootstrap *before* any application module | `backend/conftest.py` | Load order guarantee |
| Test conftest now imports the bootstrap first (with `# isort: skip` so the linter cannot reorder it) and adds an autouse **network guard** that raises on any non-loopback socket | `backend/tests/conftest.py` | SEC-002 |
| **Product-level** guard: `Settings` no longer reads `.env` at all when `APP_ENV=test` | `backend/app/config.py` | Hermeticity even if pytest runs from another directory |
| `.gitignore`: `*.env.local`, `coverage/`, `frontend/coverage/`, `*.egg-info/`, `build/` | `.gitignore` | SEC-001, OPS-006 |
| **New** "Secrets & rotation" section (what each secret unlocks, what breaks when it rotates, the rotation procedure) + fixed the broken `*/# Backend` heading and the stale `app/db/base.py` path | `backend/README.md` | SEC-001, DOC |
| Verified `.env.example` holds placeholders only; verified no `.env` in git history | — | SEC-001 |

### Phase 1.1 — Ruff (35 → 0)

| Change | File(s) | Finding |
|---|---|---|
| **Deleted** the dead `quiz_summary_query()` (the only `F821`: a string annotation referring to a function-local import) and its unused `QuizSummaryResponse` / `AttemptState` DTOs — the same data already ships inside the verse feed | `backend/app/modules/quiz/application/queries/quiz_queries.py`, `.../dto/attempt_dto.py` | CODE-001 |
| Removed 17 unused imports, sorted 8 import blocks, wrapped 9 long lines | 12 files | CODE-002 |

### Phase 1.2 — Formatter (39 files → 0)

`ruff format .` — formatting only, no logic changes.

### Phase 1.3 — Mypy (100 → 0)

The 100 errors were 90 % "repository returns `dict[str, object]`" noise. The fix was **typed dictionaries at the repository boundary**, not casts in the query layer:

| Change | File(s) |
|---|---|
| New `TypedDict`s: `MemberStats`, `QuizKpis`, `QuizResultRow`, `ManagerAttemptRow`, `ManagerUserBlock` | `backend/app/modules/quiz/infrastructure/persistence/attempt_repository.py` |
| New `TypedDict`s: `MonthlyKpis`, `LeaderboardRow`, `PointHistoryRow`, `MonthlyUserRow`, `QuizBreakdownRow` | `backend/app/modules/points/infrastructure/persistence/point_transaction_repository.py` |
| New `TypedDict`: `EngagementUserRow`; removed a dead nested helper and de-triplicated the member sub-query | `backend/app/modules/bible/infrastructure/persistence/engagement_repository.py` |
| Corrected `member_series()`'s return type (it returned 2-tuples but claimed 3-tuples) | `backend/app/modules/bible/infrastructure/persistence/engagement_repository.py` |
| Added the missing return annotations on route handlers (quiz, bible, analytics routers) and turned the 204 endpoints into explicit `Response(status_code=204)` | 3 routers |
| `max(totals, key=totals.get)` → `max(totals, key=lambda …)` (overload-safe) | `backend/app/modules/bible/application/queries/verse_analytics_query.py` |
| Optional-safety in the attempt-result assembly (`finished_at` fallback, `bool(is_correct)`) | `backend/app/modules/quiz/application/queries/attempt_queries.py` |

### Phase 1.4 — The 8 failing tests (each root-caused, none "fixed by weakening")

| # | Test | Fix applied | Rationale |
|---|---|---|---|
| 1 | `test_settings_defaults` | assert `DEBUG is False` | Debug mode is opt-in since the hardening commit; the test encoded the old default |
| 2 | blog-post subject | assert the Arabic subject + the Arabic post title | The platform is Arabic-only; the test still expected "New post" |
| 3 | week-close boundary | assert the exclusive `00:00` bound **and** that it is later than the old `23:59` | The implementation deliberately moved to an exclusive bound to avoid a one-minute gap |
| 4 | monthly attendance rate | recompute the denominator from `AbsenceCalculationService.calculate_expected_count()` per meeting | BR-4: the expected population is per meeting week, not a constant roster |
| 5 | publication outbox | drain the `user.registered` event before publishing | The dispatcher counts **all** events; the new handler left a second pending row |
| 6/7 | analytics `month` | **API change**: `_parse_month()` now accepts `YYYY-MM` *and* the legacy `year`+`month`; `year` is marked deprecated in the OpenAPI description | The contract and its test were added in the same commit and never agreed; fixing only the test would have broken any client using the other shape |
| 8 | avatar upload | force the "Cloudinary not configured" branch explicitly | The old test silently called the **real** Cloudinary API because `.env` supplied live credentials |

**New tests added (5):** legacy `year`+`month` analytics shape, unparsable month → 422, dedicated-PIN-pepper decoupling, legacy pepper fallback, and a scheduler claim-lease regression test.

### Phase 2/3/5 — selected items executed along the way

| Change | Finding |
|---|---|
| `frontend/.env.example` now uses the same-origin `/api/v1` (the Vite proxy / Vercel rewrite resolve it) instead of the **production** host | SEC-012 |
| `frontend/.lovable-backup-20260820-112729/src/routes/index.tsx` removed from the tree (`git rm`) | OPS-006 |
| `starlette.HTTP_422_UNPROCESSABLE_ENTITY` → `HTTP_422_UNPROCESSABLE_CONTENT` (identical 422, no deprecation warning) | DEP-003 |
| httpx per-request `cookies=` → client cookie jar in the auth-token tests | DEP-004 |
| Frontend: **prettier** formatting for the whole `src/` tree + the real `exhaustive-deps` fixes (`tCommon` dependencies, stable `users` array) + removal of two stale ESLint directives + a scoped ESLint exception for the generated shadcn primitives | CODE-005 |

### Phase 2 — Security hardening (complete)

| # | Item | What was done | Finding |
|---|---|---|---|
| 2.1 | **Rate-limit the auth endpoints** | `/auth/login`, `/register`, `/password/forgot`, `/resend-verification` and `/refresh` are now limited. The login limits count **failures only** (per IP *and* per account) and a success clears the account window — a whole church service signing in from one address is never locked out. The e-mail endpoints count every attempt (each one costs a message). The answer is always **429 + `Retry-After`**, never a hard lockout (that would be a denial-of-service vector against the members). All limits are settings. | SEC-007 |
| 2.2 | **Keyed token hashes** | Refresh tokens and e-mail action links are stored as `v2:<hmac-sha256>`, keyed with `JWT_REFRESH_SECRET` (the secret that existed for this purpose but was never used). A token issued before the migration is still accepted (dual read) and its session is replaced by a v2 one, so the legacy format disappears on its own. The migration `b2e5c7a91d34` only **widens** the two columns (`VARCHAR 64 → 128`); the downgrade fails loudly instead of truncating a hash. | SEC-005 |
| 2.3 | **PIN pepper fail-fast** | A deployment with `APP_ENV=production` and no `ATTENDANCE_PIN_PEPPER` no longer starts — otherwise a JWT rotation would invalidate every member's attendance PIN. | SEC-006 |
| 2.4 | **Dependency patches** | Backend: `python-jose` → **PyJWT** (PYSEC-2026-4298; the app only signs HS256, so every issued token stays valid), `passlib` dropped (never imported), `certifi` floor raised (PYSEC-2026-4320). Frontend: **axios 1.20**, **zod 4.6.7**, **vitest 4.1.12**, **vite 6.4.5**, and npm `overrides` for the transitive packages. `@hookform/resolvers` was replaced by a 40-line local adapter (`src/lib/zodResolver.ts`) because its v6 line cannot be installed next to the `effect` peer it drags in — the alternative would have been `--legacy-peer-deps`, i.e. switching off every peer check in CI. | SEC-008 / DEP-005 |
| 2.5 | **Security headers + CSP** | Every response carries `nosniff`, `DENY`, a referrer policy, a permissions policy (the camera stays on for the QR scan), COOP and CORP. The API serves JSON only, so the CSP is `default-src 'none'`. HSTS is only sent over TLS. `CSP_REPORT_ONLY` stages the rollout. | SEC-009 |
| 2.6 | **OpenAPI accuracy** | The anonymous-message submission no longer advertises a security requirement (the optional token is read from the header directly — OpenAPI cannot say "optional"). The cron secret is a proper API-key scheme, so the scheduler tick documents both accepted ways. **Found while fixing this:** `/openapi.json` was still served in production (only `/docs` and `/redoc` were hidden) — the full schema was public. It is hidden now. | SEC-010 |
| 2.7 | **Anti-enumeration** | Registration, password reset and verification resend answer **202 with the same body** in every case, and the mails are sent as **background jobs** — so neither the status code nor the response time reveals whether an address exists. A reset link whose account is gone gets the same answer as an invalid link. | SEC-007 / SEC-013 |
| 2.8 | **`frontend/.env.example`** | Same-origin `/api/v1` instead of the production host. | SEC-012 |
| 2.9 | **Request ids + metrics** | Every request gets an id (the client's `X-Request-ID` when it is safe, a fresh one otherwise), it is bound to the context, echoed in the response and added to **every log line**. A counter registry (no new dependency) counts requests, outbox events, rate-limited calls and durations. `GET /api/v1/internal/metrics` exposes them in the Prometheus format, behind the same guard as the scheduler tick; the pending-outbox gauge is read from the database. | SEC-014 / OPS-004 |

### Phase 3 — Contract, performance and client-side session security (complete)

| # | Item | What was done | Finding |
|---|---|---|---|
| 3.1 | **Canonical analytics month** | The server accepts `month=YYYY-MM` (canonical) and the legacy `?year=&month=` pair; the legacy shape is marked deprecated in the OpenAPI description and disappears one release later. The frontend only ever sends the canonical shape — a test asserts that `year` is never sent. | ARCH-003 |
| 3.2 | **A frontend client for `/quiz-analytics/*`** | New module `src/modules/analytics` with types that mirror the backend DTOs, the API client (KPIs, members table, user detail, CSV export), the react-query hooks and the key factory. The monthly page and the quiz-analytics page were **"coming soon" placeholders** — they are real pages now. The endpoint contract had drifted unnoticed for exactly that reason: only the backend tests ever called it. | ARCH-003 |
| 3.3 | **The N+1 of `GET /quizzes`** | The list issued one `SELECT` for the verse **and** one `COUNT` per quiz — **21 statements for a page of 10**. Both are now fetched for the whole page in one query each: **3 statements**. The guard is a test that asserts the statement count does **not** grow with the page size (the property an N+1 breaks) plus an absolute bound; the counter and the admin fixture are shared through `tests/query_counter.py` and `tests/conftest.py`. | PERF-001 / QA-007 |
| 3.4 | **Memory-first access token** | The access token is a bearer credential and it lived in web storage, where any script of the origin can read it. It now lives in the memory of the page; the session is restored after a reload from the HttpOnly refresh cookie (`POST /auth/refresh` + `GET /users/me`) **before the router renders**, so the route guard no longer bounces a signed-in member to the login page. `VITE_AUTH_PERSISTENCE` chooses `memory` (default) / `session` / `local`; the rollback is one environment variable, no code change. | SEC-004 |
| 3.5 | **Explicit connection pool** | `pool_size`, `max_overflow`, `pool_timeout` and `pool_recycle` are explicit and environment-driven (`DB_POOL_SIZE`, `DB_MAX_OVERFLOW`, `DB_POOL_TIMEOUT_SECONDS`, `DB_POOL_RECYCLE_SECONDS`) with the same effective values as before; `pool_pre_ping` is kept, and the tests keep `NullPool`. | PERF-003 |
| 3.6 | **Cache headers** | The audit suggested `public, max-age=30` on the "public feed", but this feed is **authenticated** and carries the viewer's own read and quiz flags — a shared cache would show one member the read state of another. The feed therefore gets `private, max-age=30` (the browser only), the endpoints with personal or administrative data get `no-store`, and the whole mechanism is switched off with one setting. | PERF-004 |

**Two deliberate deviations from the audit text**, both for safety:

1. `public` cache headers would have leaked one member's flags to another → `private`.
2. The "remember me" checkbox only decides **where the token is written** in the persistent modes; in the memory mode the refresh cookie (30 days) decides how long a session lasts. The cookie's lifetime was not changed, so no member loses a session.

### Phase 4 — Architecture and maintainability (complete except 4.4)

| # | Item | What was done | Finding |
|---|---|---|---|
| 4.1 | **The shared kernel** | `app/shared/contracts/` holds the vocabulary more than one module speaks (`AttendanceStatus`, `AttemptStatus`, `QuizStatus`, `RoleName`, `UserStatus`). Every old import path **re-exports the same object**, so no call site changed and the identity of every enumeration is unchanged (the database keeps the same values — no migration). The mail client moved to `app/shared/infrastructure/email/`, the password rules and the token codec to `app/shared/security/` (pure moves with re-export shims: the issued tokens stay valid). | ARCH-001 / ARCH-002 |
| 4.2 | **The attendance ↔ notifications cycle** | Broken: the notifications module speaks the attendance status from the shared kernel, and with the mail client in the kernel the auth and users modules do not depend on the notifications module any more. **Three of the five cycles of the module graph are gone.** | ARCH-001 |
| 4.3 | **The bible ↔ quiz cycle** | Broken with a read-model port: `app/shared/contracts/quiz_read.py` + `QuizReadRepository`. The bible module asks the quiz module for the conditions ("this verse has a quiz") and reads the states through the port. **It also fixed a real bug** — the fifth one (§4). | ARCH-001 |
| 4.4 | **The domain ports** | Still open: the last cycle (`auth ↔ users`) runs through the layers — the route guard returns the ORM model of the users module. The ports of the quiz and the read model are done; the rest is a type-level rework that deserves its own review. | ARCH-005 |
| 4.5 | **One `UnitOfWork` lifecycle** | `UnitOfWork.from_session(session)` is the one way to wrap a session somebody else owns; `create(factory)` owns one; the direct construction still works but **warns** (removed in the next release). Two new guards: a route may not ask for the session and the unit of work at the same time (they would be two connections), and the warning names its two replacements. | ARCH-004 |
| 4.6 | **One direction, one language** | The document root already carries `<html lang="ar" dir="rtl">`, so the **138 repetitions** (`dir="rtl"` and `lang="ar"` in 51 files) said nothing and were removed; the `dir="ltr"` of the numbers, the e-mail addresses and the charts stays (that one is a real switch). The dead `lang: "ar" \| "en"` prop of 17 auth components is gone — it was never branched on. New `src/i18n/direction.ts` (`useDirection()`), and a guard test that fails when a component hard-codes the direction again. | ARCH-007 / REUSE-006 |
| 4.7 | **The asserts** | The five asserts in the request paths are explicit errors now (a `NotFoundError` instead of an assertion that vanishes under `python -O`). The five `isinstance` narrowing asserts of the repositories stay: they narrow a type, they do not guard a request. | CODE-006 / REUSE-004 |
| 4.8 | **The `TODO(phase-blog)`** | The blog module has only its data layer — there is **no publish command to call**, so there was nothing to wire. The consumer is finished and covered by a test; the marker is replaced by the truth. | CODE-007 |
| 4.9 | **One list of dependencies** | `pyproject.toml` is the only list; `scripts/sync_requirements.py` writes `requirements.txt` from it, and a test fails when the file in the repository is not the one the script produces. The file stays in the repository: the serverless deployment reads it (it cannot run a generator before it installs the packages). | REUSE-007 / DEP-007 |
| 4.10 | **The 52 MB of design images** | The same 44 screens are now WebP (quality 86): **52 MB → 4.5 MB**, visually identical. `.gitattributes` marks them binary, the folder has a README with the recipe. The history still holds the PNG — rewriting it is a decision of the team, not of a remediation. | DOC-002 |

### Phase 5 — CI, operations and test depth

| # | Item | What was done | Finding |
|---|---|---|---|
| 5.1 | **A strict frontend pipeline** | `npm ci` (the lockfile decides, a drift fails the build), the format check, `lint --max-warnings 0`, `tsc -b`, `npm audit --audit-level=high`, the tests **with** the coverage, the build. `continue-on-error` is gone — the pipeline used to be allowed to be red. | CI-002 |
| 5.2 | **A strict backend pipeline** | `pip-audit --skip-editable` (the project itself is an editable, non-PyPI distribution), gitleaks 8.28.0 pinned by digest with an allowlist for the fake test secret, `alembic upgrade head` + `alembic check` (no drift), the coverage floor at 77 %. The permissions are down to `contents: read`. | CI-003/004/005/007 |
| 5.4 | **The frontend coverage** | **Done — the target of the plan (70 %) is reached.** The first half covered the logic (the API clients, the hooks, the shared library): 17.97 % → **27.97 %**. The second half covered the **markup**: one render test per screen (the entrance, the profile, the verses, the verse, the quiz, the attempt, the result, the attendance, the history, the check-in, the analytics, the administration of the verses and of the quizzes, the router). The third half covered the **shell**, the forms of the administration, the board of the attendance and the table of the questions. Result: **70.39 % statements, 59.71 % branches, 64.86 % functions, 72.32 % lines** — 307 unit tests in 51 files. The floor followed the measurement at every step and **only ever went up** (27 → 61 → 64 → 65 → 66 → 68 → 69 → 70). The render tests found **thirteen real defects** (see §4, bugs 13–25). | QA-001 |
| 5.5 | **The E2E golden paths** | **Done.** Three journeys, five tests, **all green**: signing in (3), taking a quiz (1), the check-in of a member with the PIN (1). The run is hermetic: the database `marmarkos_e2e` is **rebuilt from the migrations** before every run (only a database whose name says "e2e" is ever dropped; the unit-test database is never touched), the seed refuses any other database, and the stack (API on 18010, Vite on 4173) is started by Playwright itself. The step runs in the pipeline (`.github/workflows/e2e-ci.yml`). It found **five real bugs** in the first run. | QA-001 |
| 5.6 | **The OpenAPI contract** | The schema now describes the real answers: the operations with a security declare 401/403, the ones with a body declare 400, the rate-limited ones declare 429, the `Allow` header completes the 405 answers, and the internal routes are excluded from the scan. The baseline was **87 failures**; the result is **3 466 cases, 0 failures** (the step runs in the backend pipeline). | QA-005 / SEC-010 |
| 5.7 | **The production frontend image** | A multi-stage image: node builds the application, nginx 1.27 serves it (SPA fallback, the assets immutable for a year, `index.html` never cached, gzip, the security headers in a snippet — nginx drops the inherited `add_header` in a location that sets its own). The API upstream is resolved per request, so the container starts even when the API is down. | OPS-001 / SEC-009 |
| 5.8 | **The containers** | The backend runs as **uid 10001**, both images have a healthcheck, the frontend waits for a healthy backend, and the migrations run behind a **PostgreSQL advisory lock** — two replicas would otherwise run the same migration at the same time (Alembic has no lock of its own). | OPS-002/003/005 |
| 5.9 | **The dependency policy** | Renovate: the patches merge themselves after three days, the minors and the majors need a human, a security advisory is always its own PR, the digests are not pinned. | DEP-001 |
| 5.10 | **The catalogue of the rules** | `docs/business-rules.md` lists every identifier the code cites (78 of them), the rule it means, the module that owns it and the file that implements it. It also writes down the defect of the numbering: the rules were numbered per phase, so `BR-1` is the timezone in the attendance and the feed in the notifications. A test fails when the code cites an identifier the catalogue does not explain. | REUSE-005 |

---

## 4. Real bugs found and fixed while making the gates green

These were **not** in the original report — they were exposed by the fixes themselves.

| # | Bug | Impact | Fix |
|---|---|---|---|
| 1 | `QuizAttempt.score.cast(float)` / `.total_points.cast(float)` — `cast()` needs a SQLAlchemy type, not the Python `float` class | `GET /api/v1/quiz-analytics/monthly` (and the per-user breakdown) raised `TypeError` → **HTTP 500** | Cast to `Numeric` (`backend/app/modules/points/infrastructure/persistence/point_transaction_repository.py:201,335`) |
| 2 | `round(double precision, integer)` does not exist in PostgreSQL | Same endpoints → `UndefinedFunctionError` → **HTTP 500** | Same fix — `Numeric` makes `round(numeric, int)` valid |
| 3 | Scheduler claim was not a lease: `claimed_at < now` made a just-claimed row immediately re-claimable, so **two ticks could publish the same verse** (the existing concurrency test was flaky — it failed 1 in N full-suite runs) | Duplicate publication + duplicate notification e-mails | 5-minute claim **lease** (`CLAIM_LEASE`) **plus** `SELECT … FOR UPDATE` on the row being published (`schedule_repository.py`, `publication_service.py`) |
| 4 | `raise ExportTooLargeError(max_rows)` passed an **int** where a message string is expected → the API answered `{"code": "export_too_large", "message": "5000"}` | Broken error message on three export endpoints | Raise with a real sentence that includes the limit |
| 5 | The manager-results query selects `QuizAttempt.score` **and** `QuizAttempt.score.label("points_awarded")` — the same column twice | *Not a defect:* two consumers read the two keys (`row["score"]` and `row["points_awarded"]`). It is redundant, so it is now documented in the typed row instead of silently duplicated |
| 6 | The attempt map of the member feed was keyed by the **verse id** while the badge asked for the **quiz id** — the lookup was always empty | The badge of the feed never showed "in progress" or "completed": a member who had finished the quiz of a verse saw it as available again. Found while breaking the bible ↔ quiz cycle (4.3) | The map is keyed by the quiz id (the key the caller already holds) and the states are read through the new read-model port; four new tests pin the four cases (completed, in progress, not started, draft quiz) |

### The five that the browser found (Phase 5.5)

They were found by the three journeys of the end-to-end tests — a member signs in, takes a quiz, a servant records a check-in — and each of them is a defect a member feels in the first minute.

| # | Bug | Impact | Fix |
|---|---|---|---|
| 8 | Deleting a member nullified the foreign key of its children (the refresh tokens) while the column is NOT NULL — the ORM contradicted the schema (`ondelete="CASCADE"`) | `IntegrityError` → **HTTP 500** on the deletion of any member who had signed in | `passive_deletes=True` on every cascading relationship of the member; a **guard test** reads the models and fails when a new child would be nullified (the attendance records were the second victim) |
| 9 | The built frontend asked `http://localhost:8000/api/v1` — the **member's own** computer — because the fallback of the base URL was absolute | The Docker image, a fresh clone and the CI build all called the wrong host; the HttpOnly refresh cookie (SameSite=Lax) never came back: **no member could stay signed in** | The base URL is relative by default (`/api/v1`); the Docker image sets it explicitly; a test reads the **built bundle** and fails if it mentions `localhost:8000` |
| 10 | The start-up restore was not single-flight: two parallel restores sent the same **rotated** refresh token twice | The second answer was a 401 and the session was cleared — **every reload logged the member out** (StrictMode mounts the providers twice) | One shared promise for the restore; the same discipline the silent refresh of the interceptor already had |
| 11 | The page of the attempt asked the manager endpoint `GET /quizzes/{id}` (ADMIN/SERVANT) | **403 — a member could not answer a quiz at all** | A member path `GET /quizzes/{id}/take`: the questions and the options, **never the correctness**; the manager endpoint keeps it |
| 12 | The remount of the route lost the id of the attempt (a mutation does not call its callbacks when nobody listens), the page started a second attempt, the server answered 409 and the page **swallowed the conflict** | The page of the attempt waited for ever: no radio button, no answer | The attempt is remembered outside React (the request remembers it, the server names it in the take payload), the 409 is read as a **resume signal** (D-4: `data.attempt_id`), and the answers live in a draft: after a refresh the page opens on **the last question the member solved** |

### The thirteen that the render tests found (Phase 5.4)

Rendering a screen is worth more than a line of coverage: the first
render of every page **crashed** or lied. These are the defects the
audit could not see, because they live in the markup and not in the
logic — and half of them are defects of **accessibility**: a control
without a name is invisible to a screen reader.

| # | Bug | Impact | Fix |
|---|---|---|---|
| 13 | The page "not found" was written in **English** | The only page of the product in another language | The Arabic text of `common.notFound`, with the keys in `ar.ts` (the product is Arabic only) |
| 14 | The entrance called `IntersectionObserver` without checking it | The page **crashed** in every browser that does not implement it (and in every test) | The guard in `use-scroll-reveal`, and the stub in the test setup |
| 15 | The page of the attempt showed `00:00` and **locked the answers** while the questions were still loading | The member saw a stopped timer and a form he could not touch, then the real timer | The duration of the payload (`takeData.duration_seconds`) is the fallback of the timer; the answers unlock when there are questions |
| 16 | The page of the attempt flashed the skeleton **twice** | The page jumped | One decision for the skeleton (the questions are there or they are not) |
| 17 | The page of the result read `window.location.search` | The result page **crashed** under the router (and could not be tested) | `useSearchParams()` — the router owns the query string |
| 18 | The panel of the readiness of a quiz read `validation.rules` without a guard | The administration of a quiz **crashed** when the payload had no rules | `validation.rules ?? []` |
| 19 | The three icon buttons of the table of the questions (edit, duplicate, delete) had **no accessible name** | A screen reader announced "button" and nothing else: the servant could not know what the button does | The names of the product (`admin.manage.editQuestion`, `duplicateQuestion`, `deleteQuestion`) |
| 20 | The button that **confirms** the deletion of a question said "رجوع" (back), and the one that cancels it too | The servant could not tell which button deletes the question — the dangerous one | The cancel says "إلغاء", the confirmation says "حذف السؤال" |
| 21 | The combobox of the member and the select of the status in the filters of the history had **no accessible name** | Two unnamed comboboxes in the same bar | `aria-label` on both, in the Arabic of the product |
| 22 | The tiles of the dashboard read `read_rate.toFixed(1)` and `average_score.toFixed(1)` without a guard | A number missing from the answer **crashed the whole board** of the attendance — the first page a servant opens | `?? 0`, like the other pages |
| 23 | The list of the absentees read `absent_users.length` without a guard | The same crash, from the same page | `?? []` |
| 24 | The page of the check-in formatted the date of the meeting without a guard (`Intl` throws a `RangeError` on a date it cannot read) | **The whole page of the check-in of the member crashed** | The new `formatDateOrEmpty` in the shared library: a date that cannot be read is simply not shown |
| 25 | A wrong PIN (the member mistypes his five digits — the most common case) was answered with "رمز QR غير صالح" ("the QR code is invalid") | On a page that has **no QR code at all**: the member was told the wrong thing | The PIN mode says "الرمز غير صحيح — لا يوجد عضو بهذا الرمز" |

### 4.1 The defects of the contract (Phase 5.11 — 2026-10-29)

The frontend trusted the answers of the server. A field that was renamed,
removed or never existed reached the page as `undefined`, and the page read
it as a number. The **check at the edge** (a schema for every answer) and
the **types that come from the schema** turned this family into a
compile error. Nine real defects:

| # | The defect | The consequence | The fix |
|---|---|---|---|
| 26 | The client of the points called `/points/me`, `/points/me/monthly` and `/points/me/history` — the backend mounts the router under **`/users/me/points`** — and read `total_points`, `this_month_points`, `this_week_points` and `month_label`, four names the server never sends | **The page of the points was dead**: every member saw "you have no points", even with five hundred points. The chart would have crashed (`data.slice is not a function`) if the URL had been fixed alone | The real URLs, the real names (`lifetime`, `this_month`, `this_week`), and the envelope of the monthly series (`{ items: [...] }`) |
| 27 | The client of the points expected a **list** of months; the server sends an **envelope** | The chart and the history of the page read `data.slice` on an object | The chart and the history read `data.items` and build the label of the month from the date of the server |
| 28 | The archive of a quiz called `POST /quizzes/{id}/archive` — a route that does not exist (the backend archives with a **DELETE**) | The answer was a 404 and the quiz stayed published | `DELETE /quizzes/{id}` (a soft delete, 204 with no body) |
| 29 | The page of the result read `result.questions`; the server sends the review under **`review`** | The member **never saw the review of his attempt** — his score, and nothing else | The page reads `result.review`; a test opens a question of the review |
| 30 | The list of the review keyed the questions with `q.id`; the server sends `question_id` | The questions of the review **could never open** | `question_id` |
| 31 | The bars of the points of the result showed the **score of the attempt** three times | The progress of the member was wrong | The snapshot of the server (`week_after`, `month_after`, `lifetime_after`) |
| 32 | The picker of the verse of the quiz builder read `book`, `chapter` and `verse_start` from the list of the manager, which does not carry them | Every verse showed "**undefined · undefined:undefined**" | The backend sends the three fields in the row of the manager (the answer only grows) |
| 33 | The type `BIBLE_VERSE` (the notification of a published verse, a type of Phase 5) had **no accent** in the frontend | The icon was `undefined` and React refused to render it: the **list of the notifications crashed** for the manager who created the verse | The accent of a reading, and a fallback for a type of the future |
| 34 | The row of a notification read the accent of its type directly from the table of the accents | A type the frontend does not know made the accent `undefined` and the row **crashed** | The row uses the resolver, which has a fallback |

Two more were found by the same work and are not in the list above because
they were already visible in the first run: the date of the publication may
be absent (the card of the feed showed a date of 1970) and the radio group
of a question switched from uncontrolled to controlled (React complained
every time a member answered).

### 4.2 The defects of the quiz reported by the member (2026-10-29)

The member reported two symptoms: "the quiz completes by itself and
finishes with every question empty" and "the button that leads to the
verse does not work". Both were reproduced in a browser, and both had
a cause that no unit test could see.

| # | The defect | The consequence | The fix |
|---|---|---|---|
| 35 | The countdown compared the **clock of the device** with the **clock of the server** (`Date.now() - server_time`) | A laptop whose clock is a few minutes off — or a browser that was asleep — made the quiz expire **the moment it opened**. The panel of the time being up appeared by itself, and its only button (mislabelled "view the points") **submits the attempt**: the quiz was graded with **every answer empty**, without the member ever answering | The countdown is anchored on the answer of the server **when it arrives** (the heartbeat every 15 s, and every saved answer) and counts down on the browser's own timer. The two clocks are never compared. Reproduced with a browser whose clock was one hour ahead: before the fix the timer read `00:00` and the panel was there, after the fix it reads the real budget |
| 36 | The button of the result built the address with the id of the **quiz** (`/bible-verses/<quiz id>`) | The route of the verse expects the id of the verse: the button led to a page that does not exist (404) | The answer of the attempt carries the `verse_id`; the page uses it, and falls back to the feed when the quiz has no verse. The end-to-end test walks the way back and finds the verse |
| 37 | The button of the panel of the time being up said **"عرض النقاط"** ("view the points") while it **submits the attempt** | The member clicked a button that said something else entirely — and the click was the only way out of the panel | It says "تسليم الإجابات" ("submit the answers"), and the button of the result says "العودة إلى الآية" ("back to the verse") like the one of the administration |

The decision of the product (2026-10-29): **the quiz ends by itself when
the time is up**. The server refuses every answer once the budget of
the attempt is exhausted, so an attempt that is not submitted would
stay in progress for ever; the server says it explicitly — the submit
is the only way an attempt ends, and it is always allowed, even after
the budget ran out. The member is warned **in the last ten seconds**
with a toast: *"باقي 10 ثانية فقط — سيُسلَّم الاختبار تلقائيًا."*

Proven in a browser with a quiz of 30 seconds: the toast appears at the
ten seconds, the attempt is submitted by itself at zero, and the member
lands on the result.

---

### 4.3 The session that died by itself (2026-10-29)

The owner reported an **"auto logout after some time"**. The wish was
explicit: *the app has to recall the token so the member stays signed in
until he clicks the sign-out, the session ends with the window, or the
server ends it*. The cause was not one thing but three, and **none of them
was visible in a unit test** — they only appear when the clock runs.

| # | The defect | The consequence | The fix |
|---|---|---|---|
| 38 | The access token was **never refreshed on its own**: the session only survived because a request happened to answer 401 | The member was signed out **every time the access token expired** (15 minutes by default), even though the refresh token was there, valid, in its HttpOnly cookie | The token is now refreshed **before** it expires (at 80 % of its life), with **one request in flight at a time** (the refresh token is rotated: two parallel refreshes would kill the session). The login, the Google callback and the restore all arm it |
| 39 | The interceptor treated **every** failure as a refusal: a network hiccup, a timeout, a 5xx, a rate limit (429) ended the session | One moment of a bad network threw the member to the login page, in the middle of a quiz | Only a **definitive** refusal (401/403) ends the session. A transient failure keeps the member signed in and the next request tries again. The test proves it with a 503 and with a network error |
| 40 | The refresh cookie was **always persistent** (`Max-Age` of 30 days) | The session survived the closing of the window — the opposite of what the owner asked for | The cookie is a **cookie of the session** by default (it dies with the window) and it becomes persistent **only** when the member ticks "remember me". The token carries the nature (`persistent`), the refresh keeps it, the sign-out ends it |
| 41 | The restore of the session had a **5 second timeout and one attempt** | A slow network on a reload looked like a signed-out member, and the member had to sign in again | The restore waits **15 seconds** and tries **twice**, and it keeps the session when the failure is transient |

Proven with a browser against an API whose access token lives **one minute**:
the member stays signed in past the expiry, a reload restores the session
from the cookie, the default cookie dies with the window and the cookie of
"remember me" carries `Max-Age=2592000`.

### 4.4 The wave of the subagents (2026-10-29)

The work of the plan of `TODO.md` was spread over **eleven subagents**, each
in its own worktree, its own branch and its own database. The review of the
work of every agent found defects that no test of the agent had seen — the
same lesson as §4.1 and §4.2, one level up: **the agent writes the test of
what it believes; the reviewer writes the test of what the product needs.**

| # | The defect | The consequence | The fix |
|---|---|---|---|
| 42 | The map of the parents of the routes put the **attendance of the administration** under the landing page, and the pages of the members under the dashboard of the administration | The way back of a member's history of the attendance sent the member to a page he is **refused** (403) | The map is corrected, and the test that walks the routes of the router proves the parent of every route — it caught the route of the slides the same day |
| 43 | A **scheduled post of the blog** stayed `DRAFT`: the public list only shows the published posts, and **nothing published it** (the tick only knew the schedules of the verses) | Every scheduled post would have stayed invisible for ever | The shared tick publishes the scheduled posts of the blog now: the rows are claimed with `FOR UPDATE SKIP LOCKED`, the status changes under a row lock, each post is published in its own transaction and the runner is idempotent. The shape of the answer of the tick does not change |
| 44 | A production deployment **without `ATTENDANCE_PIN_PEPPER` refuses to start** (SEC-006) | The whole API answered 500 on every path after the first deployment of the audit | The guard stays (it is right), but the adoption of the pepper is now **safe**: the hashes of the legacy scheme stay readable, the check-in finds the member through them and re-hashes his PIN with the current pepper. Any value works; no PIN is lost |
| 45 | The **production database was three migrations behind** (`c9d4e5f6a87b` instead of `c1d2e3f4a5b6`) | The deployment started, but the first login died on `column "persistent" of relation "refresh_tokens" does not exist` | The migrations were applied (the owner did it); the three of them are expand-only. The lesson for the pipeline: **the deployment must run the migrations before it serves** — the repository has `scripts/migrate.py` for it, the Vercel project needs the step |
| 46 | An agent committed the **symlink of its worktree** (`backend/.venv`): the rule of the `.gitignore` (`.venv/`) matches a directory, not a symlink | The cherry-pick replaced the real environment of the backend with a link to itself: **the tools of the backend disappeared** | The rule ignores the symlink too; the environment was rebuilt. The lesson for the briefs: the agents commit with `git add -A` — the ignore rules must cover the symlinks as well |
| 47 | The rebuilt environment installed **mypy 2.4** (the pins are floors), and it is stricter about the generics of SQLAlchemy | The pipeline would have failed on three annotations that the older mypy accepted | The annotations follow the statements they receive (`Select[Any]` for the filter helpers, `Select[UUID]` for the subquery of the analytics) |
| 48 | The switch of the **light/dark mode** carried its label and its title in **English** ("Switch to dark mode") | The only component of the shell that spoke another language than the platform; the house rule says every string lives in `ar.ts` | The strings live in the namespace `common` of `ar.ts` and the test pins them |
| 49 | The **exports of the analytics** called an **unpaged** endpoint and named the file with an identifier of the quiz | The file the administrator took away could carry **rows the screen did not show**, and its name told him nothing | The export serialises **the page that is on the screen** through the shared helper of the CSV (the BOM, the escaping), and the file carries the month and the title of the quiz. The test pins the BOM, the header, the visible rows and the name |

### 4.5 The third wave (2026-11-23) — the blog, the dead code, the design system

The wave closed the plan of `TODO.md`: the blog reached the members (the
list, the post, the administration, the comments, the likes, the
notification of the published post), the month that the member chooses
landed, and the **dead code** and the **raw colours** of the frontend
went away. The review found five more defects.

| # | The defect | The consequence | The fix |
|---|---|---|---|
| 50 | The **notification of a comment** (`BLOG_COMMENT`) did not exist in the frontend: the type was missing from the union and from the map of the accents | The list did not crash (there is a fallback for a type of the future), but the notification of a comment had the generic icon instead of the one of a comment | The type and its accent (the glyph of the speech, the colour of the reading) are in the map, and the test of the accents knows the type |
| 51 | The **sub-items of the menu** of the administration were a router link **inside** the link of the shadcn button | The browser complained about the nesting (`<a>` inside `<a>`) and the keyboard reached only the outer link | The button of the shadcn set is now the router link itself (`asChild`) |
| 52 | The hook of the like **invalidated the query right after the change** | The number on the screen could jump **backwards** when another device changed the same post at the same time | The answer of the server **is** the state of the like: it is written into the cache as it arrived, with no refetch |
| 53 | The test of the comments imported the type of the member from **the wrong module** | The gate of the types (`tsc -b`) did not see it: the tests do not type-check themselves | The type comes from the module that declares it; `tsc -b --force` is in the pipeline |
| 54 | The frontend used the **raw palette of Tailwind** in **141 places** of **26 files** (`text-green-600`, `bg-amber-500`, …) | The colours of the platform did not follow the design system, and they did not change with the theme | Every one of them is now a token of `index.css` (`mint`, `brand-orange`, `brand-red`, `brand-blue`, `navy`, `soft`). The count of the raw palette is **zero** |
| 55 | The **workflow of the end-to-end run** installed the backend in the **root** of the repository, where there is no `pyproject.toml` | The job died at the installation: **the run of the browser never happened on the pipeline** (the six journeys that passed were local) | The job has the same `working-directory: backend` as the job of the backend, and the two steps that need the frontend name it (`npm ci --prefix ../frontend`) |
| 58 | The QR code of a member was **created again at every visit** of the profile page: the endpoint minted a new payload and retired the old one, so a refresh or a new sign-in **killed the code the member had saved** | The member could not keep a copy of his code: the servant had to scan a code that only existed while the page was open | The code is now **stable** (it is stored beside its hash, so the server can show it again) and only the explicit route of the change replaces it (BR-83, BR-84). The member can also save the code as an image |
| 57 | The configuration of the end-to-end run started the API with **`.venv/bin/uvicorn`** — a path that only exists on a developer's machine | The pipeline installed the backend with the interpreter of the runner (there is no environment of its own), so the API never started and the job failed **before the first test** | The interpreter is **resolved**: the variable `E2E_PYTHON` wins, the environment of the backend comes next, and the interpreter of the system is the last choice. The global setup of the run resolves it the same way |
| 56 | Two **literal paths** were declared **after** the parameterised ones (`/admin/blog/posts/cover` after `/admin/blog/posts/{post_id}`, `/admin/landing/slides/reorder` after `/admin/landing/slides/{slide_id}`) | The `Allow` header of the `OPTIONS` of the literal path advertised the methods of the parameterised one: the **contract test of the API failed** (ST205) | The literal paths are declared first. The contract test passes again: **4304 cases, 0 failure** |

The **dead code** went away with them: the placeholder page (the
stand-in of the blog while the blog did not exist — it was reachable by
no route), the two entries of the admin menu that led nowhere
("events" and "settings"), and the string of the placeholder.

The wave also **landed** the phases that need no decision: the gallery goes
away, the page "من نحن", the links of the landing page, the slider of the
landing page and its administration (the section "إدارة المحتوى"), the
points per quiz, the report of the analytics, the way back of the member
pages and of the administration, the backend of the blog and the page of
the analysis of a quiz.

**Two lessons of the fleet itself:**

- the **provider of the models** refuses more than **two agents at the
  same time** (the answers stop with a 429). The wave of six agents lost
  three of them to the rate limit; the wave of two finished ✔.
- the **worktrees cannot live in `/tmp`**: the system cleaned it in the
  middle of the wave and the work of four agents was lost with it (the
  commits survived — the worktrees live now in `~/wt` ✔, and the briefs
  say "commit early" ✔).

### 4.6 The fourth wave (2026-11-25) — the blog of the owner

The owner asked for eight changes to the blog in one instruction, and
the answers to the questions were given the same day: the blog leaves
the administration panel, the mail of the blog goes away, the author of
a published post earns three points, a deleted comment takes its
replies with it (the rows leave the database), the cards show the
counts, the share button copies a **tiny link of our own**, the editor
saves the draft by itself and a post carries pictures in its body.

The wave ran with **two agents at a time** (the provider refuses more)
and four branches: the structure of the blog (the routes, the DTO, the
migration, the counts, the tiny link, the upload of the pictures), the
reward and the notifications (the points, the `BLOG_LIKE`, the mail
that goes away), the route move of the frontend, and the cards with the
share and the like of the comments. The editor (the autosave and the
pictures) was finished by the integrator when the agent ran out of time.

The review found **four more defects** — the ones the agents bring
with them:

| # | The defect | The consequence | The fix |
|---|---|---|---|
| 59 | The blog had **two writing surfaces**: the administration panel and the blog. The writer had to learn two screens, and the member had no way to reach the writing from the place he reads | The blog now lives in one place: the admin and the servant write, publish, schedule, edit and archive from `/blog`; the administration panel has no blog any more (BR-88) |
| 60 | The two agents of the wave wrote their business rules from the **same free identifiers** (BR-85, BR-86, BR-87 carried two meanings each) and the guard of the catalogue did not see it | Every rule has one identifier, the citations follow them, and the catalogue carries a guard that fails when a section lists an identifier twice |
| 61 | The blog imported the **model of the comments** to count them, and the comments already know the posts: the two modules closed an **import cycle** | The comments own their rows, so they own the count; the blog asks through the unit of work and the graph is acyclic again |
| 62 | Two frontend agents built the lookup of the tiny link **twice** (`getShortLink` and `getPostByShortCode`) and left the conflict markers in two files | The client, the schemas and the tests speak one language: the shared schema of the house, the paths of the blog, and the keys of the list and of the comment trees |
| 64 | The **page number** had no ceiling: a client could ask for the page 9 223 372 036 854 775 807 and the offset of the query **overflowed the `bigint`** of PostgreSQL - the answer was a **500** where a **422** belongs | The list of the blog answered a server error to a silly request; the same hole was open on **every** list of the API | The page has a ceiling (a million) in the shared pagination and in the schema of every route, and the test proves that the huge page is a validation error |
| 63 | The backend created a notification of the type `BLOG_LIKE` (the like of a post or of a comment), and the **frontend did not know the type** | The bell fell back to the generic icon: the member could not tell a like from any other notice — the same defect as #50, in the same shape | The type and its accent (the glyph of the heart, the colour of the welcome) are in the map, and the test of the accents knows the type |

The wave also **proved** the rule of the fleet once more: the review
finds what the agents miss. The two rule identifiers that collided and
the import cycle were neither in the report of the agents nor in their
tests — they were in the gates, and the gates caught them.


### 4.7 The fifth wave (2026-11-25) — the session that died at every reload, and the images that never arrived

The owner reported two defects from the production: **every refresh of
the page signed the member out** (with `{"detail":{"code":"unauthorized","message":"Not authenticated"}}`),
and **the cover of a blog post was refused with a 422**.

#### The diagnosis of the logout

The access token lives in the **memory** of the page (SEC-004): a reload
throws it away, and the session comes back from the HttpOnly refresh
cookie. The answer the owner saw is exactly what the backend says when
that cookie is **missing** (`POST /api/v1/auth/refresh`).

The backend was cleared first: a local sign-in answers
`Set-Cookie: refresh_token=…; HttpOnly; Path=/api/v1/auth; SameSite=lax`
and the refresh with that cookie answers **200**. The frontend was
cleared next: the journey *“the member stays signed in after a reload”*
(the one the end-to-end suite never had) **passed** against the proxy of
the development.

⇒ The difference was the **deployment**, and the evidence was in the
production itself:

| The fact | How it was proved |
|---|---|
| The frontend of the production and the API live on **two different sites** (`marmarkosabnub.vercel.app` and `marmarkos-abnub-ny1l.vercel.app`), and the frontend calls the API **cross-site** because `VITE_API_BASE_URL` is absolute | The owner confirmed the variable; the CORS preflight with the real origin answers **200** with `allow-credentials: true` |
| A `SameSite=lax` cookie is **never sent** with a cross-site call, and a browser does not even store it | The rule of the browsers; the `.env.example` of the frontend already warned about it ("the browser must never talk to a second domain") |
| ⇒ the silent refresh found no cookie, the server answered "Not authenticated", and the member was signed out | The symptom the owner reported, reproduced by the shape of the deployment |

**The fix (BR-96)**: the cookie follows the shape of the call — a
same-site call keeps it first-party (`lax`), a cross-site call gets
`none` with the `Secure` flag the browser demands — and the shape can
be forced with `COOKIE_SAMESITE` and `COOKIE_SECURE`. The member is
not signed out any more, whichever way the deployment is built.

**The better shape** is still the owner's: with `VITE_API_BASE_URL`
empty, the frontend calls its **own** origin and the rewrite of
`frontend/vercel.json` forwards it to the API (the health check through
that rewrite answers 200). The cookie is then first-party and no
third-party cookie is involved at all. The backend fix is the safety
net for the cross-site shape.

#### The diagnosis of the 422

The cover had **two** walls: the limit was **1 MB** for the cover and
2 MB for the pictures of the body (a photo of a modern phone weighs 2 to
5 MB), and the platform refused every format outside JPEG, PNG and
WebP (the gallery of a phone sends HEIC or AVIF). The frontend made it
invisible: the toast said only "فشل".

**The fix (BR-95)**: every image of the platform shares the **5 MB**
limit, and the format is **not screened** — Cloudinary accepts the image
formats and refuses what is not an image, with its own message.

#### The messages of the site

The owner asked for every error of the platform to say **what happened**
and **whether the fault is his or ours**. The backend already answers
with a machine-readable code, a status and a reason; the frontend threw
all of it away and showed one generic toast.

The wave added the missing layer: the translator (`errorMessages.ts`)
reads the code first, the status second and the known reason of the
server third, and answers an Arabic sentence **and** the kind of the
failure (`user`, `server`, `network`) — the sentence of a server error
says plainly that the problem is not on the member's side. The map
carries the ~90 reasons the server can send, and the upload surfaces
check the **5 MB** in the browser before the file leaves it.

#### The second round on the same defect (the owner reported it again)

The owner came back with the same 401 after the wave had landed:
`{"detail":{"code":"unauthorized","message":"Not authenticated"}}`, and
a re-authentication at every reload **and** at every page that needs a
fresh token.

The message was the clue. The router raises it **only** when the
cookie is missing (`router.py`); the service that checks the token
itself answers *"Invalid or expired refresh token"*. ⇒ The token in
the database was never the problem: **the cookie never arrived**.

The chain was then read from the top:

| The step | What it said |
|---|---|
| The public suffix list carries `vercel.app` | ⇒ `marmarkosabnub.vercel.app` and `marmarkos-abnub-ny1l.vercel.app` are **two different sites** |
| The frontend of the production called the API on the other site | ⇒ the cookie of the session is a **third-party** cookie |
| A third-party cookie is blocked by the browser (and `SameSite=None` cannot save it) | ⇒ the cookie is never stored, the silent refresh finds nothing, and the member is signed out |
| The bundle in production was built **before** the owner deleted `VITE_API_BASE_URL` | ⇒ the deletion alone could not fix the running build: the value is baked into the bundle by the build |

⇒ The fix could not be "the environment variable is right now": **the
code itself** had to refuse to send the member's browser to another
site. `resolveApiBaseUrl()` now returns the same-origin path whatever
the environment says, and writes the reason in the console of the
browser. The rewrite of `vercel.json` was verified to forward the
cookies with their path (`Path=/api/v1/auth`, `SameSite=lax`,
`Secure`) — so the same-origin path carries the session.

The refresh also writes the origin and the host of a call that arrives
without its cookie: a visitor who is not signed in yet stays quiet, a
member who still carries an access token raises a warning. The cause is
in the log of the deployment instead of being a mystery for the member.

#### What the review caught

| # | The defect | The consequence | The fix |
|---|---|---|---|
| 65 | The delegated agent was killed twice by the **provider** (a 503 of its content-screening service, then the 60-minute watchdog) | The run had written the map of the server messages and the translator, but not the tests | The run was resumed with a delta brief; the missing tests were finished and the typing of the namespace was corrected (`tsc` was red: the translator read the `common` namespace instead of the `errors` one) |

The wave also showed the value of the **journey**: the end-to-end suite
had never reloaded a page, so the defect that the owner reported every
day had no test to catch it. The journey now exists
(`frontend/e2e/auth.spec.ts`).

### 4.8 The sixth wave (2026-11-26) — the Google sign-in and the comment that vanished

The owner reported two defects from the production: **the sign-in with
Google does not work**, and **a comment that was posted does not
appear** — and the database holds nothing.

#### The migrations first (the owner asked to run them)

The production database was read before anything was changed:

| The question | The answer |
|---|---|
| `alembic current` | `a7b8c9d0e1f2` — **the head** |
| `alembic heads` | `a7b8c9d0e1f2` — one head, no fork |
| `alembic check` | "No new upgrade operations detected" — **no drift** between the models and the migrations |
| The three blog migrations of the fourth wave | **applied** (`e5f6a7b8c9d0`, `f6a7b8c9d0e1`, `a7b8c9d0e1f2`) |
| `refresh_tokens.token_hash` / `auth_tokens.token_hash` | `varchar(128)` — wide enough for the 67 characters of a `v2:` hash |
| The stored hashes | 36 `v2:` and 112 legacy, the longest **67 characters**, none truncated |

⇒ **There was nothing to migrate, and no schema to fix.** The fourth
round had blamed a truncated column; the production says the opposite.
The hypothesis was tested in a scratch database (a column of 64
characters really does refuse the 67-character hash) and then dropped:
the column of the production has been 128 for a long time.

#### The diagnosis of the Google sign-in

The flow was read from the top and then **watched in the production**:

| The step | What it said |
|---|---|
| `GET /api/v1/auth/google/login` (through the rewrite of the frontend) | answers `303` with `Set-Cookie: google_oauth_state=…; Path=/api/v1/auth/google; SameSite=lax; Secure` — the browser stores it for **the frontend origin** |
| the same answer | sends the browser to Google with `redirect_uri=https://marmarkos-abnub-ny1l.vercel.app/api/v1/auth/google/callback` — **the API domain** (the rewrite replaces the host, so the API sees its own host) |
| Google sends the browser to that callback | the browser goes to the **API domain** |
| the callback reads `request.cookies` | the state cookie is on the **frontend origin** ⇒ **it is not sent** ⇒ `expected_state` is empty ⇒ `303 → /google/callback#error=invalid_state` |
| the frontend | `invalid_state` was in no list ⇒ one generic sentence for every failure |

The proof that the URI of the Google Console is the API domain: the
frontend origin as the `redirect_uri` answers **"Error 400:
redirect_uri_mismatch"** at Google, while the API domain passes to the
sign-in page. The flow was therefore broken **for every member**, and
never by a cookie attribute: the cookie never left the browser.

**The fix (BR-97)**: the callback hands the browser back to the origin
that started the sign-in. The rewrite of the frontend forwards it to
the API **with** the cookie, the state is verified, the code is
exchanged, and the cookie of the session is set on the frontend origin
— where the member's browser can send it back. The hand-off happens
**once**: the marker in the query turns a second missing cookie into an
honest error instead of a loop. The redirect URI does not change: the
host the API sees is the same in the authorization request and in the
exchange of the code, so the Google Console needs nothing.

The frontend now says what happened: an expired attempt, a cancelled
attempt, a closed account and a missing configuration have four
different Arabic sentences.

#### The diagnosis of the comment

The database answered first:

| The question | The answer |
|---|---|
| The rows of `comments` | **0** — the comment was never written |
| The rows of `blog_comment_likes` | 0 |
| The posts of the production | two `DRAFT`, one `ARCHIVED` — **no published post at all** |

The reason is in the rules: the comments of a post are public, so only
a **published and due** post accepts them (BR-81). The owner wrote the
comment on a draft — the administration shows a draft to its author —
and the backend answered `404 "Post not found"`.

Two faults made the failure invisible:

1. the frontend offered the comment box on a draft, where the server
   refuses every comment;
2. the mutation had no `onError`: the rejection vanished, the box came
   back empty, and the member was left with the belief that the comment
   had been sent.

**The fix (BR-98)**: the box is shown only for a published post (the
others are told when the comments arrive), the reason of the server is
shown in a toast, and the backend tells the **truth** to the people who
may see the draft anyway (its author, an administrator, a servant):
"The post is not published yet" (409). Every other member keeps the
answer of a post that does not exist, so a draft cannot be discovered.

#### The commits of the wave

| The commit | The concern |
|---|---|
| `299baa8` | the hand-off of the Google callback to the origin that started the sign-in (backend) |
| `7f31322` | the honest answer of a comment on an unpublished post (backend) |
| `1a91753` | the comment box of a draft and the reason of a refused comment (frontend) |
| `8a21c0c` | the four sentences of the Google sign-in (frontend) |
| `c7c86a2` | the reason of the image service is never swallowed (backend) |
| `09c71de` | the four Arabic sentences of the image service (frontend) |
| the documentation | BR-97, BR-98 and BR-99, this section, and the plan |

#### The third defect of the wave — the photo that never arrived

The owner reported a third failure while the wave was running: **the
upload of a photo answers 422** with
`{"detail":{"code":"validation_error","message":"Image upload failed; please try again"}}`.

The same answer was produced for a **1×1 pixel PNG** — the smallest
image that exists — and through the rewrite as well as directly, so the
file was never the problem.

The message was the clue: it is the answer of the platform for **every**
refusal of Cloudinary, because the reason of the service was thrown
away. Reading the credentials of the environment showed the copy-paste
mistake:

```
CLOUDINARY_API_KEY=661358426227631
CLOUDINARY_API_SECRET=661358426227631   ← the key, pasted twice
```

The API secret is **not** the API key: with that pair Cloudinary
answers `401 {"error":{"message":"Invalid Signature ..."}}` — and the
platform answered "try again" for everything.

**The fix (BR-99)**: the reason of the service is written in the log of
the deployment and translated into an answer that tells the member whose
fault it is — a reason about the file stays a `422`, a reason about the
service (the credentials, the quota) is a `503` — and the copy-paste
mistake is caught **before** the call, because a secret that repeats
the key can never work.

The production now answers the truth:

```json
{"detail":{"code":"image_service_unavailable",
           "message":"The image service refused the credentials of the platform"}}
```

⇒ **The owner has one action left**: copy the **API secret** of the
Cloudinary dashboard (Settings → API keys) into the variable
`CLOUDINARY_API_SECRET` of the Vercel project (and of the local
`backend/.env`). The value that is there now is the API key.

#### The verification of the wave in the production

| The check | The answer |
|---|---|
| The Google sign-in, in a browser context | the start answers `303` with the state cookie on the **frontend origin**; the callback of the **API domain** answers `303 → https://marmarkosabnub.vercel.app/api/v1/auth/google/callback?…&handoff=1` (the hand-off); the callback of the frontend origin answers `#error=identity_failed` — the **exchange with Google was attempted**, so the state was verified and the sign-in now only waits for a real code |
| The upload of a 1×1 PNG | `503 image_service_unavailable` — the truth instead of "try again" |
| The bundle of the frontend in the production | carries the four sentences of the Google sign-in, the sentence of the draft and the sentence of the image service |

### 4.9 The seventh wave (2026-11-26) — the blog of the owner: the hard delete, the amber archive and the way home

The owner asked for five changes in one message:

> *"Modification on Blog: Hard delete button for posts, archieve is a
> yellow button for archieving posts, add button to return to landing
> page, also there is no buttons to return to landing page from admin
> panel add one too also make logo clickable refing to landing page"*

Five concerns, five commits (one concern per commit).

#### The hard delete of a post

The platform had **one** way to remove a post and it was the soft one:
`DELETE /blog/posts/{post_id}` sets the status to `ARCHIVED` — the row
stays, the members do not see it, and the post can be published again.
The owner asked for a button that removes a post **for good**.

The new route `DELETE /blog/posts/{post_id}/permanent` (204) removes:

| What | How |
|---|---|
| The post itself | the row is deleted |
| Its comments and their replies | the schema cascades (`ON DELETE CASCADE`) |
| The likes of the comments | the schema cascades |
| The likes of the post | the schema cascades |
| Its categories (the link table) | the schema cascades |
| The notifications about it | `notifications.delete_about_post()` — a member must not find a notification that points at a post that does not exist any more |

The **first attempt failed exactly as it should fail**: the ORM loaded
the children and tried to **null out** their foreign key before the
database could cascade —

```
sqlalchemy.exc.IntegrityError: NotNullViolationError: null value in column
"post_id" of relation "blog_post_likes" violates not-null constraint
```

The fix is the one the schema already promised: the relationships of
the post now carry `passive_deletes=True`, so the **database** removes
the children in the same statement instead of the ORM loading every
row and then trying to empty the column that must not be empty.

**Who may do it**: the author of the post, an administrator and a
servant (the same rule as the archive, BR-62) — a member gets a `403`
and a post that does not exist gets a `404`.

**What is not deleted**: the **pictures** of the post stay in the
storage of the provider. The platform keeps their **addresses**, not
their identity there, so it cannot delete a file it does not know by
name — the truth is written in the rule (BR-100) instead of a promise
the platform cannot keep.

#### The amber of the archive

The archive and the hard delete wore **the same red** — two very
different things in one colour. The design system had **no yellow** at
all, and the house rule forbids a raw colour in a component.

The palette therefore gained a **brand amber** (`--brand-yellow`, a
light one and a dark one for the deep-navy surfaces) and the buttons a
`warning` variant that carries it. The archive wears the amber, the
hard delete keeps the red.

#### The way home

The blog and the administration had **no way back** to the landing
page: a member who arrived deep in the platform had to guess the
address. Now:

| Where | What |
|---|---|
| The header of the administration | a house button next to the bell and the theme (an anchor, so it can be opened in a new tab) |
| The page of the blog | the back button of the page header, labelled "العودة إلى الصفحة الرئيسية" |
| The footer | the logo is a link to `/` (it was a picture) |
| The administration | the logo of the sidebar is a link to `/` (it was a picture) |

The logo of the **header** was already a link to `/` — the two other
logos now behave like it.

#### The commits of the wave

| The commit | The concern |
|---|---|
| `999f545` | the hard delete of a post removes everything that belongs to it (the backend) |
| `7cf580a` | the format of the relationships of a post |
| `09fc04a` | the amber of the cautious actions (the design system) |
| `5ddfc11` | the hard delete of a post is a button of its own (the frontend) |
| `1268a96` | the way back to the landing page is everywhere |

#### The tests of the wave

| The test | What it proves |
|---|---|
| `test_the_hard_delete_removes_the_post_and_everything_that_belongs_to_it` | the post, its comments and its likes are gone; the administration does not list it any more; the row of the comment is gone in the database |
| `test_the_hard_delete_is_refused_to_a_member_and_to_a_missing_post` | a member gets a 403, an unknown post a 404, and the post survives both |
| "wears the amber on the archive and the red on the hard delete" | the archive carries `bg-brand-yellow`, the hard delete `bg-destructive` |
| "asks before the hard delete of a post" | the confirmation appears and the call goes to `/blog/posts/{id}/permanent` |
| "makes the logo the way back to the landing page" (the footer, the sidebar, the header of the administration) | the logos and the buttons lead to `/` |
| "offers the way back to the landing page" (the blog) | the page of the blog leads to `/` |

---

### The gates of the seventh wave

| The gate | The result |
|---|---|
| The backend suite | **777 passed** (the two new tests of the hard delete among them) |
| The coverage of the backend | **77.97 %** (the floor stays at 77.7 %) |
| ruff + ruff format + mypy | clean (441 files) |
| `alembic check` | *"No new upgrade operations detected"* (the scratch database `marmarkos_probe`, at the head `a7b8c9d0e1f2`) — **no migration is needed**: the hard delete changes no column |
| The contract of the OpenAPI | **4650 cases, 0 failures** (uvicorn on 18099) — the new route answers 204 and the 403/404 of the manager rules |
| The four contract guards | **143 passed** (the routes of the frontend, the schemas, the fields of the DTOs, the catalogue of the rules) |
| The frontend | **83 files / 554 tests** (the four new tests of the wave among them) |
| prettier + eslint + tsc + the build | clean |
| `npm audit --audit-level=high` | **0 vulnerabilities** (the patch of the lock file: the spawner of the linter, the socket of the test browser and the router) |
| `pip-audit` | no known vulnerability |
| The end-to-end journeys | **17 passed** (the 13 of the platform and the 4 of the wave: the hard delete in a real browser and the three ways home) |

---

### 4.10 The eighth wave (2026-11-27) — the pictures of a removed post, and the post that belongs to its author

Three notes from the owner after the seventh wave. Two of them are
changes of the platform; the third one is a **fact** that the wave
verified.

#### The pictures of a removed post go with it

The seventh wave removed the post and left its pictures in the storage
of the provider. The owner closed that door:

> *"post delete: we need to delete images from cloudinary too"*

The platform keeps the **address** of a picture and not its identity
there - that was the reason given in the seventh wave ("the platform
keeps their addresses and not their identity there, so it cannot
delete them"). The eighth wave reads the identity **from the
address**, because the shape of the address that Cloudinary builds is
known:

```
https://res.cloudinary.com/<cloud>/image/upload/v<version>/<folder>/<name>.<format>
                                    └── the identity is what follows
```

| The rule of the removal | Why |
|---|---|
| Only the folders of the blog (`blog-covers`, `blog-images`) are touched | a picture of another site (a hotlinked one) and the **avatar of a member** are not ours to remove |
| A picture that another post still shows **stays** | the removal of one post must not empty the pictures of another one |
| A refusal of the service is written in the log, and the post is gone anyway | the truth of the platform is not the picture of a post that no longer exists - a broken credential must not keep a post alive |
| **The archive keeps its pictures** | the archive can be undone (the post can be published again), so it must keep its face |

The proof in the production: the avatar of the owner of the platform is
still there (`avatars/...`) after the removal of a post ✗ — because the
folder of the avatars is never touched ✓.

#### The post belongs to the one who wrote it

> *"post delete/archieve/editing/...etc is by post owner only, no one
> can change anything only post owner, posts only allowed to post by
> servant/admin this is an old rule keep it"*

The old check was this:

```python
if actor.id != post.author_id and actor.role.name not in (RoleName.ADMIN, RoleName.SERVANT):
    raise ForbiddenError(...)
```

The first condition asked about the author, the second about the role
- and the second one was **always false** (the function above it had
already refused everybody who is not an admin or a servant). The
answer was therefore "yes" for every admin and every servant: the
author of the post did not matter at all.

The rule now asks one question: **are you the one who wrote it?** The
right to *write* a post stays with the servants and the admins
(BR-61, the old rule the owner asked to keep); the right to *change* a
post belongs to its author alone (BR-62).

| The action | Before | Now |
|---|---|---|
| Edit a post | the author, any admin, any servant | the author |
| Publish / schedule a post | the author, any admin, any servant | the author |
| Archive a post | the author, any admin, any servant | the author |
| Remove a post for good | the author, any admin, any servant | the author |
| **Read** a post | the author, any admin, any servant | unchanged - the administration sees every post |
| **Write** a post | the servants and the admins | unchanged (BR-61) |

#### The Cloudinary secret

> *"cloudinary secret solved i changed secret value from vercel env and it's fine now"*

**Verified in the production**: the probe of the upload answers `200`
through the API **and** through the rewrite of the frontend, and the
avatar of the owner of the platform is stored in Cloudinary
(`https://res.cloudinary.com/rkboaxt9/image/upload/v1796163352/avatars/...`).
The blocked item of the seventh wave is closed.

#### The commits of the wave

| The commit | The concern |
|---|---|
| `6c1055e` | the post belongs to the one who wrote it (the backend) |
| `83b06dd` | the pictures of a removed post go with it (the backend) |
| `a40ab72` | the buttons of a post belong to its author (the frontend) |

---

### The gates of the eighth wave

| The gate | The result |
|---|---|
| The backend suite | **786 passed** (the nine new tests of the wave among them: the ownership of every action, the pictures that go with the post, the picture that another post still shows, the identity read from an address) |
| The coverage of the backend | **77.95 %** (the floor stays at 77.7 %) |
| ruff + ruff format + mypy | clean (441 files) |
| `alembic check` | *"No new upgrade operations detected"* - **no migration is needed**: the removal of a picture changes no column |
| The contract of the OpenAPI | **4650 cases, 0 failures** (uvicorn on 18099) - the new route answers 401 without a token, like every other protected route |
| The four contract guards | **143 passed** (BR-62 and BR-100 are in the catalogue) |
| The frontend | **83 files / 556 tests** (the ownership of the buttons and the Arabic sentence of the refusal among them) |
| prettier + eslint + tsc + the build | clean |
| `npm audit --audit-level=high` | **0 vulnerabilities** |
| `pip-audit` | no known vulnerability |
| The end-to-end journeys | **17 passed** (the 13 of the platform and the 4 of the blog) |
| **The Cloudinary upload in the production** | **200** through the API and through the rewrite - the secret of the owner works |

---

---

## 5. How it was verified

```bash
# Backend — all green
cd backend
.venv/bin/ruff check .                      # All checks passed!
.venv/bin/ruff format --check .             # 516 files already formatted
DEBUG=true .venv/bin/mypy app               # Success: no issues found in 412 source files
DEBUG=true APP_ENV=test \
DATABASE_URL='postgresql+asyncpg://marmarkos:marmarkos@127.0.0.1:55432/marmarkos_test' \
  .venv/bin/python -m pytest -q             # 484 passed
.venv/bin/pip-audit --skip-editable         # No known vulnerabilities found
.venv/bin/python scripts/sync_requirements.py --check   # in sync

# Frontend — all green
cd frontend
npm run format:check                        # All matched files use Prettier code style!
npm run lint -- --max-warnings 0            # clean
npx tsc -b --force                          # clean
npm run test:run                            # 310 passed
npm run build                               # built successfully
npm audit --audit-level=high                # found 0 vulnerabilities

# End-to-end — the three journeys of a member (Phase 5.5)
cd frontend
npx playwright test --reporter=list         # 5 passed (18s)
```

The gates of the sixth wave (2026-11-26):

```bash
# Backend
.venv/bin/ruff check app tests             # All checks passed!
.venv/bin/ruff format --check app tests    # 557 files already formatted
.venv/bin/mypy app                         # Success: no issues found in 441 source files
.venv/bin/python -m pytest --cov=app       # 773 passed, coverage 77.98% (floor 77.7)
.venv/bin/alembic check                    # No new upgrade operations detected (the migrated database)
.venv/bin/schemathesis run http://127.0.0.1:18099/openapi.json   # 4388 cases, 0 failures

# Frontend
npm run format:check                       # All matched files use Prettier code style!
npm run lint -- --max-warnings 0           # clean
npx tsc -b --force                         # clean
npx vitest run                             # 82 files, 548 tests passed
npm run build                              # built successfully

# End-to-end
npx playwright test --reporter=list        # 13 passed (58s)
```

The end-to-end run is hermetic: it **rebuilds its own database**
(`marmarkos_e2e`) from the migrations before every run — only a database
whose name says "e2e" is ever dropped, the database of the unit tests is
never touched — seeds what it needs, and refuses any database whose name
does not say "test" or "e2e". The rebuild replaced the cleanup of the
previous run: that cleanup could not delete a servant who had recorded an
attendance (the schema protects that record), so the run died before the
first test.

The OpenAPI contract (Phase 5.6) runs against the real application:

```bash
cd backend
# the application on a port, then:
.venv/bin/schemathesis run http://127.0.0.1:18001/openapi.json   # 3466 cases, 0 failures
```

Additional checks performed:

* The network guard was proven by running the suite with the old `.env` present — **no** outbound call was made (the avatar test now takes the "not configured" branch).
* The concurrency regression test was run **5 times in a row** (5/5 green) and the whole suite was run repeatedly to confirm the flakiness is gone.
* Every changed test was checked to still assert the *intent* (not weakened to pass).
* The N+1 guard was run against pages of 2 and 8 quizzes: the statement count is identical in both cases (the property an N+1 breaks), and the absolute bound is 8 statements for a page of 8.
* The memory-first token was verified in all three modes (`memory`, `session`, `local`) against the real `localStorage`/`sessionStorage` of jsdom, including that a token left by an earlier version is **not** picked up again in the memory mode.
* The cache policy was checked on a real response: the feed carries `private, max-age=30`, `/users/me` and `/notifications` carry `no-store`, and the mechanism can be switched off with one setting.
* The import-cycle guard was proven by the scan itself: it reports the remaining cycle (`auth ↔ users`) and fails on any **new** one.
* The `UnitOfWork` guard was proven by hand: a route that asked for the session and the unit of work at the same time would have been reported.
* The direction guard was proven: a component with `dir="rtl"` is reported with its file and line.
* The rule-catalogue guard was proven: a probe `BR-999` in `app/config.py` made the test fail with the list of the missing identifiers; the probe was removed afterwards.
* The design images were compared after the conversion (the Arabic text of the reference screens stays crisp).
* The end-to-end tests were run **three times in a row** (5/5 green every time) to prove they are not flaky, and the whole suite (484 + 210 + 5) was run together.
* The cascade guard was proven: the attendance relationships (the second victim of bug 8) were left without `passive_deletes` on purpose, the guard failed with the exact relationship named, and the fix was applied.
* The built-bundle guard was proven: the test reads `dist/**/*.js` and fails when the absolute URL of the development host appears in the bundle.

---

## 6. What is still open

### 6.1 Blocked — needs a human with provider access

| Item | Why it cannot be automated |
|---|---|
| **Rotate every production secret** (Neon, JWT ×2, attendance-PIN pepper, cron, Google OAuth, Cloudinary, Gmail, Brevo, Telegram) | Requires console access to each provider. Recipe R-01 in the audit report lists the rotation order and the blast radius of each secret |
| **Empty `backend/.env`** | Must happen *after* the rotation, otherwise the application stops working |

> Until this is done, the credentials on disk are still valid. This remains the **single highest-risk open item**.

### 6.2 Next phases (the plan is ready, the work is not started)

| Phase | Content | Size |
|---|---|---|
| ~~**Phase 4.4**~~ | ~~The guard of the current member~~ — **done**: the guard lives with the member (`users/presentation/dependencies.py`), the old path re-exports the very same objects, and the graph of the modules is **acyclic** (the guard test fails on any new cycle). | — |
| ~~**Phase 5.4**~~ | ~~The frontend coverage~~ — **done**: **72.10 % statements** (328 unit tests in 56 files), the target of the plan, and then the contract (Phase 5.11). What is left is the scanner of the QR code (the camera cannot be simulated in jsdom) and a few panels of the administration — the floor only goes up, one step at a time. | — |
| ~~**Phase 5.5**~~ | ~~The E2E golden paths with Playwright~~ — **done**: three journeys, five tests, all green, and they run in the pipeline (`.github/workflows/e2e-ci.yml`). | — |
| ~~**Phase 3.1**~~ | ~~The end of the deprecation window of the analytics~~ — **done**: the history shows that the legacy `?year=&month=` never left this machine (it was a local commit that was never pushed), so it was removed without a window. The frontend only ever sends `month=YYYY-MM`. | — |

### 6.3 Deliberately deferred (with reasons)

| Item | Reason |
|---|---|
| Memory-first access token (SEC-004) | **Done in Phase 3** behind `VITE_AUTH_PERSISTENCE`. The staged rollout is still open: watch the sign-in rate after the deployment; `VITE_AUTH_PERSISTENCE=local` rolls it back without a code change |
| Domain-port rework (ARCH-005) | Large, type-level refactor; the shared kernel and the read-model port are done, the rest is item 4.4 above |
| ~~Removing the legacy `?year=&month=` of the analytics (3.1)~~ | **Done**: the git history proved the shape was never published (a local commit, 72 commits ahead of `origin/main`), so the legacy branch was removed without a window. The endpoints answer 422 for it now. |
| `/metrics` as a Prometheus scrape target | The endpoint exists and speaks the exposition format; the scrape config and the alerting rules belong with the deployment |
| Re-hashing the legacy token rows in bulk | Not needed: every legacy token is single-use and is replaced by a v2 one when it is redeemed, so the old format disappears on its own |
| Rewriting the history to drop the 52 MB of PNG | It touches every clone of the repository and has to be done by everybody at the same time. The working tree is already 4.5 MB; the decision belongs to the team |
| Renumbering the business rules per platform | It would touch about 300 docstrings and the phase plans. The catalogue (`docs/business-rules.md`) makes the rules readable today; the renumbering deserves its own review |

---

## 7. Recommended next session

0. **The plan of `TODO.md`** — `docs/PRODUCT_PLAN_TODO.md` turns the seven
   points of the owner into **19 phases** with their requirements, their
   tasks and their acceptance. The work starts with the decisions of §12 of
   that document (the nine questions that change what is built); the first
   phase that needs no decision is the gallery (one hour) and the shared
   header of the way back (half a day).
1. **Phase 5.4 (the last inches)** — the scanner of the QR code, the panels of the administration, the mobile lists. The floor only goes up (72 % → …).
2. **The next journeys of the end-to-end run** — the verse of the day, the points of a member, the blog, the profile, the notifications. The three journeys that exist found **five** defects that 588 unit tests never saw, and the render tests found **thirteen** more. The stack is ready; each journey is half a day.
3. **Deployment watch** — after the memory-first token ships, watch the sign-in rate and the 401 rate for a week; `VITE_AUTH_PERSISTENCE=local` is the one-line rollback.
4. **The secret rotation** — the only item that cannot be done from the repository; it needs the console of every provider. The owner decides **when**; the recipe R-01 says in which order.
5. **The history of the repository** — 52 MB of PNGs are still in the history; the working tree is 4.5 MB. The decision belongs to the team.

> Rule for every follow-up PR: **one concern per PR**, behaviour-preserving, with the test that proves it. The pipeline is green now — the cheapest way to keep it that way is to never merge a red branch again.
