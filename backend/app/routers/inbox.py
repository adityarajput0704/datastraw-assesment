"""API routes for Approvals Inbox and In-app Notifications."""

from typing import Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.db import get_db
from app.services.inbox_service import (
    apply_inbox_decision,
    get_inbox,
    list_notifications,
    mark_notifications_read,
)
from app.services.month_guard import current_month
from app.services.permissions import ActorContext, get_actor_context

router = APIRouter(tags=["inbox"])


class MarkReadRequest(BaseModel):
    notification_ids: list[int] | None = None


@router.get("/inbox")
def read_inbox(
    month: str = Query(default_factory=current_month),
    db: Session = Depends(get_db),
    ctx: ActorContext = Depends(get_actor_context),
):
    return get_inbox(db, month, ctx)


@router.post("/inbox/decide")
def decide_inbox_item(
    body: dict[str, Any],
    db: Session = Depends(get_db),
    ctx: ActorContext = Depends(get_actor_context),
):
    return apply_inbox_decision(db, body, ctx)


@router.get("/notifications")
def read_notifications(
    limit: int = Query(default=30, ge=1, le=100),
    db: Session = Depends(get_db),
    ctx: ActorContext = Depends(get_actor_context),
):
    return list_notifications(db, ctx, limit=limit)


@router.post("/notifications/read")
def mark_read(
    body: MarkReadRequest,
    db: Session = Depends(get_db),
    ctx: ActorContext = Depends(get_actor_context),
):
    return mark_notifications_read(db, ctx, notification_ids=body.notification_ids)
