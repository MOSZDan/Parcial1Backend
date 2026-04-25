"""Tenant middleware and helpers."""
from contextvars import ContextVar
from uuid import UUID

from fastapi import HTTPException, Request, status
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse


tenant_context: ContextVar[str | None] = ContextVar("tenant_id", default=None)


class TenantMiddleware(BaseHTTPMiddleware):
    """Store tenant id from request headers in context var."""

    async def dispatch(self, request: Request, call_next):
        tenant_raw = request.headers.get("x-tenant-id")
        token = None
        if tenant_raw:
            tenant_value = tenant_raw
            try:
                UUID(tenant_value)
            except ValueError:
                return JSONResponse(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    content={"detail": "Invalid X-Tenant-ID format. Expected UUID."},
                )
            token = tenant_context.set(tenant_value)

        try:
            response = await call_next(request)
        finally:
            if token is not None:
                tenant_context.reset(token)
        return response


def get_tenant_id() -> str:
    """Get tenant id from context, fail if missing."""
    tenant_id = tenant_context.get()
    if not tenant_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="X-Tenant-ID header is required",
        )
    return tenant_id
