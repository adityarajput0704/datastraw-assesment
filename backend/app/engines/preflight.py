"""Pure PreflightEngine identifying structural feasibility issues before solving (Section 7.3)."""

from dataclasses import dataclass
import datetime as dt

from app.engines.calendar_engine import employee_can_work, is_employed, is_operating, required
from app.engines.snapshot import Snapshot
from app.engines.validator import IssueResult, _make_issue


@dataclass(frozen=True)
class PreflightReport:
    issues: tuple[IssueResult, ...]
    unavoidable_gap_count: int
    unstaffed_count: int
    understaffed_count: int
    spof_count: int


def run_preflight(snapshot: Snapshot) -> PreflightReport:
    """Analyze Snapshot before solving to surface structural conflicts."""
    issues: list[IssueResult] = []
    unavoidable = 0
    unstaffed = 0
    understaffed = 0
    spof = 0

    for proc in snapshot.processes.values():
        if not proc.active:
            continue
        brand = snapshot.brands.get(proc.brand_id)
        if brand is not None and not brand.active:
            continue
        brand_name = brand.name if brand else str(proc.brand_id)

        # SPOF_RISK: open 7 days a week and eligible assigned count == required
        all_7_open = (
            len(snapshot.dates) >= 7
            and all(is_operating(snapshot, proc, d) for d in snapshot.dates[:7])
        )
        if all_7_open:
            eligible_staff = {
                a.employee_id
                for a in snapshot.assignments
                if a.process_id == proc.id
                and a.start_date <= snapshot.dates[-1]
                and (a.end_date is None or a.end_date >= snapshot.dates[0])
                and a.employee_id in snapshot.employees
                and snapshot.employees[a.employee_id].active
            }
            req_max = max((required(snapshot, proc, d) for d in snapshot.dates), default=0)
            if req_max > 0 and len(eligible_staff) == req_max:
                spof += 1
                names = [snapshot.employees[eid].name for eid in sorted(eligible_staff)]
                issues.append(
                    _make_issue(
                        code="SPOF_RISK",
                        severity="INFO",
                        level="COVERAGE",
                        fingerprint=f"SPOF_RISK:p:{proc.id}",
                        brand_id=proc.brand_id,
                        process_id=proc.id,
                        message=(
                            f"{brand_name} / {proc.name} has only {len(eligible_staff)} assigned "
                            f"staff ({', '.join(names)}) for 7-day service; any weekly off leaves a gap."
                        ),
                        details={
                            "cause": "SINGLE_POINT_OF_FAILURE",
                            "assigned_employees": sorted(eligible_staff),
                            "required": req_max,
                        },
                    )
                )

        for d in snapshot.dates:
            req = required(snapshot, proc, d)
            if req <= 0:
                continue

            active_asgns = [
                a
                for a in snapshot.assignments
                if a.process_id == proc.id
                and a.start_date <= d
                and (a.end_date is None or a.end_date >= d)
                and a.employee_id in snapshot.employees
                and is_employed(snapshot.employees[a.employee_id], d)
            ]
            assigned_ids = {a.employee_id for a in active_asgns}

            if len(assigned_ids) == 0:
                unstaffed += 1
                issues.append(
                    _make_issue(
                        code="PROCESS_UNSTAFFED",
                        severity="BLOCKER",
                        level="COVERAGE",
                        fingerprint=f"PROCESS_UNSTAFFED:p:{proc.id}:d:{d.isoformat()}",
                        date=d,
                        brand_id=proc.brand_id,
                        process_id=proc.id,
                        message=(
                            f"{brand_name} / {proc.name} has nobody assigned on {d.isoformat()} "
                            f"({req} needed)."
                        ),
                        details={"needed": req, "assigned": 0, "cause": "NO_ASSIGNED_STAFF"},
                    )
                )
                continue

            if len(assigned_ids) < req:
                understaffed += 1
                issues.append(
                    _make_issue(
                        code="PROCESS_UNDERSTAFFED",
                        severity="BLOCKER",
                        level="COVERAGE",
                        fingerprint=f"PROCESS_UNDERSTAFFED:p:{proc.id}:d:{d.isoformat()}",
                        date=d,
                        brand_id=proc.brand_id,
                        process_id=proc.id,
                        message=(
                            f"{brand_name} / {proc.name} needs {req} staff on {d.isoformat()}, "
                            f"but only {len(assigned_ids)} assigned."
                        ),
                        details={
                            "needed": req,
                            "assigned": len(assigned_ids),
                            "cause": "INSUFFICIENT_ASSIGNMENTS",
                        },
                    )
                )
                continue

            available_ids = {
                eid
                for eid in assigned_ids
                if employee_can_work(snapshot, snapshot.employees[eid], d)
            }
            if len(available_ids) < req:
                unavoidable += 1
                issues.append(
                    _make_issue(
                        code="UNAVOIDABLE_GAP",
                        severity="BLOCKER",
                        level="COVERAGE",
                        fingerprint=f"UNAVOIDABLE_GAP:p:{proc.id}:d:{d.isoformat()}",
                        date=d,
                        brand_id=proc.brand_id,
                        process_id=proc.id,
                        message=(
                            f"{brand_name} / {proc.name} has only {len(available_ids)} available of "
                            f"{req} needed on {d.isoformat()}."
                        ),
                        details={
                            "needed": req,
                            "max_supply": len(available_ids),
                            "cause": "LEAVE_BLOCKS",
                        },
                    )
                )

    return PreflightReport(
        issues=tuple(issues),
        unavoidable_gap_count=unavoidable,
        unstaffed_count=unstaffed,
        understaffed_count=understaffed,
        spof_count=spof,
    )
