"""End-to-end check against a RUNNING backend (real YOLOv8 + ByteTrack, real SQLite, real WebSocket).

    uvicorn app.main:app --port 8000        # in one terminal
    python scripts/integration_check.py path/to/video.mp4   # in another

It does exactly what the React app does: login, upload, start, listen on
/ws/live, read the MJPEG stream, then checks logs, alerts and analytics.
"""
import asyncio
import json
import sys
import time

import httpx
import websockets

BASE = "http://localhost:8000"


def grab_frame(tok):
    with httpx.stream("GET", f"{BASE}/api/monitoring/stream?token={tok}", timeout=30) as s:
        buf = b""
        for chunk in s.iter_bytes():
            buf += chunk
            a, b = buf.find(b"\xff\xd8"), buf.find(b"\xff\xd9")
            if a != -1 and b > a:
                open("stream_frame.jpg", "wb").write(buf[a:b + 2])
                return


async def main(video: str, orientation: str = "horizontal"):
    c = httpx.Client(base_url=BASE, timeout=60)
    tok = c.post("/api/auth/login", json={"username": "admin", "password": "admin123"}).json()["access_token"]
    H = {"Authorization": f"Bearer {tok}"}
    print("health:", c.get("/api/health").json())
    c.put("/api/settings", headers=H, json={"tripwire_orientation": orientation, "tripwire_position": 0.5,
                                            "realtime_playback": False, "crowd_threshold": 15,
                                            "classifier": "none"}).raise_for_status()
    with open(video, "rb") as f:
        up = c.post("/api/uploads", headers=H, files={"file": (video.split("/")[-1], f, "video/mp4")})
    up.raise_for_status()
    up = up.json()
    print("upload:", up)

    msgs = {"metrics": 0, "crossing": 0, "alert": 0, "status": 0, "hello": 0}
    last = {}
    async with websockets.connect(f"ws://localhost:8000/ws/live?token={tok}") as ws:
        await ws.recv()
        msgs["hello"] += 1
        t0 = time.time()
        sess = c.post("/api/monitoring/start", headers=H, json={"source_type": "file", "upload_id": up["upload_id"]})
        print("start:", sess.status_code, sess.json()["id"], sess.json()["status"])
        # grab one MJPEG frame (in a thread so the WebSocket keeps being read)
        await asyncio.to_thread(grab_frame, tok)
        while True:
            m = json.loads(await asyncio.wait_for(ws.recv(), timeout=120))
            msgs[m["type"]] = msgs.get(m["type"], 0) + 1
            if m["type"] in ("metrics", "status"):
                last = m["data"]
                if m["type"] == "status" and not last["monitoring"]:
                    break
    dt = time.time() - t0
    print(f"ws messages: {msgs}  processing time {dt:.1f}s")
    print("final metrics:", {k: last[k] for k in ("status", "entries", "exits", "occupancy", "unique_tracked",
                                                  "peak_count", "frames_processed", "label_counts")})
    sid = sess.json()["id"]
    logs = c.get("/api/logs", headers=H, params={"session_id": sid, "limit": 5}).json()
    print("logs total:", logs["total"], "sample:", logs["items"][:2])
    assert logs["total"] == last["entries"] + last["exits"], "DB log count must equal live counters"
    print("alerts:", [(a["type"], a["message"]) for a in c.get("/api/alerts", headers=H, params={"session_id": sid}).json()["items"]])
    hist = c.get("/api/analytics/history", headers=H, params={"session_id": sid, "bucket": "second"}).json()
    print("history points:", len(hist))
    print("summary:", {k: v for k, v in c.get("/api/analytics/summary", headers=H).json().items() if k not in ("hourly", "sessions")})
    print("csv lines:", c.get("/api/logs/export", params={"session_id": sid, "token": tok}).text.count("\n"))
    print("session:", c.get("/api/monitoring/sessions", headers=H).json()[0])


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1], *(sys.argv[2:3])))
