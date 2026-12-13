from pathlib import Path
import time

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.seed as seed_mod
from app.config import get_settings
from app.db import Base
from app.main import create_app
from app.models.organization import Brand, Employee, Pod, Process
from app.seed import seed_database


def test_seed_on_startup_and_static_spa_serving(tmp_path, monkeypatch):
    db_file = tmp_path / "startup_test.db"
    static_dir = tmp_path / "static"
    static_dir.mkdir()
    (static_dir / "index.html").write_text("<html><body>Smart Roster SPA</body></html>")

    eng = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    SessionLocal = sessionmaker(bind=eng, autoflush=False, autocommit=False, expire_on_commit=False)
    monkeypatch.setattr(seed_mod, "engine", eng)
    monkeypatch.setattr("app.db.engine", eng)
    monkeypatch.setattr("app.db.SessionLocal", SessionLocal)
    monkeypatch.setenv("SEED_ON_STARTUP", "true")
    monkeypatch.setenv("STATIC_DIR", str(static_dir))
    get_settings.cache_clear()

    try:
        test_app = create_app()
        with TestClient(test_app) as c:
            assert c.get("/health").json() == {"status": "ok"}
            spa = c.get("/")
            assert spa.status_code == 200
            assert "Smart Roster SPA" in spa.text
        with SessionLocal() as db:
            assert db.execute(select(func.count(Pod.id))).scalar_one() == 4
            assert db.execute(select(func.count(Employee.id))).scalar_one() == 38
            dash = c.get("/api/v1/dashboard?month=2026-12").json()
            assert dash["active_plan"]["month"] == "2026-12"
            nov = c.get("/api/v1/plans?month=2026-11").json()
            assert len(nov) == 1 and nov[0]["status"] == "PUBLISHED"
    finally:
        get_settings.cache_clear()
        eng.dispose()


def test_full_acceptance_scenarios(client, db_session):
    """End-to-end verification of all acceptance criteria in the project brief."""
    # Seed sample data (idempotent)
    seed_database(db_session)
    assert db_session.execute(select(func.count(Pod.id))).scalar_one() == 4
    assert db_session.execute(select(func.count(Employee.id))).scalar_one() == 38
    assert db_session.execute(select(func.count(Brand.id))).scalar_one() == 30
    assert db_session.execute(select(func.count(Process.id))).scalar_one() == 62

    # Acceptance 1: Generate a roster within the two-stage solver time budget
    t0 = time.monotonic()
    gen_resp = client.post("/api/v1/plans", json={"month": "2026-12", "name": "Acceptance Draft"})
    assert gen_resp.status_code == 202
    job = client.get(f"/api/v1/jobs/{gen_resp.json()['id']}").json()
    assert job["status"] == "DONE"
    assert (time.monotonic() - t0) < 60.0
    plan_id = job["plan_id"]

    # Acceptance 2: Approving a leave for the only employee of a 365-day brand (Glowbar/Aarav)
    # creates a COVERAGE_GAP/UNAVOIDABLE_GAP; ranked suggestions appear; applying closes it
    leaves = client.get("/api/v1/leaves?status=PENDING").json()
    aarav_leave = next(lv for lv in leaves if lv["employee_id"] == 2)
    assert (
        client.patch(f"/api/v1/leaves/{aarav_leave['id']}", json={"status": "APPROVED"}).status_code
        == 200
    )

    # Plan is now stale and cannot publish
    pub_stale = client.post(f"/api/v1/plans/{plan_id}/publish")
    assert pub_stale.status_code == 409

    # Re-check opens the Glowbar gap
    recheck = client.post(f"/api/v1/plans/{plan_id}/recheck").json()
    assert recheck["plan"]["is_stale"] is False
    glow_gaps = client.get(
        f"/api/v1/plans/{plan_id}/issues?brand=1&severity=BLOCKER&state=OPEN"
    ).json()
    assert len(glow_gaps) > 0

    gap = next((g for g in glow_gaps if g["date"] == "2026-12-15"), glow_gaps[0])
    sugs = client.get(f"/api/v1/issues/{gap['id']}/suggestions").json()
    sug_types = [s["type"] for s in sugs]
    assert "ACCEPT_RISK" in sug_types
    assert any(t in sug_types for t in ("USE_BACKUP", "BORROW_FROM_POD", "CALL_IN_WITH_COMP_OFF"))

    best = sugs[0]
    if best["type"] != "ACCEPT_RISK":
        res = client.post(
            f"/api/v1/plans/{plan_id}/suggestions/apply",
            json={"issue_id": gap["id"], "suggestion_id": best["id"]},
        ).json()
        assert any(c["id"] == gap["id"] for c in res["issues_closed"])

    # Acceptance 3: Manual edit breaking coverage shows new issue immediately & locks cell
    roster = client.get(f"/api/v1/plans/{plan_id}/roster?view=employee&employee=2").json()
    work_day = next(c for c in roster["rows"][0]["cells"] if c["status"] == "WORK")
    plan_rev = client.get(f"/api/v1/plans/{plan_id}").json()["revision"]
    edit_res = client.put(
        f"/api/v1/plans/{plan_id}/entries",
        json={
            "expected_revision": plan_rev,
            "edits": [{"employee_id": 2, "date": work_day["date"], "status": "WEEKLY_OFF"}],
        },
    ).json()
    assert any(i["code"] == "COVERAGE_GAP" for i in edit_res["issues_opened"])
    roster_after = client.get(f"/api/v1/plans/{plan_id}/roster?view=employee&employee=2").json()
    edited_cell = next(c for c in roster_after["rows"][0]["cells"] if c["date"] == work_day["date"])
    assert edited_cell["locked"] is True

    # Acceptance 4: Open BLOCKER blocks publish; accepting all blockers allows publish
    assert client.post(f"/api/v1/plans/{plan_id}/publish").status_code == 409
    open_blockers = client.get(f"/api/v1/plans/{plan_id}/issues?severity=BLOCKER&state=OPEN").json()
    for b in open_blockers:
        assert (
            client.post(
                f"/api/v1/issues/{b['id']}/acknowledge",
                json={"reason": "Approved exception"},
            ).status_code
            == 200
        )
    inbox = client.get("/api/v1/inbox?month=2026-12").json()
    staffing_proposals = [
        item for item in inbox["waiting_for_approval"] if item["kind"] == "staffing_proposal"
    ]
    for proposal in staffing_proposals:
        assert (
            client.post(
                "/api/v1/inbox/decide",
                json={
                    "kind": "staffing_proposal",
                    "employee_id": proposal["employee_id"],
                    "process_id": proposal["process_id"],
                    "month": "2026-12",
                },
            ).status_code
            == 200
        )
    pub_ok = client.post(f"/api/v1/plans/{plan_id}/publish")
    assert pub_ok.status_code == 200
    assert pub_ok.json()["status"] == "PUBLISHED"

    # Acceptance 5: Editing published roster creates revised draft while published stays unchanged
    assert (
        client.put(
            f"/api/v1/plans/{plan_id}/entries",
            json={"edits": [{"employee_id": 2, "date": work_day["date"], "status": "WORK"}]},
        ).status_code
        == 409
    )
    v2 = client.post(f"/api/v1/plans/{plan_id}/revise").json()
    assert v2["status"] == "DRAFT"
    assert v2["parent_plan_id"] == plan_id
    assert client.get(f"/api/v1/plans/{plan_id}").json()["status"] == "PUBLISHED"
