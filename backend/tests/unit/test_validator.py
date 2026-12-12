import datetime as dt

from app.engines.snapshot import (
    AssignmentData,
    BrandData,
    CalendarProfileData,
    CoverageCellData,
    EmployeeData,
    EntryData,
    LeaveData,
    PodData,
    ProcessData,
    Snapshot,
)
from app.engines.validator import (
    ExistingIssueState,
    ValidationScope,
    reconcile_issue_states,
    validate,
)


def _base_snapshot(
    dates=None,
    employees=None,
    brands=None,
    processes=None,
    assignments=None,
    leaves=None,
    holidays=None,
    comp_off_balances=None,
    carry_in_work_dates=None,
    has_prev_published_plan=True,
    input_hash="h1",
    plan_input_hash="h1",
    settings=None,
) -> Snapshot:
    if dates is None:
        dates = tuple(dt.date(2026, 3, d) for d in range(2, 9))  # Mon Mar 2 .. Sun Mar 8
    profiles = {
        1: CalendarProfileData(1, "ALWAYS_365", (0, 1, 2, 3, 4, 5, 6), False),
        2: CalendarProfileData(2, "MON_SAT_EX_HOL", (0, 1, 2, 3, 4, 5), True),
    }
    return Snapshot(
        month="2026-03",
        dates=dates,
        pods={1: PodData(1, "Alpha", 1)},
        employees=employees or {
            1: EmployeeData(1, "E001", "Aarav", 1, "AGENT", ("CS", "ACC"), None, None, (), 1, True, dt.date(2025, 1, 1), None),
        },
        brands=brands or {1: BrandData(1, "Glowbar", "GLOW", 1, True)},
        processes=processes or {
            1: ProcessData(1, 1, "CS", "Glowbar CS", 1, 1, "HIGH", True),
        },
        calendar_profiles=profiles,
        overrides={},
        coverage_rules=(),
        public_holidays=holidays or {},
        assignments=tuple(assignments if assignments is not None else [
            AssignmentData(1, 1, 1, "PRIMARY", 100, None, None, dt.date(2025, 1, 1), None),
        ]),
        leaves=tuple(leaves or ()),
        comp_off_balances=comp_off_balances or {},
        carry_in_work_dates=carry_in_work_dates or {},
        has_prev_published_plan=has_prev_published_plan,
        settings=settings or {
            "weekly_off_count": 1,
            "max_consecutive_days": 6,
            "callin_comp_off_days": 14,
            "max_backup_concurrency": 1,
            "enforce_pending_leaves": False,
        },
        input_hash=input_hash,
        plan_input_hash=plan_input_hash,
    )


def _entries_for(emp_id: int, dates, off_dates=None, call_in_dates=None):
    off_dates = set(off_dates or ())
    call_in_dates = set(call_in_dates or ())
    return {
        (emp_id, d): EntryData(
            emp_id,
            d,
            "WEEKLY_OFF" if d in off_dates else "WORK",
            call_in=d in call_in_dates,
        )
        for d in dates
    }


def _codes(issues):
    return {i.code for i in issues}


def test_coverage_gap_positive_and_negative():
    dates = tuple(dt.date(2026, 3, d) for d in range(2, 9))
    snap = _base_snapshot(
        dates=dates,
        employees={
            1: EmployeeData(1, "E001", "Aarav", 1, "AGENT", ("CS",), None, None, (), 1, True, dt.date(2025, 1, 1), None),
            2: EmployeeData(2, "E002", "Isha", 1, "FLOATER", ("CS",), None, None, (), 1, True, dt.date(2025, 1, 1), None),
        },
        assignments=[
            AssignmentData(1, 1, 1, "PRIMARY", 100, None, None, dt.date(2025, 1, 1), None),
            AssignmentData(2, 2, 1, "BACKUP", 100, None, None, dt.date(2025, 1, 1), None),
        ],
    )
    entries = {
        **_entries_for(1, dates, off_dates={dates[0]}),
        **_entries_for(2, dates, off_dates={dates[6]}),
    }
    # Without backup coverage row -> COVERAGE_GAP on dates[0]
    assert "COVERAGE_GAP" in _codes(validate(snap, entries, []))
    # With backup coverage row -> covered!
    cov = [CoverageCellData(dates[0], 2, 1)]
    assert "COVERAGE_GAP" not in _codes(validate(snap, entries, cov))


def test_unavoidable_gap_positive_and_negative():
    dates = tuple(dt.date(2026, 3, d) for d in range(2, 9))
    snap_leave = _base_snapshot(
        dates=dates,
        leaves=[LeaveData(1, 1, dates[0], dates[0], "PLANNED_LEAVE", "APPROVED")],
    )
    entries = _entries_for(1, dates, off_dates={dates[6]})
    entries[(1, dates[0])] = EntryData(1, dates[0], "LEAVE")
    assert "UNAVOIDABLE_GAP" in _codes(validate(snap_leave, entries, []))

    snap_ok = _base_snapshot(dates=dates)
    assert "UNAVOIDABLE_GAP" not in _codes(validate(snap_ok, _entries_for(1, dates, off_dates={dates[6]}), []))


def test_process_unstaffed_and_understaffed():
    dates = tuple(dt.date(2026, 3, d) for d in range(2, 9))
    snap_unstaffed = _base_snapshot(dates=dates, assignments=[])
    assert "PROCESS_UNSTAFFED" in _codes(validate(snap_unstaffed, {}, []))

    snap_under = _base_snapshot(
        dates=dates,
        processes={1: ProcessData(1, 1, "CS", "Glowbar CS", 1, 2, "HIGH", True)},
    )
    assert "PROCESS_UNDERSTAFFED" in _codes(validate(snap_under, _entries_for(1, dates), []))
    assert "PROCESS_UNSTAFFED" not in _codes(validate(snap_under, _entries_for(1, dates), []))


def test_leaver_days_emit_unstaffed_issue_for_every_open_day():
    dates = tuple(dt.date(2026, 12, d) for d in range(16, 23))
    left_on = dt.date(2026, 12, 18)
    snap = _base_snapshot(
        dates=dates,
        employees={
            1: EmployeeData(
                1, "E021", "Aditya", 1, "AGENT", ("CS",), None, None, (), 1, True, dt.date(2025, 1, 1), left_on
            ),
        },
    )
    entries = _entries_for(1, dates, off_dates={dt.date(2026, 12, 16)})
    issues = validate(snap, entries, [])
    after_leave = [d for d in dates if d > left_on]
    unstaffed_days = {i.date for i in issues if i.code == "PROCESS_UNSTAFFED"}
    assert set(after_leave) <= unstaffed_days
    assert all(
        next(i for i in issues if i.code == "PROCESS_UNSTAFFED" and i.date == d).details.get("cause")
        == "EMPLOYEE_LEFT"
        for d in after_leave
    )


def test_work_on_leave_positive_and_negative():
    dates = tuple(dt.date(2026, 3, d) for d in range(2, 9))
    snap = _base_snapshot(
        dates=dates,
        leaves=[LeaveData(1, 1, dates[0], dates[0], "PLANNED_LEAVE", "APPROVED")],
    )
    bad = _entries_for(1, dates, off_dates={dates[6]})
    assert "WORK_ON_LEAVE" in _codes(validate(snap, bad, []))

    good = dict(bad)
    good[(1, dates[0])] = EntryData(1, dates[0], "LEAVE")
    assert "WORK_ON_LEAVE" not in _codes(validate(snap, good, []))


def test_backup_overallocated_positive_and_negative():
    dates = tuple(dt.date(2026, 3, d) for d in range(2, 9))
    snap = _base_snapshot(
        dates=dates,
        processes={
            1: ProcessData(1, 1, "CS", "CS", 1, 1, "NORMAL", True),
            2: ProcessData(2, 1, "ACC", "ACC", 1, 1, "NORMAL", True),
        },
        assignments=[
            AssignmentData(1, 1, 1, "BACKUP", 100, None, None, dt.date(2025, 1, 1), None),
            AssignmentData(2, 1, 2, "BACKUP", 100, None, None, dt.date(2025, 1, 1), None),
        ],
    )
    entries = _entries_for(1, dates, off_dates={dates[6]})
    over = [CoverageCellData(dates[0], 1, 1), CoverageCellData(dates[0], 1, 2)]
    assert "BACKUP_OVERALLOCATED" in _codes(validate(snap, entries, over))
    ok = [CoverageCellData(dates[0], 1, 1)]
    assert "BACKUP_OVERALLOCATED" not in _codes(validate(snap, entries, ok))


def test_overlapping_shift_positive_and_negative():
    dates = tuple(dt.date(2026, 3, d) for d in range(2, 9))
    brands = {
        1: BrandData(1, "B1", "B1", 1, True),
        2: BrandData(2, "B2", "B2", 1, True),
    }
    procs = {
        1: ProcessData(1, 1, "CS", "B1 CS", 1, 1, "NORMAL", True),
        2: ProcessData(2, 2, "CS", "B2 CS", 1, 1, "NORMAL", True),
    }
    snap_overlap = _base_snapshot(
        dates=dates,
        brands=brands,
        processes=procs,
        assignments=[
            AssignmentData(1, 1, 1, "PRIMARY", 100, dt.time(9, 0), dt.time(17, 0), dt.date(2025, 1, 1), None),
            AssignmentData(2, 1, 2, "PRIMARY", 100, dt.time(13, 0), dt.time(21, 0), dt.date(2025, 1, 1), None),
        ],
    )
    assert "OVERLAPPING_SHIFT" in _codes(validate(snap_overlap, _entries_for(1, dates, off_dates={dates[6]}), []))

    snap_disjoint = _base_snapshot(
        dates=dates,
        brands=brands,
        processes=procs,
        assignments=[
            AssignmentData(1, 1, 1, "PRIMARY", 100, dt.time(9, 0), dt.time(13, 0), dt.date(2025, 1, 1), None),
            AssignmentData(2, 1, 2, "PRIMARY", 100, dt.time(14, 0), dt.time(18, 0), dt.date(2025, 1, 1), None),
        ],
    )
    assert "OVERLAPPING_SHIFT" not in _codes(validate(snap_disjoint, _entries_for(1, dates, off_dates={dates[6]}), []))


def test_weekly_off_missing_and_call_in_satisfaction():
    dates = tuple(dt.date(2026, 3, d) for d in range(2, 9))
    snap = _base_snapshot(dates=dates)
    # No off and no call-in -> WEEKLY_OFF_MISSING
    assert "WEEKLY_OFF_MISSING" in _codes(validate(snap, _entries_for(1, dates), []))
    # With call-in -> WEEKLY_OFF_MISSING is NOT raised, COMP_OFF_OWED IS raised
    issues_ci = validate(snap, _entries_for(1, dates, call_in_dates={dates[6]}), [])
    assert "WEEKLY_OFF_MISSING" not in _codes(issues_ci)
    assert "COMP_OFF_OWED" in _codes(issues_ci)


def test_max_consecutive_and_carry_in_missing():
    dates = tuple(dt.date(2026, 3, d) for d in range(2, 9))
    snap_no_carry = _base_snapshot(dates=dates, has_prev_published_plan=False)
    # 7 WORK days in a row -> MAX_CONSECUTIVE_EXCEEDED + CARRY_IN_MISSING
    codes_bad = _codes(validate(snap_no_carry, _entries_for(1, dates), []))
    assert "MAX_CONSECUTIVE_EXCEEDED" in codes_bad
    assert "CARRY_IN_MISSING" in codes_bad

    snap_carry = _base_snapshot(dates=dates, has_prev_published_plan=True)
    codes_good = _codes(validate(snap_carry, _entries_for(1, dates, off_dates={dates[6]}), []))
    assert "MAX_CONSECUTIVE_EXCEEDED" not in codes_good
    assert "CARRY_IN_MISSING" not in codes_good


def test_comp_off_owed_and_balance_negative():
    dates = tuple(dt.date(2026, 3, d) for d in range(2, 9))
    # Call-in without approved COMP_OFF -> COMP_OFF_OWED
    snap_no_comp = _base_snapshot(dates=dates)
    assert "COMP_OFF_OWED" in _codes(validate(snap_no_comp, _entries_for(1, dates, call_in_dates={dates[0]}), []))

    # Call-in WITH approved COMP_OFF within 14 days and positive balance -> neither COMP_OFF_OWED nor negative balance
    snap_with_comp = _base_snapshot(
        dates=dates,
        leaves=[LeaveData(1, 1, dates[3], dates[3], "COMP_OFF", "APPROVED")],
        comp_off_balances={1: 1},
    )
    entries = _entries_for(1, dates, call_in_dates={dates[0]})
    entries[(1, dates[3])] = EntryData(1, dates[3], "COMP_OFF")
    codes_ok = _codes(validate(snap_with_comp, entries, []))
    assert "COMP_OFF_OWED" not in codes_ok
    assert "COMP_OFF_BALANCE_NEGATIVE" not in codes_ok

    # Comp-off used with 0 balance -> COMP_OFF_BALANCE_NEGATIVE
    snap_zero_bal = _base_snapshot(
        dates=dates,
        leaves=[LeaveData(1, 1, dates[3], dates[3], "COMP_OFF", "APPROVED")],
        comp_off_balances={1: 0},
    )
    assert "COMP_OFF_BALANCE_NEGATIVE" in _codes(validate(snap_zero_bal, entries, []))


def test_spof_pending_leave_closed_day_preference_fairness_stale():
    dates = tuple(dt.date(2026, 3, d) for d in range(2, 9))
    # SPOF_RISK + PENDING_LEAVE_RISK + PREFERENCE_NOT_MET + STALE_PLAN + WORK_ON_CLOSED_DAY
    snap = _base_snapshot(
        dates=dates,
        employees={
            1: EmployeeData(1, "E001", "Aarav", 1, "AGENT", ("CS",), None, None, (6,), 1, True, dt.date(2025, 1, 1), None),
            2: EmployeeData(2, "E002", "Neha", 1, "AGENT", ("ACC",), None, None, (6,), 1, True, dt.date(2025, 1, 1), None),
        },
        processes={
            1: ProcessData(1, 1, "CS", "CS 365", 1, 1, "HIGH", True),
            2: ProcessData(2, 1, "ACC", "ACC Mon-Sat", 2, 1, "NORMAL", True),
        },
        assignments=[
            AssignmentData(1, 1, 1, "PRIMARY", 100, None, None, dt.date(2025, 1, 1), None),
            AssignmentData(2, 2, 2, "PRIMARY", 100, None, None, dt.date(2025, 1, 1), None),
        ],
        leaves=[LeaveData(1, 1, dates[1], dates[1], "PLANNED_LEAVE", "PENDING")],
        input_hash="new_hash",
        plan_input_hash="old_hash",
    )
    # Emp 1 takes WEEKLY_OFF on Monday dates[0] (prefers Sunday=6) -> PREFERENCE_NOT_MET
    # Emp 2 marked WORK on Sunday dates[6] (Mon-Sat process) -> WORK_ON_CLOSED_DAY
    # Weekend fairness: Emp 1 works Sat+Sun (2), Emp 2 wait — if Emp 1 has 2 weekend days and Emp 2 has 0:
    entries = {
        **_entries_for(1, dates, off_dates={dates[0]}),
        **_entries_for(2, dates, off_dates={dates[5]}),  # Sat off, Sun WORK on closed day!
    }
    # Give Emp 2 Sat off and Sun NON_OPERATING_OFF? No, Emp 2 has 1 weekend WORK (Sun) and Emp 1 has 2 (Sat+Sun).
    # Make Emp 2 off on BOTH Sat & Sun to get spread 2 for FAIRNESS_IMBALANCE:
    entries[(2, dates[6])] = EntryData(2, dates[6], "WORK", locked=True)  # WORK_ON_CLOSED_DAY
    codes = _codes(validate(snap, entries, []))
    assert "SPOF_RISK" in codes
    assert "PENDING_LEAVE_RISK" in codes
    assert "PREFERENCE_NOT_MET" in codes
    assert "STALE_PLAN" in codes
    assert "WORK_ON_CLOSED_DAY" in codes

    # Fairness imbalance negative vs positive:
    entries_fair = {
        **_entries_for(1, dates, off_dates={dates[5]}),  # 1 weekend work
        **_entries_for(2, dates, off_dates={dates[6]}),  # 1 weekend work
    }
    assert "FAIRNESS_IMBALANCE" not in _codes(validate(snap, entries_fair, []))
    # If Emp 1 works both Sat & Sun (2) and Emp 2 works 0 weekend days (Sat WEEKLY_OFF, Sun NON_OPERATING_OFF):
    entries_unfair = {
        **_entries_for(1, dates, off_dates={dates[0]}),  # works Sat & Sun = 2
        **_entries_for(2, dates, off_dates={dates[5]}),
    }
    entries_unfair[(2, dates[6])] = EntryData(2, dates[6], "NON_OPERATING_OFF")  # 0 weekend work
    assert "FAIRNESS_IMBALANCE" in _codes(validate(snap, entries_unfair, []))


def test_delta_validation_scope_and_reconciliation():
    dates = tuple(dt.date(2026, 3, d) for d in range(2, 9))
    snap = _base_snapshot(dates=dates)
    entries = _entries_for(1, dates, off_dates={dates[6]})

    # Edit dates[0] to WEEKLY_OFF -> COVERAGE_GAP only on dates[0] when scoped to dates[0]
    entries[(1, dates[0])] = EntryData(1, dates[0], "WEEKLY_OFF", locked=True)
    scope = ValidationScope(
        dates=frozenset({dates[0]}),
        employee_ids=frozenset({1}),
        process_ids=frozenset({1}),
    )
    scoped_issues = validate(snap, entries, [], scope=scope)
    assert any(i.code == "COVERAGE_GAP" and i.date == dates[0] for i in scoped_issues)
    assert all(i.code != "COVERAGE_GAP" or i.date == dates[0] for i in scoped_issues)
    # Plan-level CARRY_IN_MISSING is skipped during delta scope
    assert "CARRY_IN_MISSING" not in _codes(scoped_issues)

    # Reconcile lifecycle: new issue opens -> acknowledged -> preserved if details_hash same -> reopened if details change
    diff1 = reconcile_issue_states([], scoped_issues, scope=scope)
    assert len(diff1.opened) == len(scoped_issues)

    gap = next(i for i in scoped_issues if i.code == "COVERAGE_GAP")
    acked_existing = [
        ExistingIssueState(
            fingerprint=gap.fingerprint,
            state="ACKNOWLEDGED",
            details_hash=gap.details_hash,
            ack_reason="Accepted",
            ack_by="MANAGER",
            date=gap.date,
            process_id=gap.process_id,
            code=gap.code,
        )
    ]
    diff_same = reconcile_issue_states(acked_existing, [gap], scope=scope)
    assert gap.fingerprint in diff_same.preserved_ack_fingerprints
    assert len(diff_same.opened) == 0

    # Worsen details_hash -> acceptance removed and reopened
    acked_old = [
        ExistingIssueState(
            fingerprint=gap.fingerprint,
            state="ACKNOWLEDGED",
            details_hash="different_hash",
            ack_reason="Accepted",
            ack_by="MANAGER",
            date=gap.date,
            process_id=gap.process_id,
            code=gap.code,
        )
    ]
    diff_changed = reconcile_issue_states(acked_old, [gap], scope=scope)
    assert gap.fingerprint in diff_changed.reopened_fingerprints
    assert len(diff_changed.opened) == 1
