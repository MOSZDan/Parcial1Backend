from pydantic import BaseModel


class KpiResponse(BaseModel):
    incidentes_activos: int
    oportunidades_abiertas: int
    tecnicos_disponibles: int


class IncidentRow(BaseModel):
    codigo: str
    cliente: str
    vehiculo: str
    problema: str
    estado: str
    zona: str | None
    prioridad: str


class OpportunityRow(BaseModel):
    id: str
    incidente_codigo: str
    zona: str | None
    especialidad: str | None
    estimado_bs: float | None
    eta_min: int | None
    estado: str


class TechnicianRow(BaseModel):
    id: str
    nombre: str
    especialidad: str | None
    disponible: bool
    asignaciones_hoy: int


class NearbyWorkshopRow(BaseModel):
    id: str
    nombre_comercial: str
    direccion: str
    telefono: str
    distancia_km: float
    latitud: float | None = None
    longitud: float | None = None


class IncidentCreateRequest(BaseModel):
    placa: str
    especialidad: str | None = None
    tipo_problema: str
    descripcion: str | None = None
    latitud: float
    longitud: float
    direccion_referencia: str | None = None
    prioridad: str = "media"
    radio_km: float = 10


class IncidentCreateResponse(BaseModel):
    id: str
    codigo: str
    estado: str
    solicitudes_enviadas: int


class IncidentOfferRow(BaseModel):
    oportunidad_id: str
    incidente_codigo: str
    taller_id: str
    taller_nombre: str
    taller_direccion: str
    taller_telefono: str
    taller_latitud: float | None = None
    taller_longitud: float | None = None
    distancia_km: float
    estado: str


class IncidentCancelResponse(BaseModel):
    ok: bool
    codigo: str
    estado: str
    ofertas_actualizadas: int


class IncidentReassignResponse(BaseModel):
    ok: bool
    codigo: str
    estado: str
    ofertas_reenviadas: int


class VehicleCreateRequest(BaseModel):
    placa: str
    marca: str
    modelo: str
    ano: int
    color: str | None = None


class VehicleRow(BaseModel):
    id: str
    placa: str
    marca: str
    modelo: str
    ano: int
    color: str | None = None


class VehicleClinicalHistoryRow(BaseModel):
    incidente_codigo: str
    placa: str
    vehiculo: str
    problema: str
    descripcion: str | None = None
    especialidad: str | None = None
    estado: str
    prioridad: str
    zona: str | None = None
    solicitado_en: str
    finalizado_en: str | None = None
    taller: str | None = None
    tecnico: str | None = None
    costo_total: float | None = None
    comision: float | None = None
    comprobante_numero: str | None = None


class LabelCountRow(BaseModel):
    etiqueta: str
    total: int


class TechnicianPerformanceRow(BaseModel):
    tecnico: str
    incidentes_asignados: int
    incidentes_resueltos: int
    tasa_resolucion: float


class PerformanceMetricsResponse(BaseModel):
    periodo_dias: int
    incidentes_totales: int
    incidentes_resueltos: int
    incidentes_cancelados: int
    tasa_resolucion: float
    tiempo_promedio_resolucion_min: float
    tiempo_promedio_aceptacion_min: float
    tecnicos: list[TechnicianPerformanceRow]
    fallas_frecuentes: list[LabelCountRow]
    zonas_frecuentes: list[LabelCountRow]
