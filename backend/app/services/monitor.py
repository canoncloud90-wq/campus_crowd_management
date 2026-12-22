"""Monitoring engine: runs the CV pipeline on a background thread.

Pipeline per frame
------------------
  read frame (webcam / file)
    → YOLOv8 person detection + ByteTrack IDs           (cv/detector.py)
    → optional classifier + per-track majority vote      (cv/classifier.py)
    → tripwire side check → entry/exit events            (cv/tripwire.py)
    → annotate + JPEG encode for the MJPEG live stream   (cv/annotator.py)
  every second
    → write crowd snapshot, new crossings, tracked IDs, session totals to SQLite
    → evaluate threshold alerts
    → push 'metrics' over WebSocket
"""
from __future__ import annotations

import logging
import os
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from types import SimpleNamespace
from typing import Callable

import cv2

from app.config import get_settings
from app.cv import annotator
from app.cv.classifier import LabelVoter, build_classifier
from app.cv.detector import BaseTracker, ModelUnavailableError, YoloByteTracker
from app.cv.tripwire import Tripwire, level, occupancy
from app.database import SessionLocal
from app.models import CrossingEvent, CrowdSnapshot, MonitoringSession, SystemSettings, TrackedPerson, utcnow
from app.schemas import AlertOut, CrossingOut, SettingsBase
from app.services import alert_service
from app.services.alert_service import AlertSpec, ThresholdAlertEngine

log = logging.getLogger(__name__)

MAX_PROCESS_WIDTH = 960      # frames are downscaled to this width before inference/streaming
WEBCAM_MAX_READ_FAILS = 30
METRICS_INTERVAL_S = 0.5
SNAPSHOT_INTERVAL_S = 1.0


class SourceError(RuntimeError):
    pass


class AlreadyRunningError(RuntimeError):
    pass


def settings_snapshot(row: SystemSettings) -> SimpleNamespace:
    return SimpleNamespace(**{k: getattr(row, k) for k in SettingsBase.model_fields})


def open_source(source_type: str, camera_index: int = 0, path: str | None = None) -> cv2.VideoCapture:
    if source_type == "webcam":
        cap = cv2.VideoCapture(camera_index)
        if not cap.isOpened():
            cap.release()
            raise SourceError(f"Cannot open webcam #{camera_index}. Check that a camera is connected "
                              f"and not used by another application.")
    else:
        if not path or not os.path.exists(path):
            raise SourceError("Uploaded video not found (it may have been processed and deleted). Upload it again.")
        cap = cv2.VideoCapture(path)
        if not cap.isOpened():
            cap.release()
            raise SourceError("OpenCV could not open the video file (unsupported codec?).")
    ok, _ = cap.read()
    if not ok:
        cap.release()
        raise SourceError("Video source opened but returned no frames.")
    cap.set(cv2.CAP_PROP_POS_FRAMES, 0) if source_type == "file" else None
    return cap


@dataclass
class _Person:
    label: str = "unclassified"
    first_seen: object = None
    last_seen: object = None
    frames: int = 0
    db_id: int | None = None
    dirty: bool = True


@dataclass
class RunState:
    status: str = "idle"
    session_id: int | None = None
    source_name: str | None = None
    source_type: str | None = None
    people_in_frame: int = 0
    in_frame_labels: dict = field(default_factory=dict)
    entries: int = 0
    exits: int = 0
    peak: int = 0
    fps: float = 0.0
    frames: int = 0
    total_frames: int = 0
    progress: float | None = None
    error: str | None = None


def default_tracker_factory() -> BaseTracker:
    s = get_settings()
    return YoloByteTracker(s.yolo_weights, s.yolo_device, s.tracker_config)


class MonitorManager:
    def __init__(self, publish: Callable[[dict], None] = lambda m: None,
                 tracker_factory: Callable[[], BaseTracker] = default_tracker_factory):
        self.publish = publish
        self.tracker_factory = tracker_factory
        self._lock = threading.RLock()
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self.state = RunState()
        self.people: dict[int, _Person] = {}
        self.live: deque = deque(maxlen=300)          # per-second points for the 60 s chart
        self.jpeg: bytes | None = None
        self.jpeg_seq = 0
        self.cfg: SimpleNamespace | None = None
        self.tripwire = Tripwire()
        self.classifier = None
        self.voter = LabelVoter()
        self.alerts = ThresholdAlertEngine()
        self._upload_path: str | None = None
        self._initial_occ = 0
        self._last_t = 0.0

    # ------------------------------------------------------------------ API
    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self, source_type: str, camera_index: int = 0, path: str | None = None,
              source_name: str | None = None) -> MonitoringSession:
        with self._lock:
            if self.running:
                raise AlreadyRunningError("Monitoring is already running. Stop it first.")
            db = SessionLocal()
            try:
                from app.services import settings_service
                self.cfg = settings_snapshot(settings_service.get_or_create(db))
                name = source_name or (f"Webcam #{camera_index}" if source_type == "webcam" else os.path.basename(path or ""))
                # 1) model first: a missing model should not leave a camera open
                try:
                    tracker = self.tracker_factory()
                except ModelUnavailableError as e:
                    self._record_alert(db, AlertSpec("model_error", "critical", str(e)), None)
                    raise
                # 2) video source
                try:
                    cap = open_source(source_type, camera_index, path)
                except SourceError as e:
                    self._record_alert(db, AlertSpec("camera_error", "critical", str(e)), None)
                    raise
                sess = MonitoringSession(source_type=source_type, source_name=name, status="running")
                db.add(sess)
                db.commit()
                db.refresh(sess)
            finally:
                db.close()

            self._reset_run(sess, source_type, cap)
            self._upload_path = path if source_type == "file" else None
            self._stop.clear()
            self._thread = threading.Thread(target=self._run, args=(cap, tracker, sess.id), daemon=True,
                                            name=f"monitor-{sess.id}")
            self._thread.start()
            self.publish({"type": "status", "data": self.metrics()})
            return sess

    def stop(self, timeout: float = 15.0) -> int | None:
        with self._lock:
            sid = self.state.session_id
            if not self.running:
                return None
            self._stop.set()
            self._thread.join(timeout)
            return sid

    def apply_settings(self, row: SystemSettings) -> None:
        """Hot-reload settings while running (tripwire moves immediately)."""
        cfg = settings_snapshot(row)
        with self._lock:
            old = self.cfg
            self.cfg = cfg
            self.tripwire.reconfigure(orientation=cfg.tripwire_orientation, position=cfg.tripwire_position,
                                      entry_direction=cfg.entry_direction, margin_px=cfg.tripwire_margin_px,
                                      cooldown_s=cfg.crossing_cooldown_s)
            if self.classifier is None or old is None or (old.classifier, old.uniform_hue_low, old.uniform_hue_high, old.uniform_min_ratio) != \
                    (cfg.classifier, cfg.uniform_hue_low, cfg.uniform_hue_high, cfg.uniform_min_ratio):
                self.classifier = build_classifier(cfg)
                self.voter = LabelVoter()

    def metrics(self, active_alerts: int | None = None) -> dict:
        s = self.state
        cfg = self.cfg
        occ = occupancy(self._initial_occ, s.entries, s.exits)
        label_counts: dict[str, int] = {}
        for p in list(self.people.values()):
            label_counts[p.label] = label_counts.get(p.label, 0) + 1
        crowd_thr = cfg.crowd_threshold if cfg else 10
        occ_thr = cfg.occupancy_threshold if cfg else 50
        ratio = cfg.warning_ratio if cfg else 0.8
        if active_alerts is None:
            active_alerts = self._active_alerts_cache
        return {
            # status is set before the worker's final publish, so this is false in the "finished" message
            "monitoring": self.running and s.status == "running",
            "status": s.status,
            "session_id": s.session_id,
            "source_name": s.source_name,
            "people_in_frame": s.people_in_frame,
            "unique_tracked": len(self.people),
            "label_counts": label_counts,
            "in_frame_label_counts": dict(s.in_frame_labels),
            "entries": s.entries,
            "exits": s.exits,
            "occupancy": occ,
            "occupancy_status": level(occ, occ_thr, ratio),
            "crowd_status": level(s.people_in_frame, crowd_thr, ratio),
            "peak_count": s.peak,
            "active_alerts": active_alerts,
            "fps": round(s.fps, 1),
            "frames_processed": s.frames,
            "progress": s.progress,
            "classifier": cfg.classifier if cfg else "none",
            "error": s.error,
            "timestamp": utcnow(),
        }

    _active_alerts_cache = 0

    # ------------------------------------------------------------ internals
    def _reset_run(self, sess, source_type, cap):
        self.state = RunState(status="running", session_id=sess.id, source_name=sess.source_name,
                              source_type=source_type)
        if source_type == "file":
            self.state.total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
            self.state.progress = 0.0
        self.people = {}
        self.live.clear()
        self.jpeg = None
        self.alerts = ThresholdAlertEngine()
        self.tripwire = Tripwire()
        self._initial_occ = self.cfg.initial_occupancy
        self.classifier = None
        self.apply_settings(SimpleNamespace(**vars(self.cfg)))

    def _record_alert(self, db, spec: AlertSpec, session_id):
        a = alert_service.create(db, spec, session_id)
        self._active_alerts_cache = alert_service.active_count(db)
        self.publish({"type": "alert", "data": AlertOut.model_validate(a).model_dump()})
        return a

    def _run(self, cap: cv2.VideoCapture, tracker: BaseTracker, session_id: int):
        db = SessionLocal()
        st = self.state
        is_file = st.source_type == "file"
        src_fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
        if src_fps <= 1 or src_fps > 240:
            src_fps = 25.0
        pending: list[CrossingEvent] = []
        idx = 0
        fails = 0
        t_start = time.time()
        last_metrics = last_snap = 0.0
        fps_ema = 0.0
        last_tick = time.time()
        flash_until = 0.0
        final_status = "stopped"
        try:
            while not self._stop.is_set():
                ok, frame = cap.read()
                if not ok:
                    if is_file:
                        final_status = "completed"
                        break
                    fails += 1
                    if fails >= WEBCAM_MAX_READ_FAILS:
                        raise SourceError("Camera stopped delivering frames (disconnected?).")
                    time.sleep(0.1)
                    continue
                fails = 0
                idx += 1
                cfg = self.cfg
                if cfg.frame_skip and idx % (cfg.frame_skip + 1) != 0:
                    continue

                h, w = frame.shape[:2]
                if w > MAX_PROCESS_WIDTH:
                    scale = MAX_PROCESS_WIDTH / w
                    frame = cv2.resize(frame, (MAX_PROCESS_WIDTH, int(h * scale)))
                    h, w = frame.shape[:2]
                self.tripwire.set_frame_size(w, h)
                t_video = idx / src_fps if is_file else time.time() - t_start
                self._last_t = t_video
                now_dt = utcnow()

                tracks = tracker.track(frame, cfg.confidence, cfg.inference_width)
                in_frame: dict[str, int] = {}
                labels: dict[int, str] = {}
                for tr in tracks:
                    raw, _ = self.classifier.classify(frame, tr.bbox)
                    label = self.voter.add(tr.track_id, raw)
                    labels[tr.track_id] = label
                    in_frame[label] = in_frame.get(label, 0) + 1
                    p = self.people.get(tr.track_id)
                    if p is None:
                        p = self.people[tr.track_id] = _Person(label=label, first_seen=now_dt)
                    p.label, p.last_seen, p.frames, p.dirty = label, now_dt, p.frames + 1, True

                    direction = self.tripwire.update(tr.track_id, Tripwire.anchor(tr.bbox, self.tripwire.orientation), t_video)
                    if direction:
                        if direction == "entry":
                            st.entries += 1
                        else:
                            st.exits += 1
                        flash_until = time.time() + 0.3
                        ev = CrossingEvent(session_id=session_id, track_id=tr.track_id, direction=direction,
                                           label=label, timestamp=now_dt, video_time_s=round(t_video, 2) if is_file else None)
                        pending.append(ev)

                st.people_in_frame = len(tracks)
                st.in_frame_labels = in_frame
                st.peak = max(st.peak, st.people_in_frame)
                st.frames = idx
                if is_file and st.total_frames:
                    st.progress = min(1.0, idx / st.total_frames)

                hud = {"people": st.people_in_frame, "entries": st.entries, "exits": st.exits,
                       "occupancy": occupancy(self._initial_occ, st.entries, st.exits)}
                vis = annotator.draw(frame, tracks, labels, self.tripwire, hud, flash=time.time() < flash_until)
                ok_jpg, buf = cv2.imencode(".jpg", vis, [cv2.IMWRITE_JPEG_QUALITY, 75])
                if ok_jpg:
                    self.jpeg = buf.tobytes()
                    self.jpeg_seq += 1

                tick = time.time()
                inst = 1.0 / max(1e-3, tick - last_tick)
                fps_ema = inst if fps_ema == 0 else 0.9 * fps_ema + 0.1 * inst
                st.fps = fps_ema
                last_tick = tick

                if pending:
                    self._flush_crossings(db, pending)
                    pending = []
                if tick - last_snap >= SNAPSHOT_INTERVAL_S:
                    last_snap = tick
                    self._snapshot(db, session_id)
                if tick - last_metrics >= METRICS_INTERVAL_S:
                    last_metrics = tick
                    self.publish({"type": "metrics", "data": self.metrics()})

                if is_file and cfg.realtime_playback:
                    lag = idx / src_fps - (time.time() - t_start)
                    if lag > 0:
                        time.sleep(min(lag, 0.5))
        except SourceError as e:
            final_status = "error"
            st.error = str(e)
            self._record_alert(db, AlertSpec("camera_error", "critical", str(e)), session_id)
        except Exception as e:  # never let the worker die silently
            log.exception("monitor crashed")
            final_status = "error"
            st.error = f"Processing error: {e}"
            self._record_alert(db, AlertSpec("stream_error", "critical", st.error), session_id)
        finally:
            cap.release()
            tracker.reset()
            if pending:
                self._flush_crossings(db, pending)
            self._snapshot(db, session_id)
            sess = db.get(MonitoringSession, session_id)
            if sess:
                sess.status = final_status
                sess.ended_at = utcnow()
                sess.error_message = st.error
                db.commit()
            if final_status == "completed":
                self._record_alert(db, AlertSpec("source_ended", "info",
                                                 f"Finished processing '{st.source_name}': "
                                                 f"{st.entries} entries, {st.exits} exits."), session_id)
            db.close()
            st.status = final_status
            st.people_in_frame = 0
            st.in_frame_labels = {}
            st.fps = 0.0
            self._cleanup_upload()
            self.publish({"type": "status", "data": self.metrics()})

    def _flush_crossings(self, db, events):
        db.add_all(events)
        db.commit()
        for ev in events:
            self.publish({"type": "crossing", "data": CrossingOut.model_validate(ev).model_dump()})

    def _snapshot(self, db, session_id):
        st = self.state
        occ = occupancy(self._initial_occ, st.entries, st.exits)
        now = utcnow()
        db.add(CrowdSnapshot(session_id=session_id, timestamp=now, people_in_frame=st.people_in_frame,
                             occupancy=occ, entries=st.entries, exits=st.exits, fps=round(st.fps, 2)))
        for tid, p in list(self.people.items()):
            if not p.dirty:
                continue
            if p.db_id is None:
                row = TrackedPerson(session_id=session_id, track_id=tid, label=p.label, first_seen=p.first_seen,
                                    last_seen=p.last_seen, frames_seen=p.frames)
                db.add(row)
                db.flush()
                p.db_id = row.id
            else:
                db.query(TrackedPerson).filter_by(id=p.db_id).update(
                    {"label": p.label, "last_seen": p.last_seen, "frames_seen": p.frames})
            p.dirty = False
        sess = db.get(MonitoringSession, session_id)
        if sess:
            sess.total_entries, sess.total_exits = st.entries, st.exits
            sess.unique_tracks, sess.peak_count, sess.frames_processed = len(self.people), st.peak, st.frames
        db.commit()
        self.live.append({"t": now, "people_in_frame": st.people_in_frame, "occupancy": occ,
                          "entries": st.entries, "exits": st.exits})
        for spec in self.alerts.evaluate(st.people_in_frame, occ, self.cfg):
            self._record_alert(db, spec, session_id)
        self._active_alerts_cache = alert_service.active_count(db)
        self.tripwire.prune(self._last_t, max_age_s=30)

    def _cleanup_upload(self):
        if self._upload_path and not get_settings().keep_uploads:
            try:
                os.remove(self._upload_path)
            except OSError:
                pass
        self._upload_path = None
