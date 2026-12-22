"""Alert rules and persistence."""
from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.models import Alert, utcnow


@dataclass
class AlertSpec:
    type: str
    severity: str
    message: str
    value: float | None = None


class ThresholdAlertEngine:
    """Raises one alert when a value goes above its threshold, then stays quiet
    until the value falls back below `threshold * warning_ratio` (hysteresis),
    so a crowd hovering at the limit does not spam alerts."""

    def __init__(self):
        self.active: dict[str, bool] = {"crowd_threshold": False, "occupancy_threshold": False}

    def _check(self, key, value, threshold, ratio, msg) -> AlertSpec | None:
        if value > threshold and not self.active[key]:
            self.active[key] = True
            sev = "critical" if value >= threshold * 1.5 else "warning"
            return AlertSpec(key, sev, msg.format(value=value, threshold=threshold), float(value))
        if self.active[key] and value < threshold * ratio:
            self.active[key] = False
        return None

    def evaluate(self, people_in_frame: int, occupancy: int, settings) -> list[AlertSpec]:
        out = []
        a = self._check("crowd_threshold", people_in_frame, settings.crowd_threshold, settings.warning_ratio,
                        "Crowd threshold exceeded: {value} people in view (limit {threshold})")
        if a:
            out.append(a)
        b = self._check("occupancy_threshold", occupancy, settings.occupancy_threshold, settings.warning_ratio,
                        "Occupancy limit exceeded: {value} people inside (limit {threshold})")
        if b:
            out.append(b)
        return out


def create(db: Session, spec: AlertSpec, session_id: int | None) -> Alert:
    a = Alert(session_id=session_id, type=spec.type, severity=spec.severity, message=spec.message, value=spec.value)
    db.add(a)
    db.commit()
    db.refresh(a)
    return a


def acknowledge(db: Session, alert: Alert, username: str) -> Alert:
    if not alert.acknowledged:
        alert.acknowledged = True
        alert.acknowledged_at = utcnow()
        alert.acknowledged_by = username
        db.commit()
        db.refresh(alert)
    return alert


def active_count(db: Session) -> int:
    return db.query(Alert).filter(Alert.acknowledged.is_(False)).count()
