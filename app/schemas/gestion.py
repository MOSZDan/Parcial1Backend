from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class TecnicoCreate(BaseModel):
    nombre_completo: str = Field(min_length=3, max_length=150)
    telefono: str = Field(min_length=7, max_length=20)
    email: str
    password: str = Field(min_length=8, max_length=128)


class TecnicoUpdate(BaseModel):
    nombre_completo: str | None = Field(default=None, min_length=3, max_length=150)
    telefono: str | None = Field(default=None, min_length=7, max_length=20)
    estado_disponible: bool | None = None
    activo: bool | None = None


class TecnicoAdminRow(BaseModel):
    id: UUID
    nombre_completo: str
    telefono: str
    correo: str
    estado_disponible: bool
    activo: bool
    created_at: datetime


class EspecialidadCreate(BaseModel):
    nombre_servicio: str = Field(min_length=3, max_length=100)
    descripcion: str | None = Field(default=None, max_length=255)


class EspecialidadUpdate(BaseModel):
    nombre_servicio: str | None = Field(default=None, min_length=3, max_length=100)
    descripcion: str | None = Field(default=None, max_length=255)


class EspecialidadRow(BaseModel):
    id: UUID
    nombre_servicio: str
    descripcion: str | None
