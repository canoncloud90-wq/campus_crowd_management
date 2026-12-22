from sqlalchemy.orm import Session

from app.models import SystemSettings
from app.schemas import SettingsBase, SettingsUpdate


def get_or_create(db: Session) -> SystemSettings:
    s = db.get(SystemSettings, 1)
    if s is None:
        s = SystemSettings(id=1)
        db.add(s)
        db.commit()
        db.refresh(s)
    return s


def update(db: Session, patch: SettingsUpdate) -> SystemSettings:
    s = get_or_create(db)
    data = patch.model_dump(exclude_unset=True, exclude_none=True)
    # validate the merged result (catches e.g. hue_low > hue_high across two fields)
    merged = {k: getattr(s, k) for k in SettingsBase.model_fields} | data
    SettingsBase(**merged)
    for k, v in data.items():
        setattr(s, k, v)
    db.commit()
    db.refresh(s)
    return s
