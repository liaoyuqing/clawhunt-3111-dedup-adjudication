from __future__ import annotations

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from sqlalchemy.orm import Session

from .. import schemas
from ..db import get_db
from ..services import dedup

router = APIRouter(prefix="/api/imports", tags=["imports"])


def _actor(x_actor: str | None) -> str:
    return x_actor or "system"


def _raise(err: dedup.DedupError):
    raise HTTPException(
        status_code=err.status_code, detail={"code": err.code, "message": err.message}
    )


@router.get("/{batch_id}/dedup-groups", response_model=schemas.DedupGroupListView)
def get_dedup_groups(
    batch_id: str,
    level: int | None = Query(default=None, ge=1, le=2),
    decided: bool | None = Query(default=None),
    db: Session = Depends(get_db),
):
    try:
        return dedup.list_dedup_groups(db, batch_id, level=level, decided=decided)
    except dedup.DedupError as err:
        _raise(err)


@router.put(
    "/{batch_id}/dedup-groups/{group_id}/decision",
    response_model=schemas.DecisionResponse,
)
def put_dedup_decision(
    batch_id: str,
    group_id: str,
    payload: schemas.DecisionRequest,
    x_actor: str | None = Header(default=None),
    db: Session = Depends(get_db),
):
    try:
        return dedup.upsert_decision(db, batch_id, group_id, payload, _actor(x_actor))
    except dedup.DedupError as err:
        _raise(err)


@router.post("/{batch_id}/preview", response_model=schemas.PreviewResult)
def post_preview(batch_id: str, db: Session = Depends(get_db)):
    try:
        return dedup.run_preview(db, batch_id)
    except dedup.DedupError as err:
        _raise(err)


@router.post("/{batch_id}/detect-groups")
def post_detect_groups(batch_id: str, db: Session = Depends(get_db)):
    try:
        return dedup.detect_groups(db, batch_id)
    except dedup.DedupError as err:
        _raise(err)


@router.get("/{batch_id}/rows", response_model=list[schemas.RowView])
def get_rows(batch_id: str, db: Session = Depends(get_db)):
    try:
        return dedup.list_rows(db, batch_id)
    except dedup.DedupError as err:
        _raise(err)


@router.post("/{batch_id}/commit")
def post_commit(batch_id: str, db: Session = Depends(get_db)):
    try:
        return dedup.commit_batch(db, batch_id)
    except dedup.DedupError as err:
        _raise(err)
