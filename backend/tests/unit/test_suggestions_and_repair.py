import datetime as dt

from app.engines.repair import propose_repair
from app.engines.snapshot import (
    AssignmentData,
    BrandData,
    CalendarProfileData,
    EmployeeData,
    EntryData,
    LeaveData,
    PodData,
    ProcessData,
    Snapshot,
)
from app.engines.solver import solve_roster
from app.engines.suggestions import generate_suggestions


def _make_snap():
    dates = tuple(dt.date(2026, 3, d) for d in range(2, 16))  # 2 weeks
    return Snapshot(
        month="2026-03",
        dates=dates,
        pods={1: PodData(1, "Alpha", 1)},
        employees={
            1: EmployeeData(1, "E1", "Aarav", 1, "AGENT", ("CS",), None, None, (6,), 1, True, dt.date(2025, 1, 1), None),
            2: EmployeeData(2, "E2", "Isha", 1, "FLOATER", ("CS",), None, None, (2,), 1, True, dt.date(2025, 1, 1), None),
            3: EmployeeData(3, "E3", "Rohan", 1, "AGENT", ("CS",), None, None, (6,), 1, True, dt.date(2025, 1, 1), None),
            4: EmployeeData(4, "E4", "Unrelated", 1, "AGENT", ("RET",), None, None, (6,), 1, True, dt.date(2025, 1, 1), None),
        },
        brands={
            1: BrandData(1, "Glowbar", "GLOW", 1, True),
            2: BrandData(2, "Urbanloop", "URBN", 1, True),
        },
        processes={
            1: ProcessData(1, 1, "CS", "Glowbar CS", 1, 1, "HIGH", True),
            2: ProcessData(2, 2, "RET", "Urbanloop RET", 1, 1, "NORMAL", True),
        },
        calendar_profiles={
            1: CalendarProfileData(1, "ALWAYS_365", (0, 1, 2, 3, 4, 5, 6), False),
        },
        overrides={},
        coverage_rules=(),
        public_holidays={},
        assignments=(
            AssignmentData(1, 1, 1, "PRIMARY", 100, None, None, dt.date(2025, 1, 1), None),
            AssignmentData(2, 2, 1, "BACKUP", 100, None, None, dt.date(2025, 1, 1), None),
            AssignmentData(3, 4, 2, "PRIMARY", 100, None, None, dt.date(2025, 1, 1), None),
        ),
        leaves=(
            LeaveData(1, 1, dt.date(2026, 3, 5), dt.date(2026, 3, 5), "PLANNED_LEAVE", "APPROVED"),
        ),
        settings={
            "weekly_off_count": 1,
            "max_consecutive_days": 6,
            "rest_vs_coverage": "PROTECT_REST",
            "callin_comp_off_days": 14,
            "max_backup_concurrency": 1,
            "solver_random_seed": 42,
            "solver_workers": 1,
            "solver_time_limit_seconds": 10,
        },
    )


def test_suggestions_eligibility_and_ranking():
    snap = _make_snap()
    entries = {}
    for eid in (1, 2, 3, 4):
        for d in snap.dates:
            entries[(eid, d)] = EntryData(eid, d, "WORK")
    # Make Mar 5 a LEAVE for Aarav (uncovered on Glowbar CS!), Mar 8 off for all
    target = dt.date(2026, 3, 5)
    entries[(1, target)] = EntryData(1, target, "LEAVE")
    for eid in (1, 2, 3, 4):
        entries[(eid, dt.date(2026, 3, 8))] = EntryData(eid, dt.date(2026, 3, 8), "WEEKLY_OFF")

    issue = {"id": 1, "code": "UNAVOIDABLE_GAP", "process_id": 1, "employee_id": 1, "date": target.isoformat()}
    sugs = generate_suggestions(issue, snap, entries, [])
    types = [s.type for s in sugs]
    assert "USE_BACKUP" in types
    assert "BORROW_FROM_POD" in types  # Rohan has CS skill
    assert "MOVE_LEAVE" in types
    assert types[-1] == "ACCEPT_RISK"
    # Zero-new-blocker USE_BACKUP ranks before ACCEPT_RISK
    backup_sug = next(s for s in sugs if s.type == "USE_BACKUP")
    assert backup_sug.new_blockers == 0
    assert backup_sug.issues_closed >= 1
    # Unrelated employee (4, RET only) is NOT offered for CS
    assert not any(s.id == "borrow_pod_4" for s in sugs)


def test_repair_freezes_outside_region_and_locked_cells():
    snap = _make_snap()
    res = solve_roster(snap)
    entries = dict(res.entries)

    # Lock a cell inside region (emp 2 on 2026-03-04) and flip Aarav to LEAVE on 2026-03-03
    locked_d = dt.date(2026, 3, 4)
    entries[(2, locked_d)] = EntryData(2, locked_d, "WEEKLY_OFF", locked=True, source="MANUAL")

    # Add a late leave on 2026-03-03 for Aarav and repair only week 1 (Mar 2-8) for emp 1
    snap_after = Snapshot(
        month=snap.month,
        dates=snap.dates,
        pods=snap.pods,
        employees=snap.employees,
        brands=snap.brands,
        processes=snap.processes,
        calendar_profiles=snap.calendar_profiles,
        overrides=snap.overrides,
        coverage_rules=snap.coverage_rules,
        public_holidays=snap.public_holidays,
        assignments=snap.assignments,
        leaves=snap.leaves + (LeaveData(2, 1, dt.date(2026, 3, 3), dt.date(2026, 3, 3), "PLANNED_LEAVE", "APPROVED"),),
        locked_entries={(2, locked_d): entries[(2, locked_d)]},
        settings=snap.settings,
    )

    proposal = propose_repair(
        snap_after,
        entries,
        list(res.coverage),
        affected_employee_ids={1},
        affected_dates={dt.date(2026, 3, 3)},
    )
    # Locked cell inside region stays WEEKLY_OFF
    assert proposal.proposed_entries[(2, locked_d)].status == "WEEKLY_OFF"
    # Employee 4 (outside process 1 region) and week 2 dates (Mar 9-15) are untouched
    for c in proposal.changed_cells:
        assert c.employee_id in proposal.region_employee_ids
        assert c.date in proposal.region_dates
    assert 4 not in proposal.region_employee_ids
