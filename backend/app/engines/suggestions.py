"""Pure SuggestionEngine generating, simulating, and ranking fixes for coverage issues (Section 9.3)."""

from dataclasses import dataclass
import datetime as dt
from typing import Any

from app.engines.calendar_engine import (
    active_assignments_on,
    blocking_leave_on,
    employee_can_work,
    is_employed,
    required,
    week_monday,
)
from app.engines.plain_text import format_plain_date
from app.engines.snapshot import CoverageCellData, EntryData, LeaveData, Snapshot
from app.engines.validator import (
    IssueResult,
    ValidationScope,
    compute_supply,
    validate,
)


@dataclass(frozen=True)
class Suggestion:
    id: str
    type: str  # USE_BACKUP, SWAP_WEEKLY_OFF, BORROW_FROM_POD, CALL_IN_WITH_COMP_OFF, MOVE_LEAVE, ACCEPT_RISK
    label: str
    description: str
    score: tuple[int, int, int, int, int]
    new_blockers: int
    new_warnings: int
    issues_closed: int
    warning_labels: tuple[str, ...]
    changes: dict[str, Any]


def _simulate_and_score(
    snapshot: Snapshot,
    base_entries: dict[tuple[int, dt.date], EntryData],
    base_coverage: list[CoverageCellData],
    sim_entries: dict[tuple[int, dt.date], EntryData],
    sim_coverage: list[CoverageCellData],
    target_date: dt.date,
    target_proc_id: int,
    touched_emp_ids: set[int],
    cells_changed: int,
    policy_penalty: int = 0,
    extra_snapshot: Snapshot | None = None,
) -> tuple[int, int, int, tuple[int, int, int, int, int]]:
    snap = extra_snapshot or snapshot
    wk_start = week_monday(target_date)
    scope_dates = {d for d in snap.dates if week_monday(d) == wk_start}
    scope_dates.add(target_date)
    scope_procs = {target_proc_id}
    for eid in touched_emp_ids:
        for a in active_assignments_on(snap, eid, target_date):
            scope_procs.add(a.process_id)

    scope = ValidationScope(
        dates=frozenset(scope_dates),
        employee_ids=frozenset(touched_emp_ids),
        process_ids=frozenset(scope_procs),
    )
    before = validate(snapshot, base_entries, base_coverage, scope=scope)
    after = validate(snap, sim_entries, sim_coverage, scope=scope)

    before_fps = {i.fingerprint for i in before}
    after_fps = {i.fingerprint for i in after}

    new_issues = [i for i in after if i.fingerprint not in before_fps]
    closed_count = sum(1 for fp in before_fps if fp not in after_fps)

    new_blockers = sum(1 for i in new_issues if i.severity == "BLOCKER")
    new_warnings = sum(1 for i in new_issues if i.severity == "WARNING")
    pref_violations = sum(1 for i in new_issues if i.code == "PREFERENCE_NOT_MET")

    score = (
        new_blockers,
        new_warnings,
        policy_penalty,
        pref_violations,
        cells_changed,
    )
    return new_blockers, new_warnings, closed_count, score


def generate_suggestions(
    issue: dict[str, Any],
    snapshot: Snapshot,
    entries: dict[tuple[int, dt.date], EntryData],
    coverage: list[CoverageCellData],
) -> list[Suggestion]:
    """Generate and rank resolution suggestions for a gap issue."""
    proc_id = issue.get("process_id")
    date_val = issue.get("date")
    if isinstance(date_val, str):
        target_date = dt.date.fromisoformat(date_val)
    else:
        target_date = date_val

    if proc_id is None or target_date is None or proc_id not in snapshot.processes:
        return [
            Suggestion(
                id="accept_risk",
                type="ACCEPT_RISK",
                label="Accept risk with written reason",
                description="Acknowledge this blocker with a documented business reason.",
                score=(999, 0, 0, 0, 0),
                new_blockers=0,
                new_warnings=0,
                issues_closed=0,
                warning_labels=(),
                changes={"action": "ACCEPT_RISK"},
            )
        ]

    proc = snapshot.processes[proc_id]
    suggestions: list[Suggestion] = []
    callin_days = int(snapshot.settings.get("callin_comp_off_days", 14))

    # 1. USE_BACKUP: Assigned BACKUP or SHARED employee with matching skill & spare concurrency
    assigned_for_proc = [
        a
        for a in snapshot.assignments
        if a.process_id == proc_id
        and a.start_date <= target_date
        and (a.end_date is None or a.end_date >= target_date)
    ]
    for asgn in assigned_for_proc:
        if asgn.type not in ("BACKUP", "SHARED"):
            continue
        emp = snapshot.employees.get(asgn.employee_id)
        if emp is None or not emp.active or not employee_can_work(snapshot, emp, target_date):
            continue
        if emp.skills and proc.process_type_code not in emp.skills:
            continue
        cur_covs = [c for c in coverage if c.employee_id == emp.id and c.date == target_date]
        if len(cur_covs) >= emp.max_backup_concurrency:
            continue
        if any(c.process_id == proc_id for c in cur_covs):
            continue

        cur_entry = entries.get((emp.id, target_date))
        sim_entries = dict(entries)
        sim_cov = list(coverage)
        edits = []
        cells_changed = 1
        if cur_entry is None or cur_entry.status != "WORK":
            if cur_entry and cur_entry.locked:
                continue
            sim_entries[(emp.id, target_date)] = EntryData(emp.id, target_date, "WORK", locked=True, source="MANUAL")
            edits.append({"employee_id": emp.id, "date": target_date.isoformat(), "status": "WORK"})
            cells_changed += 1
        sim_cov.append(CoverageCellData(date=target_date, employee_id=emp.id, process_id=proc_id))

        nb, nw, closed, score = _simulate_and_score(
            snapshot, entries, coverage, sim_entries, sim_cov, target_date, proc_id, {emp.id}, cells_changed
        )
        suggestions.append(
            Suggestion(
                id=f"use_backup_{emp.id}",
                type="USE_BACKUP",
                label=f"Ask {emp.name} (backup) to cover",
                description=f"Assign {emp.name} to cover {proc.name} on {format_plain_date(target_date)}.",
                score=score,
                new_blockers=nb,
                new_warnings=nw,
                issues_closed=closed,
                warning_labels=("Creates new gap elsewhere",) if nb > 0 else (),
                changes={
                    "edits": edits,
                    "add_coverage": [{"employee_id": emp.id, "process_id": proc_id, "date": target_date.isoformat()}],
                },
            )
        )

    # 2. SWAP_WEEKLY_OFF: Same-process employee with WEEKLY_OFF on target_date -> swap with another day in week
    wk_start = week_monday(target_date)
    week_dates = [d for d in snapshot.dates if week_monday(d) == wk_start and d != target_date]
    for asgn in assigned_for_proc:
        emp = snapshot.employees.get(asgn.employee_id)
        if emp is None or not emp.active:
            continue
        cur_entry = entries.get((emp.id, target_date))
        if cur_entry is None or cur_entry.status != "WEEKLY_OFF" or cur_entry.locked:
            continue
        for alt_d in week_dates:
            alt_entry = entries.get((emp.id, alt_d))
            if alt_entry is None or alt_entry.status != "WORK" or alt_entry.locked:
                continue
            sim_entries = dict(entries)
            sim_entries[(emp.id, target_date)] = EntryData(emp.id, target_date, "WORK", locked=True, source="MANUAL")
            sim_entries[(emp.id, alt_d)] = EntryData(emp.id, alt_d, "WEEKLY_OFF", locked=True, source="MANUAL")
            sim_cov = list(coverage)
            add_cov = []
            if asgn.type in ("SHARED", "BACKUP"):
                sim_cov.append(CoverageCellData(date=target_date, employee_id=emp.id, process_id=proc_id))
                add_cov.append({"employee_id": emp.id, "process_id": proc_id, "date": target_date.isoformat()})
            nb, nw, closed, score = _simulate_and_score(
                snapshot, entries, coverage, sim_entries, sim_cov, target_date, proc_id, {emp.id}, 2
            )
            suggestions.append(
                Suggestion(
                    id=f"swap_off_{emp.id}_{alt_d.isoformat()}",
                    type="SWAP_WEEKLY_OFF",
                    label=f"Move {emp.name}'s weekly off to {format_plain_date(alt_d)}",
                    description=f"Have {emp.name} work on {format_plain_date(target_date)} and take their off on {format_plain_date(alt_d)} instead.",
                    score=score,
                    new_blockers=nb,
                    new_warnings=nw,
                    issues_closed=closed,
                    warning_labels=("Creates new gap on swapped day",) if nb > 0 else (),
                    changes={
                        "edits": [
                            {"employee_id": emp.id, "date": target_date.isoformat(), "status": "WORK"},
                            {"employee_id": emp.id, "date": alt_d.isoformat(), "status": "WEEKLY_OFF"},
                        ],
                        "add_coverage": add_cov,
                    },
                )
            )
            if nb == 0:
                break  # Keep best clean swap per employee

    # 3. BORROW_FROM_POD: Skilled pod peer or floater not yet assigned to proc
    assigned_ids = {a.employee_id for a in assigned_for_proc}
    brand = snapshot.brands.get(proc.brand_id)
    target_pod = brand.pod_id if brand else None
    for emp in snapshot.employees.values():
        if not emp.active or emp.id in assigned_ids:
            continue
        if target_pod is not None and emp.pod_id != target_pod and emp.role != "FLOATER":
            continue
        if emp.skills and proc.process_type_code not in emp.skills:
            continue
        if not is_employed(emp, target_date) or blocking_leave_on(snapshot, emp.id, target_date) is not None:
            continue
        cur_covs = [c for c in coverage if c.employee_id == emp.id and c.date == target_date]
        if len(cur_covs) >= emp.max_backup_concurrency:
            continue
        cur_entry = entries.get((emp.id, target_date))
        if cur_entry is None or cur_entry.status != "WORK":
            continue

        # Simulate with a temporary BACKUP assignment in snapshot
        new_asgn = AssignmentData_like(emp.id, proc_id, target_date)
        sim_snap = _snapshot_with_assignment(snapshot, new_asgn)
        sim_cov = list(coverage) + [CoverageCellData(date=target_date, employee_id=emp.id, process_id=proc_id)]
        nb, nw, closed, score = _simulate_and_score(
            snapshot, entries, coverage, entries, sim_cov, target_date, proc_id, {emp.id}, 1,
            policy_penalty=1, extra_snapshot=sim_snap
        )
        suggestions.append(
            Suggestion(
                id=f"borrow_pod_{emp.id}",
                type="BORROW_FROM_POD",
                label=f"Ask {emp.name} from the team to help cover",
                description=f"Have {emp.name} cover {proc.name} on {format_plain_date(target_date)}.",
                score=score,
                new_blockers=nb,
                new_warnings=nw,
                issues_closed=closed,
                warning_labels=("Creates new gap elsewhere",) if nb > 0 else (),
                changes={
                    "create_backup_assignment": {"employee_id": emp.id, "process_id": proc_id, "date": target_date.isoformat()},
                    "add_coverage": [{"employee_id": emp.id, "process_id": proc_id, "date": target_date.isoformat()}],
                },
            )
        )
        if len([s for s in suggestions if s.type == "BORROW_FROM_POD"]) >= 3:
            break

    # 4. CALL_IN_WITH_COMP_OFF: Employee on WEEKLY_OFF works with call_in=True
    for asgn in assigned_for_proc:
        emp = snapshot.employees.get(asgn.employee_id)
        if emp is None or not emp.active:
            continue
        if emp.skills and proc.process_type_code not in emp.skills:
            continue
        cur_entry = entries.get((emp.id, target_date))
        if cur_entry is None or cur_entry.status != "WEEKLY_OFF" or cur_entry.locked:
            continue
        if blocking_leave_on(snapshot, emp.id, target_date) is not None:
            continue

        sim_entries = dict(entries)
        sim_entries[(emp.id, target_date)] = EntryData(
            emp.id, target_date, "WORK", locked=True, call_in=True, source="MANUAL"
        )
        sim_cov = list(coverage)
        add_cov = []
        if asgn.type in ("SHARED", "BACKUP"):
            sim_cov.append(CoverageCellData(date=target_date, employee_id=emp.id, process_id=proc_id))
            add_cov.append({"employee_id": emp.id, "process_id": proc_id, "date": target_date.isoformat()})
        nb, nw, closed, score = _simulate_and_score(
            snapshot, entries, coverage, sim_entries, sim_cov, target_date, proc_id, {emp.id}, 1,
            policy_penalty=1
        )
        suggestions.append(
            Suggestion(
                id=f"call_in_{emp.id}",
                type="CALL_IN_WITH_COMP_OFF",
                label=f"Call in {emp.name} (owes 1 comp-off day)",
                description=f"Ask {emp.name} to work on their weekly off ({format_plain_date(target_date)}); they earn 1 comp-off day within {callin_days} days.",
                score=score,
                new_blockers=nb,
                new_warnings=nw,
                issues_closed=closed,
                warning_labels=("1 comp-off owed",),
                changes={
                    "edits": [
                        {
                            "employee_id": emp.id,
                            "date": target_date.isoformat(),
                            "status": "WORK",
                            "call_in": True,
                            "note": "Called in to cover gap",
                        }
                    ],
                    "add_coverage": add_cov,
                },
            )
        )

    # 5. MOVE_LEAVE: If an approved/pending leave blocks assigned employee, suggest nearest uncovered-free shift
    for asgn in assigned_for_proc:
        lv = blocking_leave_on(snapshot, asgn.employee_id, target_date)
        if lv is None:
            continue
        emp = snapshot.employees[asgn.employee_id]
        span = (lv.end_date - lv.start_date).days
        # Check shifting leave by +1..+7 days within the month
        for shift in range(1, 8):
            ns = lv.start_date + dt.timedelta(days=shift)
            ne = ns + dt.timedelta(days=span)
            if ne > snapshot.dates[-1]:
                break
            # Check if a backup exists or if original date closes gap
            sim_leaves = tuple(
                LeaveData(lv.id, lv.employee_id, ns, ne, lv.type, lv.status, lv.reason)
                if item.id == lv.id
                else item
                for item in snapshot.leaves
            )
            sim_snap = Snapshot(
                month=snapshot.month,
                dates=snapshot.dates,
                pods=snapshot.pods,
                employees=snapshot.employees,
                brands=snapshot.brands,
                processes=snapshot.processes,
                calendar_profiles=snapshot.calendar_profiles,
                overrides=snapshot.overrides,
                coverage_rules=snapshot.coverage_rules,
                public_holidays=snapshot.public_holidays,
                assignments=snapshot.assignments,
                leaves=sim_leaves,
                comp_off_balances=snapshot.comp_off_balances,
                carry_in_work_dates=snapshot.carry_in_work_dates,
                has_prev_published_plan=snapshot.has_prev_published_plan,
                locked_entries=snapshot.locked_entries,
                settings=snapshot.settings,
                input_hash=snapshot.input_hash,
                plan_input_hash=snapshot.plan_input_hash,
                plan_id=snapshot.plan_id,
            )
            sim_entries = dict(entries)
            # Free old leave dates as WORK and mark new leave dates as LEAVE
            d_cur = lv.start_date
            while d_cur <= lv.end_date:
                if snapshot.dates[0] <= d_cur <= snapshot.dates[-1]:
                    sim_entries[(emp.id, d_cur)] = EntryData(emp.id, d_cur, "WORK", locked=True, source="MANUAL")
                d_cur += dt.timedelta(days=1)
            d_cur = ns
            while d_cur <= ne:
                sim_entries[(emp.id, d_cur)] = EntryData(emp.id, d_cur, "LEAVE")
                d_cur += dt.timedelta(days=1)

            nb, nw, closed, score = _simulate_and_score(
                snapshot, entries, coverage, sim_entries, coverage, target_date, proc_id, {emp.id}, span + 1,
                policy_penalty=2, extra_snapshot=sim_snap
            )
            suggestions.append(
                Suggestion(
                    id=f"move_leave_{lv.id}_{ns.isoformat()}",
                    type="MOVE_LEAVE",
                    label=(
                        f"Move {emp.name}'s leave to {format_plain_date(ns)}"
                        if ns == ne
                        else f"Move {emp.name}'s leave to {format_plain_date(ns)} – {format_plain_date(ne)}"
                    ),
                    description=f"Covers {format_plain_date(target_date)} if {emp.name} agrees to move their leave.",
                    score=score,
                    new_blockers=nb,
                    new_warnings=nw,
                    issues_closed=closed,
                    warning_labels=("Needs employee approval",) + (("Creates gap on new dates",) if nb > 0 else ()),
                    changes={"move_leave": {"leave_id": lv.id, "start_date": ns.isoformat(), "end_date": ne.isoformat()}},
                )
            )
            break

    # 6. ACCEPT_RISK: Always available, ranked last
    suggestions.append(
        Suggestion(
            id="accept_risk",
            type="ACCEPT_RISK",
            label="Leave as is (give a reason)",
            description="Keep this gap and write down why it is OK before publishing.",
            score=(999, 0, 0, 0, 0),
            new_blockers=0,
            new_warnings=0,
            issues_closed=0,
            warning_labels=("Shown as an accepted risk on the published schedule",),
            changes={"action": "ACCEPT_RISK"},
        )
    )

    suggestions.sort(key=lambda s: s.score)
    return suggestions


def auto_cover_gaps(
    snapshot: Snapshot,
    entries: dict[tuple[int, dt.date], EntryData],
    coverage: list[CoverageCellData],
) -> tuple[dict[tuple[int, dt.date], EntryData], list[CoverageCellData]]:
    """Auto-assign eligible working BACKUP/SHARED staff to cover remaining gaps without breaking rules."""
    sim_entries = dict(entries)
    sim_cov = list(coverage)

    initial_issues = validate(snapshot, sim_entries, sim_cov)
    gap_issues = [
        i
        for i in initial_issues
        if i.code in ("COVERAGE_GAP", "UNAVOIDABLE_GAP")
        and i.process_id is not None
        and i.date is not None
    ]
    gap_issues.sort(
        key=lambda i: (
            0 if snapshot.processes[i.process_id].priority == "HIGH" else 1,
            i.process_id,
            i.date,
        )
    )

    for iss in gap_issues:
        proc = snapshot.processes.get(iss.process_id)
        if proc is None or iss.date is None:
            continue
        brand = snapshot.brands.get(proc.brand_id)
        brand_name = brand.name if brand else ""
        cover_label = f"Covering {brand_name} {proc.process_type_code}".strip()

        req = required(snapshot, proc, iss.date)
        while compute_supply(snapshot, proc.id, iss.date, sim_entries, sim_cov) < req:
            issue_dict = {
                "code": iss.code,
                "process_id": proc.id,
                "employee_id": iss.employee_id,
                "date": iss.date.isoformat(),
            }
            sugs = generate_suggestions(issue_dict, snapshot, sim_entries, sim_cov)
            pick = next(
                (
                    s
                    for s in sugs
                    if s.type == "USE_BACKUP"
                    and len(s.changes.get("edits") or []) == 0
                    and s.new_blockers == 0
                    and s.new_warnings == 0
                ),
                None,
            )
            if pick is None:
                break
            added = False
            for cov_item in pick.changes.get("add_coverage", []):
                emp_id = int(cov_item["employee_id"])
                pid = int(cov_item["process_id"])
                d_cov = dt.date.fromisoformat(cov_item["date"])
                sim_cov.append(CoverageCellData(date=d_cov, employee_id=emp_id, process_id=pid))
                cur_ent = sim_entries.get((emp_id, d_cov))
                if cur_ent is not None:
                    new_note = (
                        f"{cur_ent.note}; {cover_label}"
                        if cur_ent.note and cover_label not in cur_ent.note
                        else (cur_ent.note or cover_label)
                    )
                    sim_entries[(emp_id, d_cov)] = EntryData(
                        employee_id=cur_ent.employee_id,
                        date=cur_ent.date,
                        status=cur_ent.status,
                        locked=cur_ent.locked,
                        call_in=cur_ent.call_in,
                        source=cur_ent.source,
                        note=new_note,
                    )
                added = True
            if not added:
                break

    return sim_entries, sim_cov


def AssignmentData_like(emp_id: int, proc_id: int, start_date: dt.date):
    from app.engines.snapshot import AssignmentData

    return AssignmentData(
        id=-1,
        employee_id=emp_id,
        process_id=proc_id,
        type="BACKUP",
        allocation_pct=100,
        shift_start=None,
        shift_end=None,
        start_date=start_date,
        end_date=None,
    )


def _snapshot_with_assignment(snapshot: Snapshot, new_asgn) -> Snapshot:
    return Snapshot(
        month=snapshot.month,
        dates=snapshot.dates,
        pods=snapshot.pods,
        employees=snapshot.employees,
        brands=snapshot.brands,
        processes=snapshot.processes,
        calendar_profiles=snapshot.calendar_profiles,
        overrides=snapshot.overrides,
        coverage_rules=snapshot.coverage_rules,
        public_holidays=snapshot.public_holidays,
        assignments=snapshot.assignments + (new_asgn,),
        leaves=snapshot.leaves,
        comp_off_balances=snapshot.comp_off_balances,
        carry_in_work_dates=snapshot.carry_in_work_dates,
        has_prev_published_plan=snapshot.has_prev_published_plan,
        locked_entries=snapshot.locked_entries,
        settings=snapshot.settings,
        input_hash=snapshot.input_hash,
        plan_input_hash=snapshot.plan_input_hash,
        plan_id=snapshot.plan_id,
    )
