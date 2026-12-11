"""Read-only domain Snapshot dataclasses consumed by all pure scheduling engines."""

from dataclasses import dataclass, field
import datetime as dt
from typing import Any


@dataclass(frozen=True)
class PodData:
    id: int
    name: str
    lead_employee_id: int | None


@dataclass(frozen=True)
class EmployeeData:
    id: int
    code: str
    name: str
    pod_id: int
    role: str
    skills: tuple[str, ...]
    weekly_off_count: int | None
    max_consecutive_days: int | None
    preferred_off_weekdays: tuple[int, ...]
    max_backup_concurrency: int
    active: bool
    joined_on: dt.date | None
    left_on: dt.date | None


@dataclass(frozen=True)
class BrandData:
    id: int
    name: str
    code: str
    pod_id: int | None
    active: bool


@dataclass(frozen=True)
class ProcessData:
    id: int
    brand_id: int
    process_type_code: str
    name: str
    calendar_profile_id: int
    min_staff_default: int
    priority: str
    active: bool


@dataclass(frozen=True)
class CalendarProfileData:
    id: int
    name: str
    operating_weekdays: tuple[int, ...]
    observe_public_holidays: bool


@dataclass(frozen=True)
class CalendarOverrideData:
    process_id: int
    date: dt.date
    is_operating: bool
    reason: str | None = None


@dataclass(frozen=True)
class CoverageRuleData:
    process_id: int
    weekday: int | None
    date: dt.date | None
    min_staff: int
    note: str | None = None


@dataclass(frozen=True)
class AssignmentData:
    id: int
    employee_id: int
    process_id: int
    type: str  # PRIMARY, SHARED, BACKUP
    allocation_pct: int
    shift_start: dt.time | None
    shift_end: dt.time | None
    start_date: dt.date
    end_date: dt.date | None


@dataclass(frozen=True)
class LeaveData:
    id: int
    employee_id: int
    start_date: dt.date
    end_date: dt.date
    type: str  # PLANNED_LEAVE, SICK, COMP_OFF, UNPAID
    status: str  # PENDING, APPROVED, REJECTED, CANCELLED
    reason: str | None = None


@dataclass(frozen=True)
class EntryData:
    employee_id: int
    date: dt.date
    status: str
    locked: bool = False
    call_in: bool = False
    source: str = "AUTO"
    note: str | None = None


@dataclass(frozen=True)
class CoverageCellData:
    date: dt.date
    employee_id: int
    process_id: int


@dataclass(frozen=True)
class Snapshot:
    """Immutable point-in-time view of all inputs for a single YYYY-MM roster month."""

    month: str
    dates: tuple[dt.date, ...]
    pods: dict[int, PodData]
    employees: dict[int, EmployeeData]
    brands: dict[int, BrandData]
    processes: dict[int, ProcessData]
    calendar_profiles: dict[int, CalendarProfileData]
    overrides: dict[tuple[int, dt.date], CalendarOverrideData]
    coverage_rules: tuple[CoverageRuleData, ...]
    public_holidays: dict[dt.date, str]
    assignments: tuple[AssignmentData, ...]
    leaves: tuple[LeaveData, ...]
    comp_off_balances: dict[int, int] = field(default_factory=dict)
    carry_in_work_dates: dict[int, tuple[dt.date, ...]] = field(default_factory=dict)
    has_prev_published_plan: bool = False
    locked_entries: dict[tuple[int, dt.date], EntryData] = field(default_factory=dict)
    settings: dict[str, Any] = field(default_factory=dict)
    input_hash: str = ""
    plan_input_hash: str | None = None
    plan_id: int | None = None
