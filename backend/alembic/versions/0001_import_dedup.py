"""create import staging, dedup group and dedup decision tables

Revision ID: 0001_import_dedup
Revises:
Create Date: 2026-12-03
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from app.models import JSONBType

revision: str = "0001_import_dedup"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _business_columns() -> list[sa.Column]:
    return [
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("org_id", sa.String(length=36), nullable=False),
        sa.Column("site_id", sa.String(length=36), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("created_by", sa.String(length=64), nullable=False, server_default="system"),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
    ]


def upgrade() -> None:
    op.create_table(
        "import_batch",
        *_business_columns(),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="staged"),
        sa.Column("committed_at", sa.DateTime(), nullable=True),
        sa.CheckConstraint("status in ('staged','previewed','committed')", name="ck_batch_status"),
    )
    op.create_index("ix_import_batch_org_id", "import_batch", ["org_id"])
    op.create_index("ix_import_batch_site_id", "import_batch", ["site_id"])

    op.create_table(
        "import_staging_row",
        *_business_columns(),
        sa.Column("batch_id", sa.String(length=36), nullable=False),
        sa.Column("group_key", sa.String(length=40), nullable=True),
        sa.Column("target_id", sa.String(length=36), nullable=True),
        sa.Column("row_status", sa.String(length=20), nullable=False, server_default="ok"),
        sa.Column("error_code", sa.String(length=40), nullable=True),
        sa.Column("row_no", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("company_name", sa.String(length=200), nullable=True),
        sa.Column("credit_code", sa.String(length=64), nullable=True),
        sa.Column("contact_name", sa.String(length=120), nullable=True),
        sa.Column("phone", sa.String(length=40), nullable=True),
        sa.Column("address", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["batch_id"], ["import_batch.id"], ondelete="CASCADE"),
        sa.CheckConstraint("row_status in ('ok','warning','error')", name="ck_row_status"),
    )
    op.create_index("ix_import_staging_row_batch_id", "import_staging_row", ["batch_id"])
    op.create_index("ix_import_staging_row_group_key", "import_staging_row", ["group_key"])
    op.create_index("ix_import_staging_row_credit_code", "import_staging_row", ["credit_code"])

    op.create_table(
        "import_dedup_group",
        *_business_columns(),
        sa.Column("batch_id", sa.String(length=36), nullable=False),
        sa.Column("group_key", sa.String(length=40), nullable=False),
        sa.Column("level", sa.Integer(), nullable=False, server_default="2"),
        sa.Column("similarity", sa.Float(), nullable=False, server_default="0"),
        sa.Column("auto_decided", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("group_reason", sa.String(length=120), nullable=False, server_default=""),
        sa.ForeignKeyConstraint(["batch_id"], ["import_batch.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("batch_id", "group_key", name="uq_group_batch_key"),
        sa.CheckConstraint("level in (1,2)", name="ck_group_level"),
    )
    op.create_index("ix_import_dedup_group_batch_id", "import_dedup_group", ["batch_id"])

    op.create_table(
        "import_dedup_decision",
        *_business_columns(),
        sa.Column("batch_id", sa.String(length=36), nullable=False),
        sa.Column("group_id", sa.String(length=36), nullable=False),
        sa.Column("decision", sa.String(length=20), nullable=False),
        sa.Column("master_ref", sa.String(length=36), nullable=True),
        sa.Column("field_choices", JSONBType(), nullable=True),
        sa.Column("decided_by", sa.String(length=64), nullable=False, server_default="system"),
        sa.Column("decided_at", sa.DateTime(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False, server_default=sa.text("1")),
        sa.ForeignKeyConstraint(["batch_id"], ["import_batch.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["group_id"], ["import_dedup_group.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("batch_id", "group_id", name="uq_decision_batch_group"),
        sa.CheckConstraint("decision in ('merge','distinct','defer')", name="ck_decision_value"),
    )
    op.create_index("ix_import_dedup_decision_batch_id", "import_dedup_decision", ["batch_id"])
    op.create_index("ix_import_dedup_decision_group_id", "import_dedup_decision", ["group_id"])

    op.create_table(
        "external_ref_registry",
        *_business_columns(),
        sa.Column("credit_code", sa.String(length=64), nullable=False),
        sa.Column("canonical_name", sa.String(length=200), nullable=False, server_default=""),
        sa.Column("source_batch_id", sa.String(length=36), nullable=True),
        sa.Column("decision", sa.String(length=20), nullable=False, server_default="distinct"),
        sa.UniqueConstraint("org_id", "credit_code", name="uq_ext_ref_org_credit"),
    )
    op.create_index("ix_external_ref_registry_credit_code", "external_ref_registry", ["credit_code"])


def downgrade() -> None:
    op.drop_table("external_ref_registry")
    op.drop_table("import_dedup_decision")
    op.drop_table("import_dedup_group")
    op.drop_table("import_staging_row")
    op.drop_table("import_batch")
