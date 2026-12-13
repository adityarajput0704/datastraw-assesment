"""Plan generation, job runner, and roster/coverage query services."""

from datetime import datetime, timezone
import datetime as dt
import logging
import os
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.config import get_settings
from app.engines.calendar_engine import is_operating, required
from app.engines.preflight import run_preflight
from app.engines.snapshot import CoverageCellData, EntryData, Snapshot
from app.engines.solver import SolverFailedError, solve_roster
from app.engines.suggestions import auto_cover_gaps
from app.engines.validator import (
    IssueResult,
    compute_supply,
    validate,
)
from app.errors import AppError
from app.models.enums import (
    EntrySource,
    EntryStatus,
    IssueLevel,
    IssueSeverity,
    IssueState,
    JobStatus,
    PlanStatus,
)
from app.models.roster import (
    Issue,
    RosterCoverage,
    RosterEntry,
    RosterPlan,
    SolverJob,
)
from app.repositories.snapshot_repo import build_snapshot, load_plan_entries_and_coverage
from app.services.audit import write_audit
from app.services.input_hash import compute_input_hash
from app.services.month_guard import current_month, ensure_editable_month, is_past_month

logger = logging.getLogger(__name__)


def _persist_issues(db: Session, plan_id: int, issue_results: list[IssueResult]) -> None:
    for ir in issue_results:
        db.add(
            Issue(
                plan_id=plan_id,
                code=ir.code,
                severity=IssueSeverity(ir.severity),
                level=IssueLevel(ir.level),
                date=ir.date,
                employee_id=ir.employee_id,
                brand_id=ir.brand_id,
                process_id=ir.process_id,
                message=ir.message,
                details=ir.details,
                details_hash=ir.details_hash,
                fingerprint=ir.fingerprint,
                state=IssueState.OPEN,
            )
        )


def enqueue_generation_job(
    db: Session,
    month: str,
    name: str | None,
    options: dict[str, Any],
    actor: str,
) -> SolverJob:
    """Create a QUEUED solver job for month, rejecting past months or concurrent runs."""
    ensure_editable_month(month)
    running = db.execute(
        select(SolverJob).where(
            SolverJob.month == month,
            SolverJob.status.in_([JobStatus.QUEUED, JobStatus.RUNNING]),
        )
    ).scalar_one_or_none()
    if running is not None:
        raise AppError(
            code="JOB_ALREADY_RUNNING",
            message=f"A generation job ({running.id}) is already active for {month}",
            status_code=409,
            details={"job_id": running.id, "month": month},
        )

    job = SolverJob(
        month=month,
        status=JobStatus.QUEUED,
        params={"name": name, "options": options, "actor": actor},
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    return job


def execute_generation_job(job_id: int, bind) -> None:
    """Background worker function executing preflight, solver, validation, and DB persistence."""
    SessionFactory = sessionmaker(bind=bind, autoflush=False, autocommit=False, expire_on_commit=False)
    db = SessionFactory()
    try:
        job = db.get(SolverJob, job_id)
        if job is None:
            return
        job.status = JobStatus.RUNNING
        job.started_at = datetime.now(timezone.utc)
        db.commit()

        params = job.params or {}
        options = params.get("options") or {}
        override_settings = {}
        if "seed" in options and options["seed"] is not None:
            override_settings["solver_random_seed"] = int(options["seed"])
        if "workers" in options and options["workers"] is not None:
            override_settings["solver_workers"] = int(options["workers"])
        if "rest_vs_coverage" in options and options["rest_vs_coverage"] is not None:
            override_settings["rest_vs_coverage"] = str(options["rest_vs_coverage"])
        if "time_limit_seconds" in options and options["time_limit_seconds"] is not None:
            override_settings["solver_time_limit_seconds"] = int(options["time_limit_seconds"])
        if "SOLVER_TIME_LIMIT_SECONDS" in os.environ:
            override_settings["solver_time_limit_seconds"] = get_settings().solver_time_limit_seconds

        snapshot = build_snapshot(db, job.month, override_settings=override_settings or None)
        preflight = run_preflight(snapshot)
        solver_res = solve_roster(snapshot)

        from app.services.autopilot_service import get_automation_level, run_autopilot_on_plan

        auto_lvl = get_automation_level(db)
        if auto_lvl >= 2:
            covered_entries, covered_cov = auto_cover_gaps(
                snapshot, solver_res.entries, list(solver_res.coverage)
            )
        else:
            covered_entries, covered_cov = solver_res.entries, list(solver_res.coverage)
        issues = validate(snapshot, covered_entries, covered_cov)

        max_ver = db.execute(
            select(func.coalesce(func.max(RosterPlan.version), 0)).where(
                RosterPlan.month == job.month
            )
        ).scalar_one()
        next_ver = int(max_ver) + 1
        plan_name = params.get("name") or f"{job.month} Draft v{next_ver}"

        stats = dict(solver_res.stats)
        stats["preflight"] = {
            "unavoidable_gaps": preflight.unavoidable_gap_count,
            "unstaffed": preflight.unstaffed_count,
            "understaffed": preflight.understaffed_count,
            "spof_risks": preflight.spof_count,
        }

        plan = RosterPlan(
            month=job.month,
            version=next_ver,
            name=plan_name,
            status=PlanStatus.DRAFT,
            input_hash=snapshot.input_hash,
            solver_stats=stats,
        )
        db.add(plan)
        db.flush()

        for entry in covered_entries.values():
            db.add(
                RosterEntry(
                    plan_id=plan.id,
                    employee_id=entry.employee_id,
                    date=entry.date,
                    status=EntryStatus(entry.status),
                    locked=entry.locked,
                    call_in=entry.call_in,
                    source=EntrySource(entry.source),
                    note=entry.note,
                )
            )

        for cov in covered_cov:
            db.add(
                RosterCoverage(
                    plan_id=plan.id,
                    date=cov.date,
                    employee_id=cov.employee_id,
                    process_id=cov.process_id,
                )
            )

        _persist_issues(db, plan.id, issues)
        write_audit(
            db,
            params.get("actor", "MANAGER"),
            "plan.generate",
            {"plan_id": plan.id, "month": job.month, "version": next_ver, "stats": stats},
            plan_id=plan.id,
        )

        job.plan_id = plan.id
        job.status = JobStatus.DONE
        job.result = {
            "plan_id": plan.id,
            "version": next_ver,
            "stats": stats,
            "issue_counts": {
                "BLOCKER": sum(1 for i in issues if i.severity == "BLOCKER"),
                "WARNING": sum(1 for i in issues if i.severity == "WARNING"),
                "INFO": sum(1 for i in issues if i.severity == "INFO"),
            },
        }
        job.finished_at = datetime.now(timezone.utc)
        db.commit()
        if auto_lvl >= 2:
            run_autopilot_on_plan(db, plan, trigger_reason="initial build", actor=params.get("actor", "SYSTEM"))
        logger.info("Generated plan %s for %s in %sms", plan.id, job.month, stats.get("solve_time_ms"))
    except SolverFailedError as exc:
        db.rollback()
        job = db.get(SolverJob, job_id)
        if job:
            job.status = JobStatus.FAILED
            job.error = str(exc)
            job.finished_at = datetime.now(timezone.utc)
            db.commit()
    except Exception as exc:
        db.rollback()
        logger.exception("Generation job %s failed", job_id)
        job = db.get(SolverJob, job_id)
        if job:
            job.status = JobStatus.FAILED
            job.error = str(exc)
            job.finished_at = datetime.now(timezone.utc)
            db.commit()
    finally:
        db.close()


def serialize_plan_summary(db: Session, plan: RosterPlan) -> dict[str, Any]:
    current_hash = compute_input_hash(db, plan.month)
    issues = db.execute(select(Issue).where(Issue.plan_id == plan.id)).scalars().all()
    active_issues = [i for i in issues if i.state != IssueState.RESOLVED]
    open_blockers = [
        i for i in active_issues if i.severity == IssueSeverity.BLOCKER and i.state == IssueState.OPEN
    ]
    return {
        "id": plan.id,
        "month": plan.month,
        "version": plan.version,
        "revision": int((plan.solver_stats or {}).get("revision", 1)),
        "name": plan.name,
        "status": plan.status.value,
        "parent_plan_id": plan.parent_plan_id,
        "input_hash": plan.input_hash,
        "is_stale": plan.input_hash != current_hash,
        "solver_stats": plan.solver_stats,
        "created_at": plan.created_at,
        "published_at": plan.published_at,
        "blocker_count": sum(1 for i in active_issues if i.severity == IssueSeverity.BLOCKER),
        "warning_count": sum(1 for i in active_issues if i.severity == IssueSeverity.WARNING),
        "info_count": sum(1 for i in active_issues if i.severity == IssueSeverity.INFO),
        "open_blocker_count": len(open_blockers),
    }


def _build_process_coverage_rows(
    snapshot: Snapshot,
    entries: dict[tuple[int, dt.date], EntryData],
    coverage: list[CoverageCellData],
    brand_id: int | None = None,
    process_id: int | None = None,
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for proc in sorted(snapshot.processes.values(), key=lambda p: p.id):
        if not proc.active:
            continue
        if brand_id is not None and proc.brand_id != brand_id:
            continue
        if process_id is not None and proc.id != process_id:
            continue
        brand = snapshot.brands.get(proc.brand_id)
        brand_name = brand.name if brand else str(proc.brand_id)

        assigned_emp_ids = {
            a.employee_id for a in snapshot.assignments if a.process_id == proc.id
        }
        spof_risk = len(assigned_emp_ids) <= 1

        for d in snapshot.dates:
            operating = is_operating(snapshot, proc, d)
            req = required(snapshot, proc, d)
            sup = compute_supply(snapshot, proc.id, d, entries, coverage) if operating else 0
            if not operating:
                state = "CLOSED"
            elif sup < req:
                state = "GAP"
            elif spof_risk:
                state = "AT_RISK"
            else:
                state = "OK"

            off_emps = []
            if operating and sup < req:
                for eid in sorted(assigned_emp_ids):
                    ent = entries.get((eid, d))
                    if ent is not None and ent.status != "WORK":
                        emp = snapshot.employees.get(eid)
                        if emp:
                            off_emps.append({"id": emp.id, "name": emp.name, "status": ent.status})

            rows.append(
                {
                    "process_id": proc.id,
                    "brand_id": proc.brand_id,
                    "brand": brand_name,
                    "process": f"{brand_name}/{proc.process_type_code}",
                    "process_name": proc.name,
                    "priority": proc.priority,
                    "date": d.isoformat(),
                    "required": req,
                    "supply": sup,
                    "state": state,
                    "off_employees": off_emps,
                }
            )
    return rows


def build_roster_view(
    db: Session,
    plan: RosterPlan,
    view: str = "company",
    pod_id: int | None = None,
    brand_id: int | None = None,
    process_id: int | None = None,
    employee_id: int | None = None,
) -> dict[str, Any]:
    """Assemble the Section 10.3 unified grid payload for all 5 views."""
    snapshot = build_snapshot(db, plan.month, plan_id=plan.id)
    entries, coverage = load_plan_entries_and_coverage(db, plan.id)
    issues = db.execute(
        select(Issue).where(Issue.plan_id == plan.id, Issue.state != IssueState.RESOLVED)
    ).scalars().all()

    # Map issues to (employee_id, date) and (process_id, date)
    emp_date_issues: dict[tuple[int, dt.date], list[dict[str, Any]]] = {}
    proc_date_issues: dict[tuple[int, dt.date], list[dict[str, Any]]] = {}
    for iss in issues:
        item = {
            "id": iss.id,
            "code": iss.code,
            "severity": iss.severity.value,
            "state": iss.state.value,
            "message": iss.message,
            "process_id": iss.process_id,
        }
        if iss.employee_id is not None and iss.date is not None:
            emp_date_issues.setdefault((iss.employee_id, iss.date), []).append(item)
        if iss.process_id is not None and iss.date is not None:
            proc_date_issues.setdefault((iss.process_id, iss.date), []).append(item)

    # Map employee -> primary processes and backup coverage per day
    cov_by_emp_date: dict[tuple[int, dt.date], list[str]] = {}
    for c in coverage:
        proc = snapshot.processes.get(c.process_id)
        if proc:
            brand = snapshot.brands.get(proc.brand_id)
            label = f"{brand.name}/{proc.process_type_code}" if brand else proc.name
            cov_by_emp_date.setdefault((c.employee_id, c.date), []).append(label)

    # Filter employees per view
    emps = [e for e in snapshot.employees.values() if e.active]
    if view == "pod" and pod_id is not None:
        emps = [e for e in emps if e.pod_id == pod_id]
    elif view == "brand" and brand_id is not None:
        brand_proc_ids = {p.id for p in snapshot.processes.values() if p.brand_id == brand_id}
        assigned_emp_ids = {a.employee_id for a in snapshot.assignments if a.process_id in brand_proc_ids}
        emps = [e for e in emps if e.id in assigned_emp_ids]
    elif view == "process" and process_id is not None:
        assigned_emp_ids = {a.employee_id for a in snapshot.assignments if a.process_id == process_id}
        emps = [e for e in emps if e.id in assigned_emp_ids]
    elif view == "employee" and employee_id is not None:
        emps = [e for e in emps if e.id == employee_id]

    # Sort: group by pod, pin pod lead on top in pod/company views
    def sort_key(emp):
        pod = snapshot.pods.get(emp.pod_id)
        is_lead = 0 if (pod and pod.lead_employee_id == emp.id) or emp.role == "LEAD" else 1
        return (emp.pod_id, is_lead, emp.code)

    emps.sort(key=sort_key)

    days_payload = [
        {
            "date": d.isoformat(),
            "weekday": d.weekday(),
            "is_weekend": d.weekday() in (5, 6),
            "holiday": snapshot.public_holidays.get(d),
        }
        for d in snapshot.dates
    ]

    rows_payload = []
    for emp in emps:
        pod_name = snapshot.pods[emp.pod_id].name if emp.pod_id in snapshot.pods else ""
        cells = []
        for d in snapshot.dates:
            entry = entries.get((emp.id, d))
            covers_labels: list[str] = []
            assigned_proc_ids: list[int] = []
            if entry is not None and entry.status == "WORK":
                for asgn in snapshot.assignments:
                    if (
                        asgn.employee_id == emp.id
                        and asgn.start_date <= d
                        and (asgn.end_date is None or asgn.end_date >= d)
                    ):
                        proc = snapshot.processes.get(asgn.process_id)
                        if proc and proc.active:
                            assigned_proc_ids.append(proc.id)
                            if asgn.type == "PRIMARY" and is_operating(snapshot, proc, d):
                                brand = snapshot.brands.get(proc.brand_id)
                                covers_labels.append(
                                    f"{brand.name}/{proc.process_type_code}" if brand else proc.name
                                )
                covers_labels.extend(cov_by_emp_date.get((emp.id, d), []))
            else:
                for asgn in snapshot.assignments:
                    if (
                        asgn.employee_id == emp.id
                        and asgn.start_date <= d
                        and (asgn.end_date is None or asgn.end_date >= d)
                    ):
                        assigned_proc_ids.append(asgn.process_id)

            cell_issues = list(emp_date_issues.get((emp.id, d), []))
            # Attach process gap issues if employee is assigned to that process and not working
            if entry is None or entry.status != "WORK":
                seen_ids = {ci["id"] for ci in cell_issues}
                for pid in assigned_proc_ids:
                    for pi in proc_date_issues.get((pid, d), []):
                        if pi["id"] not in seen_ids:
                            cell_issues.append(pi)
                            seen_ids.add(pi["id"])

            cells.append(
                {
                    "date": d.isoformat(),
                    "status": entry.status if entry else None,
                    "locked": entry.locked if entry else False,
                    "call_in": entry.call_in if entry else False,
                    "source": entry.source if entry else None,
                    "note": entry.note if entry else None,
                    "covers": sorted(set(covers_labels)),
                    "issues": cell_issues,
                }
            )

        rows_payload.append(
            {
                "employee": {
                    "id": emp.id,
                    "code": emp.code,
                    "name": emp.name,
                    "pod_id": emp.pod_id,
                    "pod": pod_name,
                    "role": emp.role,
                },
                "cells": cells,
            }
        )

    cov_brand = brand_id if view == "brand" else None
    cov_proc = process_id if view == "process" else None
    coverage_rows = _build_process_coverage_rows(
        snapshot, entries, coverage, brand_id=cov_brand, process_id=cov_proc
    )

    # Filter coverage rows in pod view to processes whose brand belongs to that pod
    if view == "pod" and pod_id is not None:
        pod_brand_ids = {b.id for b in snapshot.brands.values() if b.pod_id == pod_id}
        coverage_rows = [r for r in coverage_rows if r["brand_id"] in pod_brand_ids]
    elif view == "employee" and employee_id is not None:
        emp_proc_ids = {a.process_id for a in snapshot.assignments if a.employee_id == employee_id}
        coverage_rows = [r for r in coverage_rows if r["process_id"] in emp_proc_ids]

    return {
        "plan_id": plan.id,
        "month": plan.month,
        "is_past_month": is_past_month(plan.month),
        "current_month": current_month(),
        "version": plan.version,
        "revision": int((plan.solver_stats or {}).get("revision", 1)),
        "name": plan.name,
        "status": plan.status.value,
        "is_stale": plan.input_hash != snapshot.input_hash,
        "view": view,
        "days": days_payload,
        "rows": rows_payload,
        "coverage": coverage_rows,
    }


def build_dashboard_summary(db: Session, month: str) -> dict[str, Any]:
    """Return high-level counts, coverage stats, and top actions for Dashboard."""
    from app.models.enums import LeaveStatus
    from app.models.organization import Brand, Employee, Pod, Process
    from app.models.staffing import Leave

    staff_count = int(
        db.execute(select(func.count(Employee.id)).where(Employee.active.is_(True))).scalar_one()
    )
    pod_count = int(db.execute(select(func.count(Pod.id))).scalar_one())
    brand_count = int(
        db.execute(select(func.count(Brand.id)).where(Brand.active.is_(True))).scalar_one()
    )
    process_count = int(
        db.execute(select(func.count(Process.id)).where(Process.active.is_(True))).scalar_one()
    )
    pending_leaves_count = int(
        db.execute(
            select(func.count(Leave.id)).where(Leave.status == LeaveStatus.PENDING)
        ).scalar_one()
    )

    plans = db.execute(
        select(RosterPlan)
        .where(RosterPlan.month == month)
        .order_by(RosterPlan.version.desc())
    ).scalars().all()
    published = next((p for p in plans if p.status == PlanStatus.PUBLISHED), None)
    active_plan = published or (plans[0] if plans else None)

    active_summary = serialize_plan_summary(db, active_plan) if active_plan else None
    coverage_pct = None
    required_shifts = 0
    covered_shifts = 0
    top_issues: list[dict[str, Any]] = []
    setup_problems_count = 0
    schedule_problems_count = 0
    problem_groups: list[dict[str, Any]] = []

    if active_plan is not None:
        from app.services.issue_service import list_grouped_issues

        cov_matrix = build_coverage_matrix(db, active_plan)["coverage"]
        for row in cov_matrix:
            if row["required"] > 0:
                required_shifts += row["required"]
                covered_shifts += min(row["supply"], row["required"])
        if required_shifts > 0:
            coverage_pct = round(100.0 * covered_shifts / required_shifts, 1)

        grouped = list_grouped_issues(db, active_plan, state=IssueState.OPEN)
        setup_problems_count = grouped["setup_count"]
        schedule_problems_count = grouped["schedule_count"]
        problem_groups = grouped["groups"][:5]

        issues = db.execute(
            select(Issue)
            .where(Issue.plan_id == active_plan.id, Issue.state == IssueState.OPEN)
            .order_by(Issue.date, Issue.id)
        ).scalars().all()
        sev_rank = {"BLOCKER": 0, "WARNING": 1, "INFO": 2}
        issues.sort(key=lambda i: (sev_rank.get(i.severity.value, 9), i.date or dt.date.max))
        for iss in issues[:6]:
            top_issues.append(
                {
                    "id": iss.id,
                    "code": iss.code,
                    "severity": iss.severity.value,
                    "date": iss.date.isoformat() if iss.date else None,
                    "message": iss.message,
                }
            )

    return {
        "month": month,
        "current_month": current_month(),
        "is_past_month": is_past_month(month),
        "staff_count": staff_count,
        "pod_count": pod_count,
        "brand_count": brand_count,
        "process_count": process_count,
        "pending_leaves_count": pending_leaves_count,
        "active_plan": active_summary,
        "coverage_pct": coverage_pct,
        "required_shifts": required_shifts,
        "covered_shifts": covered_shifts,
        "setup_problems_count": setup_problems_count,
        "schedule_problems_count": schedule_problems_count,
        "problem_groups": problem_groups,
        "top_issues": top_issues,
    }


def build_coverage_matrix(
    db: Session,
    plan: RosterPlan,
    brand_id: int | None = None,
    process_id: int | None = None,
) -> dict[str, Any]:
    snapshot = build_snapshot(db, plan.month, plan_id=plan.id)
    entries, coverage = load_plan_entries_and_coverage(db, plan.id)
    rows = _build_process_coverage_rows(
        snapshot, entries, coverage, brand_id=brand_id, process_id=process_id
    )
    return {
        "plan_id": plan.id,
        "month": plan.month,
        "days": [d.isoformat() for d in snapshot.dates],
        "coverage": rows,
    }
