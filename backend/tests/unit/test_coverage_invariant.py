"""Step 2 invariant test: solver_missing_total == validator_uncovered_total."""

from app.engines.coverage import uncovered
from app.engines.solver import solve_roster
from app.repositories.snapshot_repo import build_snapshot
from app.seed import seed_database


def test_solver_missing_equals_validator_uncovered_on_seeded_months(db_session):
    seed_database(db_session)
    for month in ("2027-01", "2027-02"):
        snap = build_snapshot(db_session, month, override_settings={"solver_random_seed": 1})
        res = solve_roster(snap)
        val_uncovered = sum(
            uncovered(snap, p.id, d, res.entries, list(res.coverage))
            for d in snap.dates
            for p in snap.processes.values()
        )
        assert res.stats["missing_total"] == val_uncovered
