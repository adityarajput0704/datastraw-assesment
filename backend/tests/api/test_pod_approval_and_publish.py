"""Phase 5 tests for DRAFT -> REVIEW -> READY -> PUBLISHED and auto-revision after publish."""

from sqlalchemy import select

from app.models.enums import PlanStatus
from app.models.organization import Pod
from app.models.roster import RosterPlan
from app.models.staffing import Leave
from app.seed import seed_database


def test_pod_approval_workflow_and_auto_revision_after_publish(client, db_session):
    seed_database(db_session)

    # 1. Generate December 2026 draft
    job_resp = client.post(
        "/api/v1/plans",
        json={"month": "2026-12"},
        headers={"X-Role": "OPS_MANAGER"},
    )
    assert job_resp.status_code == 202
    plan = db_session.execute(
        select(RosterPlan).where(RosterPlan.month == "2026-12").order_by(RosterPlan.version.desc())
    ).scalars().first()
    assert plan is not None

    # 2. Submit for review -> status becomes REVIEW
    r_sub = client.post(
        f"/api/v1/plans/{plan.id}/submit",
        headers={"X-Role": "OPS_MANAGER"},
    )
    assert r_sub.status_code == 200
    assert r_sub.json()["status"] == "REVIEW"

    pods = db_session.execute(select(Pod).order_by(Pod.id)).scalars().all()
    assert len(pods) >= 2

    # Pod Lead 1 cannot approve Pod 2
    r_forb = client.post(
        f"/api/v1/plans/{plan.id}/pods/{pods[1].id}/approve",
        headers={"X-Role": "POD_LEAD", "X-Pod-Id": str(pods[0].id)},
    )
    assert r_forb.status_code == 403

    # Pod Lead 1 approves Pod 1
    r_p1 = client.post(
        f"/api/v1/plans/{plan.id}/pods/{pods[0].id}/approve",
        headers={"X-Role": "POD_LEAD", "X-Pod-Id": str(pods[0].id)},
    )
    assert r_p1.status_code == 200
    assert r_p1.json()["all_approved"] is False

    # Ops Manager approves remaining pods -> plan becomes READY
    for p in pods[1:]:
        r_ops = client.post(
            f"/api/v1/plans/{plan.id}/pods/{p.id}/approve",
            headers={"X-Role": "OPS_MANAGER"},
        )
        assert r_ops.status_code == 200
    assert r_ops.json()["all_approved"] is True
    assert r_ops.json()["plan_status"] == "READY"

    # 3. Acknowledge any open blockers and publish
    open_blockers = client.get(
        f"/api/v1/plans/{plan.id}/issues?severity=BLOCKER&state=OPEN",
        headers={"X-Role": "OPS_MANAGER"},
    ).json()
    for b in open_blockers:
        client.post(
            f"/api/v1/issues/{b['id']}/acknowledge",
            json={"reason": "Accepted for test"},
            headers={"X-Role": "OPS_MANAGER"},
        )

    inbox = client.get("/api/v1/inbox?month=2026-12").json()
    staffing_proposals = [
        item for item in inbox["waiting_for_approval"] if item["kind"] == "staffing_proposal"
    ]
    for proposal in staffing_proposals:
        approved = client.post(
            "/api/v1/inbox/decide",
            json={
                "kind": "staffing_proposal",
                "employee_id": proposal["employee_id"],
                "process_id": proposal["process_id"],
                "month": "2026-12",
            },
            headers={"X-Role": "OPS_MANAGER"},
        )
        assert approved.status_code == 200

    r_pub = client.post(
        f"/api/v1/plans/{plan.id}/publish",
        headers={"X-Role": "OPS_MANAGER"},
    )
    assert r_pub.status_code == 200
    assert r_pub.json()["status"] == "PUBLISHED"

    # 4. A change after publishing (approving a pending leave) creates a revised REVIEW draft
    #    while the PUBLISHED plan stays official
    pending_leave = db_session.execute(
        select(Leave).where(Leave.status == "PENDING")
    ).scalars().first()
    if pending_leave is not None:
        r_lv = client.patch(
            f"/api/v1/leaves/{pending_leave.id}",
            json={"status": "APPROVED"},
            headers={"X-Role": "OPS_MANAGER"},
        )
        assert r_lv.status_code == 200

        plans_after = db_session.execute(
            select(RosterPlan)
            .where(RosterPlan.month == "2026-12")
            .order_by(RosterPlan.version.desc())
        ).scalars().all()
        assert len(plans_after) >= 2
        assert plans_after[0].status == PlanStatus.REVIEW
        assert any(p.id == plan.id and p.status == PlanStatus.PUBLISHED for p in plans_after)
