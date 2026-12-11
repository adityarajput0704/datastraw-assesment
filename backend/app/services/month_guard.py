"""Month boundary helpers: past months are read-only archives; current & future months are editable."""

import datetime as dt

from app.errors import AppError


def current_month() -> str:
    """Return current YYYY-MM calendar month."""
    return dt.date.today().strftime("%Y-%m")


def is_past_month(month: str) -> bool:
    """Return True if month (YYYY-MM) is strictly before the current month."""
    return month < current_month()


def ensure_editable_month(month: str) -> None:
    """Raise PAST_MONTH_READ_ONLY if attempting to generate or mutate a past month."""
    cur = current_month()
    if month < cur:
        raise AppError(
            code="PAST_MONTH_READ_ONLY",
            message=(
                f"{month} is in the past and locked as a historical archive. "
                f"Schedules can only be created or customized from {cur} onward."
            ),
            status_code=400,
            details={"month": month, "current_month": cur},
        )
