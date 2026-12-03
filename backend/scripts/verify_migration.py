"""Verify the Alembic migration state for a given DATABASE_URL.

Usage (inside backend/ after alembic upgrade head):

    DATABASE_URL=... python scripts/verify_migration.py
"""
from __future__ import annotations

import os
import sys

from sqlalchemy import create_engine, inspect

EXPECTED_DECISION_COLUMNS = [
    "id", "org_id", "site_id", "created_at", "created_by", "updated_at", "deleted_at",
    "batch_id", "group_id", "decision", "master_ref", "field_choices", "decided_by", "decided_at",
    "version",
]
EXPECTED_TABLES = [
    "alembic_version", "external_ref_registry", "import_batch", "import_dedup_decision",
    "import_dedup_group", "import_staging_row",
]


def main() -> int:
    url = os.environ.get("DATABASE_URL")
    if not url:
        print("DATABASE_URL is required", file=sys.stderr)
        return 2
    engine = create_engine(url, future=True)
    insp = inspect(engine)
    tables = sorted(insp.get_table_names())
    cols = [c["name"] for c in insp.get_columns("import_dedup_decision")]
    print("DIALECT:", engine.dialect.name)
    print("TABLES:", tables)
    print("DECISION_COLUMNS:", cols)
    missing_tables = [t for t in EXPECTED_TABLES if t not in tables]
    missing_cols = [c for c in EXPECTED_DECISION_COLUMNS if c not in cols]
    if missing_tables:
        print("MISSING_TABLES:", missing_tables)
    if missing_cols:
        print("MISSING_COLUMNS:", missing_cols)
    ok = not missing_tables and not missing_cols
    print("RESULT:", "OK" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
