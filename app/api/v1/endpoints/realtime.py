from uuid import UUID

from fastapi import APIRouter, Depends, Query, WebSocket, WebSocketDisconnect

from app.api.deps import get_current_user, get_request_tenant
from app.core import verify_token
from app.core.realtime import realtime_manager
from app.models import Usuario
from app.schemas import RealtimeEvent

router = APIRouter(prefix="/realtime")


@router.get("/events", response_model=list[RealtimeEvent])
def list_recent_events(
    limit: int = Query(default=20, ge=1, le=200),
    tenant_id: UUID = Depends(get_request_tenant),
    _: Usuario = Depends(get_current_user),
) -> list[RealtimeEvent]:
    events = list(realtime_manager.events.get(str(tenant_id), []))[:limit]
    return [RealtimeEvent(type=e["type"], message=e["message"], created_at=e["created_at"]) for e in events]


@router.websocket("/ws/{tenant_id}")
async def websocket_events(websocket: WebSocket, tenant_id: str, token: str = Query(default="")):
    if not token:
        await websocket.close(code=4401)
        return

    try:
        payload = verify_token(token)
    except Exception:
        await websocket.close(code=4401)
        return

    if payload.get("tenant_id") != tenant_id:
        await websocket.close(code=4403)
        return

    await realtime_manager.connect(tenant_id, websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        realtime_manager.disconnect(tenant_id, websocket)
