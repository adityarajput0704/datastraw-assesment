import calendar
import datetime as dt

from app.engines.preflight import run_preflight
from app.engines.snapshot import (
    AssignmentData,
    BrandData,
    CalendarProfileData,
    CoverageRuleData,
    EmployeeData,
    LeaveData,
    PodData,
    ProcessData,
    Snapshot,
)
from app.engines.solver import solve_roster
from app.engines.validator import compute_supply, validate


def _month_dates(month: str) -> tuple[dt.date, ...]:
    y, m = map(int, month.split("-"))
    n = calendar.monthrange(y, m)[1]
    return tuple(dt.date(y, m, d) for d in range(1, n + 1))


def _make_snap(
    *,
    month="2026-03",
    employees,
    processes,
    assignments,
    coverage_rules=(),
    leaves=(),
    settings=None,
) -> Snapshot:
    return Snapshot(
        month=month,
        dates=_month_dates(month),
        pods={1: PodData(1, "Alpha", None)},
        employees=employees,
        brands={1: BrandData(1, "Glowbar", "GLOW", 1, True), 2: BrandData(2, "Mintly", "MINT", 1, True)},
        processes=processes,
        calendar_profiles={
            1: CalendarProfileData(1, "ALWAYS_365", (0, 1, 2, 3, 4, 5, 6), False),
        },
        overrides={},
        coverage_rules=tuple(coverage_rules),
        public_holidays={},
        assignments=tuple(assignments),
        leaves=tuple(leaves),
        settings={
            "weekly_off_count": 1,
            "max_consecutive_days": 6,
            "rest_vs_coverage": "PROTECT_REST",
            "max_backup_concurrency": 1,
            "solver_time_limit_seconds": 10,
            "solver_random_seed": 42,
            "solver_workers": 1,
            **(settings or {}),
        },
    )


def test_sole_365_employee_gets_coverage_gap_under_protect_rest():
    snap = _make_snap(
        employees={
            1: EmployeeData(1, "E1", "Aarav", 1, "AGENT", ("CS",), None, None, (6,), 1, True, dt.date(2025, 1, 1), None),
        },
        processes={1: ProcessData(1, 1, "CS", "Glowbar CS", 1, 1, "HIGH", True)},
        assignments=[AssignmentData(1, 1, 1, "PRIMARY", 100, None, None, dt.date(2025, 1, 1), None)],
    )
    preflight = run_preflight(snap)
    assert preflight.spof_count == 1

    res = solve_roster(snap)
    issues = validate(snap, res.entries, list(res.coverage))
    codes = {i.code for i in issues}
    assert "COVERAGE_GAP" in codes
    assert "WEEKLY_OFF_MISSING" not in codes
    assert "MAX_CONSECUTIVE_EXCEEDED" not in codes


def test_coverage_first_cancels_weekly_off_and_flags_rest():
    snap = _make_snap(
        employees={
            1: EmployeeData(1, "E1", "Aarav", 1, "AGENT", ("CS",), None, None, (6,), 1, True, dt.date(2025, 1, 1), None),
        },
        processes={1: ProcessData(1, 1, "CS", "Glowbar CS", 1, 1, "HIGH", True)},
        assignments=[AssignmentData(1, 1, 1, "PRIMARY", 100, None, None, dt.date(2025, 1, 1), None)],
        settings={"rest_vs_coverage": "COVERAGE_FIRST"},
    )
    res = solve_roster(snap)
    issues = validate(snap, res.entries, list(res.coverage))
    codes = {i.code for i in issues}
    assert "COVERAGE_GAP" not in codes
    assert "WEEKLY_OFF_MISSING" in codes


def test_shared_process_never_both_off_on_min_2_day():
    snap = _make_snap(
        employees={
            1: EmployeeData(1, "E1", "Rohan", 1, "AGENT", ("CS",), None, None, (0,), 1, True, dt.date(2025, 1, 1), None),
            2: EmployeeData(2, "E2", "Sana", 1, "AGENT", ("CS",), None, None, (0,), 1, True, dt.date(2025, 1, 1), None),
        },
        processes={1: ProcessData(1, 1, "CS", "Apex CS", 1, 1, "HIGH", True)},
        assignments=[
            AssignmentData(1, 1, 1, "PRIMARY", 100, None, None, dt.date(2025, 1, 1), None),
            AssignmentData(2, 2, 1, "PRIMARY", 100, None, None, dt.date(2025, 1, 1), None),
        ],
        coverage_rules=[CoverageRuleData(1, 0, None, 2, "Monday min 2")],  # Monday requires 2
    )
    res = solve_roster(snap)
    issues = validate(snap, res.entries, list(res.coverage))
    assert not any(i.severity == "BLOCKER" for i in issues)

    # Even though BOTH prefer Monday (0) off, neither gets Monday off because coverage wins!
    for d in snap.dates:
        if d.weekday() == 0:
            assert res.entries[(1, d)].status == "WORK"
            assert res.entries[(2, d)].status == "WORK"
            assert compute_supply(snap, 1, d, res.entries, list(res.coverage)) == 2


def test_backup_used_only_when_needed_and_high_priority_wins():
    leave_day = dt.date(2026, 3, 10)
    snap = _make_snap(
        employees={
            1: EmployeeData(1, "E1", "OwnerHigh", 1, "AGENT", ("CS",), None, None, (6,), 1, True, dt.date(2025, 1, 1), None),
            2: EmployeeData(2, "E2", "OwnerNorm", 1, "AGENT", ("CS",), None, None, (6,), 1, True, dt.date(2025, 1, 1), None),
            3: EmployeeData(3, "E3", "Floater", 1, "FLOATER", ("CS",), None, None, (3,), 1, True, dt.date(2025, 1, 1), None),
        },
        processes={
            1: ProcessData(1, 1, "CS", "HighCS", 1, 1, "HIGH", True),
            2: ProcessData(2, 2, "CS", "NormCS", 1, 1, "NORMAL", True),
        },
        assignments=[
            AssignmentData(1, 1, 1, "PRIMARY", 100, None, None, dt.date(2025, 1, 1), None),
            AssignmentData(2, 2, 2, "PRIMARY", 100, None, None, dt.date(2025, 1, 1), None),
            AssignmentData(3, 3, 1, "BACKUP", 100, None, None, dt.date(2025, 1, 1), None),
            AssignmentData(4, 3, 2, "BACKUP", 100, None, None, dt.date(2025, 1, 1), None),
        ],
        leaves=[
            LeaveData(1, 1, leave_day, leave_day, "PLANNED_LEAVE", "APPROVED"),
            LeaveData(2, 2, leave_day, leave_day, "PLANNED_LEAVE", "APPROVED"),
        ],
    )
    res = solve_roster(snap)
    cov_on_leave_day = [c for c in res.coverage if c.date == leave_day]
    # Single backup covers HIGH priority process (1), not NORMAL process (2)
    assert len(cov_on_leave_day) == 1
    assert cov_on_leave_day[0].employee_id == 3
    assert cov_on_leave_day[0].process_id == 1

    # Whenever both owners work, floater is NOT used unnecessarily;
    # whenever floater covers a process, that owner is off/on leave.
    both_working_days = [
        d for d in snap.dates
        if res.entries[(1, d)].status == "WORK" and res.entries[(2, d)].status == "WORK"
    ]
    assert len(both_working_days) >= 15
    for d in both_working_days:
        assert not any(c.date == d for c in res.coverage)
    for c in res.coverage:
        owner_id = 1 if c.process_id == 1 else 2
        assert res.entries[(owner_id, c.date)].status != "WORK"


def test_preferences_honoured_when_free_and_deterministic_seed():
    snap = _make_snap(
        employees={
            1: EmployeeData(1, "E1", "Aarav", 1, "AGENT", ("CS",), None, None, (2,), 1, True, dt.date(2025, 1, 1), None),
            2: EmployeeData(2, "E2", "Isha", 1, "FLOATER", ("CS",), None, None, (6,), 1, True, dt.date(2025, 1, 1), None),
        },
        processes={1: ProcessData(1, 1, "CS", "Glowbar CS", 1, 1, "HIGH", True)},
        assignments=[
            AssignmentData(1, 1, 1, "PRIMARY", 100, None, None, dt.date(2025, 1, 1), None),
            AssignmentData(2, 2, 1, "BACKUP", 100, None, None, dt.date(2025, 1, 1), None),
        ],
    )
    res1 = solve_roster(snap)
    res2 = solve_roster(snap)
    assert res1.entries == res2.entries
    assert res1.coverage == res2.coverage

    # Aarav's weekly offs land on his preferred Wednesday (2)
    aarav_offs = [d for (eid, d), e in res1.entries.items() if eid == 1 and e.status == "WEEKLY_OFF"]
    assert len(aarav_offs) >= 4
    assert all(d.weekday() == 2 for d in aarav_offs)
