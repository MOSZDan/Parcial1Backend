from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db_session, get_request_tenant, require_roles
from app.core import location_store
from app.models import Incidente, Tecnico, Usuario
from app.schemas import TecnicoLocationResponse, TecnicoLocationUpdate

router = APIRouter(prefix="/tecnico")


@router.post("/ubicacion", response_model=TecnicoLocationResponse)
def update_location(
    payload: TecnicoLocationUpdate,
    db: Session = Depends(get_db_session),
    tenant_id: UUID = Depends(get_request_tenant),
    current_user: Usuario = Depends(get_current_user),
) -> Any:
    require_roles(current_user, {"tecnico"})

    tecnico = db.execute(
        select(Tecnico).where(
            Tecnico.usuario_id == current_user.id,
            Tecnico.tenant_id == tenant_id,
        )
    ).scalar_one_or_none()
    
    if not tecnico:
        raise HTTPException(status_code=404, detail="Technician not found for user")

    location_store.set_location(str(tecnico.id), payload.lat, payload.lon)
    loc = location_store.get_location(str(tecnico.id))

    return TecnicoLocationResponse(
        tecnico_id=str(tecnico.id),
        lat=loc["lat"],
        lon=loc["lon"],
        updated_at=loc["updated_at"],
    )


@router.get("/incidente/{incidente_codigo}/ubicacion", response_model=TecnicoLocationResponse)
def get_tecnico_location_for_incident(
    incidente_codigo: str,
    db: Session = Depends(get_db_session),
    tenant_id: UUID = Depends(get_request_tenant),
    current_user: Usuario = Depends(get_current_user),
) -> Any:
    require_roles(current_user, {"conductor", "tecnico", "taller_admin", "admin"})

    incidente = db.execute(
        select(Incidente).where(
            Incidente.codigo == incidente_codigo,
        )
    ).scalar_one_or_none()

    if not incidente:
        raise HTTPException(status_code=404, detail="Incident not found")

    if not incidente.tecnico_id:
        raise HTTPException(status_code=404, detail="No technician assigned to this incident")

    loc = location_store.get_location(str(incidente.tecnico_id))
    if not loc:
        raise HTTPException(status_code=404, detail="Technician location not available yet")

    return TecnicoLocationResponse(
        tecnico_id=str(incidente.tecnico_id),
        lat=loc["lat"],
        lon=loc["lon"],
        updated_at=loc["updated_at"],
    )
