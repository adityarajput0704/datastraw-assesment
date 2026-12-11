from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.errors import AppError
from app.models.roster import AuditLog, RosterPlan
from app.schemas.changes import (
    ImpactRequest,
    RepairApplyRequest,
    RepairRequest,
    SuggestionApplyRequest,
)
from app.services.audit import get_actor_role
from app.services.change_service import (
    analyze_impact,
    apply_repair,
    apply_suggestion,
    export_plan_csv,
    get_issue_suggestions,
    recheck_plan,
    revise_plan,
    run_repair_preview,
)

router = APIRouter(tags=["changes-and-audit"])


@router.get("/issues/{issue_id}/suggestions")
def list_suggestions_for_issue(issue_id: int, db: Session = Depends(get_db)):
    return get_issue_suggestions(db, issue_id)


@router.post("/plans/{plan_id}/suggestions/apply")
def apply_issue_suggestion(
    plan_id: int,
    body: SuggestionApplyRequest,
    db: Session = Depends(get_db),
    actor: str = Depends(get_actor_role),
):
    plan = db.get(RosterPlan, plan_id)
    if not plan:
        raise AppError("PLAN_NOT_FOUND", f"Plan {plan_id} not found", 404)
    return apply_suggestion(
        db, plan, body.issue_id, body.suggestion_id, body.reason, actor
    )


@router.post("/plans/{plan_id}/impact")
def preview_impact(
    plan_id: int,
    body: ImpactRequest,
    db: Session = Depends(get_db),
):
    plan = db.get(RosterPlan, plan_id)
    if not plan:
        raise AppError("PLAN_NOT_FOUND", f"Plan {plan_id} not found", 404)
    return analyze_impact(db, plan, body.model_dump())


@router.post("/plans/{plan_id}/recheck")
def recheck_stale_plan(
    plan_id: int,
    db: Session = Depends(get_db),
    actor: str = Depends(get_actor_role),
):
    plan = db.get(RosterPlan, plan_id)
    if not plan:
        raise AppError("PLAN_NOT_FOUND", f"Plan {plan_id} not found", 404)
    return recheck_plan(db, plan, actor)


@router.post("/plans/{plan_id}/revise")
def create_revised_draft(
    plan_id: int,
    db: Session = Depends(get_db),
    actor: str = Depends(get_actor_role),
):
    plan = db.get(RosterPlan, plan_id)
    if not plan:
        raise AppError("PLAN_NOT_FOUND", f"Plan {plan_id} not found", 404)
    return revise_plan(db, plan, actor)


@router.post("/plans/{plan_id}/repair")
def preview_repair(
    plan_id: int,
    body: RepairRequest,
    db: Session = Depends(get_db),
):
    plan = db.get(RosterPlan, plan_id)
    if not plan:
        raise AppError("PLAN_NOT_FOUND", f"Plan {plan_id} not found", 404)
    return run_repair_preview(db, plan, body.employee_ids, body.dates)


@router.post("/plans/{plan_id}/repair/apply")
def commit_repair(
    plan_id: int,
    body: RepairApplyRequest,
    db: Session = Depends(get_db),
    actor: str = Depends(get_actor_role),
):
    plan = db.get(RosterPlan, plan_id)
    if not plan:
        raise AppError("PLAN_NOT_FOUND", f"Plan {plan_id} not found", 404)
    return apply_repair(db, plan, body.proposed_entries, body.proposed_coverage, actor)


@router.get("/plans/{plan_id}/export")
def export_roster(
    plan_id: int,
    format: str = Query(default="csv"),
    db: Session = Depends(get_db),
):
    if format.lower() != "csv":
        raise AppError("UNSUPPORTED_FORMAT", "Only format=csv is supported in Version 1", 400)
    plan = db.get(RosterPlan, plan_id)
    if not plan:
        raise AppError("PLAN_NOT_FOUND", f"Plan {plan_id} not found", 404)
    csv_text = export_plan_csv(db, plan)
    return Response(
        content=csv_text,
        media_type="text/csv",
        headers={
            "Content-Disposition": f'attachment; filename="roster-{plan.month}-v{plan.version}.csv"'
        },
    )


@router.get("/audit")
def list_audit_logs(
    plan_id: int | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
):
    stmt = select(AuditLog).order_by(AuditLog.ts.desc(), AuditLog.id.desc()).limit(limit)
    if plan_id is not None:
        stmt = stmt.where(AuditLog.plan_id == plan_id)
    rows = db.execute(stmt).scalars().all()
    return [
        {
            "id": r.id,
            "plan_id": r.plan_id,
            "actor": r.actor,
            "action": r.action,
            "payload": r.payload,
            "ts": r.ts,
        }
        for r in rows
    ]
