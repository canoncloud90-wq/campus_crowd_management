"""Create tables, the admin user and default settings (also done automatically on startup)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.main import bootstrap  # noqa: E402

bootstrap()
print("Database ready.")
