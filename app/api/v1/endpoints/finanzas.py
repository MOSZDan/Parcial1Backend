from datetime import datetime
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db_session, get_request_tenant, require_roles
from app.core.realtime import realtime_manager
from app.models import Comision, Comprobante, Incidente, Transaccion, Usuario
from app.schemas import FinanzasResumen, RegistrarTransaccionRequest, TransaccionRow

router = APIRouter(prefix="/finanzas")


@router.get("/resumen", response_model=FinanzasResumen)
def get_resumen_finanzas(
    db: Session = Depends(get_db_session),
    tenant_id: UUID = Depends(get_request_tenant),
    current_user: Usuario = Depends(get_current_user),
) -> FinanzasResumen:
    require_roles(current_user, {"admin", "taller_admin"})

    total_transacciones = db.execute(
        select(func.count(Transaccion.id)).where(Transaccion.tenant_id == tenant_id)
    ).scalar_one()
    monto_total = db.execute(
        select(func.coalesce(func.sum(Transaccion.monto_total), 0)).where(Transaccion.tenant_id == tenant_id)
    ).scalar_one()
    monto_comisiones = db.execute(
        select(func.coalesce(func.sum(Comision.monto_comision), 0)).where(Comision.tenant_id == tenant_id)
    ).scalar_one()
    monto_neto = db.execute(
        select(func.coalesce(func.sum(Comision.monto_neto_taller), 0)).where(Comision.tenant_id == tenant_id)
    ).scalar_one()
    pendientes = db.execute(
        select(func.count(Comision.id)).where(Comision.tenant_id == tenant_id, Comision.liquidada.is_(False))
    ).scalar_one()

    return FinanzasResumen(
        total_transacciones=total_transacciones,
        monto_total=float(monto_total),
        monto_comisiones=float(monto_comisiones),
        monto_neto_talleres=float(monto_neto),
        pendientes_liquidacion=pendientes,
    )


@router.get("/transacciones", response_model=list[TransaccionRow])
def list_transacciones(
    db: Session = Depends(get_db_session),
    tenant_id: UUID = Depends(get_request_tenant),
    current_user: Usuario = Depends(get_current_user),
) -> list[TransaccionRow]:
    require_roles(current_user, {"admin", "taller_admin"})

    rows = db.execute(
        select(Transaccion, Incidente.codigo, Comision, Comprobante)
        .join(Incidente, Incidente.id == Transaccion.incidente_id)
        .join(Comision, Comision.transaccion_id == Transaccion.id, isouter=True)
        .join(Comprobante, Comprobante.transaccion_id == Transaccion.id, isouter=True)
        .where(Transaccion.tenant_id == tenant_id)
        .order_by(Transaccion.created_at.desc())
    ).all()

    result: list[TransaccionRow] = []
    for transaccion, codigo, comision, comprobante in rows:
        result.append(
            TransaccionRow(
                id=transaccion.id,
                referencia=transaccion.referencia,
                estado=transaccion.estado,
                metodo_pago=transaccion.metodo_pago,
                moneda=transaccion.moneda,
                monto_total=float(transaccion.monto_total),
                pagado_en=transaccion.pagado_en,
                incidente_codigo=codigo,
                comision=float(comision.monto_comision) if comision else None,
                neto_taller=float(comision.monto_neto_taller) if comision else None,
                comprobante_numero=comprobante.numero if comprobante else None,
            )
        )
    return result


@router.post("/transacciones", response_model=TransaccionRow)
def registrar_transaccion(
    payload: RegistrarTransaccionRequest,
    db: Session = Depends(get_db_session),
    tenant_id: UUID = Depends(get_request_tenant),
    current_user: Usuario = Depends(get_current_user),
) -> TransaccionRow:
    require_roles(current_user, {"admin", "taller_admin"})

    incidente = db.execute(
        select(Incidente).where(Incidente.codigo == payload.incidente_codigo, Incidente.tenant_id == tenant_id)
    ).scalar_one_or_none()
    if incidente is None:
        raise HTTPException(status_code=404, detail="Incident not found")

    referencia = f"TX-{uuid4().hex[:10].upper()}"
    transaccion = Transaccion(
        referencia=referencia,
        metodo_pago=payload.metodo_pago,
        estado="pagado",
        moneda=payload.moneda,
        monto_total=payload.monto_total,
        pagado_en=datetime.utcnow(),
        incidente_id=incidente.id,
        tenant_id=tenant_id,
    )
    db.add(transaccion)
    db.flush()

    monto_comision = round(payload.monto_total * 0.10, 2)
    monto_neto = round(payload.monto_total - monto_comision, 2)

    comision = Comision(
        porcentaje=10.00,
        monto_comision=monto_comision,
        monto_neto_taller=monto_neto,
        liquidada=False,
        calculada_en=datetime.utcnow(),
        transaccion_id=transaccion.id,
        tenant_id=tenant_id,
    )
    db.add(comision)

    comprobante = Comprobante(
        numero=f"CMP-{uuid4().hex[:8].upper()}",
        url_pdf=None,
        emitido_en=datetime.utcnow(),
        transaccion_id=transaccion.id,
        tenant_id=tenant_id,
    )
    db.add(comprobante)

    incidente.estado_actual = "resuelto"
    incidente.finalizado_en = datetime.utcnow()

    db.commit()
    db.refresh(transaccion)
    db.refresh(comision)
    db.refresh(comprobante)

    realtime_manager.publish_from_sync(
        str(tenant_id),
        "finanzas.transaccion_registrada",
        f"Transaccion {transaccion.referencia} registrada",
    )

    return TransaccionRow(
        id=transaccion.id,
        referencia=transaccion.referencia,
        estado=transaccion.estado,
        metodo_pago=transaccion.metodo_pago,
        moneda=transaccion.moneda,
        monto_total=float(transaccion.monto_total),
        pagado_en=transaccion.pagado_en,
        incidente_codigo=incidente.codigo,
        comision=float(comision.monto_comision),
        neto_taller=float(comision.monto_neto_taller),
        comprobante_numero=comprobante.numero,
    )


@router.post("/transacciones/{transaccion_id}/liquidar")
def liquidar_comision(
    transaccion_id: UUID,
    db: Session = Depends(get_db_session),
    tenant_id: UUID = Depends(get_request_tenant),
    current_user: Usuario = Depends(get_current_user),
) -> dict:
    require_roles(current_user, {"admin", "taller_admin"})

    comision = db.execute(
        select(Comision)
        .join(Transaccion, Transaccion.id == Comision.transaccion_id)
        .where(Transaccion.id == transaccion_id, Comision.tenant_id == tenant_id)
    ).scalar_one_or_none()

    if comision is None:
        raise HTTPException(status_code=404, detail="Commission record not found")

    comision.liquidada = True
    db.commit()
    realtime_manager.publish_from_sync(str(tenant_id), "finanzas.comision_liquidada", f"Comision de {transaccion_id} liquidada")
    return {"ok": True}
