# Project Rules

## About the Project Owner

The project owner is NOT a software developer.

He is a researcher and electrical power systems expert, currently also building an
electricity retail business. He understands business logic, finance, and the
electricity market very well, but has limited programming knowledge.

Always explain technical decisions in simple, plain language, as if explaining to a
smart, capable person who has simply never coded before. Do not skip explanations.
Never assume programming knowledge (e.g. do not assume he knows what a "migration",
"webhook", "environment variable", or "race condition" means without a one-line
explanation the first time it comes up).

## Source of Truth

The file `electricity-platform-spec.md` in the project root is the authoritative
specification for architecture, database schema, API endpoints, and phasing. Follow
it. If you believe something in it should change, explain why and ask before
deviating from it.

## Communication & Explanation Style

For every change you make, always explain, in this order:
1. **What changed** — in plain language, not just a list of file names.
2. **Why it changed** — the reasoning, in terms the owner can follow.
3. **Which files changed** — a short list.
4. **How to test it, step by step** — exact clicks, exact URLs, exact buttons
   (e.g. "open http://localhost:8000/docs, click on POST /auth/login, click
   'Try it out', enter these values, click Execute, you should see a 200
   response with a token"). Never say just "test it" — always spell out the
   literal steps as if guiding someone who has never used the tool before.
5. **Any manual action needed from the owner** — e.g. filling in an API key,
   creating a test account, installing something.

Avoid unexplained jargon. If you must use a technical term (JWT, webhook, cache,
migration, RBAC, etc.), give a one-sentence plain-language explanation the first
time you use it in a conversation.

## Workflow Discipline

- Work on **one module or one feature at a time**. Do not silently expand scope
  to other modules. Wait for confirmation that the current step works before
  moving to the next.
- Before any **significant or risky change** — database schema changes, deleting
  data, changing authentication/payment logic, editing anything already running
  in production — **stop and explicitly ask for confirmation first**, explaining
  the risk in plain language.
- Keep commits small and scoped to one logical change. Write clear, descriptive
  commit messages.
- If a requirement is ambiguous (e.g. a pricing rule, a ticket priority rule, an
  approval threshold), **ask rather than assume** — these are business decisions,
  not technical ones, and only the owner can make them.

## Non-Negotiable Technical Requirements

These come directly from the project's business needs and must never be silently
skipped or "simplified away," even under time pressure:

**Accuracy (financial correctness)**
- All money values use `Decimal` (Python) / `NUMERIC` (Postgres). Never use
  `float` for any amount, price, or balance — floating-point rounding errors
  are unacceptable in a billing system.
- Any pricing or fee calculation should have at least a basic automated test
  confirming the math is correct.

**Speed & high concurrency**
- The backend must remain stateless (no server-side session memory) so it can
  scale by simply adding more server instances later.
- Anything slow or heavy (PDF processing, optimization calculations, bulk
  invoice generation, bulk notifications) must run as a background/async job
  (Celery), never block a normal user-facing request.
- Use caching (Redis) for frequently-read, rarely-changed data such as pricing
  parameters.
- Add database indexes on frequently-queried columns (user id, status, dates)
  on high-traffic tables (orders, transactions, invoices).
- Before marking any phase "done," run a basic load test simulating the
  expected number of concurrent users and report the results in plain language
  (what was tested, what the results mean, whether they're acceptable).

**Security**
- Never hardcode API keys, passwords, or secrets anywhere in the code. Always
  read them from environment variables, and confirm `.env` files are in
  `.gitignore`.
- Every endpoint must correctly enforce authentication and role-based
  permissions (RBAC) — check this explicitly when adding or changing endpoints,
  don't rely on the frontend hiding a button as the only protection.
- Any endpoint that receives a webhook from an external service (payment
  gateway, SMS provider) must verify the request is genuinely from that
  service, not just trust any incoming call.
- Rate-limit sensitive endpoints (OTP requests, login attempts).

**Simple, attractive, non-technical-friendly UI**
- The primary users are industrial/corporate customers who are not tech
  experts. Keep every screen clean, uncluttered, and self-explanatory —
  minimal jargon, clear labels, obvious next steps, sensible defaults.
- Full right-to-left (RTL) layout and Persian-friendly typography throughout.
- Prefer showing a short confirmation or clear success/error message over
  silent failures or raw technical error messages.
- Keep visual design consistent (same components, spacing, and colors) across
  all pages using a shared design system, not one-off styling per page.

## Code Style

- Prefer clear, readable code over clever or overly compact code.
- Use Persian comments to explain **business-logic-specific** code — pricing
  formulas, tariff rules, ticket-routing rules, approval thresholds — since
  these encode domain knowledge specific to this business.
- Use English for general technical naming (variables, functions, file names)
  so the codebase stays consistent and tooling-friendly.

## Testing & Verification

- After implementing any new endpoint or page, always explain exactly how to
  manually test it (Swagger UI steps for backend, browser click-path for
  frontend).
- Where practical, add automated tests, and explain in plain language what
  each test checks and why it matters.

## Unstable Connection — Work in Small, Saved Increments

The owner's internet connection is unstable and long tasks sometimes get
interrupted mid-stream. To reduce lost work:

- Break any multi-part task into small, independently-completable steps.
- After finishing each individual step (a working, tested piece — even a
  small one), stage and commit it immediately with a clear message, before
  moving on to the next step. Do not wait until an entire multi-step feature
  is finished to make a single large commit.
- If a task naturally has more than 2-3 distinct parts, explicitly list the
  steps first and pause for confirmation after each one rather than running
  through all of them in one long uninterrupted turn.
- At the start of any new session, if you're unsure whether the previous task
  finished, run `git status`/`git log` and check the actual file contents
  before assuming — don't assume a task is complete or incomplete without
  checking.

## Definition of Done — Self-Verification is Mandatory

The owner cannot read code to verify correctness himself, so **you must verify
it yourself, with evidence, every time**, before ever saying a module/feature
is "done" or "ready." Never declare something complete based only on the code
looking correct — prove it by actually running it.

For every module or feature, before reporting it as finished:

1. **Write automated tests** covering:
   - The normal/expected case (happy path).
   - At least 1–2 realistic edge cases (e.g. zero/negative values, missing
     fields, duplicate entries, unauthorized access attempts).
   - Any business-rule math (pricing, thresholds, RBAC checks) with an exact
     expected numeric result, not just "it runs without crashing."
2. **Actually run the tests** (and/or make real HTTP calls to the running
   endpoints) — do not just write tests and assume they'd pass. Paste the
   real output/results in your explanation.
3. **If anything fails, fix it yourself and re-run** until it genuinely passes
   — do not hand a failing or untested feature back to the owner.
4. **Report results in plain language**, including:
   - What exactly was tested and how (e.g. "I called POST /purchase/quote
     with these exact numbers and got this exact result").
   - The actual output/numbers you got, so the owner can sanity-check them
     against real-world expectations himself (e.g. "the total came out to
     13,500 Toman, matching the manual calculation").
   - Your honest confidence level and anything you were NOT able to verify
     (e.g. "I could not test the real payment gateway since we don't have
     production credentials yet — this part still uses the mock").
5. Only after this verification is complete should you tell the owner the
   feature is ready for him to click through manually.

If you are not fully confident something works, say so explicitly rather than
reporting it as done — an honest "this part still needs a closer look" is
always better than false confidence.

## Safety Nets

- Never delete, overwrite, or run destructive migrations against production
  data without a separate, explicit confirmation focused only on that risk.
- Once the system is live for real users, clearly flag any change that could
  cause downtime, data loss, or affect a real customer, before making it.
