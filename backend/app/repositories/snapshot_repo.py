"""Repository helpers that assemble a read-only Snapshot for scheduling engines."""

from calendar import monthrange
import datetime as dt

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.engines.snapshot import (
    AssignmentData,
    BrandData,
    CalendarOverrideData,
    CalendarProfileData,
    CoverageCellData,
    CoverageRuleData,
    EmployeeData,
    EntryData,
    LeaveData,
    PodData,
    ProcessData,
    Snapshot,
)
from app.models.calendar import (
    CalendarOverride,
    CalendarProfile,
    CoverageRule,
    PublicHoliday,
)
from app.models.enums import EntryStatus, PlanStatus
from app.models.organization import Brand, Employee, Pod, Process, ProcessType
from app.models.roster import RosterCoverage, RosterEntry, RosterPlan
from app.models.staffing import Assignment, CompOffLedger, Leave
from app.services.input_hash import compute_input_hash, get_all_settings, month_bounds


def _previous_month(month: str) -> str:
    year_s, mon_s = month.split("-")
    year, mon = int(year_s), int(mon_s)
    if mon == 1:
        return f"{year - 1:04d}-12"
    return f"{year:04d}-{mon - 1:02d}"


def build_snapshot(
    db: Session,
    month: str,
    plan_id: int | None = None,
    extra_leaves: list[LeaveData] | None = None,
    extra_coverage_rules: list[CoverageRuleData] | None = None,
    override_settings: dict | None = None,
) -> Snapshot:
    """Assemble a read-only Snapshot for one month from DB repositories."""
    start, end = month_bounds(month)
    num_days = monthrange(start.year, start.month)[1]
    dates = tuple(start + dt.timedelta(days=i) for i in range(num_days))

    settings = get_all_settings(db)
    if override_settings:
        settings = {**settings, **override_settings}

    pods = {
        p.id: PodData(id=p.id, name=p.name, lead_employee_id=p.lead_employee_id)
        for p in db.execute(select(Pod)).scalars()
    }

    employees = {
        e.id: EmployeeData(
            id=e.id,
            code=e.code,
            name=e.name,
            pod_id=e.pod_id,
            role=e.role.value,
            skills=tuple(e.skills or ()),
            weekly_off_count=e.weekly_off_count,
            max_consecutive_days=e.max_consecutive_days,
            preferred_off_weekdays=tuple(e.preferred_off_weekdays or ()),
            max_backup_concurrency=e.max_backup_concurrency,
            active=e.active,
            joined_on=e.joined_on,
            left_on=e.left_on,
        )
        for e in db.execute(select(Employee)).scalars()
    }

    brands = {
        b.id: BrandData(
            id=b.id, name=b.name, code=b.code, pod_id=b.pod_id, active=b.active
        )
        for b in db.execute(select(Brand)).scalars()
    }

    pt_map = {
        pt.id: pt.code for pt in db.execute(select(ProcessType)).scalars()
    }

    processes = {
        p.id: ProcessData(
            id=p.id,
            brand_id=p.brand_id,
            process_type_code=pt_map.get(p.process_type_id, "OTHER"),
            name=p.name,
            calendar_profile_id=p.calendar_profile_id,
            min_staff_default=p.min_staff_default,
            priority=p.priority.value,
            active=p.active,
        )
        for p in db.execute(select(Process)).scalars()
    }

    profiles = {
        cp.id: CalendarProfileData(
            id=cp.id,
            name=cp.name,
            operating_weekdays=tuple(cp.operating_weekdays or ()),
            observe_public_holidays=cp.observe_public_holidays,
        )
        for cp in db.execute(select(CalendarProfile)).scalars()
    }

    overrides = {
        (ov.process_id, ov.date): CalendarOverrideData(
            process_id=ov.process_id,
            date=ov.date,
            is_operating=ov.is_operating,
            reason=ov.reason,
        )
        for ov in db.execute(
            select(CalendarOverride).where(
                CalendarOverride.date >= start, CalendarOverride.date <= end
            )
        ).scalars()
    }

    cov_rules_list = [
        CoverageRuleData(
            process_id=cr.process_id,
            weekday=cr.weekday,
            date=cr.date,
            min_staff=cr.min_staff,
            note=cr.note,
        )
        for cr in db.execute(select(CoverageRule)).scalars()
    ]
    if extra_coverage_rules:
        cov_rules_list.extend(extra_coverage_rules)

    holidays = {
        h.date: h.name
        for h in db.execute(
            select(PublicHoliday).where(
                PublicHoliday.date >= start, PublicHoliday.date <= end
            )
        ).scalars()
    }

    assignments = tuple(
        AssignmentData(
            id=a.id,
            employee_id=a.employee_id,
            process_id=a.process_id,
            type=a.type.value,
            allocation_pct=a.allocation_pct,
            shift_start=a.shift_start,
            shift_end=a.shift_end,
            start_date=a.start_date,
            end_date=a.end_date,
        )
        for a in db.execute(select(Assignment)).scalars()
    )

    leaves_list = [
        LeaveData(
            id=lv.id,
            employee_id=lv.employee_id,
            start_date=lv.start_date,
            end_date=lv.end_date,
            type=lv.type.value,
            status=lv.status.value,
            reason=lv.reason,
        )
        for lv in db.execute(
            select(Leave).where(Leave.start_date <= end, Leave.end_date >= start)
        ).scalars()
    ]
    if extra_leaves:
        leaves_list.extend(extra_leaves)

    # Comp-off balances
    bal_rows = db.execute(
        select(CompOffLedger.employee_id, func.coalesce(func.sum(CompOffLedger.delta), 0)).group_by(
            CompOffLedger.employee_id
        )
    ).all()
    comp_off_balances = {emp_id: int(bal) for emp_id, bal in bal_rows}

    # Carry-in from previous month's latest published roster
    prev_month = _previous_month(month)
    prev_plan = db.execute(
        select(RosterPlan)
        .where(RosterPlan.month == prev_month, RosterPlan.status == PlanStatus.PUBLISHED)
        .order_by(RosterPlan.version.desc())
        .limit(1)
    ).scalar_one_or_none()

    carry_in_work_dates: dict[int, tuple[dt.date, ...]] = {}
    has_prev_published = prev_plan is not None
    if prev_plan is not None:
        cutoff = start - dt.timedelta(days=14)
        prev_entries = db.execute(
            select(RosterEntry).where(
                RosterEntry.plan_id == prev_plan.id,
                RosterEntry.date >= cutoff,
                RosterEntry.date < start,
                RosterEntry.status == EntryStatus.WORK,
            )
        ).scalars()
        by_emp: dict[int, list[dt.date]] = {}
        for row in prev_entries:
            by_emp.setdefault(row.employee_id, []).append(row.date)
        carry_in_work_dates = {
            eid: tuple(sorted(dlist)) for eid, dlist in by_emp.items()
        }

    locked_entries: dict[tuple[int, dt.date], EntryData] = {}
    plan_input_hash: str | None = None
    if plan_id is not None:
        plan = db.get(RosterPlan, plan_id)
        if plan is not None:
            plan_input_hash = plan.input_hash
            for row in db.execute(
                select(RosterEntry).where(
                    RosterEntry.plan_id == plan_id, RosterEntry.locked.is_(True)
                )
            ).scalars():
                locked_entries[(row.employee_id, row.date)] = EntryData(
                    employee_id=row.employee_id,
                    date=row.date,
                    status=row.status.value,
                    locked=row.locked,
                    call_in=row.call_in,
                    source=row.source.value,
                    note=row.note,
                )

    current_hash = compute_input_hash(db, month)

    return Snapshot(
        month=month,
        dates=dates,
        pods=pods,
        employees=employees,
        brands=brands,
        processes=processes,
        calendar_profiles=profiles,
        overrides=overrides,
        coverage_rules=tuple(cov_rules_list),
        public_holidays=holidays,
        assignments=assignments,
        leaves=tuple(leaves_list),
        comp_off_balances=comp_off_balances,
        carry_in_work_dates=carry_in_work_dates,
        has_prev_published_plan=has_prev_published,
        locked_entries=locked_entries,
        settings=settings,
        input_hash=current_hash,
        plan_input_hash=plan_input_hash,
        plan_id=plan_id,
    )


def load_plan_entries_and_coverage(
    db: Session, plan_id: int
) -> tuple[dict[tuple[int, dt.date], EntryData], list[CoverageCellData]]:
    """Load persisted RosterEntry and RosterCoverage rows as plain engine dataclasses."""
    entries = {
        (row.employee_id, row.date): EntryData(
            employee_id=row.employee_id,
            date=row.date,
            status=row.status.value,
            locked=row.locked,
            call_in=row.call_in,
            source=row.source.value,
            note=row.note,
        )
        for row in db.execute(
            select(RosterEntry).where(RosterEntry.plan_id == plan_id)
        ).scalars()
    }
    coverage = [
        CoverageCellData(
            date=row.date,
            employee_id=row.employee_id,
            process_id=row.process_id,
        )
        for row in db.execute(
            select(RosterCoverage).where(RosterCoverage.plan_id == plan_id)
        ).scalars()
    ]
    return entries, coverage
