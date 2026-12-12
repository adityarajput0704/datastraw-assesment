from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.errors import AppError
from app.models.organization import Employee, Process
from app.models.staffing import Assignment
from app.schemas.master import AssignmentCreate, AssignmentOut, AssignmentUpdate
from app.services.audit import write_audit
from app.services.permissions import ActorContext, get_actor_context, require_ops_manager

router = APIRouter(prefix="/assignments", tags=["assignments"])


@router.get("", response_model=list[AssignmentOut])
def list_assignments(
    employee_id: int | None = Query(default=None),
    process_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
):
    stmt = select(Assignment).order_by(Assignment.id)
    if employee_id is not None:
        stmt = stmt.where(Assignment.employee_id == employee_id)
    if process_id is not None:
        stmt = stmt.where(Assignment.process_id == process_id)
    return db.execute(stmt).scalars().all()


@router.post("", response_model=AssignmentOut, status_code=status.HTTP_201_CREATED)
def create_assignment(
    body: AssignmentCreate,
    db: Session = Depends(get_db),
    ctx: ActorContext = Depends(get_actor_context),
):
    require_ops_manager(ctx, "Only the Operations Manager can change staff assignments.")
    if not db.get(Employee, body.employee_id):
        raise AppError("EMPLOYEE_NOT_FOUND", f"Employee {body.employee_id} not found", 404)
    if not db.get(Process, body.process_id):
        raise AppError("PROCESS_NOT_FOUND", f"Process {body.process_id} not found", 404)
    asgn = Assignment(**body.model_dump())
    db.add(asgn)
    db.flush()
    write_audit(
        db,
        ctx.role,
        "assignment.create",
        {
            "id": asgn.id,
            "employee_id": asgn.employee_id,
            "process_id": asgn.process_id,
            "type": asgn.type.value,
        },
    )
    db.commit()
    db.refresh(asgn)
    from app.models.roster import RosterPlan
    from app.models.enums import PlanStatus
    from app.services.autopilot_service import on_domain_change_event

    draft_months = [
        m for m in db.execute(select(RosterPlan.month).where(RosterPlan.status == PlanStatus.DRAFT).distinct()).scalars().all()
    ]
    if draft_months:
        on_domain_change_event(db, draft_months, trigger_reason="assignment added", actor=ctx.role, affected_employee_ids={asgn.employee_id})
    return asgn


@router.patch("/{assignment_id}", response_model=AssignmentOut)
def update_assignment(
    assignment_id: int,
    body: AssignmentUpdate,
    db: Session = Depends(get_db),
    ctx: ActorContext = Depends(get_actor_context),
):
    require_ops_manager(ctx, "Only the Operations Manager can change staff assignments.")
    asgn = db.get(Assignment, assignment_id)
    if not asgn:
        raise AppError("ASSIGNMENT_NOT_FOUND", f"Assignment {assignment_id} not found", 404)
    updates = body.model_dump(exclude_unset=True)
    new_start = updates.get("start_date", asgn.start_date)
    new_end = updates.get("end_date", asgn.end_date)
    if new_end and new_end < new_start:
        raise AppError("INVALID_DATES", "end_date must be on or after start_date", 400)
    for k, v in updates.items():
        setattr(asgn, k, v)
    write_audit(
        db,
        ctx.role,
        "assignment.update",
        {"id": asgn.id, "fields": list(updates.keys())},
    )
    db.commit()
    db.refresh(asgn)
    from app.models.roster import RosterPlan
    from app.models.enums import PlanStatus
    from app.services.autopilot_service import on_domain_change_event

    draft_months = [
        m for m in db.execute(select(RosterPlan.month).where(RosterPlan.status == PlanStatus.DRAFT).distinct()).scalars().all()
    ]
    if draft_months:
        on_domain_change_event(db, draft_months, trigger_reason="assignment added", actor=ctx.role, affected_employee_ids={asgn.employee_id})
    return asgn


def _unstaffed_after_delete(db: Session, asgn: Assignment) -> list[dict]:
    remaining = (
        db.execute(
            select(Assignment).where(
                Assignment.process_id == asgn.process_id,
                Assignment.id != asgn.id,
            )
        )
        .scalars()
        .all()
    )
    if not remaining:
        proc = db.get(Process, asgn.process_id)
        if proc and proc.active:
            return [{"process_id": proc.id, "process_name": proc.name}]
    return []


@router.delete("/{assignment_id}")
def delete_assignment(
    assignment_id: int,
    dry_run: bool = Query(default=False),
    db: Session = Depends(get_db),
    ctx: ActorContext = Depends(get_actor_context),
):
    require_ops_manager(ctx, "Only the Operations Manager can remove staff assignments.")
    asgn = db.get(Assignment, assignment_id)
    if not asgn:
        raise AppError("ASSIGNMENT_NOT_FOUND", f"Assignment {assignment_id} not found", 404)
    unstaffed = _unstaffed_after_delete(db, asgn)
    if dry_run:
        return {"deleted": False, "id": assignment_id, "unstaffed_processes": unstaffed}
    db.delete(asgn)
    write_audit(
        db,
        ctx.role,
        "assignment.delete",
        {"id": assignment_id, "unstaffed_processes": unstaffed},
    )
    db.commit()
    return {"deleted": True, "id": assignment_id, "unstaffed_processes": unstaffed}
