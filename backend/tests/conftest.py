"""Test fixtures: isolated SQLite DB per test, auth on, and a scripted fake tracker
so the full monitoring pipeline can be exercised without YOLO weights."""
import os
import tempfile

import cv2
import numpy as np
import pytest

_tmp = tempfile.mkdtemp(prefix="ccms-test-")
os.environ.setdefault("DATABASE_URL", f"sqlite:///{_tmp}/test.db")
os.environ.setdefault("UPLOAD_DIR", f"{_tmp}/uploads")
os.environ.setdefault("YOLO_WEIGHTS", f"{_tmp}/missing-yolov8n.pt")   # forces "model unavailable" unless faked

from fastapi.testclient import TestClient  # noqa: E402

from app import database, state  # noqa: E402
from app.cv.detector import BaseTracker, Track  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture()
def db_url(tmp_path):
    url = f"sqlite:///{tmp_path}/t.db"
    database.configure_engine(url)
    database.init_db()
    yield url


@pytest.fixture()
def client(db_url):
    with TestClient(app) as c:
        yield c
    state.monitor.stop()


@pytest.fixture()
def auth(client):
    r = client.post("/api/auth/login", json={"username": "admin", "password": "admin123"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


class ScriptedTracker(BaseTracker):
    """Returns pre-scripted boxes per frame: script[i] = list[Track]."""

    def __init__(self, script):
        self.script = script
        self.i = 0

    def track(self, frame, conf, imgsz):
        out = self.script[self.i] if self.i < len(self.script) else []
        self.i += 1
        return out


def walk_script(n_frames=60, w=640, people=((1, "lr"), (2, "rl"))):
    """People walking across a 640px frame. 'lr' = left→right (entry), 'rl' = right→left (exit)."""
    frames = []
    for f in range(n_frames):
        row = []
        for tid, d in people:
            x = 20 + (w - 100) * f / (n_frames - 1)
            if d == "rl":
                x = w - 80 - (x - 20)
            row.append(Track(tid, (int(x), 100, int(x) + 60, 300), 0.9))
        frames.append(row)
    return frames


@pytest.fixture()
def sample_video(tmp_path):
    """A real (tiny) mp4 file so the upload + OpenCV path is exercised."""
    p = tmp_path / "walk.mp4"
    vw = cv2.VideoWriter(str(p), cv2.VideoWriter_fourcc(*"mp4v"), 25, (640, 360))
    for i in range(60):
        img = np.full((360, 640, 3), 40, np.uint8)
        cv2.rectangle(img, (20 + i * 9, 100), (80 + i * 9, 300), (200, 200, 200), -1)
        vw.write(img)
    vw.release()
    return p
