from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    tenant_id: UUID
    user_id: UUID
    role: str


class RegisterAffiliateRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    role: str = Field(pattern="^(taller_admin|tecnico|admin)$")
    nombre_completo: str = Field(min_length=3, max_length=150)
    telefono: str = Field(min_length=7, max_length=20)


class UserMeResponse(BaseModel):
    user_id: UUID
    email: EmailStr
    role: str
    tenant_id: UUID
    estado: str
    fecha_registro: datetime

class RegisterConductorRequest(BaseModel):
    """Public registration for drivers — no tenant key needed."""
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    nombre_completo: str = Field(min_length=3, max_length=150)
    telefono: str = Field(min_length=7, max_length=20)


class ConductorLoginRequest(BaseModel):
    """Login for drivers — no tenant key needed."""
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class PlatformInfoResponse(BaseModel):
    """Public info about the platform tenant."""
    tenant_id: UUID
    nombre: str


class TecnicoLocationUpdate(BaseModel):
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)


class TecnicoLocationResponse(BaseModel):
    tecnico_id: str
    lat: float
    lon: float
    updated_at: str
