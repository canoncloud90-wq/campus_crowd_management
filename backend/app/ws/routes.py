"""WebSocket endpoint: ws://host:8000/ws/live?token=<jwt>

Server → client messages: {"type": "metrics"|"status"|"crossing"|"alert"|"hello", "data": {...}}
Client → server: "ping" (keep-alive) → server replies {"type":"pong"}
"""
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, status

from app import state
from app.config import get_settings
from app.services.auth_service import decode_token
from app.ws.manager import ws_manager

router = APIRouter()


@router.websocket("/ws/live")
async def live(ws: WebSocket, token: str | None = None):
    if get_settings().auth_enabled and not (token and decode_token(token)):
        await ws.close(code=status.WS_1008_POLICY_VIOLATION)
        return
    await ws_manager.connect(ws)
    try:
        await ws.send_json({"type": "hello", "data": _json(state.monitor.metrics())})
        while True:
            msg = await ws.receive_text()
            if msg == "ping":
                await ws.send_json({"type": "pong"})
    except WebSocketDisconnect:
        pass
    finally:
        ws_manager.disconnect(ws)


def _json(d):
    return {k: (v.isoformat() + "Z" if hasattr(v, "isoformat") else v) for k, v in d.items()}
