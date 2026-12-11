from app.seed import seed_database


def test_leave_impact_stale_recheck_suggestions_repair_revise_export(client, db_session):
    seed_database(db_session)

    # 1. Generate March 2026 draft
    job_id = client.post("/api/v1/plans", json={"month": "2026-03"}).json()["id"]
    plan_id = client.get(f"/api/v1/jobs/{job_id}").json()["plan_id"]

    # 2. Preview impact of Aarav's PENDING leave (id=2, 2026-03-13..2026-03-15 on Glowbar)
    leaves = client.get("/api/v1/leaves?status=PENDING").json()
    aarav_leave = next(lv for lv in leaves if lv["employee_id"] == 2)

    impact = client.post(
        f"/api/v1/plans/{plan_id}/impact",
        json={"type": "leave", "leave_id": aarav_leave["id"]},
    )
    assert impact.status_code == 200
    imp_body = impact.json()
    assert "Glowbar" in imp_body["affected_brands"]
    assert any(i["code"] in ("COVERAGE_GAP", "UNAVOIDABLE_GAP") for i in imp_body["issues_opened"])

    # 3. Approve the leave -> plan becomes stale -> publish blocked by NOT_STALE
    assert (
        client.patch(
            f"/api/v1/leaves/{aarav_leave['id']}",
            json={"status": "APPROVED"},
        ).status_code
        == 200
    )
    plan_stale = client.get(f"/api/v1/plans/{plan_id}").json()
    assert plan_stale["is_stale"] is True

    pub_stale = client.post(f"/api/v1/plans/{plan_id}/publish")
    assert pub_stale.status_code == 409
    assert any(c["check"] == "NOT_STALE" for c in pub_stale.json()["details"]["failed_checks"])

    # 4. Run Re-check -> clears stale flag, reveals Glowbar gaps
    recheck = client.post(f"/api/v1/plans/{plan_id}/recheck")
    assert recheck.status_code == 200
    assert recheck.json()["plan"]["is_stale"] is False

    # 5. Suggestions on a Glowbar gap -> apply USE_BACKUP or BORROW_FROM_POD
    glowbar_gaps = client.get(
        f"/api/v1/plans/{plan_id}/issues?brand=1&severity=BLOCKER&state=OPEN"
    ).json()
    assert len(glowbar_gaps) > 0
    gap_issue = glowbar_gaps[0]
    sugs = client.get(f"/api/v1/issues/{gap_issue['id']}/suggestions").json()
    assert len(sugs) >= 2
    best_fix = sugs[0]
    if best_fix["type"] != "ACCEPT_RISK":
        applied = client.post(
            f"/api/v1/plans/{plan_id}/suggestions/apply",
            json={"issue_id": gap_issue["id"], "suggestion_id": best_fix["id"]},
        )
        assert applied.status_code == 200

    # 6. Repair preview + apply
    repair_prev = client.post(
        f"/api/v1/plans/{plan_id}/repair",
        json={"employee_ids": [2], "dates": ["2026-03-13", "2026-03-14", "2026-03-15"]},
    )
    assert repair_prev.status_code == 200
    rp_body = repair_prev.json()
    repair_app = client.post(
        f"/api/v1/plans/{plan_id}/repair/apply",
        json={
            "proposed_entries": rp_body["proposed_entries"],
            "proposed_coverage": rp_body["proposed_coverage"],
        },
    )
    assert repair_app.status_code == 200

    # 7. Accept remaining blockers and publish v1, then create revised draft v2
    remaining = client.get(f"/api/v1/plans/{plan_id}/issues?severity=BLOCKER&state=OPEN").json()
    for b in remaining:
        client.post(f"/api/v1/issues/{b['id']}/acknowledge", json={"reason": "Accepted"})
    pub_v1 = client.post(f"/api/v1/plans/{plan_id}/publish")
    assert pub_v1.status_code == 200

    # Editing published v1 fails with 409; revising creates DRAFT v2 while v1 stays PUBLISHED
    assert (
        client.put(
            f"/api/v1/plans/{plan_id}/entries",
            json={"edits": [{"employee_id": 2, "date": "2026-03-02", "status": "WEEKLY_OFF"}]},
        ).status_code
        == 409
    )

    revise = client.post(f"/api/v1/plans/{plan_id}/revise")
    assert revise.status_code == 200
    v2 = revise.json()
    assert v2["status"] == "DRAFT"
    assert v2["parent_plan_id"] == plan_id
    assert client.get(f"/api/v1/plans/{plan_id}").json()["status"] == "PUBLISHED"

    # 8. CSV export and Audit log
    csv_resp = client.get(f"/api/v1/plans/{v2['id']}/export?format=csv")
    assert csv_resp.status_code == 200
    assert "Employee Code" in csv_resp.text
    assert "Aarav" in csv_resp.text

    audit = client.get("/api/v1/audit?limit=20").json()
    assert len(audit) > 0
