"""Virtual tripwire: turns per-frame track positions into entry/exit events.

How it works (viva summary)
---------------------------
* The line sits at `position` (0-1) of the frame width (vertical line) or height
  (horizontal line).
* For every track we compute which SIDE of the line its anchor point is on:
  -1 (before the line), +1 (after the line) or 0 (inside a dead-zone of
  `margin_px` pixels around the line). The dead-zone is hysteresis: a box that
  jitters on the line never flips side.
* A crossing happens only when a track's remembered side changes -1 → +1
  (positive direction) or +1 → -1 (negative direction).
* Duplicate prevention:
    1. Hysteresis margin  – jitter near the line is ignored.
    2. Side memory        – after an entry the track is on the "inside"; another
                            entry is impossible until it first goes back out.
    3. Cooldown           – a flip within `cooldown_s` of the previous counted
                            crossing is treated as noise and the remembered side
                            is NOT updated, so the bounce is never counted.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

Direction = Literal["entry", "exit"]


@dataclass
class _TrackState:
    side: int | None = None
    last_cross_t: float = -1e9
    last_seen_t: float = 0.0
    crossings: int = 0


@dataclass
class Tripwire:
    orientation: Literal["vertical", "horizontal"] = "vertical"
    position: float = 0.5
    entry_direction: Literal["positive", "negative"] = "positive"
    margin_px: int = 12
    cooldown_s: float = 2.0
    frame_w: int = 0
    frame_h: int = 0
    _tracks: dict[int, _TrackState] = field(default_factory=dict, repr=False)

    # ---- geometry -------------------------------------------------------
    def set_frame_size(self, w: int, h: int) -> None:
        self.frame_w, self.frame_h = w, h

    @property
    def line_coord(self) -> float:
        size = self.frame_w if self.orientation == "vertical" else self.frame_h
        return self.position * size

    def line_points(self) -> tuple[tuple[int, int], tuple[int, int]]:
        c = int(self.line_coord)
        if self.orientation == "vertical":
            return (c, 0), (c, self.frame_h)
        return (0, c), (self.frame_w, c)

    @staticmethod
    def anchor(bbox: tuple[float, float, float, float], orientation: str) -> tuple[float, float]:
        """Point of a box we follow: centre for vertical lines, feet for horizontal."""
        x1, y1, x2, y2 = bbox
        cx = (x1 + x2) / 2
        return (cx, (y1 + y2) / 2) if orientation == "vertical" else (cx, y2)

    def side_of(self, point: tuple[float, float]) -> int:
        v = point[0] if self.orientation == "vertical" else point[1]
        d = v - self.line_coord
        if d > self.margin_px:
            return 1
        if d < -self.margin_px:
            return -1
        return 0

    # ---- events ---------------------------------------------------------
    def update(self, track_id: int, point: tuple[float, float], t: float) -> Direction | None:
        st = self._tracks.setdefault(track_id, _TrackState())
        st.last_seen_t = t
        side = self.side_of(point)
        if side == 0:
            return None                      # inside dead-zone: keep remembered side
        prev = st.side
        if prev is None or prev == side:
            st.side = side
            return None
        # side flipped
        if t - st.last_cross_t < self.cooldown_s:
            return None                      # bounce: ignore and keep old side
        st.side = side
        st.last_cross_t = t
        st.crossings += 1
        moved_positive = prev == -1 and side == 1
        is_entry = moved_positive == (self.entry_direction == "positive")
        return "entry" if is_entry else "exit"

    def prune(self, now: float, max_age_s: float = 10.0) -> None:
        """Forget tracks not seen for a while (bounded memory)."""
        stale = [tid for tid, s in self._tracks.items() if now - s.last_seen_t > max_age_s]
        for tid in stale:
            del self._tracks[tid]

    def reset(self) -> None:
        self._tracks.clear()

    def reconfigure(self, **kw) -> None:
        """Apply new settings live. Changing the geometry resets side memory."""
        geometry_changed = any(
            k in kw and kw[k] != getattr(self, k) for k in ("orientation", "position")
        )
        for k, v in kw.items():
            if hasattr(self, k) and v is not None:
                setattr(self, k, v)
        if geometry_changed:
            self.reset()


# ---- occupancy helpers ----------------------------------------------------
def occupancy(initial: int, entries: int, exits: int) -> int:
    """People currently inside = initial + entries - exits (never negative)."""
    return max(0, initial + entries - exits)


def level(value: int, threshold: int, warning_ratio: float) -> str:
    """NORMAL below warning level, BUSY between warning and threshold, OVERCROWDED above."""
    if value > threshold:
        return "OVERCROWDED"
    if value >= max(1, int(round(threshold * warning_ratio))):
        return "BUSY"
    return "NORMAL"
