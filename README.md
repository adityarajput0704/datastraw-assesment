# Smart Roster Management System

A plain-language workforce roster management system for building, reviewing, fixing, and publishing monthly schedules across teams, clients, and work types. Built with Python/FastAPI, OR-Tools CP-SAT, SQLAlchemy 2.0, and React (JavaScript).

> **Documentation:** All design and planning documents live in [`docs/`](docs/):
> - [System Design Document](docs/SYSTEM_DESIGN.md)
> - [Implementation Plan](docs/implementation_plan.md)
> - [Demo Script](docs/DEMO.md)

## Approach Note



# Smart Roster – Project Overview

## 1. The Problem

A company supports 30 client brands with 36 employees across 4 pods.

Most brands have only one person handling all their work, and each brand follows its own operating calendar.

This creates a problem: if that person takes a weekly off, the client may have nobody available to handle their work.

The goal is to build a roster that ensures **every client has the required coverage on every operating day**, without cancelling weekly offs or overworking employees.

## 2. How I Modelled It

I separated client requirements from employee availability.

- **Brand:** Represents a client.
- **Process:** Represents a type of work, such as Customer Support or NDR.
- **Operating Calendar:** Defines which days a process operates.
- **Minimum Staff:** Defines how many employees are needed for each process on each day.
- **Employee:** Belongs to a pod.
- **Assignment:** Connects employees to processes as main, shared or backup resources.

This separates demand (what clients need) from supply (which employees are available).

As a result, new brands, calendars and staffing rules can be added through data instead of changing the code.

## 3. How a Roster Is Built

The roster generation process has five main steps.

### Step 1: Preflight Checks

Before generating a roster, the system checks for setup problems.

For example:
- A process has no assigned employee.
- A required staffing rule is missing.
- An assignment is incomplete.

These problems are identified before the solver starts.

### Step 2: Stage 1 – Coverage Solver

The system uses Google OR-Tools CP-SAT to decide who works on each day.

It plans weekly offs and floater coverage together so that clients remain covered when their assigned employees are off.

A floater can cover all the processes of one client within a day.

### Step 3: Stage 2 – Optimisation

Once the coverage requirements are satisfied, the second stage improves the roster.

It focuses on:
- Employee preferences.
- Fair distribution of work.
- Reducing unnecessary floater switches.

The coverage decisions from Stage 1 are frozen, so Stage 2 cannot break them.

### Step 4: Independent Validation

After generating the roster, an independent validator checks it again.

It recalculates coverage from scratch using a shared coverage module.

The system does not blindly trust the solver's output.

### Step 5: Plan Status

Based on the results, the roster receives one of three statuses:

- **Complete:** All required coverage rules are satisfied.
- **Conditional:** The plan is waiting for setup approvals.
- **Needs Capacity:** Available employees are not enough, and the system reports the additional staffing required.

## 4. Rules and Priorities

The system follows a clear priority order:

1. Fixed facts, such as approved leave and closed days.
2. Rest rules, including weekly offs and a maximum of 6 consecutive working days.
3. Client coverage requirements.
4. Employee preferences and fairness.

Weekly offs are never cancelled to solve a staffing shortage.

If there are not enough employees, the system reports the capacity gap and suggests additional staffing instead of overworking people.

## 5. How the Manager Uses the System

The manager gets a focused list of decisions that need attention.

These include:
- Setup approvals.
- Leave requests.
- Coverage risks.
- Staffing proposals.

Each decision includes a recommended action.

Other features include:

- **Leave Impact:** Shows how a leave request affects coverage before approval.
- **Manual Edits:** Locks a roster cell so that automatic changes do not overwrite it.
- **Publish Validation:** The server checks the roster before publishing and blocks publishing while decisions are pending.
- **Stale Plan Detection:** Changes to setup data, leaves or holidays mark existing plans as stale.
- **Roster Versioning:** A published roster is never edited directly. Any changes create a revised draft.

## 6. Technical Architecture

### Backend
- Python
- FastAPI
- SQLAlchemy
- Alembic
- Google OR-Tools CP-SAT

Roster generation runs as a background job. The frontend polls the backend to check its progress and retrieve the result.

### Frontend
- React
- JavaScript

All pages use the same summary numbers to maintain consistency across the application.

### Roles and Permissions

The system supports three roles:

- Team Member
- Pod Lead
- Operations Manager

Permissions are enforced on the backend. The frontend also displays unavailable actions as disabled buttons.

The current implementation uses a demo role switcher rather than a real authentication system.

### Deployment
- One Docker image serves both the API and the built frontend.
- SQLite is used by default.
- PostgreSQL can be enabled through an environment variable.

## 7. How I Tested It

I used multiple approaches to verify the system.

### Solver Testing

On the demo dataset, 15 roster generation runs were performed across 3 months and 5 random seeds.

All runs achieved:
- Full client coverage.
- No cancelled weekly offs.
- No working streak longer than 6 days.

### Random Dataset Testing

I tested 200 randomly generated datasets to check whether the solver and independent validator agreed on coverage.

### Automated Tests

Tests cover:
- Role-based permissions.
- Publishing restrictions.
- Setup approval workflows.
- Roster generation and validation.

## 8. Known Limitations

The system has a few limitations:

1. **Limited Floater Capacity:** Floaters have little spare capacity during busy weeks. Multiple leaves in the same week can still create coverage gaps, which the system reports.
2. **Demo Authentication:** Roles currently use a demo switcher instead of a real login system.
3. **SQLite Persistence:** SQLite data resets on redeployment in the current hosting setup.
4. **Hosting Performance:** Free hosting can have cold starts and slower roster generation.



---

## Screen & UI Overview (Screenshot Notes)

1. **Home (`/`):** A 3-step guided checklist for the selected month (`December 2026 roster`):
   - **Check the inputs** -> jumps directly to `Fix setup` or `Review leaves`
   - **Build the schedule** -> `Build draft` or `Open schedule`
   - **Fix problems and publish** -> `Fix problems (N)`
   - Includes a plain-word status banner (green when ready/published, amber when problems block publishing, grey when no draft exists), 4 summary cards, and **What needs your attention** listing up to 5 grouped problems with one-click `Fix` links.
2. **Schedule (`/roster`):** One interactive grid with five views (`Everyone (by team)`, `One team`, `One client`, `One process`, `One person`), client names under each person, `Lead` and `Floater` tags with tooltips, full-sentence cell tooltips, an always-visible 9-item legend, `Show only problem days` toggle, `N problems. Next problem >` jumper, a slide-over side panel when clicking any red problem dot, and an auto-locking manual shift popover (`Working`, `Weekly off`, `Called in (works on a day off, comp-off owed)`).
3. **Problems (`/issues`):** Separated into **Setup problems** (fixed in `Team & Rules`) and **Schedule problems** (fixed on the draft). Each grouped card shows what is wrong, why, a green **Apply this fix** button for the top-ranked fix, **See other options**, **Show on schedule**, and **Leave as is** (requiring a written reason). Also offers **Auto-fix nearby shifts**, **Check again**, and **Publish**.
4. **Leaves (`/leaves`):** Plain-date leave list (`Tue 1 Dec` style). Pending requests show **See what happens if I approve**, revealing uncovered client days and **Approve and cover with [Name]**, **Approve anyway**, or **Reject**.
5. **Client Coverage (`/coverage`):** Colour-first matrix grouped and collapsible by client, defaulting to **Show only clients with problems**, printing numbers only on gap boxes (`Missing 1`), with full-sentence hover explanations.
6. **Team & Rules (`/setup`):** Nine tabs with a one-line explanation at the top of each tab, `Main` / `Shared` / `Backup` assignment tooltips, and plain-language settings.
7. **History (`/audit`) & Global Help:** Chronological log rendered as plain sentences (`Show details` expands raw JSON on demand), plus a **How this works** 8-step guide & mini glossary in the top header and a `?` help icon next to every page title.

---

## Setup & Running (Local Development)

### Local setup

Requirements: Python 3.12 and Node.js 20.

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp ../.env.example .env
```

For seeded local data, set `SEED_ON_STARTUP=true` in `.env`, then run:

```bash
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

In another terminal, run the Vite development server:

```bash
cd frontend
npm ci
npm run dev
```

### Running Tests
```bash
# Backend
cd backend && .venv/bin/python -m pytest -q

# Optional proof report
cd backend && .venv/bin/python -m app.report --month 2027-01 --seed 42

# Frontend tests and production build
cd frontend && npm test && npm run build
```

### Docker

The root multi-stage Dockerfile builds the React SPA with Node 20, installs the Python 3.12 backend and serves both from one non-root container. It runs migrations before starting one Uvicorn worker. With `SEED_ON_STARTUP=true`, it seeds an empty database and prepares the next month's plan in a background solver job.

```bash
docker build -t smart-roster .
docker run --rm -p 8000:8000 -e SEED_ON_STARTUP=true smart-roster
```

Open `http://localhost:8000`; `/health` is the container health endpoint and `/api/v1/docs` is the API reference.

### Architecture overview

- FastAPI serves the React single-page app and versioned API routes under `/api/v1`.
- SQLAlchemy 2.0 and Alembic manage SQLite by default, with PostgreSQL supported through `DATABASE_URL`.
- Plan generation uses the existing OR-Tools CP-SAT solver and persisted solver-job polling; APScheduler runs as a single in-process scheduler.
- Vite compiles the JavaScript frontend during the Docker build. FastAPI serves the static build and falls back to `index.html` for client-side routes.

### Deployment

Render deployment guide: [DEPLOY.md](DEPLOY.md). Deployment URL: `https://smart-roster-86kp.onrender.com/roster`.

---


## Assumptions

- **Single company time zone (IST):** All dates are stored as calendar dates (`YYYY-MM-DD`) and formatted in the UI as `'Tue 1 Dec'`.
- **Past vs. current/future months:** Months before `2026-12` (e.g., `2026-11`) are read-only historical archives; new schedules can be built and customized from `2026-12` onward.
- **Whole-day rostering:** One `WORK` entry represents a full working day; `shift_start`/`shift_end` on assignments detect cross-client overlaps (`OVERLAPPING_SHIFT`).
- **Previous-month carry-in:** Consecutive-day streak checks at the start of a month inspect the latest `PUBLISHED` roster of the previous month; if none exists, employees start rested and `CARRY_IN_MISSING` (`INFO`) is emitted.
- **Role guard:** Uses `X-Role` (`OPS_MANAGER`, `POD_LEAD`, `TEAM_MEMBER`), `X-Employee-Id`, and `X-Pod-Id` headers selectable from **Viewing as** in the header, enforced on every backend route and disabled with tooltips in the UI.
- **Partial-week weekly offs:** Cut weeks require `round(weekly_offs * counted_days / 7)` offs (`4 -> 1`, `3 -> 0` for `weekly_offs = 1`).
- **Deterministic two-stage solver:** Single-worker OR-Tools CP-SAT with fixed seed (`42`), Stage 1 coverage/rest to `OPTIMAL` (gap limit `0.0`), Stage 2 freezing Stage 1's uncovered count while optimizing preferences and fairness.
- **Never cancel weekly offs:** `PROTECT_REST` is enforced; working a 7th day or cancelling a weekly off is never used as an automatic fix.

---

## Tell Us How You Think — Architecture & Design Q&A

### 1. How did you model employees, brands, processes, pods, and their relationships?
Brands (clients) own processes (`Brand 1---* Process`). Each process carries its own `CalendarProfile` (operating weekdays and holiday observance), `CalendarOverride` rows (special openings/closures), and `CoverageRule` rows (minimum staff by default, weekday, or specific date). Employees belong to a `Pod` (team, `Pod 1---* Employee`, with an optional `lead_employee_id`), hold a `role` (`AGENT`, `LEAD`, `FLOATER`), and connect to processes via `Assignment` records (`PRIMARY` / Main, `SHARED`, or `BACKUP`, with optional `allocation_pct`, `shift_start`/`shift_end`, and effective `start_date`/`end_date`). A brand is never directly tied to an employee; the relationship is derived through its processes, allowing one employee to cover all processes of a brand simultaneously (`PRIMARY`), split time (`SHARED`), or serve as cross-brand backup (`BACKUP`) without special cases.

### 2. How does your system generate a roster and determine whether it satisfies the required constraints?
A pure-Python `CalendarEngine` resolves per-process daily demand and per-employee day classification (`WORK`/`WEEKLY_OFF` free cells vs fixed `LEAVE`, `COMP_OFF`, `HOLIDAY_OFF`, `NON_OPERATING_OFF`, or locked cells). `SolverEngine` runs a two-stage OR-Tools CP-SAT model: **Stage 1** minimizes uncovered client-days and rest violations (`weekly_offs_needed`, `max_consecutive_days <= 6`) to `OPTIMAL`, planning weekly offs jointly with client-level floater relief (`cover[f, c, d]` covering all open work types of a client on a day); **Stage 2** freezes Stage 1's uncovered count and optimizes preferences, fairness, and fewer floater switches. Afterward, an independent pure-Python `ValidationEngine` using the single `coverage.py` module (`required`, `supply`, `uncovered`) recomputes all rules from scratch; it is the sole authority on roster validity and gates publishing via `GET /plans/{id}/summary` (`COMPLETE`, `CONDITIONAL`, or `NEEDS_CAPACITY`).

### 3. How did you handle the difference between single-resource brands and brands with multiple employees?
Both use the exact same domain model and solver pipeline. A single-resource brand simply has every process assigned `PRIMARY` to the same employee: when that employee works, they count as 1 toward every one of their `PRIMARY` processes simultaneously; when they are off, all of those processes lose coverage together. `PreflightEngine` flags 365-day single-resource processes (`SPOF_RISK`), and under `PROTECT_REST` the solver respects their weekly off and surfaces a `COVERAGE_GAP` unless a `BACKUP` covers it. Multi-employee brands share processes (`PRIMARY` or `SHARED`) and rely on `CoverageRule` minimums (e.g., Monday minimum 2) so the solver staggers weekly offs without dropping below required staffing.

### 4. What happens when an employee manages all processes for a brand but is unavailable on a required working day?
`ValidationEngine` opens a `COVERAGE_GAP` (or `UNAVOIDABLE_GAP` / `PROCESS_UNSTAFFED` for joiners/leavers) for each affected process on that date, grouped by shared root cause in the API and UI. Each group explains **what** is wrong, **why** (e.g., sole employee on weekly off, approved leave, or past last working day), and ranked **options** computed by `SuggestionEngine`: assigning a skilled `BACKUP` (`USE_BACKUP`), borrowing a team peer (`BORROW_FROM_POD`), calling in an employee with comp-off (`CALL_IN_WITH_COMP_OFF`), swapping a weekly off (`SWAP_WEEKLY_OFF`), proposing alternative leave dates (`MOVE_LEAVE`), or leaving it as is with a written reason (`ACCEPT_RISK`). Publishing remains blocked until every blocker is fixed or explained.

### 5. How does your system handle conflicting requirements or insufficient staffing?
Constraints follow four strict priority levels: (1) Fixed facts, (2) Rest rules, (3) Client coverage, (4) Soft goals. Rest rules (`PROTECT_REST`) always sit above client coverage so the system never cancels an employee's weekly off or exceeds `max_consecutive_days` (6) to hide understaffing. Instead, if relief capacity or skills are insufficient, Stage 1 proves the exact shortfall (`NEEDS_CAPACITY`), `CapacityPlanner` computes weekly relief demand vs floater availability, and `ValidationEngine` emits plain-English gap cards with ranked suggestions. Preferences and weekend fairness sit at Level 4 and always yield to mandatory coverage and rest rules.

### 6. Which parts of the process did you automate, and which did you leave under human control? Why?
- **Automated:** Calendar demand resolution, preflight setup detection, deterministic two-stage CP-SAT draft generation, client-level floater relief, event-driven re-checking and bounded local repair on domain changes, daily APScheduler (`Asia/Kolkata`) next-month draft building, leave impact simulation, and suggestion ranking.
- **Human-controlled:** Approving or rejecting leaves, approving setup proposals (`CONDITIONAL` -> `COMPLETE`), team-lead pod roster sign-off (`REVIEW` -> `READY`), manual shift overrides (auto-locked), leaving an unavoidable gap as is with a written reason, and publishing the official schedule (`OPS_MANAGER` only).
- **Why:** Automation handles the combinatorial scheduling math and safe repairs, while managers and team leads retain accountability for people decisions, staffing changes, and client risk acceptance.

### 7. If the company doubled its team and brand count, what would you change about your solution?
1. **Pod / connected-component decomposition:** Partition the employee–process assignment graph into independent pods/components and solve them in parallel, reserving cross-pod floaters in a fast second coordination pass.
2. **Distributed job queue:** Move generation/repair jobs off the web process into a dedicated worker queue (e.g., Redis + RQ/Celery) with SSE progress updates.
3. **Database & caching:** Run on PostgreSQL with connection pooling and cache monthly calendar snapshots.
4. **Frontend virtualization & pagination:** Add row virtualization on the Schedule grid and server-side pagination on History logs.
5. **Production SSO:** Replace the header role switcher (`X-Role`, `X-Employee-Id`, `X-Pod-Id`) with JWT/SSO authentication while keeping the same backend permission guards.

### 8. If you had one additional week to work on this, what would you improve first?
1. **Virtual-floater capacity proof in UI:** Surface the CP-SAT virtual-floater minimum-staffing proof directly as one-click hiring/allocation cards whenever a month returns `NEEDS_CAPACITY`.
2. **True intraday shift scheduling:** Promote `shift_start`/`shift_end` from overlap checks to full shift-window coverage and handover validation.
3. **External notifications & exports:** Add `.xlsx` export and Slack/email alerts alongside the in-app notification bell.
4. **Expanded multi-month fuzzing:** Add property-based tests over multi-month transitions, rolling carry-in streaks, and complex partial-week joiner/leaver interactions.

## Known limits

- relief floaters have little spare capacity in busy weeks
- roles use a demo switcher, not a real login
- SQLite data resets on redeploy (use Postgres for persistence)
- free hosting has a cold start and a slow solver
