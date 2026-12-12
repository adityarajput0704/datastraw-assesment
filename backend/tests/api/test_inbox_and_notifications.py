"""Phase 3 tests for Approvals Inbox and In-app Notifications."""

from app.seed import seed_database
from app.services.inbox_service import create_notification


def test_inbox_and_notifications_scoping_and_decisions(client, db_session):
    seed_database(db_session)

    # Generate December 2026 draft
    job_resp = client.post(
        "/api/v1/plans",
        json={"month": "2026-12"},
        headers={"X-Role": "OPS_MANAGER"},
    )
    assert job_resp.status_code == 202

    # Team member cannot access manager inbox
    r_tm = client.get(
        "/api/v1/inbox?month=2026-12",
        headers={"X-Role": "TEAM_MEMBER", "X-Employee-Id": "2"},
    )
    assert r_tm.status_code == 403

    # Ops manager gets top_decisions (max 5) and 3 sections
    r_ops = client.get(
        "/api/v1/inbox?month=2026-12",
        headers={"X-Role": "OPS_MANAGER"},
    )
    assert r_ops.status_code == 200
    body = r_ops.json()
    assert len(body["top_decisions"]) <= 5
    assert "waiting_for_approval" in body
    assert "needs_judgement" in body
    assert "done_for_you" in body
    assert len(body["waiting_for_approval"]) >= 1

    # Pod lead sees inbox scoped to own pod
    r_pod = client.get(
        "/api/v1/inbox?month=2026-12",
        headers={"X-Role": "POD_LEAD", "X-Pod-Id": "1"},
    )
    assert r_pod.status_code == 200
    pod_body = r_pod.json()
    assert len(pod_body["top_decisions"]) <= 5

    # Approve a pending leave via /inbox/decide
    leave_item = next(
        (x for x in body["waiting_for_approval"] if x["kind"] == "leave"),
        None,
    )
    assert leave_item is not None
    r_decide = client.post(
        "/api/v1/inbox/decide",
        json={
            "kind": "leave",
            "leave_id": leave_item["leave_id"],
            "decision": "approve",
        },
        headers={"X-Role": "OPS_MANAGER"},
    )
    assert r_decide.status_code == 200
    assert r_decide.json()["status"] == "approved"

    # Notifications create, list, mark read
    create_notification(
        db_session,
        recipient_role="OPS_MANAGER",
        title="Draft ready",
        message="December 2026 draft is ready for review.",
    )
    db_session.commit()

    r_notif = client.get("/api/v1/notifications", headers={"X-Role": "OPS_MANAGER"})
    assert r_notif.status_code == 200
    assert r_notif.json()["unread_count"] >= 1

    r_read = client.post(
        "/api/v1/notifications/read",
        json={},
        headers={"X-Role": "OPS_MANAGER"},
    )
    assert r_read.status_code == 200
    assert r_read.json()["marked_read"] >= 1

    r_notif_after = client.get("/api/v1/notifications", headers={"X-Role": "OPS_MANAGER"})
    assert r_notif_after.json()["unread_count"] == 0
