"""Reusable dependencies for API routes."""
from typing import Generator
from uuid import UUID

from fastapi import Depends, HTTPException, status
from sqlalchemy.orm import Session
from sqlalchemy import select

from app.db import get_db
from app.middleware import get_tenant_id
from app.core import extract_token_from_header, security, verify_token
from app.models import Usuario


def get_db_session() -> Generator[Session, None, None]:
    yield from get_db()


def get_request_tenant() -> UUID:
    return UUID(get_tenant_id())


def get_current_user(
    db: Session = Depends(get_db_session),
    tenant_id: UUID = Depends(get_request_tenant),
    credentials=Depends(security),
) -> Usuario:
    token = extract_token_from_header(credentials)
    payload = verify_token(token)

    token_tenant = payload.get("tenant_id")
    subject = payload.get("sub")
    if not token_tenant or not subject:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token payload",
        )

    if str(tenant_id) != str(token_tenant):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Token tenant does not match request tenant",
        )

    try:
        user_id = UUID(subject)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token subject",
        ) from exc

    user = db.execute(
        select(Usuario).where(Usuario.id == user_id, Usuario.tenant_id == tenant_id)
    ).scalar_one_or_none()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
        )

    return user


def require_roles(user: Usuario, allowed: set[str]) -> None:
    role_name = user.rol.nombre if user.rol else ""
    if role_name not in allowed:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient role permissions",
        )
