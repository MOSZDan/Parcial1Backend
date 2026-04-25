from fastapi import APIRouter

from app.api.v1.endpoints import afiliados, auth, finanzas, gestion, health, realtime, tenants, tecnico

api_router = APIRouter()
api_router.include_router(health.router, tags=["health"])
api_router.include_router(tenants.router, prefix="/tenants", tags=["tenants"])
api_router.include_router(auth.router, tags=["auth"])
api_router.include_router(afiliados.router, tags=["afiliados"])
api_router.include_router(gestion.router, tags=["gestion"])
api_router.include_router(finanzas.router, tags=["finanzas"])
api_router.include_router(realtime.router, tags=["realtime"])
api_router.include_router(tecnico.router, tags=["tecnico"])
