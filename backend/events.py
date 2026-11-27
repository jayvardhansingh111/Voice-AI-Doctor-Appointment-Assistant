"""Fan-out of dashboard events (booking/cancellation) to every connected browser."""
from __future__ import annotations

import asyncio
import logging

log = logging.getLogger("events")


class EventHub:
    def __init__(self) -> None:
        self._clients: set = set()
        self._lock = asyncio.Lock()

    async def add(self, ws) -> None:
        async with self._lock:
            self._clients.add(ws)

    async def remove(self, ws) -> None:
        async with self._lock:
            self._clients.discard(ws)

    async def broadcast(self, message: dict) -> None:
        async with self._lock:
            clients = list(self._clients)
        dead = []
        for ws in clients:
            try:
                await ws.send_json(message)
            except Exception:  # client went away
                dead.append(ws)
        for ws in dead:
            await self.remove(ws)


hub = EventHub()
