
"""Database tables.

ER overview
-----------
User                      (admin accounts)
SystemSettings            (single row, id=1)
MonitoringSession 1--* TrackedPerson   (one row per temporary tracking ID)
MonitoringSession 1--* CrossingEvent   (entry/exit log)
MonitoringSession 1--* CrowdSnapshot   (1 row/second of aggregate counts)
MonitoringSession 1--* Alert           (alerts may also be global: session_id NULL)
"""
from datetime import datetime, timezone

from sqlalchemy import (Boolean, CheckConstraint, DateTime, Float, ForeignKey,
                        Index, Integer, String, Text)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base



def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)  # store naive UTC


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(128))
    is_admin: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class SystemSettings(Base):
    __tablename__ = "system_settings"
    __table_args__ = (
        CheckConstraint("tripwire_position >= 0 AND tripwire_position <= 1", name="ck_tripwire_pos"),
        CheckConstraint("crowd_threshold >= 1", name="ck_crowd_threshold"),
    )
    id: Mapped[int] = mapped_column(primary_key=True, default=1)
    crowd_threshold: Mapped[int] = mapped_column(Integer, default=10)          # people in frame
    occupancy_threshold: Mapped[int] = mapped_column(Integer, default=50)      # people inside
    warning_ratio: Mapped[float] = mapped_column(Float, default=0.8)           # BUSY at 80 %
    tripwire_orientation: Mapped[str] = mapped_column(String(16), default="vertical")
    tripwire_position: Mapped[float] = mapped_column(Float, default=0.5)       # fraction of width/height
    entry_direction: Mapped[str] = mapped_column(String(16), default="positive")  # positive = left→right / top→bottom
    tripwire_margin_px: Mapped[int] = mapped_column(Integer, default=12)       # dead zone (hysteresis)
    crossing_cooldown_s: Mapped[float] = mapped_column(Float, default=2.0)
    confidence: Mapped[float] = mapped_column(Float, default=0.4)
    frame_skip: Mapped[int] = mapped_column(Integer, default=0)                # process every (n+1)th frame
    inference_width: Mapped[int] = mapped_column(Integer, default=640)
    realtime_playback: Mapped[bool] = mapped_column(Boolean, default=True)     # throttle files to source FPS
    classifier: Mapped[str] = mapped_column(String(32), default="none")        # none | uniform_color
    uniform_hue_low: Mapped[int] = mapped_column(Integer, default=90)          # HSV hue range (0-179)
    uniform_hue_high: Mapped[int] = mapped_column(Integer, default=130)
    uniform_min_ratio: Mapped[float] = mapped_column(Float, default=0.35)
    initial_occupancy: Mapped[int] = mapped_column(Integer, default=0)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class MonitoringSession(Base):
    __tablename__ = "monitoring_sessions"
    id: Mapped[int] = mapped_column(primary_key=True)
    source_type: Mapped[str] = mapped_column(String(16))          # webcam | file
    source_name: Mapped[str] = mapped_column(String(255))
    status: Mapped[str] = mapped_column(String(16), default="starting", index=True)  # starting|running|completed|stopped|error
    started_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    total_entries: Mapped[int] = mapped_column(Integer, default=0)
    total_exits: Mapped[int] = mapped_column(Integer, default=0)
    unique_tracks: Mapped[int] = mapped_column(Integer, default=0)
    peak_count: Mapped[int] = mapped_column(Integer, default=0)
    frames_processed: Mapped[int] = mapped_column(Integer, default=0)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    people: Mapped[list["TrackedPerson"]] = relationship(back_populates="session", cascade="all, delete-orphan")
    crossings: Mapped[list["CrossingEvent"]] = relationship(back_populates="session", cascade="all, delete-orphan")
    snapshots: Mapped[list["CrowdSnapshot"]] = relationship(back_populates="session", cascade="all, delete-orphan")
    alerts: Mapped[list["Alert"]] = relationship(back_populates="session", cascade="all, delete-orphan")


class TrackedPerson(Base):
    """A temporary tracking ID inside one session. NOT a real-world identity."""
    __tablename__ = "tracked_people"
    __table_args__ = (Index("ix_tracked_session_track", "session_id", "track_id", unique=True),)
    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("monitoring_sessions.id", ondelete="CASCADE"))
    track_id: Mapped[int] = mapped_column(Integer)
    label: Mapped[str] = mapped_column(String(32), default="unclassified")
    first_seen: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    last_seen: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    frames_seen: Mapped[int] = mapped_column(Integer, default=0)
    session: Mapped[MonitoringSession] = relationship(back_populates="people")


class CrossingEvent(Base):
    """Entry/exit log row – one per tripwire crossing."""
    __tablename__ = "crossing_events"
    __table_args__ = (
        Index("ix_crossing_session_time", "session_id", "timestamp"),
        CheckConstraint("direction IN ('entry','exit')", name="ck_direction"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("monitoring_sessions.id", ondelete="CASCADE"), index=True)
    track_id: Mapped[int] = mapped_column(Integer, index=True)
    direction: Mapped[str] = mapped_column(String(8), index=True)
    label: Mapped[str] = mapped_column(String(32), default="unclassified")
    timestamp: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
    video_time_s: Mapped[float | None] = mapped_column(Float, nullable=True)
    session: Mapped[MonitoringSession] = relationship(back_populates="crossings")


class CrowdSnapshot(Base):
    __tablename__ = "crowd_snapshots"
    __table_args__ = (Index("ix_snapshot_session_time", "session_id", "timestamp"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("monitoring_sessions.id", ondelete="CASCADE"))
    timestamp: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
    people_in_frame: Mapped[int] = mapped_column(Integer)
    occupancy: Mapped[int] = mapped_column(Integer)
    entries: Mapped[int] = mapped_column(Integer)
    exits: Mapped[int] = mapped_column(Integer)
    fps: Mapped[float] = mapped_column(Float, default=0.0)
    session: Mapped[MonitoringSession] = relationship(back_populates="snapshots")


class Alert(Base):
    __tablename__ = "alerts"
    __table_args__ = (Index("ix_alert_ack_time", "acknowledged", "created_at"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int | None] = mapped_column(ForeignKey("monitoring_sessions.id", ondelete="CASCADE"), nullable=True, index=True)
    type: Mapped[str] = mapped_column(String(32), index=True)   # crowd_threshold|occupancy_threshold|camera_error|model_error|source_ended|stream_error
    severity: Mapped[str] = mapped_column(String(16), default="warning")  # info|warning|critical
    message: Mapped[str] = mapped_column(Text)
    value: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
    acknowledged: Mapped[bool] = mapped_column(Boolean, default=False)
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    acknowledged_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    session: Mapped[MonitoringSession | None] = relationship(back_populates="alerts")
