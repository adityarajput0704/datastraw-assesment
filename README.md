# Smart Roster Management System

A plain-language workforce roster management system for building, reviewing, fixing, and publishing monthly schedules across teams, clients, and work types. Built with Python/FastAPI, OR-Tools CP-SAT, SQLAlchemy 2.0, and React (JavaScript).

> **Documentation:** All design and planning documents live in [`docs/`](docs/):
> - [System Design Document](docs/SYSTEM_DESIGN.md)
> - [Implementation Plan](docs/implementation_plan.md)
> - [Demo Script](docs/DEMO.md)

## Approach Note

The system separates what a client needs (operating calendar and minimum daily staffing per work type) from what an employee does (a daily working or off entry), and builds schedules using an OR-Tools CP-SAT model that treats fixed facts, rest rules, client coverage, and preferences as strict priority tiers. An automatic backup pass fills any remaining gaps that eligible working backups can safely cover, and an independent `ValidationEngine` recomputes coverage from scratch, splits problems into **Setup** vs **Schedule**, groups them by root cause in plain English, and gates publishing until every blocker is fixed or left as is with a written reason.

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
# Backend (36 pytest unit, engine, scenario, and API tests)
cd backend && .venv/bin/pytest -v

# Frontend (15 Vitest tests including Ground Rule 2 No-Jargon verification + production build)
cd frontend && npm test && npm run build
```

### Docker (Single-Image Deployment)
The root `Dockerfile` runs a multi-stage build: Stage 1 compiles the React SPA into static assets, and Stage 2 installs Python 3.12 dependencies, copies `backend/`, copies the built static SPA to `/app/static`, runs `alembic upgrade head`, and starts FastAPI (`SEED_ON_STARTUP=true` seeds sample data automatically when the database is empty):
```bash
docker build -t smart-roster .
docker run -p 8000:8000 -e SEED_ON_STARTUP=true smart-roster
```
*(Note: If deployed on a free-tier hosting service, expect a cold-start delay on the first request after inactivity.)*

---

## How to Demo in 4 Minutes

Walk through the seeded **December 2026** roster from **Home** using only UI buttons:

1. **0:00 — Open Home & Build Draft:**
   - Start at **Home** (`December 2026 roster`). Point out the 3-step checklist, `Clients covered` metric, `Leave requests waiting: 1`, and `What needs your attention`.
   - Optionally open **Schedule** -> **Build new draft** -> **Build draft** to generate a fresh December 2026 version live in a few seconds (auto-cover runs automatically after the solver finishes).
2. **0:45 — Show the Problem Groups:**
   - Click **Problems** in the top bar (or `Fix problems` from Home) to show the **Setup problems (1)** (`Crestline ACC has nobody assigned`) and **Schedule problems (6)** (single-person weekly off on `Kinetix`/`Skyline`, Aditya's last working day on `Skyline CS`, Om starting mid-month on `Crestline NDR`, Ananya's leave on `PureLeaf CS` when backup `Vikram` is busy on `NovaCare`).
   - Show the **Why** line, **Recommended fix**, **See other options**, and **Show on schedule** links.
3. **1:30 — Open Aarav's Leave, See the Impact, Approve and Cover:**
   - Open **Leaves** and find **Aarav's** waiting request (`Mon 14 Dec` – `Wed 16 Dec` on `Glowbar`).
   - Click **See what happens if I approve** — point out the plain summary showing `Glowbar` would lose coverage on all 3 days and recommending **Isha**.
   - Click **Approve and cover with Isha** to approve the leave, re-check the draft, and assign Isha automatically.
4. **2:15 — Fix a Problem & Edit a Cell Manually:**
   - Return to **Problems**, fix remaining schedule gaps with one-click **Apply this fix** (e.g., assign backup or move leave) or fix **Crestline ACC** via **Assign someone to Crestline ACC** in **Team & Rules**.
   - Open **Schedule**, hover a box to show full-sentence tooltips, click any `W` or `WO` box to change it (`Weekly off` -> **Save & Lock**), and show the 🔒 lock icon plus instant problem count update. Click a red dot to show the side panel with **Apply this fix**.
5. **3:15 — Leave Unavoidable Gaps with a Reason & Publish:**
   - Back on **Problems**, for any remaining unavoidable gap, click **Leave as is**, enter a reason (e.g., `"Low-volume day covered by lead handover"`), and click **Save reason**.
   - Click **Publish** once blockers drop to 0, then show **History** recording every action as readable English sentences.

---

## Assumptions

- **Single company time zone (IST):** All dates are stored as calendar dates (`YYYY-MM-DD`) and formatted in the UI as `'Tue 1 Dec'`.
- **Past vs. current/future months:** Months before `2026-12` (e.g., `2026-11`) are read-only historical archives; new schedules can be built and customized from `2026-12` onward.
- **Whole-day rostering:** One `WORK` entry represents a full working day; `shift_start`/`shift_end` on assignments detect cross-client overlaps (`OVERLAPPING_SHIFT`).
- **Previous-month carry-in:** Consecutive-day streak checks at the start of a month inspect the latest `PUBLISHED` roster of the previous month; if none exists, employees start rested and `CARRY_IN_MISSING` (`INFO`) is emitted.
- **Role guard:** Version 1 uses a lightweight `X-Role` header (`MANAGER`, `POD_LEAD`) selectable from **Signed in as** in the header.
- **Partial-week weekly offs:** Cut weeks require `round(weekly_offs * counted_days / 7)` offs (`4 -> 1`, `3 -> 0` for `weekly_offs = 1`).
- **Deterministic solver:** Single-worker OR-Tools CP-SAT with fixed seed (`42`), optimal gap limit `0.0`, followed by pure `auto_cover_gaps` post-pass using `SuggestionEngine` ranking.

---

## Tell Us How You Think — Architecture & Design Q&A

### 1. How did you model employees, brands, processes, pods, and their relationships?
Brands (clients) own processes (`Brand 1---* Process`). Each process carries its own `CalendarProfile` (operating weekdays and holiday observance), `CalendarOverride` rows (special openings/closures), and `CoverageRule` rows (minimum staff by default, weekday, or specific date). Employees belong to a `Pod` (team, `Pod 1---* Employee`, with an optional `lead_employee_id`), hold a `role` (`AGENT`, `LEAD`, `FLOATER`), and connect to processes via `Assignment` records (`PRIMARY` / Main, `SHARED`, or `BACKUP`, with optional `allocation_pct`, `shift_start`/`shift_end`, and effective `start_date`/`end_date`). A brand is never directly tied to an employee; the relationship is derived through its processes, allowing one employee to cover all processes of a brand simultaneously (`PRIMARY`), split time (`SHARED`), or serve as cross-brand backup (`BACKUP`) without special cases.

### 2. How does your system generate a roster and determine whether it satisfies the required constraints?
A pure-Python `CalendarEngine` resolves per-process daily demand (`is_operating`, `required`) and per-employee day classification (`WORK`/`WEEKLY_OFF` free cells vs fixed `LEAVE`, `COMP_OFF`, `HOLIDAY_OFF`, `NON_OPERATING_OFF`, or locked cells). `PreflightEngine` surfaces structural setup and leave infeasibilities up front. `SolverEngine` builds an OR-Tools CP-SAT model over free cells with slack variables and tiered penalties so it always produces the best deterministic draft, followed by `auto_cover_gaps` to fill any remaining eligible backup gaps without violating rules. Afterward, an independent pure-Python `ValidationEngine` recomputes coverage and every rule from scratch against the saved entries; it is the sole authority on roster validity and gates publishing.

### 3. How did you handle the difference between single-resource brands and brands with multiple employees?
Both use the exact same domain model and solver pipeline. A single-resource brand simply has every process assigned `PRIMARY` to the same employee: when that employee works, they count as 1 toward every one of their `PRIMARY` processes simultaneously; when they are off, all of those processes lose coverage together. `PreflightEngine` flags 365-day single-resource processes (`SPOF_RISK`), and under `PROTECT_REST` the solver respects their weekly off and surfaces a `COVERAGE_GAP` unless a `BACKUP` covers it. Multi-employee brands share processes (`PRIMARY` or `SHARED`) and rely on `CoverageRule` minimums (e.g., Monday minimum 2) so the solver staggers weekly offs without dropping below required staffing.

### 4. What happens when an employee manages all processes for a brand but is unavailable on a required working day?
`ValidationEngine` opens a `COVERAGE_GAP` (or `UNAVOIDABLE_GAP` / `PROCESS_UNSTAFFED` for joiners/leavers) for each affected process on that date, grouped by shared root cause in the API and UI. Each group explains **what** is wrong, **why** (e.g., sole employee on weekly off, approved leave, or past last working day), and ranked **options** computed by `SuggestionEngine`: assigning a skilled `BACKUP` (`USE_BACKUP`), borrowing a team peer (`BORROW_FROM_POD`), calling in an employee with comp-off (`CALL_IN_WITH_COMP_OFF`), swapping a weekly off (`SWAP_WEEKLY_OFF`), proposing alternative leave dates (`MOVE_LEAVE`), or leaving it as is with a written reason (`ACCEPT_RISK`). Publishing remains blocked until every blocker is fixed or explained.

### 5. How does your system handle conflicting requirements or insufficient staffing?
Constraints follow four strict priority levels: (1) Fixed facts, (2) Rest rules, (3) Client coverage, (4) Soft goals. By default (`rest_vs_coverage = PROTECT_REST`), rest rules sit above client coverage so the solver never hides understaffing by silently cancelling an employee's weekly off; instead it yields a `COVERAGE_GAP` blocker for manager review. Switching `rest_vs_coverage` to `COVERAGE_FIRST` swaps Levels 2 and 3 so coverage wins and missing rest is surfaced as `WEEKLY_OFF_MISSING` or `MAX_CONSECUTIVE_EXCEEDED`. Preferences and weekend fairness sit at Level 4 and always yield to mandatory coverage and rest rules. Slack variables guarantee the solver always returns a roster and never fails silently.

### 6. Which parts of the process did you automate, and which did you leave under human control? Why?
- **Automated:** Calendar demand resolution, preflight feasibility checks, deterministic CP-SAT draft generation, post-solve safe backup auto-cover, independent validation and delta re-checking, stale plan detection via `input_hash`, leave impact simulation, suggestion ranking, and bounded local auto-fix diffs.
- **Human-controlled:** Approving or rejecting leaves, manual shift overrides (automatically locked so the system preserves them), choosing which fix to apply, leaving an unavoidable gap as is with a written reason, and publishing the official schedule.
- **Why:** Staffing trade-offs affect client commitments and employee rest, so accountability must stay with operations managers while the system handles complex constraint math and plain-English explanation.

### 7. If the company doubled its team and brand count, what would you change about your solution?
1. **Connected-component decomposition:** Partition the employee–process assignment graph into independent connected components (typically per team) and solve each component in parallel.
2. **Distributed job queue:** Move generation/repair jobs off the web process into a dedicated worker queue (e.g., Redis + RQ/Celery) with SSE updates.
3. **Database & caching:** Precompute/cache calendar resolution per month and run on PostgreSQL with connection pooling.
4. **Frontend virtualization & pagination:** Add row virtualization on the Schedule grid and server pagination on History logs.
5. **Security & governance:** Replace the `X-Role` header with JWT/SSO authentication, team-scoped permissions, and multi-step lead sign-off (`IN_REVIEW`).

### 8. If you had one additional week to work on this, what would you improve first?
1. **Batch multi-day fix apply:** Allow one click on a multi-day problem group to apply compatible fixes across every day in that group at once.
2. **True intraday shift scheduling:** Promote `shift_start`/`shift_end` from overlap checks to full shift-window coverage and handover validation.
3. **Approval & notifications:** Add team-lead review (`IN_REVIEW`), `.xlsx` export, and Slack/email alerts when leaves or team changes make a schedule stale.
4. **Expanded scenario fuzzing:** Add property-based tests over multi-month transitions and complex partial-week joiner/leaver interactions.
