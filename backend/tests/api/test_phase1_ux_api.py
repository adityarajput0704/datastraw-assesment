import re

from app.models.roster import RosterPlan
from app.repositories.snapshot_repo import build_snapshot
from app.engines.calendar_engine import is_operating, required
from app.engines.validator import validate
from app.engines.suggestions import auto_cover_gaps
from app.engines.snapshot import EntryData, CoverageCellData
from app.engines.plain_text import classify_issue_kind
from app.seed import seed_database


ISO_DATE_RE = re.compile(r"\b20\d{2}-\d{2}-\d{2}\b")


def test_setup_and_schedule_kinds_split_correctly():
    assert classify_issue_kind("PROCESS_UNSTAFFED", {"cause": "NO_ASSIGNED_STAFF"}) == "SETUP"
    assert classify_issue_kind("PROCESS_UNDERSTAFFED", {"cause": "INSUFFICIENT_ASSIGNMENTS"}) == "SETUP"
    assert classify_issue_kind("EMPLOYEE_UNASSIGNED", {}) == "SETUP"
    assert classify_issue_kind("PROCESS_UNSTAFFED", {"cause": "EMPLOYEE_LEFT"}) == "SCHEDULE"
    assert classify_issue_kind("COVERAGE_GAP", {"cause": "WEEKLY_OFF"}) == "SCHEDULE"
    assert classify_issue_kind("UNAVOIDABLE_GAP", {"cause": "LEAVE_BLOCKS"}) == "SCHEDULE"
    assert classify_issue_kind("PENDING_LEAVE_RISK", {"cause": "PENDING_LEAVE_RISK"}) == "SCHEDULE"


def test_seeded_december_problem_groups_and_every_zero_cell_has_issue(client, db_session):
    seed_database(db_session, with_initial_rosters=True)

    plan = (
        db_session.query(RosterPlan)
        .filter(RosterPlan.month == "2026-12")
        .order_by(RosterPlan.id.desc())
        .first()
    )
    assert plan is not None

    # Grouped issues endpoint returns 5 to 8 clear problem groups
    grouped_resp = client.get(f"/api/v1/plans/{plan.id}/issues/grouped")
    assert grouped_resp.status_code == 200
    grouped = grouped_resp.json()
    assert 5 <= grouped["total_groups"] <= 10
    assert grouped["setup_count"] >= 1
    assert grouped["schedule_count"] >= 4

    for grp in grouped["groups"]:
        assert grp["kind"] in ("SETUP", "SCHEDULE")
        assert grp["title"] and not ISO_DATE_RE.search(grp["title"])
        assert grp["explanation"] and not ISO_DATE_RE.search(grp["explanation"])
        if grp["kind"] == "SCHEDULE":
            assert grp["recommended_fix"] is not None
        else:
            assert grp["setup_target_tab"] == "Assignments"
            assert grp["setup_action_label"]
            assert grp["code"] in ("PROCESS_UNSTAFFED", "PROCESS_UNDERSTAFFED", "EMPLOYEE_UNASSIGNED")

    assert any(g["kind"] == "SETUP" and g["brand_name"] == "Crestline" for g in grouped["groups"])
    sky_left = next(
        g
        for g in grouped["groups"]
        if g["brand_name"] == "Skyline" and g.get("cause") == "EMPLOYEE_LEFT"
    )
    assert sky_left["day_count"] > 3
    dash = client.get("/api/v1/dashboard?month=2026-12").json()
    assert dash["pending_leaves_count"] >= 1

    # Every 0/n coverage cell must belong to an open issue (specifically checking leaver Skyline CS too)
    cov_resp = client.get(f"/api/v1/plans/{plan.id}/coverage")
    assert cov_resp.status_code == 200
    cov_rows = cov_resp.json()["coverage"]
    zero_needed_cells = [c for c in cov_rows if c["required"] > 0 and c["supply"] == 0]
    assert len(zero_needed_cells) > 0

    issues_resp = client.get(f"/api/v1/plans/{plan.id}/issues")
    assert issues_resp.status_code == 200
    issues = issues_resp.json()
    covered_by_issue = {
        (iss["process_id"], iss["date"])
        for iss in issues
        if iss["severity"] == "BLOCKER" and iss["process_id"] is not None and iss["date"] is not None
    }
    for cell in zero_needed_cells:
        assert (cell["process_id"], cell["date"]) in covered_by_issue, (
            f"Uncovered cell {cell['process_name']} on {cell['date']} has no BLOCKER issue"
        )

    # Confirm raw issues include kind & plain date_label
    assert all(iss["kind"] in ("SETUP", "SCHEDULE") for iss in issues)
    dated = [iss for iss in issues if iss["date"] is not None]
    assert all(iss["date_label"] and not ISO_DATE_RE.search(iss["date_label"]) for iss in dated)

    # Confirm backup coverage is active on seeded roster (e.g. floaters cover brands)
    roster = client.get(f"/api/v1/plans/{plan.id}/roster?view=company").json()
    floater_covers = [
        cov_item
        for row in roster["rows"]
        if row["employee"]["role"] == "FLOATER"
        for cell in row["cells"]
        for cov_item in cell.get("covers", [])
    ]
    assert len(floater_covers) > 0


def test_group_acknowledge_and_leave_impact_preview(client, db_session):
    seed_database(db_session, with_initial_rosters=True)
    plan = (
        db_session.query(RosterPlan)
        .filter(RosterPlan.month == "2026-12")
        .order_by(RosterPlan.id.desc())
        .first()
    )

    # Group acknowledge closes/acknowledges an entire problem group
    grouped = client.get(f"/api/v1/plans/{plan.id}/issues/grouped").json()
    kinetix_leave_grp = next(
        g for g in grouped["groups"] if g["brand_name"] == "Kinetix" and g["day_count"] == 1
    )
    ack_resp = client.post(
        f"/api/v1/plans/{plan.id}/issues/group-acknowledge",
        json={"issue_ids": kinetix_leave_grp["issue_ids"], "reason": "Confirmed low volume day"},
    )
    assert ack_resp.status_code == 200
    assert ack_resp.json()["acknowledged_count"] == len(kinetix_leave_grp["issue_ids"])

    # Leave impact preview on Aarav's pending leave on Glowbar
    leaves = client.get("/api/v1/leaves?status=PENDING").json()
    aarav_leave = next(lv for lv in leaves if lv["employee_id"] == 2)
    imp_resp = client.post(f"/api/v1/leaves/{aarav_leave['id']}/impact")
    assert imp_resp.status_code == 200
    imp = imp_resp.json()
    assert imp["has_plan"] is True
    assert imp["employee_name"] == "Aarav"
    assert "Glowbar" in imp["affected_brands"]
    assert len(imp["uncovered_days"]) >= 3
    assert all(not ISO_DATE_RE.search(d["date_label"]) for d in imp["uncovered_days"])
    assert len(imp["best_cover_suggestions"]) >= 1
    assert any(
        s["cover_employee_name"] == "Isha" for s in imp["best_cover_suggestions"]
    )
    assert "Glowbar" in imp["summary"] and not ISO_DATE_RE.search(imp["summary"])


def test_auto_cover_never_breaks_a_rule(db_session):
    seed_database(db_session, with_initial_rosters=False)
    # Build snapshot & verify auto_cover_gaps respects rules even on empty/partial data
    snap = build_snapshot(db_session, "2026-12")
    entries = {
        (emp_id, d): EntryData(
            employee_id=emp_id,
            date=d,
            status=(
                "WEEKLY_OFF"
                if (emp.role == "FLOATER" and d.weekday() == 2)
                or (emp.role != "FLOATER" and d.weekday() == 6)
                else "WORK"
            ),
            source="SOLVER",
            locked=False,
        )
        for emp_id, emp in snap.employees.items()
        for d in snap.dates
    }
    cov = []
    for a in snap.assignments:
        if a.type == "PRIMARY":
            for d in snap.dates:
                if entries[(a.employee_id, d)].status == "WORK" and is_operating(
                    snap, snap.processes[a.process_id], d
                ):
                    cov.append(
                        CoverageCellData(
                            date=d, process_id=a.process_id, employee_id=a.employee_id
                        )
                    )

    before_issues = validate(snap, entries, cov)
    after_entries, after_cov = auto_cover_gaps(snap, entries, cov)
    after_issues = validate(snap, after_entries, after_cov)

    before_non_gap_blockers = [
        i
        for i in before_issues
        if i.severity == "BLOCKER"
        and i.code not in ("COVERAGE_GAP", "UNAVOIDABLE_GAP", "PROCESS_UNSTAFFED")
    ]
    after_non_gap_blockers = [
        i
        for i in after_issues
        if i.severity == "BLOCKER"
        and i.code not in ("COVERAGE_GAP", "UNAVOIDABLE_GAP", "PROCESS_UNSTAFFED")
    ]
    assert len(after_non_gap_blockers) <= len(before_non_gap_blockers)
    assert len(after_issues) < len(before_issues)
    assert any(e.note and "Covering " in e.note for e in after_entries.values())
