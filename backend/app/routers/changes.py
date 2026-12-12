from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.errors import AppError
from app.models.roster import AuditLog, Issue, RosterPlan
from app.schemas.changes import (
    ImpactRequest,
    RepairApplyRequest,
    RepairRequest,
    SuggestionApplyRequest,
)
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
from app.services.permissions import (
    ActorContext,
    brand_pod_id,
    employee_pod_id,
    get_actor_context,
    process_pod_id,
    require_employee_in_pod,
    require_not_team_member,
    require_ops_manager,
    require_pod_access,
)

router = APIRouter(tags=["changes-and-audit"])


def _issue_pod_id(db: Session, issue: Issue) -> int | None:
    if issue.employee_id is not None:
        return employee_pod_id(db, issue.employee_id)
    if issue.brand_id is not None:
        return brand_pod_id(db, issue.brand_id)
    if issue.process_id is not None:
        return process_pod_id(db, issue.process_id)
    return None


@router.get("/issues/{issue_id}/suggestions")
def list_suggestions_for_issue(
    issue_id: int,
    db: Session = Depends(get_db),
    ctx: ActorContext = Depends(get_actor_context),
):
    require_not_team_member(ctx, "Team members cannot view schedule fix options.")
    iss = db.get(Issue, issue_id)
    if not iss:
        raise AppError("ISSUE_NOT_FOUND", f"Issue {issue_id} not found", 404)
    if ctx.is_pod_lead:
        require_pod_access(ctx, _issue_pod_id(db, iss), "You can only view fixes for your own team.")
    return get_issue_suggestions(db, issue_id)


@router.post("/plans/{plan_id}/suggestions/apply")
def apply_issue_suggestion(
    plan_id: int,
    body: SuggestionApplyRequest,
    db: Session = Depends(get_db),
    ctx: ActorContext = Depends(get_actor_context),
):
    require_not_team_member(ctx, "Team members cannot apply schedule fixes.")
    if body.suggestion_id == "accept_risk":
        require_ops_manager(ctx, "Only the Operations Manager can accept an unfixed risk.")
    plan = db.get(RosterPlan, plan_id)
    if not plan:
        raise AppError("PLAN_NOT_FOUND", f"Plan {plan_id} not found", 404)
    iss = db.get(Issue, body.issue_id)
    if iss and ctx.is_pod_lead:
        require_pod_access(ctx, _issue_pod_id(db, iss), "You can only fix problems in your own team.")
    return apply_suggestion(
        db, plan, body.issue_id, body.suggestion_id, body.reason, ctx.role
    )


@router.post("/plans/{plan_id}/impact")
def preview_impact(
    plan_id: int,
    body: ImpactRequest,
    db: Session = Depends(get_db),
    ctx: ActorContext = Depends(get_actor_context),
):
    require_not_team_member(ctx, "Team members cannot preview full plan impact here.")
    plan = db.get(RosterPlan, plan_id)
    if not plan:
        raise AppError("PLAN_NOT_FOUND", f"Plan {plan_id} not found", 404)
    return analyze_impact(db, plan, body.model_dump())


@router.post("/plans/{plan_id}/recheck")
def recheck_stale_plan(
    plan_id: int,
    db: Session = Depends(get_db),
    ctx: ActorContext = Depends(get_actor_context),
):
    require_not_team_member(ctx, "Team members cannot re-check schedules.")
    plan = db.get(RosterPlan, plan_id)
    if not plan:
        raise AppError("PLAN_NOT_FOUND", f"Plan {plan_id} not found", 404)
    return recheck_plan(db, plan, ctx.role)


@router.post("/plans/{plan_id}/revise")
def create_revised_draft(
    plan_id: int,
    db: Session = Depends(get_db),
    ctx: ActorContext = Depends(get_actor_context),
):
    require_ops_manager(ctx, "Only the Operations Manager can start a revised draft.")
    plan = db.get(RosterPlan, plan_id)
    if not plan:
        raise AppError("PLAN_NOT_FOUND", f"Plan {plan_id} not found", 404)
    return revise_plan(db, plan, ctx.role)


@router.post("/plans/{plan_id}/repair")
def preview_repair(
    plan_id: int,
    body: RepairRequest,
    db: Session = Depends(get_db),
    ctx: ActorContext = Depends(get_actor_context),
):
    require_not_team_member(ctx, "Team members cannot run nearby shift repairs.")
    plan = db.get(RosterPlan, plan_id)
    if not plan:
        raise AppError("PLAN_NOT_FOUND", f"Plan {plan_id} not found", 404)
    if ctx.is_pod_lead:
        for eid in body.employee_ids:
            require_employee_in_pod(db, ctx, eid, "You can only repair shifts in your own team.")
    return run_repair_preview(db, plan, body.employee_ids, body.dates)


@router.post("/plans/{plan_id}/repair/apply")
def commit_repair(
    plan_id: int,
    body: RepairApplyRequest,
    db: Session = Depends(get_db),
    ctx: ActorContext = Depends(get_actor_context),
):
    require_not_team_member(ctx, "Team members cannot apply repaired shifts.")
    plan = db.get(RosterPlan, plan_id)
    if not plan:
        raise AppError("PLAN_NOT_FOUND", f"Plan {plan_id} not found", 404)
    if ctx.is_pod_lead:
        for entry in body.proposed_entries:
            eid = entry.get("employee_id")
            if eid is not None:
                require_employee_in_pod(db, ctx, int(eid), "You can only apply shift changes in your own team.")
    return apply_repair(db, plan, body.proposed_entries, body.proposed_coverage, ctx.role)


@router.get("/plans/{plan_id}/export")
def export_roster(
    plan_id: int,
    format: str = Query(default="csv"),
    db: Session = Depends(get_db),
    ctx: ActorContext = Depends(get_actor_context),
):
    require_not_team_member(ctx, "Team members cannot export team schedules.")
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
    ctx: ActorContext = Depends(get_actor_context),
):
    require_ops_manager(ctx, "Only the Operations Manager can view the full change history.")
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
