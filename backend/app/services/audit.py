from datetime import datetime, timezone
from typing import Any

from fastapi import Header
from sqlalchemy.orm import Session

from app.errors import AppError
from app.models.roster import AuditLog
from app.services.permissions import ROLE_ALIASES, ROLE_OPS_MANAGER, ROLE_POD_LEAD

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
    "automation_level": 2,
    "auto_build_days_before_month": 10,
}


def get_actor_role(x_role: str | None = Header(default="OPS_MANAGER", alias="X-Role")) -> str:
    """Read normalized X-Role header (default OPS_MANAGER)."""
    raw = (x_role or "OPS_MANAGER").strip().upper()
    return ROLE_ALIASES.get(raw, raw)


def require_approval_role(role: str) -> None:
    normalized = ROLE_ALIASES.get(role.upper(), role.upper())
    if normalized not in {ROLE_OPS_MANAGER, ROLE_POD_LEAD}:
        raise AppError(
            code="FORBIDDEN_ROLE",
            message="Only Team Leads or Operations Managers can approve requests.",
            status_code=403,
            details={"role": role, "allowed": [ROLE_OPS_MANAGER, ROLE_POD_LEAD]},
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
