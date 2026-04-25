import re
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_db_session
from app.models import Organizacion
from app.schemas.tenant import TenantCreate, TenantResolveResponse, TenantResponse
from app.schemas.auth import PlatformInfoResponse
from app.services.tenant_service import create_tenant

router = APIRouter()


@router.post("", response_model=TenantResponse)
def create_organization_tenant(
    payload: TenantCreate,
    db: Session = Depends(get_db_session),
) -> TenantResponse:
    return create_tenant(db=db, payload=payload)


@router.get("/resolve/{key}", response_model=TenantResolveResponse)
def resolve_tenant_key(
    key: str,
    db: Session = Depends(get_db_session),
) -> TenantResolveResponse:
    tenant = None

    # 1) Direct UUID in URL
    try:
        tenant_id = UUID(key)
        tenant = db.execute(select(Organizacion).where(Organizacion.id == tenant_id)).scalar_one_or_none()
    except ValueError:
        tenant = None

    # 2) Slug-like key mapped from business name
    if tenant is None:
        rows = db.execute(select(Organizacion)).scalars().all()
        normalized_key = _slugify(key)
        for item in rows:
            if _slugify(item.nombre_comercial) == normalized_key:
                tenant = item
                break

    if tenant is None:
        raise HTTPException(status_code=404, detail="Tenant key not found")

    return TenantResolveResponse(
        tenant_id=tenant.id,
        key=key,
        nombre_comercial=tenant.nombre_comercial,
    )


@router.get("/platform/info", response_model=PlatformInfoResponse)
def get_platform_info(db: Session = Depends(get_db_session)) -> PlatformInfoResponse:
    tenant = db.execute(
        select(Organizacion).where(Organizacion.email == "plataforma@resqauto.com")
    ).scalar_one_or_none()
    if tenant is None:
        raise HTTPException(status_code=500, detail="Platform tenant not found")
    return PlatformInfoResponse(
        tenant_id=tenant.id,
        nombre=tenant.nombre_comercial,
    )


def _slugify(value: str) -> str:
    text = value.strip().lower()
    text = re.sub(r"[^a-z0-9]+", "-", text)
    return text.strip("-")
