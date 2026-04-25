from datetime import datetime
from uuid import uuid4

from sqlalchemy import delete, insert, select
from sqlalchemy.orm import Session

from app.core import get_password_hash
from app.db.session import engine
from app.models import (
    Comision,
    Comprobante,
    Conductor,
    DiagnosticoIA,
    Especialidad,
    EvidenciaMultimedia,
    HistorialIncidente,
    Incidente,
    OportunidadIncidente,
    Organizacion,
    Rol,
    Taller,
    Tecnico,
    Transaccion,
    Usuario,
    Vehiculo,
    taller_especialidad,
)


SCZ_WORKSHOPS = [
    ("Taller Central SCZ", "Av. Banzer, Santa Cruz", -17.7670, -63.1821, "contacto@tallercentral.com", "70000001"),
    ("Taller Equipetrol Norte", "4to Anillo, Equipetrol", -17.7602, -63.1955, "equipetrol@resqauto.com", "70000011"),
    ("Taller Doble Via Guardia", "Doble Via La Guardia Km 6", -17.8343, -63.2207, "guardia@resqauto.com", "70000012"),
    ("Taller Plan 3000", "Av. Paurito, Plan 3000", -17.8446, -63.1512, "plan3000@resqauto.com", "70000013"),
    ("Taller Villa 1ro de Mayo", "Av. Cumavi, Villa 1ro de Mayo", -17.8018, -63.1164, "v1mayo@resqauto.com", "70000014"),
]


def seed() -> None:
    with Session(engine) as db:
        tenant = _ensure_tenant(db)
        platform_tenant = _ensure_platform_tenant(db)
        role_taller_admin, role_tecnico, role_conductor = _ensure_roles(db)

        _reset_operational_data(db, tenant.id)
        _reset_taller_data(db, tenant.id)
        _reset_operational_data(db, platform_tenant.id)

        main_admin = _ensure_main_affiliate_user(db, tenant.id, role_taller_admin.id)
        talleres = _ensure_workshops(db, tenant.id, role_taller_admin.id, main_admin.id)

        specialty = _ensure_specialty(db, tenant.id)
        _link_workshops_to_specialty(db, tenant.id, talleres, specialty.id)
        _ensure_technicians(db, tenant.id, role_tecnico.id, talleres)
        _ensure_driver_and_vehicle(db, platform_tenant.id, role_conductor.id)

        db.commit()

        print(f"tenant_id={tenant.id}")
        print("affiliate_email=afiliado@resqauto.com")
        print("affiliate_password=Afiliado123!")
        print("workshops_seeded=5")
        print("operational_data_reset=yes")


def _ensure_tenant(db: Session) -> Organizacion:
    tenant = db.execute(
        select(Organizacion).where(Organizacion.email == "tenant.demo@resqauto.com")
    ).scalar_one_or_none()

    if tenant is None:
        tenant = Organizacion(
            nombre_comercial="Taller Central SCZ",
            nit="900100200",
            direccion="Av. Banzer, Santa Cruz",
            telefono="70000001",
            email="tenant.demo@resqauto.com",
            activo=True,
        )
        db.add(tenant)
        db.flush()

    return tenant


def _ensure_platform_tenant(db: Session) -> Organizacion:
    tenant = db.execute(
        select(Organizacion).where(Organizacion.email == "plataforma@resqauto.com")
    ).scalar_one_or_none()

    if tenant is None:
        tenant = Organizacion(
            nombre_comercial="Plataforma ResQ Auto",
            nit="000000000",
            direccion="Digital",
            telefono="800100200",
            email="plataforma@resqauto.com",
            activo=True,
        )
        db.add(tenant)
        db.flush()

    return tenant


def _ensure_roles(db: Session) -> tuple[Rol, Rol, Rol]:
    role_taller_admin = db.execute(select(Rol).where(Rol.nombre == "taller_admin")).scalar_one_or_none()
    role_tecnico = db.execute(select(Rol).where(Rol.nombre == "tecnico")).scalar_one_or_none()
    role_conductor = db.execute(select(Rol).where(Rol.nombre == "conductor")).scalar_one_or_none()

    if role_taller_admin is None or role_tecnico is None or role_conductor is None:
        raise RuntimeError("Roles base missing. Run role seed first.")

    return role_taller_admin, role_tecnico, role_conductor


def _ensure_main_affiliate_user(db: Session, tenant_id, role_id):
    user = db.execute(
        select(Usuario).where(Usuario.correo == "afiliado@resqauto.com")
    ).scalar_one_or_none()

    if user is None:
        user = Usuario(
            correo="afiliado@resqauto.com",
            contrasena=get_password_hash("Afiliado123!"),
            estado="activo",
            fecha_registro=datetime.utcnow(),
            rol_id=role_id,
            organizacion_id=tenant_id,
            tenant_id=tenant_id,
        )
        db.add(user)
        db.flush()

    return user


def _ensure_workshops(db: Session, tenant_id, role_taller_admin_id, main_admin_user_id):
    workshops: list[Taller] = []

    for idx, (name, address, lat, lon, email, phone) in enumerate(SCZ_WORKSHOPS):
        admin_email = "afiliado@resqauto.com" if idx == 0 else f"taller{idx + 1}@resqauto.com"
        admin_user_id = main_admin_user_id

        if idx > 0:
            admin_user = db.execute(select(Usuario).where(Usuario.correo == admin_email)).scalar_one_or_none()
            if admin_user is None:
                admin_user = Usuario(
                    correo=admin_email,
                    contrasena=get_password_hash("Taller123!"),
                    estado="activo",
                    fecha_registro=datetime.utcnow(),
                    rol_id=role_taller_admin_id,
                    organizacion_id=tenant_id,
                    tenant_id=tenant_id,
                )
                db.add(admin_user)
                db.flush()
            admin_user_id = admin_user.id

        workshop = db.execute(
            select(Taller).where(
                Taller.tenant_id == tenant_id,
                Taller.nombre_comercial == name,
            )
        ).scalar_one_or_none()

        if workshop is None:
            workshop = Taller(
                nombre_comercial=name,
                nit=f"9001002{idx + 1:02d}",
                direccion=address,
                telefono=phone,
                email=email,
                latitud=lat,
                longitud=lon,
                activo=True,
                usuario_id=admin_user_id,
                organizacion_id=tenant_id,
                tenant_id=tenant_id,
            )
            db.add(workshop)
            db.flush()

        workshops.append(workshop)

    return workshops


def _ensure_specialty(db: Session, tenant_id) -> Especialidad:
    specialty = db.execute(
        select(Especialidad).where(
            Especialidad.tenant_id == tenant_id,
            Especialidad.nombre_servicio == "Mecanica General",
        )
    ).scalar_one_or_none()

    if specialty is None:
        specialty = Especialidad(
            tenant_id=tenant_id,
            nombre_servicio="Mecanica General",
            descripcion="Servicios generales para rescate automotriz",
        )
        db.add(specialty)
        db.flush()

    return specialty


def _link_workshops_to_specialty(db: Session, tenant_id, talleres: list[Taller], specialty_id):
    for workshop in talleres:
        existing = db.execute(
            select(taller_especialidad.c.taller_id).where(
                taller_especialidad.c.tenant_id == tenant_id,
                taller_especialidad.c.taller_id == workshop.id,
                taller_especialidad.c.especialidad_id == specialty_id,
            )
        ).scalar_one_or_none()

        if existing is None:
            db.execute(
                insert(taller_especialidad).values(
                    tenant_id=tenant_id,
                    taller_id=workshop.id,
                    especialidad_id=specialty_id,
                )
            )


def _ensure_technicians(db: Session, tenant_id, role_tecnico_id, talleres: list[Taller]):
    for idx, workshop in enumerate(talleres):
        tech_email = f"tecnico{idx + 1}@resqauto.com"
        tech_user = db.execute(select(Usuario).where(Usuario.correo == tech_email)).scalar_one_or_none()

        if tech_user is None:
            tech_user = Usuario(
                correo=tech_email,
                contrasena=get_password_hash("Tecnico123!"),
                estado="activo",
                fecha_registro=datetime.utcnow(),
                rol_id=role_tecnico_id,
                organizacion_id=tenant_id,
                tenant_id=tenant_id,
            )
            db.add(tech_user)
            db.flush()

        tech = db.execute(select(Tecnico).where(Tecnico.usuario_id == tech_user.id)).scalar_one_or_none()
        if tech is None:
            db.add(
                Tecnico(
                    nombre_completo=f"Tecnico SCZ {idx + 1}",
                    telefono=f"76000{idx + 10}",
                    estado_disponible=True,
                    activo=True,
                    usuario_id=tech_user.id,
                    taller_id=workshop.id,
                    tenant_id=tenant_id,
                )
            )


def _ensure_driver_and_vehicle(db: Session, tenant_id, role_conductor_id):
    driver_user = db.execute(select(Usuario).where(Usuario.correo == "cliente.demo@resqauto.com")).scalar_one_or_none()

    if driver_user is None:
        driver_user = Usuario(
            correo="cliente.demo@resqauto.com",
            contrasena=get_password_hash("Cliente123!"),
            estado="activo",
            fecha_registro=datetime.utcnow(),
            rol_id=role_conductor_id,
            organizacion_id=tenant_id,
            tenant_id=tenant_id,
        )
        db.add(driver_user)
        db.flush()

    driver = db.execute(select(Conductor).where(Conductor.usuario_id == driver_user.id)).scalar_one_or_none()
    if driver is None:
        driver = Conductor(
            nombre_completo="Juan Perez",
            telefono="70000003",
            licencia=f"LIC-{str(uuid4())[:8]}",
            activo=True,
            usuario_id=driver_user.id,
            tenant_id=tenant_id,
        )
        db.add(driver)
        db.flush()

    vehicle = db.execute(select(Vehiculo).where(Vehiculo.placa == "SCZ-1234")).scalar_one_or_none()
    if vehicle is None:
        db.add(
            Vehiculo(
                placa="SCZ-1234",
                marca="Toyota",
                modelo="Hilux",
                ano=2022,
                color="Blanco",
                conductor_id=driver.id,
                tenant_id=tenant_id,
            )
        )


def _reset_operational_data(db: Session, tenant_id):
    db.execute(delete(Comprobante).where(Comprobante.tenant_id == tenant_id))
    db.execute(delete(Comision).where(Comision.tenant_id == tenant_id))
    db.execute(delete(Transaccion).where(Transaccion.tenant_id == tenant_id))
    db.execute(delete(HistorialIncidente).where(HistorialIncidente.tenant_id == tenant_id))
    db.execute(delete(DiagnosticoIA).where(DiagnosticoIA.tenant_id == tenant_id))
    db.execute(delete(EvidenciaMultimedia).where(EvidenciaMultimedia.tenant_id == tenant_id))
    db.execute(delete(OportunidadIncidente).where(OportunidadIncidente.tenant_id == tenant_id))
    db.execute(delete(Incidente).where(Incidente.tenant_id == tenant_id))


def _reset_taller_data(db: Session, tenant_id):
    db.execute(delete(taller_especialidad).where(taller_especialidad.c.tenant_id == tenant_id))
    db.execute(delete(Tecnico).where(Tecnico.tenant_id == tenant_id))
    db.execute(delete(Taller).where(Taller.tenant_id == tenant_id))


if __name__ == "__main__":
    seed()
