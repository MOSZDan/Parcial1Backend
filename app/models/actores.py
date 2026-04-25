"""Actor models: Conductor, Taller, Tecnico."""
from sqlalchemy import Boolean, Column, ForeignKey, Index, Numeric, String, UUID as SQLUUID
from sqlalchemy.orm import relationship
from app.db.base import Base, TenantMixin


class Conductor(TenantMixin, Base):
    """
    Conductor/Driver model
    """
    __tablename__ = "conductor"
    
    nombre_completo = Column(String(150), nullable=False)
    telefono = Column(String(20), nullable=False)
    licencia = Column(String(50), unique=True)
    activo = Column(Boolean, default=True, nullable=False)
    
    # Foreign Key
    usuario_id = Column(SQLUUID(as_uuid=True), ForeignKey("usuario.id"), nullable=False, unique=True)
    
    # Relationships
    vehiculos = relationship("Vehiculo", back_populates="conductor", cascade="all, delete-orphan")
    incidentes = relationship("Incidente", back_populates="conductor")
    
    # Indexes
    __table_args__ = (
        Index("idx_conductor_tenant_usuario", "tenant_id", "usuario_id"),
        Index("idx_conductor_tenant_telefono", "tenant_id", "telefono"),
    )


class Taller(TenantMixin, Base):
    """
    Auto repair shop model
    """
    __tablename__ = "taller"
    
    nombre_comercial = Column(String(150), nullable=False)
    nit = Column(String(20), nullable=False)
    direccion = Column(String(255), nullable=False)
    telefono = Column(String(20), nullable=False)
    email = Column(String(100))
    latitud = Column(Numeric(10, 8))
    longitud = Column(Numeric(11, 8))
    activo = Column(Boolean, default=True, nullable=False)
    
    # Foreign Key
    usuario_id = Column(SQLUUID(as_uuid=True), ForeignKey("usuario.id"), nullable=False, unique=True)
    organizacion_id = Column(SQLUUID(as_uuid=True), ForeignKey("organizacion.id"), nullable=False)
    
    # Relationships
    usuario = relationship("Usuario")
    organizacion = relationship("Organizacion", back_populates="talleres")
    tecnicos = relationship("Tecnico", back_populates="taller", cascade="all, delete-orphan")
    especialidades = relationship("Especialidad", secondary="taller_especialidad", back_populates="talleres")
    incidentes = relationship("Incidente", back_populates="taller")
    oportunidades = relationship("OportunidadIncidente", back_populates="taller")
    
    # Indexes
    __table_args__ = (
        Index("idx_taller_tenant_usuario", "tenant_id", "usuario_id"),
        Index("idx_taller_ubicacion", "latitud", "longitud"),
    )


class Tecnico(TenantMixin, Base):
    """
    Technician model
    """
    __tablename__ = "tecnico"
    
    nombre_completo = Column(String(150), nullable=False)
    telefono = Column(String(20), nullable=False)
    estado_disponible = Column(Boolean, default=True, nullable=False, index=True)
    activo = Column(Boolean, default=True, nullable=False)
    
    # Foreign Keys
    usuario_id = Column(SQLUUID(as_uuid=True), ForeignKey("usuario.id"), nullable=False, unique=True)
    taller_id = Column(SQLUUID(as_uuid=True), ForeignKey("taller.id"), nullable=False)
    
    # Relationships
    usuario = relationship("Usuario")
    taller = relationship("Taller", back_populates="tecnicos")
    incidentes_asignados = relationship("Incidente", back_populates="tecnico")
    
    # Indexes
    __table_args__ = (
        Index("idx_tecnico_tenant_taller", "tenant_id", "taller_id"),
        Index("idx_tecnico_disponible", "tenant_id", "estado_disponible"),
    )
