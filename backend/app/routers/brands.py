from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.errors import AppError
from app.models.organization import Brand
from app.schemas.master import BrandCreate, BrandOut, BrandUpdate
from app.services.audit import write_audit
from app.services.permissions import ActorContext, get_actor_context, require_ops_manager

router = APIRouter(prefix="/brands", tags=["brands"])


@router.get("", response_model=list[BrandOut])
def list_brands(active_only: bool = Query(default=False), db: Session = Depends(get_db)):
    stmt = select(Brand).order_by(Brand.id)
    if active_only:
        stmt = stmt.where(Brand.active.is_(True))
    return db.execute(stmt).scalars().all()


@router.post("", response_model=BrandOut, status_code=status.HTTP_201_CREATED)
def create_brand(
    body: BrandCreate,
    db: Session = Depends(get_db),
    ctx: ActorContext = Depends(get_actor_context),
):
    require_ops_manager(ctx, "Only the Operations Manager can manage clients.")
    existing = db.execute(
        select(Brand).where((Brand.code == body.code) | (Brand.name == body.name))
    ).scalar_one_or_none()
    if existing:
        raise AppError("DUPLICATE_BRAND", f"Brand '{body.name}' or code '{body.code}' exists", 409)
    brand = Brand(**body.model_dump())
    db.add(brand)
    db.flush()
    write_audit(db, ctx.role, "brand.create", {"id": brand.id, "code": brand.code})
    db.commit()
    db.refresh(brand)
    return brand


@router.patch("/{brand_id}", response_model=BrandOut)
def update_brand(
    brand_id: int,
    body: BrandUpdate,
    db: Session = Depends(get_db),
    ctx: ActorContext = Depends(get_actor_context),
):
    require_ops_manager(ctx, "Only the Operations Manager can manage clients.")
    brand = db.get(Brand, brand_id)
    if not brand:
        raise AppError("BRAND_NOT_FOUND", f"Brand {brand_id} not found", status_code=404)
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(brand, k, v)
    write_audit(db, ctx.role, "brand.update", {"id": brand.id, **body.model_dump(exclude_unset=True)})
    db.commit()
    db.refresh(brand)
    return brand


@router.delete("/{brand_id}", response_model=BrandOut)
def soft_delete_brand(
    brand_id: int,
    db: Session = Depends(get_db),
    ctx: ActorContext = Depends(get_actor_context),
):
    require_ops_manager(ctx, "Only the Operations Manager can manage clients.")
    brand = db.get(Brand, brand_id)
    if not brand:
        raise AppError("BRAND_NOT_FOUND", f"Brand {brand_id} not found", status_code=404)
    brand.active = False
    write_audit(db, ctx.role, "brand.deactivate", {"id": brand_id})
    db.commit()
    db.refresh(brand)
    return brand
