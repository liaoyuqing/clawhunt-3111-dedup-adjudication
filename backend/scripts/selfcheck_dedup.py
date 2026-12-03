"""Offline end-to-end self-check for the dedup adjudication slice.

Deterministic and network free: it creates a throwaway SQLite database, applies
the real Alembic migration, seeds a small batch and drives the real HTTP routes
through FastAPI TestClient, covering AC1-AC3 server behaviour, the decision
optimistic lock and the level 1 read-only rule.

Usage (from backend/), exit code 0 means every step passed:

    python scripts/selfcheck_dedup.py
"""

from __future__ import annotations

import os
import pathlib
import sys
import tempfile
from datetime import datetime

BASE = pathlib.Path(__file__).resolve().parents[1]
if str(BASE) not in sys.path:
    sys.path.insert(0, str(BASE))

ORG = "org-selfcheck"
SITE = "site-selfcheck"
TOTAL_STEPS = 9
COUNTER = {"n": 0}


def heading(label: str) -> None:
    COUNTER["n"] += 1
    print("[%d/%d] %s ..." % (COUNTER["n"], TOTAL_STEPS, label), end=" ")
    sys.stdout.flush()


def ok(detail: str = "") -> None:
    print("OK" + (" (%s)" % detail if detail else ""))


def migrate(db_file: pathlib.Path) -> None:
    """Run the real Alembic migration against a throwaway SQLite file."""

    os.environ["DATABASE_URL"] = "sqlite:///" + db_file.as_posix()
    from alembic import command
    from alembic.config import Config

    cfg = Config(str(BASE / "alembic.ini"))
    cfg.set_main_option("script_location", str(BASE / "alembic"))
    command.upgrade(cfg, "head")


def seed(db) -> dict:
    from app import models

    batch = models.ImportBatch(org_id=ORG, site_id=SITE, name="自检批次", status="staged")
    db.add(batch)
    db.flush()

    groups = {}
    for key, level, similarity, auto in (
        ("g-level1", 1, 1.0, True),
        ("g-merge", 2, 0.93, False),
        ("g-defer", 2, 0.88, False),
        ("g-distinct", 2, 0.75, False),
    ):
        group = models.ImportDedupGroup(
            org_id=ORG,
            site_id=SITE,
            batch_id=batch.id,
            group_key=key,
            level=level,
            similarity=similarity,
            auto_decided=auto,
            group_reason="自检预置",
        )
        db.add(group)
        groups[key] = group
    db.flush()

    rows = {}
    data = [
        ("g-level1", "晨光商贸有限公司", "91330000MA2A1001XX", "张三", "13800001001"),
        ("g-level1", "晨光商贸有限公司", "91330000MA2A1001XX", "张叁", "13800001002"),
        ("g-merge", "远航科技有限公司", "91330000MA2A1002AA", "李四", "13800001011"),
        ("g-merge", "远航科技有限责任公司", "91330000MA2A1002BB", "李肆", "13800001012"),
        ("g-defer", "海川物流有限公司", "91330000MA2A1003AA", "王五", "13800001021"),
        ("g-defer", "海川物流有限公司", "91330000MA2A1003BB", "王伍", "13800001022"),
        ("g-distinct", "恒信咨询有限公司", "91330000MA2A1004AA", "赵六", "13800001031"),
        ("g-distinct", "恒信咨询事务所", "91330000MA2A1004BB", "赵陆", "13800001032"),
    ]
    for index, (key, name, code, contact, phone) in enumerate(data, start=1):
        row = models.ImportStagingRow(
            org_id=ORG,
            site_id=SITE,
            batch_id=batch.id,
            group_key=key,
            row_no=index,
            row_status="ok",
            company_name=name,
            credit_code=code,
            contact_name=contact,
            phone=phone,
            address="示例市示例路 %d 号" % index,
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow(),
        )
        db.add(row)
        rows["r%d" % index] = row
    db.commit()
    return {
        "batch_id": batch.id,
        "groups": {k: v.id for k, v in groups.items()},
        "rows": {k: v.id for k, v in rows.items()},
    }

def main() -> int:
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="dedup-selfcheck-"))
    db_file = tmp / "selfcheck.db"
    try:
        heading("apply Alembic migration to a fresh SQLite file")
        migrate(db_file)
        from sqlalchemy import create_engine, inspect

        engine = create_engine("sqlite:///" + db_file.as_posix(), future=True)
        tables = set(inspect(engine).get_table_names())
        expected = {
            "alembic_version",
            "external_ref_registry",
            "import_batch",
            "import_dedup_decision",
            "import_dedup_group",
            "import_staging_row",
        }
        assert expected <= tables, "missing tables: %s" % (expected - tables)
        decision_cols = {c["name"] for c in inspect(engine).get_columns("import_dedup_decision")}
        assert "version" in decision_cols, "decision table is missing the lock column"
        ok("%d tables" % len(tables))

        heading("seed a staged batch")
        from sqlalchemy.orm import sessionmaker

        Maker = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
        session = Maker()
        data = seed(session)
        batch_id = data["batch_id"]
        ok("batch=%s" % batch_id[:8])

        heading("mount the real app with a TestClient")
        from fastapi.testclient import TestClient

        from app.db import get_db
        from app.main import app

        def _override():
            yield session

        app.dependency_overrides[get_db] = _override
        client = TestClient(app)
        assert client.get("/api/health").status_code == 200
        ok()

        heading("group listing: 4 groups, level 1 read only, level filter")
        listing = client.get("/api/imports/%s/dedup-groups" % batch_id).json()
        assert listing["total"] == 4, listing
        assert listing["decided_count"] == 0
        level1 = next(g for g in listing["groups"] if g["level"] == 1)
        assert level1["read_only"] is True
        filtered = client.get("/api/imports/%s/dedup-groups?level=2" % batch_id).json()
        assert filtered["total"] == 3, filtered
        ok("4 groups")

        heading("AC1 merge then preview: target_id and field_choices")
        merge_group = data["groups"]["g-merge"]
        master = data["rows"]["r3"]
        resp = client.put(
            "/api/imports/%s/dedup-groups/%s/decision" % (batch_id, merge_group),
            json={
                "decision": "merge",
                "master_ref": master,
                "field_choices": {"contact_name": data["rows"]["r4"]},
                "expected_version": 0,
            },
            headers={"X-Actor": "selfcheck"},
        )
        assert resp.status_code == 200, resp.text
        assert resp.json()["version"] == 1
        assert client.post("/api/imports/%s/preview" % batch_id).status_code == 200
        rows = client.get("/api/imports/%s/rows" % batch_id).json()
        merged = [r for r in rows if r["group_key"] == "g-merge"]
        assert len(merged) == 2, merged
        assert all(r["target_id"] == master for r in merged), merged
        master_row = next(r for r in rows if r["id"] == master)
        assert master_row["contact_name"] == "李肆", master_row
        assert master_row["phone"] == "13800001011", master_row
        ok("target_id points at master, contact_name from chosen member")

        heading("AC2 defer then preview: rows become DEDUP_PENDING")
        defer_group = data["groups"]["g-defer"]
        resp = client.put(
            "/api/imports/%s/dedup-groups/%s/decision" % (batch_id, defer_group),
            json={"decision": "defer", "expected_version": 0},
            headers={"X-Actor": "selfcheck"},
        )
        assert resp.status_code == 200, resp.text
        assert client.post("/api/imports/%s/preview" % batch_id).status_code == 200
        rows = client.get("/api/imports/%s/rows" % batch_id).json()
        deferred = [r for r in rows if r["group_key"] == "g-defer"]
        assert len(deferred) == 2, deferred
        for row in deferred:
            assert row["row_status"] == "error", row
            assert row["error_code"] == "DEDUP_PENDING", row
        ok("2 rows flagged DEDUP_PENDING")

        heading("distinct then preview: remembered in the external reference registry")
        distinct_group = data["groups"]["g-distinct"]
        resp = client.put(
            "/api/imports/%s/dedup-groups/%s/decision" % (batch_id, distinct_group),
            json={"decision": "distinct", "expected_version": 0},
            headers={"X-Actor": "selfcheck"},
        )
        assert resp.status_code == 200, resp.text
        assert client.post("/api/imports/%s/preview" % batch_id).status_code == 200
        from sqlalchemy import select

        from app import models as m

        stored = session.scalars(
            select(m.ExternalRefRegistry).where(m.ExternalRefRegistry.org_id == ORG)
        ).all()
        assert {s.credit_code for s in stored} == {
            "91330000MA2A1004AA",
            "91330000MA2A1004BB",
        }, stored
        ok("2 credit codes remembered")

        heading("level 1 group and stale version are both rejected")
        resp = client.put(
            "/api/imports/%s/dedup-groups/%s/decision" % (batch_id, data["groups"]["g-level1"]),
            json={"decision": "distinct", "expected_version": 0},
            headers={"X-Actor": "selfcheck"},
        )
        assert resp.status_code == 409, resp.text
        assert resp.json()["detail"]["code"] == "GROUP_READ_ONLY", resp.text
        resp = client.put(
            "/api/imports/%s/dedup-groups/%s/decision" % (batch_id, merge_group),
            json={"decision": "defer", "expected_version": 0},
            headers={"X-Actor": "selfcheck"},
        )
        assert resp.status_code == 409, resp.text
        assert resp.json()["detail"]["code"] == "VERSION_CONFLICT", resp.text
        view = next(
            g
            for g in client.get("/api/imports/%s/dedup-groups" % batch_id).json()["groups"]
            if g["group_id"] == merge_group
        )
        assert view["decision"] == "merge" and view["version"] == 1, view
        ok("409 GROUP_READ_ONLY, 409 VERSION_CONFLICT")

        heading("AC3 commit then decisions are frozen")
        assert client.post("/api/imports/%s/commit" % batch_id).status_code == 200
        frozen = client.put(
            "/api/imports/%s/dedup-groups/%s/decision" % (batch_id, merge_group),
            json={"decision": "distinct", "expected_version": 1},
            headers={"X-Actor": "selfcheck"},
        )
        assert frozen.status_code == 409, frozen.text
        assert frozen.json()["detail"]["code"] == "BATCH_COMMITTED", frozen.text
        ok("409 BATCH_COMMITTED")

        print("RESULT: PASS")
        return 0
    except AssertionError as exc:
        print()
        print("FAIL:", exc)
        print("RESULT: FAIL")
        return 1
    finally:
        try:
            app.dependency_overrides.clear()
        except NameError:
            pass
        import shutil

        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
