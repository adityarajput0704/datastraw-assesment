from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.errors import AppError
from app.models.organization import Employee, Pod
from app.models.staffing import CompOffLedger
from app.schemas.master import EmployeeCreate, EmployeeOut, EmployeeUpdate
from app.services.audit import write_audit
from app.services.permissions import (
    ActorContext,
    get_actor_context,
    require_employee_in_pod,
    require_ops_manager,
)

router = APIRouter(prefix="/employees", tags=["employees"])


@router.get("", response_model=list[EmployeeOut])
def list_employees(
    pod_id: int | None = Query(default=None),
    active_only: bool = Query(default=False),
    db: Session = Depends(get_db),
):
    stmt = select(Employee).order_by(Employee.id)
    if pod_id is not None:
        stmt = stmt.where(Employee.pod_id == pod_id)
    if active_only:
        stmt = stmt.where(Employee.active.is_(True))
    return db.execute(stmt).scalars().all()


@router.post("", response_model=EmployeeOut, status_code=status.HTTP_201_CREATED)
def create_employee(
    body: EmployeeCreate,
    db: Session = Depends(get_db),
    ctx: ActorContext = Depends(get_actor_context),
):
    require_ops_manager(ctx, "Only the Operations Manager can add or edit staff.")
    if not db.get(Pod, body.pod_id):
        raise AppError("POD_NOT_FOUND", f"Pod {body.pod_id} not found", status_code=404)
    existing = db.execute(select(Employee).where(Employee.code == body.code)).scalar_one_or_none()
    if existing:
        raise AppError("DUPLICATE_EMPLOYEE", f"Employee code '{body.code}' exists", status_code=409)
    emp = Employee(**body.model_dump())
    db.add(emp)
    db.flush()
    write_audit(db, ctx.role, "employee.create", {"id": emp.id, "code": emp.code})
    db.commit()
    db.refresh(emp)
    from app.models.roster import RosterPlan
    from app.models.enums import PlanStatus
    from app.services.autopilot_service import on_domain_change_event

    draft_months = [
        m for m in db.execute(select(RosterPlan.month).where(RosterPlan.status == PlanStatus.DRAFT).distinct()).scalars().all()
    ]
    if draft_months:
        on_domain_change_event(db, draft_months, trigger_reason="team member updated", actor=ctx.role, affected_employee_ids={emp.id})
    return emp


@router.patch("/{employee_id}", response_model=EmployeeOut)
def update_employee(
    employee_id: int,
    body: EmployeeUpdate,
    db: Session = Depends(get_db),
    ctx: ActorContext = Depends(get_actor_context),
):
    require_ops_manager(ctx, "Only the Operations Manager can add or edit staff.")
    emp = db.get(Employee, employee_id)
    if not emp:
        raise AppError("EMPLOYEE_NOT_FOUND", f"Employee {employee_id} not found", status_code=404)
    updates = body.model_dump(exclude_unset=True)
    new_joined = updates.get("joined_on", emp.joined_on)
    new_left = updates.get("left_on", emp.left_on)
    if new_joined and new_left and new_left < new_joined:
        raise AppError("INVALID_DATES", "left_on must be on or after joined_on", status_code=400)
    for k, v in updates.items():
        setattr(emp, k, v)
    write_audit(
        db,
        ctx.role,
        "employee.update",
        {"id": emp.id, "fields": list(updates.keys())},
    )
    db.commit()
    db.refresh(emp)
    from app.models.roster import RosterPlan
    from app.models.enums import PlanStatus
    from app.services.autopilot_service import on_domain_change_event

    draft_months = [
        m for m in db.execute(select(RosterPlan.month).where(RosterPlan.status == PlanStatus.DRAFT).distinct()).scalars().all()
    ]
    if draft_months:
        on_domain_change_event(db, draft_months, trigger_reason="team member updated", actor=ctx.role, affected_employee_ids={emp.id})
    return emp


@router.delete("/{employee_id}", response_model=EmployeeOut)
def soft_delete_employee(
    employee_id: int,
    db: Session = Depends(get_db),
    ctx: ActorContext = Depends(get_actor_context),
):
    require_ops_manager(ctx, "Only the Operations Manager can deactivate staff.")
    emp = db.get(Employee, employee_id)
    if not emp:
        raise AppError("EMPLOYEE_NOT_FOUND", f"Employee {employee_id} not found", status_code=404)
    emp.active = False
    write_audit(db, ctx.role, "employee.deactivate", {"id": employee_id})
    db.commit()
    db.refresh(emp)
    from app.models.roster import RosterPlan
    from app.models.enums import PlanStatus
    from app.services.autopilot_service import on_domain_change_event

    draft_months = [
        m for m in db.execute(select(RosterPlan.month).where(RosterPlan.status == PlanStatus.DRAFT).distinct()).scalars().all()
    ]
    if draft_months:
        on_domain_change_event(db, draft_months, trigger_reason="team member updated", actor=ctx.role, affected_employee_ids={emp.id})
    return emp


@router.get("/{employee_id}/comp-off-balance")
def get_comp_off_balance(
    employee_id: int,
    db: Session = Depends(get_db),
    ctx: ActorContext = Depends(get_actor_context),
):
    emp = db.get(Employee, employee_id)
    if not emp:
        raise AppError("EMPLOYEE_NOT_FOUND", f"Employee {employee_id} not found", status_code=404)
    require_employee_in_pod(
        db,
        ctx,
        employee_id,
        "You can only view comp-off balances within your allowed scope.",
    )
    balance = db.execute(
        select(func.coalesce(func.sum(CompOffLedger.delta), 0)).where(
            CompOffLedger.employee_id == employee_id
        )
    ).scalar_one()
    return {"employee_id": employee_id, "balance": int(balance)}
