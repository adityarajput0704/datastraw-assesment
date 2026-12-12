from app.models.organization import Brand, Employee, Pod, Process
from app.models.roster import Issue, RosterPlan
from app.models.staffing import Leave
from app.seed import seed_database


def _headers(role: str, emp_id: int | None = None, pod_id: int | None = None) -> dict[str, str]:
    h = {"X-Role": role}
    if emp_id is not None:
        h["X-Employee-Id"] = str(emp_id)
    if pod_id is not None:
        h["X-Pod-Id"] = str(pod_id)
    return h


def test_role_permissions_matrix_across_all_routes(client, db_session):
    seed_database(db_session, with_initial_rosters=True)

    pod_alpha = db_session.query(Pod).filter(Pod.name == "Alpha").one()
    pod_bravo = db_session.query(Pod).filter(Pod.name == "Bravo").one()
    aarav = db_session.query(Employee).filter(Employee.code == "E002").one()  # Alpha
    priya = db_session.query(Employee).filter(Employee.code == "E011").one()  # Bravo
    glowbar = db_session.query(Brand).filter(Brand.code == "GLOW").one()  # Alpha
    novacare = db_session.query(Brand).filter(Brand.code == "NOVA").one()  # Bravo
    glow_proc = db_session.query(Process).filter(Process.brand_id == glowbar.id).first()
    nova_proc = db_session.query(Process).filter(Process.brand_id == novacare.id).first()
    plan = (
        db_session.query(RosterPlan)
        .filter(RosterPlan.month == "2026-12")
        .order_by(RosterPlan.id.desc())
        .first()
    )
    aarav_leave = db_session.query(Leave).filter(Leave.employee_id == aarav.id).first()
    priya_leave = db_session.query(Leave).filter(Leave.employee_id == priya.id).first()

    # An open BLOCKER issue in Bravo (e.g. Crestline or PureLeaf) and Alpha (Kinetix)
    bravo_issue = (
        db_session.query(Issue)
        .join(Brand, Issue.brand_id == Brand.id)
        .filter(Issue.plan_id == plan.id, Brand.pod_id == pod_bravo.id)
        .first()
    )
    alpha_issue = (
        db_session.query(Issue)
        .join(Brand, Issue.brand_id == Brand.id)
        .filter(Issue.plan_id == plan.id, Brand.pod_id == pod_alpha.id)
        .first()
    )

    tm_hdr = _headers("TEAM_MEMBER", emp_id=aarav.id)
    pl_hdr = _headers("POD_LEAD", pod_id=pod_alpha.id)
    om_hdr = _headers("OPS_MANAGER")

    # 1. Master Setup & Settings routes: OPS_MANAGER only for writes
    setup_writes = [
        ("POST", "/api/v1/pods", {"name": "Zeta"}),
        ("POST", "/api/v1/employees", {"code": "E901", "name": "Test", "pod_id": pod_alpha.id, "role": "AGENT", "skills": ["CS"]}),
        ("POST", "/api/v1/brands", {"name": "ZetaBrand", "code": "ZETA", "pod_id": pod_alpha.id}),
        ("POST", "/api/v1/process-types", {"code": "QA", "name": "QA"}),
        ("POST", "/api/v1/processes", {"brand_id": glowbar.id, "process_type_id": 1, "name": "Glow QA", "calendar_profile_id": 1, "min_staff_default": 1, "priority": "NORMAL"}),
        ("POST", "/api/v1/calendar-profiles", {"name": "WKND", "operating_weekdays": [5, 6], "observe_public_holidays": False}),
        ("POST", "/api/v1/calendar-overrides", {"process_id": glow_proc.id, "date": "2026-12-31", "is_operating": True}),
        ("POST", "/api/v1/coverage-rules", {"process_id": glow_proc.id, "weekday": 0, "min_staff": 2}),
        ("POST", "/api/v1/holidays", {"date": "2026-12-26", "name": "Boxing Day"}),
        ("POST", "/api/v1/assignments", {"employee_id": aarav.id, "process_id": glow_proc.id, "type": "BACKUP", "start_date": "2026-12-01"}),
        ("PUT", "/api/v1/settings", {"values": {"max_consecutive_days": 5}}),
    ]
    for method, path, payload in setup_writes:
        for hdr in (tm_hdr, pl_hdr):
            r = client.request(method, path, json=payload, headers=hdr)
            assert r.status_code == 403, f"Expected 403 for {method} {path} with {hdr}, got {r.status_code}"
            assert r.json()["code"] == "FORBIDDEN_ROLE"

    # OPS_MANAGER succeeds on settings update
    assert client.put("/api/v1/settings", json={"values": {"automation_level": 2}}, headers=om_hdr).status_code == 200

    # 2. Roster views, Coverage, Audit, CSV Export, Comp-off
    assert client.get(f"/api/v1/plans/{plan.id}/roster?view=employee&employee={aarav.id}", headers=tm_hdr).status_code == 200
    assert client.get(f"/api/v1/plans/{plan.id}/roster?view=employee&employee={priya.id}", headers=tm_hdr).status_code == 403
    assert client.get(f"/api/v1/plans/{plan.id}/roster?view=company", headers=tm_hdr).status_code == 403
    assert client.get(f"/api/v1/plans/{plan.id}/roster?view=pod&pod={pod_alpha.id}", headers=tm_hdr).status_code == 403

    assert client.get(f"/api/v1/plans/{plan.id}/roster?view=pod&pod={pod_alpha.id}", headers=pl_hdr).status_code == 200
    assert client.get(f"/api/v1/plans/{plan.id}/roster?view=company", headers=pl_hdr).status_code == 403
    assert client.get(f"/api/v1/plans/{plan.id}/roster?view=pod&pod={pod_bravo.id}", headers=pl_hdr).status_code == 403
    assert client.get(f"/api/v1/plans/{plan.id}/roster?view=brand&brand={novacare.id}", headers=pl_hdr).status_code == 403
    assert client.get(f"/api/v1/plans/{plan.id}/roster?view=process&process={nova_proc.id}", headers=pl_hdr).status_code == 403
    assert client.get(f"/api/v1/plans/{plan.id}/roster?view=employee&employee={priya.id}", headers=pl_hdr).status_code == 403

    assert client.get(f"/api/v1/plans/{plan.id}/coverage", headers=tm_hdr).status_code == 403
    assert client.get(f"/api/v1/plans/{plan.id}/coverage?brand={novacare.id}", headers=pl_hdr).status_code == 403
    cov_pl = client.get(f"/api/v1/plans/{plan.id}/coverage", headers=pl_hdr)
    assert cov_pl.status_code == 200
    assert all(c["brand_id"] != novacare.id for c in cov_pl.json()["coverage"])

    assert client.get(f"/api/v1/employees/{aarav.id}/comp-off-balance", headers=tm_hdr).status_code == 200
    assert client.get(f"/api/v1/employees/{priya.id}/comp-off-balance", headers=tm_hdr).status_code == 403
    assert client.get(f"/api/v1/employees/{priya.id}/comp-off-balance", headers=pl_hdr).status_code == 403

    assert client.get(f"/api/v1/plans/{plan.id}/export", headers=tm_hdr).status_code == 403
    assert client.get(f"/api/v1/plans/{plan.id}/export", headers=pl_hdr).status_code == 200
    assert client.get("/api/v1/audit", headers=tm_hdr).status_code == 403
    assert client.get("/api/v1/audit", headers=pl_hdr).status_code == 403
    assert client.get("/api/v1/audit", headers=om_hdr).status_code == 200

    # 3. Leave scoping & decisions
    tm_leaves = client.get("/api/v1/leaves", headers=tm_hdr)
    assert tm_leaves.status_code == 200
    assert all(lv["employee_id"] == aarav.id for lv in tm_leaves.json())
    assert client.get(f"/api/v1/leaves?employee_id={priya.id}", headers=tm_hdr).status_code == 403

    # Team Member can only request for self as PENDING, cannot approve/reject or request for others
    assert client.post(
        "/api/v1/leaves",
        json={"employee_id": priya.id, "start_date": "2026-12-20", "end_date": "2026-12-20", "type": "PLANNED_LEAVE"},
        headers=tm_hdr,
    ).status_code == 403
    own_req = client.post(
        "/api/v1/leaves",
        json={"employee_id": aarav.id, "start_date": "2026-12-29", "end_date": "2026-12-29", "type": "PLANNED_LEAVE"},
        headers=tm_hdr,
    )
    assert own_req.status_code == 201
    own_leave_id = own_req.json()["id"]
    assert client.patch(f"/api/v1/leaves/{own_leave_id}", json={"status": "APPROVED"}, headers=tm_hdr).status_code == 403
    assert client.patch(f"/api/v1/leaves/{own_leave_id}", json={"status": "CANCELLED"}, headers=tm_hdr).status_code == 200

    # Pod Lead sees & manages only own pod leaves
    pl_leaves = client.get("/api/v1/leaves", headers=pl_hdr)
    assert pl_leaves.status_code == 200
    assert all(lv["employee_id"] != priya.id for lv in pl_leaves.json())
    assert client.post(f"/api/v1/leaves/{priya_leave.id}/impact", headers=pl_hdr).status_code == 403
    assert client.patch(f"/api/v1/leaves/{priya_leave.id}", json={"status": "APPROVED"}, headers=pl_hdr).status_code == 403
    assert client.post(f"/api/v1/leaves/{aarav_leave.id}/impact", headers=pl_hdr).status_code == 200

    # 4. Schedule edits, locks, generation, suggestions, repair, accept-risk, publish
    assert client.post("/api/v1/plans", json={"month": "2026-12"}, headers=tm_hdr).status_code == 403
    assert client.post("/api/v1/plans", json={"month": "2026-12"}, headers=pl_hdr).status_code == 403
    assert client.post(f"/api/v1/plans/{plan.id}/revise", headers=tm_hdr).status_code == 403
    assert client.post(f"/api/v1/plans/{plan.id}/revise", headers=pl_hdr).status_code == 403

    # Entries edit / lock scoped to pod
    rev = (plan.solver_stats or {}).get("revision", 1)
    assert client.put(
        f"/api/v1/plans/{plan.id}/entries",
        json={"expected_revision": rev, "edits": [{"employee_id": aarav.id, "date": "2026-12-02", "status": "WORK"}]},
        headers=tm_hdr,
    ).status_code == 403
    assert client.put(
        f"/api/v1/plans/{plan.id}/entries",
        json={"expected_revision": rev, "edits": [{"employee_id": priya.id, "date": "2026-12-02", "status": "WORK"}]},
        headers=pl_hdr,
    ).status_code == 403
    assert client.put(
        f"/api/v1/plans/{plan.id}/entries",
        json={"expected_revision": rev, "edits": [{"employee_id": aarav.id, "date": "2026-12-02", "status": "WORK"}]},
        headers=pl_hdr,
    ).status_code == 200

    assert client.post(
        f"/api/v1/plans/{plan.id}/entries/lock",
        json={"cells": [{"employee_id": priya.id, "date": "2026-12-02"}], "locked": True},
        headers=pl_hdr,
    ).status_code == 403

    # Issues, suggestions, repair scoped to pod
    assert client.get(f"/api/v1/plans/{plan.id}/issues", headers=tm_hdr).status_code == 403
    assert client.get(f"/api/v1/plans/{plan.id}/issues/grouped", headers=tm_hdr).status_code == 403
    assert client.get(f"/api/v1/plans/{plan.id}/issues/grouped?pod={pod_bravo.id}", headers=pl_hdr).status_code == 403
    assert client.get(f"/api/v1/plans/{plan.id}/issues/grouped", headers=pl_hdr).status_code == 200

    if bravo_issue:
        assert client.get(f"/api/v1/issues/{bravo_issue.id}/suggestions", headers=pl_hdr).status_code == 403
        assert client.post(
            f"/api/v1/plans/{plan.id}/suggestions/apply",
            json={"issue_id": bravo_issue.id, "suggestion_id": "use_backup_18"},
            headers=pl_hdr,
        ).status_code == 403
    if alpha_issue:
        assert client.get(f"/api/v1/issues/{alpha_issue.id}/suggestions", headers=pl_hdr).status_code == 200
        assert client.get(f"/api/v1/issues/{alpha_issue.id}/suggestions", headers=tm_hdr).status_code == 403

    # Accept risk & Publish -> OPS_MANAGER only
    target_iss = alpha_issue or bravo_issue
    assert client.post(f"/api/v1/issues/{target_iss.id}/acknowledge", json={"reason": "OK"}, headers=tm_hdr).status_code == 403
    assert client.post(f"/api/v1/issues/{target_iss.id}/acknowledge", json={"reason": "OK"}, headers=pl_hdr).status_code == 403
    assert client.post(
        f"/api/v1/plans/{plan.id}/issues/group-acknowledge",
        json={"issue_ids": [target_iss.id], "reason": "OK"},
        headers=pl_hdr,
    ).status_code == 403
    assert client.post(
        f"/api/v1/plans/{plan.id}/suggestions/apply",
        json={"issue_id": target_iss.id, "suggestion_id": "accept_risk", "reason": "OK"},
        headers=pl_hdr,
    ).status_code == 403

    pub_tm = client.post(f"/api/v1/plans/{plan.id}/publish", headers=tm_hdr)
    pub_pl = client.post(f"/api/v1/plans/{plan.id}/publish", headers=pl_hdr)
    assert pub_tm.status_code == 403
    assert pub_pl.status_code == 403
    assert pub_pl.json()["message"] == "Only the Operations Manager can publish."
