"""Autopilot service: automated safe-fix application, event-driven repair, and proposals."""

import datetime as dt
import logging
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.engines.autopilot import is_safe_suggestion
from app.engines.plain_text import format_plain_date
from app.engines.repair import propose_repair
from app.engines.snapshot import EntryData
from app.engines.suggestions import auto_cover_gaps, generate_suggestions
from app.engines.validator import validate
from app.models.enums import (
    AssignmentType,
    EntrySource,
    EntryStatus,
    IssueState,
    PlanStatus,
)
from app.models.calendar import Setting
from app.models.organization import Employee
from app.models.roster import Issue, RosterCoverage, RosterEntry, RosterPlan
from app.models.staffing import Assignment
from app.repositories.snapshot_repo import build_snapshot, load_plan_entries_and_coverage
from app.services.audit import DEFAULT_SETTINGS, write_audit
from app.services.issue_service import apply_reconciliation_to_db
from app.services.month_guard import is_past_month

logger = logging.getLogger(__name__)

GAP_ISSUE_CODES = frozenset({"COVERAGE_GAP", "SOLO_COVERAGE_GAP", "INSUFFICIENT_COVERAGE"})


def get_automation_level(db: Session) -> int:
    row = db.get(Setting, "automation_level")
    val = row.value if row is not None else DEFAULT_SETTINGS["automation_level"]
    try:
        lvl = int(val)
        return lvl if lvl in (1, 2, 3) else 2
    except (TypeError, ValueError):
        return 2


def get_auto_build_days(db: Session) -> int:
    row = db.get(Setting, "auto_build_days_before_month")
    val = row.value if row is not None else DEFAULT_SETTINGS["auto_build_days_before_month"]
    try:
        return max(1, int(val))
    except (TypeError, ValueError):
        return 10


def _reconcile_plan_issues(db: Session, plan: RosterPlan) -> dict[str, list[dict[str, Any]]]:
    snapshot = build_snapshot(db, plan.month, plan_id=plan.id)
    entries, coverage = load_plan_entries_and_coverage(db, plan.id)
    res = apply_reconciliation_to_db(db, plan.id, snapshot, entries, coverage)
    plan.input_hash = snapshot.input_hash
    db.flush()
    return {
        "opened": res.get("opened", []),
        "closed": res.get("closed", []),
    }


def run_autopilot_on_plan(
    db: Session,
    plan: RosterPlan,
    trigger_reason: str = "autopilot",
    actor: str = "SYSTEM",
) -> dict[str, Any]:
    """Run auto-cover and safe-fix autopilot on a DRAFT plan according to automation_level."""
    if plan.status != PlanStatus.DRAFT or is_past_month(plan.month):
        return {"applied": 0, "automation_level": get_automation_level(db)}

    level = get_automation_level(db)
    if level <= 1:
        # Level 1 = Suggest only
        _reconcile_plan_issues(db, plan)
        db.commit()
        return {"applied": 0, "automation_level": level}

    applied_logs: list[str] = []

    # Step 1: auto-cover gaps using floaters/backups already working that day
    snapshot = build_snapshot(db, plan.month, plan_id=plan.id)
    entries, coverage = load_plan_entries_and_coverage(db, plan.id)
    existing_cov_set = {(c.date, c.employee_id, c.process_id) for c in coverage}

    covered_entries, covered_cov = auto_cover_gaps(snapshot, entries, list(coverage))
    new_cov_items = [
        c for c in covered_cov if (c.date, c.employee_id, c.process_id) not in existing_cov_set
    ]
    for c in new_cov_items:
        db.add(
            RosterCoverage(
                plan_id=plan.id,
                date=c.date,
                employee_id=c.employee_id,
                process_id=c.process_id,
            )
        )
        emp = snapshot.employees.get(c.employee_id)
        proc = snapshot.processes.get(c.process_id)
        brand = snapshot.brands.get(proc.brand_id) if proc else None
        emp_name = emp.name if emp else f"Employee {c.employee_id}"
        brand_name = brand.name if brand else "client"
        msg = f"Auto: {emp_name} now covers {brand_name} on {format_plain_date(c.date)} ({trigger_reason})."
        applied_logs.append(msg)
        write_audit(db, actor, "autopilot.auto_cover", {"summary": msg, "employee_id": c.employee_id, "process_id": c.process_id, "date": c.date.isoformat()}, plan_id=plan.id)

    for (eid, d), new_ent in covered_entries.items():
        old_ent = entries.get((eid, d))
        if old_ent is not None and new_ent.note != old_ent.note and not old_ent.locked:
            row = db.get(RosterEntry, (plan.id, eid, d))
            if row is not None:
                row.note = new_ent.note

    db.flush()
    _reconcile_plan_issues(db, plan)

    # Step 2: for remaining open gap issues, auto-apply SAFE suggestions (up to 15 passes)
    for _ in range(15):
        open_gaps = db.execute(
            select(Issue).where(
                Issue.plan_id == plan.id,
                Issue.state == IssueState.OPEN,
                Issue.code.in_(GAP_ISSUE_CODES),
            )
        ).scalars().all()
        if not open_gaps:
            break

        snapshot = build_snapshot(db, plan.month, plan_id=plan.id)
        entries, coverage = load_plan_entries_and_coverage(db, plan.id)
        did_apply = False

        for iss in open_gaps:
            issue_dict = {
                "id": iss.id,
                "code": iss.code,
                "process_id": iss.process_id,
                "employee_id": iss.employee_id,
                "date": iss.date.isoformat() if iss.date else None,
            }
            sugs = generate_suggestions(issue_dict, snapshot, entries, coverage)
            safe_sug = next((s for s in sugs if is_safe_suggestion(s, entries)), None)
            if safe_sug is None:
                continue

            changes = safe_sug.changes
            for ed in changes.get("edits", []):
                eid = int(ed["employee_id"])
                d_ed = dt.date.fromisoformat(str(ed["date"]))
                ent = db.get(RosterEntry, (plan.id, eid, d_ed))
                if ent and not ent.locked:
                    ent.status = EntryStatus(ed["status"])
                    ent.source = EntrySource.AUTO
                    ent.call_in = bool(ed.get("call_in", False))
                    if ed.get("note"):
                        ent.note = ed["note"]
                    if ent.status == EntryStatus.WEEKLY_OFF:
                        db.execute(
                            delete(RosterCoverage).where(
                                RosterCoverage.plan_id == plan.id,
                                RosterCoverage.employee_id == eid,
                                RosterCoverage.date == d_ed,
                            )
                        )
            for cov in changes.get("add_coverage", []):
                d_cov = dt.date.fromisoformat(str(cov["date"]))
                eid = int(cov["employee_id"])
                pid = int(cov["process_id"])
                exists_cov = db.execute(
                    select(RosterCoverage).where(
                        RosterCoverage.plan_id == plan.id,
                        RosterCoverage.date == d_cov,
                        RosterCoverage.employee_id == eid,
                        RosterCoverage.process_id == pid,
                    )
                ).scalar_one_or_none()
                if exists_cov is None:
                    db.add(
                        RosterCoverage(
                            plan_id=plan.id,
                            date=d_cov,
                            employee_id=eid,
                            process_id=pid,
                        )
                    )
            msg = f"Auto: {safe_sug.description}"
            applied_logs.append(msg)
            write_audit(
                db,
                actor,
                "autopilot.safe_fix",
                {"summary": msg, "suggestion_type": safe_sug.type, "issue_id": iss.id},
                plan_id=plan.id,
            )
            db.flush()
            _reconcile_plan_issues(db, plan)
            did_apply = True
            break

        if not did_apply:
            break

    db.commit()
    return {
        "applied": len(applied_logs),
        "automation_level": level,
        "logs": applied_logs,
    }


def on_domain_change_event(
    db: Session,
    affected_months: set[str] | list[str],
    trigger_reason: str,
    actor: str = "SYSTEM",
    affected_employee_ids: set[int] | None = None,
    affected_dates: set[dt.date] | None = None,
) -> list[dict[str, Any]]:
    """Automatically re-check affected DRAFT plans and run bounded repair + autopilot."""
    from app.services.change_service import recheck_plan

    results: list[dict[str, Any]] = []
    for month in sorted(set(affected_months)):
        if is_past_month(month):
            continue
        plan = db.execute(
            select(RosterPlan)
            .where(
                RosterPlan.month == month,
                RosterPlan.status.in_([PlanStatus.DRAFT, PlanStatus.REVIEW, PlanStatus.READY]),
            )
            .order_by(RosterPlan.version.desc())
            .limit(1)
        ).scalar_one_or_none()
        if plan is None:
            published = db.execute(
                select(RosterPlan)
                .where(RosterPlan.month == month, RosterPlan.status == PlanStatus.PUBLISHED)
                .order_by(RosterPlan.version.desc())
                .limit(1)
            ).scalar_one_or_none()
            if published is None:
                continue
            from app.services.change_service import revise_plan
            from app.services.inbox_service import create_notification

            rev_summary = revise_plan(db, published, actor=actor)
            plan = db.get(RosterPlan, rev_summary["id"])
            if plan is None:
                continue
            plan.status = PlanStatus.REVIEW
            db.flush()
            create_notification(
                db,
                recipient_role="OPS_MANAGER",
                title=f"{month} schedule updated for review",
                message=f"A change ({trigger_reason}) created a revised {month} draft for review. The published schedule remains official.",
                action_url="/",
            )

        recheck_res = recheck_plan(db, plan, actor=actor)

        # Run bounded local repair when we know the affected employees/dates
        if affected_employee_ids or affected_dates:
            snapshot = build_snapshot(db, plan.month, plan_id=plan.id)
            entries, coverage = load_plan_entries_and_coverage(db, plan.id)
            emp_ids = set(affected_employee_ids or set())
            dates = set(affected_dates or set()) & set(snapshot.dates)
            if emp_ids or dates:
                proposal = propose_repair(snapshot, entries, coverage, emp_ids, dates)
                before_blockers = sum(
                    1
                    for i in validate(snapshot, entries, coverage)
                    if i.severity == "BLOCKER"
                )
                after_blockers = sum(
                    1
                    for i in validate(snapshot, proposal.proposed_entries, list(proposal.proposed_coverage))
                    if i.severity == "BLOCKER"
                )
                if after_blockers <= before_blockers and proposal.changed_cells:
                    for c in proposal.changed_cells:
                        ent_row = db.get(RosterEntry, (plan.id, c.employee_id, c.date))
                        prop_ent = proposal.proposed_entries.get((c.employee_id, c.date))
                        if ent_row and prop_ent and not ent_row.locked:
                            ent_row.status = EntryStatus(prop_ent.status)
                            ent_row.source = EntrySource.AUTO
                    # Sync coverage for region dates
                    reg_emps = set(proposal.region_employee_ids)
                    reg_dates = set(proposal.region_dates)
                    if reg_emps and reg_dates:
                        db.execute(
                            delete(RosterCoverage).where(
                                RosterCoverage.plan_id == plan.id,
                                RosterCoverage.employee_id.in_(reg_emps),
                                RosterCoverage.date.in_(reg_dates),
                            )
                        )
                        for cov in proposal.proposed_coverage:
                            if cov.employee_id in reg_emps and cov.date in reg_dates:
                                db.add(
                                    RosterCoverage(
                                        plan_id=plan.id,
                                        date=cov.date,
                                        employee_id=cov.employee_id,
                                        process_id=cov.process_id,
                                    )
                                )
                    db.flush()
                    _reconcile_plan_issues(db, plan)

        auto_res = run_autopilot_on_plan(db, plan, trigger_reason=trigger_reason, actor=actor)
        summary_msg = f"Auto: Re-checked {month} draft after {trigger_reason}."
        write_audit(db, actor, "autopilot.recheck", {"summary": summary_msg, "applied": auto_res["applied"]}, plan_id=plan.id)
        db.commit()
        results.append(
            {
                "month": month,
                "plan_id": plan.id,
                "recheck": recheck_res,
                "autopilot": auto_res,
            }
        )
    return results


def approve_staffing_proposal(
    db: Session,
    employee_id: int,
    process_id: int,
    month: str,
    actor: str,
) -> dict[str, Any]:
    """Create a BACKUP assignment from a staffing proposal and update affected drafts."""
    emp = db.get(Employee, employee_id)
    if not emp:
        raise ValueError(f"Employee {employee_id} not found")
    existing = db.execute(
        select(Assignment).where(
            Assignment.employee_id == employee_id,
            Assignment.process_id == process_id,
        )
    ).scalar_one_or_none()
    if existing is None:
        year, mon = map(int, month.split("-"))
        db.add(
            Assignment(
                employee_id=employee_id,
                process_id=process_id,
                type=AssignmentType.BACKUP,
                allocation_pct=100,
                start_date=dt.date(year, mon, 1),
            )
        )
        db.flush()
    msg = f"Assigned {emp.name} as backup for process #{process_id}."
    write_audit(db, actor, "proposal.staffing_approved", {"summary": msg, "employee_id": employee_id, "process_id": process_id})
    db.commit()
    on_domain_change_event(db, [month], trigger_reason=f"{emp.name} backup assignment", actor=actor, affected_employee_ids={employee_id})
    return {"employee_id": employee_id, "process_id": process_id, "summary": msg}


def approve_comp_off_proposal(
    db: Session,
    plan_id: int,
    employee_id: int,
    target_date: dt.date,
    actor: str,
) -> dict[str, Any]:
    """Schedule a proposed comp-off day on an unlocked WORK cell."""
    plan = db.get(RosterPlan, plan_id)
    if not plan:
        raise ValueError(f"Plan {plan_id} not found")
    ent = db.get(RosterEntry, (plan_id, employee_id, target_date))
    emp = db.get(Employee, employee_id)
    emp_name = emp.name if emp else f"Employee {employee_id}"
    if ent is not None:
        ent.status = EntryStatus.COMP_OFF
        ent.source = EntrySource.MANUAL
        ent.locked = True
        ent.note = "Comp-off approved"
        db.execute(
            delete(RosterCoverage).where(
                RosterCoverage.plan_id == plan_id,
                RosterCoverage.employee_id == employee_id,
                RosterCoverage.date == target_date,
            )
        )
    msg = f"Approved comp-off for {emp_name} on {format_plain_date(target_date)}."
    write_audit(db, actor, "proposal.comp_off_approved", {"summary": msg, "employee_id": employee_id, "date": target_date.isoformat()}, plan_id=plan_id)
    db.flush()
    _reconcile_plan_issues(db, plan)
    db.commit()
    return {"plan_id": plan_id, "employee_id": employee_id, "date": target_date.isoformat(), "summary": msg}
