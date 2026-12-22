"""YOLOv8 person detection + ByteTrack multi-object tracking.

`model.track(..., persist=True, tracker="bytetrack.yaml")` runs YOLOv8 on the
frame and then ByteTrack associates the new boxes with existing tracks, giving
each person a temporary integer ID that stays the same while they remain
visible. IDs are per-session numbers, not identities.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

import numpy as np

log = logging.getLogger(__name__)

PERSON_CLASS = 0  # COCO class index for "person"


class ModelUnavailableError(RuntimeError):
    pass


@dataclass
class Track:
    track_id: int
    bbox: tuple[int, int, int, int]  # x1, y1, x2, y2 (pixels)
    conf: float


class BaseTracker:
    """Interface so tests can inject a scripted tracker instead of YOLO."""

    def track(self, frame: np.ndarray, conf: float, imgsz: int) -> list[Track]:
        raise NotImplementedError

    def reset(self) -> None:
        pass


def model_file_status(weights: str) -> tuple[bool, str | None]:
    p = Path(weights)
    if p.exists():
        return True, None
    return False, f"Model weights not found at {weights}. Run: python scripts/download_model.py"


class YoloByteTracker(BaseTracker):
    def __init__(self, weights: str, device: str = "cpu", tracker_cfg: str = "bytetrack.yaml"):
        ok, msg = model_file_status(weights)
        if not ok:
            raise ModelUnavailableError(msg)
        try:
            from ultralytics import YOLO
        except ImportError as e:  # pragma: no cover
            raise ModelUnavailableError("ultralytics is not installed: pip install -r requirements.txt") from e
        try:
            self.model = YOLO(weights)
        except Exception as e:  # corrupt file etc.
            raise ModelUnavailableError(f"Could not load YOLO weights '{weights}': {e}") from e
        self.device = device
        self.tracker_cfg = tracker_cfg

    def track(self, frame, conf, imgsz):
        res = self.model.track(
            frame, persist=True, classes=[PERSON_CLASS], conf=conf, imgsz=imgsz,
            tracker=self.tracker_cfg, device=self.device, verbose=False,
        )[0]
        boxes = res.boxes
        if boxes is None or boxes.id is None:
            return []  # detections without a confirmed track yet
        xyxy = boxes.xyxy.cpu().numpy().astype(int)
        ids = boxes.id.cpu().numpy().astype(int)
        confs = boxes.conf.cpu().numpy()
        return [Track(int(i), tuple(int(v) for v in b), float(c)) for b, i, c in zip(xyxy, ids, confs)]

    def reset(self):
        pred = getattr(self.model, "predictor", None)
        for t in getattr(pred, "trackers", []) or []:
            t.reset()
