"""Services for what-if impact analysis, stale re-check, suggestions, repair, revision, export, and audit."""

import csv
import datetime as dt
import io
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.engines.calendar_engine import active_assignments_on, is_operating, required
from app.engines.repair import propose_repair
from app.engines.snapshot import CoverageCellData, CoverageRuleData, EntryData, LeaveData
from app.engines.suggestions import generate_suggestions
from app.engines.validator import (
    ValidationScope,
    compute_supply,
    reconcile_issue_states,
    validate,
    ExistingIssueState,
)
from app.errors import AppError
from app.models.enums import (
    AssignmentType,
    EntrySource,
    EntryStatus,
    IssueLevel,
    IssueSeverity,
    IssueState,
    LeaveStatus,
    PlanStatus,
)
from app.models.organization import Process
from app.models.roster import AuditLog, Issue, RosterCoverage, RosterEntry, RosterPlan
from app.models.staffing import Assignment, Leave
from app.repositories.snapshot_repo import build_snapshot, load_plan_entries_and_coverage
from app.services.audit import write_audit
from app.services.issue_service import acknowledge_issue, apply_reconciliation_to_db
from app.services.month_guard import ensure_editable_month
from app.services.plan_service import serialize_plan_summary


def analyze_impact(db: Session, plan: RosterPlan, body: dict[str, Any]) -> dict[str, Any]:
    """Simulate a proposed leave or coverage rule without persisting to DB (Section 9.2)."""
    base_snapshot = build_snapshot(db, plan.month, plan_id=plan.id)
    base_entries, base_coverage = load_plan_entries_and_coverage(db, plan.id)
    sim_entries = dict(base_entries)
    sim_coverage = list(base_coverage)

    affected_dates: set[dt.date] = set()
    affected_emps: set[int] = set()
    affected_procs: set[int] = set()

    extra_leaves: list[LeaveData] = []
    extra_rules: list[CoverageRuleData] = []
    month_dates = set(base_snapshot.dates)

    if body.get("type") == "leave":
        emp_id = body.get("employee_id")
        start_d = body.get("start_date")
        end_d = body.get("end_date")
        leave_type = body.get("leave_type", "PLANNED_LEAVE")

        if body.get("leave_id") is not None:
            lv = db.get(Leave, int(body["leave_id"]))
            if not lv:
                raise AppError("LEAVE_NOT_FOUND", f"Leave {body['leave_id']} not found", 404)
            emp_id = lv.employee_id
            start_d = lv.start_date
            end_d = lv.end_date
            leave_type = lv.type.value

        if emp_id is None or start_d is None or end_d is None:
            raise AppError("INVALID_IMPACT_REQUEST", "employee_id, start_date, end_date required", 400)

        extra_leaves.append(
            LeaveData(
                id=-999,
                employee_id=int(emp_id),
                start_date=start_d,
                end_date=end_d,
                type=leave_type,
                status="APPROVED",
            )
        )
        affected_emps.add(int(emp_id))
        cur = start_d
        while cur <= end_d:
            if cur in month_dates:
                affected_dates.add(cur)
                st = "COMP_OFF" if leave_type == "COMP_OFF" else "LEAVE"
                sim_entries[(int(emp_id), cur)] = EntryData(int(emp_id), cur, st)
                sim_coverage = [
                    c for c in sim_coverage if not (c.employee_id == int(emp_id) and c.date == cur)
                ]
                for a in active_assignments_on(base_snapshot, int(emp_id), cur):
                    affected_procs.add(a.process_id)
            cur += dt.timedelta(days=1)

    elif body.get("type") == "coverage_rule":
        proc_id = body.get("process_id")
        min_staff = body.get("min_staff")
        if proc_id is None or min_staff is None:
            raise AppError("INVALID_IMPACT_REQUEST", "process_id and min_staff required", 400)
        extra_rules.append(
            CoverageRuleData(
                process_id=int(proc_id),
                weekday=body.get("weekday"),
                date=body.get("date"),
                min_staff=int(min_staff),
            )
        )
        affected_procs.add(int(proc_id))
        for d in base_snapshot.dates:
            if body.get("date") and d == body["date"]:
                affected_dates.add(d)
            elif body.get("weekday") is not None and d.weekday() == int(body["weekday"]):
                affected_dates.add(d)
            elif body.get("date") is None and body.get("weekday") is None:
                affected_dates.add(d)

    sim_snapshot = build_snapshot(
        db,
        plan.month,
        plan_id=plan.id,
        extra_leaves=extra_leaves or None,
        extra_coverage_rules=extra_rules or None,
    )

    before_issues = validate(base_snapshot, base_entries, base_coverage)
    after_issues = validate(sim_snapshot, sim_entries, sim_coverage)
    before_fps = {i.fingerprint for i in before_issues}
    after_fps = {i.fingerprint for i in after_issues}

    opened = [
        {
            "code": i.code,
            "severity": i.severity,
            "date": i.date.isoformat() if i.date else None,
            "process_id": i.process_id,
            "brand_id": i.brand_id,
            "message": i.message,
        }
        for i in after_issues
        if i.fingerprint not in before_fps
    ]
    closed = [
        {
            "code": i.code,
            "severity": i.severity,
            "date": i.date.isoformat() if i.date else None,
            "process_id": i.process_id,
            "message": i.message,
        }
        for i in before_issues
        if i.fingerprint not in after_fps
    ]

    affected_brand_names = sorted(
        {
            sim_snapshot.brands[sim_snapshot.processes[pid].brand_id].name
            for pid in affected_procs
            if pid in sim_snapshot.processes and sim_snapshot.processes[pid].brand_id in sim_snapshot.brands
        }
    )
    affected_proc_names = sorted(
        {sim_snapshot.processes[pid].name for pid in affected_procs if pid in sim_snapshot.processes}
    )

    daily_supply_vs_required = []
    for pid in sorted(affected_procs):
        proc = sim_snapshot.processes.get(pid)
        if not proc:
            continue
        for d in sorted(affected_dates):
            req = required(sim_snapshot, proc, d)
            sup = compute_supply(sim_snapshot, pid, d, sim_entries, sim_coverage)
            daily_supply_vs_required.append(
                {
                    "process_id": pid,
                    "process": proc.name,
                    "date": d.isoformat(),
                    "required": req,
                    "supply": sup,
                }
            )

    return {
        "plan_id": plan.id,
        "issues_opened": opened,
        "issues_closed": closed,
        "affected_brands": affected_brand_names,
        "affected_processes": affected_proc_names,
        "affected_dates": [d.isoformat() for d in sorted(affected_dates)],
        "daily_supply_vs_required": daily_supply_vs_required,
    }


def preview_leave_impact(db: Session, leave_id: int) -> dict[str, Any]:
    """Explain what happens if an existing leave is approved."""
    lv = db.get(Leave, leave_id)
    if not lv:
        raise AppError("LEAVE_NOT_FOUND", f"Leave {leave_id} not found", status_code=404)
    return preview_leave_impact_draft(
        db,
        employee_id=lv.employee_id,
        start_date=lv.start_date,
        end_date=lv.end_date,
        leave_type=lv.type.value,
        leave_id=lv.id,
    )


def preview_leave_impact_draft(
    db: Session,
    employee_id: int,
    start_date: dt.date,
    end_date: dt.date,
    leave_type: str = "PLANNED_LEAVE",
    leave_id: int | None = None,
) -> dict[str, Any]:
    """Explain what happens if a leave (existing or draft) is approved: uncovered days, affected brands, and cover."""
    from app.engines.plain_text import format_plain_date, format_plain_date_list
    from app.models.organization import Employee

    emp = db.get(Employee, employee_id)
    emp_name = emp.name if emp else f"Employee {employee_id}"
    month = start_date.strftime("%Y-%m")

    plans = db.execute(
        select(RosterPlan)
        .where(RosterPlan.month == month)
        .order_by(RosterPlan.version.desc())
    ).scalars().all()
    plan = next((p for p in plans if p.status == PlanStatus.DRAFT), plans[0] if plans else None)
    if plan is None:
        return {
            "leave_id": leave_id,
            "employee_id": employee_id,
            "employee_name": emp_name,
            "has_plan": False,
            "affected_brands": [],
            "uncovered_days": [],
            "gap_days_count": 0,
            "best_cover_name": None,
            "impact_label": "Safe to approve",
            "best_cover_suggestions": [],
            "summary": f"No schedule built for {month} yet. Approving will block {emp_name} when the schedule is built.",
        }

    impact = analyze_impact(
        db,
        plan,
        {
            "type": "leave",
            "employee_id": employee_id,
            "start_date": start_date,
            "end_date": end_date,
            "leave_type": leave_type,
        },
    )

    # Build post-leave simulated state to extract best cover suggestions for uncovered days
    base_snapshot = build_snapshot(db, plan.month, plan_id=plan.id)
    base_entries, base_coverage = load_plan_entries_and_coverage(db, plan.id)
    sim_entries = dict(base_entries)
    sim_coverage = list(base_coverage)
    month_dates = set(base_snapshot.dates)
    cur = start_date
    while cur <= end_date:
        if cur in month_dates:
            st = "COMP_OFF" if leave_type == "COMP_OFF" else "LEAVE"
            sim_entries[(employee_id, cur)] = EntryData(employee_id, cur, st)
            sim_coverage = [
                c for c in sim_coverage if not (c.employee_id == employee_id and c.date == cur)
            ]
        cur += dt.timedelta(days=1)

    sim_snapshot = build_snapshot(
        db,
        plan.month,
        plan_id=plan.id,
        extra_leaves=[
            LeaveData(
                id=leave_id or -999,
                employee_id=employee_id,
                start_date=start_date,
                end_date=end_date,
                type=leave_type,
                status="APPROVED",
            )
        ],
    )

    uncovered_days: list[dict[str, Any]] = []
    seen_sug_keys: set[tuple[str, int | None]] = set()
    best_cover_suggestions: list[dict[str, Any]] = []

    for row in impact["daily_supply_vs_required"]:
        if row["supply"] >= row["required"]:
            continue
        d_obj = dt.date.fromisoformat(row["date"])
        uncovered_days.append(
            {
                "date": row["date"],
                "date_label": format_plain_date(d_obj),
                "process_id": row["process_id"],
                "process": row["process"],
                "supply": row["supply"],
                "required": row["required"],
            }
        )
        sugs = generate_suggestions(
            {
                "code": "COVERAGE_GAP",
                "process_id": row["process_id"],
                "employee_id": employee_id,
                "date": row["date"],
            },
            sim_snapshot,
            sim_entries,
            sim_coverage,
        )
        for s in sugs:
            if s.type in ("USE_BACKUP", "BORROW_FROM_POD") and s.new_blockers == 0:
                emp_cov_id = None
                if s.changes.get("add_coverage"):
                    emp_cov_id = int(s.changes["add_coverage"][0]["employee_id"])
                key = (s.type, emp_cov_id)
                if key not in seen_sug_keys:
                    seen_sug_keys.add(key)
                    cov_emp_name = (
                        sim_snapshot.employees[emp_cov_id].name
                        if emp_cov_id and emp_cov_id in sim_snapshot.employees
                        else None
                    )
                    best_cover_suggestions.append(
                        {
                            "id": s.id,
                            "type": s.type,
                            "label": s.label,
                            "description": s.description,
                            "cover_employee_id": emp_cov_id,
                            "cover_employee_name": cov_emp_name,
                            "new_blockers": s.new_blockers,
                        }
                    )

    uncov_dates = sorted({dt.date.fromisoformat(u["date"]) for u in uncovered_days})
    brands_text = ", ".join(impact["affected_brands"]) if impact["affected_brands"] else "no client"
    cover_name = (
        best_cover_suggestions[0]["cover_employee_name"]
        if best_cover_suggestions and best_cover_suggestions[0]["cover_employee_name"]
        else None
    )
    if uncov_dates:
        cover_note = f" Suggested cover: {cover_name}." if cover_name else " No backup cover is available."
        summary = (
            f"Approving this leaves {brands_text} with nobody on "
            f"{format_plain_date_list(uncov_dates)}.{cover_note}"
        )
        impact_label = (
            f"Creates a gap: suggested cover {cover_name}"
            if cover_name
            else f"Creates a gap on {len(uncov_dates)} day(s)"
        )
    else:
        summary = f"Approving this causes no uncovered days for {brands_text}."
        impact_label = "Safe to approve"

    return {
        "leave_id": leave_id,
        "plan_id": plan.id,
        "employee_id": employee_id,
        "employee_name": emp_name,
        "has_plan": True,
        "affected_brands": impact["affected_brands"],
        "uncovered_days": uncovered_days,
        "gap_days_count": len(uncov_dates),
        "best_cover_name": cover_name,
        "impact_label": impact_label,
        "best_cover_suggestions": best_cover_suggestions,
        "summary": summary,
    }


def recheck_plan(db: Session, plan: RosterPlan, actor: str) -> dict[str, Any]:
    """Re-run full validation on current DB state and update input_hash (Section 8.6)."""
    ensure_editable_month(plan.month)
    from app.engines.calendar_engine import classify_all

    snapshot = build_snapshot(db, plan.month, plan_id=plan.id)
    # For DRAFT plans, sync fixed facts (e.g. newly approved LEAVE/COMP_OFF or outside employment dates)
    if plan.status == PlanStatus.DRAFT:
        classifications = classify_all(snapshot)
        for (emp_id, target_date), cls in classifications.items():
            ent = db.get(RosterEntry, (plan.id, emp_id, target_date))
            if cls.status is None:
                if ent is not None:
                    db.delete(ent)
            elif cls.status in ("LEAVE", "COMP_OFF"):
                if ent is not None:
                    ent.status = EntryStatus(cls.status)
                    ent.locked = False
                    ent.call_in = False
                    ent.source = EntrySource.AUTO
                else:
                    db.add(
                        RosterEntry(
                            plan_id=plan.id,
                            employee_id=emp_id,
                            date=target_date,
                            status=EntryStatus(cls.status),
                            locked=False,
                            call_in=False,
                            source=EntrySource.AUTO,
                        )
                    )
                db.execute(
                    delete(RosterCoverage).where(
                        RosterCoverage.plan_id == plan.id,
                        RosterCoverage.employee_id == emp_id,
                        RosterCoverage.date == target_date,
                    )
                )
        db.flush()

    entries, coverage = load_plan_entries_and_coverage(db, plan.id)
    plan.input_hash = snapshot.input_hash
    snapshot_fresh = build_snapshot(db, plan.month, plan_id=plan.id)
    diff = apply_reconciliation_to_db(db, plan.id, snapshot_fresh, entries, coverage, scope=None)
    write_audit(
        db,
        actor,
        "plan.recheck",
        {"plan_id": plan.id, "input_hash": plan.input_hash},
        plan_id=plan.id,
    )
    db.commit()
    return {
        "plan": serialize_plan_summary(db, plan),
        **diff,
    }


def revise_plan(db: Session, source_plan: RosterPlan, actor: str) -> dict[str, Any]:
    """Create a new DRAFT copy from a PUBLISHED or DRAFT plan (Section 9.5)."""
    ensure_editable_month(source_plan.month)
    max_ver = db.execute(
        select(func.coalesce(func.max(RosterPlan.version), 0)).where(
            RosterPlan.month == source_plan.month
        )
    ).scalar_one()
    next_ver = int(max_ver) + 1
    snapshot = build_snapshot(db, source_plan.month)

    new_plan = RosterPlan(
        month=source_plan.month,
        version=next_ver,
        name=f"{source_plan.month} Revised v{next_ver}",
        status=PlanStatus.DRAFT,
        parent_plan_id=source_plan.id,
        input_hash=snapshot.input_hash,
        solver_stats={**(source_plan.solver_stats or {}), "revision": 1},
    )
    db.add(new_plan)
    db.flush()

    src_entries = db.execute(
        select(RosterEntry).where(RosterEntry.plan_id == source_plan.id)
    ).scalars().all()
    for ent in src_entries:
        db.add(
            RosterEntry(
                plan_id=new_plan.id,
                employee_id=ent.employee_id,
                date=ent.date,
                status=ent.status,
                locked=ent.locked,
                call_in=ent.call_in,
                source=ent.source,
                note=ent.note,
            )
        )

    src_cov = db.execute(
        select(RosterCoverage).where(RosterCoverage.plan_id == source_plan.id)
    ).scalars().all()
    for cov in src_cov:
        db.add(
            RosterCoverage(
                plan_id=new_plan.id,
                date=cov.date,
                employee_id=cov.employee_id,
                process_id=cov.process_id,
            )
        )

    db.flush()
    entries, coverage = load_plan_entries_and_coverage(db, new_plan.id)
    apply_reconciliation_to_db(db, new_plan.id, snapshot, entries, coverage, scope=None)
    write_audit(
        db,
        actor,
        "plan.revise",
        {"new_plan_id": new_plan.id, "parent_plan_id": source_plan.id, "version": next_ver},
        plan_id=new_plan.id,
    )
    db.commit()
    return serialize_plan_summary(db, new_plan)


def get_issue_suggestions(db: Session, issue_id: int) -> list[dict[str, Any]]:
    issue = db.get(Issue, issue_id)
    if not issue:
        raise AppError("ISSUE_NOT_FOUND", f"Issue {issue_id} not found", 404)
    plan = db.get(RosterPlan, issue.plan_id)
    snapshot = build_snapshot(db, plan.month, plan_id=plan.id)
    entries, coverage = load_plan_entries_and_coverage(db, plan.id)

    issue_dict = {
        "id": issue.id,
        "code": issue.code,
        "process_id": issue.process_id,
        "employee_id": issue.employee_id,
        "date": issue.date.isoformat() if issue.date else None,
    }
    suggestions = generate_suggestions(issue_dict, snapshot, entries, coverage)
    return [
        {
            "id": s.id,
            "type": s.type,
            "label": s.label,
            "description": s.description,
            "new_blockers": s.new_blockers,
            "new_warnings": s.new_warnings,
            "issues_closed": s.issues_closed,
            "warning_labels": list(s.warning_labels),
            "changes": s.changes,
        }
        for s in suggestions
    ]


def apply_suggestion(
    db: Session,
    plan: RosterPlan,
    issue_id: int,
    suggestion_id: str,
    reason: str | None,
    actor: str,
) -> dict[str, Any]:
    ensure_editable_month(plan.month)
    if plan.status != PlanStatus.DRAFT:
        raise AppError("PLAN_NOT_DRAFT", "Only DRAFT plans can be modified", 409)

    suggestions = get_issue_suggestions(db, issue_id)
    chosen = next((s for s in suggestions if s["id"] == suggestion_id), None)
    if chosen is None:
        raise AppError("SUGGESTION_NOT_FOUND", f"Suggestion '{suggestion_id}' not found", 404)

    changes = chosen["changes"]
    if changes.get("action") == "ACCEPT_RISK":
        res = acknowledge_issue(db, issue_id, reason, actor)
        return {"applied": chosen["type"], "acknowledged": res, "issues_opened": [], "issues_closed": []}

    # Create temporary backup assignment if BORROW_FROM_POD
    if "create_backup_assignment" in changes:
        ba = changes["create_backup_assignment"]
        d_ba = dt.date.fromisoformat(ba["date"])
        exists = db.execute(
            select(Assignment).where(
                Assignment.employee_id == int(ba["employee_id"]),
                Assignment.process_id == int(ba["process_id"]),
            )
        ).scalar_one_or_none()
        if exists is None:
            db.add(
                Assignment(
                    employee_id=int(ba["employee_id"]),
                    process_id=int(ba["process_id"]),
                    type=AssignmentType.BACKUP,
                    allocation_pct=100,
                    start_date=d_ba,
                )
            )
            db.flush()

    # Move leave if MOVE_LEAVE
    if "move_leave" in changes:
        ml = changes["move_leave"]
        lv = db.get(Leave, int(ml["leave_id"]))
        if lv:
            old_s, old_e = lv.start_date, lv.end_date
            new_s = dt.date.fromisoformat(ml["start_date"])
            new_e = dt.date.fromisoformat(ml["end_date"])
            lv.start_date = new_s
            lv.end_date = new_e
            # Update roster entries for moved dates
            cur = old_s
            while cur <= old_e:
                ent = db.get(RosterEntry, (plan.id, lv.employee_id, cur))
                if ent and ent.status in (EntryStatus.LEAVE, EntryStatus.COMP_OFF):
                    ent.status = EntryStatus.WORK
                    ent.locked = True
                    ent.source = EntrySource.MANUAL
                cur += dt.timedelta(days=1)
            cur = new_s
            while cur <= new_e:
                ent = db.get(RosterEntry, (plan.id, lv.employee_id, cur))
                if ent:
                    ent.status = EntryStatus.COMP_OFF if lv.type.value == "COMP_OFF" else EntryStatus.LEAVE
                    ent.locked = False
                    ent.source = EntrySource.AUTO
                cur += dt.timedelta(days=1)
            db.flush()

    # Apply cell edits
    for ed in changes.get("edits", []):
        emp_id = int(ed["employee_id"])
        d_ed = dt.date.fromisoformat(ed["date"])
        ent = db.get(RosterEntry, (plan.id, emp_id, d_ed))
        if ent:
            ent.status = EntryStatus(ed["status"])
            ent.locked = True
            ent.call_in = bool(ed.get("call_in", False))
            ent.source = EntrySource.MANUAL
            if ed.get("note"):
                ent.note = ed["note"]
            if ent.status == EntryStatus.WEEKLY_OFF:
                db.execute(
                    delete(RosterCoverage).where(
                        RosterCoverage.plan_id == plan.id,
                        RosterCoverage.employee_id == emp_id,
                        RosterCoverage.date == d_ed,
                    )
                )

    # Apply coverage additions
    for cov in changes.get("add_coverage", []):
        d_cov = dt.date.fromisoformat(cov["date"])
        emp_id = int(cov["employee_id"])
        proc_id = int(cov["process_id"])
        existing_cov = db.execute(
            select(RosterCoverage).where(
                RosterCoverage.plan_id == plan.id,
                RosterCoverage.date == d_cov,
                RosterCoverage.employee_id == emp_id,
                RosterCoverage.process_id == proc_id,
            )
        ).scalar_one_or_none()
        if existing_cov is None:
            db.add(
                RosterCoverage(
                    plan_id=plan.id,
                    date=d_cov,
                    employee_id=emp_id,
                    process_id=proc_id,
                )
            )

    db.flush()
    snapshot = build_snapshot(db, plan.month, plan_id=plan.id)
    plan.input_hash = snapshot.input_hash
    entries, coverage = load_plan_entries_and_coverage(db, plan.id)
    diff = apply_reconciliation_to_db(db, plan.id, snapshot, entries, coverage, scope=None)

    write_audit(
        db,
        actor,
        "suggestion.apply",
        {"issue_id": issue_id, "suggestion_id": suggestion_id, "type": chosen["type"]},
        plan_id=plan.id,
    )
    db.commit()
    return {"applied": chosen["type"], **diff}


def run_repair_preview(
    db: Session,
    plan: RosterPlan,
    employee_ids: list[int],
    dates: list[dt.date],
) -> dict[str, Any]:
    ensure_editable_month(plan.month)
    if plan.status != PlanStatus.DRAFT:
        raise AppError("PLAN_NOT_DRAFT", "Repair only runs on DRAFT plans", 409)

    snapshot = build_snapshot(db, plan.month, plan_id=plan.id)
    entries, coverage = load_plan_entries_and_coverage(db, plan.id)

    # Default to open BLOCKER employees/dates if none supplied
    if not employee_ids and not dates:
        open_blockers = db.execute(
            select(Issue).where(
                Issue.plan_id == plan.id,
                Issue.severity == IssueSeverity.BLOCKER,
                Issue.state == IssueState.OPEN,
            )
        ).scalars().all()
        emp_set = {i.employee_id for i in open_blockers if i.employee_id is not None}
        proc_set = {i.process_id for i in open_blockers if i.process_id is not None}
        for a in snapshot.assignments:
            if a.process_id in proc_set:
                emp_set.add(a.employee_id)
        date_set = {i.date for i in open_blockers if i.date is not None}
    else:
        emp_set = set(employee_ids)
        date_set = set(dates)

    if not emp_set:
        emp_set = set(snapshot.employees.keys())
    if not date_set:
        date_set = set(snapshot.dates)

    proposal = propose_repair(snapshot, entries, coverage, emp_set, date_set)

    return {
        "plan_id": plan.id,
        "region_employee_ids": list(proposal.region_employee_ids),
        "region_dates": [d.isoformat() for d in proposal.region_dates],
        "changed_cells": [
            {
                "employee_id": c.employee_id,
                "employee_name": c.employee_name,
                "date": c.date.isoformat(),
                "old_status": c.old_status,
                "new_status": c.new_status,
            }
            for c in proposal.changed_cells
        ],
        "issues_opened": proposal.issues_opened,
        "issues_closed": proposal.issues_closed,
        "fairness_delta": proposal.fairness_delta,
        "stats": proposal.stats,
        "proposed_entries": [
            {
                "employee_id": e.employee_id,
                "date": e.date.isoformat(),
                "status": e.status,
                "locked": e.locked,
                "call_in": e.call_in,
                "source": e.source,
                "note": e.note,
            }
            for e in proposal.proposed_entries.values()
        ],
        "proposed_coverage": [
            {
                "date": c.date.isoformat(),
                "employee_id": c.employee_id,
                "process_id": c.process_id,
            }
            for c in proposal.proposed_coverage
        ],
    }


def apply_repair(
    db: Session,
    plan: RosterPlan,
    proposed_entries: list[dict[str, Any]],
    proposed_coverage: list[dict[str, Any]],
    actor: str,
) -> dict[str, Any]:
    ensure_editable_month(plan.month)
    if plan.status != PlanStatus.DRAFT:
        raise AppError("PLAN_NOT_DRAFT", "Repair can only be applied to a DRAFT plan", 409)

    for pe in proposed_entries:
        emp_id = int(pe["employee_id"])
        d_pe = dt.date.fromisoformat(pe["date"]) if isinstance(pe["date"], str) else pe["date"]
        ent = db.get(RosterEntry, (plan.id, emp_id, d_pe))
        if ent is None:
            db.add(
                RosterEntry(
                    plan_id=plan.id,
                    employee_id=emp_id,
                    date=d_pe,
                    status=EntryStatus(pe["status"]),
                    locked=bool(pe.get("locked", False)),
                    call_in=bool(pe.get("call_in", False)),
                    source=EntrySource(pe.get("source", "AUTO")),
                    note=pe.get("note"),
                )
            )
        elif not ent.locked:
            ent.status = EntryStatus(pe["status"])
            ent.call_in = bool(pe.get("call_in", False))
            ent.source = EntrySource(pe.get("source", "AUTO"))

    db.execute(delete(RosterCoverage).where(RosterCoverage.plan_id == plan.id))
    for pc in proposed_coverage:
        d_pc = dt.date.fromisoformat(pc["date"]) if isinstance(pc["date"], str) else pc["date"]
        db.add(
            RosterCoverage(
                plan_id=plan.id,
                date=d_pc,
                employee_id=int(pc["employee_id"]),
                process_id=int(pc["process_id"]),
            )
        )

    db.flush()
    snapshot = build_snapshot(db, plan.month, plan_id=plan.id)
    plan.input_hash = snapshot.input_hash
    entries, coverage = load_plan_entries_and_coverage(db, plan.id)
    diff = apply_reconciliation_to_db(db, plan.id, snapshot, entries, coverage, scope=None)
    write_audit(db, actor, "plan.repair.apply", {"plan_id": plan.id}, plan_id=plan.id)
    db.commit()
    return {"plan": serialize_plan_summary(db, plan), **diff}


def export_plan_csv(db: Session, plan: RosterPlan) -> str:
    snapshot = build_snapshot(db, plan.month, plan_id=plan.id)
    entries, coverage = load_plan_entries_and_coverage(db, plan.id)
    cov_map: dict[tuple[int, dt.date], list[str]] = {}
    for c in coverage:
        proc = snapshot.processes.get(c.process_id)
        if proc:
            cov_map.setdefault((c.employee_id, c.date), []).append(proc.name)

    buf = io.StringIO()
    writer = csv.writer(buf)
    header = ["Employee Code", "Employee Name", "Pod", "Role"] + [d.isoformat() for d in snapshot.dates]
    writer.writerow(header)

    for emp in sorted(snapshot.employees.values(), key=lambda e: (e.pod_id, e.code)):
        if not emp.active:
            continue
        pod_name = snapshot.pods[emp.pod_id].name if emp.pod_id in snapshot.pods else ""
        row = [emp.code, emp.name, pod_name, emp.role]
        for d in snapshot.dates:
            ent = entries.get((emp.id, d))
            if ent is None:
                row.append("")
            else:
                val = ent.status
                if ent.call_in:
                    val += " (CALL_IN)"
                if ent.locked:
                    val += " [LOCKED]"
                covs = cov_map.get((emp.id, d), [])
                if covs:
                    val += f" [{','.join(covs)}]"
                row.append(val)
        writer.writerow(row)
    return buf.getvalue()
