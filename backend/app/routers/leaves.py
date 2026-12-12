import datetime as dt

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.errors import AppError
from app.models.enums import LeaveStatus
from app.models.organization import Employee
from app.models.staffing import Leave
from app.schemas.master import LeaveCreate, LeaveOut, LeaveUpdate
from app.services.audit import require_approval_role, write_audit
from app.services.permissions import (
    ActorContext,
    get_actor_context,
    pod_employee_ids,
    require_employee_in_pod,
)

router = APIRouter(prefix="/leaves", tags=["leaves"])


@router.get("", response_model=list[LeaveOut])
def list_leaves(
    employee_id: int | None = Query(default=None),
    status_filter: LeaveStatus | None = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
    ctx: ActorContext = Depends(get_actor_context),
):
    stmt = select(Leave).order_by(Leave.start_date, Leave.id)
    if ctx.is_team_member:
        if ctx.employee_id is None:
            raise AppError("FORBIDDEN_ROLE", "Select a team member to view leaves.", 403)
        if employee_id is not None and employee_id != ctx.employee_id:
            raise AppError("FORBIDDEN_ROLE", "Team members can only view their own leaves.", 403)
        stmt = stmt.where(Leave.employee_id == ctx.employee_id)
    elif ctx.is_pod_lead:
        allowed_emps = pod_employee_ids(db, ctx.pod_id) if ctx.pod_id is not None else set()
        if employee_id is not None:
            if employee_id not in allowed_emps:
                raise AppError("FORBIDDEN_ROLE", "You can only view leaves for people in your team.", 403)
            stmt = stmt.where(Leave.employee_id == employee_id)
        else:
            stmt = stmt.where(Leave.employee_id.in_(allowed_emps or {-1}))
    elif employee_id is not None:
        stmt = stmt.where(Leave.employee_id == employee_id)

    if status_filter is not None:
        stmt = stmt.where(Leave.status == status_filter)
    return db.execute(stmt).scalars().all()


@router.post("", response_model=LeaveOut, status_code=status.HTTP_201_CREATED)
def create_leave(
    body: LeaveCreate,
    db: Session = Depends(get_db),
    ctx: ActorContext = Depends(get_actor_context),
):
    if not db.get(Employee, body.employee_id):
        raise AppError("EMPLOYEE_NOT_FOUND", f"Employee {body.employee_id} not found", 404)
    if ctx.is_team_member:
        if ctx.employee_id != body.employee_id:
            raise AppError("FORBIDDEN_ROLE", "Team members can only request leave for themselves.", 403)
        if body.status != LeaveStatus.PENDING:
            require_approval_role(ctx.role)
    elif ctx.is_pod_lead:
        require_employee_in_pod(
            db, ctx, body.employee_id, "You can only submit leave for people in your own team."
        )

    if body.status in {LeaveStatus.APPROVED, LeaveStatus.REJECTED}:
        require_approval_role(ctx.role)
    leave = Leave(**body.model_dump())
    db.add(leave)
    db.flush()
    write_audit(
        db,
        ctx.role,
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
    from app.services.autopilot_service import on_domain_change_event

    months: set[str] = set()
    cur = leave.start_date
    while cur <= leave.end_date:
        months.add(f"{cur.year:04d}-{cur.month:02d}")
        cur += dt.timedelta(days=1)
    dates = {
        leave.start_date + dt.timedelta(days=i)
        for i in range((leave.end_date - leave.start_date).days + 1)
    }
    on_domain_change_event(
        db,
        months,
        trigger_reason="leave request",
        actor=ctx.role,
        affected_employee_ids={leave.employee_id},
        affected_dates=dates,
    )
    return leave


class LeavePreviewBody(LeaveCreate):
    pass


@router.post("/preview")
def preview_leave_before_submit(
    body: LeavePreviewBody,
    db: Session = Depends(get_db),
    ctx: ActorContext = Depends(get_actor_context),
):
    if ctx.is_team_member and ctx.employee_id != body.employee_id:
        raise AppError("FORBIDDEN_ROLE", "Team members can only preview leave for themselves.", 403)
    if body.end_date < body.start_date:
        raise AppError("INVALID_DATES", "end_date must be on or after start_date", 400)
    from app.services.change_service import preview_leave_impact_draft

    return preview_leave_impact_draft(
        db,
        employee_id=body.employee_id,
        start_date=body.start_date,
        end_date=body.end_date,
        leave_type=body.type.value,
    )


@router.post("/{leave_id}/impact")
def get_leave_impact(
    leave_id: int,
    db: Session = Depends(get_db),
    ctx: ActorContext = Depends(get_actor_context),
):
    leave = db.get(Leave, leave_id)
    if not leave:
        raise AppError("LEAVE_NOT_FOUND", f"Leave {leave_id} not found", 404)
    require_employee_in_pod(
        db, ctx, leave.employee_id, "You do not have permission to view this leave impact."
    )
    from app.services.change_service import preview_leave_impact

    return preview_leave_impact(db, leave_id)


@router.patch("/{leave_id}", response_model=LeaveOut)
def update_leave(
    leave_id: int,
    body: LeaveUpdate,
    db: Session = Depends(get_db),
    ctx: ActorContext = Depends(get_actor_context),
):
    leave = db.get(Leave, leave_id)
    if not leave:
        raise AppError("LEAVE_NOT_FOUND", f"Leave {leave_id} not found", 404)

    updates = body.model_dump(exclude_unset=True)
    if ctx.is_team_member:
        if ctx.employee_id != leave.employee_id:
            raise AppError("FORBIDDEN_ROLE", "Team members can only update their own leaves.", 403)
        if updates.get("status") != LeaveStatus.CANCELLED or len(updates) > 1:
            require_approval_role(ctx.role)
    elif ctx.is_pod_lead:
        require_employee_in_pod(
            db, ctx, leave.employee_id, "You can only approve or manage leave for your own team."
        )

    new_start = updates.get("start_date", leave.start_date)
    new_end = updates.get("end_date", leave.end_date)
    if new_end < new_start:
        raise AppError("INVALID_DATES", "end_date must be on or after start_date", 400)
    if "status" in updates and updates["status"] in {LeaveStatus.APPROVED, LeaveStatus.REJECTED}:
        require_approval_role(ctx.role)
    old_status = leave.status.value
    for k, v in updates.items():
        setattr(leave, k, v)
    write_audit(
        db,
        ctx.role,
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
    from app.services.autopilot_service import on_domain_change_event

    months: set[str] = set()
    cur = leave.start_date
    while cur <= leave.end_date:
        months.add(f"{cur.year:04d}-{cur.month:02d}")
        cur += dt.timedelta(days=1)
    dates = {
        leave.start_date + dt.timedelta(days=i)
        for i in range((leave.end_date - leave.start_date).days + 1)
    }
    on_domain_change_event(
        db,
        months,
        trigger_reason="leave request",
        actor=ctx.role,
        affected_employee_ids={leave.employee_id},
        affected_dates=dates,
    )
    return leave
