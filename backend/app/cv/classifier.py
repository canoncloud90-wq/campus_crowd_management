"""Pluggable person classifier.

YOLOv8 (COCO) only knows the class "person". It cannot know whether someone is
a student. So the default classifier labels everyone "unclassified".

To add a real classifier later (e.g. a model trained on a consented, labelled
uniform dataset), subclass `PersonClassifier`, implement `classify`, and
register it in `build_classifier`.

`UniformColorClassifier` is an OPTIONAL, EXPERIMENTAL heuristic that checks
whether the upper-body crop contains a configured HSV hue range. It produces
the labels "uniform_match" / "no_match". A colour match is only a hint about
clothing; it does not prove identity or student status.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from collections import Counter, deque

import cv2
import numpy as np


class PersonClassifier(ABC):
    name: str = "base"
    labels: tuple[str, ...] = ()

    @abstractmethod
    def classify(self, frame: np.ndarray, bbox: tuple[int, int, int, int]) -> tuple[str, float | None]:
        """Return (label, score) for the person inside bbox (x1, y1, x2, y2)."""


class NoClassifier(PersonClassifier):
    name = "none"
    labels = ("unclassified",)

    def classify(self, frame, bbox):
        return "unclassified", None


class UniformColorClassifier(PersonClassifier):
    name = "uniform_color"
    labels = ("uniform_match", "no_match", "unclassified")

    def __init__(self, hue_low: int = 90, hue_high: int = 130, min_ratio: float = 0.35,
                 min_sat: int = 50, min_val: int = 50):
        self.hue_low, self.hue_high, self.min_ratio = hue_low, hue_high, min_ratio
        self.min_sat, self.min_val = min_sat, min_val

    def torso(self, frame, bbox):
        x1, y1, x2, y2 = bbox
        w, h = x2 - x1, y2 - y1
        tx1, tx2 = int(x1 + 0.2 * w), int(x2 - 0.2 * w)
        ty1, ty2 = int(y1 + 0.18 * h), int(y1 + 0.5 * h)
        H, W = frame.shape[:2]
        tx1, tx2 = max(0, tx1), min(W, tx2)
        ty1, ty2 = max(0, ty1), min(H, ty2)
        if tx2 - tx1 < 4 or ty2 - ty1 < 4:
            return None
        return frame[ty1:ty2, tx1:tx2]

    def classify(self, frame, bbox):
        crop = self.torso(frame, bbox)
        if crop is None:
            return "unclassified", None
        hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
        mask = cv2.inRange(hsv, (self.hue_low, self.min_sat, self.min_val), (self.hue_high, 255, 255))
        ratio = float(mask.mean() / 255.0)
        return ("uniform_match" if ratio >= self.min_ratio else "no_match"), ratio


class LabelVoter:
    """Smooths per-frame labels per track with a majority vote over the last N frames."""

    def __init__(self, window: int = 15):
        self.window = window
        self._hist: dict[int, deque] = {}

    def add(self, track_id: int, label: str) -> str:
        h = self._hist.setdefault(track_id, deque(maxlen=self.window))
        h.append(label)
        return Counter(h).most_common(1)[0][0]

    def forget(self, track_id: int):
        self._hist.pop(track_id, None)


def build_classifier(settings) -> PersonClassifier:
    if getattr(settings, "classifier", "none") == "uniform_color":
        return UniformColorClassifier(settings.uniform_hue_low, settings.uniform_hue_high,
                                      settings.uniform_min_ratio)
    return NoClassifier()
