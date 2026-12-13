from sqlalchemy import func, select

from app.models.organization import Brand, Employee, Pod, Process
from app.models.calendar import PublicHoliday
from app.seed import seed_database


def test_seed_idempotent_and_expected_counts(db_session):
    first = seed_database(db_session)
    assert first["pods"] == 4
    assert first["employees"] == 38
    assert first["brands"] == 30
    assert first["processes"] == 62
    assert first["holidays"] == 12

    second = seed_database(db_session)
    assert second == {"skipped": 1}

    assert db_session.execute(select(func.count(Pod.id))).scalar_one() == 4
    assert db_session.execute(select(func.count(Employee.id))).scalar_one() == 38
    assert db_session.execute(select(func.count(Brand.id))).scalar_one() == 30
    assert db_session.execute(select(func.count(Process.id))).scalar_one() == 62
    assert db_session.execute(select(func.count(PublicHoliday.id))).scalar_one() == 12


def test_master_data_crud_and_guards(client):
    # Pods
    r = client.post("/api/v1/pods", json={"name": "Echo"})
    assert r.status_code == 201
    pod_id = r.json()["id"]

    # Employees
    r = client.post(
        "/api/v1/employees",
        json={
            "code": "E999",
            "name": "Test Agent",
            "pod_id": pod_id,
            "role": "AGENT",
            "skills": ["CS"],
            "preferred_off_weekdays": [6],
        },
    )
    assert r.status_code == 201
    emp_id = r.json()["id"]

    # Process type & Calendar profile
    pt_id = client.post("/api/v1/process-types", json={"code": "CS", "name": "Support"}).json()["id"]
    cp_id = client.post(
        "/api/v1/calendar-profiles",
        json={"name": "365", "operating_weekdays": [0, 1, 2, 3, 4, 5, 6], "observe_public_holidays": False},
    ).json()["id"]

    # Brand & Process
    brand_id = client.post(
        "/api/v1/brands",
        json={"name": "TestBrand", "code": "TST", "pod_id": pod_id},
    ).json()["id"]
    proc_id = client.post(
        "/api/v1/processes",
        json={
            "brand_id": brand_id,
            "process_type_id": pt_id,
            "name": "TestBrand CS",
            "calendar_profile_id": cp_id,
            "min_staff_default": 1,
            "priority": "HIGH",
        },
    ).json()["id"]

    # Assignment + delete precheck
    asgn_id = client.post(
        "/api/v1/assignments",
        json={
            "employee_id": emp_id,
            "process_id": proc_id,
            "type": "PRIMARY",
            "start_date": "2026-03-01",
        },
    ).json()["id"]

    dry = client.delete(f"/api/v1/assignments/{asgn_id}?dry_run=true")
    assert dry.status_code == 200
    assert dry.json()["deleted"] is False
    assert dry.json()["unstaffed_processes"][0]["process_id"] == proc_id

    real_del = client.delete(f"/api/v1/assignments/{asgn_id}")
    assert real_del.status_code == 200
    assert real_del.json()["deleted"] is True
    assert real_del.json()["unstaffed_processes"][0]["process_id"] == proc_id

    # Leave creation & X-Role guard
    lv = client.post(
        "/api/v1/leaves",
        json={
            "employee_id": emp_id,
            "start_date": "2026-03-10",
            "end_date": "2026-03-11",
            "type": "PLANNED_LEAVE",
            "status": "PENDING",
        },
    )
    assert lv.status_code == 201
    leave_id = lv.json()["id"]

    forbidden = client.patch(
        f"/api/v1/leaves/{leave_id}",
        json={"status": "APPROVED"},
        headers={"X-Role": "AGENT"},
    )
    assert forbidden.status_code == 403
    assert forbidden.json()["code"] == "FORBIDDEN_ROLE"

    approved = client.patch(
        f"/api/v1/leaves/{leave_id}",
        json={"status": "APPROVED"},
        headers={"X-Role": "MANAGER"},
    )
    assert approved.status_code == 200
    assert approved.json()["status"] == "APPROVED"

    # Settings defaults & update
    s_get = client.get("/api/v1/settings")
    assert s_get.status_code == 200
    assert s_get.json()["rest_vs_coverage"] == "PROTECT_REST"
    s_put = client.put("/api/v1/settings", json={"values": {"max_consecutive_days": 5}})
    assert s_put.status_code == 200
    assert s_put.json()["max_consecutive_days"] == 5

    # Soft deletes
    assert client.delete(f"/api/v1/employees/{emp_id}").json()["active"] is False
    assert client.delete(f"/api/v1/processes/{proc_id}").json()["active"] is False
    assert client.delete(f"/api/v1/brands/{brand_id}").json()["active"] is False
