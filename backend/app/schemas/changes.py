import datetime as dt
from typing import Any

from pydantic import BaseModel, Field


class ImpactRequest(BaseModel):
    type: str = "leave"  # "leave" or "coverage_rule"
    leave_id: int | None = None
    employee_id: int | None = None
    start_date: dt.date | None = None
    end_date: dt.date | None = None
    leave_type: str = "PLANNED_LEAVE"
    process_id: int | None = None
    weekday: int | None = None
    date: dt.date | None = None
    min_staff: int | None = None


class SuggestionApplyRequest(BaseModel):
    issue_id: int
    suggestion_id: str
    reason: str | None = None


class RepairRequest(BaseModel):
    employee_ids: list[int] = Field(default_factory=list)
    dates: list[dt.date] = Field(default_factory=list)


class RepairApplyRequest(BaseModel):
    proposed_entries: list[dict[str, Any]]
    proposed_coverage: list[dict[str, Any]]
