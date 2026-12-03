from __future__ import annotations

from datetime import datetime

from sqlalchemy.orm import Session

from app import models

ORG = "org-demo-001"
SITE = "site-demo-001"


def _row(batch_id: str, no: int, group_key: str, **kw) -> models.ImportStagingRow:
    defaults = dict(
        org_id=ORG,
        site_id=SITE,
        batch_id=batch_id,
        group_key=group_key,
        row_no=no,
        row_status="ok",
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow(),
    )
    defaults.update(kw)
    return models.ImportStagingRow(**defaults)


def seed(db: Session) -> dict:
    """Create a staged batch with four dedup groups plus one committed batch."""

    batch = models.ImportBatch(
        org_id=ORG, site_id=SITE, name="会员导入批次-示例", status="staged"
    )
    db.add(batch)
    committed = models.ImportBatch(
        org_id=ORG,
        site_id=SITE,
        name="已提交批次-示例",
        status="committed",
        committed_at=datetime.utcnow(),
    )
    db.add(committed)
    db.flush()

    # Level 1: identical credit code -> auto-decided, read only.
    g1 = models.ImportDedupGroup(
        org_id=ORG, site_id=SITE, batch_id=batch.id, group_key="g-level1",
        level=1, similarity=1.0, auto_decided=True, group_reason="信用代码相同",
    )
    # Level 2 pending groups.
    g2 = models.ImportDedupGroup(
        org_id=ORG, site_id=SITE, batch_id=batch.id, group_key="g-merge",
        level=2, similarity=0.93, group_reason="名称相似",
    )
    g3 = models.ImportDedupGroup(
        org_id=ORG, site_id=SITE, batch_id=batch.id, group_key="g-defer",
        level=2, similarity=0.88, group_reason="地址相似",
    )
    g4 = models.ImportDedupGroup(
        org_id=ORG, site_id=SITE, batch_id=batch.id, group_key="g-distinct",
        level=2, similarity=0.75, group_reason="联系人相似",
    )
    gC = models.ImportDedupGroup(
        org_id=ORG, site_id=SITE, batch_id=committed.id, group_key="g-committed",
        level=2, similarity=0.80, group_reason="名称相似",
    )
    db.add_all([g1, g2, g3, g4, gC])
    db.flush()

    rows = {}
    # G1 rows: same credit code.
    rows["g1_a"] = _row(batch.id, 1, "g-level1", company_name="晨光商贸有限公司",
                        credit_code="91330000MA2A0001XX", contact_name="张三", phone="13800000001")
    rows["g1_b"] = _row(batch.id, 2, "g-level1", company_name="晨光商贸有限公司",
                        credit_code="91330000MA2A0001XX", contact_name="张叁", phone="13800000002")
    # G2 rows: different credit codes, differing values across fields.
    rows["g2_a"] = _row(batch.id, 3, "g-merge", company_name="远航科技有限公司",
                        credit_code="91330000MA2A0002AA", contact_name="李四", phone="13800000011",
                        address="示例市示例路 1 号")
    rows["g2_b"] = _row(batch.id, 4, "g-merge", company_name="远航科技有限责任公司",
                        credit_code="91330000MA2A0002BB", contact_name="李肆", phone="13800000012",
                        address="示例市示例路 2 号")
    # G3 rows: defer case.
    rows["g3_a"] = _row(batch.id, 5, "g-defer", company_name="海川物流有限公司",
                        credit_code="91330000MA2A0003AA", contact_name="王五", phone="13800000021")
    rows["g3_b"] = _row(batch.id, 6, "g-defer", company_name="海川物流有限公司",
                        credit_code="91330000MA2A0003BB", contact_name="王伍", phone="13800000022")
    # G4 rows: distinct case.
    rows["g4_a"] = _row(batch.id, 7, "g-distinct", company_name="恒信咨询有限公司",
                        credit_code="91330000MA2A0004AA", contact_name="赵六", phone="13800000031")
    rows["g4_b"] = _row(batch.id, 8, "g-distinct", company_name="恒信咨询事务所",
                        credit_code="91330000MA2A0004BB", contact_name="赵陆", phone="13800000032")
    # Committed group row.
    rows["gc_a"] = _row(committed.id, 1, "g-committed", company_name="终态示例有限公司",
                        credit_code="91330000MA2A0005AA", contact_name="钱七", phone="13800000041")
    db.add_all(list(rows.values()))
    db.flush()

    return {
        "org": ORG,
        "site": SITE,
        "batch_id": batch.id,
        "committed_batch_id": committed.id,
        "groups": {"g1": g1.id, "g2": g2.id, "g3": g3.id, "g4": g4.id, "gc": gC.id},
        "rows": {k: v.id for k, v in rows.items()},
    }
