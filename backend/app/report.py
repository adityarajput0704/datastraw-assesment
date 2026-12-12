"""CLI roster quality & proof report: python -m app.report --month 2027-01."""

import argparse
import datetime as dt

from app.db import SessionLocal
from app.engines.calendar_engine import is_operating, required
from app.engines.solver import solve_roster
from app.engines.validator import compute_supply, validate
from app.repositories.snapshot_repo import build_snapshot
from app.seed import seed_database


def run_report(month: str, seed: int = 42) -> dict:
    db = SessionLocal()
    try:
        seed_database(db)
        snap = build_snapshot(db, month, override_settings={"solver_random_seed": seed})
        res = solve_roster(snap)
        issues = validate(snap, res.entries, list(res.coverage))

        req_days = 0
        cov_days = 0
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

        uncovered = req_days - cov_days
        cov_pct = round((cov_days / req_days) * 100.0, 1) if req_days else 100.0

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
        blockers = sum(1 for i in issues if i.severity == "BLOCKER")

        return {
            "month": month,
            "seed": seed,
            "required_client_days": req_days,
            "covered_client_days": cov_days,
            "uncovered_client_days": uncovered,
            "coverage_pct": cov_pct,
            "weekly_offs_cancelled": weekly_off_missing,
            "longest_working_streak": max_streak,
            "preferences_not_met": pref_not_met,
            "floater_cover_cells": fl_cov,
            "blocker_issues": blockers,
        }
    finally:
        db.close()


def main():
    parser = argparse.ArgumentParser(description="Smart Roster quality report")
    parser.add_argument("--month", default="2027-01")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    r = run_report(args.month, args.seed)
    for k, v in r.items():
        print(f"{k}: {v}")


if __name__ == "__main__":
    main()
