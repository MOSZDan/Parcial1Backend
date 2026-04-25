from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class RegistrarTransaccionRequest(BaseModel):
    incidente_codigo: str = Field(min_length=3, max_length=40)
    monto_total: float = Field(gt=0)
    metodo_pago: str = Field(min_length=3, max_length=30)
    moneda: str = Field(default="BOB", min_length=3, max_length=10)


class TransaccionRow(BaseModel):
    id: UUID
    referencia: str
    estado: str
    metodo_pago: str
    moneda: str
    monto_total: float
    pagado_en: datetime | None
    incidente_codigo: str
    comision: float | None
    neto_taller: float | None
    comprobante_numero: str | None


class FinanzasResumen(BaseModel):
    total_transacciones: int
    monto_total: float
    monto_comisiones: float
    monto_neto_talleres: float
    pendientes_liquidacion: int
