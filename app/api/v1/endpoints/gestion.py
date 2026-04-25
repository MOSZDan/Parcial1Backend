from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db_session, get_request_tenant, require_roles
from app.core import get_password_hash
from app.core.realtime import realtime_manager
from app.models import Especialidad, Rol, Tecnico, Usuario
from app.schemas import (
    EspecialidadCreate,
    EspecialidadRow,
    EspecialidadUpdate,
    TecnicoAdminRow,
    TecnicoCreate,
    TecnicoUpdate,
)

router = APIRouter(prefix="/gestion")


@router.get("/tecnicos", response_model=list[TecnicoAdminRow])
def list_tecnicos(
    db: Session = Depends(get_db_session),
    tenant_id: UUID = Depends(get_request_tenant),
    current_user: Usuario = Depends(get_current_user),
) -> list[TecnicoAdminRow]:
    require_roles(current_user, {"admin", "taller_admin"})

    rows = db.execute(
        select(Tecnico, Usuario.correo)
        .join(Usuario, Usuario.id == Tecnico.usuario_id)
        .where(Tecnico.tenant_id == tenant_id)
        .order_by(Tecnico.created_at.desc())
    ).all()

    return [
        TecnicoAdminRow(
            id=t.id,
            nombre_completo=t.nombre_completo,
            telefono=t.telefono,
            correo=correo,
            estado_disponible=t.estado_disponible,
            activo=t.activo,
            created_at=t.created_at,
        )
        for t, correo in rows
    ]


@router.post("/tecnicos", response_model=TecnicoAdminRow)
def create_tecnico(
    payload: TecnicoCreate,
    db: Session = Depends(get_db_session),
    tenant_id: UUID = Depends(get_request_tenant),
    current_user: Usuario = Depends(get_current_user),
) -> TecnicoAdminRow:
    require_roles(current_user, {"admin", "taller_admin"})

    role_tecnico = db.execute(select(Rol).where(Rol.nombre == "tecnico")).scalar_one_or_none()
    if role_tecnico is None:
        raise HTTPException(status_code=404, detail="Role tecnico not found")

    if db.execute(select(Usuario).where(Usuario.correo == payload.email)).scalar_one_or_none():
        raise HTTPException(status_code=409, detail="Email already exists")

    taller_id = _pick_taller_for_tenant(db, tenant_id)

    user = Usuario(
        correo=payload.email,
        contrasena=get_password_hash(payload.password),
        estado="activo",
        fecha_registro=datetime.utcnow(),
        rol_id=role_tecnico.id,
        organizacion_id=tenant_id,
        tenant_id=tenant_id,
    )
    db.add(user)

    try:
        db.flush()
        tecnico = Tecnico(
            nombre_completo=payload.nombre_completo,
            telefono=payload.telefono,
            estado_disponible=True,
            activo=True,
            usuario_id=user.id,
            taller_id=taller_id,
            tenant_id=tenant_id,
        )
        db.add(tecnico)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Could not create technician") from exc

    db.refresh(tecnico)
    realtime_manager.publish_from_sync(str(tenant_id), "tecnico.created", f"Tecnico {tecnico.nombre_completo} creado")
    return TecnicoAdminRow(
        id=tecnico.id,
        nombre_completo=tecnico.nombre_completo,
        telefono=tecnico.telefono,
        correo=user.correo,
        estado_disponible=tecnico.estado_disponible,
        activo=tecnico.activo,
        created_at=tecnico.created_at,
    )


@router.patch("/tecnicos/{tecnico_id}", response_model=TecnicoAdminRow)
def update_tecnico(
    tecnico_id: UUID,
    payload: TecnicoUpdate,
    db: Session = Depends(get_db_session),
    tenant_id: UUID = Depends(get_request_tenant),
    current_user: Usuario = Depends(get_current_user),
) -> TecnicoAdminRow:
    require_roles(current_user, {"admin", "taller_admin"})

    tecnico = db.execute(
        select(Tecnico).where(Tecnico.id == tecnico_id, Tecnico.tenant_id == tenant_id)
    ).scalar_one_or_none()
    if tecnico is None:
        raise HTTPException(status_code=404, detail="Technician not found")

    if payload.nombre_completo is not None:
        tecnico.nombre_completo = payload.nombre_completo
    if payload.telefono is not None:
        tecnico.telefono = payload.telefono
    if payload.estado_disponible is not None:
        tecnico.estado_disponible = payload.estado_disponible
    if payload.activo is not None:
        tecnico.activo = payload.activo

    db.commit()
    correo = db.execute(select(Usuario.correo).where(Usuario.id == tecnico.usuario_id)).scalar_one()
    realtime_manager.publish_from_sync(str(tenant_id), "tecnico.updated", f"Tecnico {tecnico.nombre_completo} actualizado")
    return TecnicoAdminRow(
        id=tecnico.id,
        nombre_completo=tecnico.nombre_completo,
        telefono=tecnico.telefono,
        correo=correo,
        estado_disponible=tecnico.estado_disponible,
        activo=tecnico.activo,
        created_at=tecnico.created_at,
    )


@router.delete("/tecnicos/{tecnico_id}")
def disable_tecnico(
    tecnico_id: UUID,
    db: Session = Depends(get_db_session),
    tenant_id: UUID = Depends(get_request_tenant),
    current_user: Usuario = Depends(get_current_user),
) -> dict:
    require_roles(current_user, {"admin", "taller_admin"})

    tecnico = db.execute(
        select(Tecnico).where(Tecnico.id == tecnico_id, Tecnico.tenant_id == tenant_id)
    ).scalar_one_or_none()
    if tecnico is None:
        raise HTTPException(status_code=404, detail="Technician not found")

    tecnico.activo = False
    tecnico.estado_disponible = False
    db.commit()
    realtime_manager.publish_from_sync(str(tenant_id), "tecnico.disabled", f"Tecnico {tecnico.nombre_completo} deshabilitado")
    return {"ok": True}


@router.get("/especialidades", response_model=list[EspecialidadRow])
def list_especialidades(
    db: Session = Depends(get_db_session),
    tenant_id: UUID = Depends(get_request_tenant),
    current_user: Usuario = Depends(get_current_user),
) -> list[EspecialidadRow]:
    require_roles(current_user, {"admin", "taller_admin", "tecnico"})

    rows = db.execute(
        select(Especialidad)
        .where(Especialidad.tenant_id == tenant_id)
        .order_by(Especialidad.nombre_servicio.asc())
    ).scalars().all()
    return [EspecialidadRow(id=e.id, nombre_servicio=e.nombre_servicio, descripcion=e.descripcion) for e in rows]


@router.post("/especialidades", response_model=EspecialidadRow)
def create_especialidad(
    payload: EspecialidadCreate,
    db: Session = Depends(get_db_session),
    tenant_id: UUID = Depends(get_request_tenant),
    current_user: Usuario = Depends(get_current_user),
) -> EspecialidadRow:
    require_roles(current_user, {"admin", "taller_admin"})

    existing = db.execute(
        select(Especialidad).where(
            Especialidad.tenant_id == tenant_id,
            Especialidad.nombre_servicio == payload.nombre_servicio,
        )
    ).scalar_one_or_none()
    if existing:
        raise HTTPException(status_code=409, detail="Specialty already exists")

    especialidad = Especialidad(
        tenant_id=tenant_id,
        nombre_servicio=payload.nombre_servicio,
        descripcion=payload.descripcion,
    )
    db.add(especialidad)
    db.commit()
    db.refresh(especialidad)
    realtime_manager.publish_from_sync(str(tenant_id), "especialidad.created", f"Especialidad {especialidad.nombre_servicio} creada")
    return EspecialidadRow(id=especialidad.id, nombre_servicio=especialidad.nombre_servicio, descripcion=especialidad.descripcion)


@router.patch("/especialidades/{especialidad_id}", response_model=EspecialidadRow)
def update_especialidad(
    especialidad_id: UUID,
    payload: EspecialidadUpdate,
    db: Session = Depends(get_db_session),
    tenant_id: UUID = Depends(get_request_tenant),
    current_user: Usuario = Depends(get_current_user),
) -> EspecialidadRow:
    require_roles(current_user, {"admin", "taller_admin"})

    especialidad = db.execute(
        select(Especialidad).where(Especialidad.id == especialidad_id, Especialidad.tenant_id == tenant_id)
    ).scalar_one_or_none()
    if especialidad is None:
        raise HTTPException(status_code=404, detail="Specialty not found")

    if payload.nombre_servicio is not None:
        especialidad.nombre_servicio = payload.nombre_servicio
    if payload.descripcion is not None:
        especialidad.descripcion = payload.descripcion

    db.commit()
    realtime_manager.publish_from_sync(str(tenant_id), "especialidad.updated", f"Especialidad {especialidad.nombre_servicio} actualizada")
    return EspecialidadRow(id=especialidad.id, nombre_servicio=especialidad.nombre_servicio, descripcion=especialidad.descripcion)


@router.delete("/especialidades/{especialidad_id}")
def delete_especialidad(
    especialidad_id: UUID,
    db: Session = Depends(get_db_session),
    tenant_id: UUID = Depends(get_request_tenant),
    current_user: Usuario = Depends(get_current_user),
) -> dict:
    require_roles(current_user, {"admin", "taller_admin"})

    especialidad = db.execute(
        select(Especialidad).where(Especialidad.id == especialidad_id, Especialidad.tenant_id == tenant_id)
    ).scalar_one_or_none()
    if especialidad is None:
        raise HTTPException(status_code=404, detail="Specialty not found")

    db.delete(especialidad)
    db.commit()
    realtime_manager.publish_from_sync(str(tenant_id), "especialidad.deleted", "Especialidad eliminada")
    return {"ok": True}


def _pick_taller_for_tenant(db: Session, tenant_id: UUID) -> UUID:
    from app.models import Taller

    taller = db.execute(select(Taller.id).where(Taller.tenant_id == tenant_id).limit(1)).scalar_one_or_none()
    if not taller:
        raise HTTPException(status_code=400, detail="No workshop found for this tenant")
    return taller
