"""distinct decisions are remembered in the external reference registry and
suppress duplicate prompting on a later import batch."""

from __future__ import annotations

from datetime import datetime

from app import models

from .seed import ORG, SITE, seed


def _new_batch(session, name: str) -> models.ImportBatch:
    batch = models.ImportBatch(org_id=ORG, site_id=SITE, name=name, status="staged")
    session.add(batch)
    session.flush()
    return batch


def _row(session, batch, no: int, name: str, code: str) -> models.ImportStagingRow:
    row = models.ImportStagingRow(
        org_id=ORG,
        site_id=SITE,
        batch_id=batch.id,
        row_no=no,
        row_status="ok",
        company_name=name,
        credit_code=code,
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow(),
    )
    session.add(row)
    return row


def test_distinct_registry_suppresses_later_prompts(client, session):
    data = seed(session)
    bid = data["batch_id"]
    gid = data["groups"]["g4"]

    # Adjudicate the group as "not duplicates", then preview to apply it.
    resp = client.put(
        f"/api/imports/{bid}/dedup-groups/{gid}/decision",
        json={"decision": "distinct"},
        headers={"X-Actor": "reviewer-demo"},
    )
    assert resp.status_code == 200, resp.text
    assert client.post(f"/api/imports/{bid}/preview").status_code == 200

    registry = session.query(models.ExternalRefRegistry).filter_by(org_id=ORG).all()
    codes = {r.credit_code for r in registry}
    assert "91330000MA2A0004AA" in codes
    assert "91330000MA2A0004BB" in codes

    # A later batch carrying the same credit codes must not raise the same prompt.
    later = _new_batch(session, "会员导入批次-二次")
    _row(session, later, 1, "恒信咨询有限公司", "91330000MA2A0004AA")
    _row(session, later, 2, "恒信咨询事务所", "91330000MA2A0004BB")
    session.commit()

    detect = client.post(f"/api/imports/{later.id}/detect-groups")
    assert detect.status_code == 200, detect.text
    body = detect.json()
    assert body["groups_created"] == 0
    assert body["rows_skipped_known_distinct"] == 2


def test_detect_groups_creates_level1_for_identical_codes(client, session):
    later = _new_batch(session, "会员导入批次-三级")
    _row(session, later, 1, "云帆实业有限公司", "91330000MA2A0009AA")
    _row(session, later, 2, "云帆实业有限公司", "91330000MA2A0009AA")
    session.commit()

    detect = client.post(f"/api/imports/{later.id}/detect-groups")
    assert detect.status_code == 200, detect.text
    assert detect.json()["groups_created"] == 1

    groups = client.get(f"/api/imports/{later.id}/dedup-groups").json()
    assert groups["total"] == 1
    assert groups["groups"][0]["level"] == 1
    assert groups["groups"][0]["read_only"] is True
