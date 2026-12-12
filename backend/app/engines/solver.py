"""Pure OR-Tools CP-SAT Scheduling Engine (Section 7)."""

from dataclasses import dataclass
import datetime as dt
import time
from typing import Any

from ortools.sat.python import cp_model

from app.engines.calendar_engine import (
    FREE_CELL,
    active_assignments_on,
    classify_all,
    compute_week_requirements,
    is_employed,
    required,
    week_monday,
)
from app.engines.snapshot import CoverageCellData, EntryData, Snapshot


class SolverFailedError(RuntimeError):
    """Raised when CP-SAT fails to produce any feasible solution."""


@dataclass(frozen=True)
class SolverResult:
    entries: dict[tuple[int, dt.date], EntryData]
    coverage: tuple[CoverageCellData, ...]
    stats: dict[str, Any]


def solve_roster(
    snapshot: Snapshot,
    frozen_cells: set[tuple[int, dt.date]] | None = None,
    warm_start_entries: dict[tuple[int, dt.date], EntryData] | None = None,
    warm_start_coverage: list[CoverageCellData] | None = None,
    minimize_changes: bool = False,
) -> SolverResult:
    """Build and solve the CP-SAT roster model for snapshot (Section 7.4).

    Args:
        snapshot: Immutable month snapshot.
        frozen_cells: Optional set of (employee_id, date) cells kept identical to
            warm_start_entries (used by RepairEngine).
        warm_start_entries: Optional previous entries used for hints and stability cost.
        warm_start_coverage: Optional previous coverage rows used for hints.
        minimize_changes: If True, applies the repair stability penalty (200) per changed cell.
    """
    t0 = time.monotonic()
    frozen_cells = frozen_cells or set()
    warm_start_entries = warm_start_entries or {}
    warm_cov_set = (
        {(c.employee_id, c.process_id, c.date) for c in warm_start_coverage}
        if warm_start_coverage
        else set()
    )

    classifications = classify_all(snapshot)
    week_reqs = compute_week_requirements(snapshot, classifications)

    rest_vs_coverage = str(snapshot.settings.get("rest_vs_coverage", "PROTECT_REST"))
    max_consec_global = int(snapshot.settings.get("max_consecutive_days", 6))
    max_backup_global = int(snapshot.settings.get("max_backup_concurrency", 1))
    time_limit = float(snapshot.settings.get("solver_time_limit_seconds", 20))
    seed = int(snapshot.settings.get("solver_random_seed", 42))
    workers = int(snapshot.settings.get("solver_workers", 1))

    if rest_vs_coverage == "COVERAGE_FIRST":
        missing_base_cost = 10_000_000
        rest_short_cost = 100_000
        streak_over_cost = 50_000
    else:
        missing_base_cost = 1_000_000
        rest_short_cost = 10_000_000
        streak_over_cost = 5_000_000

    model = cp_model.CpModel()
    stage1_terms: list[Any] = []
    objective_terms: list[Any] = []

    # Decision variables: work_vars[(e, d)] for FREE non-frozen cells
    work_vars: dict[tuple[int, dt.date], cp_model.IntVar] = {}
    fixed_work: dict[tuple[int, dt.date], int] = {}

    for emp in snapshot.employees.values():
        if not emp.active:
            continue
        for d in snapshot.dates:
            cls = classifications[(emp.id, d)]
            if cls.status is None:
                continue
            if (emp.id, d) in frozen_cells and (emp.id, d) in warm_start_entries:
                fixed_work[(emp.id, d)] = 1 if warm_start_entries[(emp.id, d)].status == "WORK" else 0
                continue
            if cls.status == FREE_CELL:
                var = model.NewBoolVar(f"w_{emp.id}_{d.isoformat()}")
                work_vars[(emp.id, d)] = var
                if (emp.id, d) in warm_start_entries:
                    hint = 1 if warm_start_entries[(emp.id, d)].status == "WORK" else 0
                    model.AddHint(var, hint)
                    if minimize_changes:
                        # Penalty 200 if cell flips from old roster
                        if hint == 1:
                            objective_terms.append(200 * (1 - var))
                        else:
                            objective_terms.append(200 * var)
                # Preference penalty (10) when WEEKLY_OFF is assigned on non-preferred weekday
                if emp.preferred_off_weekdays and d.weekday() not in emp.preferred_off_weekdays:
                    objective_terms.append(10 * (1 - var))
            else:
                fixed_work[(emp.id, d)] = 1 if cls.status == "WORK" else 0

    def work_expr(emp_id: int, target_date: dt.date):
        if (emp_id, target_date) in work_vars:
            return work_vars[(emp_id, target_date)]
        return fixed_work.get((emp_id, target_date), 0)

    # Coverage variables covers[e, p, d] for SHARED / BACKUP assignments
    covers_vars: dict[tuple[int, int, dt.date], cp_model.IntVar] = {}
    covers_by_emp_date: dict[tuple[int, dt.date], list[cp_model.IntVar]] = {}
    covers_by_proc_date: dict[tuple[int, dt.date], list[cp_model.IntVar]] = {}
    primary_by_proc_date: dict[tuple[int, dt.date], list[Any]] = {}

    for d in snapshot.dates:
        for emp in snapshot.employees.values():
            if not emp.active or not is_employed(emp, d):
                continue
            cls = classifications[(emp.id, d)]
            if cls.status is None:
                continue
            w_var_or_const = work_expr(emp.id, d)
            if isinstance(w_var_or_const, int) and w_var_or_const == 0:
                continue

            for asgn in active_assignments_on(snapshot, emp.id, d):
                proc = snapshot.processes.get(asgn.process_id)
                if proc is None or not proc.active:
                    continue
                req = required(snapshot, proc, d)
                if req <= 0:
                    continue
                if asgn.type == "PRIMARY":
                    primary_by_proc_date.setdefault((proc.id, d), []).append(w_var_or_const)
                elif asgn.type in ("SHARED", "BACKUP"):
                    if emp.skills and proc.process_type_code not in emp.skills:
                        continue
                    cvar = model.NewBoolVar(f"cov_{emp.id}_{proc.id}_{d.isoformat()}")
                    covers_vars[(emp.id, proc.id, d)] = cvar
                    covers_by_emp_date.setdefault((emp.id, d), []).append(cvar)
                    covers_by_proc_date.setdefault((proc.id, d), []).append(cvar)

                    if (emp.id, proc.id, d) in warm_cov_set:
                        model.AddHint(cvar, 1)

                    # C1: covers[e, p, d] <= work[e, d]
                    if isinstance(w_var_or_const, int):
                        # Fixed WORK=1 -> covers <= 1 (always true)
                        pass
                    else:
                        model.Add(cvar <= w_var_or_const)

                    # Frozen coverage for frozen cells in repair mode
                    if (emp.id, d) in frozen_cells and warm_start_coverage is not None:
                        was_cov = 1 if (emp.id, proc.id, d) in warm_cov_set else 0
                        model.Add(cvar == was_cov)

                    if asgn.type == "BACKUP":
                        objective_terms.append(30 * cvar)

    # C2: Sum of covers[e, *, d] <= daily limit
    for (emp_id, d), cvars in covers_by_emp_date.items():
        emp = snapshot.employees[emp_id]
        limit = emp.max_backup_concurrency if emp.max_backup_concurrency is not None else max_backup_global
        model.Add(sum(cvars) <= limit)

    # C2b: Client-level floater coverage cover[f, c, d]
    # A floater covers ALL open work types of one client c on day d (if skilled for all).
    floater_client_vars: dict[tuple[int, int, dt.date], cp_model.IntVar] = {}
    open_procs_by_brand_date: dict[tuple[int, dt.date], list[Any]] = {}
    for proc in snapshot.processes.values():
        if not proc.active:
            continue
        for d in snapshot.dates:
            if required(snapshot, proc, d) > 0:
                open_procs_by_brand_date.setdefault((proc.brand_id, d), []).append(proc)

    for d in snapshot.dates:
        for emp in snapshot.employees.values():
            if not emp.active or emp.role != "FLOATER" or not is_employed(emp, d):
                continue
            cls = classifications[(emp.id, d)]
            if cls.status is None:
                continue
            w_var_or_const = work_expr(emp.id, d)
            if isinstance(w_var_or_const, int) and w_var_or_const == 0:
                continue
            if (emp.id, d) in frozen_cells:
                continue

            day_fl_vars: list[cp_model.IntVar] = []
            for brand_id, b_procs in open_procs_by_brand_date.items():
                if brand_id[1] != d:
                    continue
                bid = brand_id[0]
                if not all((not emp.skills) or (p.process_type_code in emp.skills) for p in b_procs):
                    continue
                fcvar = model.NewBoolVar(f"fl_{emp.id}_{bid}_{d.isoformat()}")
                floater_client_vars[(emp.id, bid, d)] = fcvar
                day_fl_vars.append(fcvar)
                if not isinstance(w_var_or_const, int):
                    model.Add(fcvar <= w_var_or_const)
                for p in b_procs:
                    covers_by_proc_date.setdefault((p.id, d), []).append(fcvar)
                brand = snapshot.brands.get(bid)
                same_pod = brand is not None and emp.pod_id == brand.pod_id
                objective_terms.append((15 if same_pod else 25) * fcvar)
            if day_fl_vars:
                existing_cov_vars = covers_by_emp_date.get((emp.id, d), [])
                model.Add(sum(day_fl_vars) + sum(existing_cov_vars) <= 1)

    # C3: Coverage for every open process p and date d
    missing_vars: dict[tuple[int, dt.date], cp_model.IntVar] = {}
    for proc in snapshot.processes.values():
        if not proc.active:
            continue
        prio_factor = 2 if proc.priority == "HIGH" else 1
        tie_bonus = max(0, 1000 - proc.id)
        for d in snapshot.dates:
            req = required(snapshot, proc, d)
            if req <= 0:
                continue
            mvar = model.NewIntVar(0, req, f"miss_{proc.id}_{d.isoformat()}")
            missing_vars[(proc.id, d)] = mvar
            supply_terms = (
                primary_by_proc_date.get((proc.id, d), [])
                + covers_by_proc_date.get((proc.id, d), [])
            )
            model.Add(sum(supply_terms) + mvar >= req)
            stage1_terms.append((missing_base_cost * prio_factor + tie_bonus) * mvar)
            # Small convex preference to reduce deeper shortfalls first (Rule R7)
            if req >= 2:
                extra_gap = model.NewIntVar(0, req - 1, f"miss2_{proc.id}_{d.isoformat()}")
                model.Add(extra_gap >= mvar - 1)
                stage1_terms.append(500 * extra_gap)

    # C4: Weekly off for every employee e and week w
    rest_short_vars: dict[tuple[int, dt.date], cp_model.IntVar] = {}
    for (emp_id, wk_start), wk_req in week_reqs.items():
        if wk_req.counted_days == 0:
            continue
        off_terms: list[Any] = [wk_req.natural_offs]
        for d in wk_req.dates_in_month:
            cls = classifications[(emp_id, d)]
            if cls.status is None:
                continue
            if (emp_id, d) in work_vars:
                off_terms.append(1 - work_vars[(emp_id, d)])
            elif (emp_id, d) in frozen_cells and (emp_id, d) in warm_start_entries:
                we = warm_start_entries[(emp_id, d)]
                if we.status == "WEEKLY_OFF" or (we.status == "WORK" and we.call_in):
                    off_terms.append(1)
            elif cls.status == "WEEKLY_OFF" or (cls.status == "WORK" and cls.call_in):
                off_terms.append(1)

        if wk_req.weekly_offs_needed > 0:
            rshort = model.NewIntVar(
                0, wk_req.weekly_offs_needed, f"rshort_{emp_id}_{wk_start.isoformat()}"
            )
            rest_short_vars[(emp_id, wk_start)] = rshort
            model.Add(sum(off_terms) + rshort >= wk_req.weekly_offs_needed)
            stage1_terms.append(rest_short_cost * rshort)

        # Penalize extra voluntary off days beyond needed (cost 50)
        extra_off = model.NewIntVar(
            0, len(wk_req.dates_in_month), f"xoff_{emp_id}_{wk_start.isoformat()}"
        )
        model.Add(extra_off >= sum(off_terms) - wk_req.weekly_offs_needed)
        objective_terms.append(50 * extra_off)

    # C5: Max consecutive WORK days
    month_start = snapshot.dates[0]
    for emp in snapshot.employees.values():
        if not emp.active:
            continue
        k_limit = (
            emp.max_consecutive_days if emp.max_consecutive_days is not None else max_consec_global
        )
        carry_set = set(snapshot.carry_in_work_dates.get(emp.id, ()))
        # Only add windows that end on a date in the month
        for idx, end_d in enumerate(snapshot.dates):
            win_len = k_limit + 1
            win_terms: list[Any] = []
            has_free_var = False
            for offset in range(win_len):
                wd = end_d - dt.timedelta(days=offset)
                if wd < month_start:
                    if wd in carry_set:
                        win_terms.append(1)
                else:
                    if (emp.id, wd) in work_vars:
                        has_free_var = True
                        win_terms.append(work_vars[(emp.id, wd)])
                    elif fixed_work.get((emp.id, wd), 0) == 1:
                        win_terms.append(1)
            if has_free_var or sum(t for t in win_terms if isinstance(t, int)) > k_limit:
                sover = model.NewIntVar(0, win_len, f"streak_{emp.id}_{end_d.isoformat()}")
                model.Add(sum(win_terms) <= k_limit + sover)
                stage1_terms.append(streak_over_cost * sover)

    # Fairness: weekend work spread within each (pod_id, role)
    weekend_dates = [d for d in snapshot.dates if d.weekday() in (5, 6)]
    if weekend_dates:
        groups: dict[tuple[int, str], list[int]] = {}
        for emp in snapshot.employees.values():
            if not emp.active or emp.role == "FLOATER":
                continue
            full_month = (
                (emp.joined_on is None or emp.joined_on <= snapshot.dates[0])
                and (emp.left_on is None or emp.left_on >= snapshot.dates[-1])
            )
            if full_month:
                groups.setdefault((emp.pod_id, emp.role), []).append(emp.id)

        for (pod_id, role), emp_ids in groups.items():
            if len(emp_ids) < 2:
                continue
            max_w = model.NewIntVar(0, len(weekend_dates), f"wkmax_{pod_id}_{role}")
            min_w = model.NewIntVar(0, len(weekend_dates), f"wkmin_{pod_id}_{role}")
            for eid in emp_ids:
                wk_expr = sum(work_expr(eid, wd) for wd in weekend_dates)
                model.Add(wk_expr <= max_w)
                model.Add(wk_expr >= min_w)
            objective_terms.append(5 * (max_w - min_w))

    # Stage 1: minimize uncovered client-days + rest violations only
    model.Minimize(sum(stage1_terms) if stage1_terms else 0)

    solver = cp_model.CpSolver()
    solver.parameters.random_seed = seed
    solver.parameters.num_search_workers = workers
    if workers == 1:
        solver.parameters.interleave_search = True
    solver.parameters.max_time_in_seconds = max(time_limit, 60.0) if not minimize_changes else time_limit
    solver.parameters.relative_gap_limit = 0.0

    status_code = solver.Solve(model)
    if status_code not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        raise SolverFailedError(
            f"CP-SAT solver did not return a feasible roster (status={solver.StatusName(status_code)})"
        )

    stage1_status = solver.StatusName(status_code)
    stage1_obj = solver.ObjectiveValue()
    stage1_bound = solver.BestObjectiveBound()
    stage1_missing_total = sum(solver.Value(v) for v in missing_vars.values())

    # Stage 2: freeze Stage 1 uncovered count and coverage/rest result, optimize preferences/fairness
    if objective_terms and stage1_terms:
        if missing_vars:
            model.Add(sum(missing_vars.values()) <= stage1_missing_total)
        model.Add(sum(stage1_terms) <= int(round(stage1_obj)))
        for var in work_vars.values():
            model.AddHint(var, solver.Value(var))
        for var in floater_client_vars.values():
            model.AddHint(var, solver.Value(var))
        model.Minimize(sum(objective_terms))
        solver.parameters.max_time_in_seconds = 10.0
        s2_code = solver.Solve(model)
        if s2_code in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            status_code = s2_code

    elapsed_ms = int((time.monotonic() - t0) * 1000)

    # Decode entries and coverage
    out_entries: dict[tuple[int, dt.date], EntryData] = {}
    for emp in snapshot.employees.values():
        if not emp.active:
            continue
        for d in snapshot.dates:
            cls = classifications[(emp.id, d)]
            if cls.status is None:
                continue
            if (emp.id, d) in frozen_cells and (emp.id, d) in warm_start_entries:
                out_entries[(emp.id, d)] = warm_start_entries[(emp.id, d)]
            elif (emp.id, d) in work_vars:
                is_work = solver.Value(work_vars[(emp.id, d)]) == 1
                out_entries[(emp.id, d)] = EntryData(
                    employee_id=emp.id,
                    date=d,
                    status="WORK" if is_work else "WEEKLY_OFF",
                    locked=False,
                    call_in=False,
                    source="AUTO",
                )
            else:
                locked_entry = snapshot.locked_entries.get((emp.id, d))
                out_entries[(emp.id, d)] = EntryData(
                    employee_id=emp.id,
                    date=d,
                    status=cls.status,
                    locked=cls.is_locked,
                    call_in=cls.call_in,
                    source=locked_entry.source if locked_entry else "AUTO",
                    note=locked_entry.note if locked_entry else None,
                )

    # Decode coverage and prune any redundant BACKUP assignment when supply already meets required
    asgn_type_map: dict[tuple[int, int, dt.date], str] = {}
    primary_supply_map: dict[tuple[int, dt.date], int] = {}
    for d in snapshot.dates:
        for emp_id, emp in snapshot.employees.items():
            if not emp.active:
                continue
            ent = out_entries.get((emp_id, d))
            is_working = ent is not None and ent.status == "WORK"
            for asgn in active_assignments_on(snapshot, emp_id, d):
                asgn_type_map[(emp_id, asgn.process_id, d)] = asgn.type
                if asgn.type == "PRIMARY" and is_working:
                    primary_supply_map[(asgn.process_id, d)] = primary_supply_map.get((asgn.process_id, d), 0) + 1

    raw_cov = [
        (emp_id, proc_id, d)
        for (emp_id, proc_id, d), cvar in sorted(
            covers_vars.items(), key=lambda x: (x[0][2], x[0][0], x[0][1])
        )
        if solver.Value(cvar) == 1
    ]
    # Count SHARED first, then only keep BACKUP if process still needs staff
    proc_day_supply = dict(primary_supply_map)
    kept_cov: list[CoverageCellData] = []
    for emp_id, proc_id, d in raw_cov:
        if asgn_type_map.get((emp_id, proc_id, d)) == "SHARED":
            kept_cov.append(CoverageCellData(date=d, employee_id=emp_id, process_id=proc_id))
            proc_day_supply[(proc_id, d)] = proc_day_supply.get((proc_id, d), 0) + 1
    for emp_id, proc_id, d in raw_cov:
        if asgn_type_map.get((emp_id, proc_id, d)) == "BACKUP":
            req = required(snapshot, snapshot.processes[proc_id], d)
            cur = proc_day_supply.get((proc_id, d), 0)
            if cur < req or (emp_id, d) in frozen_cells:
                kept_cov.append(CoverageCellData(date=d, employee_id=emp_id, process_id=proc_id))
                proc_day_supply[(proc_id, d)] = cur + 1

    # Decode client-level floater coverage
    kept_cov_set = {(c.employee_id, c.process_id, c.date) for c in kept_cov}
    for (emp_id, bid, d), fcvar in sorted(floater_client_vars.items(), key=lambda x: (x[0][2], x[0][0], x[0][1])):
        if solver.Value(fcvar) != 1:
            continue
        b_procs = open_procs_by_brand_date.get((bid, d), [])
        # Only keep if at least one process of this client still needs staff
        if not any(proc_day_supply.get((p.id, d), 0) < required(snapshot, p, d) for p in b_procs):
            continue
        covered_codes: list[str] = []
        for p in b_procs:
            if (emp_id, p.id, d) not in kept_cov_set:
                kept_cov.append(CoverageCellData(date=d, employee_id=emp_id, process_id=p.id))
                kept_cov_set.add((emp_id, p.id, d))
                proc_day_supply[(p.id, d)] = proc_day_supply.get((p.id, d), 0) + 1
            covered_codes.append(p.process_type_code)
        brand = snapshot.brands.get(bid)
        brand_name = brand.name if brand else f"Client {bid}"
        ent = out_entries.get((emp_id, d))
        if ent is not None and not ent.locked:
            note_str = f"Covering {brand_name} ({', '.join(covered_codes)})"
            out_entries[(emp_id, d)] = EntryData(
                employee_id=ent.employee_id,
                date=ent.date,
                status=ent.status,
                locked=ent.locked,
                call_in=ent.call_in,
                source=ent.source,
                note=note_str,
            )

    out_coverage = kept_cov

    stats = {
        "status": stage1_status,
        "stage1_status": stage1_status,
        "stage1_objective": stage1_obj,
        "stage1_best_bound": stage1_bound,
        "stage1_missing_total": stage1_missing_total,
        "objective_value": solver.ObjectiveValue(),
        "solve_time_ms": elapsed_ms,
        "seed": seed,
        "workers": workers,
        "rest_vs_coverage": rest_vs_coverage,
        "free_cells": len(work_vars),
        "missing_total": sum(solver.Value(v) for v in missing_vars.values()),
        "rest_short_total": sum(solver.Value(v) for v in rest_short_vars.values()),
        "backup_assignments_used": len(out_coverage),
    }

    return SolverResult(
        entries=out_entries,
        coverage=tuple(out_coverage),
        stats=stats,
    )
