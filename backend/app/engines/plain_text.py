"""Plain-language date formatting and issue humanization helpers (no DB/HTTP imports)."""

import datetime as dt

PLAIN_CODE_TITLES: dict[str, str] = {
    "COVERAGE_GAP": "Nobody working",
    "UNAVOIDABLE_GAP": "Nobody available (leave)",
    "PROCESS_UNSTAFFED": "No staff assigned",
    "PROCESS_UNDERSTAFFED": "Not enough staff assigned",
    "EMPLOYEE_UNASSIGNED": "Employee has no assigned work",
    "WORK_ON_LEAVE": "Scheduled on an approved leave day",
    "BACKUP_OVERALLOCATED": "Backup covering too many processes",
    "OVERLAPPING_SHIFT": "Overlapping shift times across clients",
    "WEEKLY_OFF_MISSING": "Missing weekly off day",
    "MAX_CONSECUTIVE_EXCEEDED": "Too many working days in a row",
    "COMP_OFF_OWED": "Comp-off owed for call-in",
    "COMP_OFF_BALANCE_NEGATIVE": "Comp-off taken without balance",
    "CARRY_IN_MISSING": "No previous month schedule history",
    "SPOF_RISK": "Depends on one person",
    "PENDING_LEAVE_RISK": "Pending leave would leave a gap",
    "WORK_ON_CLOSED_DAY": "Working on a closed day",
    "PREFERENCE_NOT_MET": "Weekly off moved from preferred day",
    "FAIRNESS_IMBALANCE": "Uneven weekend work in team",
    "STALE_PLAN": "Inputs changed since schedule was built",
}


def format_plain_date(d: dt.date) -> str:
    """Format a date as 'Tue 1 Dec' without leading zero."""
    return f"{d.strftime('%a')} {d.day} {d.strftime('%b')}"


def format_plain_date_list(dates: list[dt.date], max_items: int = 5) -> str:
    """Format a sorted list of dates cleanly, e.g. 'Tue 1, Mon 7 and Mon 14 Dec'."""
    if not dates:
        return ""
    ordered = sorted(set(dates))
    labels = [format_plain_date(d) for d in ordered[:max_items]]
    if len(ordered) > max_items:
        return ", ".join(labels) + f" (+{len(ordered) - max_items} more)"
    if len(labels) == 1:
        return labels[0]
    return ", ".join(labels[:-1]) + " and " + labels[-1]


def classify_issue_kind(code: str, details: dict | None = None) -> str:
    """Classify an issue as SETUP (fixed in Team & Rules) or SCHEDULE (fixed in schedule)."""
    cause = (details or {}).get("cause", "")
    if code in ("PROCESS_UNDERSTAFFED", "OVERLAPPING_SHIFT", "EMPLOYEE_UNASSIGNED"):
        return "SETUP"
    if code == "PROCESS_UNSTAFFED" and cause == "NO_ASSIGNED_STAFF":
        return "SETUP"
    return "SCHEDULE"
