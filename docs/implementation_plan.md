# Implementation Plan — Smart Roster Management System

**Single Source of Truth:** `Smart Roster Management System - System Design Document.md` (note: expected at `docs/SYSTEM_DESIGN.md`; present in project root).

## Stack & Constraints
- **Backend:** Python 3.12 (Docker) / Python 3.x local dev, FastAPI, SQLAlchemy 2.0, Alembic, Pydantic, OR-Tools CP-SAT, `pytest`. SQLite for local dev, PostgreSQL in production via `DATABASE_URL`.
- **Frontend:** React with JavaScript ONLY (no TypeScript, no `.ts`/`.tsx` files), Vite, React Router, TanStack Query, Tailwind CSS, React Hook Form + Zod, `date-fns`, Vitest + React Testing Library.
- **Deployment:** Single multi-stage Docker image (Node 20 builds React static assets; `python:3.12-slim` runs Alembic migrations and serves API + static files via Uvicorn).
- **Non-negotiables:**
  1. Rule hierarchy: (1) Fixed facts, (2) Rest rules, (3) Client coverage, (4) Soft goals (`rest_vs_coverage = PROTECT_REST` default). Exact Sections 3.1–3.5 rules including `round(weekly_offs * counted_days / 7)`, R10 call-in handling, and 3.2/6.4 day-status precedence.
  2. Engines (`calendar_engine`, `preflight`, `solver`, `validator`, `suggestions`, `repair`) are pure Python modules with zero database or HTTP imports, operating on a read-only `Snapshot`.
  3. `ValidationEngine` is the sole judge of validity; both solver and repair outputs pass through it.
  4. Solver always returns a roster using slack variables (`missing`, `rest_short`, `streak_over`) and Section 7.4 tiered costs (or fails the job cleanly without overwriting the existing roster).
  5. Every broken rule becomes an `Issue` explaining *what*, *where*, *why*, *impact*, and *options*.
  6. Server-side publish check: `DRAFT`, not stale, fresh full validation, zero open `BLOCKER`s (unless acknowledged with written reason), no running generation job.
  7. Manual edits lock the cell; solver and repair never move locked cells. Solving is deterministic (fixed seed).
  8. All master data and rules are DB-driven (no hard-coded brand or rule logic).
  9. No "Future" features (Section 1.4), microservices, Kubernetes, Redis, Celery, or auth providers.

---

## Phase 0 — Scaffold & Tooling
**Goal:** Establish repository structure, tooling, Docker skeleton, and passing baseline checks.
- Initialize `git` repository and `.gitignore`.
- Create `.env.example` with: `DATABASE_URL`, `CORS_ORIGINS`, `SOLVER_TIME_LIMIT_SECONDS`, `SOLVER_WORKERS`, `LOG_LEVEL`, `SEED_ON_STARTUP`.
- Create backend directory layout (Section 13):
  - `backend/app/{main.py,config.py,db.py,seed.py}`
  - `backend/app/{models,schemas,routers,services,engines,repositories}/__init__.py`
  - `backend/alembic/`
  - `backend/tests/{unit,scenarios,api}/`
  - `backend/requirements.txt`
- Implement `backend/app/config.py`, `backend/app/db.py`, and `backend/app/main.py` with:
  - `GET /health`
  - `/api/v1` router prefix
  - CORS allow-list
  - Structured JSON logging with request ID
  - Consistent `{ code, message, details }` error shape
  - Static file serving fallback for production SPA bundle
- Scaffold JavaScript-only React app under `frontend/` (`package.json`, `vite.config.js`, `tailwind.config.js`, `postcss.config.js`, `index.html`, `src/App.jsx`, `src/main.jsx`, `src/api/`, `src/components/{roster,issues,setup,common}/`, `src/pages/`, `src/state/`, `src/utils/`).
- Create multi-stage `Dockerfile` (Stage 1: `node:20`, Stage 2: `python:3.12-slim`).
- **Verification:** `pytest` passes `/health` test; `npm test` (Vitest) passes baseline smoke test.

---

## Phase 1 — Data Layer, Master Data CRUD & Seed Data
**Goal:** Complete relational schema, migrations, master-data APIs, and realistic seeded dataset.
- **SQLAlchemy 2.0 Models & Alembic Initial Migration (Section 5.2):**
  - `pods` (`id`, `name`, `lead_employee_id`)
  - `employees` (`id`, `code`, `name`, `pod_id`, `role`, `skills`, `weekly_off_count`, `max_consecutive_days`, `preferred_off_weekdays`, `max_backup_concurrency`, `active`, `joined_on`, `left_on`)
  - `brands` (`id`, `name`, `code`, `pod_id`, `active`)
  - `process_types` (`id`, `code`, `name`)
  - `processes` (`id`, `brand_id`, `process_type_id`, `name`, `calendar_profile_id`, `min_staff_default`, `priority`, `active`)
  - `calendar_profiles` (`id`, `name`, `operating_weekdays`, `observe_public_holidays`)
  - `calendar_overrides` (`id`, `process_id`, `date`, `is_operating`, `reason`)
  - `coverage_rules` (`id`, `process_id`, `weekday`, `date`, `min_staff`, `note`)
  - `assignments` (`id`, `employee_id`, `process_id`, `type`, `allocation_pct`, `shift_start`, `shift_end`, `start_date`, `end_date`)
  - `public_holidays` (`id`, `date`, `name`, `region`)
  - `leaves` (`id`, `employee_id`, `start_date`, `end_date`, `type`, `status`, `reason`)
  - `comp_off_ledger` (`id`, `employee_id`, `date`, `delta`, `source`, `plan_id`, `note`)
  - `settings` (`key`, `value`)
  - `roster_plans` (`id`, `month`, `version`, `name`, `status`, `parent_plan_id`, `input_hash`, `solver_stats`, `created_at`, `published_at`)
  - `roster_entries` (`plan_id`, `employee_id`, `date`, `status`, `locked`, `call_in`, `source`, `note`) with index on `(plan_id, employee_id, date)`
  - `roster_coverage` (`id`, `plan_id`, `date`, `employee_id`, `process_id`) with index on `(plan_id, process_id, date)`
  - `issues` (`id`, `plan_id`, `code`, `severity`, `level`, `date`, `employee_id`, `brand_id`, `process_id`, `message`, `details`, `details_hash`, `fingerprint`, `state`, `ack_reason`, `ack_by`)
  - `audit_log` (`id`, `plan_id`, `actor`, `action`, `payload`, `ts`)
  - `solver_jobs` (`id`, `plan_id`, `status`, `params`, `result`, `created_at`, `started_at`, `finished_at`)
- **CRUD Routers (Section 10.1):**
  - `/pods`, `/employees`, `/brands`, `/processes`, `/process-types`, `/calendar-profiles`, `/calendar-overrides`, `/coverage-rules`, `/assignments` (delete returns pre-check of unstaffed processes), `/holidays`, `/leaves` (approve/reject/cancel with `X-Role` header guard), `/settings` (defaults from Section 3.5).
  - Soft-delete (`active=False`) on employees, brands, and processes.
  - Audit log entries on mutations + `input_hash` helper.
- **Idempotent Seed Script (`python -m app.seed`, Section 12):**
  - 4 pods (Alpha, Bravo, Charlie, Delta) with pod leads.
  - 36 employees (4 leads, 28 agents, 4 floaters).
  - 30 brands (24 single-resource / 6 multi-resource across all Section 12.2 patterns) and ~62 processes.
  - 3 preset `calendar_profiles` (`ALWAYS_365`, `DAILY_EXCEPT_HOLIDAYS`, `MON_SAT_EXCEPT_HOLIDAYS`).
  - ~14 public holidays (including weekday and Sunday holidays in the demo month).
  - All Section 12.3 demo conditions: sole 365-day resource planned leave, conflicting off preferences, Monday min-2 brand, unavoidable gap, mid-month joiner & leaver, PENDING leave creating gap risk, holiday work + comp-off leave, 2-process backup priority clash.
- **Verification:** API tests for all CRUD endpoints, soft-deletes, role header check, assignment delete pre-check, and seed idempotency (`pytest`).

---

## Phase 2 — Calendar Engine & Read-Only Snapshot
**Goal:** Pure-Python demand, availability, and day-classification logic matching Section 6.
- `backend/app/engines/snapshot.py`: immutable dataclasses for `Snapshot` and all domain entities, carry-in work streak data from previous month's latest published roster, comp-off balances, settings, and existing entries.
- `backend/app/repositories/snapshot_repo.py`: builds a `Snapshot` for a given `month` (and optional `plan_id` / overrides).
- `backend/app/engines/calendar_engine.py` (no DB or HTTP imports):
  - `is_operating(snapshot, process, date)` (override > weekday > holiday observance)
  - `required(snapshot, process, date)` (`0` if closed, else date rule > weekday rule > `min_staff_default`)
  - `employee_can_work(snapshot, employee, date)` (employed + no blocking leave/comp-off + ≥1 regular open process, or ≥1 backup open process for backup-only employees)
  - `classify_days(snapshot)` following Section 6.4 precedence: outside `[joined_on, left_on]` -> `COMP_OFF` -> `LEAVE` -> locked cell -> `HOLIDAY_OFF` -> `NON_OPERATING_OFF` -> free (`WORK`/`WEEKLY_OFF`).
  - Partial-week weekly off target `round(weekly_offs * counted_days / 7)` (Rule R1), joiners/leavers (Rule R9), overlapping/month-edge leave clipping, and `enforce_pending_leaves` toggle (Rule R3).
- **Verification:** Unit tests covering all Section 6 rules, Section 6.5 worked examples, and every row of the R1 partial-week table (`pytest`).

---

## Phase 3 — Validation Engine & Full Issue Catalog
**Goal:** Independent, deterministic rule checker producing structured Issues and supporting delta validation.
- `backend/app/engines/validator.py`: `validate(snapshot, entries, coverage, scope=None) -> list[Issue]` (pure Python, no DB/HTTP imports).
- Implement all 18 issue codes from Section 8.2:
  - Coverage: `COVERAGE_GAP`, `UNAVOIDABLE_GAP`, `PROCESS_UNSTAFFED`, `PROCESS_UNDERSTAFFED`, `SPOF_RISK`, `PENDING_LEAVE_RISK`
  - Fixed: `WORK_ON_LEAVE`, `BACKUP_OVERALLOCATED`, `OVERLAPPING_SHIFT`
  - Rest: `WEEKLY_OFF_MISSING`, `MAX_CONSECUTIVE_EXCEEDED`, `COMP_OFF_OWED`, `COMP_OFF_BALANCE_NEGATIVE`, `CARRY_IN_MISSING`
  - Soft: `WORK_ON_CLOSED_DAY`, `PREFERENCE_NOT_MET`, `FAIRNESS_IMBALANCE`
  - Plan: `STALE_PLAN`
- Deterministic `fingerprint` (code + place), `details_hash`, structured `details` (`needed`, `working`, `cause`, `candidates`, `affected_brands`), and deterministic message builder answering *what*, *where*, *why*, *impact*, *options*.
- Delta validation via `scope` (dates, employees, processes) and issue state reconciliation (`OPEN`, `ACKNOWLEDGED`, `RESOLVED`, reopen if `details_hash` changes).
- **Verification:** Positive and negative unit test for every one of the 18 issue codes, plus delta-scope and fingerprint reconciliation tests (`pytest`).

---

## Phase 4 — Preflight, CP-SAT Solver & Plan/Job Endpoints
**Goal:** End-to-end deterministic roster generation via background job runner.
- `backend/app/engines/preflight.py`: structural feasibility analysis (`UNAVOIDABLE_GAP` with `LEAVE_BLOCKS`/`NO_ASSIGNED_STAFF`, `SPOF_RISK`, `PROCESS_UNSTAFFED`, `PROCESS_UNDERSTAFFED`).
- `backend/app/engines/solver.py`: OR-Tools CP-SAT model (Section 7.4):
  - Decision variables: `work[e,d]`, `covers[e,p,d]`, slack variables `missing[p,d]`, `rest_short[e,w]`, `streak_over[e,k]`.
  - Constraints C1–C5 (including R10 call-in handling and carry-in streak windows).
  - Tiered cost table for `PROTECT_REST` and `COVERAGE_FIRST`, `HIGH` (2) vs `NORMAL` (1) priority factor + process ID tie-breaker, fairness min-max weekend work penalty per `(pod, role)`, `random_seed`, `num_search_workers`, `solver_time_limit_seconds`, 1% relative gap stop.
  - Clean failure handling if no feasible solution is returned (never corrupts existing roster).
- `backend/app/services/plan_service.py` + background job runner (one active job per month lock, atomic persistence of `RosterPlan`, `RosterEntry`, `RosterCoverage`, `Issue` from `ValidationEngine`).
- Endpoints: `POST /plans`, `GET /jobs/{id}`, `GET /plans?month=YYYY-MM`, `GET /plans/{id}`, `GET /plans/{id}/roster` (5 views: `company`, `pod`, `brand`, `process`, `employee`), `GET /plans/{id}/coverage`.
- **Verification:** Solver unit tests (365-day sole resource gap vs `COVERAGE_FIRST`, min-2 shared process, backup priority tie-breaking, preferences yield to coverage, deterministic seed) + seeded random-dataset brute-force invariant tests (Section 15.2) + API tests (`pytest`).

---

## Phase 5 — Frontend Setup & Leaves Screens
**Goal:** Complete React (JS) application shell, master-data management UI, and leave request screens.
- Core frontend plumbing: `src/api/` client & TanStack Query hooks, `src/state/RosterContext.jsx`, `src/utils/` (`dateHelpers.js`, `statusColours.js`, `formatters.js`), `src/components/common/` (`Modal.jsx`, `Toast.jsx`, `Badge.jsx`, `MonthPicker.jsx`, `Legend.jsx`).
- `Setup.jsx` with tabs for: Pods, Employees, Brands, Processes, Assignments (with delete unstaffed pre-check warning), Calendar Profiles & Overrides, Coverage Rules, Holidays, and Settings.
- `Leaves.jsx` for creating, filtering, approving, rejecting, and cancelling leaves (using React Hook Form + Zod validation).
- **Verification:** Vitest + React Testing Library tests for Setup forms/tables and Leave actions (`npm test`).

---

## Phase 6 — Roster Page, Views, Coverage Heatmap & Dashboard
**Goal:** Shared 5-view roster grid, coverage strip, dashboard summary, and generation flow.
- `Dashboard.jsx`: month picker, plan version/status, severity counts (`BLOCKER`, `WARNING`, `INFO`), stale warning, publish readiness indicator.
- `Coverage.jsx`: daily heatmap across brands/processes (red = gap, amber = at-risk/SPOF, green = OK).
- `Roster.jsx`:
  - Shared `RosterGrid.jsx` + `RosterCell.jsx` + `ViewTabs.jsx` supporting `Company` (grouped by pod), `Pod` (lead pinned on top), `Brand` (assigned employees + coverage rows), `Process`, and `Employee` views.
  - Sticky header and first column, weekend/holiday shading, holiday names in header, status colours, lock icon, manual-edit dot, red/amber issue corner markers with hover tooltip, issue-to-cell highlighting.
  - `CoverageStrip.jsx` showing required vs supply per day and who is off on red days.
  - Month picker + `Generate` modal with 1-second `GET /jobs/{id}` polling.
- **Verification:** Vitest + React Testing Library tests for `RosterGrid` cell rendering, status colours, `CoverageStrip`, and view switching (`npm test`).

---

## Phase 7 — Manual Edits, Delta Validation, Issues Page & Publish Gate
**Goal:** Full interactive editing, issue workflow, blocker acknowledgement, and server-enforced publishing.
- **Backend:**
  - `PUT /plans/{id}/entries` (batch edit, auto-lock, optimistic concurrency `version` check returning HTTP 409, delta validation returning `issues_opened`, `issues_closed`, `issues_unchanged_count`, audit log).
  - `POST /plans/{id}/entries/lock` (lock/unlock cells).
  - `POST /plans/{id}/validate` (full revalidation).
  - `GET /plans/{id}/issues` (filterable by severity, state, brand, process, pod, level).
  - `POST /issues/{id}/acknowledge` (written reason required for `BLOCKER`; one-click acknowledge for `WARNING`).
  - `POST /plans/{id}/publish` (Section 8.5 publish gate: `DRAFT`, not stale, fresh full validation, zero open `BLOCKER`s, no running job; archives prior `PUBLISHED` plan and writes `comp_off_ledger` entries for holiday work).
- **Frontend:**
  - `CellPopover.jsx` (switch `WORK` / `WEEKLY_OFF`, call-in checkbox, backup process selector, lock/unlock, note) + toast showing `issues_opened` and `issues_closed`.
  - `Issues.jsx` (`IssueList.jsx`, `IssueCard.jsx`): filters, cards grouped by cause, click-to-highlight grid cells, acknowledge-with-reason modal.
  - `Publish` button with disabled state & tooltip listing exact failed checks.
- **Verification:** Backend API tests for 409 conflict, delta validation, acknowledge, and publish gate (`pytest`); frontend tests for cell edit popover, issue highlighting, and publish tooltip (`npm test`).

---

## Phase 8 — Change Management: Impact Preview, Stale Plans, Suggestions, Repair & Export
**Goal:** Complete local change handling, what-if previews, suggestions, bounded repair, revision drafts, CSV export, and audit history.
- **Backend:**
  - Stale detection (`input_hash` comparison, `STALE_PLAN` issue, `POST /plans/{id}/recheck`, change summary from `audit_log`).
  - What-if impact analysis (`POST /plans/{id}/impact`) simulating proposed leave/rule changes without DB writes.
  - `backend/app/engines/suggestions.py` + `GET /issues/{id}/suggestions` + `POST /plans/{id}/suggestions/apply` supporting `SWAP_WEEKLY_OFF`, `USE_BACKUP`, `CALL_IN_WITH_COMP_OFF`, `BORROW_FROM_POD`, `MOVE_LEAVE`, and `ACCEPT_RISK`, ranked by new blockers, policy violations, preferences, fairness, and churn.
  - `backend/app/engines/repair.py` + `POST /plans/{id}/repair` + `POST /plans/{id}/repair/apply` (freezes outside bounded region + locked cells, warm-starts from existing roster with stability penalty `200`, returns diff without saving until Apply).
  - `POST /plans/{id}/revise` (copies `PUBLISHED` or `DRAFT` into new `DRAFT` with `parent_plan_id`), `GET /plans/{id}/export?format=csv`, and `GET /audit`.
- **Frontend:**
  - `ImpactPreview.jsx` integrated into `Leaves` before approving.
  - `SuggestionList.jsx` with impact preview and one-click Apply in `Issues`.
  - `DiffViewer.jsx` + Apply/Discard flow for Repair.
  - Stale banner with `Re-check` (for drafts) / `Create revised draft` (for published plans), CSV export button, and `Audit.jsx`.
- **Verification:** Unit tests for `SuggestionEngine` and `RepairEngine`, API tests for impact/recheck/revise/export (`pytest`); frontend tests for `ImpactPreview` and `DiffViewer` (`npm test`).

---

## Phase 9 — Docker Packaging, Startup Seed, Documentation & Acceptance Verification
**Goal:** Production-ready single container, complete documentation, and verified acceptance criteria.
- Wire `SEED_ON_STARTUP=true` to run idempotent seeding automatically on startup when the DB is empty.
- Build and verify the multi-stage `Dockerfile` end-to-end (container serves `/health`, `/api/v1/*`, and React SPA).
- Verify all Acceptance Tests end-to-end:
  1. Generate a roster for the seeded month (< 30s, realistic coverage).
  2. Approve leave for sole 365-day resource -> `COVERAGE_GAP` -> ranked suggestions -> Apply closes gap.
  3. Manual edit breaking coverage shows new issue immediately and locks cell.
  4. Draft with open `BLOCKER` or stale draft cannot be published -> `Re-check` + fix/accept -> Publish succeeds.
  5. Editing a published roster creates a revised draft while published roster stays untouched until new draft is published.
  6. All `pytest` and `vitest` tests pass.
- Author deliverables: `README.md` (setup, run, test, Assumptions, cold-start note, Section 19's 8 answers, Section 21 approach note) and `DEMO.md` (following Section 18 demo script).
