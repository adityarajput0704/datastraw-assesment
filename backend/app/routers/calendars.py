from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.errors import AppError
from app.models.calendar import (
    CalendarOverride,
    CalendarProfile,
    CoverageRule,
    PublicHoliday,
)
from app.models.organization import Process
from app.schemas.master import (
    CalendarOverrideCreate,
    CalendarOverrideOut,
    CalendarProfileCreate,
    CalendarProfileOut,
    CalendarProfileUpdate,
    CoverageRuleCreate,
    CoverageRuleOut,
    CoverageRuleUpdate,
    HolidayCreate,
    HolidayOut,
)
from app.services.audit import write_audit
from app.services.permissions import ActorContext, get_actor_context, require_ops_manager

router = APIRouter(tags=["calendars"])


@router.get("/calendar-profiles", response_model=list[CalendarProfileOut])
def list_calendar_profiles(db: Session = Depends(get_db)):
    return db.execute(select(CalendarProfile).order_by(CalendarProfile.id)).scalars().all()


@router.post(
    "/calendar-profiles",
    response_model=CalendarProfileOut,
    status_code=status.HTTP_201_CREATED,
)
def create_calendar_profile(
    body: CalendarProfileCreate,
    db: Session = Depends(get_db),
    ctx: ActorContext = Depends(get_actor_context),
):
    require_ops_manager(ctx, "Only the Operations Manager can manage calendars.")
    existing = db.execute(
        select(CalendarProfile).where(CalendarProfile.name == body.name)
    ).scalar_one_or_none()
    if existing:
        raise AppError("DUPLICATE_CALENDAR_PROFILE", f"Profile '{body.name}' exists", 409)
    cp = CalendarProfile(**body.model_dump())
    db.add(cp)
    db.flush()
    write_audit(db, ctx.role, "calendar_profile.create", {"id": cp.id, "name": cp.name})
    db.commit()
    db.refresh(cp)
    return cp


@router.patch("/calendar-profiles/{profile_id}", response_model=CalendarProfileOut)
def update_calendar_profile(
    profile_id: int,
    body: CalendarProfileUpdate,
    db: Session = Depends(get_db),
    ctx: ActorContext = Depends(get_actor_context),
):
    require_ops_manager(ctx, "Only the Operations Manager can manage calendars.")
    cp = db.get(CalendarProfile, profile_id)
    if not cp:
        raise AppError("CALENDAR_PROFILE_NOT_FOUND", f"CalendarProfile {profile_id} not found", 404)
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(cp, k, v)
    write_audit(
        db, ctx.role, "calendar_profile.update", {"id": cp.id, **body.model_dump(exclude_unset=True)}
    )
    db.commit()
    db.refresh(cp)
    return cp


@router.get("/calendar-overrides", response_model=list[CalendarOverrideOut])
def list_calendar_overrides(
    process_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
):
    stmt = select(CalendarOverride).order_by(CalendarOverride.date)
    if process_id is not None:
        stmt = stmt.where(CalendarOverride.process_id == process_id)
    return db.execute(stmt).scalars().all()


@router.post(
    "/calendar-overrides",
    response_model=CalendarOverrideOut,
    status_code=status.HTTP_201_CREATED,
)
def create_calendar_override(
    body: CalendarOverrideCreate,
    db: Session = Depends(get_db),
    ctx: ActorContext = Depends(get_actor_context),
):
    require_ops_manager(ctx, "Only the Operations Manager can manage calendar overrides.")
    if not db.get(Process, body.process_id):
        raise AppError("PROCESS_NOT_FOUND", f"Process {body.process_id} not found", 404)
    existing = db.execute(
        select(CalendarOverride).where(
            CalendarOverride.process_id == body.process_id,
            CalendarOverride.date == body.date,
        )
    ).scalar_one_or_none()
    if existing:
        existing.is_operating = body.is_operating
        existing.reason = body.reason
        ov = existing
    else:
        ov = CalendarOverride(**body.model_dump())
        db.add(ov)
        db.flush()
    write_audit(
        db,
        ctx.role,
        "calendar_override.upsert",
        {"id": ov.id, "process_id": ov.process_id, "date": ov.date.isoformat()},
    )
    db.commit()
    db.refresh(ov)
    return ov


@router.delete("/calendar-overrides/{override_id}")
def delete_calendar_override(
    override_id: int,
    db: Session = Depends(get_db),
    ctx: ActorContext = Depends(get_actor_context),
):
    require_ops_manager(ctx, "Only the Operations Manager can manage calendar overrides.")
    ov = db.get(CalendarOverride, override_id)
    if not ov:
        raise AppError("CALENDAR_OVERRIDE_NOT_FOUND", f"Override {override_id} not found", 404)
    db.delete(ov)
    write_audit(db, ctx.role, "calendar_override.delete", {"id": override_id})
    db.commit()
    return {"deleted": True, "id": override_id}


@router.get("/coverage-rules", response_model=list[CoverageRuleOut])
def list_coverage_rules(
    process_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
):
    stmt = select(CoverageRule).order_by(CoverageRule.id)
    if process_id is not None:
        stmt = stmt.where(CoverageRule.process_id == process_id)
    return db.execute(stmt).scalars().all()


@router.post("/coverage-rules", response_model=CoverageRuleOut, status_code=status.HTTP_201_CREATED)
def create_coverage_rule(
    body: CoverageRuleCreate,
    db: Session = Depends(get_db),
    ctx: ActorContext = Depends(get_actor_context),
):
    require_ops_manager(ctx, "Only the Operations Manager can change coverage rules.")
    if not db.get(Process, body.process_id):
        raise AppError("PROCESS_NOT_FOUND", f"Process {body.process_id} not found", 404)
    rule = CoverageRule(**body.model_dump())
    db.add(rule)
    db.flush()
    write_audit(
        db,
        ctx.role,
        "coverage_rule.create",
        {"id": rule.id, "process_id": rule.process_id, "min_staff": rule.min_staff},
    )
    db.commit()
    db.refresh(rule)
    from app.models.enums import PlanStatus
    from app.models.roster import RosterPlan
    from app.services.autopilot_service import on_domain_change_event

    draft_months = list(
        db.execute(select(RosterPlan.month).where(RosterPlan.status == PlanStatus.DRAFT).distinct()).scalars().all()
    )
    if draft_months:
        on_domain_change_event(db, draft_months, trigger_reason="coverage rule updated", actor=ctx.role)
    return rule


@router.patch("/coverage-rules/{rule_id}", response_model=CoverageRuleOut)
def update_coverage_rule(
    rule_id: int,
    body: CoverageRuleUpdate,
    db: Session = Depends(get_db),
    ctx: ActorContext = Depends(get_actor_context),
):
    require_ops_manager(ctx, "Only the Operations Manager can change coverage rules.")
    rule = db.get(CoverageRule, rule_id)
    if not rule:
        raise AppError("COVERAGE_RULE_NOT_FOUND", f"CoverageRule {rule_id} not found", 404)
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(rule, k, v)
    write_audit(
        db, ctx.role, "coverage_rule.update", {"id": rule.id, **body.model_dump(exclude_unset=True)}
    )
    db.commit()
    db.refresh(rule)
    from app.models.enums import PlanStatus
    from app.models.roster import RosterPlan
    from app.services.autopilot_service import on_domain_change_event

    draft_months = list(
        db.execute(select(RosterPlan.month).where(RosterPlan.status == PlanStatus.DRAFT).distinct()).scalars().all()
    )
    if draft_months:
        on_domain_change_event(db, draft_months, trigger_reason="coverage rule updated", actor=ctx.role)
    return rule


@router.delete("/coverage-rules/{rule_id}")
def delete_coverage_rule(
    rule_id: int,
    db: Session = Depends(get_db),
    ctx: ActorContext = Depends(get_actor_context),
):
    require_ops_manager(ctx, "Only the Operations Manager can change coverage rules.")
    rule = db.get(CoverageRule, rule_id)
    if not rule:
        raise AppError("COVERAGE_RULE_NOT_FOUND", f"CoverageRule {rule_id} not found", 404)
    db.delete(rule)
    write_audit(db, ctx.role, "coverage_rule.delete", {"id": rule_id})
    db.commit()
    return {"deleted": True, "id": rule_id}


@router.get("/holidays", response_model=list[HolidayOut])
def list_holidays(db: Session = Depends(get_db)):
    return db.execute(select(PublicHoliday).order_by(PublicHoliday.date)).scalars().all()


@router.post("/holidays", response_model=HolidayOut, status_code=status.HTTP_201_CREATED)
def create_holiday(
    body: HolidayCreate,
    db: Session = Depends(get_db),
    ctx: ActorContext = Depends(get_actor_context),
):
    require_ops_manager(ctx, "Only the Operations Manager can manage public holidays.")
    hol = PublicHoliday(**body.model_dump())
    db.add(hol)
    db.flush()
    write_audit(
        db,
        ctx.role,
        "holiday.create",
        {"id": hol.id, "date": hol.date.isoformat(), "name": hol.name},
    )
    db.commit()
    db.refresh(hol)
    from app.services.autopilot_service import on_domain_change_event

    on_domain_change_event(
        db,
        [f"{hol.date.year:04d}-{hol.date.month:02d}"],
        trigger_reason="public holiday added",
        actor=ctx.role,
        affected_dates={hol.date},
    )
    return hol


@router.delete("/holidays/{holiday_id}")
def delete_holiday(
    holiday_id: int,
    db: Session = Depends(get_db),
    ctx: ActorContext = Depends(get_actor_context),
):
    require_ops_manager(ctx, "Only the Operations Manager can manage public holidays.")
    hol = db.get(PublicHoliday, holiday_id)
    if not hol:
        raise AppError("HOLIDAY_NOT_FOUND", f"Holiday {holiday_id} not found", 404)
    db.delete(hol)
    write_audit(db, ctx.role, "holiday.delete", {"id": holiday_id})
    db.commit()
    return {"deleted": True, "id": holiday_id}
