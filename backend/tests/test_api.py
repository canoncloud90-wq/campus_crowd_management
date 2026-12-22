import time
from datetime import timedelta

from app import database, state
from app.models import Alert, CrossingEvent, MonitoringSession, utcnow
from tests.conftest import ScriptedTracker, walk_script


# ---------------- health / auth / errors ----------------
def test_health_reports_missing_model(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    body = r.json()
    assert body["database"] is True
    assert body["model_available"] is False and body["status"] == "degraded"
    assert "download_model" in body["model_error"]


def test_protected_routes_need_token(client):
    assert client.get("/api/stats/dashboard").status_code == 401
    assert client.get("/api/logs").status_code == 401
    assert client.get("/api/stats/dashboard", headers={"Authorization": "Bearer junk"}).status_code == 401


def test_bad_login(client):
    assert client.post("/api/auth/login", json={"username": "admin", "password": "nope"}).status_code == 401
    assert client.post("/api/auth/login", json={"username": ""}).status_code == 422


def test_me_and_dashboard_idle(client, auth):
    assert client.get("/api/auth/me", headers=auth).json()["username"] == "admin"
    d = client.get("/api/stats/dashboard", headers=auth).json()
    assert d["monitoring"] is False and d["status"] == "idle" and d["entries"] == 0


# ---------------- settings ----------------
def test_settings_roundtrip_and_validation(client, auth):
    s = client.get("/api/settings", headers=auth).json()
    assert s["crowd_threshold"] == 10
    r = client.put("/api/settings", headers=auth, json={"crowd_threshold": 3, "tripwire_position": 0.3})
    assert r.status_code == 200 and r.json()["crowd_threshold"] == 3
    assert client.get("/api/settings", headers=auth).json()["tripwire_position"] == 0.3
    assert client.put("/api/settings", headers=auth, json={"tripwire_position": 2}).status_code == 422
    assert client.put("/api/settings", headers=auth, json={"classifier": "magic"}).status_code == 422
    assert client.put("/api/settings", headers=auth, json={"uniform_hue_low": 150}).status_code == 422  # > high


# ---------------- monitoring error handling ----------------
def test_start_without_model_returns_503_and_alert(client, auth, sample_video):
    up = client.post("/api/uploads", headers=auth, files={"file": ("walk.mp4", sample_video.read_bytes(), "video/mp4")})
    assert up.status_code == 201, up.text
    r = client.post("/api/monitoring/start", headers=auth, json={"source_type": "file", "upload_id": up.json()["upload_id"]})
    assert r.status_code == 503
    alerts = client.get("/api/alerts?status=active", headers=auth).json()
    assert alerts["items"][0]["type"] == "model_error"


def test_invalid_uploads(client, auth, tmp_path):
    assert client.post("/api/uploads", headers=auth, files={"file": ("x.txt", b"hi", "text/plain")}).status_code == 400
    assert client.post("/api/uploads", headers=auth, files={"file": ("x.mp4", b"not a video", "video/mp4")}).status_code == 400
    assert client.post("/api/uploads", headers=auth, files={"file": ("x.mp4", b"", "video/mp4")}).status_code == 400


def test_start_validation(client, auth):
    assert client.post("/api/monitoring/start", headers=auth, json={"source_type": "file"}).status_code == 422
    assert client.post("/api/monitoring/start", headers=auth, json={"source_type": "dvd"}).status_code == 422
    assert client.post("/api/monitoring/start", headers=auth,
                       json={"source_type": "file", "upload_id": "../../etc/passwd"}).status_code == 404


def test_webcam_unavailable_is_graceful(client, auth, monkeypatch):
    monkeypatch.setattr(state.monitor, "tracker_factory", lambda: ScriptedTracker([]))
    r = client.post("/api/monitoring/start", headers=auth, json={"source_type": "webcam", "camera_index": 9})
    assert r.status_code == 400 and "webcam" in r.json()["detail"].lower()
    assert any(a["type"] == "camera_error" for a in client.get("/api/alerts", headers=auth).json()["items"])
    assert client.post("/api/monitoring/stop", headers=auth).json()["stopped"] is False


# ---------------- full pipeline with scripted tracker ----------------
def _wait_done(client, auth, timeout=20):
    t0 = time.time()
    while time.time() - t0 < timeout:
        d = client.get("/api/monitoring/status", headers=auth).json()
        if not d["monitoring"]:
            return d
        time.sleep(0.1)
    raise AssertionError("monitoring did not finish")


def test_end_to_end_file_pipeline(client, auth, sample_video, monkeypatch):
    client.put("/api/settings", headers=auth, json={"realtime_playback": False, "crowd_threshold": 1,
                                                   "crossing_cooldown_s": 0.5})
    monkeypatch.setattr(state.monitor, "tracker_factory", lambda: ScriptedTracker(walk_script(60)))
    up = client.post("/api/uploads", headers=auth, files={"file": ("walk.mp4", sample_video.read_bytes(), "video/mp4")}).json()
    r = client.post("/api/monitoring/start", headers=auth, json={"source_type": "file", "upload_id": up["upload_id"]})
    assert r.status_code == 201, r.text
    sid = r.json()["id"]
    # second start while running → 409 (may already be finished on fast machines, so tolerate 201/409)
    final = _wait_done(client, auth)
    assert final["status"] == "completed"
    assert final["entries"] == 1 and final["exits"] == 1 and final["occupancy"] == 0
    assert final["unique_tracked"] == 2 and final["label_counts"] == {"unclassified": 2}

    # persisted logs + filters
    logs = client.get(f"/api/logs?session_id={sid}", headers=auth).json()
    assert logs["total"] == 2
    assert client.get("/api/logs?direction=entry", headers=auth).json()["items"][0]["track_id"] == 1
    assert client.get("/api/logs?q=exit", headers=auth).json()["total"] == 1
    assert client.get("/api/logs?q=2", headers=auth).json()["items"][0]["direction"] == "exit"
    assert client.get(f"/api/logs?q=s{sid}", headers=auth).json()["total"] == 2
    assert client.get("/api/logs?q=hello", headers=auth).status_code == 400
    csv = client.get(f"/api/logs/export?token={auth['Authorization'][7:]}")
    assert csv.status_code == 200 and csv.text.count("\n") == 3 and "direction" in csv.text

    # session + crowd alert (2 people > threshold 1) + completion alert
    sess = client.get("/api/monitoring/sessions", headers=auth).json()[0]
    assert sess["status"] == "completed" and sess["total_entries"] == 1 and sess["unique_tracks"] == 2
    types = {a["type"] for a in client.get("/api/alerts", headers=auth).json()["items"]}
    assert {"crowd_threshold", "source_ended"} <= types

    # analytics
    assert client.get(f"/api/analytics/history?session_id={sid}&bucket=second", headers=auth).status_code == 200
    summ = client.get("/api/analytics/summary", headers=auth).json()
    assert summ["total_entries"] == 1 and summ["total_exits"] == 1 and summ["total_sessions"] == 1
    assert isinstance(client.get("/api/analytics/live", headers=auth).json(), list)

    # upload deleted after processing (keep_uploads=false)
    assert client.post("/api/monitoring/start", headers=auth,
                       json={"source_type": "file", "upload_id": up["upload_id"]}).status_code == 404


def test_stop_releases_and_marks_session(client, auth, sample_video, monkeypatch):
    client.put("/api/settings", headers=auth, json={"realtime_playback": True})
    monkeypatch.setattr(state.monitor, "tracker_factory", lambda: ScriptedTracker(walk_script(60)))
    up = client.post("/api/uploads", headers=auth, files={"file": ("walk.mp4", sample_video.read_bytes(), "video/mp4")}).json()
    sid = client.post("/api/monitoring/start", headers=auth, json={"source_type": "file", "upload_id": up["upload_id"]}).json()["id"]
    dup = client.post("/api/monitoring/start", headers=auth, json={"source_type": "webcam"})
    assert dup.status_code == 409
    r = client.post("/api/monitoring/stop", headers=auth).json()
    assert r["stopped"] is True and r["session"]["id"] == sid
    assert r["session"]["status"] == "stopped" and r["session"]["ended_at"]
    assert state.monitor.running is False


# ---------------- alerts acknowledge ----------------
def test_alert_acknowledge(client, auth):
    db = database.SessionLocal()
    db.add_all([Alert(type="crowd_threshold", severity="warning", message="a"),
                Alert(type="camera_error", severity="critical", message="b")])
    db.commit(); db.close()
    items = client.get("/api/alerts?status=active", headers=auth).json()["items"]
    assert len(items) == 2
    r = client.post(f"/api/alerts/{items[0]['id']}/acknowledge", headers=auth).json()
    assert r["acknowledged"] is True and r["acknowledged_by"] == "admin"
    assert client.get("/api/alerts?status=active", headers=auth).json()["total"] == 1
    assert client.get("/api/stats/dashboard", headers=auth).json()["active_alerts"] == 1
    assert client.post("/api/alerts/acknowledge-all", headers=auth).json()["acknowledged"] == 1
    assert client.post("/api/alerts/9999/acknowledge", headers=auth).status_code == 404
    assert client.get("/api/alerts?type=camera_error", headers=auth).json()["total"] == 1


# ---------------- persistence ----------------
def test_data_persists_across_restart(client, auth, db_url):
    db = database.SessionLocal()
    s = MonitoringSession(source_type="file", source_name="x.mp4", status="running")
    db.add(s); db.commit()
    db.add(CrossingEvent(session_id=s.id, track_id=4, direction="entry", timestamp=utcnow() - timedelta(minutes=1)))
    db.commit(); sid = s.id; db.close()
    client.put("/api/settings", headers=auth, json={"crowd_threshold": 42})

    # simulate a restart: brand-new engine on the same file + lifespan bootstrap
    database.configure_engine(db_url)
    from app.main import bootstrap
    bootstrap()
    db = database.SessionLocal()
    s2 = db.get(MonitoringSession, sid)
    assert s2.status == "stopped" and s2.error_message == "Backend restarted"   # interrupted session repaired
    assert db.query(CrossingEvent).filter_by(session_id=sid).count() == 1
    db.close()
    assert client.get("/api/settings", headers=auth).json()["crowd_threshold"] == 42


def test_websocket_requires_token_and_sends_hello(client, auth):
    import pytest
    from starlette.websockets import WebSocketDisconnect
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("/ws/live") as ws:
            ws.receive_json()
    token = auth["Authorization"][7:]
    with client.websocket_connect(f"/ws/live?token={token}") as ws:
        hello = ws.receive_json()
        assert hello["type"] == "hello" and "entries" in hello["data"]
        ws.send_text("ping")
        assert ws.receive_json() == {"type": "pong"}


def test_final_status_message_says_not_monitoring(client, auth, sample_video, monkeypatch):
    """Regression: the worker's last WebSocket 'status' message must report monitoring=False."""
    sent = []
    client.put("/api/settings", headers=auth, json={"realtime_playback": False})
    monkeypatch.setattr(state.monitor, "tracker_factory", lambda: ScriptedTracker(walk_script(60)))
    monkeypatch.setattr(state.monitor, "publish", sent.append)
    up = client.post("/api/uploads", headers=auth, files={"file": ("walk.mp4", sample_video.read_bytes(), "video/mp4")}).json()
    client.post("/api/monitoring/start", headers=auth, json={"source_type": "file", "upload_id": up["upload_id"]})
    _wait_done(client, auth)
    statuses = [m for m in sent if m["type"] == "status"]
    assert statuses[0]["data"]["monitoring"] is True
    assert statuses[-1]["data"]["monitoring"] is False and statuses[-1]["data"]["status"] == "completed"
    assert any(m["type"] == "crossing" for m in sent) and any(m["type"] == "metrics" for m in sent)
