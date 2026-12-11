import datetime as dt
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import JobStatus, PlanStatus


class PlanGenerateRequest(BaseModel):
    month: str = Field(pattern=r"^\d{4}-\d{2}$")
    name: str | None = None
    options: dict[str, Any] = Field(default_factory=dict)


class SolverJobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    plan_id: int | None
    month: str
    status: JobStatus
    params: dict[str, Any]
    result: dict[str, Any] | None
    error: str | None
    created_at: dt.datetime
    started_at: dt.datetime | None
    finished_at: dt.datetime | None


class PlanSummaryOut(BaseModel):
    id: int
    month: str
    version: int
    revision: int = 1
    name: str
    status: PlanStatus
    parent_plan_id: int | None
    input_hash: str
    is_stale: bool
    solver_stats: dict[str, Any] | None
    created_at: dt.datetime
    published_at: dt.datetime | None
    blocker_count: int = 0
    warning_count: int = 0
    info_count: int = 0
    open_blocker_count: int = 0
