from sqlalchemy import select

from app.models.staffing import CompOffLedger
from app.seed import seed_database


def test_manual_edits_concurrency_acknowledge_and_publish_gate(client, db_session):
    seed_database(db_session)

    # Generate December 2026 plan
    job_id = client.post("/api/v1/plans", json={"month": "2026-12"}).json()["id"]
    plan_id = client.get(f"/api/v1/jobs/{job_id}").json()["plan_id"]
    plan = client.get(f"/api/v1/plans/{plan_id}").json()
    rev = plan["revision"]

    # Find Aarav (E002, id=2) on a WORK day (e.g. 2026-03-02)
    roster = client.get(f"/api/v1/plans/{plan_id}/roster?view=employee&employee=2").json()
    work_cell = next(c for c in roster["rows"][0]["cells"] if c["status"] == "WORK")

    # Edit Aarav to WEEKLY_OFF -> auto-locks and opens COVERAGE_GAP on Glowbar CS/ACC/NDR
    edit_resp = client.put(
        f"/api/v1/plans/{plan_id}/entries",
        json={
            "expected_revision": rev,
            "edits": [
                {
                    "employee_id": 2,
                    "date": work_cell["date"],
                    "status": "WEEKLY_OFF",
                    "note": "Manual override",
                }
            ],
        },
    )
    assert edit_resp.status_code == 200
    body = edit_resp.json()
    assert body["revision"] == rev + 1
    assert any(i["code"] == "COVERAGE_GAP" for i in body["issues_opened"])

    # Cell is now locked and MANUAL
    roster_after = client.get(f"/api/v1/plans/{plan_id}/roster?view=employee&employee=2").json()
    edited = next(c for c in roster_after["rows"][0]["cells"] if c["date"] == work_cell["date"])
    assert edited["status"] == "WEEKLY_OFF"
    assert edited["locked"] is True
    assert edited["source"] == "MANUAL"

    # Stale revision -> HTTP 409
    conflict = client.put(
        f"/api/v1/plans/{plan_id}/entries",
        json={
            "expected_revision": rev,
            "edits": [{"employee_id": 2, "date": work_cell["date"], "status": "WORK"}],
        },
    )
    assert conflict.status_code == 409
    assert conflict.json()["code"] == "VERSION_CONFLICT"

    # Unlock cell
    unlock = client.post(
        f"/api/v1/plans/{plan_id}/entries/lock",
        json={"cells": [{"employee_id": 2, "date": work_cell["date"]}], "locked": False},
    )
    assert unlock.status_code == 200

    # Structural rejection on LEAVE cell (Kabir E005 id=5 on 2026-12-10)
    bad_leave_edit = client.put(
        f"/api/v1/plans/{plan_id}/entries",
        json={"edits": [{"employee_id": 5, "date": "2026-12-10", "status": "WORK"}]},
    )
    assert bad_leave_edit.status_code == 400
    assert bad_leave_edit.json()["code"] == "FIXED_CELL_CANNOT_EDIT"

    # Publish gate blocks while open BLOCKERs exist
    pub_fail = client.post(f"/api/v1/plans/{plan_id}/publish")
    assert pub_fail.status_code == 409
    assert pub_fail.json()["code"] == "PUBLISH_BLOCKED"
    assert any(c["check"] == "NO_OPEN_BLOCKERS" for c in pub_fail.json()["details"]["failed_checks"])

    # Acknowledge all open BLOCKERs (first verify empty reason fails)
    blockers = client.get(f"/api/v1/plans/{plan_id}/issues?severity=BLOCKER&state=OPEN").json()
    assert len(blockers) > 0
    no_reason = client.post(f"/api/v1/issues/{blockers[0]['id']}/acknowledge", json={"reason": "   "})
    assert no_reason.status_code == 400
    assert no_reason.json()["code"] == "REASON_REQUIRED"

    for b in blockers:
        ack = client.post(
            f"/api/v1/issues/{b['id']}/acknowledge",
            json={"reason": "Reviewed and accepted for test"},
        )
        assert ack.status_code == 200
        assert ack.json()["state"] == "ACKNOWLEDGED"

    # Approve the required setup proposal before publishing
    inbox = client.get("/api/v1/inbox?month=2026-12").json()
    staffing_proposals = [
        item for item in inbox["waiting_for_approval"] if item["kind"] == "staffing_proposal"
    ]
    assert staffing_proposals
    for staffing_proposal in staffing_proposals:
        proposal_approval = client.post(
            "/api/v1/inbox/decide",
            json={
                "kind": "staffing_proposal",
                "employee_id": staffing_proposal["employee_id"],
                "process_id": staffing_proposal["process_id"],
                "month": "2026-12",
            },
        )
        assert proposal_approval.status_code == 200

    # Now publish succeeds and records holiday work comp-off credits
    pub_ok = client.post(f"/api/v1/plans/{plan_id}/publish")
    assert pub_ok.status_code == 200, pub_ok.json()
    assert pub_ok.json()["status"] == "PUBLISHED"
    assert pub_ok.json()["holiday_credits_added"] > 0

    ledger_rows = db_session.execute(
        select(CompOffLedger).where(CompOffLedger.plan_id == plan_id)
    ).scalars().all()
    assert len(ledger_rows) == pub_ok.json()["holiday_credits_added"]
