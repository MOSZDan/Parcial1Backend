"""Vehicle and specialty models."""
from sqlalchemy import Column, String, Integer, ForeignKey, Index, Table, UUID as SQLUUID
from sqlalchemy.orm import relationship
from app.db.base import Base, TenantMixin


class Vehiculo(TenantMixin, Base):
    """
    Vehicle model
    """
    __tablename__ = "vehiculo"
    
    placa = Column(String(15), nullable=False, unique=True, index=True)
    marca = Column(String(50), nullable=False)
    modelo = Column(String(50), nullable=False)
    ano = Column(Integer, nullable=False)
    color = Column(String(30))
    
    # Foreign Key
    conductor_id = Column(SQLUUID(as_uuid=True), ForeignKey("conductor.id"), nullable=False)
    
    # Relationships
    conductor = relationship("Conductor", back_populates="vehiculos")
    incidentes = relationship("Incidente", back_populates="vehiculo")
    
    # Indexes
    __table_args__ = (
        Index("idx_vehiculo_tenant_placa", "tenant_id", "placa"),
        Index("idx_vehiculo_tenant_conductor", "tenant_id", "conductor_id"),
    )


class Especialidad(TenantMixin, Base):
    """
    Service specialty/skill model
    E.g.: "Mecánica General", "Electricidad Automotriz", "Neumáticos"
    """
    __tablename__ = "especialidad"
    
    nombre_servicio = Column(String(100), nullable=False, unique=True)
    descripcion = Column(String(255))
    
    # Relationships
    talleres = relationship(
        "Taller",
        secondary="taller_especialidad",
        back_populates="especialidades"
    )
    incidentes = relationship("Incidente", back_populates="especialidad")


# Association table for many-to-many relationship between Taller and Especialidad
taller_especialidad = Table(
    "taller_especialidad",
    Base.metadata,
    Column("tenant_id", SQLUUID(as_uuid=True), nullable=False),
    Column("taller_id", SQLUUID(as_uuid=True), ForeignKey("taller.id"), primary_key=True),
    Column("especialidad_id", SQLUUID(as_uuid=True), ForeignKey("especialidad.id"), primary_key=True),
    Index("idx_taller_especialidad_tenant", "tenant_id"),
)
