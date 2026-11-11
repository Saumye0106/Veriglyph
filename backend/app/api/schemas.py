"""Pydantic models for API input and output."""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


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


class ImpactItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    label_id: uuid.UUID
    required_action: str
    reason: str
    origin: str
    accepted: bool | None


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
