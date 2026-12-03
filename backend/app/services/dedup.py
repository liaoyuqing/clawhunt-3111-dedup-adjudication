from __future__ import annotations

from datetime import datetime

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import models
from ..schemas import DecisionRequest

# Fields exposed in the side-by-side comparison table (row = field, column = member).
COMPARABLE_FIELDS = ["company_name", "credit_code", "contact_name", "phone", "address"]


class DedupError(Exception):
    """Domain error carrying an HTTP status code and machine readable code."""

    def __init__(self, status_code: int, code: str, message: str):
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message


def _get_batch(db: Session, batch_id: str) -> models.ImportBatch:
    batch = db.get(models.ImportBatch, batch_id)
    if batch is None or batch.deleted_at is not None:
        raise DedupError(404, "BATCH_NOT_FOUND", "导入批次不存在")
    return batch


def group_members(db: Session, group: models.ImportDedupGroup) -> list[models.ImportStagingRow]:
    rows = db.scalars(
        select(models.ImportStagingRow)
        .where(
            models.ImportStagingRow.batch_id == group.batch_id,
            models.ImportStagingRow.group_key == group.group_key,
            models.ImportStagingRow.deleted_at.is_(None),
        )
        .order_by(models.ImportStagingRow.row_no)
    ).all()
    return list(rows)


def _decision_for(db: Session, group: models.ImportDedupGroup) -> models.ImportDedupDecision | None:
    return db.scalars(
        select(models.ImportDedupDecision).where(
            models.ImportDedupDecision.group_id == group.id,
            models.ImportDedupDecision.deleted_at.is_(None),
        )
    ).first()


def _is_read_only(group: models.ImportDedupGroup) -> bool:
    """Level 1 (identical credit code) groups are auto-decided and read-only."""

    return group.level == 1 and group.auto_decided


def build_group_view(db: Session, group: models.ImportDedupGroup) -> dict:
    decision = _decision_for(db, group)
    members = []
    field_names: list[str] = []
    for row in group_members(db, group):
        fields = {name: getattr(row, name) for name in COMPARABLE_FIELDS}
        members.append(
            {
                "row_id": row.id,
                "row_no": row.row_no,
                "row_status": row.row_status,
                "error_code": row.error_code,
                "target_id": row.target_id,
                "fields": fields,
            }
        )
    field_names = list(COMPARABLE_FIELDS)
    return {
        "group_id": group.id,
        "group_key": group.group_key,
        "level": group.level,
        "similarity": group.similarity,
        "auto_decided": group.auto_decided,
        "read_only": _is_read_only(group),
        "group_reason": group.group_reason,
        "decided": decision is not None,
        "decision": decision.decision if decision else None,
        "version": (decision.version or 0) if decision else 0,
        "master_ref": decision.master_ref if decision else None,
        "field_choices": (decision.field_choices or {}) if decision else {},
        "field_names": field_names,
        "members": members,
    }


def list_dedup_groups(
    db: Session,
    batch_id: str,
    level: int | None = None,
    decided: bool | None = None,
) -> dict:
    batch = _get_batch(db, batch_id)
    stmt = select(models.ImportDedupGroup).where(
        models.ImportDedupGroup.batch_id == batch_id,
        models.ImportDedupGroup.deleted_at.is_(None),
    )
    if level is not None:
        stmt = stmt.where(models.ImportDedupGroup.level == level)
    groups = list(db.scalars(stmt))
    views = [build_group_view(db, g) for g in groups]
    if decided is not None:
        views = [v for v in views if v["decided"] is decided]
    # Undecided groups first, then level ascending, then similarity descending.
    views.sort(key=lambda v: (v["decided"], v["level"], -v["similarity"]))
    decided_count = sum(1 for v in views if v["decided"])
    return {
        "batch_id": batch.id,
        "batch_status": batch.status,
        "total": len(views),
        "decided_count": decided_count,
        "groups": views,
    }


def _validate_decision(db: Session, group: models.ImportDedupGroup, payload: DecisionRequest) -> None:
    members = group_members(db, group)
    member_ids = {m.id for m in members}
    if payload.decision == "merge":
        if not payload.master_ref:
            raise DedupError(422, "MASTER_REF_REQUIRED", "merge 裁决必须指定主记录 master_ref")
        if payload.master_ref not in member_ids:
            raise DedupError(422, "MASTER_REF_NOT_IN_GROUP", "master_ref 必须是该组内的成员行")
        for field, chosen in payload.field_choices.items():
            if field not in COMPARABLE_FIELDS:
                raise DedupError(422, "UNKNOWN_FIELD", f"不支持的字段: {field}")
            if chosen not in member_ids:
                raise DedupError(422, "FIELD_CHOICE_NOT_IN_GROUP", "field_choices 取值必须指向组内成员行")
    else:
        if payload.master_ref or payload.field_choices:
            raise DedupError(422, "UNEXPECTED_FIELDS", "仅 merge 裁决可携带 master_ref / field_choices")


def _decision_result(decision: models.ImportDedupDecision) -> dict:
    return {
        "group_id": decision.group_id,
        "decision": decision.decision,
        "master_ref": decision.master_ref,
        "field_choices": decision.field_choices or {},
        "decided_by": decision.decided_by,
        "decided_at": decision.decided_at,
        "version": decision.version,
    }


def upsert_decision(db: Session, batch_id: str, group_id: str, payload: DecisionRequest, actor: str) -> dict:
    batch = _get_batch(db, batch_id)
    group = db.get(models.ImportDedupGroup, group_id)
    if group is None or group.deleted_at is not None or group.batch_id != batch_id:
        raise DedupError(404, "GROUP_NOT_FOUND", "重复组不存在")
    if batch.status == "committed":
        # AC3: once the batch is committed, decisions become immutable.
        raise DedupError(409, "BATCH_COMMITTED", "批次已提交，无法修改疑似重复裁决")
    if _is_read_only(group):
        raise DedupError(409, "GROUP_READ_ONLY", "第一级（信用代码相同）组为自动判定，不接受人工裁决")

    _validate_decision(db, group, payload)

    decision = _decision_for(db, group)
    now = datetime.utcnow()
    if decision is None:
        if payload.expected_version not in (None, 0):
            raise DedupError(409, "VERSION_CONFLICT", "该组尚无裁决，expected_version 只能为 0")
        decision = models.ImportDedupDecision(
            org_id=batch.org_id,
            site_id=batch.site_id,
            batch_id=batch_id,
            group_id=group_id,
            decision=payload.decision,
            master_ref=payload.master_ref,
            field_choices=payload.field_choices or None,
            decided_by=actor,
            decided_at=now,
            version=1,
        )
        db.add(decision)
        try:
            db.commit()
        except IntegrityError:
            # Another session created the decision between our read and write.
            db.rollback()
            raise DedupError(409, "VERSION_CONFLICT", "该组裁决已被其他会话写入，请刷新后重试") from None
        db.refresh(decision)
        return _decision_result(decision)

    current = decision.version or 1
    if payload.expected_version is not None and payload.expected_version != current:
        raise DedupError(
            409,
            "VERSION_CONFLICT",
            f"裁决已被其他会话修改（当前版本 {current}），请刷新后重试",
        )
    # Conditional update: the version predicate makes the write fail instead of
    # silently overwriting when a concurrent session won the race.
    result = db.execute(
        update(models.ImportDedupDecision)
        .where(
            models.ImportDedupDecision.id == decision.id,
            models.ImportDedupDecision.version == current,
        )
        .values(
            decision=payload.decision,
            master_ref=payload.master_ref,
            field_choices=payload.field_choices or None,
            decided_by=actor,
            decided_at=now,
            version=current + 1,
        )
    )
    if result.rowcount == 0:
        db.rollback()
        raise DedupError(409, "VERSION_CONFLICT", "并发修改冲突，请刷新后重试")
    db.commit()
    db.expire_all()
    return _decision_result(db.get(models.ImportDedupDecision, decision.id))


def _remember_distinct(db: Session, batch: models.ImportBatch, group: models.ImportDedupGroup, members: list) -> None:
    for row in members:
        if not row.credit_code:
            continue
        exists = db.scalars(
            select(models.ExternalRefRegistry).where(
                models.ExternalRefRegistry.org_id == batch.org_id,
                models.ExternalRefRegistry.credit_code == row.credit_code,
                models.ExternalRefRegistry.deleted_at.is_(None),
            )
        ).first()
        if exists is None:
            db.add(
                models.ExternalRefRegistry(
                    org_id=batch.org_id,
                    site_id=batch.site_id,
                    credit_code=row.credit_code,
                    canonical_name=row.company_name or "",
                    source_batch_id=batch.id,
                    decision="distinct",
                )
            )


def run_preview(db: Session, batch_id: str) -> dict:
    """Apply all pending decisions. Decisions take effect only here (next preview)."""

    batch = _get_batch(db, batch_id)
    if batch.status == "committed":
        raise DedupError(409, "BATCH_COMMITTED", "批次已提交，不能再次预演")

    groups = list(
        db.scalars(
            select(models.ImportDedupGroup).where(
                models.ImportDedupGroup.batch_id == batch_id,
                models.ImportDedupGroup.deleted_at.is_(None),
            )
        )
    )
    merged = distinct = deferred = 0
    for group in groups:
        members = group_members(db, group)
        if not members:
            continue
        decision = _decision_for(db, group)
        if _is_read_only(group):
            # Level 1 auto-merge into the earliest member as master record.
            master = members[0]
            for row in members:
                row.target_id = master.id
                row.row_status = "ok"
                row.error_code = None
                merged += 1
            continue
        if decision is None:
            continue
        if decision.decision == "merge":
            master = next((m for m in members if m.id == decision.master_ref), members[0])
            merged_fields = {name: getattr(master, name) for name in COMPARABLE_FIELDS}
            for field, chosen_ref in (decision.field_choices or {}).items():
                chosen = next((m for m in members if m.id == chosen_ref), None)
                if chosen is not None:
                    merged_fields[field] = getattr(chosen, field)
            for name, value in merged_fields.items():
                setattr(master, name, value)
            for row in members:
                row.target_id = master.id
                row.row_status = "ok"
                row.error_code = None
                merged += 1
        elif decision.decision == "distinct":
            _remember_distinct(db, batch, group, members)
            for row in members:
                row.target_id = row.id
                row.row_status = "ok"
                row.error_code = None
                distinct += 1
        elif decision.decision == "defer":
            for row in members:
                row.row_status = "error"
                row.error_code = "DEDUP_PENDING"
                deferred += 1
    batch.status = "previewed"
    db.commit()
    return {
        "batch_id": batch.id,
        "batch_status": batch.status,
        "processed_groups": len(groups),
        "merged_rows": merged,
        "distinct_rows": distinct,
        "deferred_rows": deferred,
    }


def list_rows(db: Session, batch_id: str) -> list[dict]:
    _get_batch(db, batch_id)
    rows = db.scalars(
        select(models.ImportStagingRow)
        .where(
            models.ImportStagingRow.batch_id == batch_id,
            models.ImportStagingRow.deleted_at.is_(None),
        )
        .order_by(models.ImportStagingRow.row_no)
    ).all()
    return [
        {
            "id": r.id,
            "row_no": r.row_no,
            "group_key": r.group_key,
            "row_status": r.row_status,
            "error_code": r.error_code,
            "target_id": r.target_id,
            "company_name": r.company_name,
            "credit_code": r.credit_code,
            "contact_name": r.contact_name,
            "phone": r.phone,
            "address": r.address,
        }
        for r in rows
    ]


def commit_batch(db: Session, batch_id: str) -> dict:
    batch = _get_batch(db, batch_id)
    if batch.status != "previewed":
        raise DedupError(409, "NOT_PREVIEWED", "批次必须先完成预演才能提交")
    batch.status = "committed"
    batch.committed_at = datetime.utcnow()
    db.commit()
    return {"batch_id": batch.id, "batch_status": batch.status}

def known_distinct_codes(db: Session, org_id: str) -> set[str]:
    """Credit codes already adjudicated as 'distinct' for this org."""

    rows = db.scalars(
        select(models.ExternalRefRegistry.credit_code).where(
            models.ExternalRefRegistry.org_id == org_id,
            models.ExternalRefRegistry.decision == "distinct",
            models.ExternalRefRegistry.deleted_at.is_(None),
        )
    ).all()
    return {c for c in rows if c}


def detect_groups(db: Session, batch_id: str) -> dict:
    """Group staged rows into duplicate candidates, honouring prior 'distinct' conclusions.

    Rows whose credit code was already recorded in the external reference registry
    are skipped, so a later import does not prompt for the same pair again.
    """

    batch = _get_batch(db, batch_id)
    known = known_distinct_codes(db, batch.org_id)
    rows = db.scalars(
        select(models.ImportStagingRow)
        .where(
            models.ImportStagingRow.batch_id == batch_id,
            models.ImportStagingRow.deleted_at.is_(None),
        )
        .order_by(models.ImportStagingRow.row_no)
    ).all()

    skipped: list[str] = []
    buckets: dict[str, list[models.ImportStagingRow]] = {}
    for row in rows:
        code = (row.credit_code or "").strip()
        if code and code in known:
            skipped.append(row.id)
            continue
        key = (row.company_name or "").strip()
        if not key:
            continue
        buckets.setdefault(key, []).append(row)

    created = 0
    for key, members in buckets.items():
        if len(members) < 2:
            continue
        codes = {(m.credit_code or "").strip() for m in members}
        level = 1 if len(codes) == 1 and "" not in codes else 2
        group_key = f"auto-{key[:16]}-{members[0].row_no}"
        existing = db.scalars(
            select(models.ImportDedupGroup).where(
                models.ImportDedupGroup.batch_id == batch_id,
                models.ImportDedupGroup.group_key == group_key,
            )
        ).first()
        if existing is not None:
            continue
        db.add(
            models.ImportDedupGroup(
                org_id=batch.org_id,
                site_id=batch.site_id,
                batch_id=batch_id,
                group_key=group_key,
                level=level,
                similarity=1.0 if level == 1 else 0.9,
                auto_decided=level == 1,
                group_reason="随批次自动检测",
            )
        )
        for member in members:
            member.group_key = group_key
        created += 1
    db.commit()
    return {
        "batch_id": batch.id,
        "groups_created": created,
        "rows_skipped_known_distinct": len(skipped),
    }
