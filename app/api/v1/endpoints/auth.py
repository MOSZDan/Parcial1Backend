from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db_session, get_request_tenant
from app.core import (
    create_access_token,
    create_refresh_token,
    get_password_hash,
    verify_password,
)
from app.models import Conductor, Rol, Tecnico, Usuario
from app.schemas import (
    ConductorLoginRequest,
    LoginRequest,
    RegisterAffiliateRequest,
    RegisterConductorRequest,
    TokenResponse,
    UserMeResponse,
)

router = APIRouter(prefix="/auth")


@router.post("/login", response_model=TokenResponse)
def login_affiliate(
    payload: LoginRequest,
    tenant_id: UUID = Depends(get_request_tenant),
    db: Session = Depends(get_db_session),
) -> TokenResponse:
    user = db.execute(
        select(Usuario).where(
            Usuario.correo == payload.email,
            Usuario.tenant_id == tenant_id,
        )
    ).scalar_one_or_none()

    if user is None or not verify_password(payload.password, user.contrasena):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials",
        )

    if user.estado != "activo":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User is not active",
        )

    role_name = user.rol.nombre if user.rol else "unknown"
    access_token = create_access_token(str(user.id), str(tenant_id))
    refresh_token = create_refresh_token(str(user.id), str(tenant_id))

    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        tenant_id=tenant_id,
        user_id=user.id,
        role=role_name,
    )


@router.post("/register-affiliate", response_model=UserMeResponse)
def register_affiliate(
    payload: RegisterAffiliateRequest,
    tenant_id: UUID = Depends(get_request_tenant),
    db: Session = Depends(get_db_session),
) -> UserMeResponse:
    role = db.execute(select(Rol).where(Rol.nombre == payload.role)).scalar_one_or_none()
    if role is None:
        raise HTTPException(status_code=404, detail="Role not found")

    existing = db.execute(select(Usuario).where(Usuario.correo == payload.email)).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(status_code=409, detail="Email already exists")

    user = Usuario(
        correo=payload.email,
        contrasena=get_password_hash(payload.password),
        estado="activo",
        fecha_registro=datetime.utcnow(),
        rol_id=role.id,
        organizacion_id=tenant_id,
        tenant_id=tenant_id,
    )
    db.add(user)

    try:
        db.flush()

        if payload.role == "tecnico":
            tecnico = Tecnico(
                nombre_completo=payload.nombre_completo,
                telefono=payload.telefono,
                estado_disponible=True,
                activo=True,
                usuario_id=user.id,
                taller_id=_pick_taller_for_tenant(db, tenant_id),
                tenant_id=tenant_id,
            )
            db.add(tecnico)

        if payload.role == "admin":
            conductor_shadow = Conductor(
                nombre_completo=payload.nombre_completo,
                telefono=payload.telefono,
                licencia=f"ADM-{str(user.id)[:8]}",
                activo=True,
                usuario_id=user.id,
                tenant_id=tenant_id,
            )
            db.add(conductor_shadow)

        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Unable to create user") from exc

    db.refresh(user)
    return UserMeResponse(
        user_id=user.id,
        email=user.correo,
        role=role.nombre,
        tenant_id=tenant_id,
        estado=user.estado,
        fecha_registro=user.fecha_registro,
    )


@router.get("/me", response_model=UserMeResponse)
def get_me(
    current_user: Usuario = Depends(get_current_user),
    tenant_id: UUID = Depends(get_request_tenant),
) -> UserMeResponse:
    role_name = current_user.rol.nombre if current_user.rol else "unknown"
    return UserMeResponse(
        user_id=current_user.id,
        email=current_user.correo,
        role=role_name,
        tenant_id=tenant_id,
        estado=current_user.estado,
        fecha_registro=current_user.fecha_registro,
    )


def _get_platform_tenant(db: Session) -> UUID:
    from app.models import Organizacion
    tenant = db.execute(
        select(Organizacion).where(Organizacion.email == "plataforma@resqauto.com")
    ).scalar_one_or_none()
    if tenant is None:
        raise HTTPException(status_code=500, detail="Platform tenant not found")
    return tenant.id


@router.post("/register-conductor", response_model=UserMeResponse)
def register_conductor(
    payload: RegisterConductorRequest,
    db: Session = Depends(get_db_session),
) -> UserMeResponse:
    platform_tenant_id = _get_platform_tenant(db)

    role = db.execute(select(Rol).where(Rol.nombre == "conductor")).scalar_one_or_none()
    if role is None:
        raise HTTPException(status_code=500, detail="Role conductor not found")

    existing = db.execute(select(Usuario).where(Usuario.correo == payload.email)).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(status_code=409, detail="Email already exists")

    user = Usuario(
        correo=payload.email,
        contrasena=get_password_hash(payload.password),
        estado="activo",
        fecha_registro=datetime.utcnow(),
        rol_id=role.id,
        organizacion_id=platform_tenant_id,
        tenant_id=platform_tenant_id,
    )
    db.add(user)

    try:
        db.flush()

        conductor = Conductor(
            nombre_completo=payload.nombre_completo,
            telefono=payload.telefono,
            activo=True,
            usuario_id=user.id,
            tenant_id=platform_tenant_id,
        )
        db.add(conductor)

        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Unable to create user") from exc

    db.refresh(user)
    return UserMeResponse(
        user_id=user.id,
        email=user.correo,
        role=role.nombre,
        tenant_id=platform_tenant_id,
        estado=user.estado,
        fecha_registro=user.fecha_registro,
    )


@router.post("/login-conductor", response_model=TokenResponse)
def login_conductor(
    payload: ConductorLoginRequest,
    db: Session = Depends(get_db_session),
) -> TokenResponse:
    platform_tenant_id = _get_platform_tenant(db)

    user = db.execute(
        select(Usuario).where(
            Usuario.correo == payload.email,
            Usuario.tenant_id == platform_tenant_id,
        )
    ).scalar_one_or_none()

    if user is None or not verify_password(payload.password, user.contrasena):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials",
        )

    if user.estado != "activo":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User is not active",
        )

    if user.rol.nombre != "conductor":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User is not a conductor",
        )

    role_name = user.rol.nombre
    access_token = create_access_token(str(user.id), str(platform_tenant_id))
    refresh_token = create_refresh_token(str(user.id), str(platform_tenant_id))

    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        tenant_id=platform_tenant_id,
        user_id=user.id,
        role=role_name,
    )


def _pick_taller_for_tenant(db: Session, tenant_id: UUID) -> UUID:
    from app.models import Taller

    taller = db.execute(
        select(Taller).where(Taller.tenant_id == tenant_id).limit(1)
    ).scalar_one_or_none()

    if not taller:
        raise HTTPException(
            status_code=400,
            detail="No workshop found in this tenant. Create one before adding technicians.",
        )
    return taller.id
