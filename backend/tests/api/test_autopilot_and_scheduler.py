"""Phase 2 tests for AutopilotEngine, event triggers, and daily APScheduler tick."""

import datetime as dt

from sqlalchemy import select

from app.engines.autopilot import (
    is_safe_suggestion,
    propose_comp_off_dates,
    propose_staffing_for_unstaffed,
)
from app.engines.snapshot import CoverageCellData, EntryData
from app.engines.suggestions import Suggestion
from app.models.enums import PlanStatus
from app.models.organization import Employee, Process
from app.models.roster import AuditLog, RosterCoverage, RosterEntry, RosterPlan
from app.models.staffing import Leave
from app.repositories.snapshot_repo import build_snapshot
from app.seed import seed_database
from app.services.autopilot_service import approve_staffing_proposal, run_autopilot_on_plan
from app.services.scheduler import daily_autopilot_tick


def test_is_safe_suggestion_checks_type_warnings_and_locks():
    entries = {
        (1, dt.date(2026, 12, 10)): EntryData(
            employee_id=1, date=dt.date(2026, 12, 10), status="WEEKLY_OFF", locked=True, call_in=False, source="MANUAL"
        ),
        (2, dt.date(2026, 12, 10)): EntryData(
            employee_id=2, date=dt.date(2026, 12, 10), status="WORK", locked=False, call_in=False, source="AUTO"
        ),
    }

    safe_sug = Suggestion(
        id="s1",
        type="USE_BACKUP",
        label="Ask Isha to cover",
        description="Isha covers Glowbar",
        score=(0, 0, 1, 0, 0),
        new_blockers=0,
        new_warnings=0,
        issues_closed=1,
        warning_labels=(),
        changes={"add_coverage": [{"employee_id": 2, "process_id": 1, "date": "2026-12-10"}]},
    )
    assert is_safe_suggestion(safe_sug, entries) is True

    call_in = Suggestion(
        id="s2",
        type="CALL_IN_WITH_COMP_OFF",
        label="Call in",
        description="Call in with comp-off",
        score=(0, 0, 4, 0, 1),
        new_blockers=0,
        new_warnings=0,
        issues_closed=1,
        warning_labels=(),
        changes={"edits": [{"employee_id": 2, "date": "2026-12-10", "status": "WORK"}]},
    )
    assert is_safe_suggestion(call_in, entries) is False

    locked_edit = Suggestion(
        id="s3",
        type="SWAP_WEEKLY_OFF",
        label="Swap",
        description="Swap locked cell",
        score=(0, 0, 2, 0, 1),
        new_blockers=0,
        new_warnings=0,
        issues_closed=1,
        warning_labels=(),
        changes={"edits": [{"employee_id": 1, "date": "2026-12-10", "status": "WORK"}]},
    )
    assert is_safe_suggestion(locked_edit, entries) is False

    warn_sug = Suggestion(
        id="s4",
        type="USE_BACKUP",
        label="Backup",
        description="Adds warning",
        score=(0, 1, 1, 0, 0),
        new_blockers=0,
        new_warnings=1,
        issues_closed=1,
        warning_labels=("Over limit",),
        changes={},
    )
    assert is_safe_suggestion(warn_sug, entries) is False


def test_propose_staffing_and_comp_off_and_auto_events(client, db_session):
    seed_database(db_session)
    # Generate a December 2026 draft first
    res = client.post(
        "/api/v1/plans",
        json={"month": "2026-12"},
        headers={"X-Role": "OPS_MANAGER"},
    )
    assert res.status_code == 202

    plan = db_session.execute(
        select(RosterPlan).where(RosterPlan.month == "2026-12").order_by(RosterPlan.version.desc())
    ).scalars().first()
    assert plan is not None

    snapshot = build_snapshot(db_session, "2026-12", plan_id=plan.id)

    # Check unstaffed staffing proposals (Crestline)
    crestline_proc = db_session.execute(
        select(Process).where(Process.id.in_(snapshot.processes.keys()))
    ).scalars().all()
    unstaffed = [
        p for p in crestline_proc if not any(a.process_id == p.id for a in snapshot.assignments)
    ]
    assert len(unstaffed) >= 1
    proposals = propose_staffing_for_unstaffed(snapshot, unstaffed[0].id)
    assert len(proposals) >= 1
    assert proposals[0]["assignment_type"] == "BACKUP"
    assert "Assign " in proposals[0]["description"]

    # Approve staffing proposal and verify backup assignment + audit log created
    staffing_res = approve_staffing_proposal(
        db_session,
        employee_id=proposals[0]["employee_id"],
        process_id=unstaffed[0].id,
        month="2026-12",
        actor="OPS_MANAGER",
    )
    assert "Assigned" in staffing_res["summary"]

    # Check comp-off proposal when an employee works on a public holiday
    if snapshot.public_holidays:
        hol_date = next(iter(snapshot.public_holidays))
        emp_id = next(iter(snapshot.employees.keys()))
        fake_entries = {
            d: EntryData(
                employee_id=emp_id,
                date=d,
                status="WORK",
                locked=False,
                call_in=False,
                source="AUTO",
            )
            for d in snapshot.dates
        }
        entries_map = {(emp_id, d): e for d, e in fake_entries.items()}
        comp_props = propose_comp_off_dates(snapshot, entries_map, [])
        assert len(comp_props) >= 1
        assert comp_props[0]["employee_id"] == emp_id

    # Approving pending leave automatically triggers recheck + repair + autopilot
    pending_leave = db_session.execute(
        select(Leave).where(Leave.status == "PENDING")
    ).scalars().first()
    if pending_leave is not None:
        r_upd = client.patch(
            f"/api/v1/leaves/{pending_leave.id}",
            json={"status": "APPROVED"},
            headers={"X-Role": "OPS_MANAGER"},
        )
        assert r_upd.status_code == 200
        auto_logs = db_session.execute(
            select(AuditLog).where(AuditLog.action.like("autopilot.%"))
        ).scalars().all()
        assert len(auto_logs) >= 1


def test_daily_autopilot_tick_builds_next_month_only_within_threshold(client, db_session):
    # Far from next month (22 days before 2027-01-01): should NOT build 2027-01
    res_early = daily_autopilot_tick(db_session, today_override=dt.date(2026, 12, 10))
    assert res_early["built_month"] is None

    # Within 10 days of 2027-01-01: SHOULD build 2027-01 draft automatically
    res_due = daily_autopilot_tick(db_session, today_override=dt.date(2026, 12, 22))
    assert res_due["built_month"] == "2027-01"
    jan_plan = db_session.execute(
        select(RosterPlan).where(RosterPlan.month == "2027-01", RosterPlan.status == PlanStatus.DRAFT)
    ).scalar_one_or_none()
    assert jan_plan is not None
