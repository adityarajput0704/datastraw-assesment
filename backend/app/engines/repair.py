"""Pure RepairEngine re-solving a bounded region around changed employees/dates (Section 9.4)."""

from dataclasses import dataclass
import datetime as dt
from typing import Any

from app.engines.calendar_engine import week_monday
from app.engines.snapshot import CoverageCellData, EntryData, Snapshot
from app.engines.solver import solve_roster
from app.engines.validator import ValidationScope, validate


@dataclass(frozen=True)
class RepairDiffCell:
    employee_id: int
    employee_name: str
    date: dt.date
    old_status: str | None
    new_status: str | None


@dataclass(frozen=True)
class RepairProposal:
    region_employee_ids: tuple[int, ...]
    region_dates: tuple[dt.date, ...]
    proposed_entries: dict[tuple[int, dt.date], EntryData]
    proposed_coverage: tuple[CoverageCellData, ...]
    changed_cells: tuple[RepairDiffCell, ...]
    issues_opened: list[dict[str, Any]]
    issues_closed: list[dict[str, Any]]
    fairness_delta: int
    stats: dict[str, Any]


def _weekend_spread(snapshot: Snapshot, entries: dict[tuple[int, dt.date], EntryData]) -> int:
    counts = [
        sum(
            1
            for d in snapshot.dates
            if d.weekday() in (5, 6)
            and entries.get((eid, d)) is not None
            and entries[(eid, d)].status == "WORK"
        )
        for eid, emp in snapshot.employees.items()
        if emp.active and emp.role != "FLOATER"
    ]
    if not counts:
        return 0
    return max(counts) - min(counts)


def propose_repair(
    snapshot: Snapshot,
    current_entries: dict[tuple[int, dt.date], EntryData],
    current_coverage: list[CoverageCellData],
    affected_employee_ids: set[int],
    affected_dates: set[dt.date],
) -> RepairProposal:
    """Re-solve only the bounded region around affected employees and dates (Section 9.4)."""
    # 1. Expand region_employees to peers & backups on shared processes
    affected_procs = {
        a.process_id
        for a in snapshot.assignments
        if a.employee_id in affected_employee_ids
    }
    region_emps = set(affected_employee_ids)
    for a in snapshot.assignments:
        if a.process_id in affected_procs:
            region_emps.add(a.employee_id)

    # 2. Expand region_dates to entire ISO weeks containing affected_dates
    affected_weeks = {week_monday(d) for d in affected_dates} if affected_dates else {
        week_monday(d) for d in snapshot.dates
    }
    region_dates = {d for d in snapshot.dates if week_monday(d) in affected_weeks}

    # 3. Freeze everything outside the region AND every locked cell inside it
    frozen_cells: set[tuple[int, dt.date]] = set()
    for (eid, d), entry in current_entries.items():
        if eid not in region_emps or d not in region_dates or entry.locked:
            frozen_cells.add((eid, d))

    # 4. Warm-start CP-SAT with stability penalty (200)
    res = solve_roster(
        snapshot,
        frozen_cells=frozen_cells,
        warm_start_entries=current_entries,
        warm_start_coverage=current_coverage,
        minimize_changes=True,
    )

    # 5. Compute cell diff + validation diff
    changed_cells: list[RepairDiffCell] = []
    for (eid, d), new_ent in sorted(res.entries.items(), key=lambda x: (x[0][0], x[0][1])):
        old_ent = current_entries.get((eid, d))
        old_st = old_ent.status if old_ent else None
        if old_st != new_ent.status:
            emp = snapshot.employees.get(eid)
            changed_cells.append(
                RepairDiffCell(
                    employee_id=eid,
                    employee_name=emp.name if emp else str(eid),
                    date=d,
                    old_status=old_st,
                    new_status=new_ent.status,
                )
            )

    before_issues = validate(snapshot, current_entries, current_coverage)
    after_issues = validate(snapshot, res.entries, list(res.coverage))
    before_fps = {i.fingerprint for i in before_issues}
    after_fps = {i.fingerprint for i in after_issues}

    opened = [
        {"code": i.code, "severity": i.severity, "date": i.date.isoformat() if i.date else None, "message": i.message}
        for i in after_issues
        if i.fingerprint not in before_fps
    ]
    closed = [
        {"code": i.code, "severity": i.severity, "date": i.date.isoformat() if i.date else None, "message": i.message}
        for i in before_issues
        if i.fingerprint not in after_fps
    ]

    fairness_delta = _weekend_spread(snapshot, res.entries) - _weekend_spread(snapshot, current_entries)

    return RepairProposal(
        region_employee_ids=tuple(sorted(region_emps)),
        region_dates=tuple(sorted(region_dates)),
        proposed_entries=res.entries,
        proposed_coverage=res.coverage,
        changed_cells=tuple(changed_cells),
        issues_opened=opened,
        issues_closed=closed,
        fairness_delta=fairness_delta,
        stats=res.stats,
    )
