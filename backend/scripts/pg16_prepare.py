"""Create or drop a scratch database on the PostgreSQL 16 test instance.

All connection settings come from environment variables (never hard-coded):
  PGHOST (required), PGPORT (default 5432), PGUSER (default postgres), PGPW (required)

Usage:
  python scripts/pg16_prepare.py create dazi_3111_test
  python scripts/pg16_prepare.py drop   dazi_3111_test
"""
from __future__ import annotations

import os
import sys

import psycopg


def _conn(dbname: str):
    return psycopg.connect(
        host=os.environ["PGHOST"],
        port=int(os.environ.get("PGPORT", "5432")),
        user=os.environ.get("PGUSER", "postgres"),
        password=os.environ["PGPW"],
        dbname=dbname,
        connect_timeout=20,
    )


def main() -> int:
    if len(sys.argv) != 3:
        print("usage: pg16_prepare.py <create|drop> <dbname>", file=sys.stderr)
        return 2
    action, target = sys.argv[1], sys.argv[2]
    with _conn("postgres") as conn:
        conn.autocommit = True
        with conn.cursor() as cur:
            cur.execute("SELECT version()")
            print("SERVER:", cur.fetchone()[0])
            cur.execute("SELECT 1 FROM pg_database WHERE datname=%s", (target,))
            exists = cur.fetchone() is not None
            if action == "create":
                if exists:
                    cur.execute(f'DROP DATABASE "{target}" WITH (FORCE)')
                    print("dropped existing", target)
                cur.execute(f'CREATE DATABASE "{target}"')
                print("created", target)
            elif action == "drop":
                if exists:
                    cur.execute(f'DROP DATABASE "{target}" WITH (FORCE)')
                    print("dropped", target)
                else:
                    print("absent", target)
            else:
                print("unknown action", action, file=sys.stderr)
                return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
