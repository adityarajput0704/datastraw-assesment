from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.errors import AppError
from app.models.organization import Employee, Pod
from app.models.staffing import CompOffLedger
from app.schemas.master import EmployeeCreate, EmployeeOut, EmployeeUpdate
from app.services.audit import get_actor_role, write_audit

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
    actor: str = Depends(get_actor_role),
):
    if not db.get(Pod, body.pod_id):
        raise AppError("POD_NOT_FOUND", f"Pod {body.pod_id} not found", status_code=404)
    existing = db.execute(select(Employee).where(Employee.code == body.code)).scalar_one_or_none()
    if existing:
        raise AppError("DUPLICATE_EMPLOYEE", f"Employee code '{body.code}' exists", status_code=409)
    emp = Employee(**body.model_dump())
    db.add(emp)
    db.flush()
    write_audit(db, actor, "employee.create", {"id": emp.id, "code": emp.code})
    db.commit()
    db.refresh(emp)
    return emp


@router.patch("/{employee_id}", response_model=EmployeeOut)
def update_employee(
    employee_id: int,
    body: EmployeeUpdate,
    db: Session = Depends(get_db),
    actor: str = Depends(get_actor_role),
):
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
        actor,
        "employee.update",
        {"id": emp.id, "fields": list(updates.keys())},
    )
    db.commit()
    db.refresh(emp)
    return emp


@router.delete("/{employee_id}", response_model=EmployeeOut)
def soft_delete_employee(
    employee_id: int,
    db: Session = Depends(get_db),
    actor: str = Depends(get_actor_role),
):
    emp = db.get(Employee, employee_id)
    if not emp:
        raise AppError("EMPLOYEE_NOT_FOUND", f"Employee {employee_id} not found", status_code=404)
    emp.active = False
    write_audit(db, actor, "employee.deactivate", {"id": employee_id})
    db.commit()
    db.refresh(emp)
    return emp


@router.get("/{employee_id}/comp-off-balance")
def get_comp_off_balance(employee_id: int, db: Session = Depends(get_db)):
    emp = db.get(Employee, employee_id)
    if not emp:
        raise AppError("EMPLOYEE_NOT_FOUND", f"Employee {employee_id} not found", status_code=404)
    balance = db.execute(
        select(func.coalesce(func.sum(CompOffLedger.delta), 0)).where(
            CompOffLedger.employee_id == employee_id
        )
    ).scalar_one()
    return {"employee_id": employee_id, "balance": int(balance)}
