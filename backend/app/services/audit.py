from datetime import datetime, timezone
from typing import Any

from fastapi import Header
from sqlalchemy.orm import Session

from app.errors import AppError
from app.models.roster import AuditLog

DEFAULT_SETTINGS: dict[str, Any] = {
    "weekly_off_count": 1,
    "max_consecutive_days": 6,
    "rest_vs_coverage": "PROTECT_REST",
    "enforce_pending_leaves": False,
    "holiday_work_credit": 1,
    "callin_comp_off_days": 14,
    "max_backup_concurrency": 1,
    "week_start": "Monday",
    "solver_time_limit_seconds": 20,
    "solver_random_seed": 42,
    "solver_workers": 1,
}


def get_actor_role(x_role: str | None = Header(default="MANAGER", alias="X-Role")) -> str:
    """Read lightweight X-Role header (default MANAGER in Version 1)."""
    return (x_role or "MANAGER").upper()


def require_approval_role(role: str) -> None:
    if role not in {"MANAGER", "POD_LEAD"}:
        raise AppError(
            code="FORBIDDEN_ROLE",
            message=f"Role {role} is not allowed to perform approval actions",
            status_code=403,
            details={"role": role, "allowed": ["MANAGER", "POD_LEAD"]},
        )


def write_audit(
    db: Session,
    actor: str,
    action: str,
    payload: dict[str, Any] | None = None,
    plan_id: int | None = None,
) -> AuditLog:
    entry = AuditLog(
        plan_id=plan_id,
        actor=actor,
        action=action,
        payload=payload or {},
        ts=datetime.now(timezone.utc),
    )
    db.add(entry)
    return entry
