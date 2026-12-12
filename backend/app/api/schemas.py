"""Pydantic models for API input and output."""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, computed_field

from app.services import change_types


class LoginIn(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=256)


class ReauthIn(BaseModel):
    password: str = Field(max_length=256)


class TokenOut(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"


class MeOut(BaseModel):
    id: uuid.UUID
    email: str
    display_name: str
    role: str


class ChangedObject(BaseModel):
    object_type: Literal["product_field", "rule_version", "approved_text"]
    id: uuid.UUID
    key: str = Field(max_length=200)
    old: Any = None
    new: Any = None


class ChangePayload(BaseModel):
    changed: list[ChangedObject] = Field(min_length=1, max_length=500)


class ChangeIn(BaseModel):
    type: str = Field(min_length=1, max_length=80)
    source_system: str = Field(min_length=1, max_length=80)
    source_record_id: str = Field(min_length=1, max_length=120)
    payload: ChangePayload


class ChangeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    type: str
    source_system: str
    source_record_id: str
    payload: dict[str, Any]
    received_at: datetime
    status: str
    impacted: int | None = None

    @computed_field  # type: ignore[prop-decorator]
    @property
    def category(self) -> str | None:
        """The PRD FR-2 category this event type belongs to."""
        return change_types.category_of(self.type)


class WorkOut(BaseModel):
    version_id: uuid.UUID
    version_no: int
    state: str
    findings: int | None
    blocking: int | None


class ImpactItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    label_id: uuid.UUID
    required_action: str
    reason: str
    origin: str
    accepted: bool | None
    market: str | None = None
    language: str | None = None
    packaging_level: str | None = None
    stage: str | None = None
    work: WorkOut | None = None


class ImpactPage(BaseModel):
    total: int
    items: list[ImpactItemOut]
    next_cursor: str | None


class ChangePage(BaseModel):
    items: list[ChangeOut]
    next_cursor: str | None


class AuditEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    occurred_at: datetime
    actor_id: uuid.UUID | None
    actor_type: str
    action: str
    object_type: str
    object_id: str
    before: dict[str, Any] | None
    after: dict[str, Any] | None
    reason: str | None
    prev_hash: str
    hash: str


class AuditPage(BaseModel):
    items: list[AuditEventOut]
    next_cursor: str | None


class VerifyOut(BaseModel):
    ok: bool
    checked: int
    broken_at: int | None = None
    reason: str | None = None


class CheckRunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    label_version_id: uuid.UUID
    rule_base_hash: str
    started_at: datetime
    finished_at: datetime | None
    status: str


class CheckSummary(BaseModel):
    check_run_id: uuid.UUID
    findings: int
    blocking: int
    rule_base_hash: str


class FindingOut(BaseModel):
    id: uuid.UUID
    rule_version_id: uuid.UUID
    rule_code: str
    citation_doc: str | None
    citation_clause: str | None
    kind: str
    severity: str
    blocking: bool
    element_key: str | None
    expected: str
    found: str
    message: str
    suggested_fix: str | None
    status: str


class FindingList(BaseModel):
    check_run: CheckRunOut | None
    findings: list[FindingOut]


class EditIn(BaseModel):
    element_key: str = Field(min_length=1, max_length=200)
    value: str = Field(max_length=5000)
    element_type: str | None = Field(None, max_length=40)


class VersionIn(BaseModel):
    from_version_id: uuid.UUID | None = None
    change_event_id: uuid.UUID | None = None      # the change this draft answers; keeps it on the work board
    edits: list[EditIn] = Field(default_factory=list, max_length=200)


class VersionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    label_id: uuid.UUID
    version_no: int
    state: str
    created_by: uuid.UUID
    file_hash: str | None


class ReviewIn(BaseModel):
    change_event_id: uuid.UUID
    label_version_ids: list[uuid.UUID] = Field(min_length=1, max_length=5000)


class ReplaceIn(BaseModel):
    label_version_id: uuid.UUID


class DecisionIn(BaseModel):
    outcome: Literal["approved", "rejected"]
    comment: str | None = Field(None, max_length=4000)
    signature_meaning: str = Field(min_length=1, max_length=200)


class DecisionOut(BaseModel):
    id: uuid.UUID
    outcome: str
    review_item_id: uuid.UUID
    request_status: str


class ReviewItemRow(BaseModel):
    id: uuid.UUID
    status: str
    label_version_id: uuid.UUID
    label_id: uuid.UUID | None = None
    market: str | None = None
    language: str | None = None
    packaging_level: str | None = None
    version_no: int | None = None


class ReviewOut(BaseModel):
    id: uuid.UUID
    change_event_id: uuid.UUID
    opened_by: uuid.UUID
    status: str
    counts: dict[str, int]
    release_id: uuid.UUID | None = None
    items: list[ReviewItemRow]
    next_cursor: str | None


class ReleaseOut(BaseModel):
    id: uuid.UUID
    review_request_id: uuid.UUID
    content_hash: str
    released_at: datetime
    items: int


class ReleaseVerifyOut(BaseModel):
    valid: bool
    hash_ok: bool
    signature_ok: bool
    decisions_ok: bool
    versions_ok: bool


class ReviewBrief(BaseModel):
    id: uuid.UUID
    change_event_id: uuid.UUID
    status: str
    counts: dict[str, int]
    release_id: uuid.UUID | None = None


class DraftSummary(BaseModel):
    created: int
    with_blocking: int
    remaining: int
    version_ids: list[str]
    corrected: int = 0
    needs_person: int = 0


class LabelField(BaseModel):
    markets: list[str]
    languages: list[str]
    packaging_levels: list[str]
    ids: list[str]
    market: list[int]
    language: list[int]
    packaging: list[int]


class FixOut(BaseModel):
    finding_id: uuid.UUID
    rule: str
    action: str
    element_key: str | None
    value: str | None
    summary: str
    current: str | None = None


class FixList(BaseModel):
    version_id: uuid.UUID
    fixes: list[FixOut]


class FixIn(BaseModel):
    """Findings to fix with the proposals above, plus any edits the engineer typed for the manual ones."""
    finding_ids: list[uuid.UUID] = Field(default_factory=list, max_length=200)
    edits: list[EditIn] = Field(default_factory=list, max_length=50)


class FixResult(BaseModel):
    version_id: uuid.UUID
    version_no: int
    check: CheckSummary
