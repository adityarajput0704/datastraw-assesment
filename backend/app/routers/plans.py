from fastapi import APIRouter, BackgroundTasks, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.errors import AppError
from app.models.enums import JobStatus, PlanStatus
from app.models.roster import RosterPlan, SolverJob
from app.schemas.plans import PlanGenerateRequest, PlanSummaryOut, SolverJobOut
from app.services.month_guard import current_month
from app.services.permissions import (
    ActorContext,
    brand_pod_id,
    employee_pod_id,
    get_actor_context,
    pod_brand_ids,
    process_pod_id,
    require_not_team_member,
    require_ops_manager,
    require_pod_access,
)
from app.services.plan_service import (
    build_coverage_matrix,
    build_dashboard_summary,
    build_roster_view,
    enqueue_generation_job,
    execute_generation_job,
    serialize_plan_summary,
)

router = APIRouter(tags=["plans"])


def _next_month(month: str) -> str:
    year, month_number = map(int, month.split("-"))
    if month_number == 12:
        return f"{year + 1:04d}-01"
    return f"{year:04d}-{month_number + 1:02d}"


@router.get("/startup")
def get_startup_status(db: Session = Depends(get_db)):
    from app.services.month_guard import current_month

    target_month = _next_month(current_month())
    if not get_settings().seed_on_startup:
        return {"status": "ready", "month": target_month, "plan_id": None}

    plan = db.execute(
        select(RosterPlan).where(
            RosterPlan.month == target_month,
            RosterPlan.status != PlanStatus.ARCHIVED,
        )
    ).scalars().first()
    if plan is not None:
        return {"status": "ready", "month": target_month, "plan_id": plan.id}

    job = db.execute(
        select(SolverJob)
        .where(SolverJob.month == target_month)
        .order_by(SolverJob.id.desc())
    ).scalars().first()
    if job is not None and job.status in (JobStatus.QUEUED, JobStatus.RUNNING):
        return {"status": "preparing", "month": target_month, "plan_id": None}
    if job.status == JobStatus.DONE and job.plan_id:
        return {"status": "ready", "month": target_month, "plan_id": job.plan_id}
    return {
        "status": "failed",
        "month": target_month,
        "plan_id": None,
        "message": "The first roster could not be prepared. You can try building it from Home.",
    }


@router.get("/dashboard")
def get_dashboard_summary(
    month: str | None = Query(default=None),
    db: Session = Depends(get_db),
    ctx: ActorContext = Depends(get_actor_context),
):
    summary = build_dashboard_summary(db, month or current_month())
    if ctx.is_team_member:
        summary["problem_groups"] = []
        summary["top_issues"] = []
        summary["setup_problems_count"] = 0
        summary["schedule_problems_count"] = 0
    return summary


@router.post("/plans", response_model=SolverJobOut, status_code=status.HTTP_202_ACCEPTED)
def create_plan_generation_job(
    body: PlanGenerateRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    ctx: ActorContext = Depends(get_actor_context),
):
    require_ops_manager(ctx, "Only the Operations Manager can build a new schedule draft.")
    job = enqueue_generation_job(db, body.month, body.name, body.options, ctx.role)
    background_tasks.add_task(execute_generation_job, job.id, db.get_bind())
    return job


@router.get("/jobs/{job_id}", response_model=SolverJobOut)
def get_job_status(
    job_id: int,
    db: Session = Depends(get_db),
    ctx: ActorContext = Depends(get_actor_context),
):
    require_not_team_member(ctx, "Team members cannot view schedule build jobs.")
    job = db.get(SolverJob, job_id)
    if not job:
        raise AppError("JOB_NOT_FOUND", f"Job {job_id} not found", status_code=404)
    return job


@router.get("/plans", response_model=list[PlanSummaryOut])
def list_plans(
    month: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    stmt = select(RosterPlan).order_by(RosterPlan.month.desc(), RosterPlan.version.desc())
    if month is not None:
        stmt = stmt.where(RosterPlan.month == month)
    plans = db.execute(stmt).scalars().all()
    return [serialize_plan_summary(db, p) for p in plans]


@router.get("/plans/{plan_id}", response_model=PlanSummaryOut)
def get_plan(plan_id: int, db: Session = Depends(get_db)):
    plan = db.get(RosterPlan, plan_id)
    if not plan:
        raise AppError("PLAN_NOT_FOUND", f"Plan {plan_id} not found", status_code=404)
    return serialize_plan_summary(db, plan)


@router.get("/plans/{plan_id}/roster")
def get_plan_roster(
    plan_id: int,
    view: str = Query(default="company"),
    pod: int | None = Query(default=None),
    brand: int | None = Query(default=None),
    process: int | None = Query(default=None),
    employee: int | None = Query(default=None),
    db: Session = Depends(get_db),
    ctx: ActorContext = Depends(get_actor_context),
):
    plan = db.get(RosterPlan, plan_id)
    if not plan:
        raise AppError("PLAN_NOT_FOUND", f"Plan {plan_id} not found", status_code=404)

    if ctx.is_team_member:
        if view != "employee" or ctx.employee_id is None or employee != ctx.employee_id:
            raise AppError("FORBIDDEN_ROLE", "Team members can only view their own schedule.", 403)
    elif ctx.is_pod_lead:
        if view == "company":
            raise AppError("FORBIDDEN_ROLE", "Team Leads can only view their own team's schedule.", 403)
        if view == "pod":
            if pod is None:
                pod = ctx.pod_id
            require_pod_access(ctx, pod, "Team Leads can only view their own team.")
        elif view == "brand" and brand is not None:
            require_pod_access(ctx, brand_pod_id(db, brand), "You can only view clients in your team.")
        elif view == "process" and process is not None:
            require_pod_access(ctx, process_pod_id(db, process), "You can only view work in your team.")
        elif view == "employee" and employee is not None:
            require_pod_access(ctx, employee_pod_id(db, employee), "You can only view staff in your team.")

    return build_roster_view(
        db,
        plan,
        view=view,
        pod_id=pod,
        brand_id=brand,
        process_id=process,
        employee_id=employee,
    )


@router.get("/plans/{plan_id}/coverage")
def get_plan_coverage(
    plan_id: int,
    brand: int | None = Query(default=None),
    process: int | None = Query(default=None),
    db: Session = Depends(get_db),
    ctx: ActorContext = Depends(get_actor_context),
):
    require_not_team_member(ctx, "Team members cannot view client coverage.")
    plan = db.get(RosterPlan, plan_id)
    if not plan:
        raise AppError("PLAN_NOT_FOUND", f"Plan {plan_id} not found", status_code=404)

    if ctx.is_pod_lead:
        if brand is not None:
            require_pod_access(ctx, brand_pod_id(db, brand), "You can only view coverage for your team's clients.")
        if process is not None:
            require_pod_access(ctx, process_pod_id(db, process), "You can only view coverage for your team's work.")

    result = build_coverage_matrix(db, plan, brand_id=brand, process_id=process)
    if ctx.is_pod_lead and ctx.pod_id is not None:
        allowed_brands = pod_brand_ids(db, ctx.pod_id)
        result["coverage"] = [c for c in result["coverage"] if c["brand_id"] in allowed_brands]
    return result


@router.post("/plans/{plan_id}/submit")
def submit_plan_for_review(
    plan_id: int,
    db: Session = Depends(get_db),
    ctx: ActorContext = Depends(get_actor_context),
):
    plan = db.get(RosterPlan, plan_id)
    if not plan:
        raise AppError("PLAN_NOT_FOUND", f"Plan {plan_id} not found", status_code=404)
    from app.services.publish_service import submit_for_review

    return submit_for_review(db, plan, ctx)


@router.post("/plans/{plan_id}/pods/{pod_id}/approve")
def approve_plan_pod(
    plan_id: int,
    pod_id: int,
    db: Session = Depends(get_db),
    ctx: ActorContext = Depends(get_actor_context),
):
    plan = db.get(RosterPlan, plan_id)
    if not plan:
        raise AppError("PLAN_NOT_FOUND", f"Plan {plan_id} not found", status_code=404)
    from app.services.publish_service import approve_pod_roster

    return approve_pod_roster(db, plan, pod_id, ctx)


@router.get("/staffing-check")
def get_staffing_check(
    month: str = Query(default_factory=current_month),
    db: Session = Depends(get_db),
    ctx: ActorContext = Depends(get_actor_context),
):
    require_not_team_member(ctx, "Team members cannot view staffing capacity checks.")
    from app.engines.capacity import compute_staffing_check
    from app.repositories.snapshot_repo import build_snapshot

    snap = build_snapshot(db, month)
    return compute_staffing_check(snap)


@router.get("/plans/{plan_id}/summary")
def get_plan_summary(
    plan_id: int,
    db: Session = Depends(get_db),
    ctx: ActorContext = Depends(get_actor_context),
):
    require_not_team_member(ctx, "Team members cannot view plan summary.")
    plan = db.get(RosterPlan, plan_id)
    if not plan:
        raise AppError("PLAN_NOT_FOUND", f"Plan {plan_id} not found", status_code=404)
    from app.services.summary_service import compute_plan_summary

    return compute_plan_summary(db, plan)


@router.get("/plans/{plan_id}/approvals")
def list_plan_approvals(
    plan_id: int,
    db: Session = Depends(get_db),
    ctx: ActorContext = Depends(get_actor_context),
):
    require_not_team_member(ctx, "Team members cannot view team approval status.")
    plan = db.get(RosterPlan, plan_id)
    if not plan:
        raise AppError("PLAN_NOT_FOUND", f"Plan {plan_id} not found", status_code=404)
    from app.models.organization import Pod
    from app.models.roster import PodApproval

    pods = db.execute(select(Pod).order_by(Pod.id)).scalars().all()
    approvals = {
        a.pod_id: a
        for a in db.execute(select(PodApproval).where(PodApproval.plan_id == plan_id)).scalars().all()
    }
    return {
        "plan_id": plan.id,
        "status": plan.status.value,
        "pods": [
            {
                "pod_id": p.id,
                "pod_name": p.name,
                "approved": p.id in approvals,
                "approved_by": approvals[p.id].approved_by if p.id in approvals else None,
            }
            for p in pods
        ],
    }
