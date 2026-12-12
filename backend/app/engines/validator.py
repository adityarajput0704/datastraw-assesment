"""Pure ValidationEngine checking roster entries and coverage against all rules (Section 8)."""

from dataclasses import dataclass, field
import datetime as dt
import hashlib
import json
from typing import Any

from app.engines.calendar_engine import (
    active_assignments_on,
    blocking_leave_on,
    classify_all,
    compute_week_requirements,
    employee_can_work,
    is_employed,
    is_operating,
    regular_or_backup_processes,
    required,
    week_monday,
)
from app.engines.plain_text import format_plain_date
from app.engines.snapshot import CoverageCellData, EntryData, Snapshot


@dataclass(frozen=True)
class ValidationScope:
    """Limits delta validation checks to specific dates, employees, or processes."""

    dates: frozenset[dt.date] | None = None
    employee_ids: frozenset[int] | None = None
    process_ids: frozenset[int] | None = None


@dataclass(frozen=True)
class IssueResult:
    """Pure output issue produced by ValidationEngine or PreflightEngine."""

    code: str
    severity: str  # BLOCKER, WARNING, INFO
    level: str  # FIXED, REST, COVERAGE, SOFT, PLAN
    date: dt.date | None
    employee_id: int | None
    brand_id: int | None
    process_id: int | None
    message: str
    details: dict[str, Any]
    fingerprint: str
    details_hash: str


def _hash_details(details: dict[str, Any]) -> str:
    raw = json.dumps(details, sort_keys=True, default=str, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def _make_issue(
    *,
    code: str,
    severity: str,
    level: str,
    fingerprint: str,
    message: str,
    details: dict[str, Any],
    date: dt.date | None = None,
    employee_id: int | None = None,
    brand_id: int | None = None,
    process_id: int | None = None,
) -> IssueResult:
    return IssueResult(
        code=code,
        severity=severity,
        level=level,
        date=date,
        employee_id=employee_id,
        brand_id=brand_id,
        process_id=process_id,
        message=message,
        details=details,
        fingerprint=fingerprint,
        details_hash=_hash_details(details),
    )


def _shifts_overlap(s1: dt.time, e1: dt.time, s2: dt.time, e2: dt.time) -> bool:
    """Return True if two daytime [start, end) shift windows overlap."""
    return s1 < e2 and s2 < e1


def _active_assignments_for_process(
    snapshot: Snapshot, process_id: int, target_date: dt.date
) -> list:
    res = []
    for asgn in snapshot.assignments:
        if asgn.process_id != process_id:
            continue
        if target_date < asgn.start_date:
            continue
        if asgn.end_date is not None and target_date > asgn.end_date:
            continue
        emp = snapshot.employees.get(asgn.employee_id)
        if emp is None or not is_employed(emp, target_date):
            continue
        res.append(asgn)
    return res


def _employee_affected_brands(snapshot: Snapshot, employee_id: int, target_date: dt.date) -> list[str]:
    names: list[str] = []
    seen: set[int] = set()
    for asgn in active_assignments_on(snapshot, employee_id, target_date):
        proc = snapshot.processes.get(asgn.process_id)
        if proc and proc.brand_id not in seen:
            seen.add(proc.brand_id)
            brand = snapshot.brands.get(proc.brand_id)
            if brand:
                names.append(brand.name)
    return names


def _build_gap_cause_and_options(
    snapshot: Snapshot,
    proc,
    target_date: dt.date,
    assigned_asgns: list,
    entries: dict[tuple[int, dt.date], EntryData],
) -> tuple[str, str, list[str], list[dict[str, Any]]]:
    """Explain why a process lacks coverage and what options exist."""
    missing_reasons: list[str] = []
    off_employees: list[int] = []
    cause_code = "STAFF_UNAVAILABLE"
    affected_brands: set[str] = set()

    for asgn in assigned_asgns:
        emp = snapshot.employees[asgn.employee_id]
        entry = entries.get((emp.id, target_date))
        status = entry.status if entry else "NO_ENTRY"
        if status != "WORK":
            off_employees.append(emp.id)
            for bname in _employee_affected_brands(snapshot, emp.id, target_date):
                affected_brands.add(bname)
            if status in ("LEAVE", "COMP_OFF"):
                lv = blocking_leave_on(snapshot, emp.id, target_date)
                lv_range = (
                    f" ({format_plain_date(lv.start_date)} to {format_plain_date(lv.end_date)})"
                    if lv
                    else ""
                )
                label = "comp-off" if status == "COMP_OFF" else "approved leave"
                missing_reasons.append(f"{emp.name} is on {label}{lv_range}")
                cause_code = "LEAVE_BLOCKS"
            elif status == "WEEKLY_OFF":
                missing_reasons.append(f"{emp.name} is on weekly off")
                if cause_code != "LEAVE_BLOCKS":
                    cause_code = "WEEKLY_OFF"
            else:
                missing_reasons.append(f"{emp.name} is {status.lower().replace('_', ' ')}")

    why_text = "; ".join(missing_reasons) if missing_reasons else "Assigned staff not working"
    other_brands = sorted(b for b in affected_brands if b != snapshot.brands[proc.brand_id].name)
    if other_brands:
        impact_text = f"Affects {snapshot.brands[proc.brand_id].name} and also {', '.join(other_brands)}."
    else:
        impact_text = f"Only {snapshot.brands[proc.brand_id].name} is affected."

    options: list[dict[str, Any]] = []
    for asgn in assigned_asgns:
        if asgn.type in ("BACKUP", "SHARED"):
            emp = snapshot.employees[asgn.employee_id]
            if employee_can_work(snapshot, emp, target_date):
                options.append({"type": "USE_BACKUP", "employee_id": emp.id, "label": f"Use backup {emp.name}"})
    options.append({"type": "ACCEPT_RISK", "label": "Leave as is (give a reason)"})
    return cause_code, f"{why_text}. {impact_text}", other_brands, options


def compute_supply(
    snapshot: Snapshot,
    process_id: int,
    target_date: dt.date,
    entries: dict[tuple[int, dt.date], EntryData],
    coverage: list[CoverageCellData],
) -> int:
    """Compute actual working supply for (process_id, target_date) per Section 8.3."""
    covered_by_backup = {
        c.employee_id
        for c in coverage
        if c.process_id == process_id and c.date == target_date
    }
    working_employees: set[int] = set()
    for asgn in _active_assignments_for_process(snapshot, process_id, target_date):
        entry = entries.get((asgn.employee_id, target_date))
        if entry is None or entry.status != "WORK":
            continue
        if asgn.type == "PRIMARY":
            working_employees.add(asgn.employee_id)
        elif asgn.type in ("SHARED", "BACKUP") and asgn.employee_id in covered_by_backup:
            working_employees.add(asgn.employee_id)
    return len(working_employees)


def validate(
    snapshot: Snapshot,
    entries: dict[tuple[int, dt.date], EntryData],
    coverage: list[CoverageCellData],
    scope: ValidationScope | None = None,
) -> list[IssueResult]:
    """Validate roster entries and coverage against all rules, returning structured Issues."""
    issues: list[IssueResult] = []
    classifications = classify_all(snapshot)
    week_reqs = compute_week_requirements(snapshot, classifications)

    max_consec_global = int(snapshot.settings.get("max_consecutive_days", 6))
    callin_days = int(snapshot.settings.get("callin_comp_off_days", 14))
    max_backup_global = int(snapshot.settings.get("max_backup_concurrency", 1))
    enforce_pending = bool(snapshot.settings.get("enforce_pending_leaves", False))

    date_filter = scope.dates if scope and scope.dates is not None else None
    emp_filter = scope.employee_ids if scope and scope.employee_ids is not None else None
    proc_filter = scope.process_ids if scope and scope.process_ids is not None else None

    # Index coverage by (employee_id, date)
    cov_by_emp_date: dict[tuple[int, dt.date], set[int]] = {}
    for c in coverage:
        cov_by_emp_date.setdefault((c.employee_id, c.date), set()).add(c.process_id)

    # 1. Process coverage & staffing checks
    for proc in snapshot.processes.values():
        if not proc.active:
            continue
        if proc_filter is not None and proc.id not in proc_filter:
            continue
        brand = snapshot.brands.get(proc.brand_id)
        brand_name = brand.name if brand else str(proc.brand_id)

        # SPOF_RISK (process-level INFO)
        if scope is None:
            all_weekdays_open = all(
                is_operating(snapshot, proc, d) for d in snapshot.dates[:7]
            ) if len(snapshot.dates) >= 7 else False
            if all_weekdays_open:
                distinct_assigned = {
                    a.employee_id
                    for a in snapshot.assignments
                    if a.process_id == proc.id
                    and a.start_date <= snapshot.dates[-1]
                    and (a.end_date is None or a.end_date >= snapshot.dates[0])
                }
                req_max = max((required(snapshot, proc, d) for d in snapshot.dates), default=0)
                if req_max > 0 and len(distinct_assigned) == req_max:
                    emp_names = [snapshot.employees[eid].name for eid in sorted(distinct_assigned) if eid in snapshot.employees]
                    issues.append(
                        _make_issue(
                            code="SPOF_RISK",
                            severity="INFO",
                            level="COVERAGE",
                            fingerprint=f"SPOF_RISK:p:{proc.id}",
                            brand_id=proc.brand_id,
                            process_id=proc.id,
                            message=(
                                f"{brand_name} / {proc.name} relies on {len(distinct_assigned)} "
                                f"person(s) ({', '.join(emp_names)}) for 7-day coverage; any weekly off creates a gap."
                            ),
                            details={
                                "brand": brand_name,
                                "process": proc.name,
                                "assigned_employees": sorted(distinct_assigned),
                                "required": req_max,
                                "cause": "SINGLE_POINT_OF_FAILURE",
                            },
                        )
                    )

        for d in snapshot.dates:
            if date_filter is not None and d not in date_filter:
                continue
            req = required(snapshot, proc, d)
            if req <= 0:
                continue

            assigned = _active_assignments_for_process(snapshot, proc.id, d)
            assigned_emp_ids = {a.employee_id for a in assigned}
            supply = compute_supply(snapshot, proc.id, d, entries, coverage)

            # PROCESS_UNSTAFFED
            if len(assigned_emp_ids) == 0:
                all_proc_asgns = [a for a in snapshot.assignments if a.process_id == proc.id]
                leaver_emp = None
                joiner_emp = None
                joiner_start = None
                for a in all_proc_asgns:
                    emp_obj = snapshot.employees.get(a.employee_id)
                    if emp_obj is None or not emp_obj.active:
                        continue
                    if emp_obj.left_on is not None and emp_obj.left_on < d:
                        leaver_emp = emp_obj
                        break
                    eff_start = max(a.start_date, emp_obj.joined_on or a.start_date)
                    if eff_start > d:
                        joiner_emp = emp_obj
                        joiner_start = eff_start
                        break

                if leaver_emp is not None:
                    cause = "EMPLOYEE_LEFT"
                    iss_emp_id = leaver_emp.id
                    msg = (
                        f"{proc.name} has nobody working on {format_plain_date(d)} "
                        f"because {leaver_emp.name}'s last working day was {format_plain_date(leaver_emp.left_on)}."
                    )
                    det = {
                        "needed": req,
                        "working": supply,
                        "assigned": 0,
                        "cause": cause,
                        "employee_name": leaver_emp.name,
                        "left_on": leaver_emp.left_on.isoformat(),
                    }
                elif joiner_emp is not None and joiner_start is not None:
                    cause = "EMPLOYEE_NOT_STARTED"
                    iss_emp_id = joiner_emp.id
                    msg = (
                        f"{proc.name} has nobody working on {format_plain_date(d)} "
                        f"because {joiner_emp.name} starts on {format_plain_date(joiner_start)}."
                    )
                    det = {
                        "needed": req,
                        "working": supply,
                        "assigned": 0,
                        "cause": cause,
                        "employee_name": joiner_emp.name,
                        "starts_on": joiner_start.isoformat(),
                    }
                else:
                    cause = "NO_ASSIGNED_STAFF"
                    iss_emp_id = None
                    msg = (
                        f"{proc.name} has nobody assigned on {format_plain_date(d)} "
                        f"({req} needed)."
                    )
                    det = {
                        "needed": req,
                        "working": supply,
                        "assigned": 0,
                        "cause": cause,
                    }

                issues.append(
                    _make_issue(
                        code="PROCESS_UNSTAFFED",
                        severity="BLOCKER",
                        level="COVERAGE",
                        fingerprint=f"PROCESS_UNSTAFFED:p:{proc.id}:d:{d.isoformat()}",
                        date=d,
                        employee_id=iss_emp_id,
                        brand_id=proc.brand_id,
                        process_id=proc.id,
                        message=msg,
                        details=det,
                    )
                )
                continue

            # PROCESS_UNDERSTAFFED
            if len(assigned_emp_ids) < req:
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
                            f"{proc.name} needs {req} people on {format_plain_date(d)}, "
                            f"but only {len(assigned_emp_ids)} assigned."
                        ),
                        details={
                            "needed": req,
                            "working": supply,
                            "assigned": len(assigned_emp_ids),
                            "cause": "INSUFFICIENT_ASSIGNMENTS",
                        },
                    )
                )
                continue

            # Max possible supply from non-leave/non-closed assigned employees
            possible_emp_ids = {
                eid
                for eid in assigned_emp_ids
                if employee_can_work(snapshot, snapshot.employees[eid], d)
            }
            off_emp_id = next(
                (
                    a.employee_id
                    for a in assigned
                    if (entries.get((a.employee_id, d)) is None or entries[(a.employee_id, d)].status != "WORK")
                ),
                None,
            )
            off_emp_name = (
                snapshot.employees[off_emp_id].name
                if off_emp_id and off_emp_id in snapshot.employees
                else None
            )
            if len(possible_emp_ids) < req:
                cause_code, why_impact, other_brands, options = _build_gap_cause_and_options(
                    snapshot, proc, d, assigned, entries
                )
                issues.append(
                    _make_issue(
                        code="UNAVOIDABLE_GAP",
                        severity="BLOCKER",
                        level="COVERAGE",
                        fingerprint=f"UNAVOIDABLE_GAP:p:{proc.id}:d:{d.isoformat()}",
                        date=d,
                        employee_id=off_emp_id,
                        brand_id=proc.brand_id,
                        process_id=proc.id,
                        message=(
                            f"{proc.name} has {supply} of {req} needed on {format_plain_date(d)} "
                            f"({why_impact})"
                        ),
                        details={
                            "needed": req,
                            "working": supply,
                            "max_possible": len(possible_emp_ids),
                            "cause": cause_code,
                            "employee_name": off_emp_name,
                            "other_brands": other_brands,
                            "options": options,
                        },
                    )
                )
                continue

            # COVERAGE_GAP
            if supply < req:
                cause_code, why_impact, other_brands, options = _build_gap_cause_and_options(
                    snapshot, proc, d, assigned, entries
                )
                none_working = "nobody works; " if supply == 0 else ""
                issues.append(
                    _make_issue(
                        code="COVERAGE_GAP",
                        severity="BLOCKER",
                        level="COVERAGE",
                        fingerprint=f"COVERAGE_GAP:p:{proc.id}:d:{d.isoformat()}",
                        date=d,
                        employee_id=off_emp_id,
                        brand_id=proc.brand_id,
                        process_id=proc.id,
                        message=(
                            f"{proc.name} has {supply} of {req} needed on {format_plain_date(d)} "
                            f"({none_working}{why_impact})"
                        ),
                        details={
                            "needed": req,
                            "working": supply,
                            "cause": cause_code,
                            "employee_name": off_emp_name,
                            "other_brands": other_brands,
                            "options": options,
                        },
                    )
                )

    # 2. Employee-level daily, weekly, streak, shift, and comp-off checks
    affected_weeks: set[dt.date] | None = (
        {week_monday(d) for d in date_filter} if date_filter is not None else None
    )

    for emp in snapshot.employees.values():
        if not emp.active:
            continue
        if emp_filter is not None and emp.id not in emp_filter:
            continue

        emp_max_consec = (
            emp.max_consecutive_days if emp.max_consecutive_days is not None else max_consec_global
        )
        emp_backup_limit = (
            emp.max_backup_concurrency if emp.max_backup_concurrency is not None else max_backup_global
        )

        # Daily checks
        for d in snapshot.dates:
            if date_filter is not None and d not in date_filter:
                continue
            if not is_employed(emp, d):
                continue

            entry = entries.get((emp.id, d))
            cls = classifications[(emp.id, d)]

            # WORK_ON_LEAVE
            lv = blocking_leave_on(snapshot, emp.id, d)
            if entry is not None and entry.status == "WORK" and lv is not None:
                issues.append(
                    _make_issue(
                        code="WORK_ON_LEAVE",
                        severity="BLOCKER",
                        level="FIXED",
                        fingerprint=f"WORK_ON_LEAVE:e:{emp.id}:d:{d.isoformat()}",
                        date=d,
                        employee_id=emp.id,
                        message=f"{emp.name} is scheduled WORK on {d.isoformat()} during {lv.type} ({lv.status}).",
                        details={"leave_id": lv.id, "leave_type": lv.type, "cause": "WORK_ON_LEAVE"},
                    )
                )

            # WORK_ON_CLOSED_DAY
            procs_for_emp = regular_or_backup_processes(snapshot, emp.id, d)
            any_open = any(is_operating(snapshot, p, d) for p in procs_for_emp)
            if entry is not None and entry.status == "WORK" and not any_open:
                issues.append(
                    _make_issue(
                        code="WORK_ON_CLOSED_DAY",
                        severity="WARNING",
                        level="SOFT",
                        fingerprint=f"WORK_ON_CLOSED_DAY:e:{emp.id}:d:{d.isoformat()}",
                        date=d,
                        employee_id=emp.id,
                        message=f"{emp.name} is marked WORK on {d.isoformat()} when all their processes are closed.",
                        details={"cause": "CLOSED_DAY_OVERRIDE"},
                    )
                )

            # BACKUP_OVERALLOCATED
            covered_procs = cov_by_emp_date.get((emp.id, d), set())
            if len(covered_procs) > emp_backup_limit:
                issues.append(
                    _make_issue(
                        code="BACKUP_OVERALLOCATED",
                        severity="BLOCKER",
                        level="FIXED",
                        fingerprint=f"BACKUP_OVERALLOCATED:e:{emp.id}:d:{d.isoformat()}",
                        date=d,
                        employee_id=emp.id,
                        message=(
                            f"{emp.name} covers {len(covered_procs)} processes on {d.isoformat()}, "
                            f"exceeding daily limit of {emp_backup_limit}."
                        ),
                        details={
                            "covered_count": len(covered_procs),
                            "limit": emp_backup_limit,
                            "process_ids": sorted(covered_procs),
                            "cause": "BACKUP_LIMIT_EXCEEDED",
                        },
                    )
                )

            # OVERLAPPING_SHIFT
            day_asgns = active_assignments_on(snapshot, emp.id, d)
            timed = [a for a in day_asgns if a.shift_start is not None and a.shift_end is not None]
            overlap_found = False
            for i in range(len(timed)):
                for j in range(i + 1, len(timed)):
                    a1, a2 = timed[i], timed[j]
                    b1 = snapshot.processes[a1.process_id].brand_id
                    b2 = snapshot.processes[a2.process_id].brand_id
                    if b1 != b2 and _shifts_overlap(a1.shift_start, a1.shift_end, a2.shift_start, a2.shift_end):
                        overlap_found = True
                        issues.append(
                            _make_issue(
                                code="OVERLAPPING_SHIFT",
                                severity="BLOCKER",
                                level="FIXED",
                                fingerprint=f"OVERLAPPING_SHIFT:e:{emp.id}:d:{d.isoformat()}:p:{a1.process_id}:{a2.process_id}",
                                date=d,
                                employee_id=emp.id,
                                message=(
                                    f"{emp.name} has overlapping shift times across different brands on {d.isoformat()}."
                                ),
                                details={
                                    "process_ids": [a1.process_id, a2.process_id],
                                    "cause": "SHIFT_OVERLAP",
                                },
                            )
                        )
                        break
                if overlap_found:
                    break

            # COMP_OFF_OWED (Rule R10)
            if entry is not None and entry.status == "WORK" and entry.call_in:
                deadline = d + dt.timedelta(days=callin_days)
                has_comp_off = any(
                    lv.employee_id == emp.id
                    and lv.type == "COMP_OFF"
                    and lv.status == "APPROVED"
                    and lv.start_date <= deadline
                    and lv.end_date >= d
                    for lv in snapshot.leaves
                )
                if not has_comp_off:
                    issues.append(
                        _make_issue(
                            code="COMP_OFF_OWED",
                            severity="WARNING",
                            level="REST",
                            fingerprint=f"COMP_OFF_OWED:e:{emp.id}:d:{d.isoformat()}",
                            date=d,
                            employee_id=emp.id,
                            message=(
                                f"{emp.name} was called in on {d.isoformat()}; comp-off must be approved by {deadline.isoformat()}."
                            ),
                            details={"call_in_date": d.isoformat(), "deadline": deadline.isoformat(), "cause": "CALL_IN_COMP_OFF_OWED"},
                        )
                    )

            # PREFERENCE_NOT_MET
            if (
                entry is not None
                and entry.status == "WEEKLY_OFF"
                and emp.preferred_off_weekdays
                and d.weekday() not in emp.preferred_off_weekdays
            ):
                issues.append(
                    _make_issue(
                        code="PREFERENCE_NOT_MET",
                        severity="INFO",
                        level="SOFT",
                        fingerprint=f"PREFERENCE_NOT_MET:e:{emp.id}:d:{d.isoformat()}",
                        date=d,
                        employee_id=emp.id,
                        message=(
                            f"{emp.name}'s weekly off on {d.isoformat()} is not on a preferred weekday."
                        ),
                        details={
                            "assigned_weekday": d.weekday(),
                            "preferred_weekdays": list(emp.preferred_off_weekdays),
                            "cause": "PREFERENCE_OVERRIDDEN",
                        },
                    )
                )

            # PENDING_LEAVE_RISK (Rule R3)
            if not enforce_pending:
                pending_lv = next(
                    (
                        lv
                        for lv in snapshot.leaves
                        if lv.employee_id == emp.id
                        and lv.status == "PENDING"
                        and lv.start_date <= d <= lv.end_date
                    ),
                    None,
                )
                if pending_lv is not None and any_open:
                    for asgn in day_asgns:
                        proc = snapshot.processes[asgn.process_id]
                        req_p = required(snapshot, proc, d)
                        if req_p <= 0:
                            continue
                        assigned_for_p = _active_assignments_for_process(snapshot, proc.id, d)
                        max_without_emp = len(
                            {
                                a.employee_id
                                for a in assigned_for_p
                                if a.employee_id != emp.id
                                and employee_can_work(snapshot, snapshot.employees[a.employee_id], d)
                            }
                        )
                        if max_without_emp < req_p:
                            issues.append(
                                _make_issue(
                                    code="PENDING_LEAVE_RISK",
                                    severity="INFO",
                                    level="COVERAGE",
                                    fingerprint=f"PENDING_LEAVE_RISK:e:{emp.id}:p:{proc.id}:d:{d.isoformat()}",
                                    date=d,
                                    employee_id=emp.id,
                                    brand_id=proc.brand_id,
                                    process_id=proc.id,
                                    message=(
                                        f"Approving {emp.name}'s pending leave on {format_plain_date(d)} would leave "
                                        f"{proc.name} short ({max_without_emp} max available of {req_p} needed)."
                                    ),
                                    details={
                                        "leave_id": pending_lv.id,
                                        "needed": req_p,
                                        "max_available_if_approved": max_without_emp,
                                        "cause": "PENDING_LEAVE_RISK",
                                    },
                                )
                            )

        # Weekly off check (WEEKLY_OFF_MISSING)
        for (eid, wk_start), req_obj in week_reqs.items():
            if eid != emp.id:
                continue
            if affected_weeks is not None and wk_start not in affected_weeks:
                continue
            offs_taken = 0
            for d in req_obj.dates_in_month:
                entry = entries.get((emp.id, d))
                if entry is None:
                    continue
                if entry.status in ("WEEKLY_OFF", "NON_OPERATING_OFF"):
                    offs_taken += 1
                elif entry.status == "WORK" and entry.call_in:
                    offs_taken += 1
            if offs_taken < req_obj.weekly_offs_needed:
                issues.append(
                    _make_issue(
                        code="WEEKLY_OFF_MISSING",
                        severity="BLOCKER",
                        level="REST",
                        fingerprint=f"WEEKLY_OFF_MISSING:e:{emp.id}:w:{wk_start.isoformat()}",
                        date=wk_start,
                        employee_id=emp.id,
                        message=(
                            f"{emp.name} has {offs_taken} of {req_obj.weekly_offs_needed} required weekly off(s) "
                            f"in week starting {wk_start.isoformat()}."
                        ),
                        details={
                            "week_start": wk_start.isoformat(),
                            "offs_taken": offs_taken,
                            "offs_needed": req_obj.weekly_offs_needed,
                            "counted_days": req_obj.counted_days,
                            "cause": "INSUFFICIENT_WEEKLY_OFFS",
                        },
                    )
                )

        # Consecutive work streak check (MAX_CONSECUTIVE_EXCEEDED)
        carry_dates = set(snapshot.carry_in_work_dates.get(emp.id, ()))
        month_start = snapshot.dates[0]
        streak = 0
        # Walk backwards from month_start - 1 day to count trailing carry-in streak
        for offset in range(emp_max_consec + 1, 0, -1):
            prev_d = month_start - dt.timedelta(days=offset)
            if prev_d in carry_dates:
                streak += 1
            else:
                streak = 0

        for d in snapshot.dates:
            entry = entries.get((emp.id, d))
            if entry is not None and entry.status == "WORK":
                streak += 1
                if streak > emp_max_consec and (date_filter is None or d in date_filter):
                    issues.append(
                        _make_issue(
                            code="MAX_CONSECUTIVE_EXCEEDED",
                            severity="WARNING",
                            level="REST",
                            fingerprint=f"MAX_CONSECUTIVE_EXCEEDED:e:{emp.id}:d:{d.isoformat()}",
                            date=d,
                            employee_id=emp.id,
                            message=(
                                f"{emp.name} works {streak} consecutive days by {d.isoformat()} "
                                f"(max allowed {emp_max_consec})."
                            ),
                            details={
                                "streak": streak,
                                "max_consecutive_days": emp_max_consec,
                                "cause": "STREAK_EXCEEDED",
                            },
                        )
                    )
            else:
                streak = 0

        # COMP_OFF_BALANCE_NEGATIVE
        comp_off_used = sum(
            1
            for d in snapshot.dates
            if entries.get((emp.id, d)) is not None and entries[(emp.id, d)].status == "COMP_OFF"
        )
        initial_balance = snapshot.comp_off_balances.get(emp.id, 0)
        if comp_off_used > 0 and (initial_balance - comp_off_used) < 0:
            issues.append(
                _make_issue(
                    code="COMP_OFF_BALANCE_NEGATIVE",
                    severity="WARNING",
                    level="REST",
                    fingerprint=f"COMP_OFF_BALANCE_NEGATIVE:e:{emp.id}",
                    employee_id=emp.id,
                    message=(
                        f"{emp.name} uses {comp_off_used} comp-off day(s) with balance {initial_balance}."
                    ),
                    details={
                        "initial_balance": initial_balance,
                        "used": comp_off_used,
                        "net_balance": initial_balance - comp_off_used,
                        "cause": "NEGATIVE_COMP_OFF_BALANCE",
                    },
                )
            )

    # 3. Plan-wide / group checks (only on full validation or when scope is None)
    if scope is None:
        # EMPLOYEE_UNASSIGNED (active employee with no active process assignment in the month)
        month_start, month_end = snapshot.dates[0], snapshot.dates[-1]
        for emp in snapshot.employees.values():
            if not emp.active:
                continue
            has_asgn = any(
                a.employee_id == emp.id
                and a.start_date <= month_end
                and (a.end_date is None or a.end_date >= month_start)
                and a.process_id in snapshot.processes
                and snapshot.processes[a.process_id].active
                for a in snapshot.assignments
            )
            if not has_asgn:
                issues.append(
                    _make_issue(
                        code="EMPLOYEE_UNASSIGNED",
                        severity="WARNING",
                        level="COVERAGE",
                        fingerprint=f"EMPLOYEE_UNASSIGNED:e:{emp.id}",
                        employee_id=emp.id,
                        message=f"{emp.name} is not assigned to any client work yet.",
                        details={"cause": "EMPLOYEE_UNASSIGNED", "employee_name": emp.name},
                    )
                )

        # CARRY_IN_MISSING
        if not snapshot.has_prev_published_plan:
            issues.append(
                _make_issue(
                    code="CARRY_IN_MISSING",
                    severity="INFO",
                    level="REST",
                    fingerprint="CARRY_IN_MISSING",
                    message="No published roster for the previous month; consecutive work streaks start from zero.",
                    details={"cause": "NO_PREVIOUS_PUBLISHED_PLAN"},
                )
            )

        # STALE_PLAN
        if snapshot.plan_input_hash and snapshot.input_hash and snapshot.plan_input_hash != snapshot.input_hash:
            issues.append(
                _make_issue(
                    code="STALE_PLAN",
                    severity="BLOCKER",
                    level="PLAN",
                    fingerprint="STALE_PLAN",
                    message="Input data changed since this plan was generated or last re-checked.",
                    details={
                        "plan_input_hash": snapshot.plan_input_hash,
                        "current_input_hash": snapshot.input_hash,
                        "cause": "INPUT_HASH_MISMATCH",
                    },
                )
            )

        # FAIRNESS_IMBALANCE within (pod_id, role)
        groups: dict[tuple[int, str], list[int]] = {}
        for emp in snapshot.employees.values():
            if not emp.active or emp.role == "FLOATER":
                continue
            full_month = (
                (emp.joined_on is None or emp.joined_on <= snapshot.dates[0])
                and (emp.left_on is None or emp.left_on >= snapshot.dates[-1])
            )
            if full_month:
                groups.setdefault((emp.pod_id, emp.role), []).append(emp.id)

        for (pod_id, role), emp_ids in groups.items():
            if len(emp_ids) < 2:
                continue
            counts = {
                eid: sum(
                    1
                    for d in snapshot.dates
                    if d.weekday() in (5, 6)
                    and entries.get((eid, d)) is not None
                    and entries[(eid, d)].status == "WORK"
                )
                for eid in emp_ids
            }
            spread = max(counts.values()) - min(counts.values())
            if spread >= 2:
                pod_name = snapshot.pods[pod_id].name if pod_id in snapshot.pods else str(pod_id)
                issues.append(
                    _make_issue(
                        code="FAIRNESS_IMBALANCE",
                        severity="INFO",
                        level="SOFT",
                        fingerprint=f"FAIRNESS_IMBALANCE:pod:{pod_id}:role:{role}",
                        message=(
                            f"Weekend work inside Pod {pod_name} ({role}) varies from "
                            f"{min(counts.values())} to {max(counts.values())} days."
                        ),
                        details={
                            "pod_id": pod_id,
                            "role": role,
                            "min_weekend_days": min(counts.values()),
                            "max_weekend_days": max(counts.values()),
                            "spread": spread,
                            "cause": "WEEKEND_FAIRNESS_SPREAD",
                        },
                    )
                )

    return issues


def issue_in_scope(issue_obj: Any, scope: ValidationScope | None) -> bool:
    """Return True if an existing Issue row falls within the re-validated scope."""
    if scope is None:
        return True
    if scope.process_ids is not None and issue_obj.process_id in scope.process_ids:
        if scope.dates is None or issue_obj.date is None or issue_obj.date in scope.dates:
            return True
    if scope.employee_ids is not None and issue_obj.employee_id in scope.employee_ids:
        if scope.dates is None or issue_obj.date is None or issue_obj.date in scope.dates:
            return True
        if issue_obj.code == "WEEKLY_OFF_MISSING" and issue_obj.date is not None:
            affected_weeks = {week_monday(d) for d in scope.dates}
            if week_monday(issue_obj.date) in affected_weeks:
                return True
    return False


@dataclass(frozen=True)
class ExistingIssueState:
    fingerprint: str
    state: str  # OPEN, ACKNOWLEDGED, RESOLVED
    details_hash: str
    ack_reason: str | None = None
    ack_by: str | None = None
    date: dt.date | None = None
    employee_id: int | None = None
    process_id: int | None = None
    code: str = ""


@dataclass(frozen=True)
class ReconciliationDiff:
    opened: tuple[IssueResult, ...]
    closed_fingerprints: tuple[str, ...]
    unchanged_count: int
    reopened_fingerprints: tuple[str, ...]
    preserved_ack_fingerprints: tuple[str, ...]


def reconcile_issue_states(
    existing: list[ExistingIssueState],
    new_issues: list[IssueResult],
    scope: ValidationScope | None = None,
) -> ReconciliationDiff:
    """Match new validation issues against existing issues by fingerprint (Section 8.8)."""
    existing_by_fp = {item.fingerprint: item for item in existing}
    new_by_fp = {item.fingerprint: item for item in new_issues}

    opened: list[IssueResult] = []
    closed: list[str] = []
    reopened: list[str] = []
    preserved_ack: list[str] = []
    unchanged_count = 0

    for fp, new_issue in new_by_fp.items():
        prev = existing_by_fp.get(fp)
        if prev is None:
            opened.append(new_issue)
        elif prev.state == "RESOLVED":
            opened.append(new_issue)
            reopened.append(fp)
        elif prev.state == "ACKNOWLEDGED":
            if prev.details_hash == new_issue.details_hash:
                preserved_ack.append(fp)
                unchanged_count += 1
            else:
                # Situation changed/worsened: remove acceptance and reopen
                opened.append(new_issue)
                reopened.append(fp)
        else:
            unchanged_count += 1

    for fp, prev in existing_by_fp.items():
        if prev.state == "RESOLVED":
            continue
        if not issue_in_scope(prev, scope):
            continue
        if fp not in new_by_fp:
            closed.append(fp)

    return ReconciliationDiff(
        opened=tuple(opened),
        closed_fingerprints=tuple(closed),
        unchanged_count=unchanged_count,
        reopened_fingerprints=tuple(reopened),
        preserved_ack_fingerprints=tuple(preserved_ack),
    )
