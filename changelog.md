# Changelog — انرژی‌پرداز (Electricity Retail Platform)

> **Living document.** This file records what the project owner asked for, what was built, and the product/technical specifications.  
> **Maintenance rule:** every time code or behavior in this repository changes, update this file in the same change (new dated entry under [Unreleased] or a dated release section). Do not leave the changelog stale.

---

## How to update this file

1. When you start a new piece of work, add a short bullet under `[Unreleased]` describing the intent.
2. When the work ships (commit), move those bullets into a dated section (`## YYYY-MM-DD — short title`) with:
   - **Requested** — what the owner asked for
   - **Done** — what was implemented
   - **How to verify** — brief test steps (URLs, accounts, buttons)
   - **Files / modules** — high-level areas touched
3. Keep language clear enough for a non-developer owner (plain Persian or English is fine; this file uses English for technical accuracy with Persian UI labels where relevant).
4. Never delete historical sections — only append.

---

## Project identity

| Item | Value |
|---|---|
| Product name (UI) | انرژی‌پرداز |
| Domain | Electricity retail for industrial/corporate customers in Iran |
| Power sourcing (business context) | Iran Energy Exchange + bilateral contracts |
| Spec source of truth | `rules/electricity-platform-spec.md` |
| Owner working style rules | `rules/CURSOR_RULES.md` |
| Repo layout | Modular monolith: `backend/` (FastAPI) + `frontend/` (Next.js) + `docker-compose.yml` |

### What the owner wanted (overall)

A full digital self-service platform so industrial customers can:

1. Sign up / log in (SMS OTP + username/password)
2. Manage electricity bills (“قبض‌های من”)
3. Buy electricity quickly with time-of-use pricing (“خرید برق”)
4. Use a wallet, invoices, and payment history
5. Open support tickets
6. Receive notifications (including promotional broadcasts)
7. Admins/staff run a separate back office (users, departments, tickets, finance, pricing, reports, notification campaigns)

**Non-negotiables from the owner/spec:**

- Financial accuracy: money as `Decimal` / `NUMERIC` — never `float`
- Stateless API (JWT) so the system can scale by adding instances later
- Heavy work (bulk sends, future PDF/optimizer) via Celery + Redis, not blocking HTTP
- Pricing editable by admin (config table), not hardcoded forever
- RBAC enforced on the server, not only by hiding menu items
- Phase 1 lean; Phase 2 services (bill PDF extraction, purchase optimizer) only as interfaces + mocks for now
- Owner is **not** a software developer — explanations and test steps must be concrete

---

## Specifications snapshot (Phase 1)

### Technology stack

| Layer | Choice |
|---|---|
| Backend | Python 3.11+, FastAPI, SQLAlchemy 2, Alembic |
| Database | PostgreSQL 15+ |
| Cache / queue | Redis + Celery (worker + beat) |
| Frontend | Next.js 14 (App Router), TypeScript, Tailwind CSS |
| Auth | JWT access + refresh + SMS OTP (mock SMS in Phase 1) |
| Money | Python `Decimal`, Postgres `NUMERIC` |
| Containers | Docker Compose (`backend`, `frontend`, `postgres`, `redis`, `celery_worker`, `celery_beat`) |
| API docs | Swagger at `http://localhost:8000/docs` |
| UI | RTL Persian, IRANSans, shared design system (purple/lilac palette) |

### Roles (RBAC)

| Role | App surface |
|---|---|
| `customer`, `org_staff`, `org_approver` | Customer app (`/dashboard`, bills, purchase, wallet, …) |
| `support_agent` | Staff app — tickets (department-scoped) |
| `dept_admin` | Staff app — tickets, reports, notification campaigns |
| `super_admin` | Full staff app — users, departments, finance, pricing, settings, campaigns, … |

Customer and staff experiences are **fully separated** (different nav, different home after login). Staff visiting customer URLs are redirected to `/admin`.

### Phase 1 modules (built)

| Module | Backend | Frontend |
|---|---|---|
| Auth | OTP request/verify, login, refresh, logout, forgot/reset password | `/login`, `/forgot-password`, `/reset-password`, `/set-password` |
| Users / profile | `GET/PATCH /users/me`, password set, `marketing_opt_in` preferences | Profile fields via auth flows; `/notification-settings` |
| Dashboard | Summary KPIs, consumption & payment history | `/dashboard` |
| Bills | CRUD user-owned bills | `/bills` |
| Purchase | Quote + orders + mock pay confirm, TOU pricing from `pricing_config` | `/purchase` |
| Wallet | Balance, deposit, withdraw (mock gateway), admin approve/reject withdraw | `/wallet` |
| Invoices | Proforma + PDF | `/invoices` |
| Transactions | Payment transaction list/filters | `/transactions` |
| Tickets / departments | Tickets + messages + SLA; admin assign/status | `/support`, `/support/[id]`, `/admin/tickets`, `/admin/departments` |
| Admin | Users, finance, pricing config, sales/support reports + Excel/PDF export, settings | `/admin/*` |
| Notifications | Per-user inbox, mark read; auto triggers (OTP, payment, ticket, …) | Bell in customer top nav |
| Notification campaigns | Admin broadcasts via Celery; channels `in_app` / `push` / `sms`; opt-out for promotional only | `/admin/notifications/campaigns` |

### Phase 2 (hooks only — not productized yet)

- Bill PDF extraction service (interface + mock)
- Purchase optimization recommender (interface + mock)
- Multi-user organization accounts UI
- Second payment gateway / SMS provider failover
- Kubernetes / heavy infra scale-out

### Local URLs

| Service | URL |
|---|---|
| Frontend | `http://localhost:3000` |
| Backend API / Swagger | `http://localhost:8000` / `http://localhost:8000/docs` |
| Design preview | `http://localhost:3000/design-preview` |

### Known test accounts (dev)

| Username | Password | Role |
|---|---|---|
| `testuser1` | `SuperSecret123` | customer |
| `adminuser1` | `AdminSecret123` | super_admin |
| `deptadmin1` | `DeptSecret123` | dept_admin |
| `supportagent1` | `AgentSecret123` | support_agent |

---

## [Unreleased]

_Nothing pending in this file yet. Add new work here first._

---

## 2026-09-10 — Frontend: credit purchase submits a credit request

**Requested:** Confirming «خرید اعتباری» must call `POST /purchase/credit-requests` instead of creating an order and redirecting to the payment gateway.

**Done:**
- Cash confirm still uses `createOrder` → `payOrder` → redirect.
- Credit confirm calls `createCreditRequest` with kWh and period fields, then shows a success message and resets the kWh/quote form. No payment, no gateway redirect.
- Button labels: «تأیید و ادامه خرید» vs «ثبت درخواست اعتبار».

**How to verify:** Get a quote, choose خرید اعتباری, submit. Success message appears; no redirect. Cash path still goes to the gateway.

**Files / modules:** `frontend/app/purchase/page.tsx`, `frontend/lib/api.ts`

---

## 2026-09-10 — Purchase continue-payment and cancel in order history

**Requested:** Connect «ادامه پرداخت» and «ثبت ناموفق و کنسل کردن عملیات» to the current purchase workflow without changing pricing or payment architecture.

**Done:**
- `POST /purchase/orders/{id}/continue-payment` resumes the latest pending PaymentTransaction (no new row).
- `POST /purchase/orders/{id}/cancel` cancels draft/pending_payment/failed orders without touching transactions; paid stays paid.
- `/purchase` history: continue for draft/failed/pending; cancel for pending; no actions for paid/cancelled. Mock confirm stays DEV-only.

**How to verify:** Create order and pay → history «ادامه پرداخت» redirects with the same gateway URL. Cancel sets «لغو‌شده» and hides pay. Paid orders show no pay/cancel.

**Files / modules:** `backend/app/modules/purchase/router.py`, `frontend/app/purchase/page.tsx`, `frontend/lib/api.ts`, `backend/tests/test_purchase_endpoints.py`

---

## Chronological delivery log

### 2025–2026 — Phase 0: scaffolding

**Requested:** Start the Electricity Platform from the specification: runnable backend + frontend + Docker Compose.

**Done:**
- FastAPI backend skeleton, Postgres, Redis, Alembic
- Next.js frontend skeleton
- `docker-compose.yml` wiring services together
- Spec and owner rules checked into `rules/`

**Commit:** `dfe2092` Phase 0 scaffolding; `e9d91af` docs (spec + rules)

---

### Auth module

**Requested:** SMS OTP and username/password login with JWT.

**Done:**
- `POST /auth/otp/request`, `/auth/otp/verify`, `/auth/login`, refresh, logout
- Forgot / reset password flows
- Mock SMS provider (codes visible in logs / notifications in dev)
- Frontend auth pages restyled with the shared design system

**Commits:** `bcbff4c`, `9c458ad`, `386274c`, `604469b` (contrast fix for Tailwind text colors)

---

### Users / profile

**Requested:** Profile after OTP; username/password setup; editable profile fields.

**Done:**
- `GET/PATCH /users/me`, `POST /users/me/password`
- Later: `PATCH /users/me/notification-preferences` (`marketing_opt_in`)

**Commits:** `9c458ad`, campaign-related preference work in `563a05f`

---

### Bills

**Requested:** “My Bills” — store subscription/meter labels the user owns.

**Done:** CRUD `GET/POST/PATCH/DELETE /bills` + `/bills` UI

**Commits:** `ce94826`, `74c79d8`

---

### Purchase (quick electricity buy)

**Requested:** Real pricing logic (off-peak / mid-peak / peak), quote, order, payment.

**Done:**
- Config-driven rates in `pricing_config`
- `POST /purchase/quote`, order create/list, mock pay + mock confirm
- Frontend `/purchase` with live total/breakdown

**Commits:** `1d9399e`, `74c79d8`

---

### Wallet

**Requested:** Deposit/withdraw with mock gateway; balance history.

**Done:** Wallet endpoints + mock callback; frontend `/wallet`; admin withdrawal approve/reject under finance

**Commits:** `ec0154f`, `f92072c`, admin finance in `6445302` / `e35d241`

---

### Invoices

**Requested:** Proforma invoices and PDF download.

**Done:** Create proforma, list invoices, PDF blob endpoint; `/invoices` UI

**Commits:** `0290522`, `f92072c`

---

### Transactions

**Requested:** Payment transaction audit trail with filters.

**Done:** `GET /transactions` (+ admin list); `/transactions` UI

**Commits:** `9d80506`, `f92072c`

---

### Support tickets & departments

**Requested:** User tickets with status/priority; admin departments; assign and reply threads.

**Done:**
- User: list/create tickets, detail + messages
- Admin: departments CRUD, ticket assign/status/priority, department-scoped access for agents
- Frontend `/support`, `/support/[id]`, `/admin/tickets`, `/admin/departments`

**Commits:** `37f8229`, `9f552fd`, `e35d241`, RBAC refinements in `f1f1eb1`

---

### Admin panel (back office)

**Requested:** Separate staff experience for users, departments, tickets, finance, pricing, reports — not the same menu as customers.

**Done:**
- Backend admin aggregations, pricing PATCH, sales/support reports + export
- Frontend pages under `/admin/*`
- Full customer vs staff shell split (dark staff sidebar, role-gated nav, redirects)
- Admin dashboard + system settings page

**Commits:** `6445302`, `72e6ddd`, `e35d241`, `f1f1eb1`

---

### Design system

**Requested:** Consistent branded UI (colors, IRANSans, RTL, shared components).

**Done:**
- Tailwind theme tokens, Logo, Card/Button/Input/Badge/Tabs/KpiCard, AppShell/Navbar/Sidebar
- `/design-preview` showcase
- Fix for Tailwind-merge dropping text color classes on custom font-size utilities

**Commits:** `52afdde`, `604469b`

---

### Dashboard

**Requested:** Customer home with KPIs and charts (inspired by provided mockups).

**Done:** Backend summary + history endpoints; `/dashboard` with Recharts, Persian formatting, auth guard

**Commit:** `51848ba`

---

### Notifications (inbox)

**Requested:** Notification center; mark as read; automatic sends on OTP/payment/ticket events.

**Done:**
- `GET /notifications`, `PATCH /notifications/{id}/read`
- Triggers from auth, wallet, purchase, tickets, admin withdrawal approval

**Commit:** `6f32a59`

---

### Notification campaigns (admin broadcasts)

**Requested (backend):** Admins send proactive notifications (discounts, packages) with targeting, scheduling, Celery fan-out, marketing opt-out for promotional only, expiry on CTAs.

**Done:**
- Table `notification_campaigns`; `campaign_id` / `read_at` on notifications; `marketing_opt_in` on users
- Admin APIs: create, list+stats, detail, preview, send, delete (draft/scheduled only)
- Celery `send_campaign` + beat dispatch for due scheduled campaigns
- Opt-out: promotional skipped when `marketing_opt_in=false`; transactional & announcement always delivered
- Image upload for campaign banners (`POST .../upload-image`, static `/uploads`)
- Tests for targeting, opt-out, expiry, upload, rich campaign summary on `GET /notifications`

**Commit:** `563a05f` (+ upload/enrichment pieces finalized with campaigns UI)

---

### Customer notification bell + settings

**Requested:** Bell in customer top nav; unread badge; category accents; rich image+CTA cards; expired greyed CTA; mark read; settings page for promotional opt-out (security/payment always on).

**Done:**
- `NotificationBell` mounted in customer `AppShell` only
- Shared `NotificationCard` for bell + admin preview
- `/notification-settings` with Switch for `marketing_opt_in`
- Nested `campaign` summary on notification API for rich rendering

**Commit:** `471dd58`

---

### Admin campaigns UI

**Requested:** `/admin/notifications/campaigns` — list with stats, create form (image, CTA page picker not raw URL, channels, target all/role/user, schedule, expiry), preview, send with “~N users” confirmation, delete drafts/scheduled. Safe testing without spamming all customers.

**Done:**
- Full admin page + `CampaignForm` (default target: single user; “انتخاب خودم”; warn on all-users)
- Live client preview + API preview modal
- Send/delete confirmation modals
- Nav item «کمپین‌های اطلاع‌رسانی» for `dept_admin` / `super_admin`
- Compose `reload-dir app` so banner uploads do not restart the API (avoids unstyled login page)

**Commit:** `d8c8b18`

---

### 2026-08-07 — Real Kavenegar SMS integration

**Requested:** Replace the mock SMS sender with a real integration to Kavenegar (owner now has a real account with free trial credit). Read the API key from `SMS_API_KEY` (never hardcode it); keep the mock sender available via `SMS_PROVIDER=mock` vs `SMS_PROVIDER=kavenegar` so the owner can switch back anytime without touching code; handle/log Kavenegar failures (insufficient credit, invalid number, network errors, ...) gracefully instead of crashing the OTP request; show exact test steps and warn clearly before any step that spends real (trial) SMS credit.

**Done:**
- New `KavenegarSmsProvider` (`backend/app/modules/integrations/sms_provider/kavenegar.py`) calls Kavenegar's `GET /v1/{API-KEY}/sms/send.json` REST endpoint directly via `httpx` (no extra SDK dependency). Reads `SMS_API_KEY` from settings/env only.
- `get_sms_provider()` (`.../sms_provider/__init__.py`) now branches on `SMS_PROVIDER`: `"kavenegar"` → real provider, anything else (empty/`"mock"`/unrecognized) → the existing `MockSmsProvider`, with a warning logged for unrecognized values. No call site elsewhere in the app changed.
- Kavenegar's own `return.status` error codes (401 bad key, 411 invalid phone, 418 insufficient credit, etc.) are mapped to log messages and raise a new `SmsSendError`; the *specific* business reason is only ever logged server-side, never shown to the end user (avoids leaking "insufficient credit"-type details).
- `auth/router.py`'s `POST /auth/otp/request` (the one call site that sends SMS directly, for brand-new phone numbers with no `users` row yet) now catches `SmsSendError` and returns a friendly `502` with a generic message instead of a raw crash. The existing `send_notification()` path (used for everyone else — existing-user OTP, password reset, payment/ticket notifications) already caught broad exceptions and marks the notification `"failed"`, so it needed no change.
- Added the friendly message's Persian translation to `frontend/lib/errors.ts`.
- New `backend/tests/test_sms_provider.py`: factory switching (mock/kavenegar/unknown), success, missing API key, Kavenegar error status, network error, and the `POST /auth/otp/request` 502 path — all using a monkeypatched `httpx.get` (no real network calls, no real credit spent by the test suite). Full suite: 187/187 passing.

**How to verify (no real SMS sent by this step):**
```
docker compose exec backend pytest tests/test_sms_provider.py -v
```

**How to test for real (spends real trial credit — see warning given to the owner in chat):**
1. Confirm `.env` has `SMS_PROVIDER=kavenegar` and a real `SMS_API_KEY` (already set by the owner).
2. Restart the backend so it picks up `.env`: `docker compose restart backend`.
3. Either open `http://localhost:3000/login` and request an OTP with your **own** real phone number, or call the API directly:
   ```powershell
   Invoke-RestMethod -Uri http://localhost:8000/auth/otp/request -Method Post -ContentType "application/json" -Body '{"phone_number": "+989XXXXXXXXX"}'
   ```
4. Check `docker compose logs backend --tail 20` for `Sent SMS via Kavenegar to ...` (success) or `Kavenegar send failed ...` (with the specific reason, e.g. insufficient credit / invalid sender line).
5. The real SMS should arrive on the phone within a few seconds; use the code to call `/auth/otp/verify` (or the login page) as normal.

**Files / modules:** `backend/app/modules/integrations/sms_provider/{kavenegar.py,__init__.py}`, `backend/app/modules/auth/router.py`, `backend/tests/test_sms_provider.py`, `frontend/lib/errors.ts`.

---

### 2026-08-07 — Kavenegar: required sender line + fail-fast startup check

**Requested:** The very first live test failed with Kavenegar's `412: sender line number is not valid`, because the send request never included a `sender` parameter at all. Owner added the correct line to `.env` as `SMS_SENDER_LINE`. Asked to: (1) send that `sender` param, read from `SMS_SENDER_LINE`, never hardcoded; (2) make a missing/empty `SMS_SENDER_LINE` (while `SMS_PROVIDER=kavenegar`) fail loudly at process **startup**, not silently the next time a user tries to log in; (3) add a mocked test proving `sender` is included; (4) show how to re-test for real.

**Done:**
- `Settings.SMS_SENDER_LINE` added (`backend/app/core/config.py`); documented in `.env.example` alongside `SMS_PROVIDER`/`SMS_API_KEY`.
- `KavenegarSmsProvider.send_sms()` now always includes `sender: settings.SMS_SENDER_LINE` in the Kavenegar request params.
- New `validate_kavenegar_config()` (`.../sms_provider/kavenegar.py`) raises `SmsConfigError` (a subclass of `SmsSendError`, so existing catch sites need no changes) naming every missing/empty required var (`SMS_API_KEY`, `SMS_SENDER_LINE`) by name.
- New `validate_sms_provider_config()` (`.../sms_provider/__init__.py`) — a no-op for mock mode, calls the Kavenegar check only when `SMS_PROVIDER=kavenegar` is actually selected.
- Called eagerly at **process startup**, before the app/Celery objects are even built, in both `backend/app/main.py` (API process) and `backend/app/core/celery_app.py` (worker + beat processes, since they're the ones that actually call `send_sms` for most notifications) — a misconfigured container now refuses to start at all, with the exact missing variable name in the crash log, instead of only failing on a real user's login attempt. Verified live: temporarily missing `SMS_SENDER_LINE` crashed `pytest`'s app import with `SmsConfigError: ... SMS_SENDER_LINE`; restoring it and recreating the containers fixed it.
- 5 new tests in `backend/tests/test_sms_provider.py` (missing-sender-line send failure, missing-vars-by-name message, startup-validator no-op for mock, startup-validator raises for kavenegar, and `sender` param present on a successful send) — full suite: 192/192 passing.

**How to verify (no real SMS sent by this step):**
```
docker compose exec backend pytest tests/test_sms_provider.py -v
```

**How to test for real (spends real trial credit):**
1. `.env` already has `SMS_PROVIDER=kavenegar`, `SMS_API_KEY`, and now `SMS_SENDER_LINE` set.
2. Recreate (not just restart) the backend/Celery containers so they pick up the `.env` change: `docker compose up -d --force-recreate backend celery_worker celery_beat`.
3. Open `http://localhost:3000/login` and request an OTP with your **own** real phone number (or the `Invoke-RestMethod`/`curl` call from the previous entry).
4. Check `docker compose logs backend --tail 20` for `Sent SMS via Kavenegar to ...`. The real SMS should now arrive since the sender line is included.

**Files / modules:** `backend/app/core/config.py`, `backend/app/modules/integrations/sms_provider/{kavenegar.py,__init__.py}`, `backend/app/main.py`, `backend/app/core/celery_app.py`, `backend/tests/test_sms_provider.py`, `.env.example`.

---

### 2026-08-07 — OTP code shortened to 5 digits + official branded SMS text

**Requested:** (1) Change the OTP code from its old length to exactly 5 digits everywhere it's generated/validated/displayed (backend generation, verify endpoint, frontend input hints, DB/Redis storage, existing tests). (2) Replace the OTP SMS text with this exact branded template (line breaks preserved, `#####` = the 5-digit code):
```
انرژی پرداز
کد ورود به سامانه: #####
code: #####
EnergyPardaz.com
```
as one named, centralized template (not inline text repeated in multiple places), with a Persian comment marking it as the official branded format. Mandatory verification: run automated tests and show results; then walk through a real send with the owner's own phone number, checking the backend log line and the actual SMS content.

**Done:**
- `OTP_LENGTH` in `backend/app/modules/auth/otp.py` changed from `6` to `5` — this is the single source of truth for code generation (`generate_and_store_otp`), so both login OTP and password-reset OTP are now 5 digits automatically (no separate length constant existed for either). Codes were never stored in Postgres or as plain text in Redis (only a SHA-256 hash, itself fixed-length) — no DB/Redis schema change needed.
- `POST /auth/otp/verify` and `POST /auth/password/reset` needed no code changes — `verify_otp()` just compares a hash of whatever string it's given, so it already worked with any length; only the *generator* needed to change.
- New `backend/app/modules/auth/sms_templates.py` — `build_otp_login_message(code)` is now the single place the branded text lives, with a Persian comment marking it as the official format not to change without approval. `router.py`'s `POST /auth/otp/request` now calls this instead of building an inline f-string.
- Frontend OTP input placeholders ("کد ۶ رقمی") updated to "کد ۵ رقمی" on `/login` and `/forgot-password` — neither page had a hard `maxLength`/length validator to begin with, so no functional change was needed there, only the hint text.
- **Left password-reset SMS text as-is (still the older English wording)** — the owner's branded template text explicitly says "کد ورود به سامانه" (login code), so applying it verbatim to the password-reset flow would be semantically wrong; ask if a matching branded password-reset template is wanted next.
- Updated `backend/tests/conftest.py`'s `_CODE_RE` (used by `CapturingSmsProvider.last_code()`) from `\d{6}` to `\d{5}`, and `test_auth.py`'s length assertion/wrong-code fixtures from 6 to 5 digits.
- New `backend/tests/test_otp.py`: `OTP_LENGTH == 5`, 50 generated codes are always exactly 5 digits, a forced leading-zero code (`"00000"`) still verifies correctly (proves no digit gets silently trimmed), and the branded template renders byte-for-byte as specified.
- New test in `test_sms_provider.py` proving the multi-line branded message survives all the way to the real `httpx` request unchanged, and that building the actual request URL correctly percent-encodes the newlines (`%0A`) instead of dropping them.
- **Full suite: 197/197 passing** (see verification output in chat).

**How to verify (no real SMS sent by this step):**
```
docker compose exec backend pytest tests/test_otp.py tests/test_auth.py tests/test_sms_provider.py -v
docker compose exec backend pytest -q   # full suite: 197 passed
```

**How to test for real (spends real trial credit):**
1. Open `http://localhost:3000/login` and request an OTP with your **own** real phone number (or the `Invoke-RestMethod` call from earlier entries).
2. Check `docker compose logs backend --tail 20` for `Sent SMS via Kavenegar to ...`.
3. Confirm the actual SMS received matches the template exactly, with a 5-digit code in both the Persian and English lines.

**Files / modules:** `backend/app/modules/auth/{otp.py,router.py,sms_templates.py}`, `backend/tests/{conftest.py,test_auth.py,test_otp.py,test_sms_provider.py}`, `frontend/app/(auth)/{login,forgot-password}/page.tsx`.

---

### 2026-08-10 — Zarinpal step 1: sandbox config setup

**Requested:** Config-only first step of a 5-step real Zarinpal integration: generate a `PAYMENT_GATEWAY_MERCHANT_ID` (a random 36-char UUID, safe for Zarinpal's sandbox, which doesn't validate it against a real account), set `PAYMENT_GATEWAY_MODE=sandbox` in `.env`, and add a small config helper resolving Zarinpal's sandbox (`https://sandbox.zarinpal.com`) vs production (`https://api.zarinpal.com`) base URLs — no payment request/verify logic yet. A tiny test confirming sandbox-mode resolution, then commit and stop.

**Done:**
- `.env` already had a generated `PAYMENT_GATEWAY_MERCHANT_ID` and `PAYMENT_GATEWAY_MODE=sandbox` set (from an earlier interrupted session — see the owner's new "Unstable Connection" rule below); this step formalizes and commits the actual config-resolution code around them.
- New `backend/app/modules/integrations/payment_gateway/config.py` — `resolve_zarinpal_urls(mode=None)` returns a `ZarinpalUrls(request_url, verify_url, startpay_base_url)` for `"sandbox"`/`"production"` (raises `ValueError` on anything else, so a typo'd `PAYMENT_GATEWAY_MODE` is caught immediately), plus `get_zarinpal_mode()`/`get_zarinpal_merchant_id()` helpers reading straight from `settings`. Zero HTTP calls in this file.
- `Settings` (`backend/app/core/config.py`) gained `PAYMENT_GATEWAY_MERCHANT_ID` and `PAYMENT_GATEWAY_MODE` (default `"sandbox"`); `.env.example` documents both plus the existing `PAYMENT_GATEWAY` switch.
- New `backend/app/modules/integrations/payment_gateway/config.py` rule addition to `rules/CURSOR_RULES.md`: since the owner's internet connection is unstable and can drop mid-task, big features must now be built and **committed** in small, independently-working steps instead of one long uncommitted session — this Zarinpal integration is being run exactly that way (5 small steps, one commit each).
- New `backend/tests/test_payment_gateway_config.py` — 6 tests: sandbox mode resolves to sandbox URLs, production mode resolves to production URLs (including the StartPay-is-a-different-subdomain quirk), mode matching is case-insensitive, an invalid mode raises `ValueError`, missing mode defaults to `"sandbox"`, and the merchant ID getter trims whitespace.

**How to verify:**
```
docker compose exec backend pytest tests/test_payment_gateway_config.py -v
```
All 6 pass. No real network calls, no SMS/payment credit used.

**Files / modules:** `backend/app/modules/integrations/payment_gateway/config.py`, `backend/app/core/config.py`, `.env.example`, `backend/tests/test_payment_gateway_config.py`, `rules/CURSOR_RULES.md`.

---

### 2026-08-10 — Zarinpal step 2: payment request creation for wallet deposit

**Requested:** Using step 1's config helper, call Zarinpal's real sandbox request endpoint for the **wallet deposit** flow only (`POST /wallet/deposit`) — get an `authority`, store it on the pending `wallet_transaction`, and return the real Zarinpal `StartPay` redirect URL. Purchase orders explicitly left for a later step; callback/verify explicitly left for a later step. A mocked test proving the request/response wiring, then a Swagger walkthrough, then commit and stop.

**Done:**
- New `backend/app/modules/integrations/payment_gateway/zarinpal.py` — `ZarinpalPaymentGateway.create_payment_redirect()` calls `POST {request_url}` (from step 1's `resolve_zarinpal_urls()`) with `merchant_id`, `amount` (Toman, Zarinpal's `"IRT"` currency — no Rial conversion needed), `description`, and a `callback_url` built from `FRONTEND_BASE_URL` + a caller-supplied `callback_path`; on success (`code == 100`) returns `(f"{startpay_base_url}/{authority}", authority)`. On any failure (network error, non-JSON response, or a Zarinpal-reported rejection) it logs the real reason and raises `PaymentGatewayError`/`PaymentConfigError` — never a raw crash. `verify_payment()` is implemented too (needed to satisfy the shared interface cleanly) but **is not called from anywhere yet** — that's step 3.
- `get_payment_gateway()` (`.../payment_gateway/__init__.py`) now actually returns `ZarinpalPaymentGateway()` when `PAYMENT_GATEWAY=zarinpal` (previously always returned the mock, regardless of the setting) — an unrecognized value logs a warning and falls back to mock rather than crashing. New `validate_payment_gateway_config()`, called eagerly at startup in `main.py`/`celery_app.py` (same fail-fast pattern as Kavenegar SMS), refuses to start if `PAYMENT_GATEWAY=zarinpal` is selected but `PAYMENT_GATEWAY_MERCHANT_ID` is missing.
- **Found and fixed a real bug while wiring this up:** the shared `PaymentGateway` interface (`base.py`) had already been extended with a required `callback_path` keyword argument (needed so Zarinpal knows where to send the user's browser back), but neither `wallet/router.py`'s `POST /wallet/deposit` nor `purchase/router.py`'s `POST /purchase/orders/{id}/pay` had been updated to pass it — every deposit and every order-pay call was crashing with `TypeError: missing 1 required keyword-only argument: 'callback_path'` even under the mock gateway. Fixed both call sites (purchase just gets a minimal fix to stop the crash — its real Zarinpal wiring is a later, separate step). `MockPaymentGateway` was updated to match the new interface shape too.
- `POST /wallet/deposit` now catches `PaymentGatewayError`/`PaymentConfigError` and returns a friendly `502` ("Unable to start the payment...") instead of a raw `500` — same pattern as the Kavenegar OTP-send error handling — with a matching Persian translation added to `frontend/lib/errors.ts`.
- **Test-suite safety net:** `.env` now has `PAYMENT_GATEWAY=zarinpal` for real manual testing, which would otherwise make every wallet/purchase test in the suite hit the real Zarinpal sandbox over the network. Added an autouse `_default_payment_gateway_is_mock` fixture in `conftest.py` that forces the mock gateway for every test by default; only the new Zarinpal-specific tests explicitly opt back into `zarinpal` mode and mock the outgoing `httpx.post` call themselves.
- New `backend/tests/test_zarinpal_payment_gateway.py` — mocks `httpx.post` and confirms `POST /wallet/deposit` sends the correct merchant ID/amount/currency to the real sandbox request URL, stores the returned authority as `gateway_ref` on the transaction, and returns the exact `https://sandbox.zarinpal.com/pg/StartPay/{authority}` redirect URL; a second test confirms a Zarinpal-side rejection surfaces as a `502`, not a crash.
- **Full suite: 205/205 passing**, including the 3 wallet tests that had been silently broken by the `callback_path` bug above.

**How to verify (no real credit spent — the HTTP call is mocked):**
```
docker compose exec backend pytest tests/test_payment_gateway_config.py tests/test_zarinpal_payment_gateway.py tests/test_wallet_endpoints.py -v
docker compose exec backend pytest -q   # full suite: 205 passed
```

**How to manually confirm a real sandbox redirect URL in Swagger (no real card/money involved — Zarinpal's sandbox always "succeeds" with fake payments):**
1. `.env` already has `PAYMENT_GATEWAY=zarinpal`, `PAYMENT_GATEWAY_MODE=sandbox`, and a `PAYMENT_GATEWAY_MERCHANT_ID` set — recreate the backend so it picks them up: `docker compose up -d --force-recreate backend`.
2. Open `http://localhost:8000/docs`, log in via `POST /auth/otp/request` + `POST /auth/otp/verify` with a test phone number, then click **Authorize** and paste the `access_token`.
3. Call `POST /wallet/deposit` with e.g. `{"amount": "50000"}`.
4. The response's `redirect_url` should look like `https://sandbox.zarinpal.com/pg/StartPay/<a long authority string>` — that's a real Zarinpal sandbox authority, not a fake mock one. You don't need to open it yet (that's for a later step once the callback page exists).

**Files / modules:** `backend/app/modules/integrations/payment_gateway/{zarinpal.py,__init__.py,base.py,mock.py}`, `backend/app/modules/wallet/router.py`, `backend/app/modules/purchase/router.py`, `backend/app/{main.py,core/celery_app.py}`, `backend/tests/{conftest.py,test_zarinpal_payment_gateway.py}`, `frontend/lib/errors.ts`.

---

### 2026-08-10 — Fix: missing frontend payment callback page (404 after real Zarinpal payment)

**Requested:** After a real Zarinpal sandbox payment, the user's browser was redirected to `http://localhost:3000/payment/callback?...` and got a 404, because that frontend route never existed. Scoped, small fix: (1) confirm whether the backend already has a real verify flow, (2) add exactly one frontend page at `frontend/app/payment/callback` that reads `kind`/`ref`/`Authority`/`Status`, resolves the payment, shows a Persian success/failure message, and redirects to the relevant page after ~2s, (3) don't touch unrelated files or re-run the full suite, (4) test once with a real sandbox payment, (5) commit as "Fix: add missing frontend payment callback page".

**Done:**
- **Confirmed: no real Zarinpal verify endpoint exists yet** (that's a separate, not-yet-built step) — only the pre-existing DEV/TEST endpoints `POST /purchase/orders/{id}/mock-confirm-payment` and `POST /wallet/transactions/{id}/mock-callback`. Since this fix was scoped to *one frontend page only* (no backend changes), the new page uses those existing mock endpoints as a bridge, driven by Zarinpal's own `Status=OK`/`NOK` redirect param.
- ⚠️ **Known limitation, called out in a code comment on the new page:** trusting the browser's own `Status` query param instead of asking Zarinpal server-to-server is not secure against a forged callback URL — this is explicitly a temporary bridge to stop the 404, not the real verification. Building the real `verify_payment()` call (already implemented in `zarinpal.py` from the step-2 work, just never wired into a route) into a proper backend callback endpoint is separate follow-up work.
- New `frontend/app/payment/callback/page.tsx`: reads `kind`, `ref`, `Status` from the URL, calls `mockConfirmPayment` (kind=`order`) or `mockWalletCallback` (kind=`wallet_topup`) accordingly, shows a centered Persian success/failure/processing card (shared `AuthShell` + `lucide-react` icons), then redirects to `/purchase` or `/wallet` after 2 seconds. Wrapped in a `<Suspense>` boundary as Next.js requires for `useSearchParams()`.
- **Found during testing:** the Next.js dev server didn't pick up the brand-new route file until the frontend container was restarted (`docker compose restart frontend`) — a first request still 404'd right after creating the file. Not a bug in the page itself, just a dev-server quirk worth remembering next time a new route is added.

**How to verify (real sandbox payment, no real money — Zarinpal sandbox always "succeeds" with fake money):**
1. Log in as `testuser1` / `SuperSecret123`, go to `/wallet`, deposit e.g. 50,000 Toman.
2. Complete the fake payment on the Zarinpal sandbox page.
3. Confirm the browser lands on `/payment/callback?...` showing "پرداخت موفق" (not a 404), then auto-redirects to `/wallet` after ~2 seconds with the new transaction showing "موفق" (success) and the balance updated.
4. Verified live end-to-end exactly this way: deposit → Zarinpal sandbox StartPay → callback page rendered "پرداخت موفق" → auto-redirected to `/wallet` → balance went from 50,000 to 100,000 Toman with the transaction marked "موفق".

**Files / modules:** `frontend/app/payment/callback/page.tsx` (new file only — nothing else touched, full test suite not re-run per the request's scope).

---

### 2026-08-10 — Zarinpal: real wallet+order callback verification, idempotency confirmed

**Requested:** A lean check-and-complete pass: (1) confirm whether the wallet deposit callback works end-to-end the same way the order flow does, (2) if wallet callback handling is missing, build it reusing the same verify logic as orders — no duplicated code, (3) specifically confirm the verify step is idempotent (calling it twice for the same Authority never double-credits/double-marks-paid), (4) test one real sandbox failure/cancelled payment for either flow, (5) commit as "Zarinpal: wallet+order callback complete, idempotency verified".

**Found first:** neither flow actually had real verification yet — the previous "Fix: add missing frontend payment callback page" entry above was explicitly a *temporary* bridge using the DEV/TEST mock endpoints (`mock-confirm-payment` / `mock-callback`), driven by trusting the browser's own `Status=OK/NOK` param. That's exactly the known limitation called out in that entry, not a real gateway verification. So this pass builds the real thing for **both** orders and wallet deposits together, sharing the same pattern, rather than just wallet.

**Done:**
- New `POST /purchase/orders/{id}/verify-payment` and `POST /wallet/transactions/{id}/verify-payment` — called by the frontend's `/payment/callback` page after Zarinpal redirects the user's browser back. Both: look up the `payment_transactions` audit row for that order/deposit and reject with `400` if the caller-supplied `authority` doesn't match the `gateway_ref` actually issued for it (stops a forged/reused Authority from resolving a *different* pending payment); then call the gateway's own `verify_payment()` server-to-server — **never** the browser's own `Status` query param — as the one source of truth for whether the money actually moved.
- New `backend/app/modules/purchase/service.py` with `resolve_order_payment()`, mirroring wallet's existing `resolve_transaction()` — both raise an `AlreadyResolvedError` if called on something that isn't still `pending_payment`/`pending`, which is the actual idempotency guard. The old `mock-confirm-payment` endpoint was refactored to call this same function instead of duplicating the status/`paid_at` logic inline.
- `transactions/service.py` gained `get_payment_transaction()` — the one shared lookup both new endpoints use to fetch the stored `gateway_ref` for the Authority check.
- **Idempotency, specifically verified (not skipped):** both endpoints check the order/transaction's own status *before* touching the gateway — if it's already `paid`/`failed` (or `success`/`failed` for wallet), they return the existing outcome immediately with no second gateway call and no re-crediting. As a second line of defense against a race between two near-simultaneous calls, `resolve_order_payment`/`resolve_transaction` raise if the status changed out from under them, and the endpoint catches that and reports whichever outcome actually landed. Automated tests call verify-payment **twice in a row with the same Authority** for both an order and a wallet deposit and assert the balance/`paid_at` is identical both times (not doubled).
- New `backend/tests/test_payment_verify.py` (10 tests): success path for both flows, idempotency for both flows (called twice), Authority-mismatch rejection (`400`) for both flows, ownership checks (`404`) for both flows, a forced-zarinpal-mode test proving a genuine gateway-reported rejection marks the order `failed` (not just a client-supplied `Status=NOK`), and a check that a *withdrawal* transaction (which never goes through a gateway) can't be verify-paid.
- Frontend: `frontend/lib/api.ts` gained `verifyOrderPayment()`/`verifyWalletDeposit()`; `frontend/app/payment/callback/page.tsx` now calls these real endpoints (passing Zarinpal's `Authority` param) instead of the old mock bridge, and the success/failure message shown to the user is driven by the backend's `verified` field in its response — not the browser's own `Status` param anymore. This retires the "known limitation" called out in the previous entry.
- **Full suite: 215/215 passing** (205 previous + 10 new).

**How to verify:**
```
docker compose exec backend pytest tests/test_payment_verify.py -v   # 10/10, includes the idempotency + gateway-rejection tests
docker compose exec backend pytest -q                                 # full suite: 215 passed
```
Real sandbox tests (no real money — Zarinpal sandbox always "succeeds"/"cancels" with fake money), both done live in-browser this session:
1. **Success:** deposited 20,000 Toman from `/wallet`, completed payment on the Zarinpal sandbox page → landed on `/payment/callback` → "پرداخت شما با موفقیت انجام شد" → auto-redirected to `/wallet` → balance went from 100,000 to **120,000** Toman, transaction shows "موفق" in green.
2. **Cancelled/failed:** deposited another 15,000 Toman, this time clicked "انصراف" (cancel) on the Zarinpal sandbox page instead of paying → redirected back with `Status=NOK` → auto-redirected to `/wallet` → balance **stayed at 120,000** (not credited), transaction shows "ناموفق" in red.
3. **Order flow parity:** created a 1,500 Toman quick-purchase order, paid it for real on the Zarinpal sandbox → `/payment/callback` → auto-redirected to `/purchase` → order now shows "پرداخت‌شده" (Paid) in green.

**Files / modules:** `backend/app/modules/purchase/{service.py (new),router.py,schemas.py}`, `backend/app/modules/wallet/{router.py,schemas.py}`, `backend/app/modules/transactions/service.py`, `backend/tests/test_payment_verify.py` (new), `frontend/lib/api.ts`, `frontend/app/payment/callback/page.tsx`.

---

### 2026-08-10 — Zarinpal sandbox integration: final review

**Requested:** A short final review pass — confirm `PAYMENT_GATEWAY_MODE` can switch to `production` via `.env` alone (no hardcoded sandbox URLs), add one summary changelog entry, commit.

**Summary of the full Zarinpal integration** (spanning the several entries above): real Zarinpal REST API v4 support for both **wallet top-ups** and **quick-purchase orders**, replacing the old always-mock gateway. Flow: `POST /wallet/deposit` or `POST /purchase/orders/{id}/pay` creates a payment request with Zarinpal and gets back an `authority` + `StartPay` redirect URL; the user's browser is sent there, pays (or cancels) on Zarinpal's own page, and is redirected back to the frontend's `/payment/callback` page; that page calls `POST .../verify-payment`, which confirms the outcome **server-to-server** with Zarinpal (never trusting the browser's own `Status` query param) before crediting the wallet or marking the order paid. Idempotent by construction — a repeat verify call for an already-resolved payment returns the existing outcome instead of re-crediting. All confirmed with real (fake-money) sandbox payments for both success and cancelled/failed cases, plus 20 automated tests across `test_zarinpal_payment_gateway.py` and `test_payment_verify.py`.

**Reviewed:** searched the whole backend and frontend for any hardcoded `zarinpal.com` URL. The only three literal domain strings in the codebase are the mode-keyed dictionaries in `payment_gateway/config.py` (`resolve_zarinpal_urls()`); every other reference is either a docstring/comment or a fresh call to that function. Both `create_payment_redirect()` and `verify_payment()` in `zarinpal.py` call `resolve_zarinpal_urls()` on every invocation (no cached/module-level URL), so setting `PAYMENT_GATEWAY_MODE=production` in `.env` and restarting the backend is the **only** step needed to point at Zarinpal's real production domains (`api.zarinpal.com` / `payment.zarinpal.com`) — no code change required. Nothing was changed in this step (review only); full suite not re-run since no issue was found.

**Files / modules:** `changelog.md` only.

---

### 2026-08-10 — Security review: critical/high fixes (fraud & brute-force gaps closed)

**Requested:** A full codebase security review across six areas — JWT validation, admin RBAC, payment-callback authenticity, input validation, hardcoded secrets, and OTP/login rate limiting. List every issue by severity; fix critical/high now; list medium/low for a later decision.

**Findings (severity, then fix status):**

| # | Severity | Area | Finding | Status |
|---|---|---|---|---|
| 1 | **Critical** | Payments | `POST /purchase/orders/{id}/mock-confirm-payment` and `POST /wallet/transactions/{id}/mock-callback` had **no environment gate at all** — any authenticated customer could call either directly (not just click a UI button) to mark their own order "paid" or credit their own wallet with any amount, without ever paying. A real, exploitable fraud vector. | **Fixed** |
| 2 | **High** | Rate limiting | `POST /auth/otp/verify` and `POST /auth/password/reset` had **zero rate limiting** (only `/otp/request` and `/login` did). A 5-digit code is only 100,000 combinations — an attacker who knows a victim's phone number could brute-force it within its 5-minute lifetime and take over the account or reset the password without ever seeing the SMS. | **Fixed** |
| 3 | **High** | Secrets | `JWT_SECRET` defaults to the hardcoded, publicly-known string `"change-me"` with **no startup check**. If a real deployment ever forgot to set it in `.env`, the backend would silently sign every token with this now-public value — anyone could forge a valid JWT for any user, including `super_admin`. | **Fixed** |
| 4 | Medium | Auth | Access tokens are never checked against the revocation denylist (only refresh tokens are, on `/auth/refresh`) — a stolen access token stays valid until its own 15-minute expiry even after "logout". Common, accepted tradeoff for short-lived stateless JWTs, but worth knowing. | Not fixed (listed for a decision) |
| 5 | Medium | Frontend | JWT access/refresh tokens are stored in `localStorage`, which is readable by any JS that ever runs on the page (XSS-recoverable) rather than an httpOnly cookie. No actual XSS was found (no `dangerouslySetInnerHTML` anywhere in the frontend), but this is a systemic exposure if one is ever introduced. Fixing this is a real architecture change (httpOnly cookies need CSRF handling), not a quick patch. | Not fixed (listed for a decision) |
| 6 | Medium | Input validation | No upper bound on wallet deposit/withdraw amounts or purchase kWh quantities — only `gt=0`/`ge=0` lower bounds exist. Zarinpal's own API would likely reject an absurd amount, but there's no application-level sanity cap. | Not fixed (listed for a decision) |
| 7 | Medium | Reports | Admin XLSX/PDF report exports (`/admin/reports/*/export`) haven't been specifically checked for spreadsheet-formula injection (e.g. a ticket subject starting with `=`) — currently only numeric/date aggregates are exported, so likely low risk today, but worth re-checking if free-text fields are ever added to an export. | Not fixed (listed for a decision) |
| 8 | Low | Local dev config | `docker-compose.yml` falls back to `postgres`/`postgres` for DB credentials when `.env` doesn't set `POSTGRES_USER`/`POSTGRES_PASSWORD` — fine for local dev, just confirm a real deployment always overrides these. | Not fixed (listed for a decision) |
| 9 | Low | File uploads | Campaign image upload's first check trusts the client-supplied `Content-Type` header (spoofable) — mitigated by an extension whitelist, 5MB size cap, and a server-generated filename (no path traversal), and it's already `require_role`-gated to campaign admins. | Not fixed (listed for a decision) |

**Areas reviewed and found OK (no issues):**
- **JWT validation:** every protected endpoint depends on `get_current_user`, which verifies the signature with a fixed `algorithms=["HS256"]` (no algorithm-confusion attack), checks expiry, checks `type=access` (a refresh token can't be used as an access token), and checks the user still exists/is active. Spot-checked every router (`wallet`, `purchase`, `bills`, `invoices`, `tickets`, `dashboard`, `transactions`, `notifications`, `users`) — no endpoint that should require login is missing the dependency.
- **Admin RBAC:** every single endpoint in `admin/router.py` and `notifications/admin_router.py` (31 endpoints total) declares `Depends(require_role(...))` with an explicit allowed-role list — none were found unprotected. Ticket/department endpoints additionally enforce per-department scoping for `dept_admin`/`support_agent` (a `department_id` query param can't be used as an escape hatch to see another department's tickets).
- **Payment "webhook" authenticity:** Zarinpal doesn't use a server-to-server webhook at all (confirmed by design and by Zarinpal's own API) — it only redirects the user's BROWSER back to our frontend, which then calls our own authenticated `verify-payment` endpoints (see the "wallet+order callback" entry above), which call Zarinpal server-to-server with our merchant credentials and check the stored `gateway_ref` before trusting anything. There is no inbound endpoint that blindly trusts a request "claiming" to be Zarinpal — confirmed no such route exists.
- **Input validation (beyond the medium note above):** withdrawal/deposit amounts already reject `<= 0` (`Field(gt=0)`), purchase kWh values reject negatives (`Field(ge=0)` + "at least one must be positive"), passwords require 8+ characters, phone numbers are regex-validated, ticket subject/message have length bounds. No SQL injection risk found — every query in the codebase uses SQLAlchemy's ORM query builder, no raw/f-string SQL anywhere.
- **Secrets:** no hardcoded API keys/passwords found anywhere in the codebase (grepped both backend and frontend). `.env` is correctly gitignored and was never committed to git history; `.env.example` only contains placeholder values.

**Done (the 3 fixes):**
- New `app/core/deps.py::block_mock_payment_endpoint()` — a shared FastAPI dependency now added to both mock endpoints, returning `404` (not `403`, so the endpoint's existence isn't revealed) whenever `PAYMENT_GATEWAY` is set to a real gateway OR `ENV=production`. Local dev/tests are unaffected (the test suite already forces the mock gateway by default).
- `auth/router.py` gained `_otp_verify_phone_limiter`/`_otp_verify_ip_limiter` and `_password_reset_verify_phone_limiter`/`_password_reset_verify_ip_limiter` (7 attempts per phone / 30 per IP, within the OTP's own 5-minute lifetime) — applied to `POST /auth/otp/verify` and `POST /auth/password/reset`, matching the existing pattern already used for `/otp/request` and `/login`.
- New `app/core/security.py::validate_jwt_secret_config()` — called at startup in `main.py`/`celery_app.py` (same fail-fast pattern as the SMS/payment-gateway config checks): refuses to start with `ENV=production` if `JWT_SECRET` is empty, still the default placeholder, or under 32 characters; just logs a warning outside production so local dev is unaffected.
- New `backend/tests/test_security_review_fixes.py` (10 tests) plus 2 new tests in `test_auth.py` for the OTP/password-reset brute-force limits — **full suite: 227/227 passing** (215 previous + 12 new).

**How to verify:**
```
docker compose exec backend pytest tests/test_security_review_fixes.py tests/test_auth.py -v
docker compose exec backend pytest -q   # full suite: 227 passed
```

**Files / modules:** `backend/app/core/{deps.py,security.py,main.py,celery_app.py}`, `backend/app/modules/{wallet,purchase}/router.py`, `backend/app/modules/auth/router.py`, `backend/tests/{test_security_review_fixes.py (new),test_auth.py}`, `.env.example`.

---

### 2026-08-10 — Production deployment setup (compose file, HTTPS reverse proxy, env template, checklist)

**Requested:** Prepare the project for production deployment: (1) a `docker-compose.production.yml`, separate from the dev one, with no debug/auto-reload, database/Redis not exposed to the internet, and a reverse proxy handling HTTPS automatically; (2) a `.env.production.example` listing every real production environment variable; (3) a short, plain-language deployment checklist covering env vars, migrations, and starting the containers.

**Done:**
- **`docker-compose.production.yml` (new):** production-only compose file. `postgres` and `redis` have **no `ports:` mapping at all**, so — regardless of any host firewall rule — they are reachable only from other containers on this compose file's own internal Docker network (by service name), never from the host machine or the internet. `redis` also gets `--appendonly yes` (dev doesn't bother, since losing local dev queue/rate-limit state is a non-issue, but production shouldn't silently forget pending Celery jobs or un-rate-limit everyone on a restart). `backend`/`frontend`/`celery_worker`/`celery_beat` build from new production Dockerfiles (below) and read secrets from `.env.production`. A `caddy` service is the *only* thing bound to the host (ports 80/443).
- **`Caddyfile` (new):** two site blocks — `{$DOMAIN}` (proxies to the frontend) and `{$API_DOMAIN}` (proxies to the backend) — using two subdomains rather than one path-based domain, because the frontend calls the backend directly from the browser via a fixed `NEXT_PUBLIC_API_URL` (see `frontend/lib/api.ts`), so a dedicated API subdomain avoids needing to strip a URL prefix on every request. Caddy issues and renews real Let's Encrypt HTTPS certificates for both domains automatically — no manual certbot/cert files needed — as long as DNS already points at the server and ports 80/443 are reachable. Also sets baseline hardening response headers (HSTS, `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`).
- **`backend/Dockerfile.production` (new):** same base image as the dev Dockerfile, but starts with `uvicorn ... --workers 4` and **no `--reload`** (that's dev-only filesystem-watching behavior with no place in production), plus a `HEALTHCHECK` hitting the existing `GET /health` endpoint.
- **`frontend/Dockerfile.production` (new) + `next.config.js`:** added `output: "standalone"` to `next.config.js` (Next.js's minimal self-contained production build; has no effect on `next dev`), then a proper 3-stage Docker build (deps → builder → runner) that ends with just `node server.js` running as a non-root user — no full `node_modules`/dev toolchain shipped in the final image. **Important, called out in both the Dockerfile and the checklist:** `NEXT_PUBLIC_API_URL` is inlined into the browser JS bundle at Docker **build** time (a Next.js `NEXT_PUBLIC_*` behavior, not specific to this setup) — changing the API domain later requires rebuilding this image with a new `--build-arg`, not just editing `.env.production` and restarting.
- **`.env.production.example` (new):** every environment variable the production stack needs, each with a plain-language comment on where to get the real value (own domain, real Kavenegar account, real Zarinpal merchant ID, `PAYMENT_GATEWAY_MODE=production`, a `JWT_SECRET` generated with `openssl rand -hex 32`, etc.) — deliberately using obvious `REQUIRED_...` placeholder text everywhere a real secret/value must replace it, so a leftover placeholder is easy to spot before going live.
- **`.gitignore` fix (found while doing this):** the existing `.env` / `*.env` rules would **not** have actually ignored a real `.env.production` file — `*.env` only matches filenames *ending* in `.env` (like `foo.env`), and `.env.production` ends in `.production`, not `.env`. Added explicit `.env.production` / `.env.*.local` rules (with `.env.production.example` explicitly un-ignored) and verified with `git check-ignore` that a real `.env.production` is now correctly ignored while the `.example` file is correctly tracked.
- **`backend/.dockerignore`:** added `celerybeat-schedule` and `uploads/` — these are runtime artifacts (a scheduler state file, and locally-uploaded campaign images), not source code, and shouldn't get baked into a fresh production image; the real uploads live on a named Docker volume in production instead.
- **`docs/DEPLOYMENT_CHECKLIST.md` (new):** a plain-language, numbered walkthrough for the non-developer owner — prerequisites (server, DNS records, firewall ports, real SMS/payment accounts), copying `.env.production.example` to `.env.production` and what each `REQUIRED_` value actually means, building/starting the containers, running `alembic upgrade head` as an explicit one-time/per-deploy step (deliberately not automatic on every container start, to avoid multiple containers racing to migrate and to keep the operator in control of exactly when the schema changes), verifying the live site end-to-end (including one small real Zarinpal production payment), a short "redeploying later" section, and a reminder that database backups aren't automated by anything in this project yet.
- **Validated (not full end-to-end deploy, since there's no real production server yet):** `docker compose ... config` confirms `docker-compose.production.yml` parses as valid, well-formed Compose YAML with no schema errors.

**How to verify:** see `docs/DEPLOYMENT_CHECKLIST.md` for the full real-server walkthrough. To just confirm the compose file itself is well-formed without a real server:
```
docker compose -f docker-compose.production.yml --env-file .env.production.example config --quiet
```

**Files / modules:** `docker-compose.production.yml` (new), `Caddyfile` (new), `backend/Dockerfile.production` (new), `frontend/Dockerfile.production` (new), `frontend/next.config.js`, `.env.production.example` (new), `docs/DEPLOYMENT_CHECKLIST.md` (new), `.gitignore`, `backend/.dockerignore`.

---

### 2026-08-10 — Load testing script (Locust): login, dashboard, quote, wallet under 50 concurrent users

**Requested:** A simple load-testing script (Locust or k6) simulating 50 concurrent users doing: log in, view dashboard, get a purchase quote, view wallet — plus a plain-language explanation of how to run it and how to read "average response time" and "error rate" (what's good vs. concerning).

**Done:**
- **Chose Locust** (over k6): it has a built-in web dashboard (`http://localhost:8089`) with live charts and a results table, which is more approachable for a non-programmer than reading k6's terminal-only text summary, and it runs via the official `locustio/locust` Docker image, so nothing new needs installing (Docker is already a project prerequisite).
- New `loadtest/locustfile.py`: each simulated user logs in **once** (`on_start`, like a real person opening the app once, not re-logging-in on every loop), then repeatedly does `GET /dashboard/summary` (weight 3), `POST /purchase/quote` (weight 2, random realistic kWh amounts), and `GET /wallet` (weight 2), with a random 1–3 second pause between actions (`wait_time`) so it resembles a real browsing session rather than a raw hammering benchmark. 50 distinct test accounts are cycled through (not all 50 simulated users sharing one login) — see below for why that matters.
- New `backend/scripts/seed_load_test_users.py`: creates 50 dummy accounts (`loadtest001`..`loadtest050`, password `LoadTest123!`) directly in the database (same direct-DB-write pattern as the existing `scripts/seed_staff_accounts.py`), avoiding sending 50 real SMS messages just to load-test the API. **Found while writing this:** a bare `python scripts/seed_load_test_users.py` fails with `ModuleNotFoundError: No module named 'app'` — same pre-existing quirk affects `seed_staff_accounts.py`'s own docstring instructions too; the correct invocation is `python -m scripts.seed_load_test_users` (only documented/fixed for the new script, since fixing the older script's docstring wasn't part of this request). Also had to explicitly import `app.modules.departments.models` (unused directly) so SQLAlchemy can resolve `users.department_id`'s foreign key when flushing — otherwise fails with `NoReferencedTableError`.
- **Important gotcha found and documented:** the login endpoint's existing per-IP rate limit (20 attempts / 15 minutes, from the earlier security review) will block roughly 30 of 50 simulated logins immediately, since a load test runs from one machine (= one IP). This is the security feature working correctly, not an app bug — but it would make the load test's login numbers meaningless. `docs/LOAD_TESTING.md` walks through temporarily raising `max_requests=20` to `500` in `backend/app/modules/auth/router.py` before testing, and reverting it afterward.
- New `docs/LOAD_TESTING.md`: the plain-language guide requested — prerequisites, the rate-limit gotcha above, creating the 50 test accounts, running Locust via Docker (`docker run ... locustio/locust ...`) or via `pip install -r loadtest/requirements.txt`, what to type into the web UI, and a table explaining **average response time** (under ~200ms good, ~200–500ms acceptable, ~500ms–1.5s concerning, over ~1.5s bad) and **error rate** (0% ideal, under ~1% usually fine, ~1–5% concerning, over ~5% bad), plus a note to also check the p95/p99 columns, not just the average.
- **Verified for real, not just written:** ran `docker compose exec backend python -m scripts.seed_load_test_users` (created the 50 accounts), manually confirmed one account's full login → dashboard → quote → wallet flow with real `curl` calls (all `200`), then ran the actual Locust script headless for 15 seconds with 5 simulated users against the real running dev stack — **0 failures across all 4 request types** (login, dashboard, quote, wallet).

**How to verify:** see `docs/LOAD_TESTING.md` for the full walkthrough. Quick version:
```
docker compose exec backend python -m scripts.seed_load_test_users
docker run --rm -it -p 8089:8089 -v "${PWD}/loadtest:/mnt/locust" locustio/locust -f /mnt/locust/locustfile.py --host http://host.docker.internal:8000
```
Then open `http://localhost:8089`, enter 50 users / spawn rate 5 / host (pre-filled), click Start.

**Files / modules:** `loadtest/locustfile.py` (new), `loadtest/requirements.txt` (new), `backend/scripts/seed_load_test_users.py` (new), `docs/LOAD_TESTING.md` (new).

---

### 2026-08-11 — Automated PostgreSQL backups (production)

**Requested:** Add automated daily `pg_dump` backups to the production stack: a new lightweight `docker-compose.production.yml` service running on a schedule (default 03:00, configurable), gzip-compressed + timestamped, stored on their own volume (never inside `postgres_data`), with automatic deletion of local backups older than N days (default 14). No port exposure. A documented restore procedure added to `docs/DEPLOYMENT_CHECKLIST.md`. Clear success/failure logging a non-developer can check. New `.env.production.example` vars with plain-language comments. A test (or manual verification steps) proving a dump is created, old dumps get pruned, and a restore actually restores real data. A *separate, optional, not-yet-implemented* proposal for off-server (S3-compatible) upload, env-var-gated and off by default, no hardcoded credentials. Dev's `docker-compose.yml` untouched.

**Done:**
- New `backup/` folder: `Dockerfile` (built `FROM postgres:15-alpine` specifically so `pg_dump`'s version always exactly matches the real server it's backing up — a mismatched `pg_dump`/server version is a common, easy-to-miss cause of a backup that looks fine but can't actually be restored later), `entrypoint.sh`, `backup.sh`, `restore.sh`.
- **Scheduling:** `entrypoint.sh` installs `dcron` (via `apk`, not relying on unconfirmed busybox behavior) and writes a crontab from `BACKUP_CRON` (default `0 3 * * *`) at container start. Cron jobs don't inherit the container's own environment variables, so every value `backup.sh` needs (DB credentials, `BACKUP_RETENTION_DAYS`, etc.) is written directly into the crontab file itself, not left to still be set hours later when the schedule fires.
- **The backup itself (`backup.sh`):** `pg_dump --no-owner` (so a restore onto a server with a differently-named postgres role still works) into a plain `.sql` file, then `gzip`, named `energypardaz_YYYY-MM-DD_HHMM.sql.gz`, written first as `.sql`/renamed only after both steps succeed (never leaves a half-written file under the final name if something fails mid-dump). Stored on a brand-new dedicated `db_backups` volume — deliberately never the same volume as `postgres_data`, so a disk-full or permissions problem with backups can't touch the live database and vice versa. Every run appends one `SUCCESS` (filename + size) or `FAILURE` (with the actual `pg_dump`/gzip error printed just above it) line, with a timestamp, to `backup.log` inside that same volume — checkable non-technically with `docker compose ... exec backup tail -20 /backups/backup.log`.
- **Retention:** after each backup, deletes local `.sql.gz` files older than `BACKUP_RETENTION_DAYS` (default 14) using `find ... -mtime`, logging a `PRUNE removed N backup(s)` line whenever it actually deletes something. "Local" is deliberate — documented clearly that this never touches an off-server copy.
- **No exposure:** the `backup` service in `docker-compose.production.yml` has no `ports:` at all (same pattern as `postgres`/`redis`) — it doesn't even listen on a network port, it's just cron + `pg_dump`.
- **Restore (`restore.sh`):** takes a `.sql.gz` path, prints a clear "this OVERWRITES data" warning naming the target database/host, requires typing `yes` to proceed (stripped of stray `\r` so it isn't accidentally rejected by pasted/piped input — found while testing this exact prompt), then `gunzip | psql --set=ON_ERROR_STOP=1`.
- **`.env.production.example`:** added `BACKUP_CRON`, `BACKUP_RETENTION_DAYS`, `BACKUP_TZ` with the same plain-language comment style as the rest of the file.
- **`docs/DEPLOYMENT_CHECKLIST.md`:** old one-paragraph "set this up yourself" backup note replaced with a full section — what it does automatically, how to check last night's backup succeeded, how to trigger one manually on demand, a full restore walkthrough, a **self-serve verification section** (commands to prove dump creation, retention pruning, and restore correctness yourself, anytime), and a clearly-separated, **not-yet-built** proposal for optional off-server (S3-compatible) upload — env-var-gated, off by default, no hardcoded credentials, explicitly awaiting an owner decision on provider/account before any code gets written for it.
- **Two real bugs found and fixed while testing, not left in:**
  1. All three shell scripts were saved with Windows CRLF line endings, which breaks a script's `#!/bin/sh` shebang line with a confusing "no such file or directory" instead of a clear syntax error — fixed by stripping `\r` from all three in the Dockerfile itself (`sed -i 's/\r$//'`) rather than just re-saving them once, so this can't silently come back from a future edit on Windows.
  2. `restore.sh`'s `yes`/no confirmation prompt rejected a real `yes` answer whenever the input had a trailing `\r` (e.g. piped from certain terminals) — fixed by stripping `\r`/`\n` from the read value before comparing it.

**Verified for real (not just written), against the real running dev database:**
1. Built the image and ran `backup.sh` manually against the dev `postgres` service (over its own Docker network) — got a valid, non-empty `.sql.gz` (`gzip -t` passed) and a `SUCCESS` line in `backup.log`.
2. Manually created a synthetic 20-day-old and a synthetic 10-day-old fake backup file, reran `backup.sh` with `BACKUP_RETENTION_DAYS=14` — the 20-day-old file was deleted, the 10-day-old one was correctly left alone, and the log recorded `PRUNE removed 1 backup(s) older than 14 days`.
3. Reran `backup.sh` with a deliberately wrong database password — got a clean `FAILURE pg_dump failed` log line with the real Postgres authentication error printed just above it (proving failures are actually visible, not silently swallowed).
4. Restored a real dump into a separate scratch database (`backup_restore_test`, dropped afterward) and confirmed the row counts for two different tables matched the source database **exactly**: 7,843 rows in `users`, 64,251 rows in `notifications`.
5. Validated the full `docker-compose.production.yml` (with the new `backup` service and `db_backups` volume) via `docker compose config` and `docker compose build backup` — both succeed cleanly.

**How to verify:** see `docs/DEPLOYMENT_CHECKLIST.md`'s "Automated backups" section (including "Verifying it works yourself"). Quick version, once the production stack is running:
```
docker compose -f docker-compose.production.yml exec backup /usr/local/bin/backup.sh
docker compose -f docker-compose.production.yml exec backup tail -20 /backups/backup.log
```

**Files / modules:** `backup/{Dockerfile,entrypoint.sh,backup.sh,restore.sh}` (all new), `docker-compose.production.yml`, `.env.production.example`, `docs/DEPLOYMENT_CHECKLIST.md`.

---

### 2026-08-21 — Fix: order payment crashed with a raw 500 on a gateway error (now matches wallet deposit)

**Requested:** Small, scoped bug fix — `POST /purchase/orders/{id}/pay` crashed with a raw 500 if the payment gateway raised `PaymentGatewayError`/`PaymentConfigError` (outage, unexpected response, rejected request), instead of the clean 502 that `wallet/router.py`'s `deposit()` already returns for the exact same errors. Apply the same try/except pattern, and since the order was already marked `pending_payment` in the database *before* the gateway call, revert it back to `draft`/`failed` on failure instead of leaving it stuck in `pending_payment` forever. Add one test proving the 502 and the correct order status. Stay scoped to this one bug.

**Done:**
- `purchase/router.py`'s `pay_order()` now wraps `gateway.create_payment_redirect(...)` in the same `try/except (PaymentGatewayError, PaymentConfigError)` block as `wallet/router.py`'s `deposit()`, returning the identical `502` + `"Unable to start the payment. Please try again in a moment."` message.
- On that failure, the order (already `pending_payment` from just above) is reverted to `OrderStatus.failed` and committed before the `HTTPException` is raised — chosen over `draft` because `failed` already means "a payment attempt was made and didn't succeed" elsewhere in this same module (e.g. the verify-payment gateway-rejection case), and it's already an allowed status to resubmit for payment from (see the existing `if order.status not in (OrderStatus.draft, OrderStatus.failed)` check just above), so no other code needed to change to make the order retryable.
- New `test_pay_order_reverts_to_failed_and_returns_502_when_gateway_rejects_the_request` in `test_purchase_endpoints.py` — mirrors the existing Zarinpal-rejection test for wallet deposits (mocks the outgoing HTTP call, no real network/credit used), asserts the `502` + exact friendly message, asserts the order's status is `failed` (not stuck in `pending_payment`), and then proves it's genuinely retryable by switching back to the mock gateway and confirming a second `pay` call succeeds with `200`.

**How to verify:**
```
docker compose exec backend pytest tests/test_purchase_endpoints.py -v   # 11/11, including the new test
docker compose exec backend pytest tests/test_payment_verify.py tests/test_security_review_fixes.py -v   # 20/20, unaffected
```

**Files / modules:** `backend/app/modules/purchase/router.py`, `backend/tests/test_purchase_endpoints.py`.

---

## Operational notes learned during build

1. **Do not run `npm run build` inside the running frontend container while `next dev` uses the same `.next` volume** — it corrupts CSS/JS chunks and the login page looks like a giant blurry logo. Fix: clear `/app/.next` contents and restart the frontend container; hard-refresh the browser.
2. **Docker Hub 403 / rate limits** can block image rebuilds; reuse existing images (`energypardaz-backend:latest`) and `pip install -r requirements.txt` inside the container when needed.
3. **Campaign image uploads** are stored under `backend/uploads/` (gitignored) and served at `/uploads/...`.
4. **Staff accounts do not see the customer notification bell** — to visually test a campaign, target `testuser1` (or any customer) and open the customer app.

---

## Suggested next work (not started unless requested)

- Admin UI polish / campaign edit-after-draft (API currently create → send/delete only)
- Zarinpal: withdrawals still only resolve via the DEV/TEST mock-callback endpoint (no real gateway involved there — they're manual/admin-approved payouts per spec, so this may be intentional, but worth confirming)
- Security review medium/low items awaiting an owner decision (see 2026-08-10 security review entry): access-token revocation on logout, moving tokens out of `localStorage`, an upper bound on deposit/withdraw/purchase amounts, a formula-injection check on report exports if free text is ever added, and confirming DB credential overrides in real deployments
- PWA / real push channel
- Phase 2: wire real bill PDF extraction and purchase optimizer services
- Organization multi-user accounts UI
- Load testing script now exists (`docs/LOAD_TESTING.md`) — still needs an owner to actually run the full 50-user test and act on the results before calling Phase 1 "production ready"
- Automated PostgreSQL backups now exist for production (see `docs/DEPLOYMENT_CHECKLIST.md` §7) — off-server (S3-compatible) upload is a proposed, not-yet-built follow-up awaiting an owner decision on provider/account

---

---

## 2026-09-04 — Fix: ticket detail page no longer flashes "خطای نامشخص." before redirect on 401

**Requested**
When an access token expired, opening `/support/{id}` briefly showed "خطای نامشخص." before navigating to `/login`. Root cause: the `.catch()` handler for 401 called `router.replace("/login")` and `return`, but `.finally()` (which always runs in JavaScript, even after a `return` in `.catch()`) still called `setLoading(false)`. With `loading=false` and `me=null, ticket=null, error=null`, the render condition `error ?? "خطای نامشخص."` fired for a split second.

**Done**
Added a `redirecting` boolean flag (local to the `useEffect`) that is set to `true` before calling `router.replace("/login")` on 401. The `.finally()` check was widened to `if (!cancelled && !redirecting)`, so `setLoading(false)` is never called when a login redirect is already in flight. `loading` stays `true` until the navigation completes — the user sees the loading spinner instead of the error state.

All other error paths (404, other errors, success) are unaffected.

**How to verify**
Let the access token expire (default TTL: 15 minutes), then open a ticket detail page. The page should go straight to `/login` with no intermediate "خطای نامشخص." flash.

**Files / modules**
- `frontend/app/support/[id]/page.tsx` — 3 lines changed (1 new flag, 1 set, 1 guard)

---

## 2026-09-04 — Fix: dept_admin and support_agent can now open ticket detail page

**Requested**
Clicking on a ticket in the admin panel (`/admin/tickets`) showed "خطای نامشخص" and redirected back instead of opening the ticket conversation.

**Done**
Removed the `redirectStaffAwayFromCustomerPage` call and its import from `frontend/app/support/[id]/page.tsx`. That guard exists to bounce staff away from pure-customer pages (dashboard, purchase, wallet, etc.) but was incorrectly applied to the ticket detail page, which staff legitimately need to use. Without the guard, the page now correctly renders the ticket detail — subject, messages, and reply form — for any authenticated staff member.

**How to verify**
1. Log in as `dept_admin` or `support_agent` (with a department assigned).
2. Open `/admin/tickets` → a ticket appears in the list.
3. Click the conversation button → `/support/{id}` opens and shows the ticket thread.
4. Verify a `customer` still sees only their own tickets, and a different customer's token still gets 404.

**Files / modules**
- `frontend/app/support/[id]/page.tsx` — removed 2 lines (import + redirect guard)

---

## 2026-09-05 — Customer 360 Phase 3b: department names + assignment UI

**Requested**
1. Show department name instead of raw UUID in Customer 360 ticket list.
2. Add super_admin-only department assignment UI in the customer detail page.

**Done**
- `getAdminCustomer/[id]/page.tsx`: loads `getDepartments()` alongside profile + overview on mount; builds `deptNameMap: Record<id, name>` for O(1) lookup.
- Ticket department column now shows the department name (or "ارجاع نشده" if unassigned) — ticket department and customer department remain visually distinct.
- Customer's department displayed in the header subtitle AND in the profile tab field.
- **Assignment UI (super_admin only)**: profile tab shows current department name + "تغییر دپارتمان" button (Pencil UX); opens a `<select>` dropdown with all departments + "بدون دپارتمان" option; calls `updateAdminUser(token, id, { department_id })` on save; updates local state + shows success/error message; dept_admin sees the current department name read-only only.
- Backend enforcement unchanged: `PATCH /admin/users/{id}` is `super_admin` only.
- Added 6 new backend tests in `test_customer360_phase2.py` (total: 23).

**Tests: 23/23 PASSED. Build: ✓ Compiled successfully (27 pages). Regression: 89/90 (1 pre-existing).**

**Files / modules**
- `frontend/app/admin/customers/[id]/page.tsx` — department names + assignment UI
- `backend/tests/test_customer360_phase2.py` — 6 new assignment tests

---

## 2026-09-05 — Customer 360 Phase 3: Frontend — پرونده مشتریان در پنل ادمین

**Requested**
Complete the Customer 360 feature with a full frontend in the Admin Panel, accessible to `dept_admin` and `super_admin`.

**Done**
- `frontend/lib/roles.ts`: added `AdminPermission.customers` (`dept_admin` + `super_admin`).
- `frontend/lib/navigation.tsx`: added "پرونده مشتریان" nav item (ClipboardList icon).
- `frontend/lib/api.ts`: added `AdminCustomerSummary`, `AdminCustomerProfile`, `CustomerOverview` types; 11 new API functions reusing existing types (`Order`, `Wallet`, `WalletTransaction`, `PaymentTransaction`, `Invoice`, `Bill`, `AdminTicket`, `ConsumptionHistoryPoint`).
- `frontend/app/admin/customers/page.tsx`: customer list with search, dept_admin scoped by backend, links to detail.
- `frontend/app/admin/customers/[id]/page.tsx`: full Customer 360 detail page with:
  - Header (name, company, phone, status, membership date)
  - KPI cards (wallet balance, open tickets, monthly/cumulative savings) from KpiCard component
  - 8-tab lazy-loaded layout: Profile | مصرف برق | خریدها | کیف پول | تراکنش‌ها | فاکتورها | قبض‌ها | تیکت‌ها
  - Consumption bar chart using existing recharts dependency
  - Loading / Empty / Error states for every tab
  - Lazy loading: profile+overview on mount; each tab loaded on first open

**Reused components/utilities:** `AdminShell`, `KpiCard`, `Tabs`, `Card`, `CardHeader`, `Badge`, `Button`, `Input`, `formatToman`, `formatNumber`, `formatDateTime`, `formatDate`, `formatMonthShort`, `useAdminGuard`, `recharts`.

**How to verify**
1. Log in as `dept_admin` → "پرونده مشتریان" appears in sidebar.
2. List shows only customers with matching `User.department_id`.
3. Clicking "پرونده" → detail page loads profile + KPIs.
4. Clicking each tab lazy-loads that sub-resource.
5. `super_admin` sees all customers.
6. `support_agent` / `customer` cannot access `/admin/customers` (403 from backend, guard redirects).

**Files / modules**
- `frontend/lib/roles.ts`, `frontend/lib/navigation.tsx`, `frontend/lib/api.ts`
- `frontend/app/admin/customers/page.tsx` (new)
- `frontend/app/admin/customers/[id]/page.tsx` (new)
- No backend changes, no migrations.

---

## 2026-09-05 — Customer 360 Phase 2: full sub-resource API for dept_admin + super_admin

**Requested**
Complete the Customer 360 backend with endpoints for every customer sub-resource: overview KPIs, orders, consumption, wallet, transactions, invoices, bills, and tickets — all scoped by department.

**Done (new endpoints, all under `/admin/customers/{id}/`):**

| Endpoint | Reuses |
|---|---|
| `GET overview` | `dashboard/service.py` functions (savings, balance, ticket count) |
| `GET orders` | `OrderOut` schema |
| `GET consumption?months=N` | `get_consumption_history()` from dashboard service |
| `GET wallet` | `WalletOut`; creates zero-balance wallet on first access (idempotent) |
| `GET wallet/transactions` | `WalletTransactionOut` |
| `GET transactions` | `AdminPaymentTransactionOut` |
| `GET invoices` | `InvoiceOut` |
| `GET bills` | `BillOut` |
| `GET tickets` | `AdminTicketOut`; dept_admin: only tickets in their dept; super_admin: all |

All endpoints share `_get_customer_or_404()` for authorization (404 for wrong dept, 403 for disallowed roles).

Ticket scoping is independent of customer ownership: `dept_admin` only sees tickets whose `Ticket.department_id` matches theirs, even if the customer belongs to them via `User.department_id`.

New schemas: `CustomerOverviewOut` (in `admin/schemas.py`); `CustomerProfileOut` now includes `department_id`.

No new models, no migrations.

**Tests:** 17 new tests in `test_customer360_phase2.py` covering auth matrix, data isolation, ticket scoping, no-sensitive-data checks, and KPI/consumption response shape.

**Files / modules**
- `backend/app/modules/admin/router.py` — 9 new endpoints + imports
- `backend/app/modules/admin/schemas.py` — `CustomerOverviewOut`, `department_id` in `CustomerProfileOut`
- `backend/tests/test_customer360_phase2.py` — 17 new tests

---

## 2026-09-05 — Customer 360 Phase 1b: switch to User.department_id ownership model

**Requested**
Phase 1 used Ticket.department_id to determine which customers belonged to which department. This excluded customers who had never opened a ticket. The correct model is `User.department_id` — the same FK used for staff assignment, now also used for customer ownership.

**Done**
- Added `DEPARTMENT_ELIGIBLE_ROLES` constant: `support_agent`, `dept_admin`, **and now `customer`**. `STAFF_ROLES_FOR_DEPARTMENT` (staff-only) is unchanged.
- `PATCH /admin/users/{id}`: widened the `department_id` validation to allow `role=customer`. Error message updated.
- `_get_customer_or_404()`: replaced Ticket JOIN with simple `customer.department_id == admin.department_id` comparison.
- `list_customers()`: replaced JOIN+DISTINCT (ticket-based) with `WHERE users.department_id = :dept_id` (direct, O(1)).
- `list_department_agents()`: added `User.role.in_(STAFF_ROLES_FOR_DEPARTMENT)` filter so customers with department_id never appear in agent lists.
- Updated `test_customer360_endpoints.py` — rewrote all tests for the new architecture; added key test `test_customer_without_ticket_but_with_department_is_visible`.
- Updated `test_admin_extended.py` — `test_cannot_assign_department_to_a_plain_customer` → `test_can_assign_department_to_a_customer_for_customer_360` (flipped: now expects 200).
- No new models, no migrations needed — `users.department_id` column already exists.

**How to verify**
1. `super_admin` does `PATCH /admin/users/{customer_id}` with `{"department_id": "..."}` → 200.
2. `dept_admin` calls `GET /admin/customers` → only customers whose `User.department_id` matches theirs.
3. Customer with no tickets but with `department_id` set → visible to the correct dept_admin.
4. `GET /admin/departments/{id}/agents` → customers not in the list.

**Files / modules**
- `backend/app/modules/admin/router.py` — 4 targeted changes
- `backend/tests/test_customer360_endpoints.py` — full rewrite (14 tests)
- `backend/tests/test_admin_extended.py` — 1 test updated

---

## 2026-09-05 — Customer 360 Phase 1: backend foundation for dept_admin customer profiles

**Requested**
A `dept_admin` should be able to view profiles of customers who have tickets in their department. A `super_admin` should see all customers.

**Done**
- Added `CustomerSummaryOut` and `CustomerProfileOut` schemas to `admin/schemas.py` — both explicitly exclude `password_hash`, JWT tokens, and all authentication credentials.
- Added `_get_customer_or_404()` helper in `admin/router.py`: enforces department scoping server-side; returns 404 (not 403) for both "customer not found" and "not in your department" to prevent ID enumeration.
- `GET /admin/customers` — lists customers. `dept_admin` sees only customers with ≥1 ticket in their department (JOIN + DISTINCT prevents duplicates). `super_admin` sees all `role=customer` users. Supports `search` (name/phone/company/national_id) and `is_active` filters.
- `GET /admin/customers/{id}` — returns full safe profile. Same scoping rules as above.
- Added 11 tests in `test_customer360_endpoints.py` covering all 8 required security scenarios plus extras.
- No new models, no migrations, no frontend changes, no changes to existing endpoints.

**How to verify**
1. Log in as `dept_admin` (department assigned) — `GET /admin/customers` returns customers who have tickets routed to your department.
2. Try to access a customer from a different department → 404.
3. Log in as `super_admin` → sees all customers.
4. Confirm no `password_hash` in any response.

**Files / modules**
- `backend/app/modules/admin/schemas.py` — `CustomerSummaryOut`, `CustomerProfileOut`
- `backend/app/modules/admin/router.py` — `CUSTOMER_360_ROLES`, `_get_customer_or_404()`, `list_customers()`, `get_customer()`
- `backend/tests/test_customer360_endpoints.py` — 11 new tests

---

## 2026-09-04 — Fix: correct sender label in ticket conversation (customer vs staff view)

**Requested**
The ticket conversation page showed wrong sender labels when a staff member opened a ticket. Customer messages were labelled "کارشناس پشتیبانی" and agent messages were labelled "شما", the exact opposite of what a staff viewer should see.

**Done**
- Backend: added `user_display_name` to `TicketDetailOut` (full_name → username → phone_number of the ticket owner). Both `GET /tickets/{id}` and `POST /tickets` (create) now include it. Agent names are deliberately NOT included anywhere in the response — customers only ever see `sender_type`.
- Frontend: added `user_display_name: string` to the `TicketDetail` interface. Updated sender label logic in `support/[id]/page.tsx` to depend on *both* the message's `sender_type` and the viewer's `role` (`isStaffRole(me.role)`).

**Logic (new):**

| Viewer | sender_type=user | sender_type=agent |
|---|---|---|
| customer | «شما» | «کارشناس پشتیبانی» |
| staff | `ticket.user_display_name` | «شما» |

Bubble alignment and colour are unchanged (user messages still on the right with the primary colour bubble for all viewers).

**How to verify**
1. Log in as a customer, open a ticket thread — own messages show «شما», agent replies show «کارشناس پشتیبانی».
2. Log in as dept_admin/support_agent, open the same ticket — customer messages show the customer's name, agent replies show «شما».
3. Confirm `GET /tickets/{id}` response includes `user_display_name` but no agent name field.

**Files / modules**
- `backend/app/modules/tickets/schemas.py` — `user_display_name` added to `TicketDetailOut`
- `backend/app/modules/tickets/router.py` — `_user_display_name()` helper + `_to_detail()` updated; `get_ticket` fetches owner
- `frontend/lib/api.ts` — `user_display_name: string` added to `TicketDetail`
- `frontend/app/support/[id]/page.tsx` — `isStaffRole` import + sender label logic

---

## 2026-09-04 — Fix: unassigned tickets now visible to dept_admin and support_agent

**Requested**
When a customer creates a support ticket, the ticket was not showing up in the inbox of support agents or department admins. Only `super_admin` could see it. The root cause was a mismatch between the listing query (strict equality filter) and the single-ticket access check (which already allowed unassigned tickets).

**Done**
- Changed the `GET /admin/tickets` listing query in `admin/router.py` for `dept_admin`/`support_agent` roles: replaced the strict `Ticket.department_id == current_admin.department_id` equality with `OR (department_id == own_dept OR department_id IS NULL)`.
- Unassigned tickets (newly created, not yet routed to any department) now appear in every department member's inbox.
- Once a ticket is routed to a specific department (via `PATCH /admin/tickets/{id}`), it disappears from other departments' inboxes — cross-department isolation is preserved.
- `super_admin` behavior is unchanged: sees all tickets.
- `dept_admin`/`support_agent` with no department assigned still see nothing (existing `return []` guard is unchanged).
- Updated `test_ticket_department_scoping.py`: renamed and inverted the old `test_dept_admin_listing_excludes_unassigned_tickets` → `test_dept_admin_listing_includes_unassigned_tickets`; added `test_support_agent_listing_includes_unassigned_tickets` and `test_unassigned_ticket_disappears_from_other_dept_inbox_after_assignment` to pin the new behaviour and the isolation guarantee.

**How to verify**
1. Create a ticket as a customer.
2. Log in as a `support_agent` or `dept_admin` assigned to any department → the new unassigned ticket appears in `/admin/tickets`.
3. Assign the ticket to department B → it disappears from department A's admin's list and appears only in department B's list.
4. `super_admin` sees the ticket at all times.

**Files / modules**
- `backend/app/modules/admin/router.py` — `list_all_tickets()`, added `or_` to sqlalchemy import
- `backend/tests/test_ticket_department_scoping.py` — 1 test renamed+inverted, 2 new tests added (16 total, was 14)
## Document history

| Date | Change |
|---|---|
| 2026-08-07 | Initial full changelog created from owner requests, spec, and git history through `d8c8b18` |
| 2026-08-07 | Added real Kavenegar SMS integration entry (mock kept as fallback via `SMS_PROVIDER`) |
| 2026-08-07 | Added Kavenegar sender-line fix + fail-fast startup config check entry |
| 2026-08-07 | Added 5-digit OTP + official branded SMS template entry |
| 2026-08-10 | Added Zarinpal step 1 (sandbox config setup) and step 2 (wallet deposit payment request creation) entries |
| 2026-08-10 | Added missing payment callback page fix entry |
| 2026-08-10 | Added real Zarinpal wallet+order verify-payment entry (idempotency verified) |
| 2026-08-10 | Added Zarinpal final-review entry (production switch confirmed, no code changes) |
| 2026-08-10 | Added security review entry (3 critical/high fixes, 6 medium/low listed) |
| 2026-08-10 | Added production deployment setup entry (compose file, Caddy HTTPS proxy, env template, deployment checklist) |
| 2026-08-10 | Added Locust load-testing script entry (50-user login/dashboard/quote/wallet simulation, plain-language results guide) |
| 2026-08-11 | Added automated PostgreSQL backups entry (scheduled pg_dump, retention pruning, restore procedure, verified with real data) |
| 2026-08-21 | Added fix entry: order payment now returns a clean 502 (and reverts status) on a gateway error, matching wallet deposit |
