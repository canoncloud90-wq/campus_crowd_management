"""Entry/exit logs, alerts, analytics, CSV exports."""
import csv
import io
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import func
from sqlalchemy.orm import Session

from app import state
from app.database import get_db
from app.models import Alert, CrossingEvent, CrowdSnapshot, MonitoringSession, User, utcnow
from app.schemas import (AlertOut, AlertPage, AnalyticsSummary, CrossingPage, HistoryPoint, LivePoint,
                         SessionSummary)
from app.services import alert_service
from app.services.auth_service import current_user, current_user_query

router = APIRouter(prefix="/api")


# ------------------------------------------------------------------ logs
def _log_query(db, session_id, direction, track_id, label, start, end):
    q = db.query(CrossingEvent)
    if session_id is not None:
        q = q.filter(CrossingEvent.session_id == session_id)
    if direction:
        q = q.filter(CrossingEvent.direction == direction)
    if track_id is not None:
        q = q.filter(CrossingEvent.track_id == track_id)
    if label:
        q = q.filter(CrossingEvent.label == label)
    if start:
        q = q.filter(CrossingEvent.timestamp >= start)
    if end:
        q = q.filter(CrossingEvent.timestamp <= end)
    return q


def _parse_search(q: str | None):
    """Free-text search: '12' → track 12, 'entry'/'exit' → direction, 's3' → session 3."""
    track = sess = direction = None
    if q:
        t = q.strip().lower()
        if t in ("entry", "exit"):
            direction = t
        elif t.startswith("s") and t[1:].isdigit():
            sess = int(t[1:])
        elif t.lstrip("#").isdigit():
            track = int(t.lstrip("#"))
        else:
            raise HTTPException(400, "Search accepts a track ID (e.g. 12), 'entry', 'exit' or a session like 's3'")
    return track, sess, direction


@router.get("/logs", response_model=CrossingPage, tags=["logs"])
def logs(session_id: int | None = None, direction: str | None = Query(None, pattern="^(entry|exit)$"),
         track_id: int | None = None, label: str | None = None, q: str | None = None,
         start: datetime | None = None, end: datetime | None = None,
         limit: int = Query(50, ge=1, le=1000), offset: int = Query(0, ge=0),
         db: Session = Depends(get_db), _: User = Depends(current_user)):
    t2, s2, d2 = _parse_search(q)
    query = _log_query(db, session_id if session_id is not None else s2, direction or d2,
                       track_id if track_id is not None else t2, label, start, end)
    total = query.count()
    items = query.order_by(CrossingEvent.timestamp.desc(), CrossingEvent.id.desc()).offset(offset).limit(limit).all()
    return CrossingPage(total=total, limit=limit, offset=offset, items=items)


def _csv(rows, header, filename):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(header)
    w.writerows(rows)
    buf.seek(0)
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": f'attachment; filename="{filename}"'})


@router.get("/logs/export", tags=["logs"])
def export_logs(session_id: int | None = None, direction: str | None = Query(None, pattern="^(entry|exit)$"),
                track_id: int | None = None, q: str | None = None, start: datetime | None = None,
                end: datetime | None = None, db: Session = Depends(get_db), _: User = Depends(current_user_query)):
    t2, s2, d2 = _parse_search(q)
    rows = _log_query(db, session_id if session_id is not None else s2, direction or d2,
                      track_id if track_id is not None else t2, None, start, end) \
        .order_by(CrossingEvent.timestamp).all()
    return _csv([[r.id, r.timestamp.isoformat(), r.session_id, r.track_id, r.direction, r.label, r.video_time_s]
                 for r in rows], ["id", "timestamp_utc", "session_id", "track_id", "direction", "label",
                                  "video_time_s"], "entry_exit_logs.csv")


# ---------------------------------------------------------------- alerts
@router.get("/alerts", response_model=AlertPage, tags=["alerts"])
def alerts(status: str = Query("all", pattern="^(all|active|acknowledged)$"), type: str | None = None,
           session_id: int | None = None, limit: int = Query(50, ge=1, le=500), offset: int = Query(0, ge=0),
           db: Session = Depends(get_db), _: User = Depends(current_user)):
    q = db.query(Alert)
    if status == "active":
        q = q.filter(Alert.acknowledged.is_(False))
    elif status == "acknowledged":
        q = q.filter(Alert.acknowledged.is_(True))
    if type:
        q = q.filter(Alert.type == type)
    if session_id is not None:
        q = q.filter(Alert.session_id == session_id)
    total = q.count()
    items = q.order_by(Alert.created_at.desc(), Alert.id.desc()).offset(offset).limit(limit).all()
    return AlertPage(total=total, limit=limit, offset=offset, items=items)


@router.post("/alerts/{alert_id}/acknowledge", response_model=AlertOut, tags=["alerts"])
def ack(alert_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    a = db.get(Alert, alert_id)
    if not a:
        raise HTTPException(404, "Alert not found")
    a = alert_service.acknowledge(db, a, user.username)
    state.monitor._active_alerts_cache = alert_service.active_count(db)
    return a


@router.post("/alerts/acknowledge-all", tags=["alerts"])
def ack_all(db: Session = Depends(get_db), user: User = Depends(current_user)):
    n = db.query(Alert).filter(Alert.acknowledged.is_(False)).update(
        {"acknowledged": True, "acknowledged_at": utcnow(), "acknowledged_by": user.username})
    db.commit()
    state.monitor._active_alerts_cache = 0
    return {"acknowledged": n}


@router.get("/alerts/export", tags=["alerts"])
def export_alerts(db: Session = Depends(get_db), _: User = Depends(current_user_query)):
    rows = db.query(Alert).order_by(Alert.created_at).all()
    return _csv([[a.id, a.created_at.isoformat(), a.session_id, a.type, a.severity, a.message, a.acknowledged,
                  a.acknowledged_by] for a in rows],
                ["id", "created_utc", "session_id", "type", "severity", "message", "acknowledged",
                 "acknowledged_by"], "alerts.csv")


# ------------------------------------------------------------- analytics
@router.get("/analytics/live", response_model=list[LivePoint], tags=["analytics"])
def live(seconds: int = Query(60, ge=10, le=300), _: User = Depends(current_user)):
    pts = list(state.monitor.live)
    if not pts:
        return []
    cutoff = pts[-1]["t"] - timedelta(seconds=seconds)
    return [p for p in pts if p["t"] >= cutoff]


@router.get("/analytics/history", response_model=list[HistoryPoint], tags=["analytics"])
def history(session_id: int | None = None, bucket: str = Query("minute", pattern="^(second|minute|hour)$"),
            hours: int = Query(24, ge=1, le=24 * 30), db: Session = Depends(get_db),
            _: User = Depends(current_user)):
    fmt = {"second": "%Y-%m-%d %H:%M:%S", "minute": "%Y-%m-%d %H:%M:00", "hour": "%Y-%m-%d %H:00:00"}[bucket]
    b = func.strftime(fmt, CrowdSnapshot.timestamp).label("b")
    q = db.query(b, func.avg(CrowdSnapshot.people_in_frame), func.max(CrowdSnapshot.people_in_frame),
                 func.max(CrowdSnapshot.entries), func.max(CrowdSnapshot.exits), func.max(CrowdSnapshot.occupancy))
    if session_id is not None:
        q = q.filter(CrowdSnapshot.session_id == session_id)
    else:
        q = q.filter(CrowdSnapshot.timestamp >= utcnow() - timedelta(hours=hours))
    rows = q.group_by("b").order_by("b").limit(2000).all()
    return [HistoryPoint(bucket=datetime.strptime(r[0], "%Y-%m-%d %H:%M:%S"), avg_people=round(r[1] or 0, 2),
                         max_people=r[2] or 0, entries=r[3] or 0, exits=r[4] or 0, occupancy=r[5] or 0)
            for r in rows]


@router.get("/analytics/summary", response_model=AnalyticsSummary, tags=["analytics"])
def summary(limit: int = Query(20, ge=1, le=200), db: Session = Depends(get_db), _: User = Depends(current_user)):
    sessions = db.query(MonitoringSession).order_by(MonitoringSession.id.desc()).limit(limit).all()
    agg = db.query(func.count(MonitoringSession.id), func.coalesce(func.sum(MonitoringSession.total_entries), 0),
                   func.coalesce(func.sum(MonitoringSession.total_exits), 0),
                   func.coalesce(func.sum(MonitoringSession.unique_tracks), 0),
                   func.coalesce(func.max(MonitoringSession.peak_count), 0)).one()
    hourly_rows = db.query(func.strftime("%H", CrossingEvent.timestamp), CrossingEvent.direction,
                           func.count()).group_by(func.strftime("%H", CrossingEvent.timestamp),
                                                  CrossingEvent.direction).all()
    hourly = {h: {"hour": h, "entries": 0, "exits": 0} for h in range(24)}
    for h, d, n in hourly_rows:
        hourly[int(h)]["entries" if d == "entry" else "exits"] = n
    busiest = max(hourly.values(), key=lambda r: r["entries"] + r["exits"])
    busiest_hour = busiest["hour"] if busiest["entries"] + busiest["exits"] else None
    return AnalyticsSummary(
        total_sessions=agg[0], total_entries=agg[1], total_exits=agg[2], total_unique_tracks=agg[3],
        overall_peak=agg[4], busiest_hour=busiest_hour, hourly=list(hourly.values()),
        sessions=[SessionSummary(session_id=s.id, source_name=s.source_name, started_at=s.started_at,
                                 status=s.status, entries=s.total_entries, exits=s.total_exits,
                                 peak_count=s.peak_count, unique_tracks=s.unique_tracks) for s in sessions])
