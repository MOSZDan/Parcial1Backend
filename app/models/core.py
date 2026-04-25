"""Core models: tenant, user, role and session."""
from datetime import datetime

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Index, String, UUID as SQLUUID
from sqlalchemy.orm import relationship
from app.db.base import Base, TenantMixin
from enum import Enum as PyEnum


class RoleEnum(str, PyEnum):
    """User role enumeration"""
    ADMIN = "admin"
    CONDUCTOR = "conductor"
    TALLER_ADMIN = "taller_admin"
    TECNICO = "tecnico"
    SYSTEM_ADMIN = "system_admin"


class Organizacion(Base):
    """
    Organization/Tenant model
    Top-level entity for multi-tenancy
    """
    __tablename__ = "organizacion"
    
    nombre_comercial = Column(String(150), nullable=False)
    nit = Column(String(20), unique=True, nullable=False)
    direccion = Column(String(255))
    telefono = Column(String(20))
    email = Column(String(100), nullable=False, unique=True)
    activo = Column(Boolean, default=True, nullable=False)
    
    # Relationships
    usuarios = relationship("Usuario", back_populates="organizacion", cascade="all, delete-orphan")
    talleres = relationship("Taller", back_populates="organizacion", cascade="all, delete-orphan")
    incidentes = relationship("Incidente", back_populates="organizacion", cascade="all, delete-orphan")


class Rol(Base):
    """Role/Permission model"""
    __tablename__ = "rol"
    
    nombre = Column(String(50), nullable=False, unique=True)
    descripcion = Column(String(255))
    activo = Column(Boolean, default=True, nullable=False)
    
    # Relationships
    usuarios = relationship("Usuario", back_populates="rol")


class Usuario(TenantMixin, Base):
    """
    User model - Every user belongs to an organization (tenant)
    """
    __tablename__ = "usuario"
    
    correo = Column(String(100), nullable=False, unique=True, index=True)
    contrasena = Column(String(255), nullable=False)
    estado = Column(String(20), default="activo", nullable=False)
    fecha_registro = Column(DateTime, default=datetime.utcnow, nullable=False)
    
    # Foreign Keys
    rol_id = Column(SQLUUID(as_uuid=True), ForeignKey("rol.id"), nullable=False)
    organizacion_id = Column(SQLUUID(as_uuid=True), ForeignKey("organizacion.id"), nullable=False)
    
    # Relationships
    rol = relationship("Rol", back_populates="usuarios")
    organizacion = relationship("Organizacion", back_populates="usuarios")
    sesiones = relationship("Sesion", back_populates="usuario", cascade="all, delete-orphan")
    
    # Indexes for tenant queries
    __table_args__ = (
        Index("idx_usuario_tenant_correo", "tenant_id", "correo"),
        Index("idx_usuario_tenant_estado", "tenant_id", "estado"),
    )


class Sesion(TenantMixin, Base):
    """
    User session model - For tracking active sessions
    """
    __tablename__ = "sesion"
    
    token = Column(String(500), nullable=False, unique=True, index=True)
    fecha_inicio = Column(DateTime, default=datetime.utcnow, nullable=False)
    fecha_fin = Column(DateTime)
    ip_address = Column(String(50))
    user_agent = Column(String(255))
    
    # Foreign Key
    usuario_id = Column(SQLUUID(as_uuid=True), ForeignKey("usuario.id"), nullable=False)
    
    # Relationships
    usuario = relationship("Usuario", back_populates="sesiones")
    
    # Indexes
    __table_args__ = (
        Index("idx_sesion_tenant_usuario", "tenant_id", "usuario_id"),
    )
