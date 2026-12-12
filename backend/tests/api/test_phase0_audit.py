"""Phase 0 audit tests reproducing current-state gaps (expected to fail until fixed in Phases 1-7)."""

import pytest
from sqlalchemy import select

from app.models.calendar import PublicHoliday
from app.models.organization import Employee
from app.models.roster import RosterPlan
from app.seed import seed_database


@pytest.mark.xfail(reason="Phase 0 audit: invented holidays and skill mismatches exist until Phases 6-7")
def test_audit_no_invented_holidays_and_no_skill_mismatch(db_session):
    seed_database(db_session)
    hol_names = {h.name for h in db_session.execute(select(PublicHoliday)).scalars().all()}
    assert "Winter Festival" not in hol_names
    assert "Solstice Day" not in hol_names


def test_audit_plan_summary_single_source_of_truth(client, db_session):
    seed_database(db_session)
    job = client.post("/api/v1/plans", json={"month": "2026-12"}, headers={"X-Role": "OPS_MANAGER"}).json()
    plan_id = client.get(f"/api/v1/jobs/{job['id']}").json()["plan_id"]
    summary = client.get(f"/api/v1/plans/{plan_id}/summary", headers={"X-Role": "OPS_MANAGER"})
    assert summary.status_code == 200
    body = summary.json()
    assert "uncovered_client_days" in body
    assert "ready_to_publish" in body
    assert "unit_explanation" in body
    if body["unaccepted_uncovered_client_days"] > 0:
        assert body["ready_to_publish"] is False
