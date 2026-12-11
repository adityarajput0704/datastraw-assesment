import datetime as dt
import calendar

from app.engines.calendar_engine import (
    FREE_CELL,
    classify_all,
    classify_day,
    compute_week_requirements,
    employee_can_work,
    is_operating,
    required,
)
from app.engines.snapshot import (
    AssignmentData,
    BrandData,
    CalendarOverrideData,
    CalendarProfileData,
    CoverageRuleData,
    EmployeeData,
    EntryData,
    LeaveData,
    PodData,
    ProcessData,
    Snapshot,
)
from app.repositories.snapshot_repo import build_snapshot
from app.seed import seed_database


def _make_snapshot(
    month: str = "2026-03",
    overrides=None,
    coverage_rules=None,
    holidays=None,
    assignments=None,
    leaves=None,
    employees=None,
    locked_entries=None,
    settings=None,
) -> Snapshot:
    y, m = map(int, month.split("-"))
    num_days = calendar.monthrange(y, m)[1]
    dates = tuple(dt.date(y, m, d) for d in range(1, num_days + 1))

    profiles = {
        1: CalendarProfileData(1, "ALWAYS_365", (0, 1, 2, 3, 4, 5, 6), False),
        2: CalendarProfileData(2, "DAILY_EXCEPT_HOLIDAYS", (0, 1, 2, 3, 4, 5, 6), True),
        3: CalendarProfileData(3, "MON_SAT_EXCEPT_HOLIDAYS", (0, 1, 2, 3, 4, 5), True),
    }
    brands = {1: BrandData(1, "Glowbar", "GLOW", 1, True)}
    processes = {
        1: ProcessData(1, 1, "CS", "Glowbar CS", 1, 1, "HIGH", True),
        2: ProcessData(2, 1, "ACC", "Glowbar ACC", 2, 1, "NORMAL", True),
        3: ProcessData(3, 1, "RET", "Glowbar RET", 3, 1, "NORMAL", True),
    }
    default_emps = {
        1: EmployeeData(1, "E001", "Aarav", 1, "AGENT", ("CS", "ACC", "RET"), None, None, (6,), 1, True, dt.date(2025, 1, 1), None),
    }
    return Snapshot(
        month=month,
        dates=dates,
        pods={1: PodData(1, "Alpha", 1)},
        employees=employees or default_emps,
        brands=brands,
        processes=processes,
        calendar_profiles=profiles,
        overrides=overrides or {},
        coverage_rules=tuple(coverage_rules or ()),
        public_holidays=holidays or {dt.date(2026, 3, 4): "Holi"},
        assignments=tuple(assignments if assignments is not None else [
            AssignmentData(1, 1, 1, "PRIMARY", 100, None, None, dt.date(2025, 1, 1), None)
        ]),
        leaves=tuple(leaves or ()),
        locked_entries=locked_entries or {},
        settings=settings or {"weekly_off_count": 1, "enforce_pending_leaves": False},
    )


def test_calendar_profiles_and_overrides():
    # 2026-03-01 is Sunday, 2026-03-04 is Wednesday (Holi)
    sunday = dt.date(2026, 3, 1)
    holiday_wed = dt.date(2026, 3, 4)
    normal_thu = dt.date(2026, 3, 5)

    snap = _make_snapshot(
        overrides={
            (3, sunday): CalendarOverrideData(3, sunday, True, "Sale day"),
            (1, normal_thu): CalendarOverrideData(1, normal_thu, False, "Maintenance"),
        }
    )

    p365 = snap.processes[1]
    p_daily_ex = snap.processes[2]
    p_mon_sat = snap.processes[3]

    # 365 operates on Sunday & holiday, closed on overridden Thursday
    assert is_operating(snap, p365, sunday) is True
    assert is_operating(snap, p365, holiday_wed) is True
    assert is_operating(snap, p365, normal_thu) is False

    # Daily except holidays operates on Sunday, closed on holiday
    assert is_operating(snap, p_daily_ex, sunday) is True
    assert is_operating(snap, p_daily_ex, holiday_wed) is False

    # Mon-Sat except holidays: Sunday overridden open, holiday closed
    assert is_operating(snap, p_mon_sat, sunday) is True
    assert is_operating(snap, p_mon_sat, holiday_wed) is False


def test_coverage_rule_precedence():
    mon_mar_2 = dt.date(2026, 3, 2)  # Monday
    mon_mar_9 = dt.date(2026, 3, 9)  # Monday with date override
    tue_mar_3 = dt.date(2026, 3, 3)  # Tuesday
    holiday_wed = dt.date(2026, 3, 4)

    snap = _make_snapshot(
        coverage_rules=[
            CoverageRuleData(3, None, None, 1, "default rule"),
            CoverageRuleData(3, 0, None, 2, "Monday min 2"),
            CoverageRuleData(3, None, mon_mar_9, 3, "Special Monday peak"),
        ]
    )
    proc = snap.processes[3]  # MON_SAT_EXCEPT_HOLIDAYS

    assert required(snap, proc, tue_mar_3) == 1
    assert required(snap, proc, mon_mar_2) == 2
    assert required(snap, proc, mon_mar_9) == 3  # date beats weekday
    assert required(snap, proc, holiday_wed) == 0  # closed day is 0 regardless


def test_day_classification_precedence_and_leaves():
    sunday = dt.date(2026, 3, 1)
    mon = dt.date(2026, 3, 2)
    hol = dt.date(2026, 3, 4)
    thu = dt.date(2026, 3, 5)
    fri = dt.date(2026, 3, 6)

    emp = EmployeeData(
        1, "E001", "Meera", 1, "AGENT", ("RET",), None, None, (6,), 1, True,
        dt.date(2026, 3, 2), dt.date(2026, 3, 20)
    )
    snap = _make_snapshot(
        employees={1: emp},
        assignments=[AssignmentData(1, 1, 3, "PRIMARY", 100, None, None, dt.date(2025, 1, 1), None)],
        leaves=[
            LeaveData(1, 1, sunday, mon, "PLANNED_LEAVE", "APPROVED", "Off"),
            LeaveData(2, 1, thu, thu, "COMP_OFF", "APPROVED", "Comp"),
            LeaveData(3, 1, fri, fri, "PLANNED_LEAVE", "PENDING", "Pending"),
        ],
        locked_entries={
            (1, hol): EntryData(1, hol, "WORK", locked=True, source="MANUAL"),
        },
    )

    # Before join date -> None
    assert classify_day(snap, emp, sunday).status is None
    assert employee_can_work(snap, emp, sunday) is False

    # Approved leave on open Monday -> LEAVE
    assert classify_day(snap, emp, mon).status == "LEAVE"
    assert employee_can_work(snap, emp, mon) is False

    # Locked WORK on holiday -> WORK (overrides HOLIDAY_OFF)
    cls_hol = classify_day(snap, emp, hol)
    assert cls_hol.status == "WORK"
    assert cls_hol.is_locked is True

    # Approved COMP_OFF on open Thursday -> COMP_OFF
    assert classify_day(snap, emp, thu).status == "COMP_OFF"

    # PENDING leave ignored when enforce_pending_leaves=False -> FREE
    assert classify_day(snap, emp, fri).status == FREE_CELL

    # After left_on -> None
    assert classify_day(snap, emp, dt.date(2026, 3, 21)).status is None

    # Leave falling on a closed Sunday shows as NON_OPERATING_OFF, not LEAVE
    emp2 = EmployeeData(
        2, "E002", "Meera2", 1, "AGENT", ("RET",), None, None, (6,), 1, True,
        dt.date(2025, 1, 1), None
    )
    snap2 = _make_snapshot(
        employees={2: emp2},
        assignments=[AssignmentData(2, 2, 3, "PRIMARY", 100, None, None, dt.date(2025, 1, 1), None)],
        leaves=[LeaveData(10, 2, sunday, sunday, "COMP_OFF", "APPROVED", "Sun")],
    )
    assert classify_day(snap2, emp2, sunday).status == "NON_OPERATING_OFF"
    assert classify_day(snap2, emp2, hol).status == "HOLIDAY_OFF"


def test_enforce_pending_leaves_setting_and_floater_availability():
    fri = dt.date(2026, 3, 6)
    sunday = dt.date(2026, 3, 1)
    emp_floater = EmployeeData(
        2, "E002", "Isha", 1, "FLOATER", ("CS", "RET"), None, None, (), 1, True,
        dt.date(2025, 1, 1), None
    )
    snap = _make_snapshot(
        employees={2: emp_floater},
        assignments=[
            AssignmentData(1, 2, 1, "BACKUP", 100, None, None, dt.date(2025, 1, 1), None),
        ],
        leaves=[LeaveData(1, 2, fri, fri, "PLANNED_LEAVE", "PENDING", "Wait")],
        settings={"weekly_off_count": 1, "enforce_pending_leaves": True},
    )
    assert classify_day(snap, emp_floater, fri).status == "LEAVE"
    assert employee_can_work(snap, emp_floater, sunday) is True  # 365 backup process open


def test_partial_week_weekly_off_formula_r1():
    # January 2026 starts on Thursday (Jan 1 = Thu -> 4 days in first week: Thu, Fri, Sat, Sun)
    # March 2026 ends on Tuesday (Mar 30 Mon, Mar 31 Tue -> 2 days in last week)
    # April 2026 starts on Wednesday -> wait: 2026-04-01 is Wednesday (5 days: Wed..Sun),
    # 2026-07-01 is Wednesday, 2026-09-30 is Wednesday (3 days: Mon, Tue, Wed)!
    snap_jan = _make_snapshot(month="2026-01")
    reqs_jan = compute_week_requirements(snap_jan)
    # First week of Jan 2026 starts Monday 2025-12-29, has 4 days in month (Jan 1-4)
    wk_start_jan1 = dt.date(2025, 12, 29)
    assert reqs_jan[(1, wk_start_jan1)].counted_days == 4
    assert reqs_jan[(1, wk_start_jan1)].weekly_offs_needed == 1

    # Full week in Jan 2026 (Jan 5-11): 7 days -> 1 off
    assert reqs_jan[(1, dt.date(2026, 1, 5))].counted_days == 7
    assert reqs_jan[(1, dt.date(2026, 1, 5))].weekly_offs_needed == 1

    # Sept 2026 ends on Wednesday Sept 30 -> last week Mon 28..Wed 30 = 3 days -> 0 offs
    snap_sep = _make_snapshot(month="2026-09")
    reqs_sep = compute_week_requirements(snap_sep)
    assert reqs_sep[(1, dt.date(2026, 9, 28))].counted_days == 3
    assert reqs_sep[(1, dt.date(2026, 9, 28))].weekly_offs_needed == 0

    # Leave Mon-Wed (3 days) in full week -> 4 counted days -> 1 off
    # Leave Mon-Fri (5 days) in full week -> 2 counted days -> 0 offs
    snap_leaves = _make_snapshot(
        month="2026-03",
        leaves=[
            LeaveData(1, 1, dt.date(2026, 3, 2), dt.date(2026, 3, 4), "PLANNED_LEAVE", "APPROVED"),
            LeaveData(2, 1, dt.date(2026, 3, 9), dt.date(2026, 3, 13), "PLANNED_LEAVE", "APPROVED"),
        ],
    )
    reqs_lv = compute_week_requirements(snap_leaves)
    assert reqs_lv[(1, dt.date(2026, 3, 2))].counted_days == 4
    assert reqs_lv[(1, dt.date(2026, 3, 2))].weekly_offs_needed == 1
    assert reqs_lv[(1, dt.date(2026, 3, 9))].counted_days == 2
    assert reqs_lv[(1, dt.date(2026, 3, 9))].weekly_offs_needed == 0


def test_build_snapshot_from_seeded_db(db_session):
    seed_database(db_session)
    snap = build_snapshot(db_session, "2026-12")
    assert snap.month == "2026-12"
    assert len(snap.dates) == 31
    assert len(snap.employees) == 36
    assert len(snap.processes) == 62
    assert dt.date(2026, 12, 9) in snap.public_holidays
    assert dt.date(2026, 12, 20) in snap.public_holidays
    assert snap.has_prev_published_plan is False
    classifications = classify_all(snap)
    assert len(classifications) == 36 * 31
