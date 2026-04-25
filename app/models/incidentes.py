"""Incident, opportunity and tracking models."""
from datetime import datetime

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    UUID as SQLUUID,
)
from sqlalchemy.orm import relationship

from app.db.base import Base, TenantMixin


class Incidente(TenantMixin, Base):
    """Roadside assistance incident."""

    __tablename__ = "incidente"

    codigo = Column(String(40), nullable=False, unique=True, index=True)
    estado_actual = Column(String(30), nullable=False, default="reportado")
    tipo_problema = Column(String(100), nullable=False)
    descripcion = Column(Text)
    prioridad = Column(String(20), default="media", nullable=False)

    latitud = Column(Numeric(10, 8), nullable=False)
    longitud = Column(Numeric(11, 8), nullable=False)
    direccion_referencia = Column(String(255))

    solicitado_en = Column(DateTime, nullable=False, default=datetime.utcnow)
    asignado_en = Column(DateTime)
    finalizado_en = Column(DateTime)

    conductor_id = Column(SQLUUID(as_uuid=True), ForeignKey("conductor.id"), nullable=False)
    vehiculo_id = Column(SQLUUID(as_uuid=True), ForeignKey("vehiculo.id"), nullable=False)
    taller_id = Column(SQLUUID(as_uuid=True), ForeignKey("taller.id"))
    tecnico_id = Column(SQLUUID(as_uuid=True), ForeignKey("tecnico.id"))
    especialidad_id = Column(SQLUUID(as_uuid=True), ForeignKey("especialidad.id"))
    organizacion_id = Column(SQLUUID(as_uuid=True), ForeignKey("organizacion.id"), nullable=False)

    conductor = relationship("Conductor", back_populates="incidentes")
    vehiculo = relationship("Vehiculo", back_populates="incidentes")
    taller = relationship("Taller", back_populates="incidentes")
    tecnico = relationship("Tecnico", back_populates="incidentes_asignados")
    especialidad = relationship("Especialidad", back_populates="incidentes")
    organizacion = relationship("Organizacion", back_populates="incidentes")

    historial = relationship("HistorialIncidente", back_populates="incidente", cascade="all, delete-orphan")
    oportunidades = relationship("OportunidadIncidente", back_populates="incidente", cascade="all, delete-orphan")
    diagnosticos_ia = relationship("DiagnosticoIA", back_populates="incidente", cascade="all, delete-orphan")
    evidencias = relationship("EvidenciaMultimedia", back_populates="incidente", cascade="all, delete-orphan")
    transacciones = relationship("Transaccion", back_populates="incidente", cascade="all, delete-orphan")

    __table_args__ = (
        Index("idx_incidente_tenant_estado", "tenant_id", "estado_actual"),
        Index("idx_incidente_tenant_solicitado", "tenant_id", "solicitado_en"),
        Index("idx_incidente_tenant_conductor", "tenant_id", "conductor_id"),
    )


class HistorialIncidente(TenantMixin, Base):
    """Track status transitions for incidents."""

    __tablename__ = "historial_incidente"

    estado_anterior = Column(String(30))
    estado_nuevo = Column(String(30), nullable=False)
    observaciones = Column(Text)
    cambiado_en = Column(DateTime, nullable=False)

    incidente_id = Column(SQLUUID(as_uuid=True), ForeignKey("incidente.id"), nullable=False)
    cambiado_por_usuario_id = Column(SQLUUID(as_uuid=True), ForeignKey("usuario.id"))

    incidente = relationship("Incidente", back_populates="historial")

    __table_args__ = (
        Index("idx_historial_tenant_incidente", "tenant_id", "incidente_id"),
    )


class OportunidadIncidente(TenantMixin, Base):
    """Offer sent to workshops in hybrid assignment flow."""

    __tablename__ = "oportunidad_incidente"

    estado = Column(String(20), nullable=False, default="ofrecida")
    precio_estimado = Column(Numeric(12, 2))
    eta_minutos = Column(Integer)
    ofrecida_en = Column(DateTime, nullable=False, default=datetime.utcnow)
    respondida_en = Column(DateTime)
    expira_en = Column(DateTime, nullable=False)

    incidente_id = Column(SQLUUID(as_uuid=True), ForeignKey("incidente.id"), nullable=False)
    taller_id = Column(SQLUUID(as_uuid=True), ForeignKey("taller.id"), nullable=False)

    incidente = relationship("Incidente", back_populates="oportunidades")
    taller = relationship("Taller", back_populates="oportunidades")

    __table_args__ = (
        UniqueConstraint("incidente_id", "taller_id", name="uq_oportunidad_incidente_taller"),
        Index("idx_oportunidad_tenant_estado", "tenant_id", "estado"),
        Index("idx_oportunidad_tenant_expira", "tenant_id", "expira_en"),
    )


class DiagnosticoIA(TenantMixin, Base):
    """AI diagnosis results (stored even if external service computes it)."""

    __tablename__ = "diagnostico_ia"

    proveedor = Column(String(50))
    resultado = Column(Text)
    probabilidad_falla = Column(Numeric(5, 2))
    confianza = Column(Numeric(5, 2))
    analizado_en = Column(DateTime, nullable=False)

    incidente_id = Column(SQLUUID(as_uuid=True), ForeignKey("incidente.id"), nullable=False)

    incidente = relationship("Incidente", back_populates="diagnosticos_ia")

    __table_args__ = (
        Index("idx_diagnostico_tenant_incidente", "tenant_id", "incidente_id"),
    )


class EvidenciaMultimedia(TenantMixin, Base):
    """Evidence uploaded by the driver or workshop."""

    __tablename__ = "evidencia_multimedia"

    tipo = Column(String(20), nullable=False)  # image, audio, video
    url_archivo = Column(String(500), nullable=False)
    descripcion = Column(String(255))
    cargado_en = Column(DateTime, nullable=False)
    activo = Column(Boolean, default=True, nullable=False)

    incidente_id = Column(SQLUUID(as_uuid=True), ForeignKey("incidente.id"), nullable=False)

    incidente = relationship("Incidente", back_populates="evidencias")

    __table_args__ = (
        Index("idx_evidencia_tenant_incidente", "tenant_id", "incidente_id"),
    )
