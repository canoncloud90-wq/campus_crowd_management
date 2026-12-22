"""WebSocket connection hub. The CV thread calls `publish()`; this pushes the
message onto the asyncio event loop and broadcasts it to every client."""
import asyncio
import json
import logging
from datetime import datetime

from fastapi import WebSocket

log = logging.getLogger(__name__)
SEND_TIMEOUT_S = 2.0


def _default(o):
    if isinstance(o, datetime):
        return o.isoformat() + "Z"
    raise TypeError(type(o))


class ConnectionManager:
    def __init__(self):
        self.clients: set[WebSocket] = set()
        self.loop: asyncio.AbstractEventLoop | None = None

    def bind_loop(self, loop):
        self.loop = loop

    async def connect(self, ws: WebSocket):
        await ws.accept()
        self.clients.add(ws)

    def disconnect(self, ws: WebSocket):
        self.clients.discard(ws)

    async def broadcast(self, message: dict):
        text = json.dumps(message, default=_default)
        clients = list(self.clients)
        # send to everyone concurrently; a stuck/slow client is dropped instead of blocking the rest
        results = await asyncio.gather(*(asyncio.wait_for(ws.send_text(text), SEND_TIMEOUT_S) for ws in clients),
                                       return_exceptions=True)
        for ws, r in zip(clients, results):
            if isinstance(r, BaseException):
                self.disconnect(ws)
                try:
                    await ws.close()
                except Exception:
                    pass

    def publish(self, message: dict):
        """Thread-safe: callable from the CV worker thread."""
        if self.loop is None or not self.clients:
            return
        try:
            fut = asyncio.run_coroutine_threadsafe(self.broadcast(message), self.loop)
        except RuntimeError:  # loop closed during shutdown
            return
        fut.add_done_callback(_log_failure)


def _log_failure(fut):
    if not fut.cancelled() and fut.exception() is not None:
        log.error("WebSocket broadcast failed: %r", fut.exception())


ws_manager = ConnectionManager()
