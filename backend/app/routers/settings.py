from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db import get_db
from app.models.calendar import Setting
from app.schemas.master import SettingsUpdate
from app.services.audit import get_actor_role, write_audit
from app.services.input_hash import get_all_settings

router = APIRouter(prefix="/settings", tags=["settings"])


@router.get("")
def read_settings(db: Session = Depends(get_db)):
    return get_all_settings(db)


@router.put("")
def update_settings(
    body: SettingsUpdate,
    db: Session = Depends(get_db),
    actor: str = Depends(get_actor_role),
):
    for key, value in body.values.items():
        existing = db.get(Setting, key)
        if existing:
            existing.value = value
        else:
            db.add(Setting(key=key, value=value))
    write_audit(db, actor, "settings.update", {"keys": list(body.values.keys())})
    db.commit()
    return get_all_settings(db)
