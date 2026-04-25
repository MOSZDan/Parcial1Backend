"""SQLAlchemy base classes and multi-tenant helpers."""
from datetime import datetime
import uuid

from sqlalchemy import Column, DateTime, UUID as SQLUUID
from sqlalchemy.orm import declarative_base


class BaseModel:
    """Common fields for all tables."""

    id = Column(SQLUUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(
        DateTime,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
        nullable=False,
    )


class TenantMixin:
    """Adds tenant boundary column for SaaS isolation."""

    tenant_id = Column(
        SQLUUID(as_uuid=True),
        nullable=False,
        index=True,
        comment="Organization/Tenant ID for data isolation",
    )


Base = declarative_base(cls=BaseModel)

__all__ = ["Base", "BaseModel", "TenantMixin"]
