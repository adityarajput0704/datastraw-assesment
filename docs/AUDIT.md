# Smart Roster — Phase 0 Audit

This audit reproduces the current state of the December 2026 draft and documents the root causes and planned fixes.

## 1. Coverage & Floaters (Isha, Vikram)
- **What we saw:** Floaters (`Isha`, `Vikram`) are rarely or never shown covering clients, and when a floater is assigned to one process of a client (e.g., `Glowbar CS`), `Glowbar ACC` and `Glowbar NDR` remain uncovered when `Aarav` is off.
- **Root cause:**
  1. `solver.py` does not model `cover[floater, client, day]` inside the CP-SAT objective as a client-level relief assignment; floater coverage is patched *after* solving via `auto_cover_gaps` in `suggestions.py`.
  2. `auto_cover_gaps` only adds coverage for a single `process_id` at a time and does not require a floater to cover **all** open processes of a client on a day, nor does it optimize weekly-off placement jointly with floater availability.
- **Fix (Phase 2):** Model `work[e, d]` and `cover[f, c, d]` directly in CP-SAT: Stage 1 minimizes weighted uncovered client-days, Stage 2 optimizes preferences/fairness/switches. A floater covers all open work types of one client on a day (requiring the skill for each).

## 2. Weekly Off Clustering
- **What we saw:** Multiple single-person clients lose their only worker on the same day, exceeding the number of available floaters.
- **Root cause:** `solver.py` places weekly offs independently per employee without a global constraint/objective balancing daily relief demand against available floaters, and preferred off days can cluster.
- **Fix (Phase 2):** Plan weekly offs jointly in CP-SAT so single-person client offs are staggered across the week to match available floaters.

## 3. Contradictory Counts (Home vs Problems vs Schedule vs Client Coverage)
- **What we saw:** Home can say `"Everything is covered. Ready to publish."` and the Problems page can show `0` problems, while Schedule shows problem cells and Client Coverage shows uncovered client-days.
- **Root cause:**
  1. Each screen computes or filters counts differently (`dashboard` counts `Issue` rows, `inbox` filters `SCHEDULE` `OPEN` `BLOCKER`s, `Client Coverage` counts `supply < required` cells, `Schedule` counts `Issue` markers per employee/date).
  2. `Dashboard.jsx` checks `totalWaiting === 0` from `/inbox` instead of checking uncovered client-days from a single source of truth.
- **Fix (Phase 1):** One backend function computes every uncovered client-day from the roster and exposes it via `GET /plans/{id}/summary`. Home, Problems, Schedule, Client Coverage, Publish, and History all read from this single source of truth.

## 4. Skyline Uncovered After 18 Dec (Aditya's Last Day)
- **What we saw:** `Aditya` has `left_on = 2026-12-18`. From `19 Dec` to `31 Dec`, `Skyline CS` and `Skyline ACC` show `0/1` on Client Coverage, but no single clear setup/staffing problem card explains it.
- **Root cause:**
  1. In `seed.py`, `Aditya` is assigned to `Skyline ACC` without having the `ACC` skill.
  2. Uncovered days after a leaver's `left_on` date are emitted as individual `PROCESS_UNSTAFFED` / `COVERAGE_GAP` rows rather than one consolidated setup/staffing story.
- **Fix (Phase 3 & 7):** Fix seed skill mismatches, and group a leaver's post-departure uncovered range into one clear setup/staffing proposal card.

## 5. Build Dialog & Cancelled Weekly Offs
- **What we saw:** Settings/build options still expose `"Cancel the weekly off to cover the client"` (`COVERAGE_FIRST`).
- **Root cause:** Legacy `rest_vs_coverage = COVERAGE_FIRST` option in settings and solver.
- **Fix (Phase 2 & Hard Rule 3):** Never cancel a weekly off or exceed `max_consecutive_days` (6) to fix coverage; remove `COVERAGE_FIRST` from UI and solver.

## 6. Invented Holidays
- **What we saw:** Seeded `public_holidays` includes invented dates `2026-12-09` (`Winter Festival`) and `2026-12-20` (`Solstice Day`).
- **Root cause:** Hard-coded placeholder holidays in `seed.py`.
- **Fix (Phase 6):** Replace with real Indian national/state holidays via the Python `holidays` package, with `source` and `verified` flags, and default planning month set to next month (`2027-01`).

---

## 7. Detailed Audit Measurements (Additions)

### 7.1 Problems Page vs Issue Rows (December 2026 Draft)
- **Issue rows in DB (`Plan #2, v1, DRAFT`):**
  - `COVERAGE_GAP` (`BLOCKER`, `OPEN`): `12`
  - `PROCESS_UNSTAFFED` (`BLOCKER`, `OPEN`): `51`
  - `UNAVOIDABLE_GAP` (`BLOCKER`, `OPEN`): `1`
  - `FAIRNESS_IMBALANCE` (`INFO`, `OPEN`): `4`
  - `PREFERENCE_NOT_MET` (`INFO`, `OPEN`): `61`
  - `SPOF_RISK` (`INFO`, `OPEN`): `3`
- **Grouped query behind each tab (`list_grouped_issues`):**
  - `Setup` tab (`kind="SETUP"`, `state=OPEN`, `BLOCKER` or `PENDING_LEAVE`): `1` group (`Crestline ACC`).
  - `Schedule` tab (`kind="SCHEDULE"`, `state=OPEN`, `BLOCKER` or `PENDING_LEAVE`): `5` groups.
  - Why a Problems page can show `0` while gaps exist: when `include_info=False` and `kind` filters only `OPEN` `BLOCKER`s, `INFO` issues and any `ACKNOWLEDGED` or ungrouped `0/n` cells are hidden, whereas `Client Coverage` counts every `supply < required` cell directly.

### 7.2 Floater Cover Rejection Reasons (5 Uncovered Client-Days)
Floaters in seed: `Isha` (Pod 1, `CS, ACC, RET, NDR`), `Vikram` (Pod 2, `CS, ACC, RET, NDR`), `Reyansh` (Pod 3, `CS, ACC, RET, NDR`), `Simran` (Pod 4, `CS, ACC, RET, NDR`).
1. **`2026-12-01 Kinetix OTHER` (0/1):** `Isha`, `Reyansh`, `Simran` are `WORK` but lack `OTHER` skill (`has_skill(OTHER)=False`); `Vikram` is `WEEKLY_OFF`.
2. **`2026-12-01 Crestline ACC` (0/1):** `Isha` (`already_covering=3`), `Reyansh` (`already_covering=2`), `Simran` (`already_covering=2`) are `WORK` and have `ACC`, but `auto_cover_gaps` only patches single `process_id`s and respects `max_daily_processes` / assignment matching; `Vikram` is `WEEKLY_OFF`.
3. **`2026-12-02 Crestline ACC` (0/1):** `Isha` is `WEEKLY_OFF`; `Vikram` (`already_covering=1`), `Reyansh` (`already_covering=0`), `Simran` (`already_covering=1`) are `WORK` with `ACC` but not assigned to `Crestline ACC` and `auto_cover_gaps` only runs `USE_BACKUP` when a `BACKUP` assignment or `auto_cover_gaps` pass matches.
4. **`2026-12-03 Skyline CS` (0/1):** `Isha`, `Vikram`, `Reyansh` are `WORK` (`already_covering=1`, `has_skill(CS)=True`); `Simran` is `WEEKLY_OFF`.
5. **`2026-12-03 Skyline ACC` (0/1):** `Isha`, `Vikram`, `Reyansh` are `WORK` (`already_covering=1`, `has_skill(ACC)=True`); `Simran` is `WEEKLY_OFF`.

### 7.3 Capacity Math by Week (December 2026 & January 2027)
Single-person clients: **13** | Active floaters: **4** (`Isha`, `Vikram`, `Reyansh`, `Simran` — all have `CS, ACC, RET, NDR`; none has `OTHER`, which is only needed by `Kinetix OTHER` covered by `Zoya`).

| Month | Week Starting | Days | Single-Person Relief Needed | Floater-Days Available | Shortfall |
|---|---|---:|---:|---:|---:|
| 2026-12 | 2026-11-30 | 6 | 13 | 20 | 0 |
| 2026-12 | 2026-12-07 | 7 | 13 | 24 | 0 |
| 2026-12 | 2026-12-14 | 7 | 13 | 24 | 0 |
| 2026-12 | 2026-12-21 | 7 | 13 | 24 | 0 |
| 2026-12 | 2026-12-28 | 4 | 13 | 12 | **1** |
| 2027-01 | 2026-12-28 | 3 | 0 | 12 | 0 |
| 2027-01 | 2027-01-04 | 7 | 13 | 24 | 0 |
| 2027-01 | 2027-01-11 | 7 | 13 | 24 | 0 |
| 2027-01 | 2027-01-18 | 7 | 13 | 24 | 0 |
| 2027-01 | 2027-01-25 | 7 | 13 | 24 | 0 |

- **Conclusion:** Zero uncovered client-days for weekly-off relief is mathematically achievable in all full weeks of **December 2026** and **January 2027** with 4 floaters (24 floater-days vs 13 relief-days), except the partial 4-day week `2026-12-28` (12 floater-days vs 13 relief-days, shortfall **1** — add **1 floater** or stagger into January) and `Kinetix OTHER` (only `Zoya` has `OTHER`).

### 7.4 Skill Mapping Confirmation
- Yes: each employee `skills` entry (e.g., `CS`, `ACC`, `RET`, `NDR`, `OTHER`) maps directly to `ProcessType.code`.
- Yes: `Zoya` has `skills = ['OTHER']`, and `Kinetix OTHER` is the only process with `ProcessType.code == 'OTHER'`.

### 7.5 Phase 0 Failing/XFail Tests
- `tests/api/test_phase0_audit.py::test_audit_no_invented_holidays_and_no_skill_mismatch` (`XFAIL`)
- `tests/api/test_phase0_audit.py::test_audit_plan_summary_single_source_of_truth` (`XFAIL`)
