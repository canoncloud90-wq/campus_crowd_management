"""FastAPI application entry point.

Run:  uvicorn app.main:app --reload --port 8000
Docs: http://localhost:8000/docs
"""
import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app import state
from app.api import routes_core, routes_data, routes_monitoring
from app.config import get_settings
from app.database import SessionLocal, init_db
from app.models import MonitoringSession, utcnow
from app.services import auth_service, settings_service
from app.ws import routes as ws_routes
from app.ws.manager import ws_manager

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


def bootstrap():
    init_db()
    db = SessionLocal()
    try:
        auth_service.ensure_admin(db)
        settings_service.get_or_create(db)
        # sessions left "running" by a crash/restart are marked as interrupted
        for s in db.query(MonitoringSession).filter(MonitoringSession.status.in_(["running", "starting"])):
            s.status, s.ended_at, s.error_message = "stopped", s.ended_at or utcnow(), "Backend restarted"
        db.commit()
    finally:
        db.close()


@asynccontextmanager
async def lifespan(app: FastAPI):
    bootstrap()
    ws_manager.bind_loop(asyncio.get_running_loop())
    yield
    state.monitor.stop()   # release camera/model on shutdown


def create_app() -> FastAPI:
    s = get_settings()
    app = FastAPI(title=s.app_name, version=s.version, lifespan=lifespan)
    app.add_middleware(CORSMiddleware, allow_origins=s.cors_origin_list,
                       allow_origin_regex=r"https?://(localhost|127\.0\.0\.1|192\.168\.\d+\.\d+|10\.\d+\.\d+\.\d+)(:\d+)?",
                       allow_credentials=True,
                       allow_methods=["*"], allow_headers=["*"])

    @app.exception_handler(Exception)
    async def unhandled(request: Request, exc: Exception):
        logging.getLogger("app").exception("Unhandled error on %s", request.url.path)
        return JSONResponse(status_code=500, content={"detail": "Internal server error"})

    app.include_router(routes_core.router)
    app.include_router(routes_monitoring.router)
    app.include_router(routes_data.router)
    app.include_router(ws_routes.router)
    return app


app = create_app()
