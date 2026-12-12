"""Services for persisting validation issues, manual cell edits, and acknowledging issues."""

import datetime as dt
from typing import Any

from sqlalchemy import delete, or_, select
from sqlalchemy.orm import Session

from app.engines.calendar_engine import active_assignments_on, blocking_leave_on, is_employed
from app.engines.plain_text import (
    PLAIN_CODE_TITLES,
    classify_issue_kind,
    format_plain_date,
    format_plain_date_list,
)
from app.engines.snapshot import Snapshot
from app.engines.suggestions import generate_suggestions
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
        "kind": classify_issue_kind(iss.code, iss.details),
        "severity": iss.severity.value,
        "level": iss.level.value,
        "date": iss.date.isoformat() if iss.date else None,
        "date_label": format_plain_date(iss.date) if iss.date else None,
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
    plan = db.get(RosterPlan, issue.plan_id)
    if plan:
        ensure_editable_month(plan.month)
    if issue.severity == IssueSeverity.BLOCKER and not (reason and reason.strip()):
        raise AppError(
            "REASON_REQUIRED",
            "Please write why it is OK to leave this problem as is.",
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


def acknowledge_issue_group(
    db: Session,
    plan: RosterPlan,
    issue_ids: list[int],
    reason: str | None,
    actor: str,
) -> dict[str, Any]:
    """Acknowledge all issues in a grouped card with a single written reason."""
    require_approval_role(actor)
    ensure_editable_month(plan.month)
    issues = db.execute(
        select(Issue).where(Issue.plan_id == plan.id, Issue.id.in_(issue_ids))
    ).scalars().all()
    if not issues:
        raise AppError("ISSUE_NOT_FOUND", "No matching issues found", status_code=404)
    has_blocker = any(i.severity == IssueSeverity.BLOCKER for i in issues)
    if has_blocker and not (reason and reason.strip()):
        raise AppError(
            "REASON_REQUIRED",
            "Please write why it is OK to leave this problem as is.",
            status_code=400,
        )
    clean_reason = reason.strip() if reason else "Seen"
    for iss in issues:
        iss.state = IssueState.ACKNOWLEDGED
        iss.ack_reason = clean_reason
        iss.ack_by = actor
    write_audit(
        db,
        actor,
        "issue_group.acknowledge",
        {"issue_ids": [i.id for i in issues], "reason": clean_reason},
        plan_id=plan.id,
    )
    db.commit()
    return {"acknowledged_count": len(issues), "reason": clean_reason}


def _build_group_copy(
    items: list[Issue],
    brand_name: str | None,
    proc_name: str | None,
    emp_name: str | None,
) -> tuple[str, str]:
    rep = items[0]
    cause = (rep.details or {}).get("cause", rep.code)
    dates = sorted({i.date for i in items if i.date is not None})
    dates_text = format_plain_date_list(dates)
    day_word = "1 day" if len(dates) == 1 else f"{len(dates)} days"
    process_ids = {i.process_id for i in items if i.process_id is not None}
    if len(process_ids) > 1:
        subject = brand_name or proc_name or emp_name or "This schedule"
    else:
        subject = proc_name or brand_name or emp_name or "This schedule"

    if rep.code == "PENDING_LEAVE_RISK":
        title = f"{emp_name or 'Someone'}'s pending leave would leave {subject} uncovered ({day_word})"
        explanation = (
            f"This leave is not approved yet. If you approve it, {subject} has nobody "
            f"working on {dates_text}."
        )
        return title, explanation

    if rep.code == "PROCESS_UNSTAFFED":
        if cause == "EMPLOYEE_LEFT":
            who = (rep.details or {}).get("employee_name") or emp_name or "the assigned person"
            left_iso = (rep.details or {}).get("left_on")
            left_lbl = format_plain_date(dt.date.fromisoformat(left_iso)) if left_iso else "recently"
            title = f"{subject} has nobody working on {day_word}"
            explanation = f"{who}'s last working day was {left_lbl}, so nobody is assigned on {dates_text}."
        elif cause == "EMPLOYEE_NOT_STARTED":
            who = (rep.details or {}).get("employee_name") or emp_name or "the new hire"
            start_iso = (rep.details or {}).get("starts_on")
            start_lbl = format_plain_date(dt.date.fromisoformat(start_iso)) if start_iso else "later"
            title = f"{subject} has nobody working on {day_word}"
            explanation = f"{who} does not start until {start_lbl}, leaving {dates_text} uncovered."
        else:
            title = f"{subject} has nobody assigned ({day_word})"
            explanation = f"Nobody is assigned to {subject} on {dates_text}. Assign someone in Team & Rules."
        return title, explanation

    if rep.code in ("COVERAGE_GAP", "UNAVOIDABLE_GAP"):
        who = (rep.details or {}).get("employee_name") or emp_name or "The assigned person"
        needed = (rep.details or {}).get("needed", 1)
        working = (rep.details or {}).get("working", 0)
        if working == 0:
            title = f"{subject} has nobody working on {day_word}"
        else:
            title = f"{subject} is short {needed - working} person on {day_word}"

        if cause == "LEAVE_BLOCKS":
            explanation = f"{who} is on approved leave on {dates_text}."
        elif cause == "WEEKLY_OFF":
            explanation = f"{who} is on weekly off on {dates_text}."
        else:
            explanation = f"{who} is off on {dates_text}."
        return title, explanation

    if rep.code == "PROCESS_UNDERSTAFFED":
        needed = (rep.details or {}).get("needed", 2)
        assigned = (rep.details or {}).get("assigned", 1)
        title = f"{subject} needs {needed} people but only {assigned} assigned"
        explanation = f"Assign at least {needed - assigned} more person(s) to {subject} in Team & Rules (affects {dates_text})."
        return title, explanation

    if rep.code == "EMPLOYEE_UNASSIGNED":
        title = f"{emp_name or 'An employee'} has no client work assigned"
        explanation = f"{emp_name or 'This person'} has no active client assignment this month. Assign them in Team & Rules."
        return title, explanation

    if rep.code == "WEEKLY_OFF_MISSING":
        title = f"{emp_name or 'Employee'} is missing a weekly off"
        explanation = f"{emp_name or 'This person'} needs a weekly rest day in the week of {dates_text}."
        return title, explanation

    if rep.code == "MAX_CONSECUTIVE_EXCEEDED":
        title = f"{emp_name or 'Employee'} works too many days in a row ({day_word})"
        explanation = f"{emp_name or 'This person'} goes over the consecutive working-day limit on {dates_text}."
        return title, explanation

    if rep.code == "WORK_ON_CLOSED_DAY":
        title = f"{emp_name or 'Employee'} is scheduled on a closed day ({day_word})"
        explanation = f"{emp_name or 'This person'} is marked Working when their client work is closed on {dates_text}."
        return title, explanation

    if rep.code == "STALE_PLAN":
        title = "Team or leave data changed since this draft was built"
        explanation = "Click Check again so the schedule reflects your latest leaves and rules."
        return title, explanation

    plain_t = PLAIN_CODE_TITLES.get(rep.code, rep.code.replace("_", " ").lower().capitalize())
    title = f"{subject}: {plain_t}" + (f" ({day_word})" if dates else "")
    return title, rep.message


def list_grouped_issues(
    db: Session,
    plan: RosterPlan,
    kind: str | None = None,
    state: IssueState | None = None,
    brand_id: int | None = None,
    pod_id: int | None = None,
    include_info: bool = False,
) -> dict[str, Any]:
    """Group issues by (brand/process, cause) with plain-English titles and ranked fixes."""
    stmt = select(Issue).where(Issue.plan_id == plan.id)
    if state is not None:
        stmt = stmt.where(Issue.state == state)
    if brand_id is not None:
        stmt = stmt.where(Issue.brand_id == brand_id)
    if not include_info:
        # Default cards: publishing blockers plus pending-leave risks the manager must decide.
        stmt = stmt.where(
            or_(
                Issue.severity == IssueSeverity.BLOCKER,
                Issue.code == "PENDING_LEAVE_RISK",
            )
        )

    all_issues = db.execute(stmt).scalars().all()
    emps = {e.id: e for e in db.execute(select(Employee)).scalars()}
    brands = {b.id: b for b in db.execute(select(Brand)).scalars()}
    procs = {p.id: p for p in db.execute(select(Process)).scalars()}

    snapshot = build_snapshot(db, plan.month, plan_id=plan.id)
    entries, coverage = load_plan_entries_and_coverage(db, plan.id)

    # Count setup vs schedule across all active (state-filtered) issues before kind filter
    groups_map: dict[tuple, list[Issue]] = {}
    for iss in all_issues:
        emp = emps.get(iss.employee_id) if iss.employee_id else None
        brand = brands.get(iss.brand_id) if iss.brand_id else None
        resolved_pod = emp.pod_id if emp else (brand.pod_id if brand else None)
        if pod_id is not None and resolved_pod != pod_id:
            continue

        iss_kind = classify_issue_kind(iss.code, iss.details)
        cause = (iss.details or {}).get("cause", iss.code)
        collapse_process = iss.code in (
            "COVERAGE_GAP",
            "UNAVOIDABLE_GAP",
            "PROCESS_UNSTAFFED",
            "PENDING_LEAVE_RISK",
        ) and cause not in ("NO_ASSIGNED_STAFF", "INSUFFICIENT_ASSIGNMENTS")
        process_key = None if collapse_process else iss.process_id
        emp_key = iss.employee_id if iss.process_id is None else (
            iss.employee_id if cause in ("EMPLOYEE_LEFT", "EMPLOYEE_NOT_STARTED", "LEAVE_BLOCKS", "PENDING_LEAVE_RISK") else None
        )
        gkey = (iss_kind, iss.code, cause, iss.brand_id, process_key, emp_key)
        groups_map.setdefault(gkey, []).append(iss)

    setup_count = 0
    schedule_count = 0
    grouped: list[dict[str, Any]] = []

    sev_rank = {"BLOCKER": 0, "WARNING": 1, "INFO": 2}
    for gkey, items in groups_map.items():
        items.sort(key=lambda i: (i.date or dt.date.max, i.id))
        iss_kind = gkey[0]
        if iss_kind == "SETUP":
            setup_count += 1
        else:
            schedule_count += 1
        if kind is not None and iss_kind != kind.upper():
            continue

        rep = items[0]
        brand = brands.get(rep.brand_id) if rep.brand_id else None
        proc = procs.get(rep.process_id) if rep.process_id else None
        emp = emps.get(rep.employee_id) if rep.employee_id else None
        brand_name = brand.name if brand else None
        proc_name = proc.name if proc else None
        emp_name = emp.name if emp else (rep.details or {}).get("employee_name")

        title, explanation = _build_group_copy(items, brand_name, proc_name, emp_name)
        dates = sorted({i.date for i in items if i.date is not None})

        # Setup target vs Schedule ranked suggestions
        recommended_fix = None
        other_fixes: list[dict[str, Any]] = []
        setup_target_tab = None
        setup_action_label = None

        if iss_kind == "SETUP":
            setup_target_tab = "Assignments"
            if rep.code == "PROCESS_UNSTAFFED":
                setup_action_label = f"Assign someone to {proc_name or 'this work'}"
            elif rep.code == "PROCESS_UNDERSTAFFED":
                setup_action_label = f"Assign more staff to {proc_name or 'this work'}"
            elif rep.code == "EMPLOYEE_UNASSIGNED":
                setup_action_label = f"Assign {emp_name or 'employee'} to a client"
            else:
                setup_action_label = "Update shift times in Team & Rules"
        elif rep.state == IssueState.OPEN and rep.process_id is not None and rep.date is not None:
            rep_dict = {
                "id": rep.id,
                "code": rep.code,
                "process_id": rep.process_id,
                "employee_id": rep.employee_id,
                "date": rep.date.isoformat(),
            }
            all_sugs = generate_suggestions(rep_dict, snapshot, entries, coverage)
            actionable = [s for s in all_sugs if s.type != "ACCEPT_RISK"]
            sugs = actionable or all_sugs
            formatted_sugs = []
            for s in sugs:
                warn_text = f" ({', '.join(s.warning_labels)})" if s.warning_labels else ""
                formatted_sugs.append(
                    {
                        "id": s.id,
                        "issue_id": rep.id,
                        "type": s.type,
                        "label": s.label,
                        "preview": f"{s.description}{warn_text}",
                        "new_blockers": s.new_blockers,
                        "new_warnings": s.new_warnings,
                    }
                )
            if formatted_sugs:
                recommended_fix = formatted_sugs[0]
                other_fixes = formatted_sugs[1:] if actionable else []

        highlight_cells = []
        for it in items:
            if it.date is not None and it.employee_id is not None:
                highlight_cells.append({"employee_id": it.employee_id, "date": it.date.isoformat()})

        process_ids = {i.process_id for i in items if i.process_id is not None}
        out_process_id = None if len(process_ids) != 1 else next(iter(process_ids))
        out_process_name = None if len(process_ids) != 1 else proc_name

        grouped.append(
            {
                "group_id": f"{gkey[1]}:{gkey[2]}:{gkey[3] or 0}:{gkey[4] or 0}:{gkey[5] or 0}",
                "kind": iss_kind,
                "severity": rep.severity.value,
                "code": rep.code,
                "cause": (rep.details or {}).get("cause", rep.code),
                "state": rep.state.value,
                "brand_id": rep.brand_id,
                "brand_name": brand_name,
                "process_id": out_process_id,
                "process_name": out_process_name,
                "employee_id": rep.employee_id,
                "employee_name": emp_name,
                "title": title,
                "explanation": explanation,
                "dates": [d.isoformat() for d in dates],
                "date_labels": [format_plain_date(d) for d in dates],
                "day_count": len(dates) if dates else 1,
                "issue_ids": [i.id for i in items],
                "highlight_cells": highlight_cells,
                "recommended_fix": recommended_fix,
                "other_fixes": other_fixes,
                "setup_target_tab": setup_target_tab,
                "setup_action_label": setup_action_label,
                "ack_reason": rep.ack_reason,
                "ack_by": rep.ack_by,
            }
        )

    grouped.sort(
        key=lambda g: (
            0 if g["kind"] == "SETUP" else 1,
            sev_rank.get(g["severity"], 9),
            g["dates"][0] if g["dates"] else "9999-99-99",
        )
    )

    return {
        "plan_id": plan.id,
        "setup_count": setup_count,
        "schedule_count": schedule_count,
        "total_groups": len(grouped),
        "groups": grouped,
    }
