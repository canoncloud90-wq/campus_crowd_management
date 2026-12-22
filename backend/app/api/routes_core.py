"""Health, auth, dashboard stats, settings."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import ValidationError
from sqlalchemy import text
from sqlalchemy.orm import Session

from app import state
from app.config import get_settings
from app.cv.detector import model_file_status
from app.database import get_db
from app.models import User
from app.schemas import (HealthOut, LiveMetrics, LoginRequest, SettingsOut, SettingsUpdate, TokenResponse,
                         UserOut)
from app.services import alert_service, auth_service, settings_service

router = APIRouter(prefix="/api")


@router.get("/health", response_model=HealthOut, tags=["health"])
def health(db: Session = Depends(get_db)):
    s = get_settings()
    try:
        db.execute(text("SELECT 1"))
        db_ok = True
    except Exception:
        db_ok = False
    model_ok, model_err = model_file_status(s.yolo_weights)
    return HealthOut(status="ok" if db_ok and model_ok else "degraded", version=s.version, database=db_ok,
                     model_available=model_ok, model_path=s.yolo_weights, model_error=model_err,
                     monitoring=state.monitor.running, auth_enabled=s.auth_enabled)


@router.post("/auth/login", response_model=TokenResponse, tags=["auth"])
def login(body: LoginRequest, db: Session = Depends(get_db)):
    user = auth_service.authenticate(db, body.username, body.password)
    if not user:
        raise HTTPException(401, "Invalid username or password")
    return TokenResponse(access_token=auth_service.create_token(user.username), username=user.username)


@router.get("/auth/me", response_model=UserOut, tags=["auth"])
def me(user: User = Depends(auth_service.current_user)):
    return user


@router.get("/stats/dashboard", response_model=LiveMetrics, tags=["stats"])
def dashboard(db: Session = Depends(get_db), _: User = Depends(auth_service.current_user)):
    return state.monitor.metrics(active_alerts=alert_service.active_count(db))


@router.get("/settings", response_model=SettingsOut, tags=["settings"])
def read_settings(db: Session = Depends(get_db), _: User = Depends(auth_service.current_user)):
    return settings_service.get_or_create(db)


@router.put("/settings", response_model=SettingsOut, tags=["settings"])
def write_settings(patch: SettingsUpdate, db: Session = Depends(get_db),
                   _: User = Depends(auth_service.current_user)):
    try:
        row = settings_service.update(db, patch)
    except ValidationError as e:
        raise HTTPException(422, e.errors(include_url=False, include_context=False))
    state.monitor.apply_settings(row)   # live update of a running session
    return row
