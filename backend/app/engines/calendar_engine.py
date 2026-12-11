"""Pure CalendarEngine resolving process demand, employee availability, and day classification."""

from dataclasses import dataclass
import datetime as dt

from app.engines.snapshot import AssignmentData, EmployeeData, LeaveData, ProcessData, Snapshot

FREE_CELL = "FREE"


@dataclass(frozen=True)
class DayClassification:
    """Classification of an employee's day before/during scheduling."""

    employee_id: int
    date: dt.date
    status: str | None  # None = not employed; FREE = solver decides; else fixed EntryStatus
    can_work: bool
    is_locked: bool
    call_in: bool = False
    leave_id: int | None = None


@dataclass(frozen=True)
class WeekRequirement:
    """Weekly-off target for one employee in one calendar week slice of the month."""

    employee_id: int
    week_start: dt.date  # Monday of the ISO week
    dates_in_month: tuple[dt.date, ...]
    counted_days: int
    weekly_offs_needed: int
    natural_offs: int


def is_employed(employee: EmployeeData, target_date: dt.date) -> bool:
    """Return True if the employee is employed on target_date (Rule R9)."""
    if not employee.active:
        return False
    if employee.joined_on is not None and target_date < employee.joined_on:
        return False
    if employee.left_on is not None and target_date > employee.left_on:
        return False
    return True


def is_operating(snapshot: Snapshot, process: ProcessData, target_date: dt.date) -> bool:
    """Determine if a process operates on target_date (Section 6.1)."""
    if not process.active:
        return False
    brand = snapshot.brands.get(process.brand_id)
    if brand is not None and not brand.active:
        return False

    override = snapshot.overrides.get((process.id, target_date))
    if override is not None:
        return override.is_operating

    profile = snapshot.calendar_profiles[process.calendar_profile_id]
    if target_date.weekday() not in profile.operating_weekdays:
        return False
    if profile.observe_public_holidays and target_date in snapshot.public_holidays:
        return False
    return True


def required(snapshot: Snapshot, process: ProcessData, target_date: dt.date) -> int:
    """Resolve minimum staff needed for process on target_date (Section 6.2)."""
    if not is_operating(snapshot, process, target_date):
        return 0

    weekday = target_date.weekday()
    date_match = None
    weekday_match = None
    default_match = None

    for rule in snapshot.coverage_rules:
        if rule.process_id != process.id:
            continue
        if rule.date == target_date:
            date_match = rule.min_staff
        elif rule.date is None and rule.weekday == weekday:
            weekday_match = rule.min_staff
        elif rule.date is None and rule.weekday is None:
            default_match = rule.min_staff

    if date_match is not None:
        return date_match
    if weekday_match is not None:
        return weekday_match
    if default_match is not None:
        return default_match
    return process.min_staff_default


def active_assignments_on(
    snapshot: Snapshot, employee_id: int, target_date: dt.date
) -> list[AssignmentData]:
    """Return assignments for an employee active on target_date for active processes."""
    result: list[AssignmentData] = []
    for asgn in snapshot.assignments:
        if asgn.employee_id != employee_id:
            continue
        if target_date < asgn.start_date:
            continue
        if asgn.end_date is not None and target_date > asgn.end_date:
            continue
        proc = snapshot.processes.get(asgn.process_id)
        if proc is None or not proc.active:
            continue
        result.append(asgn)
    return result


def regular_or_backup_processes(
    snapshot: Snapshot, employee_id: int, target_date: dt.date
) -> list[ProcessData]:
    """Return regular (PRIMARY/SHARED) processes, or BACKUP processes if employee has no regular ones."""
    asgns = active_assignments_on(snapshot, employee_id, target_date)
    regular = [
        snapshot.processes[a.process_id]
        for a in asgns
        if a.type in ("PRIMARY", "SHARED")
    ]
    if regular:
        return regular
    return [
        snapshot.processes[a.process_id]
        for a in asgns
        if a.type == "BACKUP"
    ]


def _closed_reason(snapshot: Snapshot, processes: list[ProcessData], target_date: dt.date) -> str:
    """Return HOLIDAY_OFF when a public holiday causes closure, else NON_OPERATING_OFF."""
    if not processes:
        return "NON_OPERATING_OFF"
    if target_date in snapshot.public_holidays:
        for proc in processes:
            override = snapshot.overrides.get((proc.id, target_date))
            if override is not None:
                continue
            profile = snapshot.calendar_profiles[proc.calendar_profile_id]
            if profile.observe_public_holidays and target_date.weekday() in profile.operating_weekdays:
                return "HOLIDAY_OFF"
    return "NON_OPERATING_OFF"


def blocking_leave_on(
    snapshot: Snapshot, employee_id: int, target_date: dt.date
) -> LeaveData | None:
    """Return the active blocking leave on target_date (COMP_OFF prioritized over other types)."""
    enforce_pending = bool(snapshot.settings.get("enforce_pending_leaves", False))
    allowed_statuses = {"APPROVED"}
    if enforce_pending:
        allowed_statuses.add("PENDING")

    matches = [
        lv
        for lv in snapshot.leaves
        if lv.employee_id == employee_id
        and lv.status in allowed_statuses
        and lv.start_date <= target_date <= lv.end_date
    ]
    if not matches:
        return None
    for lv in matches:
        if lv.type == "COMP_OFF":
            return lv
    return matches[0]


def employee_can_work(
    snapshot: Snapshot, employee: EmployeeData, target_date: dt.date
) -> bool:
    """Determine if an employee can work on target_date (Section 6.3)."""
    if not is_employed(employee, target_date):
        return False
    if blocking_leave_on(snapshot, employee.id, target_date) is not None:
        return False
    procs = regular_or_backup_processes(snapshot, employee.id, target_date)
    return any(is_operating(snapshot, p, target_date) for p in procs)


def classify_day(
    snapshot: Snapshot, employee: EmployeeData, target_date: dt.date
) -> DayClassification:
    """Classify a single (employee, date) cell following Section 6.4 precedence."""
    # 1. Outside employment dates
    if not is_employed(employee, target_date):
        return DayClassification(
            employee_id=employee.id,
            date=target_date,
            status=None,
            can_work=False,
            is_locked=False,
        )

    procs = regular_or_backup_processes(snapshot, employee.id, target_date)
    any_proc_open = any(is_operating(snapshot, p, target_date) for p in procs)
    leave = blocking_leave_on(snapshot, employee.id, target_date)
    locked = snapshot.locked_entries.get((employee.id, target_date))

    # 2 & 3. Approved COMP_OFF or Leave on a day employee could otherwise work
    if any_proc_open and leave is not None:
        status = "COMP_OFF" if leave.type == "COMP_OFF" else "LEAVE"
        return DayClassification(
            employee_id=employee.id,
            date=target_date,
            status=status,
            can_work=False,
            is_locked=False,
            leave_id=leave.id,
        )

    # 4. Manager locked the cell (may override closed day with WORK)
    if locked is not None and locked.locked:
        return DayClassification(
            employee_id=employee.id,
            date=target_date,
            status=locked.status,
            can_work=locked.status == "WORK",
            is_locked=True,
            call_in=locked.call_in,
        )

    # 5 & 6. All regular processes closed (holiday vs weekday)
    if not any_proc_open:
        closed_status = _closed_reason(snapshot, procs, target_date)
        return DayClassification(
            employee_id=employee.id,
            date=target_date,
            status=closed_status,
            can_work=False,
            is_locked=False,
        )

    # 7. Free cell: solver decides WORK or WEEKLY_OFF
    return DayClassification(
        employee_id=employee.id,
        date=target_date,
        status=FREE_CELL,
        can_work=True,
        is_locked=False,
    )


def classify_all(
    snapshot: Snapshot,
) -> dict[tuple[int, dt.date], DayClassification]:
    """Classify all (employee, date) pairs in the snapshot."""
    result: dict[tuple[int, dt.date], DayClassification] = {}
    for emp in snapshot.employees.values():
        for target_date in snapshot.dates:
            result[(emp.id, target_date)] = classify_day(snapshot, emp, target_date)
    return result


def week_monday(target_date: dt.date) -> dt.date:
    """Return the Monday of the ISO week containing target_date."""
    return target_date - dt.timedelta(days=target_date.weekday())


def compute_week_requirements(
    snapshot: Snapshot,
    classifications: dict[tuple[int, dt.date], DayClassification] | None = None,
) -> dict[tuple[int, dt.date], WeekRequirement]:
    """Compute partial-week weekly-off targets per (employee_id, week_monday) per Rule R1."""
    if classifications is None:
        classifications = classify_all(snapshot)

    # Group month dates by Monday week start
    weeks: dict[dt.date, list[dt.date]] = {}
    for d in snapshot.dates:
        weeks.setdefault(week_monday(d), []).append(d)

    default_weekly_offs = int(snapshot.settings.get("weekly_off_count", 1))
    requirements: dict[tuple[int, dt.date], WeekRequirement] = {}

    for emp in snapshot.employees.values():
        if not emp.active:
            continue
        emp_weekly_offs = (
            emp.weekly_off_count if emp.weekly_off_count is not None else default_weekly_offs
        )
        for wk_start, wk_dates in weeks.items():
            counted_days = 0
            natural_offs = 0
            for d in wk_dates:
                cls = classifications[(emp.id, d)]
                if cls.status is None:
                    continue
                if cls.status in ("LEAVE", "COMP_OFF"):
                    continue
                counted_days += 1
                if cls.status == "NON_OPERATING_OFF":
                    natural_offs += 1

            needed = round(emp_weekly_offs * counted_days / 7) if counted_days > 0 else 0
            requirements[(emp.id, wk_start)] = WeekRequirement(
                employee_id=emp.id,
                week_start=wk_start,
                dates_in_month=tuple(wk_dates),
                counted_days=counted_days,
                weekly_offs_needed=needed,
                natural_offs=natural_offs,
            )

    return requirements
