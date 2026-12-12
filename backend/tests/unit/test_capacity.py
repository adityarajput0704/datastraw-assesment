"""Phase 3 unit tests for CapacityPlanner staffing check."""

from app.engines.capacity import compute_staffing_check
from app.repositories.snapshot_repo import build_snapshot
from app.seed import seed_database


def test_staffing_check_computes_weekly_relief_and_shortfall(db_session):
    seed_database(db_session)
    snap_dec = build_snapshot(db_session, "2026-12")
    res_dec = compute_staffing_check(snap_dec)
    assert res_dec["single_person_clients"] == 13
    assert res_dec["active_floaters"] == 4
    assert len(res_dec["weeks"]) >= 4

    snap_jan = build_snapshot(db_session, "2027-01")
    res_jan = compute_staffing_check(snap_jan)
    assert res_jan["zero_gaps_possible"] is True
    assert res_jan["total_shortfall"] == 0
