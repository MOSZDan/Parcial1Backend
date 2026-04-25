from collections import defaultdict, deque
from datetime import datetime
from typing import Any

import anyio
from fastapi import WebSocket


class RealtimeManager:
    def __init__(self) -> None:
        self.connections: dict[str, set[WebSocket]] = defaultdict(set)
        self.events: dict[str, deque[dict[str, Any]]] = defaultdict(lambda: deque(maxlen=200))

    async def connect(self, tenant_id: str, websocket: WebSocket) -> None:
        await websocket.accept()
        self.connections[tenant_id].add(websocket)

    def disconnect(self, tenant_id: str, websocket: WebSocket) -> None:
        self.connections[tenant_id].discard(websocket)

    async def broadcast(self, tenant_id: str, event_type: str, message: str) -> None:
        payload = {
            "type": event_type,
            "message": message,
            "created_at": datetime.utcnow().isoformat(),
        }
        self.events[tenant_id].appendleft(payload)

        dead: list[WebSocket] = []
        for ws in self.connections.get(tenant_id, set()):
            try:
                await ws.send_json(payload)
            except Exception:
                dead.append(ws)

        for ws in dead:
            self.connections[tenant_id].discard(ws)

    def publish_from_sync(self, tenant_id: str, event_type: str, message: str) -> None:
        try:
            anyio.from_thread.run(self.broadcast, tenant_id, event_type, message)
        except RuntimeError:
            payload = {
                "type": event_type,
                "message": message,
                "created_at": datetime.utcnow().isoformat(),
            }
            self.events[tenant_id].appendleft(payload)


realtime_manager = RealtimeManager()
