import time

from app.seed import seed_database


def test_generate_current_and_future_months_and_past_read_only(client, db_session):
    seed_database(db_session)

    # Past month cannot generate new schedules
    past_resp = client.post("/api/v1/plans", json={"month": "2026-11"})
    assert past_resp.status_code == 400
    assert past_resp.json()["code"] == "PAST_MONTH_READ_ONLY"

    # Current month completes in the two-stage solver's configured time budget.
    t0 = time.monotonic()
    resp = client.post("/api/v1/plans", json={"month": "2026-12", "name": "December Baseline"})
    assert resp.status_code == 202
    job_id = resp.json()["id"]

    job = client.get(f"/api/v1/jobs/{job_id}").json()
    elapsed = time.monotonic() - t0
    assert job["status"] == "DONE"
    assert elapsed < 60.0
    plan_id = job["plan_id"]
    assert plan_id is not None

    # Future month (2027-01) is also customizable
    fut_resp = client.post("/api/v1/plans", json={"month": "2027-01", "name": "January Future"})
    assert fut_resp.status_code == 202
    assert client.get(f"/api/v1/jobs/{fut_resp.json()['id']}").json()["status"] == "DONE"

    # Dashboard summary endpoint
    dash = client.get("/api/v1/dashboard?month=2026-12").json()
    assert dash["staff_count"] == 38
    assert dash["brand_count"] == 30
    assert dash["active_plan"]["id"] == plan_id
    assert dash["is_past_month"] is False

    # Company view (38 employees x 31 days)
    company = client.get(f"/api/v1/plans/{plan_id}/roster?view=company").json()
    assert len(company["days"]) == 31
    assert len(company["rows"]) == 38
    assert len(company["coverage"]) > 0

    # Pod view (lead pinned on top)
    pod_view = client.get(f"/api/v1/plans/{plan_id}/roster?view=pod&pod=1").json()
    assert len(pod_view["rows"]) == 10
    assert pod_view["rows"][0]["employee"]["role"] == "LEAD"

    # Brand, Process, Employee views & Coverage
    brand_view = client.get(f"/api/v1/plans/{plan_id}/roster?view=brand&brand=1").json()
    assert all(c["brand_id"] == 1 for c in brand_view["coverage"])
    proc_view = client.get(f"/api/v1/plans/{plan_id}/roster?view=process&process=1").json()
    assert all(c["process_id"] == 1 for c in proc_view["coverage"])
    emp_view = client.get(f"/api/v1/plans/{plan_id}/roster?view=employee&employee=2").json()
    assert len(emp_view["rows"]) == 1

    cov = client.get(f"/api/v1/plans/{plan_id}/coverage").json()
    assert len(cov["days"]) == 31
    assert len(cov["coverage"]) == 62 * 31
