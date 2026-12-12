# Smart Roster — Audit 3: UI API Path & Issue/Schedule Count Mismatch

## 1. Environment & API Path
- **Database:** `sqlite:///./roster.db`
- **Route:** `POST /api/v1/plans` with `{"month": "2027-01"}` -> `202 Accepted` (`job_id=1`, `plan_id=3`).
- **Coverage (`GET /api/v1/plans/3/summary`):** `1691/1691 (100.0%)`, `uncovered_client_days: 0`.

## 2. Raw Issues Breakdown (`GET /api/v1/plans/3/issues` = 201 rows)
| Code | Severity | State | Count | Root Cause |
|---|---|---|---:|---|
| `PROCESS_UNSTAFFED` | `BLOCKER` | `OPEN` | 86 | Crestline ACC (24) + Skyline CS/ACC after Aditya left (62) have 0 assigned staff |
| `BACKUP_OVERALLOCATED` | `BLOCKER` | `OPEN` | 15 | `validator.py` checks `processes_covered > 1` instead of `clients_covered > 1` for floaters |
| `EMPLOYEE_UNASSIGNED` | `WARNING` | `OPEN` | 2 | `Kavya` and `Arjun` (floaters) have no static `Assignment` rows |
| `PREFERENCE_NOT_MET` | `INFO` | `OPEN` | 90 | Soft off-day preferences overridden for coverage |
| `FAIRNESS_IMBALANCE` | `INFO` | `OPEN` | 4 | Weekend spread > threshold |
| `SPOF_RISK` | `INFO` | `OPEN` | 3 | Single-person clients |
| `CARRY_IN_MISSING` | `INFO` | `OPEN` | 1 | No prior published month |

## 3. Root Cause of Mismatch (Schedule vs Problems vs Home)
1. **Schedule** counts raw `Issue` rows / `problem_employee_days` (`46`–`101`), while **Problems** (`GET /issues/grouped`) groups them into `3` cards (`1` Setup, `2` Schedule).
2. `BACKUP_OVERALLOCATED` (`15` blockers) is a false positive: a `FLOATER` covering all work types of **1 client** (`CS, ACC, NDR`) covers 3 processes on 1 client, which is valid by rule.
3. `EMPLOYEE_UNASSIGNED` (`2` warnings) is a false positive for `FLOATER`s, whose job is to float across clients rather than hold static `PRIMARY` assignments.
4. `Crestline ACC` and `Vikram: Backup covering too many processes` had `recommended_fix = None` (`rec_fix=False`), leaving the user with no one-click fix.

## 4. Step 1 Breakdown of the 86 Blockers (`2027-01`, seed `1`)
- `Total BLOCKER OPEN issues: 86 | Already covered by relief: 86`
  - `PROCESS_UNSTAFFED | Crestline ACC`: 24 days (`2027-01-02 .. 2027-01-30`) — all 24 covered by relief
  - `PROCESS_UNSTAFFED | Skyline ACC`: 31 days (`2027-01-01 .. 2027-01-31`) — all 31 covered by relief
  - `PROCESS_UNSTAFFED | Skyline CS`: 31 days (`2027-01-01 .. 2027-01-31`) — all 31 covered by relief
- **Root Cause:** `validator.py` emits `PROCESS_UNSTAFFED` as a per-day `BLOCKER` even when `supply >= required` via relief.
