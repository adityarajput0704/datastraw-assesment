"""Single source of truth for plan coverage, uncovered client-days, and publish readiness."""

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.engines.calendar_engine import is_operating, required
from app.engines.validator import compute_supply
from app.models.enums import IssueSeverity, IssueState, PlanStatus
from app.models.roster import Issue, RosterPlan
from app.repositories.snapshot_repo import build_snapshot, load_plan_entries_and_coverage
from app.services.input_hash import compute_input_hash
from app.services.issue_service import list_grouped_issues


def compute_plan_summary(db: Session, plan: RosterPlan) -> dict[str, Any]:
    """Compute exact uncovered client-days, problem counts, and publish readiness from the roster."""
    snapshot = build_snapshot(db, plan.month, plan_id=plan.id)
    entries, coverage = load_plan_entries_and_coverage(db, plan.id)

    required_client_days = 0
    covered_client_days = 0
    uncovered_cells: list[tuple[int, Any]] = []

    for d in snapshot.dates:
        for proc in snapshot.processes.values():
            if not is_operating(snapshot, proc, d):
                continue
            req = required(snapshot, proc, d)
            if req <= 0:
                continue
            required_client_days += 1
            sup = compute_supply(snapshot, proc.id, d, entries, coverage)
            if sup >= req:
                covered_client_days += 1
            else:
                uncovered_cells.append((proc.id, d))

    uncovered_client_days = len(uncovered_cells)
    coverage_pct = (
        round((covered_client_days / required_client_days) * 100.0, 1)
        if required_client_days > 0
        else 100.0
    )

    issues = db.execute(select(Issue).where(Issue.plan_id == plan.id)).scalars().all()
    open_blockers = [
        i for i in issues if i.severity == IssueSeverity.BLOCKER and i.state == IssueState.OPEN
    ]
    ack_cells = {
        (i.process_id, i.date)
        for i in issues
        if i.state == IssueState.ACKNOWLEDGED and i.process_id is not None and i.date is not None
    }
    unaccepted_uncovered = sum(1 for cell in uncovered_cells if cell not in ack_cells)

    problem_emp_days = len(
        {(i.employee_id, i.date) for i in open_blockers if i.employee_id is not None and i.date is not None}
    )

    grouped = list_grouped_issues(db, plan, state=IssueState.OPEN)
    setup_count = int(grouped.get("setup_count", 0))
    schedule_count = int(grouped.get("schedule_count", 0))

    # Count distinct unstaffed processes (setup proposals needed)
    unstaffed_proc_ids = {
        i.process_id
        for i in issues
        if i.state == IssueState.OPEN
        and i.code in ("PROCESS_UNSTAFFED", "PROCESS_UNDERSTAFFED")
        and i.process_id is not None
    }
    setup_proposals_count = len(unstaffed_proc_ids)

    current_hash = compute_input_hash(db, plan.month)
    is_stale = plan.input_hash != current_hash

    if unaccepted_uncovered > 0 or len(open_blockers) > 0:
        plan_quality_status = "NEEDS_CAPACITY"
    elif setup_proposals_count > 0:
        plan_quality_status = "CONDITIONAL"
    else:
        plan_quality_status = "COMPLETE"

    ready_to_publish = (
        plan.status in (PlanStatus.DRAFT, PlanStatus.REVIEW, PlanStatus.READY)
        and not is_stale
        and plan_quality_status == "COMPLETE"
    )

    return {
        "plan_id": plan.id,
        "month": plan.month,
        "version": plan.version,
        "status": plan.status.value,
        "plan_quality_status": plan_quality_status,
        "is_stale": is_stale,
        "required_client_days": required_client_days,
        "covered_client_days": covered_client_days,
        "uncovered_client_days": uncovered_client_days,
        "unaccepted_uncovered_client_days": unaccepted_uncovered,
        "coverage_pct": coverage_pct,
        "problem_employee_days": problem_emp_days,
        "setup_problems_count": setup_count,
        "setup_proposals_count": setup_proposals_count,
        "schedule_problems_count": schedule_count,
        "open_blocker_count": len(open_blockers),
        "ready_to_publish": ready_to_publish,
        "unit_explanation": (
            f"{problem_emp_days} people-days with a problem cause "
            f"{uncovered_client_days} uncovered client-days."
        ),
    }
