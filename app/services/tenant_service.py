from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from fastapi import HTTPException, status

from app.models import Organizacion
from app.schemas.tenant import TenantCreate, TenantResponse


def create_tenant(db: Session, payload: TenantCreate) -> TenantResponse:
    tenant = Organizacion(
        nombre_comercial=payload.nombre_comercial,
        nit=payload.nit,
        direccion=payload.direccion,
        telefono=payload.telefono,
        email=payload.email,
        activo=True,
    )
    db.add(tenant)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Tenant already exists (nit/email conflict)",
        ) from exc

    db.refresh(tenant)
    return TenantResponse(
        tenant_id=tenant.id,
        nombre_comercial=tenant.nombre_comercial,
        nit=tenant.nit,
        email=tenant.email,
        activo=tenant.activo,
        created_at=tenant.created_at,
    )
