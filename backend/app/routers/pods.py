from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.errors import AppError
from app.models.organization import Pod
from app.schemas.master import PodCreate, PodOut, PodUpdate
from app.services.audit import write_audit
from app.services.permissions import ActorContext, get_actor_context, require_ops_manager

router = APIRouter(prefix="/pods", tags=["pods"])


@router.get("", response_model=list[PodOut])
def list_pods(db: Session = Depends(get_db)):
    return db.execute(select(Pod).order_by(Pod.id)).scalars().all()


@router.post("", response_model=PodOut, status_code=status.HTTP_201_CREATED)
def create_pod(
    body: PodCreate,
    db: Session = Depends(get_db),
    ctx: ActorContext = Depends(get_actor_context),
):
    require_ops_manager(ctx, "Only the Operations Manager can create or edit teams.")
    existing = db.execute(select(Pod).where(Pod.name == body.name)).scalar_one_or_none()
    if existing:
        raise AppError("DUPLICATE_POD", f"Pod '{body.name}' already exists", status_code=409)
    pod = Pod(**body.model_dump())
    db.add(pod)
    db.flush()
    write_audit(db, ctx.role, "pod.create", {"id": pod.id, "name": pod.name})
    db.commit()
    db.refresh(pod)
    return pod


@router.patch("/{pod_id}", response_model=PodOut)
def update_pod(
    pod_id: int,
    body: PodUpdate,
    db: Session = Depends(get_db),
    ctx: ActorContext = Depends(get_actor_context),
):
    require_ops_manager(ctx, "Only the Operations Manager can create or edit teams.")
    pod = db.get(Pod, pod_id)
    if not pod:
        raise AppError("POD_NOT_FOUND", f"Pod {pod_id} not found", status_code=404)
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(pod, k, v)
    write_audit(db, ctx.role, "pod.update", {"id": pod.id, **body.model_dump(exclude_unset=True)})
    db.commit()
    db.refresh(pod)
    return pod


@router.delete("/{pod_id}")
def delete_pod(
    pod_id: int,
    db: Session = Depends(get_db),
    ctx: ActorContext = Depends(get_actor_context),
):
    require_ops_manager(ctx, "Only the Operations Manager can remove teams.")
    pod = db.get(Pod, pod_id)
    if not pod:
        raise AppError("POD_NOT_FOUND", f"Pod {pod_id} not found", status_code=404)
    db.delete(pod)
    write_audit(db, ctx.role, "pod.delete", {"id": pod_id})
    db.commit()
    return {"deleted": True, "id": pod_id}
