from fastapi import APIRouter, BackgroundTasks, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.errors import AppError
from app.models.roster import RosterPlan, SolverJob
from app.schemas.plans import PlanGenerateRequest, PlanSummaryOut, SolverJobOut
from app.services.audit import get_actor_role
from app.services.plan_service import (
    build_coverage_matrix,
    build_dashboard_summary,
    build_roster_view,
    enqueue_generation_job,
    execute_generation_job,
    serialize_plan_summary,
)
from app.services.month_guard import current_month

router = APIRouter(tags=["plans"])


@router.get("/dashboard")
def get_dashboard_summary(
    month: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    return build_dashboard_summary(db, month or current_month())


@router.post("/plans", response_model=SolverJobOut, status_code=status.HTTP_202_ACCEPTED)
def create_plan_generation_job(
    body: PlanGenerateRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    actor: str = Depends(get_actor_role),
):
    job = enqueue_generation_job(db, body.month, body.name, body.options, actor)
    background_tasks.add_task(execute_generation_job, job.id, db.get_bind())
    return job


@router.get("/jobs/{job_id}", response_model=SolverJobOut)
def get_job_status(job_id: int, db: Session = Depends(get_db)):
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
):
    plan = db.get(RosterPlan, plan_id)
    if not plan:
        raise AppError("PLAN_NOT_FOUND", f"Plan {plan_id} not found", status_code=404)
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
):
    plan = db.get(RosterPlan, plan_id)
    if not plan:
        raise AppError("PLAN_NOT_FOUND", f"Plan {plan_id} not found", status_code=404)
    return build_coverage_matrix(db, plan, brand_id=brand, process_id=process)
