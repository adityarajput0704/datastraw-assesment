"""Role and scope permission enforcement for OPS_MANAGER, POD_LEAD, and TEAM_MEMBER."""

from dataclasses import dataclass

from fastapi import Depends, Header
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.errors import AppError
from app.models.organization import Brand, Employee, Process

ROLE_TEAM_MEMBER = "TEAM_MEMBER"
ROLE_POD_LEAD = "POD_LEAD"
ROLE_OPS_MANAGER = "OPS_MANAGER"

ROLE_ALIASES = {
    "OPS_MANAGER": ROLE_OPS_MANAGER,
    "MANAGER": ROLE_OPS_MANAGER,
    "POD_LEAD": ROLE_POD_LEAD,
    "TEAM_MEMBER": ROLE_TEAM_MEMBER,
    "AGENT": ROLE_TEAM_MEMBER,
}


@dataclass(frozen=True)
class ActorContext:
    role: str
    employee_id: int | None = None
    pod_id: int | None = None

    @property
    def is_ops_manager(self) -> bool:
        return self.role == ROLE_OPS_MANAGER

    @property
    def is_pod_lead(self) -> bool:
        return self.role == ROLE_POD_LEAD

    @property
    def is_team_member(self) -> bool:
        return self.role == ROLE_TEAM_MEMBER


def _parse_int_header(raw: str | None) -> int | None:
    if raw is None or raw.strip() == "":
        return None
    try:
        return int(raw.strip())
    except ValueError:
        return None


def get_actor_context(
    x_role: str | None = Header(default="OPS_MANAGER", alias="X-Role"),
    x_employee_id: str | None = Header(default=None, alias="X-Employee-Id"),
    x_pod_id: str | None = Header(default=None, alias="X-Pod-Id"),
    db: Session = Depends(get_db),
) -> ActorContext:
    """Resolve active role and optional employee/pod scope from request headers."""
    raw_role = (x_role or "OPS_MANAGER").strip().upper()
    role = ROLE_ALIASES.get(raw_role)
    if not role:
        raise AppError(
            code="FORBIDDEN_ROLE",
            message=f"Unknown role '{raw_role}'.",
            status_code=403,
            details={"role": raw_role},
        )

    emp_id = _parse_int_header(x_employee_id)
    pod_id = _parse_int_header(x_pod_id)

    if emp_id is not None and pod_id is None:
        emp = db.get(Employee, emp_id)
        if emp is not None:
            pod_id = emp.pod_id

    if role == ROLE_POD_LEAD and pod_id is None and emp_id is None:
        raise AppError(
            code="FORBIDDEN_ROLE",
            message="Select a team lead or team before viewing as Team Lead.",
            status_code=403,
        )

    return ActorContext(role=role, employee_id=emp_id, pod_id=pod_id)


def require_ops_manager(
    ctx: ActorContext,
    message: str = "Only the Operations Manager can perform this action.",
) -> None:
    if not ctx.is_ops_manager:
        raise AppError(
            code="FORBIDDEN_ROLE",
            message=message,
            status_code=403,
            details={"role": ctx.role, "allowed": [ROLE_OPS_MANAGER]},
        )


def require_not_team_member(
    ctx: ActorContext,
    message: str = "Team members do not have permission for this action.",
) -> None:
    if ctx.is_team_member:
        raise AppError(
            code="FORBIDDEN_ROLE",
            message=message,
            status_code=403,
            details={"role": ctx.role, "allowed": [ROLE_OPS_MANAGER, ROLE_POD_LEAD]},
        )


def employee_pod_id(db: Session, employee_id: int) -> int | None:
    emp = db.get(Employee, employee_id)
    return emp.pod_id if emp else None


def brand_pod_id(db: Session, brand_id: int) -> int | None:
    brand = db.get(Brand, brand_id)
    return brand.pod_id if brand else None


def process_pod_id(db: Session, process_id: int) -> int | None:
    proc = db.get(Process, process_id)
    if not proc:
        return None
    return brand_pod_id(db, proc.brand_id)


def require_employee_in_pod(
    db: Session,
    ctx: ActorContext,
    employee_id: int,
    message: str = "You can only manage people in your own team.",
) -> None:
    if ctx.is_ops_manager:
        return
    if ctx.is_team_member:
        if ctx.employee_id != employee_id:
            raise AppError(code="FORBIDDEN_ROLE", message=message, status_code=403)
        return
    target_pod = employee_pod_id(db, employee_id)
    if target_pod is not None and ctx.pod_id != target_pod:
        raise AppError(
            code="FORBIDDEN_ROLE",
            message=message,
            status_code=403,
            details={"role": ctx.role, "pod_id": ctx.pod_id, "target_pod_id": target_pod},
        )


def require_pod_access(
    ctx: ActorContext,
    pod_id: int | None,
    message: str = "You can only access your own team.",
) -> None:
    if ctx.is_ops_manager:
        return
    if ctx.is_team_member:
        raise AppError(code="FORBIDDEN_ROLE", message=message, status_code=403)
    if pod_id is not None and ctx.pod_id != pod_id:
        raise AppError(
            code="FORBIDDEN_ROLE",
            message=message,
            status_code=403,
            details={"role": ctx.role, "pod_id": ctx.pod_id, "target_pod_id": pod_id},
        )


def pod_brand_ids(db: Session, pod_id: int) -> set[int]:
    return set(
        db.execute(select(Brand.id).where(Brand.pod_id == pod_id)).scalars().all()
    )


def pod_employee_ids(db: Session, pod_id: int) -> set[int]:
    return set(
        db.execute(select(Employee.id).where(Employee.pod_id == pod_id)).scalars().all()
    )
