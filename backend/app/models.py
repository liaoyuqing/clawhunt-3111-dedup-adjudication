from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    CheckConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.types import TypeDecorator

try:  # pragma: no cover - only used against PostgreSQL
    from sqlalchemy.dialects.postgresql import JSONB as PG_JSONB
except Exception:  # pragma: no cover
    PG_JSONB = None


def _uuid() -> str:
    return str(uuid.uuid4())


def _now() -> datetime:
    return datetime.utcnow()


class JSONBType(TypeDecorator):
    """Portable JSON type: renders as JSONB on PostgreSQL, JSON elsewhere."""

    impl = JSON
    cache_ok = True

    def load_dialect_impl(self, dialect):
        if dialect.name == "postgresql" and PG_JSONB is not None:
            return dialect.type_descriptor(PG_JSONB())
        return dialect.type_descriptor(JSON())


class Base(DeclarativeBase):
    pass


class BusinessMixin:
    """Unified business columns shared by every table in this module."""

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    org_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    site_id: Mapped[str] = mapped_column(String(36), nullable=False, default="", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=_now)
    created_by: Mapped[str] = mapped_column(String(64), nullable=False, default="system")
    updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=_now, onupdate=_now)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, default=None)


class ImportBatch(BusinessMixin, Base):
    __tablename__ = "import_batch"

    name: Mapped[str] = mapped_column(String(200), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="staged")
    committed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, default=None)

    __table_args__ = (
        CheckConstraint("status in ('staged','previewed','committed')", name="ck_batch_status"),
    )


class ImportStagingRow(BusinessMixin, Base):
    __tablename__ = "import_staging_row"

    batch_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("import_batch.id", ondelete="CASCADE"), nullable=False, index=True
    )
    group_key: Mapped[str | None] = mapped_column(String(40), nullable=True, index=True)
    target_id: Mapped[str | None] = mapped_column(String(36), nullable=True, default=None)
    row_status: Mapped[str] = mapped_column(String(20), nullable=False, default="ok")
    error_code: Mapped[str | None] = mapped_column(String(40), nullable=True, default=None)
    row_no: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    company_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    credit_code: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    contact_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(40), nullable=True)
    address: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (
        CheckConstraint("row_status in ('ok','warning','error')", name="ck_row_status"),
    )


class ImportDedupGroup(BusinessMixin, Base):
    __tablename__ = "import_dedup_group"

    batch_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("import_batch.id", ondelete="CASCADE"), nullable=False, index=True
    )
    group_key: Mapped[str] = mapped_column(String(40), nullable=False)
    level: Mapped[int] = mapped_column(Integer, nullable=False, default=2)
    similarity: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    auto_decided: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    group_reason: Mapped[str] = mapped_column(String(120), nullable=False, default="")

    __table_args__ = (
        UniqueConstraint("batch_id", "group_key", name="uq_group_batch_key"),
        CheckConstraint("level in (1,2)", name="ck_group_level"),
    )


class ImportDedupDecision(BusinessMixin, Base):
    __tablename__ = "import_dedup_decision"

    batch_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("import_batch.id", ondelete="CASCADE"), nullable=False, index=True
    )
    group_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("import_dedup_group.id", ondelete="CASCADE"), nullable=False, index=True
    )
    decision: Mapped[str] = mapped_column(String(20), nullable=False)
    master_ref: Mapped[str | None] = mapped_column(String(36), nullable=True, default=None)
    field_choices: Mapped[dict | None] = mapped_column(JSONBType, nullable=True, default=None)
    decided_by: Mapped[str] = mapped_column(String(64), nullable=False, default="system")
    decided_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=_now)
    # Optimistic lock: bumped on every successful write, checked from expected_version.
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")

    __table_args__ = (
        UniqueConstraint("batch_id", "group_id", name="uq_decision_batch_group"),
        CheckConstraint(
            "decision in ('merge','distinct','defer')", name="ck_decision_value"
        ),
    )


class ExternalRefRegistry(BusinessMixin, Base):
    """Remembers a 'distinct' conclusion so later imports do not prompt again."""

    __tablename__ = "external_ref_registry"

    credit_code: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    canonical_name: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    source_batch_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    decision: Mapped[str] = mapped_column(String(20), nullable=False, default="distinct")

    __table_args__ = (
        UniqueConstraint("org_id", "credit_code", name="uq_ext_ref_org_credit"),
    )
