import datetime as dt

from pydantic import BaseModel, Field


class CellEditItem(BaseModel):
    employee_id: int
    date: dt.date
    status: str  # WORK or WEEKLY_OFF
    call_in: bool = False
    note: str | None = None
    backup_process_ids: list[int] | None = None


class EntriesEditRequest(BaseModel):
    expected_revision: int | None = None
    edits: list[CellEditItem] = Field(min_length=1)


class LockCellItem(BaseModel):
    employee_id: int
    date: dt.date


class LockCellsRequest(BaseModel):
    cells: list[LockCellItem] = Field(min_length=1)
    locked: bool = True


class AcknowledgeIssueRequest(BaseModel):
    reason: str | None = None


class AcknowledgeGroupRequest(BaseModel):
    issue_ids: list[int] = Field(min_length=1)
    reason: str | None = None
