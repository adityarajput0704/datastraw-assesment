"""CLI roster quality & proof report: python -m app.report --month 2027-01."""

import argparse
from collections import Counter

from app.db import SessionLocal
from app.engines.calendar_engine import (
    active_assignments_on,
    blocking_leave_on,
    is_employed,
    is_operating,
    required,
)
from app.engines.solver import solve_roster
from app.engines.validator import compute_supply, validate
from app.repositories.snapshot_repo import build_snapshot
from app.seed import seed_database


def _classify_uncovered_day(snap, proc, d, res) -> str:
    """Classify an uncovered (proc, d) into one of the 6 Step-1 causes."""
    all_asgns = [a for a in snap.assignments if a.process_id == proc.id]
    if not all_asgns:
        return "STRUCTURAL_UNASSIGNED"

    # Check if any assigned person is employed on date d
    active_emp_asgns = [
        a for a in all_asgns
        if (emp := snap.employees.get(a.employee_id)) is not None and emp.active and is_employed(emp, d)
    ]
    if not active_emp_asgns:
        return "STRUCTURAL_LEAVER"

    # Check if all employed assigned people are on blocking leave
    non_leave = [
        a for a in active_emp_asgns
        if blocking_leave_on(snap, a.employee_id, d) is None
    ]
    if not non_leave:
        return "APPROVED_LEAVE"

    # Check floaters on date d
    floaters = [e for e in snap.employees.values() if e.active and e.role == "FLOATER" and is_employed(e, d)]
    skilled_floaters = [f for f in floaters if (not f.skills) or (proc.process_type_code in f.skills)]
    if not skilled_floaters:
        return "SKILL_GAP"

    free_skilled = [
        f for f in skilled_floaters
        if (ent := res.entries.get((f.id, d))) is not None
        and ent.status == "WORK"
        and not any(c.employee_id == f.id and c.date == d for c in res.coverage)
    ]
    if not free_skilled:
        return "NO_FLOATER_FREE"

    if res.stats.get("status") != "OPTIMAL":
        return "SOLVER_LIMIT"
    return "NO_FLOATER_FREE"


def run_report(month: str, seed: int = 42) -> dict:
    db = SessionLocal()
    try:
        seed_database(db)
        snap = build_snapshot(db, month, override_settings={"solver_random_seed": seed})
        res = solve_roster(snap)
        issues = validate(snap, res.entries, list(res.coverage))

        req_days = 0
        cov_days = 0
        causes: Counter[str] = Counter()
        for d in snap.dates:
            for proc in snap.processes.values():
                if not is_operating(snap, proc, d):
                    continue
                req = required(snap, proc, d)
                if req <= 0:
                    continue
                req_days += 1
                if compute_supply(snap, proc.id, d, res.entries, list(res.coverage)) >= req:
                    cov_days += 1
                else:
                    causes[_classify_uncovered_day(snap, proc, d, res)] += 1

        uncovered = req_days - cov_days
        structural = causes["STRUCTURAL_UNASSIGNED"] + causes["STRUCTURAL_LEAVER"]
        schedulable_req = max(0, req_days - structural)
        overall_pct = round((cov_days / req_days) * 100.0, 1) if req_days else 100.0
        schedulable_pct = round((cov_days / schedulable_req) * 100.0, 1) if schedulable_req else 100.0

        max_streak = 0
        for emp_id in snap.employees:
            cur = 0
            for d in snap.dates:
                ent = res.entries.get((emp_id, d))
                if ent and ent.status == "WORK":
                    cur += 1
                    max_streak = max(max_streak, cur)
                else:
                    cur = 0

        fl_cov = sum(1 for c in res.coverage if snap.employees[c.employee_id].role == "FLOATER")
        pref_not_met = sum(1 for i in issues if i.code == "PREFERENCE_NOT_MET")
        weekly_off_missing = sum(1 for i in issues if i.code == "WEEKLY_OFF_MISSING")

        return {
            "month": month,
            "seed": seed,
            "solver_status": res.stats.get("status"),
            "objective_value": res.stats.get("objective_value"),
            "required_client_days": req_days,
            "covered_client_days": cov_days,
            "uncovered_client_days": uncovered,
            "overall_coverage_pct": overall_pct,
            "schedulable_required_days": schedulable_req,
            "schedulable_coverage_pct": schedulable_pct,
            "causes": dict(causes),
            "weekly_offs_cancelled": weekly_off_missing,
            "longest_working_streak": max_streak,
            "preferences_not_met": pref_not_met,
            "floater_cover_cells": fl_cov,
        }
    finally:
        db.close()


def main():
    parser = argparse.ArgumentParser(description="Smart Roster quality report")
    parser.add_argument("--month", default="2027-01")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    r = run_report(args.month, args.seed)
    print(f"=== {r['month']} (seed={r['seed']}) ===")
    print(f"Solver status: {r['solver_status']} | Objective: {r['objective_value']}")
    print(f"Overall coverage: {r['covered_client_days']}/{r['required_client_days']} ({r['overall_coverage_pct']}%)")
    print(f"Schedulable coverage: {r['covered_client_days']}/{r['schedulable_required_days']} ({r['schedulable_coverage_pct']}%)")
    print("Uncovered causes:")
    for k in ("STRUCTURAL_UNASSIGNED", "STRUCTURAL_LEAVER", "APPROVED_LEAVE", "NO_FLOATER_FREE", "SKILL_GAP", "SOLVER_LIMIT"):
        print(f"  {k}: {r['causes'].get(k, 0)}")
    print(f"Weekly offs cancelled: {r['weekly_offs_cancelled']} | Longest streak: {r['longest_working_streak']}")
    print(f"Floater cover cells: {r['floater_cover_cells']} | Preferences not met: {r['preferences_not_met']}")


if __name__ == "__main__":
    main()
