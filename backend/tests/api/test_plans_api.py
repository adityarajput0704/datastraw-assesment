import time

from app.seed import seed_database


def test_generate_seeded_month_and_all_five_views(client, db_session):
    seed_database(db_session)

    t0 = time.monotonic()
    resp = client.post("/api/v1/plans", json={"month": "2026-03", "name": "March Baseline"})
    assert resp.status_code == 202
    job_id = resp.json()["id"]

    job = client.get(f"/api/v1/jobs/{job_id}").json()
    elapsed = time.monotonic() - t0
    assert job["status"] == "DONE"
    assert elapsed < 30.0
    plan_id = job["plan_id"]
    assert plan_id is not None

    # List & get plan
    plans = client.get("/api/v1/plans?month=2026-03").json()
    assert len(plans) == 1
    assert plans[0]["id"] == plan_id
    assert plans[0]["status"] == "DRAFT"

    # Company view (36 employees x 31 days)
    company = client.get(f"/api/v1/plans/{plan_id}/roster?view=company").json()
    assert len(company["days"]) == 31
    assert len(company["rows"]) == 36
    assert len(company["coverage"]) > 0

    # Pod view (lead pinned on top)
    pod_view = client.get(f"/api/v1/plans/{plan_id}/roster?view=pod&pod=1").json()
    assert len(pod_view["rows"]) == 9
    assert pod_view["rows"][0]["employee"]["role"] == "LEAD"

    # Brand view
    brand_view = client.get(f"/api/v1/plans/{plan_id}/roster?view=brand&brand=1").json()
    assert len(brand_view["rows"]) >= 1
    assert all(c["brand_id"] == 1 for c in brand_view["coverage"])

    # Process view
    proc_view = client.get(f"/api/v1/plans/{plan_id}/roster?view=process&process=1").json()
    assert all(c["process_id"] == 1 for c in proc_view["coverage"])

    # Employee view
    emp_view = client.get(f"/api/v1/plans/{plan_id}/roster?view=employee&employee=2").json()
    assert len(emp_view["rows"]) == 1

    # Coverage matrix endpoint
    cov = client.get(f"/api/v1/plans/{plan_id}/coverage").json()
    assert len(cov["days"]) == 31
    assert len(cov["coverage"]) == 62 * 31
