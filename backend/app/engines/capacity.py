"""Pure CapacityPlanner engine: weekly relief demand vs floater capacity and minimum staffing proof."""

from collections import defaultdict
from typing import Any

from app.engines.calendar_engine import is_operating, required, week_monday
from app.engines.plain_text import format_plain_date
from app.engines.snapshot import Snapshot


def compute_staffing_check(snapshot: Snapshot) -> dict[str, Any]:
    """Compute weekly single-person relief demand vs floater-days available and exact shortfall."""
    floaters = [e for e in snapshot.employees.values() if e.role == "FLOATER" and e.active]

    brand_emps: dict[int, set[int]] = defaultdict(set)
    for a in snapshot.assignments:
        p = snapshot.processes.get(a.process_id)
        emp = snapshot.employees.get(a.employee_id)
        if p and emp and emp.active and emp.role != "FLOATER":
            brand_emps[p.brand_id].add(emp.id)
    single_brands = {bid for bid, eids in brand_emps.items() if len(eids) == 1}

    weeks_map: dict[Any, list[Any]] = defaultdict(list)
    for d in snapshot.dates:
        weeks_map[week_monday(d)].append(d)

    weeks: list[dict[str, Any]] = []
    total_shortfall = 0
    recommendations: list[str] = []

    for wm in sorted(weeks_map):
        wk_days = len(weeks_map[wm])
        fl_avail = len(floaters) * max(0, wk_days - (1 if wk_days >= 4 else 0))
        relief = len(single_brands) if wk_days >= 4 else 0
        shortfall = max(0, relief - fl_avail)
        total_shortfall += shortfall
        weeks.append(
            {
                "week_start": wm.isoformat(),
                "week_label": format_plain_date(wm),
                "days_in_month": wk_days,
                "relief_needed": relief,
                "floater_days_available": fl_avail,
                "shortfall": shortfall,
            }
        )
        if shortfall > 0:
            extra_needed = (shortfall + 5) // 6
            recommendations.append(
                f"Add {extra_needed} floater with CS, ACC, NDR skills from {format_plain_date(wm)} to cover {shortfall} relief day(s)."
            )

    return {
        "month": snapshot.month,
        "single_person_clients": len(single_brands),
        "active_floaters": len(floaters),
        "zero_gaps_possible": total_shortfall == 0,
        "total_shortfall": total_shortfall,
        "weeks": weeks,
        "recommendations": recommendations,
    }
