from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.errors import AppError
from app.models.calendar import CalendarProfile
from app.models.organization import Brand, Process, ProcessType
from app.schemas.master import (
    ProcessCreate,
    ProcessOut,
    ProcessTypeCreate,
    ProcessTypeOut,
    ProcessUpdate,
)
from app.services.audit import get_actor_role, write_audit

router = APIRouter(tags=["processes"])


@router.get("/process-types", response_model=list[ProcessTypeOut])
def list_process_types(db: Session = Depends(get_db)):
    return db.execute(select(ProcessType).order_by(ProcessType.id)).scalars().all()


@router.post("/process-types", response_model=ProcessTypeOut, status_code=status.HTTP_201_CREATED)
def create_process_type(
    body: ProcessTypeCreate,
    db: Session = Depends(get_db),
    actor: str = Depends(get_actor_role),
):
    existing = db.execute(
        select(ProcessType).where(ProcessType.code == body.code)
    ).scalar_one_or_none()
    if existing:
        raise AppError("DUPLICATE_PROCESS_TYPE", f"Process type '{body.code}' exists", 409)
    pt = ProcessType(**body.model_dump())
    db.add(pt)
    db.flush()
    write_audit(db, actor, "process_type.create", {"id": pt.id, "code": pt.code})
    db.commit()
    db.refresh(pt)
    return pt


@router.get("/processes", response_model=list[ProcessOut])
def list_processes(
    brand_id: int | None = Query(default=None),
    active_only: bool = Query(default=False),
    db: Session = Depends(get_db),
):
    stmt = select(Process).order_by(Process.id)
    if brand_id is not None:
        stmt = stmt.where(Process.brand_id == brand_id)
    if active_only:
        stmt = stmt.where(Process.active.is_(True))
    return db.execute(stmt).scalars().all()


@router.post("/processes", response_model=ProcessOut, status_code=status.HTTP_201_CREATED)
def create_process(
    body: ProcessCreate,
    db: Session = Depends(get_db),
    actor: str = Depends(get_actor_role),
):
    if not db.get(Brand, body.brand_id):
        raise AppError("BRAND_NOT_FOUND", f"Brand {body.brand_id} not found", 404)
    if not db.get(ProcessType, body.process_type_id):
        raise AppError("PROCESS_TYPE_NOT_FOUND", f"ProcessType {body.process_type_id} not found", 404)
    if not db.get(CalendarProfile, body.calendar_profile_id):
        raise AppError(
            "CALENDAR_PROFILE_NOT_FOUND",
            f"CalendarProfile {body.calendar_profile_id} not found",
            404,
        )
    proc = Process(**body.model_dump())
    db.add(proc)
    db.flush()
    write_audit(db, actor, "process.create", {"id": proc.id, "name": proc.name})
    db.commit()
    db.refresh(proc)
    return proc


@router.patch("/processes/{process_id}", response_model=ProcessOut)
def update_process(
    process_id: int,
    body: ProcessUpdate,
    db: Session = Depends(get_db),
    actor: str = Depends(get_actor_role),
):
    proc = db.get(Process, process_id)
    if not proc:
        raise AppError("PROCESS_NOT_FOUND", f"Process {process_id} not found", status_code=404)
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(proc, k, v)
    write_audit(db, actor, "process.update", {"id": proc.id, **body.model_dump(exclude_unset=True)})
    db.commit()
    db.refresh(proc)
    return proc


@router.delete("/processes/{process_id}", response_model=ProcessOut)
def soft_delete_process(
    process_id: int,
    db: Session = Depends(get_db),
    actor: str = Depends(get_actor_role),
):
    proc = db.get(Process, process_id)
    if not proc:
        raise AppError("PROCESS_NOT_FOUND", f"Process {process_id} not found", status_code=404)
    proc.active = False
    write_audit(db, actor, "process.deactivate", {"id": process_id})
    db.commit()
    db.refresh(proc)
    return proc
