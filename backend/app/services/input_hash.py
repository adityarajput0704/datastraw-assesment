import hashlib
import json
from calendar import monthrange
from datetime import date
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.calendar import (
    CalendarOverride,
    CalendarProfile,
    CoverageRule,
    PublicHoliday,
    Setting,
)
from app.models.enums import LeaveStatus
from app.models.organization import Brand, Employee, Process, ProcessType
from app.models.staffing import Assignment, Leave
from app.services.audit import DEFAULT_SETTINGS


def get_all_settings(db: Session) -> dict[str, Any]:
    rows = db.execute(select(Setting)).scalars().all()
    merged = dict(DEFAULT_SETTINGS)
    for row in rows:
        merged[row.key] = row.value
    return merged


def month_bounds(month: str) -> tuple[date, date]:
    year_str, mon_str = month.split("-")
    year, mon = int(year_str), int(mon_str)
    last_day = monthrange(year, mon)[1]
    return date(year, mon, 1), date(year, mon, last_day)


def compute_input_hash(db: Session, month: str) -> str:
    """Compute a deterministic fingerprint of all inputs affecting a given YYYY-MM month."""
    start, end = month_bounds(month)

    employees = [
        {
            "id": e.id,
            "pod_id": e.pod_id,
            "role": e.role.value,
            "skills": sorted(e.skills or []),
            "weekly_off_count": e.weekly_off_count,
            "max_consecutive_days": e.max_consecutive_days,
            "preferred_off_weekdays": sorted(e.preferred_off_weekdays or []),
            "max_backup_concurrency": e.max_backup_concurrency,
            "active": e.active,
            "joined_on": e.joined_on.isoformat() if e.joined_on else None,
            "left_on": e.left_on.isoformat() if e.left_on else None,
        }
        for e in db.execute(select(Employee).order_by(Employee.id)).scalars()
    ]

    brands = [
        {"id": b.id, "active": b.active}
        for b in db.execute(select(Brand).order_by(Brand.id)).scalars()
    ]

    process_types = {
        pt.id: pt.code for pt in db.execute(select(ProcessType).order_by(ProcessType.id)).scalars()
    }

    processes = [
        {
            "id": p.id,
            "brand_id": p.brand_id,
            "type": process_types.get(p.process_type_id),
            "calendar_profile_id": p.calendar_profile_id,
            "min_staff_default": p.min_staff_default,
            "priority": p.priority.value,
            "active": p.active,
        }
        for p in db.execute(select(Process).order_by(Process.id)).scalars()
    ]

    profiles = [
        {
            "id": cp.id,
            "operating_weekdays": sorted(cp.operating_weekdays or []),
            "observe_public_holidays": cp.observe_public_holidays,
        }
        for cp in db.execute(select(CalendarProfile).order_by(CalendarProfile.id)).scalars()
    ]

    overrides = [
        {
            "id": ov.id,
            "process_id": ov.process_id,
            "date": ov.date.isoformat(),
            "is_operating": ov.is_operating,
        }
        for ov in db.execute(
            select(CalendarOverride)
            .where(CalendarOverride.date >= start, CalendarOverride.date <= end)
            .order_by(CalendarOverride.id)
        ).scalars()
    ]

    coverage_rules = [
        {
            "id": cr.id,
            "process_id": cr.process_id,
            "weekday": cr.weekday,
            "date": cr.date.isoformat() if cr.date else None,
            "min_staff": cr.min_staff,
        }
        for cr in db.execute(select(CoverageRule).order_by(CoverageRule.id)).scalars()
        if cr.date is None or (start <= cr.date <= end)
    ]

    holidays = [
        {"id": h.id, "date": h.date.isoformat(), "name": h.name}
        for h in db.execute(
            select(PublicHoliday)
            .where(PublicHoliday.date >= start, PublicHoliday.date <= end)
            .order_by(PublicHoliday.id)
        ).scalars()
    ]

    assignments = [
        {
            "id": a.id,
            "employee_id": a.employee_id,
            "process_id": a.process_id,
            "type": a.type.value,
            "shift_start": a.shift_start.isoformat() if a.shift_start else None,
            "shift_end": a.shift_end.isoformat() if a.shift_end else None,
            "start_date": a.start_date.isoformat(),
            "end_date": a.end_date.isoformat() if a.end_date else None,
        }
        for a in db.execute(select(Assignment).order_by(Assignment.id)).scalars()
        if a.start_date <= end and (a.end_date is None or a.end_date >= start)
    ]

    settings = get_all_settings(db)
    enforce_pending = bool(settings.get("enforce_pending_leaves", False))
    included_statuses = [LeaveStatus.APPROVED]
    if enforce_pending:
        included_statuses.append(LeaveStatus.PENDING)

    leaves = [
        {
            "id": lv.id,
            "employee_id": lv.employee_id,
            "start_date": lv.start_date.isoformat(),
            "end_date": lv.end_date.isoformat(),
            "type": lv.type.value,
            "status": lv.status.value,
        }
        for lv in db.execute(
            select(Leave)
            .where(
                Leave.start_date <= end,
                Leave.end_date >= start,
                Leave.status.in_(included_statuses),
            )
            .order_by(Leave.id)
        ).scalars()
    ]

    payload = {
        "month": month,
        "employees": employees,
        "brands": brands,
        "processes": processes,
        "profiles": profiles,
        "overrides": overrides,
        "coverage_rules": coverage_rules,
        "holidays": holidays,
        "assignments": assignments,
        "leaves": leaves,
        "settings": settings,
    }
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]
