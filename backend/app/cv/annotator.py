"""Draws bounding boxes, track IDs, labels and the tripwire on a frame."""
import cv2
import numpy as np

# BGR colours
COLORS = {
    "unclassified": (230, 200, 0),    # cyan
    "uniform_match": (255, 140, 30),  # blue
    "no_match": (60, 60, 235),        # red
}
TRIPWIRE = (238, 211, 34)
TEXT_BG = (24, 18, 15)

LABEL_TEXT = {"unclassified": "Unclassified", "uniform_match": "Uniform match", "no_match": "No match"}


def draw(frame: np.ndarray, tracks, labels: dict[int, str], tripwire, hud: dict, flash: bool = False) -> np.ndarray:
    out = frame
    p1, p2 = tripwire.line_points()
    cv2.line(out, p1, p2, (255, 255, 255) if flash else TRIPWIRE, 3 if flash else 2, cv2.LINE_AA)
    cv2.putText(out, "TRIPWIRE", (p1[0] + 6, p1[1] + 18) if tripwire.orientation == "vertical" else (8, p1[1] - 8),
                cv2.FONT_HERSHEY_SIMPLEX, 0.5, TRIPWIRE, 1, cv2.LINE_AA)

    for t in tracks:
        label = labels.get(t.track_id, "unclassified")
        color = COLORS.get(label, COLORS["unclassified"])
        x1, y1, x2, y2 = t.bbox
        cv2.rectangle(out, (x1, y1), (x2, y2), color, 2)
        text = f"ID {t.track_id}" if label == "unclassified" else f"ID {t.track_id} | {LABEL_TEXT.get(label, label)}"
        (tw, th), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
        ty = max(th + 6, y1)
        cv2.rectangle(out, (x1, ty - th - 6), (x1 + tw + 6, ty), color, -1)
        cv2.putText(out, text, (x1 + 3, ty - 4), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (15, 15, 15), 1, cv2.LINE_AA)

    # HUD (top-left)
    lines = [f"In frame: {hud.get('people', 0)}", f"Entries: {hud.get('entries', 0)}  Exits: {hud.get('exits', 0)}",
             f"Occupancy: {hud.get('occupancy', 0)}"]
    y = 10
    for ln in lines:
        (tw, th), _ = cv2.getTextSize(ln, cv2.FONT_HERSHEY_SIMPLEX, 0.55, 1)
        cv2.rectangle(out, (8, y), (16 + tw, y + th + 10), TEXT_BG, -1)
        cv2.putText(out, ln, (12, y + th + 4), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (240, 240, 240), 1, cv2.LINE_AA)
        y += th + 14
    return out


def placeholder(text: str, w: int = 960, h: int = 540) -> np.ndarray:
    img = np.zeros((h, w, 3), np.uint8)
    img[:] = (30, 20, 12)
    (tw, _), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, 0.8, 2)
    cv2.putText(img, text, ((w - tw) // 2, h // 2), cv2.FONT_HERSHEY_SIMPLEX, 0.8, TRIPWIRE, 2, cv2.LINE_AA)
    return img
