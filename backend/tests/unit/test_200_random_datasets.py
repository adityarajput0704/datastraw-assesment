"""Step 5: 200 random datasets + 20 single-person 365-day clients + 4 floaters invariant test."""

import datetime as dt
import random

from app.engines.coverage import uncovered
from app.engines.snapshot import (
    AssignmentData,
    BrandData,
    CalendarProfileData,
    EmployeeData,
    PodData,
    ProcessData,
    Snapshot,
)
from app.engines.solver import solve_roster


def _build_random_snapshot(seed: int, n_clients: int, n_floaters: int) -> Snapshot:
    rng = random.Random(seed)
    month = "2027-01"
    dates = tuple(dt.date(2027, 1, d) for d in range(1, 32))
    pods = {1: PodData(1, "Alpha", None)}
    cal_365 = CalendarProfileData(1, "365", (0, 1, 2, 3, 4, 5, 6), False)
    employees: dict[int, EmployeeData] = {}
    brands: dict[int, BrandData] = {}
    processes: dict[int, ProcessData] = {}
    assignments: list[AssignmentData] = []

    for c in range(1, n_clients + 1):
        brands[c] = BrandData(c, f"B{c}", f"Brand{c}", 1, True)
        processes[c] = ProcessData(c, c, "CS", f"Brand{c} CS", 1, 1, "NORMAL", True)
        pref = (rng.randint(0, 6),)
        employees[c] = EmployeeData(
            c, f"E{c}", f"Emp{c}", 1, "AGENT", ("CS",), None, None, pref, 1, True, dt.date(2025, 1, 1), None
        )
        assignments.append(
            AssignmentData(c, c, c, "PRIMARY", 100, None, None, dt.date(2025, 1, 1), None)
        )

    for f in range(1, n_floaters + 1):
        eid = n_clients + f
        employees[eid] = EmployeeData(
            eid, f"F{f}", f"Floater{f}", 1, "FLOATER", ("CS",), None, None, (rng.randint(0, 6),), 1, True, dt.date(2025, 1, 1), None
        )

    return Snapshot(
        month=month,
        dates=dates,
        pods=pods,
        employees=employees,
        brands=brands,
        processes=processes,
        calendar_profiles={1: cal_365},
        overrides={},
        coverage_rules=(),
        public_holidays=frozenset(),
        assignments=tuple(assignments),
        leaves=(),
        comp_off_balances={},
        carry_in_work_dates={},
        has_prev_published_plan=False,
        locked_entries={},
        settings={"solver_random_seed": seed, "solver_time_limit_seconds": 10},
        input_hash=f"rand-{seed}",
        plan_input_hash=None,
        plan_id=None,
    )


def test_20_single_person_clients_4_floaters_complete():
    snap = _build_random_snapshot(seed=42, n_clients=20, n_floaters=4)
    res = solve_roster(snap)
    val_uncov = sum(
        uncovered(snap, p.id, d, res.entries, list(res.coverage))
        for d in snap.dates
        for p in snap.processes.values()
    )
    assert res.stats["missing_total"] == val_uncov
    assert res.stats["rest_short_total"] == 0


def test_200_random_datasets_solver_matches_validator():
    for seed in range(1, 201):
        rng = random.Random(seed)
        n_clients = rng.randint(4, 12)
        n_floaters = rng.randint(1, 3)
        snap = _build_random_snapshot(seed=seed, n_clients=n_clients, n_floaters=n_floaters)
        res = solve_roster(snap)
        val_uncov = sum(
            uncovered(snap, p.id, d, res.entries, list(res.coverage))
            for d in snap.dates
            for p in snap.processes.values()
        )
        assert res.stats["missing_total"] == val_uncov
        assert res.stats["rest_short_total"] == 0
