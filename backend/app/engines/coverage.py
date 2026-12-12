"""Single pure coverage definition used by solver, validator, report, and summary."""

import datetime as dt

from app.engines.calendar_engine import active_assignments_on, is_operating, required as cal_required
from app.engines.snapshot import CoverageCellData, EntryData, ProcessData, Snapshot


def required(snapshot: Snapshot, proc: ProcessData, d: dt.date) -> int:
    """Return required headcount for process on date d (0 when closed)."""
    if not is_operating(snapshot, proc, d):
        return 0
    return cal_required(snapshot, proc, d)


def supply(
    snapshot: Snapshot,
    proc_id: int,
    d: dt.date,
    entries: dict[tuple[int, dt.date], EntryData],
    coverage_rows: list[CoverageCellData],
) -> int:
    """Count qualified, working staff covering proc_id on date d (PRIMARY + relief/FLOATER/BACKUP/SHARED)."""
    proc = snapshot.processes.get(proc_id)
    if proc is None:
        return 0

    counted_emps: set[int] = set()
    for emp_id, emp in snapshot.employees.items():
        if not emp.active:
            continue
        ent = entries.get((emp_id, d))
        if ent is None or ent.status != "WORK":
            continue
        for asgn in active_assignments_on(snapshot, emp_id, d):
            if asgn.process_id == proc_id and asgn.type == "PRIMARY":
                counted_emps.add(emp_id)
                break

    for cov in coverage_rows:
        if cov.process_id != proc_id or cov.date != d or cov.employee_id in counted_emps:
            continue
        emp = snapshot.employees.get(cov.employee_id)
        if emp is None or not emp.active:
            continue
        ent = entries.get((cov.employee_id, d))
        if ent is None or ent.status != "WORK":
            continue
        if emp.skills and proc.process_type_code not in emp.skills:
            continue
        counted_emps.add(cov.employee_id)

    return len(counted_emps)


def uncovered(
    snapshot: Snapshot,
    proc_id: int,
    d: dt.date,
    entries: dict[tuple[int, dt.date], EntryData],
    coverage_rows: list[CoverageCellData],
) -> int:
    """Return uncovered headcount for proc_id on date d."""
    proc = snapshot.processes.get(proc_id)
    if proc is None:
        return 0
    req = required(snapshot, proc, d)
    if req <= 0:
        return 0
    return max(0, req - supply(snapshot, proc_id, d, entries, coverage_rows))
