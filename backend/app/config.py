"""Application configuration loaded from environment variables / .env file."""
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent  # backend/


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BASE_DIR / ".env", extra="ignore")

    app_name: str = "Campus Crowd Management System"
    version: str = "1.0.0"

    # Database
    database_url: str = f"sqlite:///{BASE_DIR / 'data' / 'campus_crowd.db'}"

    # Computer vision
    yolo_weights: str = str(BASE_DIR / "models" / "yolov8n.pt")
    yolo_device: str = "cpu"           # "cpu", "0" (first CUDA GPU), "mps"
    tracker_config: str = "bytetrack.yaml"  # ships with ultralytics

    # Uploads (videos are deleted after processing unless keep_uploads=true)
    upload_dir: str = str(BASE_DIR / "data" / "uploads")
    max_upload_mb: int = 500
    keep_uploads: bool = False

    # Auth
    jwt_secret: str = "dev-only-secret-change-me-in-production-0123456789"
    jwt_expire_minutes: int = 720
    admin_username: str = "admin"
    admin_password: str = "admin123"
    auth_enabled: bool = True

    # CORS (comma separated)
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
