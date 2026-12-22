"""Process-wide singletons."""
from app.services.monitor import MonitorManager
from app.ws.manager import ws_manager

monitor = MonitorManager(publish=ws_manager.publish)
