"""Server-side publish gate service (Section 8.5)."""

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.errors import AppError
from app.models.enums import EntryStatus, IssueSeverity, IssueState, JobStatus, PlanStatus
from app.models.roster import Issue, RosterEntry, RosterPlan, SolverJob
from app.models.staffing import CompOffLedger
from app.repositories.snapshot_repo import build_snapshot, load_plan_entries_and_coverage
from app.services.audit import write_audit
from app.services.permissions import ROLE_ALIASES, ROLE_OPS_MANAGER
from app.services.issue_service import apply_reconciliation_to_db
from app.services.month_guard import ensure_editable_month


def publish_plan(db: Session, plan: RosterPlan, actor: str) -> dict[str, Any]:
    """Run all Section 8.5 publish checks on the server and publish if clean."""
    if ROLE_ALIASES.get(actor.upper(), actor.upper()) != ROLE_OPS_MANAGER:
        raise AppError(
            code="FORBIDDEN_ROLE",
            message="Only the Operations Manager can publish.",
            status_code=403,
            details={"role": actor, "allowed": [ROLE_OPS_MANAGER]},
        )
    ensure_editable_month(plan.month)

    failed_checks: list[dict[str, str]] = []

    if plan.status != PlanStatus.DRAFT:
        failed_checks.append(
            {"check": "PLAN_IS_DRAFT", "message": f"Plan is {plan.status.value}, not DRAFT."}
        )

    running_job = db.execute(
        select(SolverJob).where(
            SolverJob.month == plan.month,
            SolverJob.status.in_([JobStatus.QUEUED, JobStatus.RUNNING]),
        )
    ).scalar_one_or_none()
    if running_job is not None:
        failed_checks.append(
            {
                "check": "NO_RUNNING_JOB",
                "message": f"Generation job {running_job.id} is still running for {plan.month}.",
            }
        )

    snapshot = build_snapshot(db, plan.month, plan_id=plan.id)
    if plan.input_hash != snapshot.input_hash:
        failed_checks.append(
            {
                "check": "NOT_STALE",
                "message": "Plan inputs changed since generation. Run Re-check first.",
            }
        )

    # Fresh full validation (do not trust earlier results)
    entries, coverage = load_plan_entries_and_coverage(db, plan.id)
    apply_reconciliation_to_db(db, plan.id, snapshot, entries, coverage, scope=None)
    db.flush()

    open_blockers = db.execute(
        select(Issue).where(
            Issue.plan_id == plan.id,
            Issue.severity == IssueSeverity.BLOCKER,
            Issue.state == IssueState.OPEN,
        )
    ).scalars().all()
    if open_blockers:
        failed_checks.append(
            {
                "check": "NO_OPEN_BLOCKERS",
                "message": f"{len(open_blockers)} open BLOCKER issue(s) must be resolved or accepted with a reason.",
            }
        )

    if failed_checks:
        db.commit()  # persist fresh validation results even if publish is blocked
        raise AppError(
            code="PUBLISH_BLOCKED",
            message="Publish check failed",
            status_code=409,
            details={"failed_checks": failed_checks},
        )

    # Archive previous PUBLISHED plan for this month
    prev_published = db.execute(
        select(RosterPlan).where(
            RosterPlan.month == plan.month,
            RosterPlan.status == PlanStatus.PUBLISHED,
            RosterPlan.id != plan.id,
        )
    ).scalars().all()
    for old_plan in prev_published:
        old_plan.status = PlanStatus.ARCHIVED

    plan.status = PlanStatus.PUBLISHED
    plan.published_at = datetime.now(timezone.utc)

    # Record comp-off credits for holiday work (Rule R4)
    holiday_credit = int(snapshot.settings.get("holiday_work_credit", 1))
    credits_added = 0
    if holiday_credit > 0 and snapshot.public_holidays:
        for (emp_id, target_date), entry in entries.items():
            if entry.status == "WORK" and target_date in snapshot.public_holidays:
                existing_credit = db.execute(
                    select(CompOffLedger).where(
                        CompOffLedger.plan_id == plan.id,
                        CompOffLedger.employee_id == emp_id,
                        CompOffLedger.date == target_date,
                        CompOffLedger.source == "HOLIDAY_WORK",
                    )
                ).scalar_one_or_none()
                if existing_credit is None:
                    db.add(
                        CompOffLedger(
                            employee_id=emp_id,
                            date=target_date,
                            delta=holiday_credit,
                            source="HOLIDAY_WORK",
                            plan_id=plan.id,
                            note=f"Worked on {snapshot.public_holidays[target_date]}",
                        )
                    )
                    credits_added += 1

    # Change summary when publishing a revised draft (Section 9.5)
    revision_diff_summary = None
    if plan.parent_plan_id is not None:
        parent_entries = {
            (r.employee_id, r.date): r.status.value
            for r in db.execute(
                select(RosterEntry).where(RosterEntry.plan_id == plan.parent_plan_id)
            ).scalars()
        }
        changed_by_emp: dict[int, int] = {}
        for (eid, d), ent in entries.items():
            if parent_entries.get((eid, d)) != ent.status:
                changed_by_emp[eid] = changed_by_emp.get(eid, 0) + 1
        revision_diff_summary = changed_by_emp

    write_audit(
        db,
        actor,
        "plan.publish",
        {
            "plan_id": plan.id,
            "month": plan.month,
            "version": plan.version,
            "holiday_credits_added": credits_added,
            "revision_changes_by_employee": revision_diff_summary,
        },
        plan_id=plan.id,
    )
    db.commit()
    db.refresh(plan)

    return {
        "plan_id": plan.id,
        "status": plan.status.value,
        "published_at": plan.published_at,
        "holiday_credits_added": credits_added,
        "revision_changes_by_employee": revision_diff_summary,
    }
