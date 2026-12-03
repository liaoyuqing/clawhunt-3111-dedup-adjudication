from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

DecisionValue = Literal["merge", "distinct", "defer"]


class MemberFieldValue(BaseModel):
    row_id: str
    row_no: int
    row_status: str
    error_code: str | None = None
    target_id: str | None = None
    fields: dict[str, Any] = Field(default_factory=dict)


class DedupGroupView(BaseModel):
    group_id: str
    group_key: str
    level: int
    similarity: float
    auto_decided: bool
    read_only: bool
    group_reason: str
    decided: bool
    decision: DecisionValue | None = None
    # 0 when the group has never been adjudicated; otherwise the current lock version.
    version: int = 0
    master_ref: str | None = None
    field_choices: dict[str, str] = Field(default_factory=dict)
    field_names: list[str] = Field(default_factory=list)
    members: list[MemberFieldValue] = Field(default_factory=list)


class DedupGroupListView(BaseModel):
    batch_id: str
    batch_status: str
    total: int
    decided_count: int
    groups: list[DedupGroupView]


class DecisionRequest(BaseModel):
    decision: DecisionValue
    master_ref: str | None = None
    field_choices: dict[str, str] = Field(default_factory=dict)
    # Optimistic locking: 0 means "the group has no decision yet", N means "I saw version N".
    # Omitted keeps the historical last-write-wins behaviour.
    expected_version: int | None = Field(default=None, ge=0)


class DecisionResponse(BaseModel):
    group_id: str
    decision: DecisionValue
    master_ref: str | None = None
    field_choices: dict[str, str] = Field(default_factory=dict)
    decided_by: str
    decided_at: datetime
    version: int = 1


class PreviewResult(BaseModel):
    batch_id: str
    batch_status: str
    processed_groups: int
    merged_rows: int
    distinct_rows: int
    deferred_rows: int


class RowView(BaseModel):
    id: str
    row_no: int
    group_key: str | None = None
    row_status: str
    error_code: str | None = None
    target_id: str | None = None
    company_name: str | None = None
    credit_code: str | None = None
    contact_name: str | None = None
    phone: str | None = None
    address: str | None = None
