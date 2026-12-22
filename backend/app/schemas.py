"""Pydantic request/response schemas — the API contract shared with the frontend."""
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---------- auth ----------
class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=128)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    username: str


class UserOut(ORM):
    id: int
    username: str
    is_admin: bool


# ---------- health ----------
class HealthOut(BaseModel):
    status: Literal["ok", "degraded"]
    version: str
    database: bool
    model_available: bool
    model_path: str
    model_error: str | None = None
    monitoring: bool
    auth_enabled: bool


# ---------- settings ----------
class SettingsBase(BaseModel):
    crowd_threshold: int = Field(ge=1, le=1000)
    occupancy_threshold: int = Field(ge=1, le=100000)
    warning_ratio: float = Field(ge=0.1, le=1.0)
    tripwire_orientation: Literal["vertical", "horizontal"]
    tripwire_position: float = Field(ge=0.05, le=0.95)
    entry_direction: Literal["positive", "negative"]
    tripwire_margin_px: int = Field(ge=0, le=200)
    crossing_cooldown_s: float = Field(ge=0, le=60)
    confidence: float = Field(ge=0.05, le=0.95)
    frame_skip: int = Field(ge=0, le=10)
    inference_width: int = Field(ge=160, le=1920)
    realtime_playback: bool
    classifier: Literal["none", "uniform_color"]
    uniform_hue_low: int = Field(ge=0, le=179)
    uniform_hue_high: int = Field(ge=0, le=179)
    uniform_min_ratio: float = Field(ge=0.05, le=1.0)
    initial_occupancy: int = Field(ge=0, le=100000)

    @model_validator(mode="after")
    def _hue_order(self):
        if self.uniform_hue_low > self.uniform_hue_high:
            raise ValueError("uniform_hue_low must be <= uniform_hue_high")
        return self


class SettingsOut(SettingsBase, ORM):
    updated_at: datetime | None = None


class SettingsUpdate(BaseModel):
    """Partial update: every field optional, validated with the same bounds."""
    crowd_threshold: int | None = Field(None, ge=1, le=1000)
    occupancy_threshold: int | None = Field(None, ge=1, le=100000)
    warning_ratio: float | None = Field(None, ge=0.1, le=1.0)
    tripwire_orientation: Literal["vertical", "horizontal"] | None = None
    tripwire_position: float | None = Field(None, ge=0.05, le=0.95)
    entry_direction: Literal["positive", "negative"] | None = None
    tripwire_margin_px: int | None = Field(None, ge=0, le=200)
    crossing_cooldown_s: float | None = Field(None, ge=0, le=60)
    confidence: float | None = Field(None, ge=0.05, le=0.95)
    frame_skip: int | None = Field(None, ge=0, le=10)
    inference_width: int | None = Field(None, ge=160, le=1920)
    realtime_playback: bool | None = None
    classifier: Literal["none", "uniform_color"] | None = None
    uniform_hue_low: int | None = Field(None, ge=0, le=179)
    uniform_hue_high: int | None = Field(None, ge=0, le=179)
    uniform_min_ratio: float | None = Field(None, ge=0.05, le=1.0)
    initial_occupancy: int | None = Field(None, ge=0, le=100000)


# ---------- monitoring ----------
class StartMonitoringRequest(BaseModel):
    source_type: Literal["webcam", "file"]
    camera_index: int = Field(0, ge=0, le=10)
    upload_id: str | None = None

    @model_validator(mode="after")
    def _need_upload(self):
        if self.source_type == "file" and not self.upload_id:
            raise ValueError("upload_id is required when source_type='file'")
        return self


class SessionOut(ORM):
    id: int
    source_type: str
    source_name: str
    status: str
    started_at: datetime
    ended_at: datetime | None
    total_entries: int
    total_exits: int
    unique_tracks: int
    peak_count: int
    frames_processed: int
    error_message: str | None


class UploadOut(BaseModel):
    upload_id: str
    filename: str
    size_bytes: int
    fps: float
    frame_count: int
    duration_s: float
    width: int
    height: int


class LiveMetrics(BaseModel):
    """Payload of GET /api/stats/dashboard and of WebSocket 'metrics' messages."""
    monitoring: bool
    status: str                      # idle|starting|running|completed|stopped|error
    session_id: int | None
    source_name: str | None
    people_in_frame: int
    unique_tracked: int
    label_counts: dict[str, int]     # cumulative unique tracks per label
    in_frame_label_counts: dict[str, int]
    entries: int
    exits: int
    occupancy: int
    occupancy_status: Literal["NORMAL", "BUSY", "OVERCROWDED"]
    crowd_status: Literal["NORMAL", "BUSY", "OVERCROWDED"]
    peak_count: int
    active_alerts: int
    fps: float
    frames_processed: int
    progress: float | None           # 0-1 for video files
    classifier: str
    error: str | None = None
    timestamp: datetime


# ---------- logs ----------
class CrossingOut(ORM):
    id: int
    session_id: int
    track_id: int
    direction: Literal["entry", "exit"]
    label: str
    timestamp: datetime
    video_time_s: float | None


class Page(BaseModel):
    total: int
    limit: int
    offset: int


class CrossingPage(Page):
    items: list[CrossingOut]


# ---------- alerts ----------
class AlertOut(ORM):
    id: int
    session_id: int | None
    type: str
    severity: str
    message: str
    value: float | None
    created_at: datetime
    acknowledged: bool
    acknowledged_at: datetime | None
    acknowledged_by: str | None


class AlertPage(Page):
    items: list[AlertOut]


# ---------- analytics ----------
class LivePoint(BaseModel):
    t: datetime
    people_in_frame: int
    occupancy: int
    entries: int
    exits: int


class HistoryPoint(BaseModel):
    bucket: datetime
    avg_people: float
    max_people: int
    entries: int
    exits: int
    occupancy: int


class SessionSummary(BaseModel):
    session_id: int
    source_name: str
    started_at: datetime
    status: str
    entries: int
    exits: int
    peak_count: int
    unique_tracks: int


class AnalyticsSummary(BaseModel):
    total_sessions: int
    total_entries: int
    total_exits: int
    total_unique_tracks: int
    overall_peak: int
    busiest_hour: int | None
    hourly: list[dict]               # [{hour, entries, exits}]
    sessions: list[SessionSummary]
