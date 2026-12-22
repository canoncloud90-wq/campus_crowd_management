"""Start/stop monitoring, uploads, MJPEG live stream, sessions."""
import asyncio
import os
import uuid
from pathlib import Path

import cv2
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app import state
from app.config import get_settings
from app.cv import annotator
from app.cv.detector import ModelUnavailableError
from app.database import get_db
from app.models import MonitoringSession, User
from app.schemas import SessionOut, StartMonitoringRequest, UploadOut
from app.services.auth_service import current_user, current_user_query
from app.services.monitor import AlreadyRunningError, SourceError

router = APIRouter(prefix="/api", tags=["monitoring"])

ALLOWED_EXT = {".mp4", ".avi", ".mov", ".mkv", ".webm", ".m4v"}


def _upload_path(upload_id: str) -> Path | None:
    if not upload_id or not all(c.isalnum() or c in "-_." for c in upload_id) or ".." in upload_id:
        return None
    p = Path(get_settings().upload_dir) / upload_id
    return p if p.exists() else None


@router.post("/uploads", response_model=UploadOut, status_code=201)
async def upload_video(file: UploadFile = File(...), _: User = Depends(current_user)):
    s = get_settings()
    ext = Path(file.filename or "").suffix.lower()
    if ext not in ALLOWED_EXT:
        raise HTTPException(400, f"Unsupported file type '{ext or 'none'}'. Allowed: {', '.join(sorted(ALLOWED_EXT))}")
    os.makedirs(s.upload_dir, exist_ok=True)
    upload_id = f"{uuid.uuid4().hex}{ext}"
    dest = Path(s.upload_dir) / upload_id
    limit = s.max_upload_mb * 1024 * 1024
    size = 0
    with open(dest, "wb") as out:
        while chunk := await file.read(1024 * 1024):
            size += len(chunk)
            if size > limit:
                out.close()
                dest.unlink(missing_ok=True)
                raise HTTPException(413, f"File larger than {s.max_upload_mb} MB")
            out.write(chunk)
    if size == 0:
        dest.unlink(missing_ok=True)
        raise HTTPException(400, "Uploaded file is empty")
    cap = cv2.VideoCapture(str(dest))
    ok, frame = cap.read() if cap.isOpened() else (False, None)
    if not ok:
        cap.release()
        dest.unlink(missing_ok=True)
        raise HTTPException(400, "File is not a readable video (corrupt or unsupported codec)")
    fps = cap.get(cv2.CAP_PROP_FPS) or 0.0
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    h, w = frame.shape[:2]
    cap.release()
    return UploadOut(upload_id=upload_id, filename=file.filename, size_bytes=size, fps=round(fps, 2),
                     frame_count=n, duration_s=round(n / fps, 1) if fps else 0.0, width=w, height=h)


@router.post("/monitoring/start", response_model=SessionOut, status_code=201)
def start(body: StartMonitoringRequest, _: User = Depends(current_user)):
    path = None
    name = None
    if body.source_type == "file":
        p = _upload_path(body.upload_id)
        if p is None:
            raise HTTPException(404, "Upload not found. Upload the video again.")
        path, name = str(p), body.upload_id
    try:
        return state.monitor.start(body.source_type, body.camera_index, path, name)
    except AlreadyRunningError as e:
        raise HTTPException(409, str(e))
    except ModelUnavailableError as e:
        raise HTTPException(503, str(e))
    except SourceError as e:
        raise HTTPException(400, str(e))


@router.post("/monitoring/stop")
def stop(db: Session = Depends(get_db), _: User = Depends(current_user)):
    sid = state.monitor.stop()
    if sid is None:
        return {"stopped": False, "message": "Monitoring was not running", "session": None}
    sess = db.get(MonitoringSession, sid)
    return {"stopped": True, "message": "Monitoring stopped and resources released",
            "session": SessionOut.model_validate(sess).model_dump() if sess else None}


@router.get("/monitoring/status")
def status(_: User = Depends(current_user)):
    return state.monitor.metrics()


@router.get("/monitoring/sessions", response_model=list[SessionOut])
def sessions(limit: int = Query(50, ge=1, le=500), db: Session = Depends(get_db), _: User = Depends(current_user)):
    return db.query(MonitoringSession).order_by(MonitoringSession.id.desc()).limit(limit).all()


@router.get("/monitoring/stream")
async def stream(_: User = Depends(current_user_query)):
    """MJPEG stream of annotated frames, consumable directly by <img src=...>."""
    boundary = b"--frame\r\nContent-Type: image/jpeg\r\n\r\n"
    idle = cv2.imencode(".jpg", annotator.placeholder("No active video source"))[1].tobytes()

    async def gen():
        last = -1
        idle_sent = 0
        while True:
            m = state.monitor
            if m.jpeg is not None and m.jpeg_seq != last:
                last = m.jpeg_seq
                yield boundary + m.jpeg + b"\r\n"
            elif not m.running:
                # send a few idle/last frames then end, browser keeps the last image
                if idle_sent < 2:
                    idle_sent += 1
                    yield boundary + (m.jpeg or idle) + b"\r\n"
                else:
                    return
            await asyncio.sleep(0.03)

    return StreamingResponse(gen(), media_type="multipart/x-mixed-replace; boundary=frame",
                             headers={"Cache-Control": "no-store"})
