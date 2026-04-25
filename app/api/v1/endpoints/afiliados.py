from uuid import UUID
import math
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import and_, case, func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db_session, get_request_tenant, require_roles
from app.core.realtime import realtime_manager
from app.models import (
    Comision,
    Comprobante,
    Conductor,
    Especialidad,
    Incidente,
    OportunidadIncidente,
    Taller,
    Tecnico,
    Transaccion,
    Usuario,
    Vehiculo,
    taller_especialidad,
)
from app.schemas import (
    IncidentCancelResponse,
    IncidentCreateRequest,
    IncidentCreateResponse,
    IncidentOfferRow,
    IncidentReassignResponse,
    IncidentRow,
    KpiResponse,
    LabelCountRow,
    NearbyWorkshopRow,
    OpportunityRow,
    PerformanceMetricsResponse,
    TechnicianPerformanceRow,
    TechnicianRow,
    VehicleClinicalHistoryRow,
    VehicleCreateRequest,
    VehicleRow,
)

router = APIRouter(prefix="/afiliados")


@router.post("/incidentes/reportar", response_model=IncidentCreateResponse)
def report_incidente(
    payload: IncidentCreateRequest,
    db: Session = Depends(get_db_session),
    tenant_id: UUID = Depends(get_request_tenant),
    current_user: Usuario = Depends(get_current_user),
) -> IncidentCreateResponse:
    require_roles(current_user, {"conductor", "taller_admin", "admin"})

    if payload.radio_km < 3 or payload.radio_km > 30:
        raise HTTPException(status_code=400, detail="radio_km must be between 3 and 30")

    conductor = _resolve_conductor_for_user(db, tenant_id, current_user)
    if conductor is None:
        raise HTTPException(status_code=400, detail="No conductor available in tenant")

    vehiculo = db.execute(
        select(Vehiculo).where(
            Vehiculo.tenant_id == tenant_id,
            Vehiculo.placa == payload.placa,
            Vehiculo.conductor_id == conductor.id,
        )
    ).scalar_one_or_none()

    if vehiculo is None:
        raise HTTPException(status_code=404, detail="Vehicle not found for this conductor")

    required_specialty = _resolve_required_specialty(
        db,
        tenant_id,
        payload.especialidad,
        payload.tipo_problema,
        payload.descripcion,
    )
    if payload.especialidad and required_specialty is None:
        raise HTTPException(status_code=400, detail="Requested specialty is not configured")

    nearby_talleres = _find_eligible_workshops(
        db,
        tenant_id,
        payload.latitud,
        payload.longitud,
        payload.radio_km,
        required_specialty.id if required_specialty else None,
    )

    nearby_talleres.sort(key=lambda item: item[1])

    next_count = db.execute(
        select(func.count(Incidente.id)).where(Incidente.tenant_id == tenant_id)
    ).scalar_one()
    codigo = f"INC-{2400 + next_count + 1}"

    incidente = Incidente(
        codigo=codigo,
        estado_actual="reportado",
        tipo_problema=payload.tipo_problema,
        descripcion=payload.descripcion,
        prioridad=payload.prioridad,
        latitud=payload.latitud,
        longitud=payload.longitud,
        direccion_referencia=payload.direccion_referencia,
        conductor_id=conductor.id,
        vehiculo_id=vehiculo.id,
        taller_id=None,
        tecnico_id=None,
        especialidad_id=required_specialty.id if required_specialty else None,
        organizacion_id=tenant_id,
        tenant_id=tenant_id,
    )
    db.add(incidente)
    db.flush()

    sent_offers = 0
    expires_at = datetime.utcnow() + timedelta(minutes=15)
    for taller, distance in nearby_talleres:
        db.add(
            OportunidadIncidente(
                estado="ofrecida",
                precio_estimado=max(120, round(distance * 22, 2)),
                eta_minutos=max(10, int(distance * 2.8)),
                ofrecida_en=datetime.utcnow(),
                expira_en=expires_at,
                incidente=incidente,
                taller_id=taller.id,
                tenant_id=tenant_id,
            )
        )
        sent_offers += 1

    db.commit()
    db.refresh(incidente)

    realtime_manager.publish_from_sync(
        str(tenant_id),
        "incidente.solicitado",
        f"Incidente {incidente.codigo} enviado a {sent_offers} talleres",
    )

    return IncidentCreateResponse(
        id=str(incidente.id),
        codigo=incidente.codigo,
        estado=incidente.estado_actual,
        solicitudes_enviadas=sent_offers,
    )


@router.get("/incidentes/{codigo}/solicitudes", response_model=list[IncidentOfferRow])
def list_incidente_solicitudes(
    codigo: str,
    db: Session = Depends(get_db_session),
    tenant_id: UUID = Depends(get_request_tenant),
    current_user: Usuario = Depends(get_current_user),
) -> list[IncidentOfferRow]:
    require_roles(current_user, {"conductor", "taller_admin", "admin"})

    incidente = db.execute(
        select(Incidente).where(Incidente.codigo == codigo, Incidente.tenant_id == tenant_id)
    ).scalar_one_or_none()
    if incidente is None:
        raise HTTPException(status_code=404, detail="Incident not found")

    rows = db.execute(
        select(OportunidadIncidente, Taller)
        .join(Taller, Taller.id == OportunidadIncidente.taller_id)
        .where(
            OportunidadIncidente.tenant_id == tenant_id,
            OportunidadIncidente.incidente_id == incidente.id,
        )
        .order_by(OportunidadIncidente.ofrecida_en.asc())
    ).all()

    result: list[IncidentOfferRow] = []
    for oportunidad, taller in rows:
        distance = _distance_km(
            float(incidente.latitud),
            float(incidente.longitud),
            float(taller.latitud) if taller.latitud is not None else float(incidente.latitud),
            float(taller.longitud) if taller.longitud is not None else float(incidente.longitud),
        )
        result.append(
            IncidentOfferRow(
                oportunidad_id=str(oportunidad.id),
                incidente_codigo=incidente.codigo,
                taller_id=str(taller.id),
                taller_nombre=taller.nombre_comercial,
                taller_direccion=taller.direccion,
                taller_telefono=taller.telefono,
                taller_latitud=float(taller.latitud) if taller.latitud is not None else None,
                taller_longitud=float(taller.longitud) if taller.longitud is not None else None,
                distancia_km=round(distance, 2),
                estado=oportunidad.estado,
            )
        )

    return result


@router.get("/vehiculos", response_model=list[VehicleRow])
def list_vehiculos(
    db: Session = Depends(get_db_session),
    tenant_id: UUID = Depends(get_request_tenant),
    current_user: Usuario = Depends(get_current_user),
) -> list[VehicleRow]:
    require_roles(current_user, {"conductor", "taller_admin", "admin"})

    conductor = _resolve_conductor_for_user(db, tenant_id, current_user)
    if conductor is None:
        return []

    rows = db.execute(
        select(Vehiculo)
        .where(
            Vehiculo.tenant_id == tenant_id,
            Vehiculo.conductor_id == conductor.id,
        )
        .order_by(Vehiculo.created_at.desc())
    ).scalars().all()

    return [
        VehicleRow(
            id=str(item.id),
            placa=item.placa,
            marca=item.marca,
            modelo=item.modelo,
            ano=item.ano,
            color=item.color,
        )
        for item in rows
    ]


@router.post("/vehiculos", response_model=VehicleRow)
def create_vehiculo(
    payload: VehicleCreateRequest,
    db: Session = Depends(get_db_session),
    tenant_id: UUID = Depends(get_request_tenant),
    current_user: Usuario = Depends(get_current_user),
) -> VehicleRow:
    require_roles(current_user, {"conductor", "taller_admin", "admin"})

    conductor = _resolve_conductor_for_user(db, tenant_id, current_user)
    if conductor is None:
        raise HTTPException(status_code=400, detail="No conductor available in tenant")

    normalized_placa = payload.placa.strip().upper()
    existing = db.execute(
        select(Vehiculo).where(
            Vehiculo.tenant_id == tenant_id,
            Vehiculo.placa == normalized_placa,
        )
    ).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(status_code=409, detail="Vehicle plate already exists")

    vehicle = Vehiculo(
        placa=normalized_placa,
        marca=payload.marca.strip(),
        modelo=payload.modelo.strip(),
        ano=payload.ano,
        color=payload.color.strip() if payload.color else None,
        conductor_id=conductor.id,
        tenant_id=tenant_id,
    )
    db.add(vehicle)
    db.commit()
    db.refresh(vehicle)

    return VehicleRow(
        id=str(vehicle.id),
        placa=vehicle.placa,
        marca=vehicle.marca,
        modelo=vehicle.modelo,
        ano=vehicle.ano,
        color=vehicle.color,
    )


@router.post("/incidentes/{codigo}/solicitudes/{oportunidad_id}/seleccionar")
def seleccionar_solicitud_incidente(
    codigo: str,
    oportunidad_id: UUID,
    db: Session = Depends(get_db_session),
    tenant_id: UUID = Depends(get_request_tenant),
    current_user: Usuario = Depends(get_current_user),
) -> dict:
    require_roles(current_user, {"conductor", "taller_admin", "admin"})

    incidente = db.execute(
        select(Incidente).where(Incidente.codigo == codigo, Incidente.tenant_id == tenant_id)
    ).scalar_one_or_none()
    if incidente is None:
        raise HTTPException(status_code=404, detail="Incident not found")

    selected = db.execute(
        select(OportunidadIncidente).where(
            OportunidadIncidente.id == oportunidad_id,
            OportunidadIncidente.incidente_id == incidente.id,
            OportunidadIncidente.tenant_id == tenant_id,
        )
    ).scalar_one_or_none()
    if selected is None:
        raise HTTPException(status_code=404, detail="Offer not found")

    if selected.estado not in {"ofrecida", "aceptada"}:
        raise HTTPException(status_code=400, detail="Selected offer is no longer available")

    offers = db.execute(
        select(OportunidadIncidente).where(
            OportunidadIncidente.incidente_id == incidente.id,
            OportunidadIncidente.tenant_id == tenant_id,
        )
    ).scalars().all()

    for offer in offers:
        if offer.id == selected.id:
            offer.estado = "aceptada"
            offer.respondida_en = func.now()
            incidente.taller_id = offer.taller_id
            incidente.estado_actual = "confirmado"
        elif offer.estado == "ofrecida":
            offer.estado = "rechazada"
            offer.respondida_en = func.now()

    db.commit()
    realtime_manager.publish_from_sync(
        str(tenant_id),
        "incidente.taller.seleccionado",
        f"Incidente {codigo} selecciono taller {selected.taller_id}",
    )
    return {"ok": True, "codigo": codigo, "oportunidad_id": str(selected.id), "estado": "confirmado"}


@router.post("/incidentes/{codigo}/cancelar", response_model=IncidentCancelResponse)
def cancelar_incidente(
    codigo: str,
    motivo: str = "cancelado_por_usuario",
    db: Session = Depends(get_db_session),
    tenant_id: UUID = Depends(get_request_tenant),
    current_user: Usuario = Depends(get_current_user),
) -> IncidentCancelResponse:
    require_roles(current_user, {"conductor", "taller_admin", "admin"})

    incidente = db.execute(
        select(Incidente).where(Incidente.codigo == codigo, Incidente.tenant_id == tenant_id)
    ).scalar_one_or_none()
    if incidente is None:
        raise HTTPException(status_code=404, detail="Incident not found")

    if incidente.estado_actual in {"resuelto", "cancelado"}:
        raise HTTPException(status_code=400, detail="Incident is already closed")

    offers = db.execute(
        select(OportunidadIncidente).where(
            OportunidadIncidente.incidente_id == incidente.id,
            OportunidadIncidente.tenant_id == tenant_id,
        )
    ).scalars().all()

    updated = 0
    for offer in offers:
        if offer.estado in {"ofrecida", "aceptada"}:
            offer.estado = "cancelada"
            offer.respondida_en = func.now()
            updated += 1

    incidente.estado_actual = "cancelado"
    incidente.finalizado_en = func.now()
    incidente.taller_id = None
    incidente.tecnico_id = None

    db.commit()
    realtime_manager.publish_from_sync(
        str(tenant_id),
        "incidente.cancelado",
        f"Incidente {codigo} cancelado ({motivo})",
    )

    return IncidentCancelResponse(
        ok=True,
        codigo=codigo,
        estado="cancelado",
        ofertas_actualizadas=updated,
    )


@router.post("/incidentes/{codigo}/reasignar", response_model=IncidentReassignResponse)
def reasignar_incidente_por_demora(
    codigo: str,
    motivo: str = "demora_tecnico",
    max_espera_min: int = 20,
    radio_km: float = 25,
    db: Session = Depends(get_db_session),
    tenant_id: UUID = Depends(get_request_tenant),
    current_user: Usuario = Depends(get_current_user),
) -> IncidentReassignResponse:
    require_roles(current_user, {"conductor", "taller_admin", "admin"})

    if max_espera_min < 5 or max_espera_min > 240:
        raise HTTPException(status_code=400, detail="max_espera_min must be between 5 and 240")
    if radio_km < 3 or radio_km > 50:
        raise HTTPException(status_code=400, detail="radio_km must be between 3 and 50")

    incidente = db.execute(
        select(Incidente).where(Incidente.codigo == codigo, Incidente.tenant_id == tenant_id)
    ).scalar_one_or_none()
    if incidente is None:
        raise HTTPException(status_code=404, detail="Incident not found")
    if incidente.estado_actual in {"resuelto", "cancelado"}:
        raise HTTPException(status_code=400, detail="Incident is already closed")

    offers = db.execute(
        select(OportunidadIncidente).where(
            OportunidadIncidente.incidente_id == incidente.id,
            OportunidadIncidente.tenant_id == tenant_id,
        )
    ).scalars().all()

    accepted_offer = next((row for row in offers if row.estado == "aceptada"), None)
    if accepted_offer is None:
        raise HTTPException(status_code=400, detail="Incident has no accepted workshop to reassign")

    reference_dt = accepted_offer.respondida_en or accepted_offer.ofrecida_en
    if motivo == "demora_tecnico" and reference_dt is not None:
        elapsed_min = (datetime.utcnow() - reference_dt).total_seconds() / 60
        if elapsed_min < max_espera_min:
            raise HTTPException(
                status_code=400,
                detail=f"Waiting time not reached yet ({int(elapsed_min)}m/{max_espera_min}m)",
            )

    required_specialty_id = incidente.especialidad_id
    existing_by_taller = {str(row.taller_id): row for row in offers}
    nearby_talleres = _find_eligible_workshops(
        db,
        tenant_id,
        float(incidente.latitud),
        float(incidente.longitud),
        radio_km,
        required_specialty_id,
        accepted_offer.taller_id,
    )

    possible_reoffers = 0
    for taller, _distance in nearby_talleres:
        existing = existing_by_taller.get(str(taller.id))
        if existing is None or existing.estado in {"rechazada", "cancelada", "expirada"}:
            possible_reoffers += 1

    if possible_reoffers == 0:
        raise HTTPException(status_code=400, detail="No alternative workshops available for reassignment")

    accepted_offer.estado = "rechazada"
    accepted_offer.respondida_en = func.now()

    reoffered = 0
    expires_at = datetime.utcnow() + timedelta(minutes=15)
    for taller, distance in nearby_talleres:
        existing = existing_by_taller.get(str(taller.id))
        if existing is None:
            db.add(
                OportunidadIncidente(
                    estado="ofrecida",
                    precio_estimado=max(120, round(distance * 22, 2)),
                    eta_minutos=max(10, int(distance * 2.8)),
                    ofrecida_en=datetime.utcnow(),
                    expira_en=expires_at,
                    incidente_id=incidente.id,
                    taller_id=taller.id,
                    tenant_id=tenant_id,
                )
            )
            reoffered += 1
            continue

        if existing.estado in {"rechazada", "cancelada", "expirada"}:
            existing.estado = "ofrecida"
            existing.precio_estimado = max(120, round(distance * 22, 2))
            existing.eta_minutos = max(10, int(distance * 2.8))
            existing.ofrecida_en = datetime.utcnow()
            existing.expira_en = expires_at
            existing.respondida_en = None
            reoffered += 1

    incidente.estado_actual = "reportado"
    incidente.taller_id = None
    incidente.tecnico_id = None
    incidente.asignado_en = None

    db.commit()
    realtime_manager.publish_from_sync(
        str(tenant_id),
        "incidente.reasignado",
        f"Incidente {codigo} reasignado ({motivo}) a {reoffered} talleres",
    )

    return IncidentReassignResponse(
        ok=True,
        codigo=codigo,
        estado=incidente.estado_actual,
        ofertas_reenviadas=reoffered,
    )


@router.get("/talleres-cercanos", response_model=list[NearbyWorkshopRow])
def list_talleres_cercanos(
    lat: float,
    lon: float,
    max_km: float = 30,
    limit: int = 5,
    db: Session = Depends(get_db_session),
    tenant_id: UUID = Depends(get_request_tenant),
    _: Usuario = Depends(get_current_user),
) -> list[NearbyWorkshopRow]:
    if max_km <= 0:
        raise HTTPException(status_code=400, detail="max_km must be positive")
    if limit <= 0 or limit > 20:
        raise HTTPException(status_code=400, detail="limit must be between 1 and 20")

    nearby_talleres = _find_eligible_workshops(db, tenant_id, lat, lon, max_km, None)
    nearby: list[NearbyWorkshopRow] = [
        NearbyWorkshopRow(
            id=str(taller.id),
            nombre_comercial=taller.nombre_comercial,
            direccion=taller.direccion,
            telefono=taller.telefono,
            distancia_km=round(distance, 2),
            latitud=float(taller.latitud) if taller.latitud is not None else None,
            longitud=float(taller.longitud) if taller.longitud is not None else None,
        )
        for taller, distance in nearby_talleres
    ]

    return nearby[:limit]


def _distance_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    earth_radius_km = 6371.0
    d_lat = math.radians(lat2 - lat1)
    d_lon = math.radians(lon2 - lon1)
    a = (
        math.sin(d_lat / 2) ** 2
        + math.cos(math.radians(lat1))
        * math.cos(math.radians(lat2))
        * math.sin(d_lon / 2) ** 2
    )
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return earth_radius_km * c


@router.get("/kpis", response_model=KpiResponse)
def get_kpis(
    db: Session = Depends(get_db_session),
    tenant_id: UUID = Depends(get_request_tenant),
    _: Usuario = Depends(get_current_user),
) -> KpiResponse:
    incidentes_activos = db.execute(
        select(func.count(Incidente.id)).where(
            Incidente.tenant_id == tenant_id,
            Incidente.estado_actual.in_(["reportado", "en_revision", "confirmado", "en_camino"]),
        )
    ).scalar_one()

    oportunidades_abiertas = db.execute(
        select(func.count(OportunidadIncidente.id)).where(
            OportunidadIncidente.tenant_id == tenant_id,
            OportunidadIncidente.estado == "ofrecida",
        )
    ).scalar_one()

    tecnicos_disponibles = db.execute(
        select(func.count(Tecnico.id)).where(
            Tecnico.tenant_id == tenant_id,
            Tecnico.estado_disponible.is_(True),
        )
    ).scalar_one()

    return KpiResponse(
        incidentes_activos=incidentes_activos,
        oportunidades_abiertas=oportunidades_abiertas,
        tecnicos_disponibles=tecnicos_disponibles,
    )


@router.get("/incidentes", response_model=list[IncidentRow])
def list_incidentes(
    db: Session = Depends(get_db_session),
    tenant_id: UUID = Depends(get_request_tenant),
    _: Usuario = Depends(get_current_user),
) -> list[IncidentRow]:
    from app.models import Conductor

    rows = db.execute(
        select(
            Incidente.codigo,
            Conductor.nombre_completo,
            Vehiculo.marca,
            Vehiculo.modelo,
            Incidente.tipo_problema,
            Incidente.estado_actual,
            Incidente.direccion_referencia,
            Incidente.prioridad,
        )
        .join(Conductor, Conductor.id == Incidente.conductor_id)
        .join(Vehiculo, Vehiculo.id == Incidente.vehiculo_id)
        .where(Incidente.tenant_id == tenant_id)
        .order_by(Incidente.solicitado_en.desc())
        .limit(100)
    ).all()

    return [
        IncidentRow(
            codigo=r[0],
            cliente=r[1],
            vehiculo=f"{r[2]} {r[3]}",
            problema=r[4],
            estado=r[5],
            zona=r[6],
            prioridad=r[7],
        )
        for r in rows
    ]


@router.get("/oportunidades", response_model=list[OpportunityRow])
def list_oportunidades(
    db: Session = Depends(get_db_session),
    tenant_id: UUID = Depends(get_request_tenant),
    _: Usuario = Depends(get_current_user),
) -> list[OpportunityRow]:
    from app.models import Especialidad

    rows = db.execute(
        select(
            OportunidadIncidente.id,
            Incidente.codigo,
            Incidente.direccion_referencia,
            Especialidad.nombre_servicio,
            OportunidadIncidente.precio_estimado,
            OportunidadIncidente.eta_minutos,
            OportunidadIncidente.estado,
        )
        .join(Incidente, Incidente.id == OportunidadIncidente.incidente_id)
        .join(Especialidad, Especialidad.id == Incidente.especialidad_id, isouter=True)
        .where(OportunidadIncidente.tenant_id == tenant_id)
        .order_by(OportunidadIncidente.ofrecida_en.desc())
        .limit(100)
    ).all()

    return [
        OpportunityRow(
            id=str(r[0]),
            incidente_codigo=r[1],
            zona=r[2],
            especialidad=r[3],
            estimado_bs=float(r[4]) if r[4] is not None else None,
            eta_min=r[5],
            estado=r[6],
        )
        for r in rows
    ]


@router.get("/vehiculos/{placa}/historial-clinico", response_model=list[VehicleClinicalHistoryRow])
def get_historial_clinico_vehiculo(
    placa: str,
    limit: int = 50,
    db: Session = Depends(get_db_session),
    tenant_id: UUID = Depends(get_request_tenant),
    current_user: Usuario = Depends(get_current_user),
) -> list[VehicleClinicalHistoryRow]:
    require_roles(current_user, {"conductor", "taller_admin", "admin", "tecnico"})

    if limit < 1 or limit > 300:
        raise HTTPException(status_code=400, detail="limit must be between 1 and 300")

    normalized_placa = placa.strip().upper()
    vehiculo = db.execute(
        select(Vehiculo).where(
            Vehiculo.tenant_id == tenant_id,
            Vehiculo.placa == normalized_placa,
        )
    ).scalar_one_or_none()
    if vehiculo is None:
        raise HTTPException(status_code=404, detail="Vehicle not found")

    rows = db.execute(
        select(
            Incidente.codigo,
            Vehiculo.placa,
            Vehiculo.marca,
            Vehiculo.modelo,
            Incidente.tipo_problema,
            Incidente.descripcion,
            Especialidad.nombre_servicio,
            Incidente.estado_actual,
            Incidente.prioridad,
            Incidente.direccion_referencia,
            Incidente.solicitado_en,
            Incidente.finalizado_en,
            Taller.nombre_comercial,
            Tecnico.nombre_completo,
            Transaccion.monto_total,
            Comision.monto_comision,
            Comprobante.numero,
        )
        .join(Vehiculo, Vehiculo.id == Incidente.vehiculo_id)
        .join(Especialidad, Especialidad.id == Incidente.especialidad_id, isouter=True)
        .join(Taller, Taller.id == Incidente.taller_id, isouter=True)
        .join(Tecnico, Tecnico.id == Incidente.tecnico_id, isouter=True)
        .join(Transaccion, Transaccion.incidente_id == Incidente.id, isouter=True)
        .join(Comision, Comision.transaccion_id == Transaccion.id, isouter=True)
        .join(Comprobante, Comprobante.transaccion_id == Transaccion.id, isouter=True)
        .where(
            Incidente.tenant_id == tenant_id,
            Incidente.vehiculo_id == vehiculo.id,
        )
        .order_by(Incidente.solicitado_en.desc())
        .limit(limit)
    ).all()

    return [
        VehicleClinicalHistoryRow(
            incidente_codigo=row[0],
            placa=row[1],
            vehiculo=f"{row[2]} {row[3]}",
            problema=row[4],
            descripcion=row[5],
            especialidad=row[6],
            estado=row[7],
            prioridad=row[8],
            zona=row[9],
            solicitado_en=row[10].isoformat() if row[10] else "",
            finalizado_en=row[11].isoformat() if row[11] else None,
            taller=row[12],
            tecnico=row[13],
            costo_total=float(row[14]) if row[14] is not None else None,
            comision=float(row[15]) if row[15] is not None else None,
            comprobante_numero=row[16],
        )
        for row in rows
    ]


@router.get("/metricas-rendimiento", response_model=PerformanceMetricsResponse)
def get_metricas_rendimiento(
    days: int = 30,
    db: Session = Depends(get_db_session),
    tenant_id: UUID = Depends(get_request_tenant),
    current_user: Usuario = Depends(get_current_user),
) -> PerformanceMetricsResponse:
    require_roles(current_user, {"admin", "taller_admin", "conductor"})

    if days < 1 or days > 365:
        raise HTTPException(status_code=400, detail="days must be between 1 and 365")

    since = datetime.utcnow() - timedelta(days=days)

    incidentes_totales = db.execute(
        select(func.count(Incidente.id)).where(
            Incidente.tenant_id == tenant_id,
            Incidente.solicitado_en >= since,
        )
    ).scalar_one()
    incidentes_resueltos = db.execute(
        select(func.count(Incidente.id)).where(
            Incidente.tenant_id == tenant_id,
            Incidente.solicitado_en >= since,
            Incidente.estado_actual == "resuelto",
        )
    ).scalar_one()
    incidentes_cancelados = db.execute(
        select(func.count(Incidente.id)).where(
            Incidente.tenant_id == tenant_id,
            Incidente.solicitado_en >= since,
            Incidente.estado_actual == "cancelado",
        )
    ).scalar_one()

    avg_resolution = db.execute(
        select(
            func.avg(
                func.extract("epoch", Incidente.finalizado_en - Incidente.solicitado_en) / 60.0
            )
        ).where(
            Incidente.tenant_id == tenant_id,
            Incidente.solicitado_en >= since,
            Incidente.finalizado_en.is_not(None),
            Incidente.estado_actual == "resuelto",
        )
    ).scalar_one()

    avg_acceptance = db.execute(
        select(
            func.avg(
                func.extract("epoch", OportunidadIncidente.respondida_en - OportunidadIncidente.ofrecida_en) / 60.0
            )
        ).where(
            OportunidadIncidente.tenant_id == tenant_id,
            OportunidadIncidente.ofrecida_en >= since,
            OportunidadIncidente.estado == "aceptada",
            OportunidadIncidente.respondida_en.is_not(None),
        )
    ).scalar_one()

    tecnico_rows = db.execute(
        select(
            Tecnico.nombre_completo,
            func.count(Incidente.id).label("asignados"),
            func.count(Incidente.id).filter(Incidente.estado_actual == "resuelto").label("resueltos"),
        )
        .join(Incidente, Incidente.tecnico_id == Tecnico.id, isouter=True)
        .where(
            Tecnico.tenant_id == tenant_id,
            func.coalesce(Incidente.solicitado_en, since) >= since,
        )
        .group_by(Tecnico.nombre_completo)
        .order_by(func.count(Incidente.id).desc(), Tecnico.nombre_completo.asc())
        .limit(10)
    ).all()

    fallas_rows = db.execute(
        select(
            Incidente.tipo_problema,
            func.count(Incidente.id).label("total"),
        )
        .where(
            Incidente.tenant_id == tenant_id,
            Incidente.solicitado_en >= since,
        )
        .group_by(Incidente.tipo_problema)
        .order_by(func.count(Incidente.id).desc(), Incidente.tipo_problema.asc())
        .limit(8)
    ).all()

    zonas_rows = db.execute(
        select(
            func.coalesce(Incidente.direccion_referencia, "Sin referencia").label("zona"),
            func.count(Incidente.id).label("total"),
        )
        .where(
            Incidente.tenant_id == tenant_id,
            Incidente.solicitado_en >= since,
        )
        .group_by(func.coalesce(Incidente.direccion_referencia, "Sin referencia"))
        .order_by(func.count(Incidente.id).desc())
        .limit(8)
    ).all()

    tecnicos = []
    for row in tecnico_rows:
        asignados = int(row[1] or 0)
        resueltos = int(row[2] or 0)
        tasa = round((resueltos / asignados) * 100, 2) if asignados > 0 else 0.0
        tecnicos.append(
            TechnicianPerformanceRow(
                tecnico=row[0],
                incidentes_asignados=asignados,
                incidentes_resueltos=resueltos,
                tasa_resolucion=tasa,
            )
        )

    tasa_general = round((incidentes_resueltos / incidentes_totales) * 100, 2) if incidentes_totales > 0 else 0.0

    return PerformanceMetricsResponse(
        periodo_dias=days,
        incidentes_totales=incidentes_totales,
        incidentes_resueltos=incidentes_resueltos,
        incidentes_cancelados=incidentes_cancelados,
        tasa_resolucion=tasa_general,
        tiempo_promedio_resolucion_min=round(float(avg_resolution or 0), 2),
        tiempo_promedio_aceptacion_min=round(float(avg_acceptance or 0), 2),
        tecnicos=tecnicos,
        fallas_frecuentes=[LabelCountRow(etiqueta=row[0], total=int(row[1])) for row in fallas_rows],
        zonas_frecuentes=[LabelCountRow(etiqueta=row[0], total=int(row[1])) for row in zonas_rows],
    )


@router.post("/oportunidades/{oportunidad_id}/aceptar")
def aceptar_oportunidad(
    oportunidad_id: UUID,
    db: Session = Depends(get_db_session),
    tenant_id: UUID = Depends(get_request_tenant),
    current_user: Usuario = Depends(get_current_user),
) -> dict:
    require_roles(current_user, {"taller_admin", "admin"})

    oportunidad = db.execute(
        select(OportunidadIncidente).where(
            OportunidadIncidente.id == oportunidad_id,
            OportunidadIncidente.tenant_id == tenant_id,
        )
    ).scalar_one_or_none()

    if oportunidad is None:
        raise HTTPException(status_code=404, detail="Opportunity not found")
    if oportunidad.estado != "ofrecida":
        raise HTTPException(status_code=400, detail="Opportunity is no longer open")

    alternatives = db.execute(
        select(OportunidadIncidente).where(
            OportunidadIncidente.incidente_id == oportunidad.incidente_id,
            OportunidadIncidente.tenant_id == tenant_id,
        )
    ).scalars().all()

    for item in alternatives:
        if item.id == oportunidad.id:
            item.estado = "aceptada"
            item.respondida_en = func.now()
        elif item.estado == "ofrecida":
            item.estado = "rechazada"
            item.respondida_en = func.now()

    incidente = db.execute(
        select(Incidente).where(Incidente.id == oportunidad.incidente_id)
    ).scalar_one_or_none()
    if incidente:
        incidente.estado_actual = "confirmado"
        incidente.taller_id = oportunidad.taller_id

    db.commit()
    realtime_manager.publish_from_sync(str(tenant_id), "oportunidad.aceptada", f"Oportunidad {oportunidad_id} aceptada")
    return {"ok": True, "estado": "aceptada"}


@router.post("/oportunidades/{oportunidad_id}/rechazar")
def rechazar_oportunidad(
    oportunidad_id: UUID,
    db: Session = Depends(get_db_session),
    tenant_id: UUID = Depends(get_request_tenant),
    current_user: Usuario = Depends(get_current_user),
) -> dict:
    require_roles(current_user, {"taller_admin", "admin"})

    oportunidad = db.execute(
        select(OportunidadIncidente).where(
            OportunidadIncidente.id == oportunidad_id,
            OportunidadIncidente.tenant_id == tenant_id,
        )
    ).scalar_one_or_none()

    if oportunidad is None:
        raise HTTPException(status_code=404, detail="Opportunity not found")
    if oportunidad.estado != "ofrecida":
        raise HTTPException(status_code=400, detail="Opportunity is no longer open")

    oportunidad.estado = "rechazada"
    oportunidad.respondida_en = func.now()
    db.commit()
    realtime_manager.publish_from_sync(str(tenant_id), "oportunidad.rechazada", f"Oportunidad {oportunidad_id} rechazada")
    return {"ok": True, "estado": "rechazada"}


@router.get("/equipo", response_model=list[TechnicianRow])
def list_equipo(
    db: Session = Depends(get_db_session),
    tenant_id: UUID = Depends(get_request_tenant),
    _: Usuario = Depends(get_current_user),
) -> list[TechnicianRow]:
    rows = db.execute(
        select(
            Tecnico.id,
            Tecnico.nombre_completo,
            Tecnico.estado_disponible,
            func.count(Incidente.id).label("asignaciones_hoy"),
        )
        .join(
            Incidente,
            and_(
                Incidente.tecnico_id == Tecnico.id,
                func.date(Incidente.solicitado_en) == func.current_date(),
            ),
            isouter=True,
        )
        .where(Tecnico.tenant_id == tenant_id)
        .group_by(Tecnico.id, Tecnico.nombre_completo, Tecnico.estado_disponible)
        .order_by(Tecnico.nombre_completo.asc())
    ).all()

    return [
        TechnicianRow(
            id=str(r[0]),
            nombre=r[1],
            especialidad=None,
            disponible=r[2],
            asignaciones_hoy=r[3],
        )
        for r in rows
    ]


@router.patch("/equipo/{tecnico_id}/disponibilidad")
def update_disponibilidad_tecnico(
    tecnico_id: UUID,
    disponible: bool,
    db: Session = Depends(get_db_session),
    tenant_id: UUID = Depends(get_request_tenant),
    current_user: Usuario = Depends(get_current_user),
) -> dict:
    require_roles(current_user, {"taller_admin", "admin"})

    tecnico = db.execute(
        select(Tecnico).where(Tecnico.id == tecnico_id, Tecnico.tenant_id == tenant_id)
    ).scalar_one_or_none()
    if tecnico is None:
        raise HTTPException(status_code=404, detail="Technician not found")

    tecnico.estado_disponible = disponible
    db.commit()
    realtime_manager.publish_from_sync(str(tenant_id), "tecnico.disponibilidad", f"Tecnico {tecnico.nombre_completo} -> {disponible}")
    return {"ok": True, "disponible": tecnico.estado_disponible}


@router.patch("/incidentes/{codigo}/estado")
def update_incidente_estado(
    codigo: str,
    estado: str,
    db: Session = Depends(get_db_session),
    tenant_id: UUID = Depends(get_request_tenant),
    current_user: Usuario = Depends(get_current_user),
) -> dict:
    require_roles(current_user, {"taller_admin", "tecnico", "admin"})

    allowed_status = {"reportado", "en_revision", "confirmado", "en_camino", "resuelto", "cancelado"}
    if estado not in allowed_status:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid status. Allowed: {sorted(allowed_status)}",
        )

    incidente = db.execute(
        select(Incidente).where(Incidente.codigo == codigo, Incidente.tenant_id == tenant_id)
    ).scalar_one_or_none()
    if incidente is None:
        raise HTTPException(status_code=404, detail="Incident not found")

    incidente.estado_actual = estado
    if estado in {"resuelto", "cancelado"}:
        incidente.finalizado_en = func.now()

    db.commit()
    realtime_manager.publish_from_sync(str(tenant_id), "incidente.estado", f"Incidente {codigo} -> {estado}")
    return {"ok": True, "codigo": codigo, "estado": estado}


def _resolve_conductor_for_user(db: Session, tenant_id: UUID, current_user: Usuario) -> Conductor | None:
    conductor = db.execute(
        select(Conductor).where(
            Conductor.tenant_id == tenant_id,
            Conductor.usuario_id == current_user.id,
        )
    ).scalar_one_or_none()
    if conductor is not None:
        return conductor

    return db.execute(
        select(Conductor).where(Conductor.tenant_id == tenant_id).limit(1)
    ).scalar_one_or_none()


def _find_eligible_workshops(
    db: Session,
    tenant_id: UUID,
    lat: float,
    lon: float,
    max_km: float,
    required_specialty_id: UUID | None,
    excluded_taller_id: UUID | None = None,
) -> list[tuple[Taller, float]]:
    tech_taller_subquery = (
        select(Tecnico.taller_id)
        .where(
            Tecnico.tenant_id == tenant_id,
            Tecnico.activo.is_(True),
            Tecnico.estado_disponible.is_(True),
        )
        .distinct()
    )

    query = select(Taller).where(
        Taller.tenant_id == tenant_id,
        Taller.activo.is_(True),
        Taller.latitud.is_not(None),
        Taller.longitud.is_not(None),
        Taller.id.in_(tech_taller_subquery),
    )

    if excluded_taller_id is not None:
        query = query.where(Taller.id != excluded_taller_id)

    if required_specialty_id is not None:
        query = query.join(
            taller_especialidad,
            and_(
                taller_especialidad.c.taller_id == Taller.id,
                taller_especialidad.c.tenant_id == tenant_id,
            ),
        ).where(taller_especialidad.c.especialidad_id == required_specialty_id)

    talleres = db.execute(query).scalars().all()

    nearby_talleres: list[tuple[Taller, float]] = []
    for taller in talleres:
        distance = _distance_km(lat, lon, float(taller.latitud), float(taller.longitud))
        if distance <= max_km:
            nearby_talleres.append((taller, distance))

    nearby_talleres.sort(key=lambda item: item[1])
    return nearby_talleres


def _resolve_required_specialty(
    db: Session,
    tenant_id: UUID,
    explicit_specialty: str | None,
    tipo_problema: str,
    descripcion: str | None,
) -> Especialidad | None:
    if explicit_specialty:
        return db.execute(
            select(Especialidad).where(
                Especialidad.tenant_id == tenant_id,
                func.lower(Especialidad.nombre_servicio) == explicit_specialty.strip().lower(),
            )
        ).scalar_one_or_none()

    text = f"{tipo_problema} {descripcion or ''}".lower()
    keywords = ["mecanica"]
    if any(token in text for token in ["bateria", "alternador", "electr", "sensor"]):
        keywords = ["electro", "electron", "electromecanica"]
    elif any(token in text for token in ["llanta", "neumatic", "pinch"]):
        keywords = ["llanter", "neumatic"]
    elif any(token in text for token in ["chapa", "carroceria", "pintura", "choque"]):
        keywords = ["chaper", "carrocer", "pintura"]
    elif any(token in text for token in ["grua", "remol", "arrastre"]):
        keywords = ["grua", "remol"]

    for keyword in keywords:
        matched = db.execute(
            select(Especialidad).where(
                Especialidad.tenant_id == tenant_id,
                Especialidad.nombre_servicio.ilike(f"%{keyword}%"),
            )
        ).scalar_one_or_none()
        if matched is not None:
            return matched

    return db.execute(
        select(Especialidad).where(
            Especialidad.tenant_id == tenant_id,
            Especialidad.nombre_servicio.ilike("%mecanica%"),
        ).limit(1)
    ).scalar_one_or_none()
