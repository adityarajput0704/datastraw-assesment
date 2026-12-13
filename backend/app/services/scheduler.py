"""In-process APScheduler background scheduler with DB job store (Asia/Kolkata)."""

import datetime as dt
import logging
import os
from typing import Any
from zoneinfo import ZoneInfo

from apscheduler.jobstores.sqlalchemy import SQLAlchemyJobStore
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import SessionLocal, engine
from app.models.enums import LeaveStatus, PlanStatus
from app.models.roster import RosterPlan
from app.models.staffing import Leave
from app.services.audit import write_audit
from app.services.autopilot_service import get_auto_build_days, run_autopilot_on_plan
from app.services.input_hash import compute_input_hash
from app.services.month_guard import current_month, is_past_month

logger = logging.getLogger(__name__)
IST = ZoneInfo(get_settings().timezone)
_scheduler: BackgroundScheduler | None = None


def _next_month_str(today: dt.date) -> str:
    if today.month == 12:
        return f"{today.year + 1:04d}-01"
    return f"{today.year:04d}-{today.month + 1:02d}"


def daily_autopilot_tick(db: Session | None = None, today_override: dt.date | None = None) -> dict[str, Any]:
    """Run daily autopilot checks: auto-build next month, re-check stale plans, remind on pending leaves."""
    own_session = db is None
    session = db or SessionLocal()
    summary: dict[str, Any] = {"built_month": None, "rechecked_plans": [], "pending_leaves": 0}
    try:
        today = today_override or dt.datetime.now(IST).date()
        next_m = _next_month_str(today)
        ny, nm = map(int, next_m.split("-"))
        next_first = dt.date(ny, nm, 1)
        days_until = (next_first - today).days
        threshold = get_auto_build_days(session)

        # 1. Auto-build next month draft if within threshold and no active plan exists
        if days_until <= threshold:
            existing_next = session.execute(
                select(RosterPlan).where(
                    RosterPlan.month == next_m,
                    RosterPlan.status != PlanStatus.ARCHIVED,
                )
            ).scalars().first()
            if existing_next is None:
                from app.services.plan_service import execute_generation_job, enqueue_generation_job

                job = enqueue_generation_job(
                    session,
                    month=next_m,
                    name=None,
                    options={},
                    actor="SYSTEM",
                )
                execute_generation_job(job.id, session.get_bind())
                built_plan = session.execute(
                    select(RosterPlan)
                    .where(RosterPlan.month == next_m, RosterPlan.status == PlanStatus.DRAFT)
                    .order_by(RosterPlan.version.desc())
                    .limit(1)
                ).scalar_one_or_none()
                if built_plan is not None:
                    write_audit(
                        session,
                        "SYSTEM",
                        "scheduler.auto_build",
                        {"summary": f"Auto: Built {next_m} draft ({days_until} days before month start)."},
                        plan_id=built_plan.id,
                    )
                    summary["built_month"] = next_m

        # 2. Re-check stale DRAFT plans for current/future months
        draft_plans = session.execute(
            select(RosterPlan).where(RosterPlan.status == PlanStatus.DRAFT)
        ).scalars().all()
        for plan in draft_plans:
            if is_past_month(plan.month):
                continue
            cur_hash = compute_input_hash(session, plan.month)
            if cur_hash != plan.input_hash:
                from app.services.change_service import recheck_plan

                recheck_plan(session, plan, actor="SYSTEM")
                run_autopilot_on_plan(session, plan, trigger_reason="daily check", actor="SYSTEM")
                summary["rechecked_plans"].append(plan.id)

        # 3. Pending leave reminder
        pending_count = int(
            session.execute(
                select(func.count(Leave.id)).where(Leave.status == LeaveStatus.PENDING)
            ).scalar_one()
        )
        summary["pending_leaves"] = pending_count
        if pending_count > 0:
            from app.services.inbox_service import create_notification

            msg = f"Reminder: {pending_count} leave request(s) waiting for approval."
            write_audit(
                session,
                "SYSTEM",
                "scheduler.reminder",
                {"summary": msg},
            )
            create_notification(
                session,
                recipient_role="OPS_MANAGER",
                title="Leave requests waiting",
                message=msg,
                action_url="/leaves",
            )
        session.commit()
        return summary
    except Exception:
        session.rollback()
        logger.exception("daily_autopilot_tick failed")
        raise
    finally:
        if own_session:
            session.close()


def _scheduled_tick_wrapper() -> None:
    daily_autopilot_tick()


def start_scheduler() -> None:
    """Start the APScheduler BackgroundScheduler with SQLAlchemyJobStore in Asia/Kolkata."""
    global _scheduler
    if os.environ.get("PYTEST_CURRENT_TEST") or os.environ.get("DISABLE_SCHEDULER") == "1":
        return
    if _scheduler is not None and _scheduler.running:
        return
    try:
        jobstores = {"default": SQLAlchemyJobStore(engine=engine)}
        sched = BackgroundScheduler(jobstores=jobstores, timezone=IST)
        sched.add_job(
            _scheduled_tick_wrapper,
            trigger=CronTrigger(hour=7, minute=0, timezone=IST),
            id="daily_autopilot_tick",
            replace_existing=True,
        )
        sched.start()
        _scheduler = sched
        logger.info("APScheduler started with Asia/Kolkata timezone and DB job store.")
    except Exception:
        logger.exception("Failed to start APScheduler")


def shutdown_scheduler() -> None:
    global _scheduler
    if _scheduler is not None:
        try:
            _scheduler.shutdown(wait=False)
        except Exception:
            pass
        _scheduler = None
