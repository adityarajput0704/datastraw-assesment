import datetime as dt
import random

from app.engines.calendar_engine import required
from app.engines.snapshot import (
    AssignmentData,
    BrandData,
    CalendarProfileData,
    EmployeeData,
    LeaveData,
    PodData,
    ProcessData,
    Snapshot,
)
from app.engines.solver import solve_roster
from app.engines.validator import validate


def _brute_force_supply(snap: Snapshot, proc_id: int, target_date: dt.date, entries, coverage) -> int:
    """Independent brute-force counter for Section 15.2 property checks."""
    cov_emps = {c.employee_id for c in coverage if c.process_id == proc_id and c.date == target_date}
    working = set()
    for a in snap.assignments:
        if a.process_id != proc_id:
            continue
        if not (a.start_date <= target_date and (a.end_date is None or a.end_date >= target_date)):
            continue
        ent = entries.get((a.employee_id, target_date))
        if ent is None or ent.status != "WORK":
            continue
        if a.type == "PRIMARY":
            working.add(a.employee_id)
        elif a.type in ("SHARED", "BACKUP") and a.employee_id in cov_emps:
            working.add(a.employee_id)
    return len(working)


def test_random_datasets_invariants():
    dates = tuple(dt.date(2026, 3, d) for d in range(1, 15))  # 2 weeks for fast random sweep
    profiles = {
        1: CalendarProfileData(1, "ALWAYS_365", (0, 1, 2, 3, 4, 5, 6), False),
        2: CalendarProfileData(2, "MON_SAT", (0, 1, 2, 3, 4, 5), True),
    }

    for trial_seed in (11, 22, 33):
        rng = random.Random(trial_seed)
        emps = {}
        for i in range(1, 7):
            role = "FLOATER" if i == 6 else "AGENT"
            emps[i] = EmployeeData(
                i, f"E{i}", f"Emp{i}", 1, role, ("CS", "ACC"), None, None,
                (rng.randint(0, 6),), 1, True, dt.date(2025, 1, 1), None
            )

        brands = {1: BrandData(1, "B1", "B1", 1, True), 2: BrandData(2, "B2", "B2", 1, True)}
        procs = {
            1: ProcessData(1, 1, "CS", "B1 CS", 1, 1, "HIGH", True),
            2: ProcessData(2, 2, "ACC", "B2 ACC", rng.choice([1, 2]), 1, "NORMAL", True),
        }
        asgns = [
            AssignmentData(1, 1, 1, "PRIMARY", 100, None, None, dt.date(2025, 1, 1), None),
            AssignmentData(2, 2, 2, "PRIMARY", 100, None, None, dt.date(2025, 1, 1), None),
            AssignmentData(3, 6, 1, "BACKUP", 100, None, None, dt.date(2025, 1, 1), None),
            AssignmentData(4, 6, 2, "BACKUP", 100, None, None, dt.date(2025, 1, 1), None),
        ]
        leave_day = dates[rng.randint(0, len(dates) - 1)]
        leaves = (LeaveData(1, 1, leave_day, leave_day, "PLANNED_LEAVE", "APPROVED"),)

        snap = Snapshot(
            month="2026-03",
            dates=dates,
            pods={1: PodData(1, "Alpha", None)},
            employees=emps,
            brands=brands,
            processes=procs,
            calendar_profiles=profiles,
            overrides={},
            coverage_rules=(),
            public_holidays={dt.date(2026, 3, 4): "Holi"},
            assignments=tuple(asgns),
            leaves=leaves,
            settings={
                "weekly_off_count": 1,
                "max_consecutive_days": 6,
                "rest_vs_coverage": "PROTECT_REST",
                "solver_random_seed": 42,
                "solver_workers": 1,
                "solver_time_limit_seconds": 10,
            },
        )

        res1 = solve_roster(snap)
        res2 = solve_roster(snap)
        # Invariant 1: Determinism
        assert res1.entries == res2.entries
        assert res1.coverage == res2.coverage

        # Invariant 2: No WORK on approved leave day
        assert res1.entries[(1, leave_day)].status != "WORK"

        issues = validate(snap, res1.entries, list(res1.coverage))
        gap_pairs = {
            (i.process_id, i.date)
            for i in issues
            if i.code in ("COVERAGE_GAP", "UNAVOIDABLE_GAP", "PROCESS_UNSTAFFED", "PROCESS_UNDERSTAFFED")
        }

        # Invariant 3 & 4: Brute-force counter matches validator gaps
        for p in procs.values():
            for d in dates:
                req = required(snap, p, d)
                sup = _brute_force_supply(snap, p.id, d, res1.entries, res1.coverage)
                if (p.id, d) in gap_pairs:
                    assert sup < req
                else:
                    assert sup >= req
