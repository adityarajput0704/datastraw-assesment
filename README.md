# Smart Roster Management System

A browser-based workforce roster management system for planning, generating, validating, and managing monthly rosters across pods, brands, and processes. Built with Python/FastAPI, OR-Tools CP-SAT, SQLAlchemy 2.0, and React (JavaScript).

> **Documentation:** All design and planning documents live in [`docs/`](docs/):
> - [System Design Document](docs/SYSTEM_DESIGN.md)
> - [Implementation Plan](docs/implementation_plan.md)
> - [Demo Script](docs/DEMO.md)

## Approach Note

The system separates what a brand needs (operating calendar and coverage rules per process) from what an employee does (a daily work or off entry), and generates the roster with an OR-Tools CP-SAT model that treats coverage, weekly offs, and preferences as tiered constraints. An independent validation engine recomputes coverage and flags every gap with its cause and ranked fixes, so the manager can edit, repair locally after a leave, and publish only when blockers are resolved or consciously accepted. The stack is Python and FastAPI on the back end with a JavaScript React front end, deployed as a single container with seeded sample data.

---

## Setup & Running (Local Development)

### Backend
```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp ../.env.example .env
alembic upgrade head
python -m app.seed
uvicorn app.main:app --reload --port 8000
```

### Frontend
```bash
cd frontend
npm install
npm run dev
```

### Running Tests
```bash
# Backend
cd backend && pytest

# Frontend
cd frontend && npm test
```

### Docker
```bash
docker build -t smart-roster .
docker run -p 8000:8000 -e SEED_ON_STARTUP=true smart-roster
```
*(Note: If deployed on a free-tier hosting service, expect a cold-start delay on the first request after inactivity.)*

---

## Assumptions

- **Single company time zone (IST):** All dates are plain calendar dates (`YYYY-MM-DD`).
- **Past vs. current/future months:** Months before the current calendar month (e.g., `2026-11`) are read-only historical archives for viewing previous published rosters; new schedules can be generated and customized from the current month (`2026-12`) onward.
- **Whole-day rostering:** One `WORK` entry represents a full working day; `shift_start`/`shift_end` on assignments are used strictly to detect cross-brand overlaps (`OVERLAPPING_SHIFT`).
- **Previous-month carry-in:** Consecutive-day streak checks at the start of a month look up the last `max_consecutive_days` days from the latest `PUBLISHED` roster of the previous month; if none exists, employees start rested and `CARRY_IN_MISSING` (`INFO`) is emitted.
- **Role guard:** Version 1 uses a lightweight `X-Role` request header (`MANAGER`, `POD_LEAD`) for approval and publish actions instead of full authentication.
- **Partial-week weekly offs:** Cut weeks (month boundaries or approved leaves) require `round(weekly_offs * counted_days / 7)` offs, where Python's standard round-half-to-even or standard nearest integer matches `4 -> 1` and `3 -> 0` for `weekly_offs = 1`.
- **Single-worker deterministic solver:** With `solver_workers = 1` and a fixed `solver_random_seed`, OR-Tools CP-SAT runs with `interleave_search = True` and `relative_gap_limit = 0.0` (20s time limit) so full-month generation is both 100% deterministic and proves optimality in ~4 seconds without leaving redundant backup assignments.

---

## Tell Us How You Think — Architecture & Design Q&A

*(Updated continuously as each phase is implemented.)*

### 1. How did you model employees, brands, processes, pods, and their relationships?
Brands own processes (`Brand 1---* Process`). Each process carries its own `CalendarProfile` (operating weekdays and holiday observance), `CalendarOverride` rows (special openings/closures), and `CoverageRule` rows (minimum staff by default, weekday, or specific date). Employees belong to a `Pod` (`Pod 1---* Employee`, with one optional `lead_employee_id`), hold a `role` (`AGENT`, `LEAD`, `FLOATER`), and connect to processes via `Assignment` records (`PRIMARY`, `SHARED`, or `BACKUP`, with optional `allocation_pct`, `shift_start`/`shift_end`, and effective `start_date`/`end_date`). A brand is never directly tied to an employee; the relationship is derived through its processes, allowing one employee to cover all processes of a brand simultaneously (`PRIMARY`), split time (`SHARED`), or serve as cross-brand backup (`BACKUP`) without special cases.

### 2. How does your system generate a roster and determine whether it satisfies the required constraints?
A pure-Python `CalendarEngine` resolves per-process daily demand (`is_operating`, `required`) and per-employee day classification (`WORK`/`WEEKLY_OFF` free cells vs fixed `LEAVE`, `COMP_OFF`, `HOLIDAY_OFF`, `NON_OPERATING_OFF`, or locked cells). `PreflightEngine` surfaces structural infeasibilities (`UNAVOIDABLE_GAP`, `PROCESS_UNSTAFFED`, `PROCESS_UNDERSTAFFED`, `SPOF_RISK`) up front. `SolverEngine` builds an OR-Tools CP-SAT model over free cells with slack variables (`missing`, `rest_short`, `streak_over`) and tiered penalties so it always produces the least-bad deterministic roster. Afterward, an independent pure-Python `ValidationEngine` recomputes coverage and every rule from scratch against the saved entries; it is the sole authority on roster validity and gates publishing.

### 3. How did you handle the difference between single-resource brands and brands with multiple employees?
Both use the exact same domain model and solver pipeline. A single-resource brand simply has every process assigned `PRIMARY` to the same employee: when that employee works, they count as 1 toward every one of their `PRIMARY` processes simultaneously; when they are off, all of those processes lose coverage together. `PreflightEngine` flags 365-day single-resource processes with `SPOF_RISK` (`INFO`), and under `PROTECT_REST` the solver respects their weekly off and surfaces a `COVERAGE_GAP` (`BLOCKER`) unless a `BACKUP` covers it. Multi-employee brands share processes (`PRIMARY` or `SHARED`) and rely on `CoverageRule` minimums (e.g., Monday min 2) so the solver staggers weekly offs without dropping below required staffing.

### 4. What happens when an employee manages all processes for a brand but is unavailable on a required working day?
`ValidationEngine` opens a `COVERAGE_GAP` (or `UNAVOIDABLE_GAP` during preflight if no eligible staff can cover) for each affected process on that date, grouped by shared root cause in the UI. Each issue explains **what** is uncovered, **where** (brand, process, date), **why** (e.g., sole employee on approved leave or weekly off), **impact** (every process and brand affected by that employee), and **options** ranked by `SuggestionEngine`: assigning a skilled `BACKUP` (`USE_BACKUP`), borrowing a pod peer (`BORROW_FROM_POD`), calling in an employee with comp-off (`CALL_IN_WITH_COMP_OFF`), swapping a weekly off (`SWAP_WEEKLY_OFF`), proposing alternative leave dates (`MOVE_LEAVE`), or acknowledging the gap with a written reason (`ACCEPT_RISK`). Publishing remains blocked until every `BLOCKER` is resolved or explicitly accepted.

### 5. How does your system handle conflicting requirements or insufficient staffing?
Constraints follow four strict priority levels: (1) Fixed facts, (2) Rest rules, (3) Client coverage, (4) Soft goals. By default (`rest_vs_coverage = PROTECT_REST`), rest rules sit above client coverage so the solver never hides understaffing by silently cancelling an employee's weekly off; instead it yields a `COVERAGE_GAP` `BLOCKER` for manager review. Switching `rest_vs_coverage` to `COVERAGE_FIRST` swaps Levels 2 and 3 so coverage wins and missing rest is reported as `WEEKLY_OFF_MISSING` (`BLOCKER`) or `MAX_CONSECUTIVE_EXCEEDED` (`WARNING`). Preferences and pod weekend fairness sit at Level 4 and always yield to mandatory coverage and rest rules. Because all mandatory constraints have slack variables in CP-SAT, the solver always returns a roster and never fails silently.

### 6. Which parts of the process did you automate, and which did you leave under human control? Why?
- **Automated:** Calendar demand resolution, preflight feasibility detection, deterministic CP-SAT draft generation, independent rule validation and delta re-checking, stale plan detection via `input_hash`, what-if impact analysis, suggestion ranking, and bounded local repair diffs.
- **Human-controlled:** Approving or rejecting leaves, manual cell overrides (which automatically lock cells), choosing which suggestion or repair diff to apply, accepting an unavoidable `BLOCKER` with a written reason, and publishing the official roster.
- **Why:** Staffing trade-offs involve client SLAs and employee rest compliance, where accountability must remain with the manager. The system computes exact facts, highlights trade-offs, and keeps manual overrides protected while the manager makes final commitments.

### 7. If the company doubled its team and brand count, what would you change about your solution?
1. **Connected-component decomposition:** Partition the employee–process assignment graph into independent connected components (typically per pod) and solve each component in parallel.
2. **Distributed job queue:** Move background generation/repair jobs off the web process into a dedicated worker queue (e.g., Redis + RQ/Celery) with Server-Sent Events (SSE) instead of 1-second polling.
3. **Database & caching:** Precompute/cache calendar resolution per month, optimize batch entry queries, and move fully to PostgreSQL with connection pooling.
4. **Frontend scaling:** Enable `react-window` row virtualization on `RosterGrid` when rows exceed ~100 and add server-side pagination/filtering for audit logs and issues.
5. **Security & governance:** Replace the `X-Role` header with JWT/SSO authentication, pod-scoped RBAC, and multi-step pod-lead approval (`IN_REVIEW`).

### 8. If you had one additional week to work on this, what would you improve first?
1. **Engine confidence:** Expand scenario and randomized property-based test suites against historical multi-month rosters and edge-case shift patterns.
2. **True intraday shift scheduling:** Promote `shift_start`/`shift_end` from overlap detection to full shift-window coverage and handover checks.
3. **Approval & notification workflow:** Add the `IN_REVIEW` pod-lead sign-off workflow, Excel (`.xlsx`) export, and Slack/email alerts when a published roster becomes stale.
4. **Preference & leave intelligence:** Track historical comp-off/leave patterns and add an optional natural-language summary layer over deterministic `Issue.details` (display only, never decision-making).

---

## Project Build Status
- [x] Phase 0: Scaffold (FastAPI, React/Vite JS, Dockerfile, `.env.example`, `docs/`, `README.md`)
- [x] Phase 1: Data layer, CRUD routers, Alembic migration, and idempotent seed script (`4 pods`, `36 employees`, `30 brands`, `62 processes`, `14 holidays`, `7 leaves`)
- [x] Phase 2: Pure `CalendarEngine` and immutable `Snapshot` repository (`is_operating`, `required`, `employee_can_work`, day classification, partial-week `round(weekly_offs * counted_days / 7)`)
- [x] Phase 3: Pure `ValidationEngine` with all 18 issue codes, delta validation by scope, fingerprint matching, and acceptance-reopening on `details_hash` changes
- [x] Phase 4: `PreflightEngine`, OR-Tools CP-SAT `SolverEngine`, background job runner, `/plans`, `/jobs/{id}`, `/plans/{id}/roster` (5 views), and `/plans/{id}/coverage`
- [x] Phase 5: Frontend Setup and Leaves screens (React JS, React Hook Form + Zod, TanStack Query, assignment delete pre-check)
- [x] Phase 6: Roster page (`RosterGrid` with 5 views, `CoverageStrip`, status colours, issue markers, job polling), `Coverage` heatmap, and `Dashboard`
- [x] Phase 7: Manual edits (`CellPopover`, auto-lock, HTTP 409 concurrency, delta validation toast), `Issues` page with grouped cards & BLOCKER accept-with-reason, and server-enforced `Publish` gate
- [x] Phase 8: Leave what-if impact preview (`ImpactPreview`), stale plan `Re-check`, `SuggestionEngine` + Apply, `RepairEngine` + `DiffViewer` + Apply, revised drafts, CSV export, and `Audit` page
- [x] Phase 9: Multi-stage Docker verification, `SEED_ON_STARTUP=true`, end-to-end acceptance tests, `docs/DEMO.md`, and complete `README.md`
