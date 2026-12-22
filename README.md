# Campus Crowd Management System

Real-time people counting for campus entrances, labs and event halls. A camera
or recorded video is processed by **YOLOv8** (person detection) and
**ByteTrack** (multi-object tracking); a configurable **virtual tripwire**
turns tracks into entry/exit events. Everything is stored in **SQLite** and
pushed to a **React** dashboard over **WebSockets**.

Team: Satyam Mishra, Shivansh, Samridhi Singh, Saumya Pandey

```
Webcam / video file
      │  OpenCV VideoCapture
      ▼
YOLOv8n (class "person")  ──►  ByteTrack (temporary IDs)  ──►  Classifier (default: Unclassified)
      │                                                            │
      ▼                                                            ▼
Tripwire (side test + dead zone + cooldown) ──► entry / exit events
      │
      ├──► SQLite (sessions, tracked IDs, crossings, snapshots, alerts, settings, users)
      ├──► MJPEG stream  /api/monitoring/stream   (annotated frames)
      └──► WebSocket     /ws/live                 (metrics, crossings, alerts, status)
                                │
                                ▼
                 React dashboard (Vite + Tailwind + Recharts)
```

## What it does and does not do

* Detects and tracks **people**. YOLOv8 trained on COCO only knows "person".
* It **does not** know whether someone is a student. Everyone is shown as
  **Unclassified** unless you switch on the optional *uniform colour* heuristic
  in Settings, which only reports whether the upper body contains a chosen
  colour ("Uniform match" / "No match"). A colour match does not prove
  identity or student status. A real classifier can be plugged in by
  subclassing `PersonClassifier` in `backend/app/cv/classifier.py`.
* Tracking IDs are **temporary per-session numbers**, not identities. They
  restart every session.
* Uploaded videos are **deleted after processing** (set `KEEP_UPLOADS=true` to keep them).
  No raw video is written to the database.

## Project structure

```
campus-crowd/
├── backend/
│   ├── app/
│   │   ├── main.py              FastAPI app, CORS, startup (create tables, admin, settings)
│   │   ├── config.py            settings from .env
│   │   ├── database.py          SQLAlchemy engine/session (SQLite, WAL mode)
│   │   ├── models.py            tables
│   │   ├── schemas.py           Pydantic request/response contract
│   │   ├── state.py             process-wide MonitorManager
│   │   ├── api/
│   │   │   ├── routes_core.py        health, auth, dashboard stats, settings
│   │   │   ├── routes_monitoring.py  upload, start/stop, sessions, MJPEG stream
│   │   │   └── routes_data.py        logs, alerts, analytics, CSV export
│   │   ├── services/
│   │   │   ├── monitor.py            background CV worker (the pipeline)
│   │   │   ├── alert_service.py      threshold rules + persistence
│   │   │   ├── settings_service.py
│   │   │   └── auth_service.py       bcrypt + JWT
│   │   ├── cv/
│   │   │   ├── detector.py           YOLOv8 + ByteTrack wrapper
│   │   │   ├── tripwire.py           crossing logic, occupancy, levels
│   │   │   ├── classifier.py         pluggable classifier interface
│   │   │   └── annotator.py          boxes, IDs, tripwire, HUD
│   │   └── ws/
│   │       ├── manager.py            WebSocket hub (thread-safe publish)
│   │       └── routes.py             /ws/live
│   ├── scripts/
│   │   ├── download_model.py         fetch yolov8n.pt
│   │   ├── init_db.py                create tables manually
│   │   └── integration_check.py      end-to-end check against a running server
│   ├── tests/                        pytest suite
│   ├── models/                       YOLO weights go here
│   ├── requirements.txt
│   └── .env.example
├── frontend/
│   ├── src/
│   │   ├── main.jsx, App.jsx         entry + routing + protected routes
│   │   ├── api/client.js             axios instance + every endpoint
│   │   ├── hooks/useLive.jsx         shared WebSocket (auto-reconnect)
│   │   ├── hooks/useAsync.js         loading / error state for REST calls
│   │   ├── components/               Layout, LiveFeed, SourceControl, LiveChart, ui
│   │   ├── pages/                    Login, Dashboard, LiveMonitoring, Logs, Analytics, Alerts, Settings
│   │   └── utils/format.js
│   ├── package.json
│   └── .env.example
└── README.md
```

## Requirements

* Python 3.10 – 3.13
* Node.js 18+ and npm
* ~2.5 GB free disk (PyTorch). A GPU is optional; `yolov8n` runs at about
  15 fps on a 2-core CPU at 640 px.

## Setup

### 1. Backend

Windows (PowerShell):

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install --upgrade pip
pip install -r requirements.txt
copy .env.example .env
python scripts\download_model.py
python scripts\init_db.py
uvicorn app.main:app --reload --port 8000
```

macOS / Linux:

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
cp .env.example .env
python scripts/download_model.py
python scripts/init_db.py
uvicorn app.main:app --reload --port 8000
```

CPU-only PyTorch is much smaller. To use it, install it **before** the requirements:

```bash
pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu
pip install -r requirements.txt
```

Open http://localhost:8000/docs for the interactive API docs.

Edit `backend/.env` before a real deployment: change `ADMIN_PASSWORD` and set a
long random `JWT_SECRET`. The admin account is created on first start.

### 2. Frontend

```bash
cd frontend
npm install
cp .env.example .env          # Windows: copy .env.example .env
npm run dev
```

Open http://localhost:5173 and sign in (`admin` / `admin123` by default).

## Demo

1. Start backend and frontend as above.
2. Sign in, go to **Live monitoring**.
3. Choose **Video file**, pick any MP4 with people walking (a phone video of a
   corridor works well), press **Start monitoring**.
   Or choose **Webcam**, index `0`, and walk across the camera.
4. In **Settings** set the tripwire orientation so people cross it:
   *vertical* if they walk left/right, *horizontal* if they walk towards/away
   from the camera. Changes apply to the running session immediately.
5. Watch counters, the 60-second chart, crossings and alerts update live.
   Set **Crowd threshold** low (e.g. 3) to see an alert fire.
6. Press **Stop monitoring**. The camera is released and the session is saved.
   Review it under **Entry / exit logs** and **Analytics**; export CSV.

Sample crowd clip used during development:
<https://github.com/ultralytics/assets/releases/download/v0.0.0/solutions_ci_demo.mp4>
(top-down view, use a horizontal tripwire).

A scripted end-to-end check (needs the server running):

```bash
cd backend
python scripts/integration_check.py path/to/video.mp4 horizontal
```

## Tests

```bash
cd backend
pytest
```

The suite uses a temporary database and a scripted fake tracker, so it runs
without model weights or a camera.

## API

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/health` | DB + model status |
| POST | `/api/auth/login` | `{username, password}` → JWT |
| GET | `/api/auth/me` | current user |
| GET | `/api/stats/dashboard` | live metrics (same shape as WS `metrics`) |
| POST | `/api/uploads` | multipart video upload → `upload_id` |
| POST | `/api/monitoring/start` | `{source_type: "webcam"\|"file", camera_index, upload_id}` |
| POST | `/api/monitoring/stop` | stop and release resources |
| GET | `/api/monitoring/status` | live metrics |
| GET | `/api/monitoring/sessions` | session history |
| GET | `/api/monitoring/stream?token=` | MJPEG annotated video |
| GET | `/api/logs` | filters: `session_id, direction, track_id, label, q, start, end, limit, offset` |
| GET | `/api/logs/export?token=` | CSV |
| GET | `/api/alerts` | `status=all\|active\|acknowledged`, `type`, `session_id` |
| POST | `/api/alerts/{id}/acknowledge` | acknowledge one |
| POST | `/api/alerts/acknowledge-all` | acknowledge all |
| GET | `/api/alerts/export?token=` | CSV |
| GET | `/api/analytics/live?seconds=60` | per-second points |
| GET | `/api/analytics/history` | `session_id`, `bucket=second\|minute\|hour`, `hours` |
| GET | `/api/analytics/summary` | totals, hourly entries/exits, per-session |
| GET/PUT | `/api/settings` | thresholds, tripwire, detection, classifier |
| WS | `/ws/live?token=` | `{type: hello\|metrics\|status\|crossing\|alert\|pong, data}` |

## How the tripwire avoids double counting

1. **Dead zone** (`tripwire_margin_px`): a box whose anchor point is within N
   pixels of the line keeps its previous side, so jitter never flips it.
2. **Side memory**: after an entry the track is on the inside; a second entry
   is impossible until it first crosses back out (which is an exit).
3. **Cooldown** (`crossing_cooldown_s`): a flip within N seconds of the last
   counted crossing is treated as noise and ignored.

Occupancy = `initial_occupancy + entries − exits` (never below 0).
Levels: *Normal* below `warning_ratio × limit`, *Busy* up to the limit,
*Overcrowded* above it. Alerts fire once on crossing the limit and re-arm only
after the value drops below the warning level.

## Common errors

| Symptom | Fix |
|---|---|
| Health shows "Model weights not found" / start returns 503 | `python scripts/download_model.py` from `backend/`; check `YOLO_WEIGHTS` in `.env` |
| "Cannot open webcam #0" | Close other apps using the camera; try index 1; on macOS allow camera access for the terminal; the camera must be on the backend machine |
| Dashboard says "Can't reach the backend" | Start uvicorn on port 8000, or set `VITE_API_URL` in `frontend/.env` and restart `npm run dev` |
| CORS error in browser console | Add your frontend URL to `CORS_ORIGINS` in `backend/.env` |
| "Live updates are disconnected" banner | Backend restarted or token expired; it reconnects automatically, sign in again if needed |
| Upload rejected "not a readable video" | Re-encode to H.264 MP4 (e.g. `ffmpeg -i in.mov -c:v libx264 out.mp4`) |
| Counts are 0 although people are boxed | Tripwire orientation doesn't match walking direction, or people never cross the line; move it in Settings |
| Very slow / low fps | Set *Inference size* to 320 and *Skip frames* to 1; use `YOLO_DEVICE=0` with an NVIDIA GPU |
| `ModuleNotFoundError: lap` when tracking | `pip install lap` |
| `bcrypt` / `PyJWT` import errors | Activate the venv before running uvicorn |

## Known limitations

* Accuracy depends on camera angle. Dense, occluded groups are under-detected
  by the nano model; `yolov8s.pt` is more accurate but slower.
* ByteTrack IDs can switch or fragment when people overlap, so "Tracked IDs"
  over-counts unique people. Entry/exit counts are more reliable than unique ID
  counts because a crossing needs a track to persist on both sides of the line.
* One video source at a time.
