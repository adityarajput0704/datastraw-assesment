from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.errors import AppError
from app.models.enums import LeaveStatus
from app.models.organization import Employee
from app.models.staffing import Leave
from app.schemas.master import LeaveCreate, LeaveOut, LeaveUpdate
from app.services.audit import get_actor_role, require_approval_role, write_audit

router = APIRouter(prefix="/leaves", tags=["leaves"])


@router.get("", response_model=list[LeaveOut])
def list_leaves(
    employee_id: int | None = Query(default=None),
    status_filter: LeaveStatus | None = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
):
    stmt = select(Leave).order_by(Leave.start_date, Leave.id)
    if employee_id is not None:
        stmt = stmt.where(Leave.employee_id == employee_id)
    if status_filter is not None:
        stmt = stmt.where(Leave.status == status_filter)
    return db.execute(stmt).scalars().all()


@router.post("", response_model=LeaveOut, status_code=status.HTTP_201_CREATED)
def create_leave(
    body: LeaveCreate,
    db: Session = Depends(get_db),
    actor: str = Depends(get_actor_role),
):
    if not db.get(Employee, body.employee_id):
        raise AppError("EMPLOYEE_NOT_FOUND", f"Employee {body.employee_id} not found", 404)
    if body.status in {LeaveStatus.APPROVED, LeaveStatus.REJECTED}:
        require_approval_role(actor)
    leave = Leave(**body.model_dump())
    db.add(leave)
    db.flush()
    write_audit(
        db,
        actor,
        "leave.create",
        {
            "id": leave.id,
            "employee_id": leave.employee_id,
            "start_date": leave.start_date.isoformat(),
            "end_date": leave.end_date.isoformat(),
            "status": leave.status.value,
        },
    )
    db.commit()
    db.refresh(leave)
    return leave


@router.post("/{leave_id}/impact")
def get_leave_impact(leave_id: int, db: Session = Depends(get_db)):
    from app.services.change_service import preview_leave_impact

    return preview_leave_impact(db, leave_id)


@router.patch("/{leave_id}", response_model=LeaveOut)
def update_leave(
    leave_id: int,
    body: LeaveUpdate,
    db: Session = Depends(get_db),
    actor: str = Depends(get_actor_role),
):
    leave = db.get(Leave, leave_id)
    if not leave:
        raise AppError("LEAVE_NOT_FOUND", f"Leave {leave_id} not found", 404)
    updates = body.model_dump(exclude_unset=True)
    new_start = updates.get("start_date", leave.start_date)
    new_end = updates.get("end_date", leave.end_date)
    if new_end < new_start:
        raise AppError("INVALID_DATES", "end_date must be on or after start_date", 400)
    if "status" in updates and updates["status"] in {LeaveStatus.APPROVED, LeaveStatus.REJECTED}:
        require_approval_role(actor)
    old_status = leave.status.value
    for k, v in updates.items():
        setattr(leave, k, v)
    write_audit(
        db,
        actor,
        "leave.update",
        {
            "id": leave.id,
            "employee_id": leave.employee_id,
            "old_status": old_status,
            "new_status": leave.status.value,
        },
    )
    db.commit()
    db.refresh(leave)
    return leave


@router.post("/{leave_id}/impact")
def get_leave_impact(leave_id: int, db: Session = Depends(get_db)):
    from app.services.change_service import preview_leave_impact

    return preview_leave_impact(db, leave_id)
