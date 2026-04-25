from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, EmailStr


class TenantCreate(BaseModel):
    nombre_comercial: str
    nit: str
    direccion: str | None = None
    telefono: str | None = None
    email: EmailStr


class TenantResponse(BaseModel):
    tenant_id: UUID
    nombre_comercial: str
    nit: str
    email: EmailStr
    activo: bool
    created_at: datetime

    class Config:
        from_attributes = True


class TenantResolveResponse(BaseModel):
    tenant_id: UUID
    key: str
    nombre_comercial: str
