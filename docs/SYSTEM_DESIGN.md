# Smart Roster Management System: System Design Document

**Stack:** Python 3.12, FastAPI, SQLAlchemy 2.0, OR-Tools CP-SAT, PostgreSQL (SQLite for local dev), React (JavaScript only, no TypeScript), Vite

**Purpose:** Complete design for the Datastraw internship assessment: a browser-based tool that plans, generates, validates and manages monthly rosters across brands, processes and pods.

**How to read this document:** Section 1 explains the goal and the key terms. Section 2 shows the whole flow from start to finish. Section 3 is the rulebook. Sections 4 to 9 explain the design. Sections 10 to 18 cover the API, screens, sample data, code layout, tests, deployment and build plan. Section 19 has the README answers.

---

## 1. Purpose and Scope

### 1.1 The problem

A company runs support and operations work for many online brands. The work types are Customer Support, Abandoned Cart Conversions, Retention and Non-Delivery Reports. About 36 employees work in 4 pods. About 80% of brands have one person who handles everything. The other brands have two or three people.

Every month a manager must decide who works and who is off on each day, so that every brand is covered on the days it needs service. This is hard because each brand has its own calendar, and one weekly off can leave a whole brand with nobody.

### 1.2 Goals, in order of importance

1. A roster must never look valid when a required day is not covered.
2. Every problem must say what is wrong, where, why, and what could fix it.
3. A manager can change brands, processes, rules and holidays without changing code.
4. A change (for example a new leave) is fixed locally. The whole roster is not rebuilt.
5. The manager makes the final decisions. The system suggests and checks.

### 1.3 Key terms

| Term | Simple meaning |
| --- | --- |
| Brand | A client company we serve, for example Glowbar. |
| Process | A type of work for a brand: Customer Support (CS), Abandoned Cart Conversions (ACC), Retention (RET), Non-Delivery Reports (NDR). A brand has one or more processes. |
| Pod, pod lead | A group of employees, and the employee who manages it. |
| Assignment | A link that says an employee works on a process. Its type is PRIMARY, SHARED or BACKUP (see 3.3). |
| Operating calendar | The days a process needs service, for example every day of the year, or every day except public holidays. |
| Minimum staff | The number of people a process needs working on an operating day. The default is 1. |
| Coverage | The number of people actually working on a process on a day. |
| Coverage gap | A day when coverage is lower than the minimum staff. |
| Roster (plan) | The plan for one month. It has one entry per employee per day. |
| Entry | One cell of the roster: the status of one employee on one date, for example WORK. |
| Weekly off | A day of rest in each week. |
| Call-in | A manager asks an employee to work on a day that was their weekly off. The employee earns a comp-off. |
| Comp-off | A day off given in return for working on a public holiday or on a called-in day. |
| Issue | A problem the system finds in a roster. Severity is BLOCKER, WARNING or INFO. |
| Locked cell | A cell the manager has fixed. The system never moves it. |
| Draft, Published | A draft can change freely. A published roster is the official one. |
| Stale plan | A plan that was made before some of its input data changed. |
| Solver | The part that builds the draft roster using a maths method (section 7). |

Severity meanings: a **BLOCKER** stops publishing unless the manager accepts it with a written reason. A **WARNING** should be reviewed but does not stop publishing. An **INFO** is a note.

### 1.4 What is in version 1 and what is future

| Area | Version 1 (build now) | Future (not now) |
| --- | --- | --- |
| Setup data | Add, edit, remove all data in the screens | Bulk import from CSV or Excel |
| Roster creation | Automatic monthly draft | Compare several alternative plans side by side |
| Checking | All issue types, publish check | Plain-language explanations written by an AI model (text only) |
| Changes | Leave impact preview, suggestions, local repair | Automatic regeneration after every approved leave |
| Editing | Cell edits with instant checks, locked cells | Drag and drop, bulk edits |
| Views | Company, pod, brand, process, employee | Calendar sync |
| Publishing | Draft to Published; one published roster per month | Pod lead approval step, notifications when a published roster changes |
| Export | CSV | Excel, Google Sheets |
| Users | One manager with a simple role flag | Real login, permissions per pod |
| Time of day | Whole days only. Optional shift times only detect overlaps | Hour-by-hour shift planning |
| Leave balances | Comp-off balance only | Full leave quotas (casual, sick) |

The design in this document builds only the Version 1 column. Future items are listed so the design does not block them.

---

## 2. How the System Works, Start to Finish

The system follows eight steps. Steps 1 and 2 are manager input. Steps 3 to 5 are automatic. Steps 6 and 7 are manager decisions. Step 8 repeats the cycle when something changes.

```
 1 SET UP        2 MONTH INPUTS      3 PRE-CHECK       4 GENERATE
 team, brands,   holidays, leaves,   can the month     draft roster
 rules           rule changes        work at all?     (solver)
                                                          |
 7 PUBLISH   <--  6 FIX OR ACCEPT  <--  5 REVIEW  <------+
 (publish check)  suggestions, edits,    problems list,
      |           reasons                5 views
      |
 8 LATER CHANGE --> plan marked STALE --> re-check or repair --> new draft --> back to 7
```

### Step 1. Set up the team, brands and rules

The manager does this once, and updates it when things change. Nothing here needs a code change.

| What the manager enters | Where | Example |
| --- | --- | --- |
| Pods and pod leads | Setup, Pods | Pod Alpha, lead Neha |
| Employees | Setup, Employees | Aarav, Pod Alpha, skills CS and NDR, prefers Sunday off, joined 1 Jan |
| Brands and processes | Setup, Brands and Processes | Glowbar has CS, ACC and NDR |
| Operating calendar for each process | Setup, Calendars | Glowbar CS uses ALWAYS\_365 |
| Minimum staff | Setup, Coverage Rules | Default 1. Monday needs 2. |
| Assignments | Setup, Assignments | Aarav is PRIMARY on all three Glowbar processes |
| Global rules | Setup, Settings | 1 weekly off per week, at most 6 days in a row |

When the manager saves a change, the system warns about side effects. For example, removing an assignment shows which process would have nobody.

### Step 2. Enter the month's information

- **Public holidays** for the month.
- **Leave requests.** A request starts as PENDING. The manager approves or rejects it. Only approved leaves are used to build the roster.
- **Comp-off days** that employees will take.
- **Special openings or closures** for a process, for example a sale-day opening.
- **Joiners and leavers** (join date or last working day).
- **New staffing rules**, for example a brand now needs 2 people on Mondays.

Tip: approve or reject pending leaves before generating the roster.

### Step 3. Pre-check the month (Preflight)

When the manager picks a month, the system first looks for problems that no roster could fix. Examples:

- A process has nobody assigned.
- A process needs 2 people but only 1 is assigned.
- A leave removes the only person on a required day.
- A process depends on exactly one person, so any weekly off will leave a gap (a **single point of failure**).

The manager can fix the inputs now or continue anyway. These problems also appear in the final issue list.

### Step 4. Generate the draft roster

The manager clicks Generate. The system:

1. Works out which days each process is open and how many people it needs (section 6).
2. Fills in the cells that are already decided: leave, comp-off, closed days, locked cells.
3. Runs the solver to choose WORK or WEEKLY\_OFF for every remaining cell, and decides which process each backup covers.
4. Saves the result as a new DRAFT.
5. Runs the full check and saves the issues.

This takes a few seconds. The page shows progress, then opens the roster.

### Step 5. Review the draft

- The Dashboard shows the number of BLOCKER, WARNING and INFO issues.
- The Roster page shows five views: company, pod, brand, process and employee.
- A coverage strip under the grid shows people needed versus people working for each day.
- The Issues page lists every problem with its cause and suggested fixes.

### Step 6. Fix or accept the problems

The manager has four ways to deal with a problem:

| Option | When to use it |
| --- | --- |
| Apply a suggestion | The system lists ranked fixes with a preview. One click applies one. |
| Edit a cell by hand | The manager prefers a different solution. The edit is checked at once. |
| Change the input and re-check | The problem comes from data, for example reject a leave or add a backup assignment. |
| Accept with a reason | The gap cannot be fixed and the business accepts it. Only for BLOCKER issues. |

After every change, only the affected checks run again. The screen shows which issues closed and which opened.

### Step 7. Publish

The manager clicks Publish. The server runs the publish check (section 8.5). If it passes, the draft becomes PUBLISHED, the previous published roster for that month is archived, and comp-off credits for holiday work are recorded.

### Step 8. When something changes later

An approved leave, a new assignment, a new holiday or a changed rule can make a roster out of date. The system marks affected plans as **stale**, shows what changed, and lets the manager create a revised draft, check it, repair it and publish it again. The published roster stays official until the new one is published (section 9).

### Who does what

| The system does automatically | The manager decides |
| --- | --- |
| Works out open days and people needed | Which leaves to approve |
| Builds the draft roster | Whether to use the draft |
| Finds and explains every problem | Which fix to apply |
| Ranks possible fixes and previews them | Whether to accept a gap, and why |
| Detects stale plans | When to publish |

---

## 3. Scheduling Rules

This section is the rulebook. Every other section follows it. If two rules seem to disagree, section 3.1 decides.

### 3.1 Rule priority

Rules are grouped in four levels. A higher level is never given up to satisfy a lower level.

| Level | Name | Rules | Who can break it |
| --- | --- | --- | --- |
| 1 | Fixed facts | Approved leave and comp-off, closed days, days before joining or after leaving, locked cells, the daily limit for backups | Nobody. The solver treats these as facts. A manager can change the underlying data. |
| 2 | Rest rules | Weekly off, maximum consecutive working days | Only the manager (for example with a call-in), or the setting COVERAGE\_FIRST |
| 3 | Coverage | Minimum staff for every process on every open day | The system, when staff are not enough. It always reports the gap. |
| 4 | Soft goals | Fewer backup days, no extra offs, preferred off days, fair weekends, fewer changes to an existing roster | The system, whenever a higher level needs it |

Mandatory rules are Levels 1 to 3. Preferences are Level 4. So a required client coverage day always beats a preferred weekly-off day, as the brief asks.

**Why rest rules sit above coverage by default.** A weekly off is about the employee's rest and often about labour law. A solver that quietly cancels it would hide a serious problem. If coverage is missing, the system shows the gap and offers real options (backup, call-in with comp-off, swap). The manager then decides.

**The setting.** `rest_vs_coverage` can be `PROTECT_REST` (default) or `COVERAGE_FIRST`. With COVERAGE\_FIRST, Level 3 moves above Level 2: the solver may cancel a weekly off to cover a client, and the missing rest is reported as an issue.

### 3.2 What a day can be

| Status | Meaning | Counts as a weekly off? | Ends a working streak? |
| --- | --- | --- | --- |
| WORK | The employee works | No | No |
| WEEKLY\_OFF | Rest day chosen by the solver or manager | Yes | Yes |
| NON\_OPERATING\_OFF | All the employee's regular processes are closed on this weekday (for example Sunday) | Yes | Yes |
| HOLIDAY\_OFF | All the employee's regular processes are closed for a public holiday | No. It is extra rest. | Yes |
| LEAVE | Approved leave | No | Yes |
| COMP\_OFF | Approved comp-off day | No | Yes |

A WORK cell can also carry a **call-in** mark (see rule R10).

### 3.3 The rules in detail

#### R1. Weekly off

- Each employee needs 1 weekly off in every week from Monday to Sunday. The number can be changed in settings or per employee.
- A day that is a regular closure for the employee (NON\_OPERATING\_OFF) counts. A public holiday does not count, because it is extra rest.
- When a week is cut short, the number needed is `round(weekly_offs x counted_days / 7)`. Counted days are the days of that week where the employee is employed in this month and not on approved leave or comp-off.

| Situation | Counted days | Weekly offs needed |
| --- | --- | --- |
| A normal full week | 7 | 1 |
| Month starts on Thursday (4 days in this month) | 4 | 1 |
| Month ends on Wednesday (3 days in this month) | 3 | 0 |
| Employee on leave Monday to Wednesday | 4 | 1 |
| Employee on leave Monday to Friday | 2 | 0 |

The two parts of a week that is split between two months always need exactly one weekly off in total (4 days need 1, 3 days need 0). Leave days are removed first, so a long leave does not force an extra off.

**Example.** Meera runs a brand that is closed on Sundays. Sunday is her NON\_OPERATING\_OFF, so she needs no WEEKLY\_OFF. Rohan runs a 365-day process. Every week he needs one WEEKLY\_OFF, and the solver picks a day when the process is still covered.

#### R2. Maximum consecutive working days

- Default 6. No employee works more than 6 WORK days in a row.
- Any status other than WORK ends a streak (leave and holidays too).
- At the start of a month, the system looks at the last 7 days of the previous month's published roster. If none exists, it assumes the employee is rested and shows an INFO note.
- Called-in days count as WORK for this rule.

#### R3. Leaves

| Leave status | How the roster treats it |
| --- | --- |
| APPROVED | A fixed cell (Level 1). The solver never changes it. |
| PENDING | Not enforced. Shown with a light marker. The manager can preview what approving it would do. Setting `enforce_pending_leaves` can switch this on. |
| REJECTED, CANCELLED | Ignored. |

- Leave types are PLANNED\_LEAVE, SICK, COMP\_OFF and UNPAID. For rostering, all of them mean the employee is unavailable. Only COMP\_OFF uses the comp-off balance.
- A leave that falls on a day the employee's processes are closed shows as the closed day, so the closed day is not wasted as leave.
- A leave that crosses two months is cut at the month edge. Overlapping leaves for one employee are merged.
- A leave outside the employee's join and leave dates is ignored.

#### R4. Public holidays and comp-offs

- Public holidays are kept in one company list. A process whose calendar observes holidays is closed on those dates.
- An employee whose regular processes all observe holidays gets HOLIDAY\_OFF automatically.
- If one of an employee's regular processes stays open on a holiday (for example a 365-day process), the employee is needed. If they work, they earn 1 comp-off credit per holiday worked.
- Credits are written to the comp-off ledger when the roster is **published**, not while it is a draft.
- The manager gives a comp-off by adding a COMP\_OFF leave. The balance must be at least 1, otherwise the system shows a warning. In version 1 the system does not schedule comp-offs by itself, and credits do not expire.

#### R5. Employee availability

An employee **can work** on a date when all three are true:

1. They are employed on that date (after the join date and up to the last working day).
2. They are not on approved leave or comp-off.
3. At least one of their regular processes is open. Regular means PRIMARY or SHARED. A person who only has BACKUP assignments counts as available when any of their backup processes is open.

Only employees who can work are given WORK or WEEKLY\_OFF by the solver.

#### R6. Employee on several processes

- A person with PRIMARY assignments covers **all** their PRIMARY processes at the same time on every day they work. This is how one person runs all processes of a brand.
- If that person is off, **all** those processes lose coverage on the same day.
- `allocation_pct` is for reports only. It does not change coverage.
- If two assignments in different brands both have shift times and the times overlap, the system raises OVERLAPPING\_SHIFT. Without shift times, there is no overlap check.

**Example.** Aarav is PRIMARY on Glowbar CS, ACC and NDR. When he works, all three are covered. One weekly off creates three gaps on that day, grouped as one problem.

#### R7. Backup and shared assignments

| Type | Meaning | How it counts toward coverage |
| --- | --- | --- |
| PRIMARY | Regular owner of the process | Counts on every process when the person works |
| SHARED | Regular team member who splits time between processes | Counts only on the process the solver picks for that day |
| BACKUP | Stand-by person | Used only to fill a gap. Counts only on the process picked for that day |

- A SHARED or BACKUP person covers at most `max_backup_concurrency` processes per day (default 1), counted across both types.
- The person must have the skill for the process type, and must be working that day.
- A backup who also has a Monday to Saturday PRIMARY brand has a Sunday closure, so they cannot back up anyone on Sunday. A person with only backup assignments (a floater) can work any day they are not off.
- If one backup is needed in two places on one day, the solver picks the place that matters more: first the higher process priority (`HIGH` before `NORMAL`), then the process missing more people, then the lower process id. The other place stays a gap and is reported.

#### R8. Minimum staff

- Coverage counts different people, not processes. One PRIMARY person counts as 1 for each of their processes.
- Needed people for a process on a date: the date rule, else the weekday rule, else the process default. On a closed day the need is 0.
- If the minimum is larger than the number of assigned people (for example needs 2, only 1 assigned), Preflight raises PROCESS\_UNDERSTAFFED as a BLOCKER.
- If two people share a process with a Monday minimum of 2, the solver never gives both a Monday off.

#### R9. Joining and leaving during the month

- An employee has a `joined_on` date and an optional `left_on` date (the last working day).
- No entries exist outside those dates. They add nothing to coverage and need no weekly off there.
- Weekly-off counting and streaks start fresh on the join date.
- If a leaver is the only person on a process, the process shows PROCESS\_UNSTAFFED for each day after the last working day.
- Changing these dates on an existing plan marks it stale (section 8.6).

#### R10. Call-in (working on a weekly off)

A call-in is the manager's way to cover a gap without a backup.

1. The manager (or a suggestion) changes a WEEKLY\_OFF cell to WORK and marks it as a call-in.
2. The system records that the employee is owed 1 comp-off.
3. The weekly-off check still counts that day as satisfied, because it is paid back by the comp-off.
4. The maximum-consecutive check still counts it as WORK.
5. A WARNING called COMP\_OFF\_OWED stays open until a comp-off leave is approved within 14 days (setting `callin_comp_off_days`).

#### R11. Manual edits and locks

- Only WORK and WEEKLY\_OFF cells can be edited in the grid, plus the process a backup covers on a day. Leave, comp-off and holiday cells change through the leave and holiday screens.
- A manager may mark a WORK on a closed day. The system allows it and shows a WARNING (WORK\_ON\_CLOSED\_DAY).
- Every manual edit **locks** that cell. The solver and repair never move a locked cell. The manager can unlock it.
- Manual edits may break rules. They are allowed but always checked and flagged.

### 3.4 When rules clash

| Situation | What the system does | Who decides |
| --- | --- | --- |
| A process needs an employee who is due a weekly off | Default: the weekly off stays and the process gets a coverage gap. The system suggests a backup, a swap of the off day, or a call-in. With COVERAGE\_FIRST: the employee works and a missing-rest issue is reported. | Manager |
| Not enough employees for all processes | The solver covers as many required people as it can, favouring HIGH priority processes. Every remaining gap is a BLOCKER with its cause. | Manager |
| An employee covers many processes and goes off | All their processes show a gap on that day, grouped as one problem. | Manager |
| A backup is needed in more than one place | The backup goes to the higher priority place (R7). The other place stays a gap with other suggestions. | Manager |
| Approved leave removes the only person | Approved leave is a fixed fact. The gap is reported with options: backup, call-in, move the leave if it is still pending, accept. | Manager |
| A preferred off day clashes with coverage | Coverage wins. The preference is dropped and shown as INFO. | System |
| A weekly off and the maximum consecutive days cannot both be met | Both are rest rules. The system reports each one that fails. | Manager |
| The roster cannot satisfy every rule | The solver always returns the best roster it can. It breaks the lowest level first. Every broken rule becomes an issue. | Manager |

The system never hides a broken rule. A roster with open BLOCKER issues cannot be published unless each one is accepted with a reason.

### 3.5 Default settings

| Setting | Default | Meaning |
| --- | --- | --- |
| `weekly_off_count` | 1 | Weekly offs per week |
| `max_consecutive_days` | 6 | Longest run of WORK days |
| `rest_vs_coverage` | PROTECT\_REST | See 3.1 |
| `enforce_pending_leaves` | false | Whether PENDING leaves block days |
| `holiday_work_credit` | 1 | Comp-off credits for working a public holiday |
| `callin_comp_off_days` | 14 | Days allowed to give the owed comp-off |
| `max_backup_concurrency` | 1 | Processes a SHARED or BACKUP person can cover per day (per employee override allowed) |
| `week_start` | Monday | First day of the week |
| `solver_time_limit_seconds` | 20 | Longest time to build a roster |

### 3.6 Other assumptions

- One company time zone (IST). Dates are plain calendar dates.
- The roster works in whole days. One WORK day equals one full working day.
- Previous-month data comes from the latest published roster of that month.
- The pod lead is a normal employee with the role LEAD. No special rule applies to them.

---

## 4. High-Level Architecture

```
+---------------------------------------------------------------+
|  React SPA (JavaScript, Vite)                                 |
|  Pages: Roster, Coverage, Issues, Setup, Leaves, Scenarios    |
|  TanStack Query (server state)  |  Context (UI state)         |
+----------------------------+----------------------------------+
                             | REST / JSON (/api/v1)
+----------------------------v----------------------------------+
|  FastAPI application                                          |
|  Routers -> Services -> Engines -> Repositories               |
|                                                               |
|  Engines (pure Python, no DB or HTTP imports):                |
|   - CalendarEngine   resolves demand per process per day      |
|   - PreflightEngine  feasibility analysis before solving      |
|   - SolverEngine     OR-Tools CP-SAT roster generation        |
|   - ValidationEngine rule checks, produces Issues             |
|   - SuggestionEngine ranked resolutions for each Issue        |
|   - RepairEngine     local re-solve with frozen regions       |
+----------------------------+----------------------------------+
                             | SQLAlchemy 2.0 + Alembic
+----------------------------v----------------------------------+
|  PostgreSQL (prod) / SQLite (dev)                             |
+---------------------------------------------------------------+
```

### 4.1 Layers

| Layer | Job | Must not |
| --- | --- | --- |
| Routers | Receive web requests, check the shape of the data, return answers | Contain business rules |
| Services | Run one user action from start to finish (save, write the log, call engines) | Do scheduling maths |
| Engines | Do the thinking: calendar, checks, solving. They work on plain in-memory data | Read the database or handle web requests |
| Repositories | Read and write the database and build the Snapshot | Make decisions |

A **Snapshot** is a read-only copy of everything needed for one month: employees, processes, assignments, holidays, leaves, rules, settings and the current roster entries. Engines only read a Snapshot. This makes them easy to test.

### 4.2 The six engines

The engines are small modules inside the same program. They are not separate services.

| Engine | What it does | Receives | Produces | Does not |
| --- | --- | --- | --- | --- |
| Calendar Engine | Turns calendars, holidays and coverage rules into daily facts (section 6) | Processes, calendars, overrides, holidays, coverage rules, employee dates, leaves | For each process and date: open or closed, people needed. For each employee and date: can work or not, and the fixed status if any | Choose who works |
| Preflight Engine | Finds problems no roster can fix, before solving (section 7.3) | Snapshot and Calendar Engine results | A list of structural issues, such as PROCESS\_UNSTAFFED, UNAVOIDABLE\_GAP, SPOF\_RISK | Build a roster |
| Solver Engine | Builds the draft roster (section 7) | Snapshot, fixed and locked cells, settings, optionally an old roster to stay close to | WORK or WEEKLY\_OFF for each free cell, which process each backup covers, run statistics | Decide whether the result is valid |
| Validation Engine | Checks any roster against all rules (section 8) | Snapshot and roster entries, optionally a small scope (one date, one employee) | A list of issues with cause and details | Change the roster |
| Suggestion Engine | Proposes fixes for one issue (section 9.3) | One issue, Snapshot, roster entries | Ranked fixes. Each fix lists the exact cell changes and which issues it would open or close | Apply a fix |
| Repair Engine | Re-plans a small part of the roster after a change (section 9.4) | Snapshot, current roster, the changed employees and dates | A proposed new roster for that part, plus a before and after difference | Save anything until the manager confirms |

The **Validation Engine is the only judge of validity.** The solver and the Repair Engine can make mistakes, so their results always pass through the Validation Engine before the manager sees them.

### 4.3 Long-running work

Building a roster takes a few seconds, so it runs as a background job.

1. The manager clicks Generate. The server creates a job and answers at once with a job id.
2. The browser asks for the job status every second.
3. The solver stops at the time limit and returns the best roster found.
4. If no roster is produced (very rare), the job fails with a clear message and the existing roster is kept.

Only one job per month runs at a time.

### 4.4 What happens on common actions

| Action | Steps |
| --- | --- |
| Generate | Build Snapshot, Preflight, Solver, save entries, Validation, save issues |
| Edit one cell | Save the cell and lock it, Validation for that date and employee, return issues opened and closed |
| Approve a leave | Show impact first (what-if), save the leave, mark affected plans stale, Validation, show new gaps and suggestions |
| Apply a suggestion | Save the listed cell changes, Validation, return the result |
| Repair | Build Snapshot, Repair Engine, show the difference, save only after Apply |
| Publish | Re-run full Validation on the server, check stale and blocker rules, change status, record comp-off credits |

---

## 5. Domain Model

### 5.1 Relationships

```
Pod 1---* Employee            (employee.pod_id)
Pod 1---1 Employee            (pod.lead_employee_id)
Brand 1---* Process           (process.brand_id)
Process *---1 CalendarProfile (operating weekdays, holiday observance)
Process 1---* CoverageRule    (minimum staff by default, weekday, date)
Process 1---* CalendarOverride(open or close a specific date)
Employee *---* Process        via Assignment (type, allocation, shift)
Employee 1---* Leave          (planned leave, comp-off, sick)
RosterPlan 1---* RosterEntry  (one row per employee per date)
RosterPlan 1---* RosterCoverage (who covers which process on which date)
RosterPlan 1---* Issue
```

### 5.2 Tables

**pods**

| Column | Type | Notes |
| --- | --- | --- |
| id | int PK |  |
| name | text unique |  |
| lead\_employee\_id | int FK nullable | Set after employee exists |

**employees**

| Column | Type | Notes |
| --- | --- | --- |
| id | int PK |  |
| code | text unique | e.g. E001 |
| name | text |  |
| pod\_id | int FK |  |
| role | enum | AGENT, LEAD, FLOATER |
| skills | json | List of process type codes, e.g. \[CS, NDR\] |
| weekly\_off\_count | int nullable | Overrides global setting |
| max\_consecutive\_days | int nullable | Overrides global setting |
| preferred\_off\_weekdays | json | e.g. \[0, 6\] soft preference |
| max\_backup\_concurrency | int | Default 1 |
| active | bool |  |
| joined\_on, left\_on | date nullable | Employee has no roster entries outside this range. left\_on is the last working day |

**brands**

| Column | Type | Notes |
| --- | --- | --- |
| id, name, code |  |  |
| pod\_id | FK nullable | Home pod, informational |
| active | bool |  |

**process\_types** (configurable list): id, code (CS, ACC, RET, NDR, OTHER), name.

**processes**

| Column | Type | Notes |
| --- | --- | --- |
| id | int PK |  |
| brand\_id | FK |  |
| process\_type\_id | FK |  |
| name | text |  |
| calendar\_profile\_id | FK | Operating calendar |
| min\_staff\_default | int | Default 1 |
| priority | enum | NORMAL or HIGH. Decides which gap a backup fills first (section 3.3, R7) |
| active | bool |  |

**calendar\_profiles**

| Column | Type | Notes |
| --- | --- | --- |
| id, name |  |  |
| operating\_weekdays | json | List of 0 to 6 (Monday = 0) |
| observe\_public\_holidays | bool | If true, holidays are closed days |

Seeded presets:

| Preset | Weekdays | Observes holidays | Meaning |
| --- | --- | --- | --- |
| ALWAYS\_365 | 0-6 | No | Every day including Sundays and holidays |
| DAILY\_EXCEPT\_HOLIDAYS | 0-6 | Yes | Every day except public holidays |
| MON\_SAT\_EXCEPT\_HOLIDAYS | 0-5 | Yes | Sundays and holidays off |

The manager can create further profiles (for example Monday to Friday only) in the UI.

**calendar\_overrides:** process\_id, date, is\_operating, reason. Used for special openings or closures (a sale-day opening, a client shutdown).

**coverage\_rules:** process\_id, weekday nullable, date nullable, min\_staff, note. Exactly one of weekday or date, or neither (neither equals default row). Resolution order: **date, then weekday, then process default**.

**assignments**

| Column | Type | Notes |
| --- | --- | --- |
| id | int PK |  |
| employee\_id, process\_id | FK |  |
| type | enum | PRIMARY (counts on all their processes when working), SHARED (splits time), BACKUP (fills gaps only). See section 3.3, R7 |
| allocation\_pct | int | For reports only |
| shift\_start, shift\_end | time nullable | Used only to detect overlaps between different brands |
| start\_date, end\_date | date | Allows a mid-month change of assignment |

**public\_holidays:** date, name, region.

**leaves**

| Column | Type | Notes |
| --- | --- | --- |
| id, employee\_id |  |  |
| start\_date, end\_date | date | Inclusive |
| type | enum | PLANNED\_LEAVE, SICK, COMP\_OFF, UNPAID |
| status | enum | PENDING, APPROVED, REJECTED, CANCELLED |
| reason | text |  |

**comp\_off\_ledger:** employee\_id, date, delta (+1 earned, -1 used), source, plan\_id, note.

**settings:** key, value (json). Holds the global rules and defaults listed in section 3.5, plus the solver weights.

**roster\_plans**

| Column | Type | Notes |
| --- | --- | --- |
| id | int PK |  |
| month | text | YYYY-MM |
| version | int | Goes up by 1 each time a new draft is made for the month |
| name | text |  |
| status | enum | DRAFT, PUBLISHED, ARCHIVED. (IN\_REVIEW is future) |
| parent\_plan\_id | FK nullable | The plan this one was copied or repaired from |
| input\_hash | text | Fingerprint of all input data when the plan was made or last re-checked. Used to detect stale plans (section 8.6) |
| solver\_stats | json | Result status, score, time, counts |
| created\_at, published\_at | timestamps |  |

**roster\_entries** (primary key: plan\_id, employee\_id, date)

| Column | Type | Notes |
| --- | --- | --- |
| status | enum | WORK, WEEKLY\_OFF, LEAVE, COMP\_OFF, HOLIDAY\_OFF, NON\_OPERATING\_OFF (section 3.2) |
| locked | bool | Fixed by the manager. Solver and repair never move it |
| call\_in | bool | WORK on what was a weekly off. A comp-off is owed (rule R10) |
| source | enum | AUTO or MANUAL |
| note | text |  |

**roster\_coverage:** plan\_id, date, employee\_id, process\_id. Records which process an employee is covering that day (needed for backups).

**issues**

| Column | Type | Notes |
| --- | --- | --- |
| id, plan\_id |  |  |
| code | text | See the catalog in section 8.2 |
| severity | enum | BLOCKER, WARNING, INFO |
| level | enum | FIXED, REST, COVERAGE, SOFT (the rule levels in section 3.1) |
| date, employee\_id, brand\_id, process\_id | nullable | Where the problem is |
| message | text | Plain explanation |
| details | json | Data behind the message (needed, working, cause, candidates) |
| details\_hash | text | Changes when the situation changes, for example when a gap gets worse |
| fingerprint | text | Stable id of the same problem across re-checks (code plus place) |
| state | enum | OPEN, ACKNOWLEDGED, RESOLVED |
| ack\_reason, ack\_by | text | Reason written when a BLOCKER is accepted |

**audit\_log:** id, plan\_id, actor, action, payload (json), ts.

**solver\_jobs:** id, plan\_id, status (QUEUED, RUNNING, DONE, FAILED), params, result, timestamps.

---

## 6. Calendar and Rule Resolution

All rules reduce to four pure functions in `CalendarEngine`.

### 6.1 Is a process operating on a date

```
is_operating(process, date):
    if override exists for (process, date): return override.is_operating
    profile = process.calendar_profile
    if date.weekday not in profile.operating_weekdays: return False
    if profile.observe_public_holidays and date in public_holidays: return False
    return True
```

### 6.2 Required staff

```
required(process, date):
    if not is_operating(process, date): return 0
    rule = coverage_rules.match(process, date) or by weekday or process.min_staff_default
    return rule.min_staff
```

This is how different processes inside one brand follow different schedules and how a Monday peak can need 2 people.

### 6.3 Can the employee work on a date

```
employee_can_work(employee, date):
    employed on that date
    and no approved leave or comp-off
    and at least one regular process is open
        (regular = PRIMARY or SHARED assignment;
         if the employee has only BACKUP assignments,
         any open BACKUP process counts)
```

If the answer is no because every regular process is closed, the day becomes **NON\_OPERATING\_OFF** (closed on that weekday) or **HOLIDAY\_OFF** (closed for a public holiday) without any choice by the solver. This is the clear split between a brand's calendar and an employee's schedule.

### 6.4 Day classification and precedence

For every employee and date, the first matching rule wins:

| Order | Condition | Resulting status | Solver may change? |
| --- | --- | --- | --- |
| 1 | Not employed on that date (before the join date or after the last working day) | No entry | No |
| 2 | Approved COMP\_OFF on a day the employee could otherwise work | COMP\_OFF | No |
| 3 | Approved leave on a day the employee could otherwise work | LEAVE | No |
| 4 | Manager locked the cell | The locked value | No |
| 5 | All regular processes are closed for a public holiday | HOLIDAY\_OFF | No |
| 6 | All regular processes are closed on this weekday | NON\_OPERATING\_OFF | No |
| 7 | Anything else | WORK or WEEKLY\_OFF | **Yes, the solver decides** |

A leave or comp-off that falls on a closed day shows as the closed day (rows 5 and 6). The comp-off balance is not used for that day. PENDING leaves are not in this table (see rule R3).

### 6.5 Worked examples

| Case | Setup | Result |
| --- | --- | --- |
| Sole employee, 365 brand | Aarav is PRIMARY on all 3 processes of Glowbar, all ALWAYS\_365 | Aarav is needed every day. Any weekly off creates a gap unless a backup covers. Pre-flight flags this as single point of failure. |
| Sole employee, Sunday-off brand | Meera runs Urbanloop, profile MON\_SAT\_EXCEPT\_HOLIDAYS | Sunday is a natural off, which satisfies her weekly off. No solver choice needed. |
| Two employees, split processes | Brand with CS (365) and ACC (Mon-Sat) | CS has one owner so that owner cannot take a weekly off without backup. ACC owner takes Sunday naturally. |
| Two employees, shared process | Both on NDR, minimum 2 on Mondays | Solver staggers weekly offs and never gives both an off on Monday. |

---

## 7. Scheduling Engine

### 7.1 Why CP-SAT

The solver must decide who works and who rests for about 40 employees over 31 days. That is roughly 1,200 yes or no choices, and the rules affect each other. We use Google OR-Tools CP-SAT, a free tool made for this kind of problem. In simple words: we describe the rules and the goals, and the tool searches for the best answer. At this size it finishes in seconds and gives the same answer for the same input. A hand-written step-by-step method would break easily when weekly offs, coverage and backups interact, and would be hard to explain.

### 7.2 Pipeline

```
1. Build Snapshot (config, leaves, holidays, carry-in, locked entries)
2. Classify days (6.4) -> fixed cells vs free cells
3. Preflight feasibility analysis (7.3)
4. Build CP-SAT model (7.4)
5. Solve with time limit and fixed seed
6. Decode solution into entries and roster_coverage
7. Independent ValidationEngine pass (section 8)
8. Persist plan, entries, issues, solver stats
```

### 7.3 Preflight feasibility analysis

Before solving, cheap analysis finds problems that no schedule can fix, and explains them precisely. This is what makes the conflict messages specific rather than a generic infeasible error.

For each process and each operating date:

```
max_supply = employees assigned (any type) who are not blocked by leave/comp-off that day
if max_supply < required  -> UNAVOIDABLE_GAP (cause: LEAVE_BLOCKS, or NO_ASSIGNED_STAFF)
```

For each process with required coverage on all days of a week:

```
if eligible staff count == required  -> SPOF_RISK
   (any weekly off for them creates a gap; backup needed)
```

For each process: compare the people needed with the people assigned. This finds PROCESS\_UNSTAFFED (nobody assigned) and PROCESS\_UNDERSTAFFED (for example needs 2, only 1 assigned).

Preflight results are stored as Issues with `details.cause` and shown before the solver result so the manager sees structural problems separately from solver trade-offs.

### 7.4 CP-SAT model

The solver works on **free cells**: the cells that are not already decided by the table in section 6.4. For each free cell it chooses WORK or WEEKLY\_OFF. It also chooses which process each SHARED or BACKUP person covers on each day.

**What the solver decides**

```
work[e,d]        1 if employee e works on date d (free cells only)
covers[e,p,d]    1 if a SHARED or BACKUP employee e covers process p on date d
missing[p,d]     how many people process p lacks on date d
rest_short[e,w]  how many weekly offs employee e lacks in week w
streak_over[e,k] how many days over the limit in streak window k
```

**The rules it must follow**

```
C1  covers[e,p,d] <= work[e,d]
    A person can cover a process only on a day they work.

C2  Sum of covers[e,*,d] <= daily limit
    A SHARED or BACKUP person covers at most max_backup_concurrency processes a day.

C3  Coverage, for every open process p and date d:
    PRIMARY people working + SHARED/BACKUP people covering p + missing[p,d]
        >= people needed (section 6.2)

C4  Weekly off, for every employee e and week w:
    natural offs + free cells set to WEEKLY_OFF + rest_short[e,w]
        >= weekly offs needed (rule R1)

C5  Streak, for every window of K+1 days (K = max_consecutive_days):
    WORK days in the window <= K + streak_over
    Days from the previous month are included.
```

Called-in days (rule R10) count as WORK in C5 and as an off in C4.

The three numbers `missing`, `rest_short` and `streak_over` are **slack**. They let the solver finish even when a rule cannot be met. Each unit of slack has a high cost, so the solver uses as little as possible. Any slack above zero becomes an issue.

**What it tries to minimise (cost)**

The costs follow the rule levels in section 3.1. The numbers are spaced widely so that the total of all lower-level costs stays below the cost of one higher-level problem.

| Cost item | PROTECT\_REST (default) | COVERAGE\_FIRST | Level |
| --- | --- | --- | --- |
| One person missing on a process for a day | 1,000,000 x priority factor | 10,000,000 x priority factor | 3 |
| One missing weekly off | 10,000,000 | 100,000 | 2 |
| One day over the consecutive limit | 5,000,000 | 50,000 | 2 |
| Change from the old roster (repair only) | 200 | 200 | 4 |
| An off day that no rule requires | 50 | 50 | 4 |
| Using a BACKUP person | 30 | 30 | 4 |
| Weekly off on a day the employee did not prefer | 10 | 10 | 4 |
| Unfair share of weekend work inside a pod | 5 | 5 | 4 |

Priority factor: HIGH process = 2, NORMAL process = 1. A very small cost based on process id breaks any remaining tie, so the same input always gives the same roster.

As a result, a gap on a HIGH process is filled before a gap on a NORMAL process when only one backup is free (rule R7).

### 7.5 Infeasibility and relaxation

Coverage, weekly offs and streaks all have slack numbers, so the model always has an answer. The solver returns the least-bad roster, and every slack above zero becomes an issue with its place and cause. This means the system explains the conflict instead of quietly producing an invalid roster. In the rare case where the solver returns nothing (for example it runs out of time or memory), the job fails with a clear message and no roster is changed.

### 7.6 Fairness and preferences

- **Preferences:** each employee can list preferred off weekdays. The solver pays a small penalty when it assigns a weekly off elsewhere. A required coverage day always beats a preference because its cost is far higher.
- **Fairness:** within each peer group (same pod and role), the solver minimises the difference between the highest and lowest number of weekend working days.

### 7.7 Determinism and performance

- `random_seed` fixed, `num_search_workers` configurable; the default of 1 gives reproducible results, a higher value is faster.
- Time limit 20 s, with a relative gap stop of 1%.
- Same input produces the same roster, which makes demos and tests reliable. `input_hash` stores a hash of all inputs so the UI can warn when a plan is stale.

---

## 8. Validation Engine

### 8.1 Contract

```
validate(snapshot, entries, scope=None) -> list[Issue]
```

Pure and fast. `scope` limits checks to specific dates, employees or processes for delta validation after a single edit.

### 8.2 Issue catalog

| Code | Level | Severity | Raised when |
| --- | --- | --- | --- |
| COVERAGE\_GAP | Coverage | BLOCKER | A process has fewer people working than needed on an open day. If nobody works, the message says so. |
| UNAVOIDABLE\_GAP | Coverage | BLOCKER | Preflight found that no roster can cover this day (everyone assigned is on leave, or nobody can work) |
| PROCESS\_UNSTAFFED | Coverage | BLOCKER | An active process has nobody assigned on some day (for example after the only person leaves) |
| PROCESS\_UNDERSTAFFED | Coverage | BLOCKER | People needed is more than the number of people assigned |
| WORK\_ON\_LEAVE | Fixed | BLOCKER | WORK remains on an approved leave or comp-off day (after a manual edit or a late leave) |
| BACKUP\_OVERALLOCATED | Fixed | BLOCKER | A person covers more processes than the daily limit |
| OVERLAPPING\_SHIFT | Fixed | BLOCKER | One employee has assignments in different brands with overlapping shift times |
| WEEKLY\_OFF\_MISSING | Rest | BLOCKER | An employee has fewer weekly offs than needed in a week |
| MAX\_CONSECUTIVE\_EXCEEDED | Rest | WARNING | More than the allowed number of WORK days in a row |
| COMP\_OFF\_OWED | Rest | WARNING | A call-in happened and no comp-off is approved within the allowed days |
| COMP\_OFF\_BALANCE\_NEGATIVE | Rest | WARNING | A comp-off is taken without a balance |
| CARRY\_IN\_MISSING | Rest | INFO | No published roster for the previous month, so streaks start from zero |
| SPOF\_RISK | Coverage | INFO | A process depends on exactly one person who can cover it, so any weekly off will leave a gap |
| PENDING\_LEAVE\_RISK | Coverage | INFO | A PENDING leave would create a gap if it were approved |
| WORK\_ON\_CLOSED\_DAY | Soft | WARNING | An employee is marked WORK when all their processes are closed |
| PREFERENCE\_NOT\_MET | Soft | INFO | A weekly off is not on a preferred weekday |
| FAIRNESS\_IMBALANCE | Soft | INFO | Weekend work is spread unevenly inside a pod |
| STALE\_PLAN | Plan | BLOCKER for publishing | Input data changed since the plan was made or last re-checked (section 8.6) |

### 8.3 Coverage computation

```
supply(p, d) =
    count of employees e with PRIMARY assignment to p active on d and entry(e,d) = WORK
  + count of employees e with BACKUP/SHARED assignment to p and a roster_coverage row for (d, e, p)

gap(p, d) = max(0, required(p, d) - supply(p, d))
```

Every Issue message answers four things: **what** (Glowbar / CS has 0 of 1 required on 14 Mar), **why** (the only assigned employee Aarav is on approved leave), **impact** (Glowbar is the only brand affected), and **options** (see section 9). Messages are built from `details`, so they are deterministic and testable without an LLM.

### 8.4 How problems are shown

Every issue answers five questions:

| Question | Example |
| --- | --- |
| What | Glowbar Customer Support has 0 of 1 people on 14 Mar |
| Where | Brand Glowbar, process CS, date 14 Mar |
| Why | The only assigned person, Aarav, is on approved leave from 13 to 15 Mar |
| Impact | Only Glowbar is affected. Aarav has no other brand. |
| Options | Use backup Isha, call in Rohan with a comp-off, or accept the gap with a reason |

Where the manager sees it:

- **Roster grid.** A red corner marks a cell with a BLOCKER and an amber corner marks a WARNING. Hovering shows the message. Clicking an issue highlights the cells involved.
- **Coverage strip.** For each day it shows people needed and people working. Gap days are red. It lists who is off.
- **Issues page.** Sorted by severity, then date. Filters for brand, process, pod and level. Issues with the same cause are grouped into one card, for example: Glowbar has 5 uncovered days, all caused by Aarav's weekly offs.
- **Dashboard.** Counts of BLOCKER, WARNING and INFO, and a clear Ready to publish or Not ready sign.

### 8.5 The publish check

The server runs these checks when the manager clicks Publish. It does not trust earlier results.

1. The plan is a DRAFT and is not stale (section 8.6).
2. A full check is run now on the current data and entries.
3. There is no open BLOCKER. Each BLOCKER is either fixed or accepted with a written reason.
4. No generation job is running for that month.

If a check fails, publishing is refused and the answer lists every failed check. The Publish button shows the same list. WARNING and INFO issues never block publishing.

### 8.6 Draft, published and stale rosters

```
DRAFT  --publish-->  PUBLISHED  --newer version published-->  ARCHIVED
  ^                      |
  +-- Create revised draft (a copy) --+
```

- Many drafts can exist for a month. Only one roster is PUBLISHED per month.
- Publishing a draft archives the roster that was published before.
- A published roster is never edited in place. To change it, the manager creates a revised draft (a copy), fixes it and publishes it.

**How the system knows a roster is out of date.** Each plan stores an **input fingerprint** (`input_hash`). It is a short code made from every input that affects the month: employees (dates, role, skills, rest settings), assignments, processes, calendars, coverage rules, overrides, holidays in the month, approved leaves that touch the month, and settings. When any of these changes, the system recalculates the fingerprint of the plans for the affected months. If it no longer matches, the plan is marked **stale** and shows a list of what changed, taken from the audit log.

| Plan | What stale means |
| --- | --- |
| Stale draft | It cannot be published until the manager runs Re-check. Re-check runs a full validation on the new data, shows the new issues and updates the fingerprint. |
| Stale published roster | It stays official, because people are already following it. A banner shows the changes and a Create revised draft button. |

The system never changes a roster by itself. This protects the manager's manual work.

### 8.7 Fixing, accepting and editing

| Severity | What the manager can do |
| --- | --- |
| BLOCKER | Fix it (suggestion, edit, or change the data), or **accept** it with a written reason. An accepted BLOCKER is shown on the published roster as an accepted risk. If the situation gets worse later (the issue details change), the acceptance is removed and the issue opens again. |
| WARNING | Review it. Mark it as seen with one click. No reason is needed. |
| INFO | A note. No action needed. |

**Manual edits.**

1. The manager clicks a cell and chooses WORK or WEEKLY\_OFF. For a backup, the manager can also choose which process is covered. The manager can mark a call-in.
2. The cell is saved and **locked**.
3. The system re-checks only that date, that employee and their processes.
4. The screen shows what changed, for example: Closed 1 issue, opened 1 (Glowbar CS 14 Mar not covered).

The server refuses an edit only when it is structurally wrong: unknown employee, date outside the month, or a fixed cell such as leave. An edit that breaks a rule is allowed, but it always creates an issue. Every edit is written to the audit log with the old and new value, so it can be reversed by hand.

### 8.8 Following the same problem over time

Each issue has a **fingerprint**: a stable code made from the issue code and its place (process, employee, date). After every check, new issues are matched with old ones by fingerprint. Accepted issues keep their acceptance. Problems that disappeared are marked RESOLVED. New problems appear as OPEN. This is how the screen can say what an edit fixed and what it broke.

---

## 9. Handling Changes

### 9.1 Change types

| Change | Example | Entry point |
| --- | --- | --- |
| Leave added or changed | The only person of a brand takes leave on a required day | `POST /leaves`, `PATCH /leaves/{id}` |
| Assignment changed | An employee moves from one brand to another | `PATCH /assignments/{id}` |
| Employee join or leave date changed | An employee resigns with last day 18 Mar | `PATCH /employees/{id}` |
| Requirement changed | A brand now needs 2 people on Mondays | `POST /coverage-rules` |
| Calendar changed | A new public holiday or a special opening | `POST /holidays`, `POST /calendar-overrides` |
| Settings changed | Maximum consecutive days becomes 5 | `PUT /settings` |
| Manual edit | The manager flips a cell | `PUT /plans/{id}/entries` |

Every change is written to the audit log and changes the input fingerprint. Plans for the affected months become stale (section 8.6). The system re-checks only the affected part: the changed employee, their processes and the changed dates.

### 9.2 Impact analysis

For a change, the engine computes an **impact report** before anything is saved:

- Issues that would be **opened** (new gaps) and **closed**.
- Brands, processes and dates affected.
- Other brands the same employee also serves (a leave can create gaps across several brands).
- Whether the remaining staff of a multi-employee brand can still hold coverage (shown as supply versus required per day).

This is the what-if preview: the manager can see the consequence of approving a leave before approving it.

### 9.3 Suggestion engine

For each open gap (process p, date d) the SuggestionEngine generates candidate fixes, simulates each one on a copy of the entries, runs delta validation, and ranks them.

| Type | Action | Eligibility |
| --- | --- | --- |
| SWAP\_WEEKLY\_OFF | Move a same-process employee's weekly off from d to another day in the same week | They have a WEEKLY\_OFF on d and a day in that week with spare coverage |
| USE\_BACKUP | Assign a BACKUP or SHARED employee to cover p on d | Works that day, spare concurrency, skill matches |
| CALL\_IN\_WITH\_COMP\_OFF | Ask an employee on a weekly off to work d and credit a comp-off | Has the skill, not on leave, comp-off can be taken within 14 days |
| BORROW\_FROM\_POD | Use a pod peer or floater with matching skill | Works that day and their own processes stay covered |
| MOVE\_LEAVE | Propose alternative leave dates with no gap | Leave still PENDING or flexible |
| ACCEPT\_RISK | Acknowledge the gap with a reason | Always available, never the default |

**Ranking score** (lower is better): new blockers introduced (dominant), policy violations introduced, preference violations, fairness impact, number of cells changed. A suggestion that creates a new gap elsewhere is shown but ranked last and labelled with the gap it creates.

**Example output for the demo:**

```
Gap: Glowbar / Customer Support, 14 Mar - 0 of 1 required
Cause: Aarav (only assigned employee) on approved leave 13-15 Mar

1. Use backup Isha (Pod Alpha floater): works 14 Mar, covers Glowbar CS. 0 new issues.
2. Call in Rohan (skill CS, weekly off on 14 Mar) with comp-off. 0 new issues, 1 comp-off owed.
3. Move leave to 16-18 Mar: closes the gap. Needs employee approval.
4. Accept risk with a reason (publish allowed, flagged on roster).
```

### 9.4 Repair mode (regeneration without rebuilding)

`POST /plans/{id}/repair` runs the solver again on a **bounded region**:

1. Freeze every entry outside the region and every locked cell.
2. Region = affected employees plus peers on the same processes and backup pool, for the affected weeks.
3. Warm-start the model from the existing roster (hints) and add the stability penalty so changes are minimal.
4. Return a **diff**: cells changed, issues opened and closed, fairness delta.
5. The manager reviews the diff and clicks Apply or Discard. Nothing is saved until Apply.

This directly addresses handling changes without having to rebuild the entire roster manually.

**What is in the region?** The changed employee, the other employees on the same processes, the backups who could cover those processes, and only the weeks that contain the affected dates. Everything else is frozen.

**If repair cannot fix everything,** it returns the best result and the remaining gaps appear as issues with the usual suggestions. Repair never changes a locked cell.

### 9.5 Published roster changes

A published roster is never edited in place. The manager chooses Create revised draft. The system copies the roster into a new DRAFT version (`parent_plan_id` points to the published one), re-checks it with current data and shows the issues. When the manager publishes the revised draft, the old roster is archived and a change summary (cells changed per employee) is written to the audit log. Until then, employees follow the old published roster.

---

## 10. API Design

Base path `/api/v1`. JSON only. Errors use a consistent shape: `{ code, message, details }`.

### 10.1 Master data (CRUD)

| Resource | Endpoints |
| --- | --- |
| Pods | `GET/POST /pods`, `PATCH/DELETE /pods/{id}` |
| Employees | `GET/POST /employees`, `PATCH/DELETE /employees/{id}` |
| Brands | `GET/POST /brands`, `PATCH/DELETE /brands/{id}` |
| Processes | `GET/POST /processes`, `PATCH/DELETE /processes/{id}` |
| Process types | `GET/POST /process-types` |
| Calendar profiles | `GET/POST /calendar-profiles`, `PATCH /calendar-profiles/{id}` |
| Calendar overrides | `GET/POST /calendar-overrides`, `DELETE /calendar-overrides/{id}` |
| Coverage rules | `GET/POST /coverage-rules`, `PATCH/DELETE /coverage-rules/{id}` |
| Assignments | `GET/POST /assignments`, `PATCH/DELETE /assignments/{id}` |
| Holidays | `GET/POST /holidays`, `DELETE /holidays/{id}` |
| Leaves | `GET/POST /leaves`, `PATCH /leaves/{id}` (approve, reject, cancel) |
| Settings | `GET/PUT /settings` |

Deleting is soft where history matters (employees, brands, processes are set inactive). Deleting an assignment returns a pre-check: which processes would become unstaffed.

### 10.2 Roster operations

| Endpoint | Purpose |
| --- | --- |
| `POST /plans` | Body: month, name, options (seed, weights override). Starts a generation job, returns job id |
| `GET /jobs/{id}` | Job status and plan id when done |
| `GET /plans?month=YYYY-MM` | List versions |
| `GET /plans/{id}` | Plan metadata and solver stats |
| `GET /plans/{id}/roster?view=company&pod=1` | Grid for a view (see 10.3) |
| `PUT /plans/{id}/entries` | Batch edit cells, returns updated issues (delta validation) |
| `POST /plans/{id}/entries/lock` | Lock or unlock cells |
| `GET /plans/{id}/coverage?brand=&process=` | Daily required versus supply matrix |
| `GET /plans/{id}/issues?severity=&state=` | Issues list |
| `POST /plans/{id}/validate` | Full revalidation |
| `POST /issues/{id}/acknowledge` | Accept a blocker with reason |
| `GET /issues/{id}/suggestions` | Ranked resolutions with impact preview |
| `POST /plans/{id}/suggestions/apply` | Apply a chosen suggestion |
| `POST /plans/{id}/impact` | What-if: body is a proposed change, returns impact report without saving |
| `POST /plans/{id}/repair` | Run repair, returns diff |
| `POST /plans/{id}/repair/apply` | Commit diff |
| `POST /plans/{id}/branch` | Future: clone as scenario for comparison |
| `GET /plans/compare?a=&b=` | Future: metrics side by side |
| `POST /plans/{id}/submit` | Future: DRAFT to IN\_REVIEW (pod lead approval) |
| `POST /plans/{id}/publish` | Runs the publish gate |
| `GET /plans/{id}/export?format=csv` | CSV export (Excel is future) |

Two more endpoints support stale rosters (section 8.6): `POST /plans/{id}/recheck` runs a full check on a stale plan and updates its fingerprint, and `POST /plans/{id}/revise` creates a revised draft from a published or draft plan. Rows marked Future are not built in version 1.

### 10.3 Roster view response

One endpoint serves all five views by changing the filter; the frontend renders a shared grid.

```json
{
  'month': '2026-03',
  'days': [{ 'date': '2026-03-01', 'weekday': 6, 'holiday': null }],
  'rows': [
    {
      'employee': { 'id': 3, 'name': 'Aarav', 'pod': 'Alpha' },
      'cells': [
        { 'date': '2026-03-01', 'status': 'WORK', 'locked': false,
          'covers': ['Glowbar/CS', 'Glowbar/ACC'], 'issues': [] }
      ]
    }
  ],
  'coverage': [
    { 'process': 'Glowbar/CS', 'date': '2026-03-01', 'required': 1, 'supply': 1, 'state': 'OK' }
  ]
}
```

| View | Filter | Grouping |
| --- | --- | --- |
| Company | none | Rows grouped by pod |
| Pod | pod id | Rows of that pod, lead pinned on top |
| Brand | brand id | Employees assigned plus coverage rows per process |
| Process | process id | Staffing rows plus required versus supply |
| Employee | employee id | Single row, month calendar with leaves, holidays, covers |

### 10.4 Validation on edit

`PUT /plans/{id}/entries` response contains `issues_opened`, `issues_closed`, `issues_unchanged_count`. The UI shows a toast such as: 'Closed 1 issue, opened 1 (Glowbar CS 14 Mar uncovered)'. Hard rejections happen only for structurally invalid requests (unknown employee, date outside month); rule violations are allowed but flagged, because managers sometimes need to override.

---

## 11. Frontend Design (React, JavaScript)

### 11.1 Tooling

| Concern | Choice | Reason |
| --- | --- | --- |
| Language | JavaScript (ES2022) with JSX | Required by the brief |
| Build | Vite | Fast, simple deployment |
| Routing | React Router | Standard |
| Server state | TanStack Query | Caching, optimistic updates, polling jobs |
| UI state | React Context and useReducer | Filters, selected cell, side panel |
| Forms | React Hook Form with Zod schemas | Validation without TypeScript |
| Dates | date-fns | Small, tree-shakeable |
| Styling | Tailwind CSS | Fast consistent UI |
| Grid | Custom CSS grid, windowed with react-window if rows exceed 100 | Control over cell rendering |
| Type safety substitute | PropTypes plus JSDoc on shared helpers | No TypeScript, still documented |
| Tests | Vitest and React Testing Library | Pairs with Vite |

### 11.2 Pages

| Page | Purpose |
| --- | --- |
| Dashboard | Month picker, plan status, issue counts by severity, publish readiness |
| Roster | The main grid with view tabs (Company, Pod, Brand, Process, Employee), coverage strip, issue side panel |
| Coverage | Heatmap of brand and process by day, red for gap, amber for at-risk, green for OK |
| Issues | Filterable list; each issue expands to cause, impact and ranked suggestions |
| Leaves | Request, approve, reject; what-if impact preview before approving |
| Setup | Tabs for Employees, Pods, Brands, Processes, Assignments, Calendars, Coverage Rules, Holidays, Settings |
| Scenarios | Future: compare two plans on gaps, fairness, preference score, churn |
| Audit | Change history |

### 11.3 Roster grid behaviour

- Rows are employees; columns are dates; sticky header and first column.
- Cell colours by status: WORK, WEEKLY\_OFF, LEAVE, COMP\_OFF, HOLIDAY\_OFF, NON\_OPERATING\_OFF. A lock icon marks pinned cells; a small dot marks manual edits.
- Weekend and holiday columns are shaded; the header shows holiday names.
- A **coverage strip** under the grid shows required versus supply for the filtered process or brand; red cells list who is off.
- Clicking a cell opens a popover to change status, lock, add note, and see why this cell is flagged.
- Selecting an issue highlights the exact cells and coverage rows involved.
- Cells with open blockers show a red corner marker; hover shows the message.

### 11.4 Key interactions

1. **Generate:** choose month and optional scenario name, press Generate, progress indicator from job polling, land on the roster with issues summary.
2. **Edit and validate:** change a cell, optimistic update, response returns issue changes, toast shows what was opened or closed.
3. **Change flow:** in Leaves, select a pending leave, click Preview impact, see gaps and brands affected, approve, then open Issues to pick a suggestion or run Repair; the diff is shown before apply.
4. **Publish:** Publish button disabled, with a tooltip that lists the failed checks (open blockers or a stale plan); acknowledging a blocker needs a reason.

### 11.5 Component structure

```
src/
  api/            fetch client, query hooks per resource
  components/
    roster/       RosterGrid, RosterCell, CoverageStrip, ViewTabs, CellPopover
    issues/       IssueList, IssueCard, SuggestionList, ImpactPreview, DiffViewer
    setup/        EntityTable, EntityForm, AssignmentMatrix, CalendarProfileEditor
    common/       Modal, Toast, Badge, MonthPicker, Legend
  pages/          Dashboard, Roster, Coverage, Issues, Leaves, Setup, Scenarios, Audit
  state/          RosterContext, filters
  utils/          date helpers, status colours, formatters
  App.jsx  main.jsx
```

---

## 12. Sample Data Design

The sample data must show realistic staffing and every rule type. It is created by an idempotent seed script (`python -m app.seed`).

### 12.1 Size and shape

| Item | Count | Notes |
| --- | --- | --- |
| Pods | 4 | Alpha, Bravo, Charlie, Delta, each with a lead |
| Employees | 36 | 4 leads, 28 agents, 4 floaters (backup pool) |
| Brands | 30 | 24 single-resource brands (80%), 6 multi-resource brands |
| Processes | about 62 | Most single-resource brands have 2 or 3 processes |
| Public holidays | about 14 | Indian national and festival dates for the demo month |

### 12.2 Brand patterns to include

| Pattern | Count | Example |
| --- | --- | --- |
| Single employee, all processes, 365 days | 6 | Glowbar: CS, ACC, NDR all ALWAYS\_365, one owner (high-risk, demo for gaps) |
| Single employee, Sundays and holidays off | 10 | Urbanloop: CS and RET on MON\_SAT\_EXCEPT\_HOLIDAYS |
| Single employee, daily except holidays | 8 | Daily but closed on holidays |
| Two employees, split processes | 3 | One on CS, one on ACC and NDR |
| Three employees, split processes | 1 | CS, ACC, NDR each with an owner |
| Multiple employees on one shared process | 2 | Two on CS with minimum 2 on Mondays and Fridays |
| Mixed calendars in one brand | 2 | CS is 365; ACC is Mon to Sat |
| Employee on multiple brands | several | Floaters as BACKUP on 4 to 6 brands each |

### 12.3 Data conditions for the demo

- Leaves for a handful of employees across the month including one planned leave of a sole resource of a 365 brand, to create a gap that the floater can fix.
- At least two employees with preferred off weekdays and one with a preference that conflicts with coverage, to show preference versus mandatory.
- A public holiday on a weekday and one on a Sunday.
- One brand with a Monday minimum of 2.
- One unavoidable gap (sole employee on leave and no skilled backup) to show the escalation path.

* One employee who joins mid-month and one who leaves mid-month, to show partial weeks and an unstaffed process.
* One PENDING leave that would create a gap if approved.
* One employee who works a public holiday and earns a comp-off, and one approved comp-off leave.
* One day when a single backup is needed by two processes, to show the priority rule.

---

## 13. Backend Project Structure

```
backend/
  app/
    main.py                 FastAPI app, routers, CORS, static files
    config.py               Settings from environment variables
    db.py                   Engine, session, base
    models/                 SQLAlchemy models (one file per entity group)
    schemas/                Pydantic request and response models
    routers/                pods, employees, brands, processes, assignments,
                            calendars, leaves, plans, issues, settings
    services/               plan_service, change_service, publish_service, audit
    engines/
      snapshot.py           Read-only Snapshot data classes
      calendar_engine.py
      preflight.py
      solver.py             CP-SAT model
      validator.py          Rules and issue builders
      suggestions.py
      repair.py
    repositories/           Snapshot builder, persistence helpers
    seed.py                 Sample data
  alembic/                  Migrations
  tests/
    unit/                   calendar, validator, solver, suggestions
    scenarios/              End to end datasets with expected outcomes
    api/                    Router tests
  requirements.txt
  .env.example
```

`.env.example` entries: `DATABASE_URL`, `CORS_ORIGINS`, `SOLVER_TIME_LIMIT_SECONDS`, `SOLVER_WORKERS`, `LOG_LEVEL`, `SEED_ON_STARTUP`.

---

## 14. Cross-Cutting Concerns

| Topic | Decision |
| --- | --- |
| Authentication | Not in version 1. A simple `X-Role` header (MANAGER, POD\_LEAD) controls approval actions; real auth (JWT) is a documented extension |
| Concurrency | Each plan has a version number. If two people edit at the same time, the second save is refused with a clear message (HTTP 409) |
| Transactions | A service call equals one transaction; solver results are written in one commit |
| Audit | Every mutation writes actor, action, payload |
| Logging | Structured JSON logs with request id; solver stats logged per run |
| Validation of inputs | Pydantic for shape; domain checks in services (for example, leave end date after start date) |
| Performance | Grid payload for 40 employees and 31 days is about 1,300 cells, roughly 150 KB; coverage matrix computed in memory; indexes on (plan\_id, employee\_id, date) and (plan\_id, process\_id, date) |
| Security basics | CORS allow-list, parameterised queries via ORM, request size limits, no secrets in the repo |
| Export | CSV via the standard library, Excel via openpyxl, same roster payload as the grid |

---

## 15. Testing Strategy

Scheduling correctness is the core of the assessment, so testing concentrates on the engines.

### 15.1 Unit tests (pytest)

| Area | Cases |
| --- | --- |
| Calendar | 365 profile on Sunday and holiday, holiday-observing profile, override opens a closed day, coverage rule precedence (date over weekday over default) |
| Day classification | Leave beats holiday, leave on closed day, locked cell respected |
| Validator | Each issue code has a positive case and a negative case |
| Solver | Sole 365 employee gets a coverage gap, not a silent 31-day streak (PROTECT\_REST) |
| Solver | Two employees on a shared process never have the same off on a minimum-2 day |
| Solver | Backup covers the gap when available and is not used otherwise |
| Solver | Preference honoured when free, ignored when it conflicts with coverage |
| Suggestions | Each type returns only eligible candidates; ranking puts zero-new-issue options first |
| Repair | Frozen cells unchanged, diff contains only the region, stability penalty reduces churn |

More cases that must be tested, one for each rule in section 3:

- Weekly offs needed for a week cut by the month edge and for a week with leave (the table in rule R1).
- A joiner and a leaver in the middle of the month.
- A PENDING leave is ignored by default and used when `enforce_pending_leaves` is true.
- A public holiday: HOLIDAY\_OFF for closed processes, a comp-off credit for a 365-day process.
- A call-in creates COMP\_OFF\_OWED and does not raise WEEKLY\_OFF\_MISSING.
- One backup needed in two places: the HIGH priority process is filled first.
- With COVERAGE\_FIRST, the weekly off is cancelled and WEEKLY\_OFF\_MISSING is raised.
- A stale draft cannot be published until Re-check is run; a plan with an open BLOCKER cannot be published.

### 15.2 Random data checks

For randomly generated datasets (seeded), assert invariants of the full pipeline:

- No entry marks WORK on an approved leave day.
- Every issue reported by the validator corresponds to a real shortfall when recomputed by a brute-force counter.
- If the validator reports zero blockers, brute force coverage confirms all required days are covered.
- Solving twice with the same seed gives identical entries.

### 15.3 Frontend tests

Component tests for RosterGrid cell rendering, coverage strip colours, issue highlighting, and the leave impact preview. One Playwright smoke test (optional): generate, edit a cell, see issue change.

---

## 16. Deployment

| Component | Option | Notes |
| --- | --- | --- |
| Database | Neon or Supabase free PostgreSQL | Persistent; seeded on first start |
| App | Single Docker image on Render (or Railway, Fly.io) | Multi-stage build: Node builds the React app, Python image serves the API and the static files |
| Alternative | Frontend on Vercel, backend on Render | Needs CORS configuration |

A single container avoids CORS issues and simplifies the public URL. The seed script runs at startup when `SEED_ON_STARTUP=true` and the database is empty, so the reviewer always sees realistic data. A `/health` endpoint is provided for the platform health check. Free tiers may sleep; mention a cold-start delay in the README.

**Dockerfile outline:**

```
Stage 1: node:20 - npm ci, npm run build
Stage 2: python:3.12-slim - pip install requirements,
         copy backend, copy built frontend to /app/static,
         run alembic upgrade head, start uvicorn
```

---

## 17. Build Plan (about 2 days of focused work)

| Block | Work | Output |
| --- | --- | --- |
| 1 (2 h) | Models, migrations, seed data, CRUD routers | Data in DB, API explorer works |
| 2 (3 h) | CalendarEngine, day classification, Snapshot, tests | Demand per process per day is correct |
| 3 (2 h) | ValidationEngine and issue catalog, tests | Any entries can be validated |
| 4 (4 h) | Preflight, CP-SAT solver, decode, job runner | Roster generation works end to end |
| 5 (4 h) | React setup pages and roster grid with five views | Visible, usable roster |
| 6 (2 h) | Edit with delta validation, issue panel, publish gate | Manual control works |
| 7 (3 h) | Leave flow, impact analysis, suggestions, repair | The change scenario works |
| 8 (2 h) | Deploy, README, approach note, demo video | Submission ready |

**Cut order if time is short** (protect the top first): correctness of calendar and validator, solver with coverage and weekly off, five views, conflict panel, leave change handling. Drop first: scenario comparison, approvals, export, notifications.

---

## 18. Demo Video Script (3 to 5 minutes)

| Time | Scene |
| --- | --- |
| 0:00 | Introduce the problem and data model in one slide (brand calendar versus employee schedule) |
| 0:30 | Setup: show brands with different calendar profiles and an assignment matrix; add a coverage rule (Monday minimum 2) live |
| 1:15 | Generate the roster for the month; show the solver stats and first issue summary |
| 1:45 | Walk through views: company, pod, a single-resource 365 brand, a multi-employee brand, one employee |
| 2:30 | Conflict detection: open the unavoidable gap, show cause and why it cannot be auto-fixed; manually move a weekly off and watch the validator open and close issues |
| 3:15 | Change handling: approve a leave for the sole resource of Glowbar, preview impact, see the gap, apply the backup suggestion, or run repair and review the diff |
| 4:15 | Publish gate: blocker blocks publish; acknowledge with reason; publish |
| 4:45 | Wrap up with the architecture in one sentence |

---

## 19. README: Answers to the Eight Questions

These are drafted so they can be pasted into the README and refined after the build.

**1. How did you model employees, brands, processes, pods, and their relationships?** Brands own processes. Processes carry the operating calendar and coverage rules. Employees belong to a pod and are linked to processes through assignments that have a type (primary, backup, shared). A brand is therefore never directly linked to an employee; the relationship is derived through its processes, which lets one employee own many processes in one brand, work on multiple brands, or share a process with colleagues without special cases.

**2. How does your system generate a roster and determine whether it satisfies the constraints?** A calendar engine converts rules into daily demand per process. A CP-SAT model decides who works each free day so that demand is met, weekly offs and consecutive-day limits are respected, and preferences and fairness are optimised, with penalty slack on every rule so the model is always solvable. A separate validator then recomputes coverage and every rule from the saved entries; that independent check is the source of truth for whether a roster is valid.

**3. How did you handle single-resource versus multi-employee brands?** They use the same model. A single-resource brand is simply a brand where every process has one primary assignment to the same person, so supply on a required day is at most 1. Preflight marks them as single points of failure and the solver treats their weekly off as a coverage gap unless a backup exists. Multi-employee brands stagger offs among people on the same process and rely on the minimum staffing rules.

**4. What happens when an employee manages all processes for a brand but is unavailable on a required working day?** The validator opens a COVERAGE\_GAP (or UNAVOIDABLE\_GAP when no one can cover) for every process of that brand on that date, explains the cause, shows other brands the person also affects, and lists ranked fixes: backup, comp-off call-in, swap weekly off, move the leave, or accept the risk with a written reason. Nothing is silently dropped, and publishing is blocked until each blocker is resolved or acknowledged.

**5. How does your system handle conflicting requirements or insufficient staffing?** Rules have four levels (section 3.1): fixed facts, rest rules, client coverage and soft goals. By default, rest rules come before coverage, so a missing person is shown as a coverage gap and is never hidden by cancelling someone's weekly off. A setting can swap those two levels. Lower levels are given up first, and every broken rule becomes an issue with a place and a cause. Preferences always lose to coverage.

**6. Which parts did you automate and which are under human control?** Automated: calendar resolution, draft generation, validation, impact analysis, suggestion ranking, bounded repairs. Human controlled: approving leaves, locking cells, choosing between suggestions, accepting a gap with a reason, publishing. Requirements that touch people and clients carry accountability, so the system proposes and explains while the manager decides.

**7. If the company doubled its team and brand count, what would you change?** Solve per pod or per connected component (processes and employees that share no one with others can be solved independently and in parallel). Move solving to a worker queue (Celery or RQ with Redis), precompute coverage matrices incrementally, add pagination and virtualised grids, cache the calendar resolution, add real authentication with roles and tenants, and move from polling to server-sent events for job status.

**8. If you had one more week, what would you improve first?** Confidence in the engine: a larger scenario test suite with historical rosters, real shift support with time windows and handovers, and a learning layer for preferences and leave patterns. After that: approval workflows with notifications and an LLM-assisted explanation layer on top of the deterministic issue details (text only, never decisions).

---

## 20. Risks and Mitigations

| Risk | Mitigation |
| --- | --- |
| Solver time on larger data | Time limit, warm start, per-pod decomposition, clear error message if no result is found |
| Ambiguous rule interpretation (for example, is a leave a weekly off) | Assumptions section, configurable settings, tests that pin behaviour |
| Validator and solver disagree | Validator is the authority; property tests compare it with a brute-force counter |
| UI becomes slow on large grids | Windowed rendering, memoised cells, server-side filtering |
| Free hosting cold starts | README note, health endpoint, small image |
| Scope creep | Cut order in section 17; optional features only after the core works |

---

## 21. Approach Note (for the email, 2 to 3 sentences)

The system separates what a brand needs (operating calendar and coverage rules per process) from what an employee does (a daily work or off entry), and generates the roster with an OR-Tools CP-SAT model that treats coverage, weekly offs and preferences as tiered constraints. An independent validation engine recomputes coverage and flags every gap with its cause and ranked fixes, so the manager can edit, repair locally after a leave, and publish only when blockers are resolved or consciously accepted. The stack is Python and FastAPI on the back end with a JavaScript React front end, deployed as a single container with seeded sample data.


---

## 20. Autopilot, Roles & Approval Workflow (Implemented Extension)

- **Roles & Scoping (`X-Role`, `X-Employee-Id`, `X-Pod-Id`):**
  - `TEAM_MEMBER`: views own schedule, previews and submits own leave requests.
  - `POD_LEAD`: views own pod's schedule, approves own pod's leave requests and pod roster, edits own pod's draft shifts.
  - `OPS_MANAGER`: full access including `automation_level`, setup, accepting unfixed risks, approving any pod, and publishing.
- **Autopilot Engine & APScheduler (`Asia/Kolkata`):**
  - `automation_level` (`1` Suggest only, `2` Auto-apply safe fixes [default], `3` Full autopilot until approval).
  - Domain mutations (leaves, assignments, employees, holidays, coverage rules) automatically re-check and repair affected plans; mutations after `PUBLISHED` automatically create a revised `REVIEW` draft while keeping `PUBLISHED` official.
  - Daily APScheduler job (`SQLAlchemyJobStore`) auto-builds next month's draft within `auto_build_days_before_month` (default `10`), re-checks stale plans, and sends in-app notifications.
- **Plan Lifecycle:** `DRAFT -> REVIEW -> READY -> PUBLISHED -> ARCHIVED` with per-pod `PodApproval` records and `"Approve and publish"` on the `"Needs your decision"` Approvals Inbox.
