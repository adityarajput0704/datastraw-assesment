from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.db import get_db
from app.errors import AppError
from app.models.enums import IssueLevel, IssueSeverity, IssueState
from app.models.roster import RosterPlan
from app.repositories.snapshot_repo import build_snapshot, load_plan_entries_and_coverage
from app.schemas.issues import (
    AcknowledgeGroupRequest,
    AcknowledgeIssueRequest,
    EntriesEditRequest,
    LockCellsRequest,
)
from app.services.audit import get_actor_role, write_audit
from app.services.issue_service import (
    acknowledge_issue,
    acknowledge_issue_group,
    apply_cell_edits,
    apply_reconciliation_to_db,
    list_enriched_issues,
    list_grouped_issues,
    set_cells_lock,
)
from app.services.publish_service import publish_plan

router = APIRouter(tags=["issues-and-edits"])


@router.put("/plans/{plan_id}/entries")
def edit_plan_entries(
    plan_id: int,
    body: EntriesEditRequest,
    db: Session = Depends(get_db),
    actor: str = Depends(get_actor_role),
):
    plan = db.get(RosterPlan, plan_id)
    if not plan:
        raise AppError("PLAN_NOT_FOUND", f"Plan {plan_id} not found", status_code=404)
    return apply_cell_edits(
        db,
        plan,
        [e.model_dump() for e in body.edits],
        body.expected_revision,
        actor,
    )


@router.post("/plans/{plan_id}/entries/lock")
def lock_plan_entries(
    plan_id: int,
    body: LockCellsRequest,
    db: Session = Depends(get_db),
    actor: str = Depends(get_actor_role),
):
    plan = db.get(RosterPlan, plan_id)
    if not plan:
        raise AppError("PLAN_NOT_FOUND", f"Plan {plan_id} not found", status_code=404)
    return set_cells_lock(
        db,
        plan,
        [c.model_dump() for c in body.cells],
        body.locked,
        actor,
    )


@router.post("/plans/{plan_id}/validate")
def revalidate_plan(
    plan_id: int,
    db: Session = Depends(get_db),
    actor: str = Depends(get_actor_role),
):
    plan = db.get(RosterPlan, plan_id)
    if not plan:
        raise AppError("PLAN_NOT_FOUND", f"Plan {plan_id} not found", status_code=404)
    snapshot = build_snapshot(db, plan.month, plan_id=plan.id)
    entries, coverage = load_plan_entries_and_coverage(db, plan.id)
    diff = apply_reconciliation_to_db(db, plan.id, snapshot, entries, coverage, scope=None)
    write_audit(db, actor, "plan.validate", {"plan_id": plan.id}, plan_id=plan.id)
    db.commit()
    return diff


@router.get("/plans/{plan_id}/issues")
def get_plan_issues(
    plan_id: int,
    severity: IssueSeverity | None = Query(default=None),
    state: IssueState | None = Query(default=None),
    brand: int | None = Query(default=None),
    process: int | None = Query(default=None),
    pod: int | None = Query(default=None),
    level: IssueLevel | None = Query(default=None),
    db: Session = Depends(get_db),
):
    plan = db.get(RosterPlan, plan_id)
    if not plan:
        raise AppError("PLAN_NOT_FOUND", f"Plan {plan_id} not found", status_code=404)
    return list_enriched_issues(
        db,
        plan_id,
        severity=severity,
        state=state,
        brand_id=brand,
        process_id=process,
        pod_id=pod,
        level=level,
    )


@router.get("/plans/{plan_id}/issues/grouped")
def get_plan_grouped_issues(
    plan_id: int,
    kind: str | None = Query(default=None),
    state: IssueState | None = Query(default=None),
    brand: int | None = Query(default=None),
    pod: int | None = Query(default=None),
    include_info: bool = Query(default=False),
    db: Session = Depends(get_db),
):
    plan = db.get(RosterPlan, plan_id)
    if not plan:
        raise AppError("PLAN_NOT_FOUND", f"Plan {plan_id} not found", status_code=404)
    return list_grouped_issues(
        db,
        plan,
        kind=kind,
        state=state,
        brand_id=brand,
        pod_id=pod,
        include_info=include_info,
    )


@router.post("/plans/{plan_id}/issues/group-acknowledge")
def ack_issue_group(
    plan_id: int,
    body: AcknowledgeGroupRequest,
    db: Session = Depends(get_db),
    actor: str = Depends(get_actor_role),
):
    plan = db.get(RosterPlan, plan_id)
    if not plan:
        raise AppError("PLAN_NOT_FOUND", f"Plan {plan_id} not found", status_code=404)
    return acknowledge_issue_group(db, plan, body.issue_ids, body.reason, actor)


@router.post("/issues/{issue_id}/acknowledge")
def ack_issue(
    issue_id: int,
    body: AcknowledgeIssueRequest,
    db: Session = Depends(get_db),
    actor: str = Depends(get_actor_role),
):
    return acknowledge_issue(db, issue_id, body.reason, actor)


@router.post("/plans/{plan_id}/publish")
def publish_roster_plan(
    plan_id: int,
    db: Session = Depends(get_db),
    actor: str = Depends(get_actor_role),
):
    plan = db.get(RosterPlan, plan_id)
    if not plan:
        raise AppError("PLAN_NOT_FOUND", f"Plan {plan_id} not found", status_code=404)
    return publish_plan(db, plan, actor)
