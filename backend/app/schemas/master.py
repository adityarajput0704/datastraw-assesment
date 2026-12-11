import datetime as dt
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models.enums import (
    AssignmentType,
    EmployeeRole,
    LeaveStatus,
    LeaveType,
    ProcessPriority,
)


class PodCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    lead_employee_id: int | None = None


class PodUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    lead_employee_id: int | None = None


class PodOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    lead_employee_id: int | None


class EmployeeCreate(BaseModel):
    code: str = Field(min_length=1, max_length=32)
    name: str = Field(min_length=1, max_length=120)
    pod_id: int
    role: EmployeeRole = EmployeeRole.AGENT
    skills: list[str] = Field(default_factory=list)
    weekly_off_count: int | None = Field(default=None, ge=0, le=7)
    max_consecutive_days: int | None = Field(default=None, ge=1, le=31)
    preferred_off_weekdays: list[int] = Field(default_factory=list)
    max_backup_concurrency: int = Field(default=1, ge=0, le=10)
    active: bool = True
    joined_on: dt.date | None = None
    left_on: dt.date | None = None

    @model_validator(mode="after")
    def validate_dates(self):
        if self.joined_on and self.left_on and self.left_on < self.joined_on:
            raise ValueError("left_on must be on or after joined_on")
        for wd in self.preferred_off_weekdays:
            if wd < 0 or wd > 6:
                raise ValueError("preferred_off_weekdays must contain values 0..6")
        return self


class EmployeeUpdate(BaseModel):
    code: str | None = Field(default=None, min_length=1, max_length=32)
    name: str | None = Field(default=None, min_length=1, max_length=120)
    pod_id: int | None = None
    role: EmployeeRole | None = None
    skills: list[str] | None = None
    weekly_off_count: int | None = Field(default=None, ge=0, le=7)
    max_consecutive_days: int | None = Field(default=None, ge=1, le=31)
    preferred_off_weekdays: list[int] | None = None
    max_backup_concurrency: int | None = Field(default=None, ge=0, le=10)
    active: bool | None = None
    joined_on: dt.date | None = None
    left_on: dt.date | None = None


class EmployeeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str
    pod_id: int
    role: EmployeeRole
    skills: list[str]
    weekly_off_count: int | None
    max_consecutive_days: int | None
    preferred_off_weekdays: list[int]
    max_backup_concurrency: int
    active: bool
    joined_on: dt.date | None
    left_on: dt.date | None


class BrandCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    code: str = Field(min_length=1, max_length=32)
    pod_id: int | None = None
    active: bool = True


class BrandUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    code: str | None = Field(default=None, min_length=1, max_length=32)
    pod_id: int | None = None
    active: bool | None = None


class BrandOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    code: str
    pod_id: int | None
    active: bool


class ProcessTypeCreate(BaseModel):
    code: str = Field(min_length=1, max_length=32)
    name: str = Field(min_length=1, max_length=100)


class ProcessTypeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str


class ProcessCreate(BaseModel):
    brand_id: int
    process_type_id: int
    name: str = Field(min_length=1, max_length=120)
    calendar_profile_id: int
    min_staff_default: int = Field(default=1, ge=0, le=100)
    priority: ProcessPriority = ProcessPriority.NORMAL
    active: bool = True


class ProcessUpdate(BaseModel):
    brand_id: int | None = None
    process_type_id: int | None = None
    name: str | None = Field(default=None, min_length=1, max_length=120)
    calendar_profile_id: int | None = None
    min_staff_default: int | None = Field(default=None, ge=0, le=100)
    priority: ProcessPriority | None = None
    active: bool | None = None


class ProcessOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    brand_id: int
    process_type_id: int
    name: str
    calendar_profile_id: int
    min_staff_default: int
    priority: ProcessPriority
    active: bool


class CalendarProfileCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    operating_weekdays: list[int]
    observe_public_holidays: bool = False

    @model_validator(mode="after")
    def validate_weekdays(self):
        for wd in self.operating_weekdays:
            if wd < 0 or wd > 6:
                raise ValueError("operating_weekdays must contain values 0..6")
        return self


class CalendarProfileUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    operating_weekdays: list[int] | None = None
    observe_public_holidays: bool | None = None


class CalendarProfileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    operating_weekdays: list[int]
    observe_public_holidays: bool


class CalendarOverrideCreate(BaseModel):
    process_id: int
    date: dt.date
    is_operating: bool
    reason: str | None = None


class CalendarOverrideOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    process_id: int
    date: dt.date
    is_operating: bool
    reason: str | None


class CoverageRuleCreate(BaseModel):
    process_id: int
    weekday: int | None = Field(default=None, ge=0, le=6)
    date: dt.date | None = None
    min_staff: int = Field(ge=0, le=100)
    note: str | None = None

    @model_validator(mode="after")
    def validate_scope(self):
        if self.weekday is not None and self.date is not None:
            raise ValueError("Specify at most one of weekday or date")
        return self


class CoverageRuleUpdate(BaseModel):
    weekday: int | None = Field(default=None, ge=0, le=6)
    date: dt.date | None = None
    min_staff: int | None = Field(default=None, ge=0, le=100)
    note: str | None = None


class CoverageRuleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    process_id: int
    weekday: int | None
    date: dt.date | None
    min_staff: int
    note: str | None


class AssignmentCreate(BaseModel):
    employee_id: int
    process_id: int
    type: AssignmentType
    allocation_pct: int = Field(default=100, ge=0, le=100)
    shift_start: dt.time | None = None
    shift_end: dt.time | None = None
    start_date: dt.date
    end_date: dt.date | None = None

    @model_validator(mode="after")
    def validate_dates(self):
        if self.end_date and self.end_date < self.start_date:
            raise ValueError("end_date must be on or after start_date")
        return self


class AssignmentUpdate(BaseModel):
    type: AssignmentType | None = None
    allocation_pct: int | None = Field(default=None, ge=0, le=100)
    shift_start: dt.time | None = None
    shift_end: dt.time | None = None
    start_date: dt.date | None = None
    end_date: dt.date | None = None


class AssignmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    employee_id: int
    process_id: int
    type: AssignmentType
    allocation_pct: int
    shift_start: dt.time | None
    shift_end: dt.time | None
    start_date: dt.date
    end_date: dt.date | None


class HolidayCreate(BaseModel):
    date: dt.date
    name: str = Field(min_length=1, max_length=120)
    region: str | None = None


class HolidayOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    date: dt.date
    name: str
    region: str | None


class LeaveCreate(BaseModel):
    employee_id: int
    start_date: dt.date
    end_date: dt.date
    type: LeaveType
    status: LeaveStatus = LeaveStatus.PENDING
    reason: str | None = None

    @model_validator(mode="after")
    def validate_dates(self):
        if self.end_date < self.start_date:
            raise ValueError("end_date must be on or after start_date")
        return self


class LeaveUpdate(BaseModel):
    start_date: dt.date | None = None
    end_date: dt.date | None = None
    type: LeaveType | None = None
    status: LeaveStatus | None = None
    reason: str | None = None


class LeaveOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    employee_id: int
    start_date: dt.date
    end_date: dt.date
    type: LeaveType
    status: LeaveStatus
    reason: str | None


class SettingsUpdate(BaseModel):
    values: dict[str, Any]
