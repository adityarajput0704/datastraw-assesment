"""Services for persisting validation issues, manual cell edits, and acknowledging issues."""

import datetime as dt
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.engines.calendar_engine import active_assignments_on, blocking_leave_on, is_employed
from app.engines.snapshot import Snapshot
from app.engines.validator import (
    ExistingIssueState,
    IssueResult,
    ValidationScope,
    reconcile_issue_states,
    validate,
)
from app.errors import AppError
from app.models.enums import (
    EntrySource,
    EntryStatus,
    IssueLevel,
    IssueSeverity,
    IssueState,
    PlanStatus,
)
from app.models.organization import Brand, Employee, Process
from app.models.roster import Issue, RosterCoverage, RosterEntry, RosterPlan
from app.repositories.snapshot_repo import build_snapshot, load_plan_entries_and_coverage
from app.services.audit import require_approval_role, write_audit
from app.services.month_guard import ensure_editable_month


def _issue_to_dict(iss: Issue) -> dict[str, Any]:
    return {
        "id": iss.id,
        "plan_id": iss.plan_id,
        "code": iss.code,
        "severity": iss.severity.value,
        "level": iss.level.value,
        "date": iss.date.isoformat() if iss.date else None,
        "employee_id": iss.employee_id,
        "brand_id": iss.brand_id,
        "process_id": iss.process_id,
        "message": iss.message,
        "details": iss.details,
        "fingerprint": iss.fingerprint,
        "state": iss.state.value,
        "ack_reason": iss.ack_reason,
        "ack_by": iss.ack_by,
    }


def apply_reconciliation_to_db(
    db: Session,
    plan_id: int,
    snapshot: Snapshot,
    entries: dict,
    coverage: list,
    scope: ValidationScope | None = None,
) -> dict[str, Any]:
    """Run ValidationEngine and reconcile DB Issue rows in-place by fingerprint."""
    new_results = validate(snapshot, entries, coverage, scope=scope)
    existing_rows = db.execute(select(Issue).where(Issue.plan_id == plan_id)).scalars().all()
    existing_by_fp = {row.fingerprint: row for row in existing_rows}

    existing_states = [
        ExistingIssueState(
            fingerprint=row.fingerprint,
            state=row.state.value,
            details_hash=row.details_hash,
            ack_reason=row.ack_reason,
            ack_by=row.ack_by,
            date=row.date,
            employee_id=row.employee_id,
            process_id=row.process_id,
            code=row.code,
        )
        for row in existing_rows
    ]

    diff = reconcile_issue_states(existing_states, new_results, scope=scope)
    reopened_set = set(diff.reopened_fingerprints)
    preserved_set = set(diff.preserved_ack_fingerprints)

    opened_dicts: list[dict[str, Any]] = []
    closed_dicts: list[dict[str, Any]] = []

    for ir in new_results:
        row = existing_by_fp.get(ir.fingerprint)
        if row is None:
            row = Issue(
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
            db.add(row)
            db.flush()
            opened_dicts.append(_issue_to_dict(row))
        else:
            row.message = ir.message
            row.details = ir.details
            row.details_hash = ir.details_hash
            row.severity = IssueSeverity(ir.severity)
            if ir.fingerprint in reopened_set:
                row.state = IssueState.OPEN
                row.ack_reason = None
                row.ack_by = None
                opened_dicts.append(_issue_to_dict(row))
            elif ir.fingerprint in preserved_set:
                row.state = IssueState.ACKNOWLEDGED

    for fp in diff.closed_fingerprints:
        row = existing_by_fp.get(fp)
        if row is not None and row.state != IssueState.RESOLVED:
            row.state = IssueState.RESOLVED
            closed_dicts.append(_issue_to_dict(row))

    return {
        "issues_opened": opened_dicts,
        "issues_closed": closed_dicts,
        "issues_unchanged_count": diff.unchanged_count,
    }


def apply_cell_edits(
    db: Session,
    plan: RosterPlan,
    edits: list[dict[str, Any]],
    expected_revision: int | None,
    actor: str,
) -> dict[str, Any]:
    """Apply manual cell edits, auto-lock cells, run delta validation, and log audit."""
    ensure_editable_month(plan.month)
    if plan.status != PlanStatus.DRAFT:
        raise AppError(
            code="PLAN_NOT_DRAFT",
            message=f"Plan {plan.id} is {plan.status.value}; create a revised draft to edit it.",
            status_code=409,
        )

    stats = dict(plan.solver_stats or {})
    cur_rev = int(stats.get("revision", 1))
    if expected_revision is not None and expected_revision != cur_rev:
        raise AppError(
            code="VERSION_CONFLICT",
            message="Plan was modified by someone else. Refresh and retry.",
            status_code=409,
            details={"expected_revision": expected_revision, "current_revision": cur_rev},
        )

    snapshot = build_snapshot(db, plan.month, plan_id=plan.id)
    month_dates = set(snapshot.dates)
    affected_dates: set[dt.date] = set()
    affected_emps: set[int] = set()
    affected_procs: set[int] = set()
    audit_changes: list[dict[str, Any]] = []

    for edit in edits:
        emp_id = int(edit["employee_id"])
        target_date: dt.date = edit["date"]
        new_status_str = str(edit["status"])
        call_in = bool(edit.get("call_in", False))
        note = edit.get("note")
        backup_proc_ids = edit.get("backup_process_ids")

        emp = snapshot.employees.get(emp_id)
        if emp is None or not emp.active:
            raise AppError("UNKNOWN_EMPLOYEE", f"Unknown employee {emp_id}", status_code=400)
        if target_date not in month_dates:
            raise AppError(
                "DATE_OUTSIDE_MONTH",
                f"Date {target_date.isoformat()} is outside {plan.month}",
                status_code=400,
            )
        if not is_employed(emp, target_date):
            raise AppError(
                "EMPLOYEE_NOT_EMPLOYED",
                f"{emp.name} is not employed on {target_date.isoformat()}",
                status_code=400,
            )
        if new_status_str not in ("WORK", "WEEKLY_OFF"):
            raise AppError(
                "INVALID_EDIT_STATUS",
                "Manual cell edits only support WORK or WEEKLY_OFF",
                status_code=400,
            )

        existing_entry = db.get(RosterEntry, (plan.id, emp_id, target_date))
        if existing_entry and existing_entry.status in (EntryStatus.LEAVE, EntryStatus.COMP_OFF):
            raise AppError(
                "FIXED_CELL_CANNOT_EDIT",
                f"Cell on {target_date.isoformat()} is a fixed {existing_entry.status.value} day; edit via Leaves.",
                status_code=400,
            )
        if blocking_leave_on(snapshot, emp_id, target_date) is not None and existing_entry and existing_entry.status in (EntryStatus.LEAVE, EntryStatus.COMP_OFF):
            raise AppError("FIXED_CELL_CANNOT_EDIT", "Cannot edit approved leave cell", status_code=400)

        old_status = existing_entry.status.value if existing_entry else None
        old_call_in = existing_entry.call_in if existing_entry else False

        if existing_entry:
            existing_entry.status = EntryStatus(new_status_str)
            existing_entry.locked = True
            existing_entry.call_in = call_in if new_status_str == "WORK" else False
            existing_entry.source = EntrySource.MANUAL
            if note is not None:
                existing_entry.note = note
        else:
            db.add(
                RosterEntry(
                    plan_id=plan.id,
                    employee_id=emp_id,
                    date=target_date,
                    status=EntryStatus(new_status_str),
                    locked=True,
                    call_in=call_in if new_status_str == "WORK" else False,
                    source=EntrySource.MANUAL,
                    note=note,
                )
            )

        # Update backup/shared coverage rows when specified (or clear if WEEKLY_OFF)
        if new_status_str == "WEEKLY_OFF" or backup_proc_ids is not None:
            existing_covs = db.execute(
                select(RosterCoverage).where(
                    RosterCoverage.plan_id == plan.id,
                    RosterCoverage.employee_id == emp_id,
                    RosterCoverage.date == target_date,
                )
            ).scalars().all()
            for cov in existing_covs:
                affected_procs.add(cov.process_id)
            db.execute(
                delete(RosterCoverage).where(
                    RosterCoverage.plan_id == plan.id,
                    RosterCoverage.employee_id == emp_id,
                    RosterCoverage.date == target_date,
                )
            )
            if new_status_str == "WORK" and backup_proc_ids:
                for pid in backup_proc_ids:
                    db.add(
                        RosterCoverage(
                            plan_id=plan.id,
                            date=target_date,
                            employee_id=emp_id,
                            process_id=int(pid),
                        )
                    )
                    affected_procs.add(int(pid))

        affected_emps.add(emp_id)
        max_k = emp.max_consecutive_days or int(snapshot.settings.get("max_consecutive_days", 6))
        for offset in range(-max_k, max_k + 1):
            cand = target_date + dt.timedelta(days=offset)
            if cand in month_dates:
                affected_dates.add(cand)
        for asgn in active_assignments_on(snapshot, emp_id, target_date):
            affected_procs.add(asgn.process_id)

        audit_changes.append(
            {
                "employee_id": emp_id,
                "date": target_date.isoformat(),
                "old_status": old_status,
                "new_status": new_status_str,
                "old_call_in": old_call_in,
                "new_call_in": call_in if new_status_str == "WORK" else False,
            }
        )

    stats["revision"] = cur_rev + 1
    plan.solver_stats = stats
    db.flush()

    # Rebuild snapshot (now reflects updated locked entries) and run delta validation
    updated_snapshot = build_snapshot(db, plan.month, plan_id=plan.id)
    entries, coverage = load_plan_entries_and_coverage(db, plan.id)
    scope = ValidationScope(
        dates=frozenset(affected_dates),
        employee_ids=frozenset(affected_emps),
        process_ids=frozenset(affected_procs),
    )
    diff = apply_reconciliation_to_db(db, plan.id, updated_snapshot, entries, coverage, scope=scope)

    write_audit(
        db,
        actor,
        "entries.edit",
        {"edits": audit_changes, "revision": stats["revision"]},
        plan_id=plan.id,
    )
    db.commit()

    return {
        "plan_id": plan.id,
        "revision": stats["revision"],
        "updated_count": len(edits),
        **diff,
    }


def set_cells_lock(
    db: Session,
    plan: RosterPlan,
    cells: list[dict[str, Any]],
    locked: bool,
    actor: str,
) -> dict[str, Any]:
    ensure_editable_month(plan.month)
    if plan.status != PlanStatus.DRAFT:
        raise AppError("PLAN_NOT_DRAFT", "Only DRAFT plans can be locked/unlocked", status_code=409)
    updated = 0
    for cell in cells:
        entry = db.get(RosterEntry, (plan.id, int(cell["employee_id"]), cell["date"]))
        if entry is not None:
            entry.locked = locked
            updated += 1
    write_audit(
        db,
        actor,
        "entries.lock",
        {"locked": locked, "count": updated},
        plan_id=plan.id,
    )
    db.commit()
    return {"plan_id": plan.id, "locked": locked, "updated_count": updated}


def list_enriched_issues(
    db: Session,
    plan_id: int,
    severity: IssueSeverity | None = None,
    state: IssueState | None = None,
    brand_id: int | None = None,
    process_id: int | None = None,
    pod_id: int | None = None,
    level: IssueLevel | None = None,
) -> list[dict[str, Any]]:
    stmt = select(Issue).where(Issue.plan_id == plan_id)
    if severity is not None:
        stmt = stmt.where(Issue.severity == severity)
    if state is not None:
        stmt = stmt.where(Issue.state == state)
    if brand_id is not None:
        stmt = stmt.where(Issue.brand_id == brand_id)
    if process_id is not None:
        stmt = stmt.where(Issue.process_id == process_id)
    if level is not None:
        stmt = stmt.where(Issue.level == level)

    issues = db.execute(stmt).scalars().all()
    emps = {e.id: e for e in db.execute(select(Employee)).scalars()}
    brands = {b.id: b for b in db.execute(select(Brand)).scalars()}
    procs = {p.id: p for p in db.execute(select(Process)).scalars()}

    sev_rank = {"BLOCKER": 0, "WARNING": 1, "INFO": 2}
    issues.sort(key=lambda i: (sev_rank.get(i.severity.value, 9), i.date or dt.date.max, i.id))

    result = []
    for iss in issues:
        emp = emps.get(iss.employee_id) if iss.employee_id else None
        brand = brands.get(iss.brand_id) if iss.brand_id else None
        proc = procs.get(iss.process_id) if iss.process_id else None
        resolved_pod = emp.pod_id if emp else (brand.pod_id if brand else None)
        if pod_id is not None and resolved_pod != pod_id:
            continue
        d = _issue_to_dict(iss)
        d["employee_name"] = emp.name if emp else None
        d["brand_name"] = brand.name if brand else None
        d["process_name"] = proc.name if proc else None
        d["pod_id"] = resolved_pod
        result.append(d)
    return result


def acknowledge_issue(
    db: Session,
    issue_id: int,
    reason: str | None,
    actor: str,
) -> dict[str, Any]:
    require_approval_role(actor)
    issue = db.get(Issue, issue_id)
    if not issue:
        raise AppError("ISSUE_NOT_FOUND", f"Issue {issue_id} not found", status_code=404)
    if issue.severity == IssueSeverity.BLOCKER and not (reason and reason.strip()):
        raise AppError(
            "REASON_REQUIRED",
            "A written reason is required to accept a BLOCKER issue",
            status_code=400,
        )
    issue.state = IssueState.ACKNOWLEDGED
    issue.ack_reason = reason.strip() if reason else "Seen"
    issue.ack_by = actor
    write_audit(
        db,
        actor,
        "issue.acknowledge",
        {"issue_id": issue.id, "code": issue.code, "reason": issue.ack_reason},
        plan_id=issue.plan_id,
    )
    db.commit()
    db.refresh(issue)
    return _issue_to_dict(issue)
