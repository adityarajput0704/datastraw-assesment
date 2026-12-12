# Smart Roster — Audit 2: Solver vs Validator Coverage Disagreement

## Root Cause
In `2027-01` (seed `42`), the two-stage CP-SAT solver achieved **`OPTIMAL` with `stage1_missing_total = 0` and `missing_total = 0`** (`rest_short_total = 0`, `solve_time_ms = 10076`).
However, `validator.compute_supply` only counted `RosterCoverage` rows when the covering employee had an explicit `Assignment` row for that `process_id` in `snapshot.assignments`. When a `FLOATER` (`Isha`, `Arjun`, `Reyansh`, etc.) covered a client via `cover[f, c, d]`, the `RosterCoverage` row was emitted (`cov_rows=[9]`), but `compute_supply` ignored it and returned `0`.

## Five-Day Side-by-Side Comparison (`2027-01`, seed `42`)

| Date | Client & Work Type | Required (Solver & Validator) | Solver `cov_rows` | Cover Person Skills | Validator `compute_supply` | Root Cause |
|---|---|---:|---|---|---|---|
| 2027-01-01 | NovaCare CS (`proc=6`) | 1 | `[9]` (Isha, FLOATER) | `CS, ACC, RET, NDR, OTHER` | `0` | `compute_supply` ignored `RosterCoverage` for floater without `Assignment` row on `proc=6` |
| 2027-01-01 | NovaCare ACC (`proc=7`) | 1 | `[9]` (Isha, FLOATER) | `CS, ACC, RET, NDR, OTHER` | `0` | `compute_supply` ignored `RosterCoverage` for floater without `Assignment` row on `proc=7` |
| 2027-01-01 | Skyline CS (`proc=9`) | 1 | `[38]` (Arjun, FLOATER) | `CS, ACC, RET, NDR` | `0` | `compute_supply` ignored `RosterCoverage` for floater without `Assignment` row on `proc=9` |
| 2027-01-01 | Skyline ACC (`proc=10`) | 1 | `[38]` (Arjun, FLOATER) | `CS, ACC, RET, NDR` | `0` | `compute_supply` ignored `RosterCoverage` for floater without `Assignment` row on `proc=10` |
| 2027-01-02 | Glowbar CS (`proc=1`) | 1 | `[29]` (Reyansh, FLOATER) | `CS, ACC, RET, NDR` | `0` | `compute_supply` ignored `RosterCoverage` for floater without `Assignment` row on `proc=1` |

## Fix (Step 2)
Create a single pure module `backend/app/engines/coverage.py` with `required(snapshot, proc, date)`, `supply(snapshot, proc_id, date, entries, coverage_rows)`, and `uncovered(snapshot, proc_id, date, entries, coverage_rows)` that counts both `PRIMARY` working staff and any working, skilled `RosterCoverage` relief row (`SHARED`, `BACKUP`, or `FLOATER`).
