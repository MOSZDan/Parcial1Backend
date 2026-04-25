"""Payment and monetization models."""
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    UUID as SQLUUID,
)
from sqlalchemy.orm import relationship

from app.db.base import Base, TenantMixin


class Transaccion(TenantMixin, Base):
    """Payment transaction for an incident."""

    __tablename__ = "transaccion"

    referencia = Column(String(100), nullable=False, unique=True, index=True)
    metodo_pago = Column(String(30), nullable=False)
    estado = Column(String(30), nullable=False, default="pendiente")
    moneda = Column(String(10), nullable=False, default="BOB")
    monto_total = Column(Numeric(12, 2), nullable=False)
    pagado_en = Column(DateTime)

    incidente_id = Column(SQLUUID(as_uuid=True), ForeignKey("incidente.id"), nullable=False)

    incidente = relationship("Incidente", back_populates="transacciones")
    comision = relationship("Comision", back_populates="transaccion", uselist=False, cascade="all, delete-orphan")
    comprobante = relationship("Comprobante", back_populates="transaccion", uselist=False, cascade="all, delete-orphan")

    __table_args__ = (
        Index("idx_transaccion_tenant_estado", "tenant_id", "estado"),
        Index("idx_transaccion_tenant_incidente", "tenant_id", "incidente_id"),
    )


class Comision(TenantMixin, Base):
    """Platform commission retention."""

    __tablename__ = "comision"

    porcentaje = Column(Numeric(5, 2), nullable=False, default=10.00)
    monto_comision = Column(Numeric(12, 2), nullable=False)
    monto_neto_taller = Column(Numeric(12, 2), nullable=False)
    liquidada = Column(Boolean, nullable=False, default=False)
    calculada_en = Column(DateTime, nullable=False)

    transaccion_id = Column(SQLUUID(as_uuid=True), ForeignKey("transaccion.id"), nullable=False, unique=True)

    transaccion = relationship("Transaccion", back_populates="comision")

    __table_args__ = (
        Index("idx_comision_tenant_liquidada", "tenant_id", "liquidada"),
    )


class Comprobante(TenantMixin, Base):
    """Digital receipt/invoice for completed services."""

    __tablename__ = "comprobante"

    numero = Column(String(50), nullable=False, unique=True, index=True)
    url_pdf = Column(String(500))
    emitido_en = Column(DateTime, nullable=False)

    transaccion_id = Column(SQLUUID(as_uuid=True), ForeignKey("transaccion.id"), nullable=False, unique=True)

    transaccion = relationship("Transaccion", back_populates="comprobante")

    __table_args__ = (
        Index("idx_comprobante_tenant_emitido", "tenant_id", "emitido_en"),
    )
