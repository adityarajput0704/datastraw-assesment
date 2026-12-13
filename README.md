# Smart Roster Management System

A plain-language workforce roster management system for building, reviewing, fixing, and publishing monthly schedules across teams, clients, and work types. Built with Python/FastAPI, OR-Tools CP-SAT, SQLAlchemy 2.0, and React (JavaScript).

> **Documentation:** All design and planning documents live in [`docs/`](docs/):
> - [System Design Document](docs/SYSTEM_DESIGN.md)
> - [Implementation Plan](docs/implementation_plan.md)
> - [Demo Script](docs/DEMO.md)

## Approach Note

The system separates what a client needs (operating calendar and minimum daily staffing per work type) from what an employee does (a daily working or off entry), and builds schedules using a **two-stage OR-Tools CP-SAT solver**:
- **Stage 1** minimizes uncovered client-days and rest violations (`weekly_offs_cancelled = 0`, `max_consecutive_days <= 6`) to `OPTIMAL`, planning weekly offs jointly with client-level floater relief (`cover[f, c, d]` covering all open work types of a client on a day).
- **Stage 2** freezes Stage 1's optimal uncovered count and optimizes preferences, fairness, and fewer floater switches.

A single pure coverage module ([coverage.py](backend/app/engines/coverage.py)) powers the solver, `ValidationEngine`, `GET /plans/{id}/summary`, and `python -m app.report`. Plans are classified as `COMPLETE`, `CONDITIONAL` (waiting on setup approvals such as unassigned work types or leavers), or `NEEDS_CAPACITY`, and publishing is gated on the server until every blocker and setup proposal is resolved or accepted with a written reason.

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

Render deployment guide: [DEPLOY.md](DEPLOY.md). Deployment URL: `https://YOUR-SERVICE.onrender.com`.

---

## How to Demo in 4 Minutes

Walk through the automatically prepared next-month roster from **Home** using only UI buttons. The seeded December 2026 records remain available for the leave-impact example.

1. **0:00 — Open Home and review decisions:**
   - Point out the roster month, summary, and the three inbox sections: **Waiting for approval**, **Needs your judgement**, and **Done for you**. These show decisions waiting, risks needing a person, and completed automatic fixes.
   - Open **Schedule** (`/roster`) to see the prepared plan; use **Build new draft** only when a fresh draft is needed.
2. **0:45 — Review problems and risks:**
   - Open **Problems** (`/issues`) and switch between **Setup problems** and **Schedule problems**. Explain that setup issues need staffing decisions and schedule issues represent uncovered work or accepted risk.
   - Demonstrate a recommended **Apply this fix**, **See other options**, **Show on schedule**, or **Leave as is** with a written reason. Use **Auto-fix nearby shifts** to preview a repair before applying it.
3. **1:30 — Open Aarav's seeded leave and see the impact:**
   - Open **Leaves** and find **Aarav's** waiting request (`Mon 14 Dec` – `Wed 16 Dec` on `Glowbar`).
   - Click **See what happens if I approve** — point out the plain summary showing `Glowbar` would lose coverage on all 3 days and recommending **Isha**.
   - Click **Approve and cover with Isha** to approve the leave, re-check the draft, and assign Isha automatically.
4. **2:15 — Fix a problem and inspect the automatic-fix log:**
   - In **Problems**, review the open risk groups and try **Auto-fix nearby shifts**. The Home **Done for you** section summarizes automatic actions; **History** (`/audit`) records them with the rest of the audit trail.
   - In **Schedule**, hover a cell for its explanation, edit a weekly off, and inspect the updated problem count.
5. **3:15 — Publish and review history:**
   - Resolve open blockers or leave an unavoidable risk with a written reason. Publish when the server reports the plan is ready.
   - Open **History** to review the resulting audit entries in plain language.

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
