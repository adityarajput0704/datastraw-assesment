"""Approvals Inbox & In-app Notifications service."""

import datetime as dt
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.engines.autopilot import propose_comp_off_dates, propose_staffing_for_unstaffed
from app.engines.plain_text import format_plain_date
from app.models.enums import IssueState, LeaveStatus, PlanStatus
from app.models.organization import Brand, Employee, Pod, Process
from app.models.roster import AuditLog, Issue, Notification, RosterPlan
from app.models.staffing import Leave
from app.repositories.snapshot_repo import build_snapshot, load_plan_entries_and_coverage
from app.services.audit import write_audit
from app.services.autopilot_service import approve_comp_off_proposal, approve_staffing_proposal
from app.services.issue_service import list_grouped_issues
from app.services.permissions import (
    ActorContext,
    pod_brand_ids,
    pod_employee_ids,
    require_employee_in_pod,
    require_not_team_member,
    require_ops_manager,
)


def create_notification(
    db: Session,
    recipient_role: str,
    title: str,
    message: str,
    pod_id: int | None = None,
    employee_id: int | None = None,
    action_url: str | None = None,
) -> Notification:
    notif = Notification(
        recipient_role=recipient_role,
        pod_id=pod_id,
        employee_id=employee_id,
        title=title,
        message=message,
        action_url=action_url,
    )
    db.add(notif)
    db.flush()
    return notif


def list_notifications(db: Session, ctx: ActorContext, limit: int = 30) -> dict[str, Any]:
    stmt = select(Notification).order_by(Notification.id.desc()).limit(limit)
    rows = db.execute(stmt).scalars().all()
    filtered = []
    for n in rows:
        if ctx.is_team_member:
            if n.employee_id != ctx.employee_id:
                continue
        elif ctx.is_pod_lead:
            if n.recipient_role not in ("POD_LEAD", "ALL"):
                continue
            if n.pod_id is not None and ctx.pod_id is not None and n.pod_id != ctx.pod_id:
                continue
        filtered.append(
            {
                "id": n.id,
                "title": n.title,
                "message": n.message,
                "action_url": n.action_url,
                "is_read": n.is_read,
                "created_at": n.created_at.isoformat() if n.created_at else None,
            }
        )
    unread_count = sum(1 for item in filtered if not item["is_read"])
    return {"items": filtered, "unread_count": unread_count}


def mark_notifications_read(
    db: Session,
    ctx: ActorContext,
    notification_ids: list[int] | None = None,
) -> dict[str, Any]:
    stmt = select(Notification).where(Notification.is_read.is_(False))
    if notification_ids:
        stmt = stmt.where(Notification.id.in_(notification_ids))
    rows = db.execute(stmt).scalars().all()
    updated = 0
    for n in rows:
        if ctx.is_team_member and n.employee_id != ctx.employee_id:
            continue
        if ctx.is_pod_lead and n.pod_id is not None and ctx.pod_id is not None and n.pod_id != ctx.pod_id:
            continue
        n.is_read = True
        updated += 1
    db.commit()
    return {"marked_read": updated}


def get_inbox(db: Session, month: str, ctx: ActorContext) -> dict[str, Any]:
    """Build the 'Needs your decision' inbox for the current role and month."""
    require_not_team_member(ctx, "Team members do not have manager approval items.")

    plan = db.execute(
        select(RosterPlan)
        .where(RosterPlan.month == month, RosterPlan.status != PlanStatus.ARCHIVED)
        .order_by(RosterPlan.version.desc())
        .limit(1)
    ).scalar_one_or_none()

    # 1. Done for you (auto-applied safe fixes)
    done_for_you: list[dict[str, Any]] = []
    if plan is not None:
        auto_rows = db.execute(
            select(AuditLog)
            .where(AuditLog.plan_id == plan.id, AuditLog.action.like("autopilot.%"))
            .order_by(AuditLog.id.desc())
            .limit(10)
        ).scalars().all()
        for row in auto_rows:
            payload = row.payload or {}
            summary = payload.get("summary") or f"Auto-updated {month} schedule."
            done_for_you.append(
                {
                    "id": f"auto-{row.id}",
                    "kind": "auto_fix",
                    "summary": summary,
                    "ts": row.ts.isoformat() if row.ts else None,
                }
            )

    # 2. Waiting for approval (pending leaves, staffing proposals, comp-off proposals)
    waiting_for_approval: list[dict[str, Any]] = []
    allowed_emp_ids = pod_employee_ids(db, ctx.pod_id) if ctx.is_pod_lead and ctx.pod_id else None
    allowed_brand_ids = pod_brand_ids(db, ctx.pod_id) if ctx.is_pod_lead and ctx.pod_id else None

    pending_leaves = db.execute(
        select(Leave).where(Leave.status == LeaveStatus.PENDING).order_by(Leave.start_date)
    ).scalars().all()

    from app.services.change_service import preview_leave_impact

    for lv in pending_leaves:
        if allowed_emp_ids is not None and lv.employee_id not in allowed_emp_ids:
            continue
        emp = db.get(Employee, lv.employee_id)
        emp_name = emp.name if emp else f"Team member {lv.employee_id}"
        impact = preview_leave_impact(db, lv.id)
        if impact.get("gap_days_count", 0) == 0:
            impact_label = "Safe to approve"
            rec_label = "Approve leave"
            action_key = "approve"
        else:
            best_cov = impact.get("best_cover_name")
            impact_label = (
                f"Creates a gap: suggested cover {best_cov}"
                if best_cov
                else f"Creates a gap on {impact.get('gap_days_count')} day(s)"
            )
            rec_label = f"Approve and cover with {best_cov}" if best_cov else "Approve anyway"
            action_key = "approve_and_cover" if best_cov else "approve"

        waiting_for_approval.append(
            {
                "id": f"leave-{lv.id}",
                "kind": "leave",
                "leave_id": lv.id,
                "employee_id": lv.employee_id,
                "title": f"{emp_name} requested leave ({format_plain_date(lv.start_date)} to {format_plain_date(lv.end_date)})",
                "summary": impact.get("summary") or impact_label,
                "badge": impact_label,
                "recommended_label": rec_label,
                "recommended_action": action_key,
                "other_options": [
                    {"label": "Reject request", "action": "reject"},
                    {"label": "Approve without cover", "action": "approve"},
                ],
            }
        )

    if plan is not None:
        snapshot = build_snapshot(db, plan.month, plan_id=plan.id)
        entries, coverage = load_plan_entries_and_coverage(db, plan.id)

        # Staffing proposals for unstaffed processes (OPS_MANAGER)
        if ctx.is_ops_manager:
            open_setup_issues = db.execute(
                select(Issue).where(
                    Issue.plan_id == plan.id,
                    Issue.state == IssueState.OPEN,
                    Issue.code.in_(("PROCESS_UNSTAFFED", "PROCESS_UNDERSTAFFED")),
                )
            ).scalars().all()
            seen_procs: set[int] = set()
            for iss in open_setup_issues:
                if iss.process_id is None or iss.process_id in seen_procs:
                    continue
                seen_procs.add(iss.process_id)
                props = propose_staffing_for_unstaffed(snapshot, iss.process_id, limit=3)
                if not props:
                    continue
                top = props[0]
                waiting_for_approval.append(
                    {
                        "id": f"staffing-{iss.process_id}",
                        "kind": "staffing_proposal",
                        "process_id": iss.process_id,
                        "employee_id": top["employee_id"],
                        "month": month,
                        "title": f"Nobody is assigned to {top['process_label']}",
                        "summary": top["description"],
                        "badge": "Needs staffing",
                        "recommended_label": f"Assign {top['employee_name']} as backup",
                        "recommended_action": "approve_staffing",
                        "other_options": [
                            {
                                "label": f"Assign {alt['employee_name']} as backup",
                                "action": "approve_staffing",
                                "employee_id": alt["employee_id"],
                            }
                            for alt in props[1:]
                        ],
                    }
                )

        # Comp-off proposals
        comp_props = propose_comp_off_dates(snapshot, entries, coverage)
        for cp in comp_props:
            if allowed_emp_ids is not None and cp["employee_id"] not in allowed_emp_ids:
                continue
            waiting_for_approval.append(
                {
                    "id": f"compoff-{cp['employee_id']}-{cp['proposed_date']}",
                    "kind": "comp_off_proposal",
                    "plan_id": plan.id,
                    "employee_id": cp["employee_id"],
                    "proposed_date": cp["proposed_date"],
                    "title": f"{cp['employee_name']} earned a comp-off day",
                    "summary": cp["description"],
                    "badge": "Comp-off owed",
                    "recommended_label": f"Schedule comp-off on {format_plain_date(dt.date.fromisoformat(cp['proposed_date']))}",
                    "recommended_action": "approve_comp_off",
                    "other_options": [],
                }
            )

    # 3. Needs your judgement (risky gaps / call-in / accept risk)
    needs_judgement: list[dict[str, Any]] = []
    if plan is not None:
        grouped_res = list_grouped_issues(db, plan, kind="SCHEDULE", state=IssueState.OPEN)
        for grp in grouped_res.get("groups", []):
            if allowed_brand_ids is not None and grp.get("brand_id") not in allowed_brand_ids:
                continue
            rec_fix = grp.get("recommended_fix")
            other_fixes = grp.get("other_fixes") or []
            issue_ids = grp.get("issue_ids") or []
            rep_id = grp.get("representative_issue_id") or (issue_ids[0] if issue_ids else None)
            needs_judgement.append(
                {
                    "id": f"issue-{grp.get('group_id') or rep_id}",
                    "kind": "issue_group",
                    "plan_id": plan.id,
                    "issue_ids": issue_ids,
                    "representative_issue_id": rep_id,
                    "title": grp["title"],
                    "summary": grp["explanation"],
                    "badge": "Needs judgement",
                    "recommended_label": rec_fix["label"] if rec_fix else "Leave as is",
                    "recommended_action": "apply_suggestion" if rec_fix else "acknowledge",
                    "recommended_suggestion_id": rec_fix["id"] if rec_fix else None,
                    "other_options": [
                        {
                            "label": opt["label"],
                            "action": "apply_suggestion",
                            "suggestion_id": opt["id"],
                        }
                        for opt in other_fixes
                    ],
                }
            )

    combined = waiting_for_approval + needs_judgement
    top_decisions = combined[:5]
    notifs = list_notifications(db, ctx, limit=20)

    return {
        "month": month,
        "plan": {
            "id": plan.id,
            "name": plan.name,
            "status": plan.status.value,
            "version": plan.version,
        }
        if plan
        else None,
        "top_decisions": top_decisions,
        "done_for_you": done_for_you,
        "waiting_for_approval": waiting_for_approval,
        "needs_judgement": needs_judgement,
        "total_decisions_waiting": len(combined),
        "unread_count": notifs["unread_count"],
    }


def apply_inbox_decision(db: Session, body: dict[str, Any], ctx: ActorContext) -> dict[str, Any]:
    """Execute a one-click decision from the Approvals Inbox."""
    require_not_team_member(ctx, "Team members cannot approve manager inbox decisions.")
    kind = body.get("kind")

    if kind == "leave":
        leave_id = int(body["leave_id"])
        leave = db.get(Leave, leave_id)
        if not leave:
            raise ValueError(f"Leave {leave_id} not found")
        if ctx.is_pod_lead:
            require_employee_in_pod(db, ctx, leave.employee_id, "You can only decide leaves for your own team.")
        decision = body.get("decision", "approve")
        if decision == "reject":
            leave.status = LeaveStatus.REJECTED
            write_audit(db, ctx.role, "leave.reject", {"id": leave.id, "employee_id": leave.employee_id})
            db.commit()
            return {"status": "rejected", "summary": "Leave request rejected."}

        leave.status = LeaveStatus.APPROVED
        write_audit(db, ctx.role, "leave.approve", {"id": leave.id, "employee_id": leave.employee_id})
        db.commit()

        from app.services.autopilot_service import on_domain_change_event

        months: set[str] = set()
        dates: set[dt.date] = set()
        cur = leave.start_date
        while cur <= leave.end_date:
            months.add(f"{cur.year:04d}-{cur.month:02d}")
            dates.add(cur)
            cur += dt.timedelta(days=1)
        repair_res = on_domain_change_event(
            db,
            months,
            trigger_reason="leave approved",
            actor=ctx.role,
            affected_employee_ids={leave.employee_id},
            affected_dates=dates,
        )
        return {"status": "approved", "summary": "Leave approved and schedule updated.", "repair": repair_res}

    if kind == "staffing_proposal":
        require_ops_manager(ctx, "Only the Operations Manager can assign staff.")
        res = approve_staffing_proposal(
            db,
            employee_id=int(body["employee_id"]),
            process_id=int(body["process_id"]),
            month=str(body["month"]),
            actor=ctx.role,
        )
        return {"status": "applied", **res}

    if kind == "comp_off_proposal":
        emp_id = int(body["employee_id"])
        if ctx.is_pod_lead:
            require_employee_in_pod(db, ctx, emp_id, "You can only approve comp-off for your own team.")
        res = approve_comp_off_proposal(
            db,
            plan_id=int(body["plan_id"]),
            employee_id=emp_id,
            target_date=dt.date.fromisoformat(str(body["proposed_date"])),
            actor=ctx.role,
        )
        return {"status": "applied", **res}

    if kind == "issue_group":
        plan_id = int(body["plan_id"])
        plan = db.get(RosterPlan, plan_id)
        if not plan:
            raise ValueError(f"Plan {plan_id} not found")
        action = body.get("action", "apply_suggestion")
        if action == "acknowledge":
            require_ops_manager(ctx, "Only the Operations Manager can accept an unfixed risk.")
            from app.services.issue_service import acknowledge_issue_group

            res = acknowledge_issue_group(
                db,
                plan_id=plan_id,
                issue_ids=[int(x) for x in body.get("issue_ids", [])],
                reason=body.get("reason") or "Accepted by Operations Manager",
                actor=ctx.role,
            )
            return {"status": "acknowledged", "summary": "Risk left as is.", "result": res}
        from app.services.change_service import apply_suggestion

        rep_id = int(body["representative_issue_id"])
        sug_id = str(body["suggestion_id"])
        res = apply_suggestion(db, plan, rep_id, sug_id, reason=body.get("reason"), actor=ctx.role)
        return {"status": "applied", "summary": "Fix applied to schedule.", "result": res}

    raise ValueError(f"Unknown inbox decision kind: {kind}")
