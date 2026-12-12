"""Pure AutopilotEngine helpers for safe-fix classification, staffing proposals, and comp-off proposals."""

import datetime as dt
from typing import Any

from app.engines.calendar_engine import active_assignments_on, blocking_leave_on, employee_can_work, is_employed, is_operating, required
from app.engines.plain_text import format_plain_date
from app.engines.snapshot import CoverageCellData, EntryData, Snapshot
from app.engines.suggestions import Suggestion
from app.engines.validator import compute_supply


UNSAFE_SUGGESTION_TYPES = frozenset({"CALL_IN_WITH_COMP_OFF", "ACCEPT_RISK", "MOVE_LEAVE"})


def is_safe_suggestion(
    suggestion: Suggestion,
    entries: dict[tuple[int, dt.date], EntryData],
) -> bool:
    """Return True if applying this suggestion adds no problems, owes no comp-off, and touches no locked cell."""
    if suggestion.type in UNSAFE_SUGGESTION_TYPES:
        return False
    if suggestion.new_blockers > 0 or suggestion.new_warnings > 0:
        return False
    for edit in suggestion.changes.get("edits") or []:
        eid = int(edit["employee_id"])
        d = dt.date.fromisoformat(str(edit["date"]))
        existing = entries.get((eid, d))
        if existing is not None and existing.locked:
            return False
    return True


def propose_staffing_for_unstaffed(
    snapshot: Snapshot,
    process_id: int,
    limit: int = 3,
) -> list[dict[str, Any]]:
    """Propose the best-skilled active employees with spare capacity for an unstaffed/understaffed process."""
    proc = snapshot.processes.get(process_id)
    if proc is None:
        return []
    brand = snapshot.brands.get(proc.brand_id)
    brand_name = brand.name if brand else f"Client {proc.brand_id}"

    # Compute current allocation_pct per employee
    alloc_by_emp: dict[int, int] = {}
    assigned_procs_by_emp: dict[int, set[int]] = {}
    for a in snapshot.assignments:
        alloc_by_emp[a.employee_id] = alloc_by_emp.get(a.employee_id, 0) + a.allocation_pct
        assigned_procs_by_emp.setdefault(a.employee_id, set()).add(a.process_id)

    candidates: list[tuple[tuple[int, int, int, int, str], dict[str, Any]]] = []
    for emp_id, emp in snapshot.employees.items():
        if not emp.active:
            continue
        if process_id in assigned_procs_by_emp.get(emp_id, set()):
            continue

        total_alloc = alloc_by_emp.get(emp_id, 0)
        has_skill = proc.process_type_code in emp.skills
        same_pod = brand is not None and emp.pod_id == brand.pod_id
        is_floater = emp.role == "FLOATER"
        spare = max(0, 100 - total_alloc)

        # Rank: matching skill first, then floater/same pod, then lowest current allocation
        score = (
            0 if has_skill else 1,
            0 if is_floater else (1 if same_pod else 2),
            total_alloc,
            len(assigned_procs_by_emp.get(emp_id, set())),
            emp.name,
        )
        skill_note = f"knows {proc.process_type_code}" if has_skill else "cross-trained teammate"
        pod_obj = snapshot.pods.get(emp.pod_id)
        pod_name = pod_obj.name if pod_obj else "another team"
        candidates.append(
            (
                score,
                {
                    "employee_id": emp.id,
                    "employee_name": emp.name,
                    "process_id": proc.id,
                    "process_label": f"{brand_name} {proc.process_type_code}",
                    "assignment_type": "BACKUP",
                    "has_skill": has_skill,
                    "same_pod": same_pod,
                    "spare_capacity_pct": spare,
                    "description": f"Assign {emp.name} as backup for {brand_name} {proc.process_type_code} ({skill_note}, {pod_name}).",
                },
            )
        )

    candidates.sort(key=lambda item: item[0])
    return [item[1] for item in candidates[:limit]]


def propose_comp_off_dates(
    snapshot: Snapshot,
    entries: dict[tuple[int, dt.date], EntryData],
    coverage: list[CoverageCellData],
) -> list[dict[str, Any]]:
    """For employees who worked a public holiday, propose a safe comp-off date within 14 days."""
    proposals: list[dict[str, Any]] = []
    month_dates = list(snapshot.dates)
    if not month_dates:
        return proposals

    for emp_id, emp in sorted(snapshot.employees.items(), key=lambda kv: kv[1].name):
        if not emp.active:
            continue

        worked_holidays = [
            d
            for d in month_dates
            if d in snapshot.public_holidays
            and entries.get((emp_id, d)) is not None
            and entries[(emp_id, d)].status == "WORK"
        ]
        existing_comp_offs = {
            d
            for d in month_dates
            if entries.get((emp_id, d)) is not None and entries[(emp_id, d)].status == "COMP_OFF"
        }

        if not worked_holidays:
            continue

        # Only propose if there are fewer scheduled comp-offs than worked holidays
        needed_count = max(0, len(worked_holidays) - len(existing_comp_offs))
        if needed_count == 0:
            continue

        for holiday_date in worked_holidays[:needed_count]:
            best_date: dt.date | None = None
            for d in month_dates:
                if d <= holiday_date or (d - holiday_date).days > 14:
                    continue
                if d in existing_comp_offs:
                    continue
                ent = entries.get((emp_id, d))
                if ent is None or ent.locked or ent.status != "WORK":
                    continue
                if not is_employed(emp, d) or blocking_leave_on(snapshot, emp_id, d) is not None:
                    continue

                # Check if taking this employee off on date d leaves any process under-covered
                safe_to_take_off = True
                for cov in coverage:
                    if cov.employee_id == emp_id and cov.date == d:
                        proc = snapshot.processes.get(cov.process_id)
                        if proc is not None and is_operating(snapshot, proc, d):
                            req = required(snapshot, proc, d)
                            sup = compute_supply(snapshot, proc.id, d, entries, coverage)
                            if sup - 1 < req:
                                safe_to_take_off = False
                                break
                if safe_to_take_off:
                    best_date = d
                    break

            if best_date is not None:
                proposals.append(
                    {
                        "employee_id": emp_id,
                        "employee_name": emp.name,
                        "holiday_date": holiday_date.isoformat(),
                        "proposed_date": best_date.isoformat(),
                        "description": (
                            f"Give {emp.name} a comp-off on {format_plain_date(best_date)} "
                            f"for working the holiday on {format_plain_date(holiday_date)}."
                        ),
                    }
                )
    return proposals
