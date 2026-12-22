"""Download YOLOv8n weights into backend/models/ (run from the backend folder).

    python scripts/download_model.py            # yolov8n.pt (6 MB, fast on CPU)
    python scripts/download_model.py yolov8s.pt # bigger / more accurate
"""
import shutil
import sys
from pathlib import Path

name = sys.argv[1] if len(sys.argv) > 1 else "yolov8n.pt"
dest = Path(__file__).resolve().parent.parent / "models" / name
dest.parent.mkdir(exist_ok=True)
if dest.exists():
    print(f"Already present: {dest}")
    sys.exit(0)

from ultralytics.utils.downloads import attempt_download_asset  # noqa: E402

path = Path(attempt_download_asset(name))
shutil.move(str(path), dest)
print(f"Saved {dest} ({dest.stat().st_size / 1e6:.1f} MB)")
