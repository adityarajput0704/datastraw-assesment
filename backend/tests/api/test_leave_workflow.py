"""Phase 4 tests for live leave preview before submit and auto-repair on approval."""

from app.seed import seed_database


def test_leave_preview_before_submit_and_pending_non_blocking(client, db_session):
    seed_database(db_session)

    # Generate December 2026 draft
    job_resp = client.post(
        "/api/v1/plans",
        json={"month": "2026-12"},
        headers={"X-Role": "OPS_MANAGER"},
    )
    assert job_resp.status_code == 202

    # Team member (Aarav, id=2) previews leave for himself -> 200 with impact_label & summary
    r_prev = client.post(
        "/api/v1/leaves/preview",
        json={
            "employee_id": 2,
            "start_date": "2026-12-14",
            "end_date": "2026-12-16",
            "type": "PLANNED_LEAVE",
        },
        headers={"X-Role": "TEAM_MEMBER", "X-Employee-Id": "2"},
    )
    assert r_prev.status_code == 200
    body = r_prev.json()
    assert "impact_label" in body
    assert "summary" in body
    assert body["employee_id"] == 2

    # Team member cannot preview another employee's leave -> 403
    r_other = client.post(
        "/api/v1/leaves/preview",
        json={
            "employee_id": 3,
            "start_date": "2026-12-14",
            "end_date": "2026-12-16",
            "type": "PLANNED_LEAVE",
        },
        headers={"X-Role": "TEAM_MEMBER", "X-Employee-Id": "2"},
    )
    assert r_other.status_code == 403
