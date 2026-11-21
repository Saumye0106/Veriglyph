"""SQLAlchemy 2.0 models. One class per table in docs/DATABASE.md.

Enum-like columns are text with CHECK constraints, not PostgreSQL enums, so adding a value is a
plain migration. Foreign keys are ON DELETE RESTRICT. Rules that need triggers (append-only audit,
separation of duties, release gate) live in the migrations, not here.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

import sqlalchemy as sa
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base

EMBEDDING_DIM = 1024


def _in(column: str, values: tuple[str, ...], name: str) -> sa.CheckConstraint:
    quoted = ", ".join(f"'{v}'" for v in values)
    return sa.CheckConstraint(f"{column} IN ({quoted})", name=name)


def uuid_pk() -> Mapped[uuid.UUID]:
    return mapped_column(
        sa.Uuid, primary_key=True, default=uuid.uuid4, server_default=sa.text("gen_random_uuid()")
    )


def fk(target: str, *, nullable: bool = False, index: bool = False) -> Mapped[Any]:
    return mapped_column(
        sa.ForeignKey(target, ondelete="RESTRICT"), nullable=nullable, index=index
    )


def now_col() -> Mapped[datetime]:
    return mapped_column(sa.DateTime(timezone=True), server_default=sa.func.now())


ROLES = ("admin", "regulatory", "labeling_engineer", "qa_reviewer", "auditor")
LABEL_VERSION_STATES = ("draft", "checked", "in_review", "approved", "released", "rejected")
ELEMENT_TYPES = ("text", "symbol", "udi_hri", "udi_barcode", "warning", "date", "identifier")


# ------------------------------------------------------------------ identity
class AppUser(Base):
    __tablename__ = "app_user"
    __table_args__ = (_in("role", ROLES, "role"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    email: Mapped[str] = mapped_column(sa.Text, unique=True)
    display_name: Mapped[str] = mapped_column(sa.Text)
    password_hash: Mapped[str] = mapped_column(sa.Text)
    role: Mapped[str] = mapped_column(sa.Text)
    is_active: Mapped[bool] = mapped_column(server_default=sa.true())
    failed_logins: Mapped[int] = mapped_column(server_default="0")
    locked_until: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True))
    created_at: Mapped[datetime] = now_col()


# ------------------------------------------------------- product data (mock PLM/ERP)
class Product(Base):
    __tablename__ = "product"

    id: Mapped[uuid.UUID] = uuid_pk()
    code: Mapped[str] = mapped_column(sa.Text, unique=True)
    name: Mapped[str] = mapped_column(sa.Text)
    device_class: Mapped[str | None] = mapped_column(sa.Text)
    source_system: Mapped[str] = mapped_column(sa.Text)
    source_record_id: Mapped[str] = mapped_column(sa.Text)
    created_at: Mapped[datetime] = now_col()


class ProductField(Base):
    """Versioned by valid_from/valid_to: a change closes one row and opens another."""

    __tablename__ = "product_field"
    __table_args__ = (
        sa.Index(
            "uq_product_field_current",
            "product_id",
            "key",
            unique=True,
            postgresql_where=sa.text("valid_to IS NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    product_id: Mapped[uuid.UUID] = fk("product.id", index=True)
    key: Mapped[str] = mapped_column(sa.Text)
    value: Mapped[str] = mapped_column(sa.Text)
    unit: Mapped[str | None] = mapped_column(sa.Text)
    source_system: Mapped[str] = mapped_column(sa.Text)
    source_record_id: Mapped[str] = mapped_column(sa.Text)
    valid_from: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True))
    valid_to: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True))


class Variant(Base):
    __tablename__ = "variant"

    id: Mapped[uuid.UUID] = uuid_pk()
    product_id: Mapped[uuid.UUID] = fk("product.id", index=True)
    code: Mapped[str] = mapped_column(sa.Text, unique=True)
    attributes: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=sa.text("'{}'::jsonb"))


class Market(Base):
    __tablename__ = "market"

    code: Mapped[str] = mapped_column(sa.Text, primary_key=True)
    name: Mapped[str] = mapped_column(sa.Text)
    regime: Mapped[str] = mapped_column(sa.Text)


class Language(Base):
    __tablename__ = "language"

    code: Mapped[str] = mapped_column(sa.Text, primary_key=True)
    name: Mapped[str] = mapped_column(sa.Text)


# -------------------------------------------------------------------------- labels
class Label(Base):
    __tablename__ = "label"
    __table_args__ = (
        _in("packaging_level", ("unit", "box", "shipper"), "packaging_level"),
        sa.UniqueConstraint(
            "variant_id", "market_code", "language_code", "packaging_level", name="uq_label_key"
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    variant_id: Mapped[uuid.UUID] = fk("variant.id")
    market_code: Mapped[str] = fk("market.code")
    language_code: Mapped[str] = fk("language.code")
    packaging_level: Mapped[str] = mapped_column(sa.Text)
    status: Mapped[str] = mapped_column(sa.Text, server_default="draft")
    created_at: Mapped[datetime] = now_col()


class LabelVersion(Base):
    __tablename__ = "label_version"
    __table_args__ = (
        _in("state", LABEL_VERSION_STATES, "state"),
        sa.UniqueConstraint("label_id", "version_no", name="uq_label_version_no"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    label_id: Mapped[uuid.UUID] = fk("label.id", index=True)
    version_no: Mapped[int]
    content: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=sa.text("'{}'::jsonb"))
    file_uri: Mapped[str | None] = mapped_column(sa.Text)
    file_hash: Mapped[str | None] = mapped_column(sa.Text)
    created_by: Mapped[uuid.UUID] = fk("app_user.id")
    created_at: Mapped[datetime] = now_col()
    state: Mapped[str] = mapped_column(sa.Text, server_default="draft")


class LabelElement(Base):
    __tablename__ = "label_element"
    __table_args__ = (_in("element_type", ELEMENT_TYPES, "element_type"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    label_version_id: Mapped[uuid.UUID] = fk("label_version.id", index=True)
    element_key: Mapped[str] = mapped_column(sa.Text)
    element_type: Mapped[str] = mapped_column(sa.Text)
    value: Mapped[str] = mapped_column(sa.Text)
    locale: Mapped[str | None] = mapped_column(sa.Text)
    bbox: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    ocr_confidence: Mapped[Decimal | None] = mapped_column(sa.Numeric(5, 4))
    position: Mapped[int]


# ----------------------------------------------------------- traceability and text
class ApprovedText(Base):
    __tablename__ = "approved_text"

    id: Mapped[uuid.UUID] = uuid_pk()
    key: Mapped[str] = mapped_column(sa.Text)
    language_code: Mapped[str] = fk("language.code")
    text: Mapped[str] = mapped_column(sa.Text)
    source_text_id: Mapped[uuid.UUID | None] = fk("approved_text.id", nullable=True, index=True)
    source_version: Mapped[int]
    status: Mapped[str] = mapped_column(sa.Text)
    effective_from: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True))


class Terminology(Base):
    __tablename__ = "terminology"

    id: Mapped[uuid.UUID] = uuid_pk()
    language_code: Mapped[str] = fk("language.code")
    term: Mapped[str] = mapped_column(sa.Text)
    preferred_translation: Mapped[str] = mapped_column(sa.Text)
    concept_key: Mapped[str] = mapped_column(sa.Text)


# ---------------------------------------------------------------------------- rules
class Rule(Base):
    __tablename__ = "rule"
    __table_args__ = (_in("kind", ("hard", "soft"), "kind"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    code: Mapped[str] = mapped_column(sa.Text, unique=True)
    title: Mapped[str] = mapped_column(sa.Text)
    kind: Mapped[str] = mapped_column(sa.Text)
    check_type: Mapped[str] = mapped_column(sa.Text)
    created_at: Mapped[datetime] = now_col()


class RuleVersion(Base):
    """Never edited. A change creates a new version and closes the old one with effective_to."""

    __tablename__ = "rule_version"
    __table_args__ = (
        sa.UniqueConstraint("rule_id", "version_no", name="uq_rule_version_no"),
        sa.Index("ix_rule_version_effective", "rule_id", "effective_from"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    rule_id: Mapped[uuid.UUID] = fk("rule.id")
    version_no: Mapped[int]
    params: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=sa.text("'{}'::jsonb"))
    applies_to: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=sa.text("'{}'::jsonb"))
    severity: Mapped[str] = mapped_column(sa.Text)
    citation_doc: Mapped[str | None] = mapped_column(sa.Text)
    citation_clause: Mapped[str | None] = mapped_column(sa.Text)
    citation_version: Mapped[str | None] = mapped_column(sa.Text)
    source_url: Mapped[str | None] = mapped_column(sa.Text)
    effective_from: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True))
    effective_to: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True))
    supersedes_id: Mapped[uuid.UUID | None] = fk("rule_version.id", nullable=True)


class RuleChangeProposal(Base):
    """A request to lower a rule's severity. Another person approves it, and only then is a version created."""

    __tablename__ = "rule_change_proposal"
    __table_args__ = (
        _in("status", ("pending", "approved", "rejected"), "rule_change_proposal_status"),
        sa.CheckConstraint("decided_by IS NULL OR decided_by <> proposed_by", name="rule_change_proposal_other_person"),
        sa.CheckConstraint("(status = 'pending') = (decided_by IS NULL)", name="rule_change_proposal_decided"),
        sa.Index("ix_rule_change_proposal_status", "status", "proposed_at"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    rule_id: Mapped[uuid.UUID] = fk("rule.id")
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    reason: Mapped[str] = mapped_column(sa.Text)
    proposed_by: Mapped[uuid.UUID] = fk("app_user.id")
    proposed_at: Mapped[datetime] = now_col()
    status: Mapped[str] = mapped_column(sa.Text, server_default="pending")
    decided_by: Mapped[uuid.UUID | None] = fk("app_user.id", nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True))
    decision_comment: Mapped[str | None] = mapped_column(sa.Text)


class RulePassage(Base):
    __tablename__ = "rule_passage"
    __table_args__ = (
        sa.Index(
            "ix_rule_passage_embedding",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    rule_version_id: Mapped[uuid.UUID] = fk("rule_version.id", index=True)
    text: Mapped[str] = mapped_column(sa.Text)
    embedding: Mapped[Any] = mapped_column(Vector(EMBEDDING_DIM))


class ElementSourceLink(Base):
    """Drives impact analysis (Agent 1) and the trace view. Exactly one target is set."""

    __tablename__ = "element_source_link"
    __table_args__ = (
        _in("link_type", ("product_field", "rule", "approved_text"), "link_type"),
        sa.CheckConstraint(
            "(link_type = 'product_field' AND product_field_id IS NOT NULL"
            " AND rule_version_id IS NULL AND approved_text_id IS NULL)"
            " OR (link_type = 'rule' AND rule_version_id IS NOT NULL"
            " AND product_field_id IS NULL AND approved_text_id IS NULL)"
            " OR (link_type = 'approved_text' AND approved_text_id IS NOT NULL"
            " AND product_field_id IS NULL AND rule_version_id IS NULL)",
            name="one_target",
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    label_element_id: Mapped[uuid.UUID] = fk("label_element.id", index=True)
    link_type: Mapped[str] = mapped_column(sa.Text)
    product_field_id: Mapped[uuid.UUID | None] = fk("product_field.id", nullable=True, index=True)
    rule_version_id: Mapped[uuid.UUID | None] = fk("rule_version.id", nullable=True, index=True)
    approved_text_id: Mapped[uuid.UUID | None] = fk("approved_text.id", nullable=True, index=True)
    note: Mapped[str | None] = mapped_column(sa.Text)


# -------------------------------------------------------------------- change, impact
class ChangeEvent(Base):
    __tablename__ = "change_event"
    __table_args__ = (sa.UniqueConstraint("source_system", "source_record_id", name="uq_change_event_source"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    type: Mapped[str] = mapped_column(sa.Text)
    source_system: Mapped[str] = mapped_column(sa.Text)
    source_record_id: Mapped[str] = mapped_column(sa.Text)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    received_at: Mapped[datetime] = now_col()
    status: Mapped[str] = mapped_column(sa.Text, server_default="received")


class ImpactItem(Base):
    __tablename__ = "impact_item"
    __table_args__ = (_in("origin", ("deterministic", "llm_suggested"), "origin"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    change_event_id: Mapped[uuid.UUID] = fk("change_event.id", index=True)
    label_id: Mapped[uuid.UUID] = fk("label.id", index=True)
    required_action: Mapped[str] = mapped_column(sa.Text)
    reason: Mapped[str] = mapped_column(sa.Text)
    origin: Mapped[str] = mapped_column(sa.Text)
    accepted: Mapped[bool | None]
    path: Mapped[dict[str, Any] | list[Any]] = mapped_column(JSONB, server_default=sa.text("'[]'::jsonb"))


# ------------------------------------------------------------------------- findings
class CheckRun(Base):
    __tablename__ = "check_run"

    id: Mapped[uuid.UUID] = uuid_pk()
    label_version_id: Mapped[uuid.UUID] = fk("label_version.id", index=True)
    rule_base_hash: Mapped[str] = mapped_column(sa.Text)
    started_at: Mapped[datetime] = now_col()
    finished_at: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True))
    status: Mapped[str] = mapped_column(sa.Text)


class Finding(Base):
    __tablename__ = "finding"
    __table_args__ = (
        _in("kind", ("hard", "soft"), "kind"),
        _in("status", ("open", "accepted_fix", "waived", "resolved"), "status"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    check_run_id: Mapped[uuid.UUID] = fk("check_run.id", index=True)
    label_element_id: Mapped[uuid.UUID | None] = fk("label_element.id", nullable=True, index=True)
    rule_version_id: Mapped[uuid.UUID] = fk("rule_version.id")
    passage_id: Mapped[uuid.UUID | None] = fk("rule_passage.id", nullable=True)
    severity: Mapped[str] = mapped_column(sa.Text)
    kind: Mapped[str] = mapped_column(sa.Text)
    expected: Mapped[str] = mapped_column(sa.Text)
    found: Mapped[str] = mapped_column(sa.Text)
    message: Mapped[str] = mapped_column(sa.Text)
    suggested_fix: Mapped[str | None] = mapped_column(sa.Text)
    status: Mapped[str] = mapped_column(sa.Text, server_default="open")


# ------------------------------------------------------------------ review, release
class ReviewRequest(Base):
    __tablename__ = "review_request"

    id: Mapped[uuid.UUID] = uuid_pk()
    change_event_id: Mapped[uuid.UUID] = fk("change_event.id", index=True)
    opened_by: Mapped[uuid.UUID] = fk("app_user.id")
    opened_at: Mapped[datetime] = now_col()
    status: Mapped[str] = mapped_column(sa.Text, server_default="open")


class ReviewItem(Base):
    __tablename__ = "review_item"

    id: Mapped[uuid.UUID] = uuid_pk()
    review_request_id: Mapped[uuid.UUID] = fk("review_request.id", index=True)
    label_version_id: Mapped[uuid.UUID] = fk("label_version.id", index=True)
    status: Mapped[str] = mapped_column(sa.Text, server_default="pending")


class Decision(Base):
    """Append-only (trigger). The reviewer must differ from the label version's author (trigger)."""

    __tablename__ = "decision"
    __table_args__ = (_in("outcome", ("approved", "rejected"), "outcome"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    review_item_id: Mapped[uuid.UUID] = fk("review_item.id", index=True)
    reviewer_id: Mapped[uuid.UUID] = fk("app_user.id")
    outcome: Mapped[str] = mapped_column(sa.Text)
    comment: Mapped[str | None] = mapped_column(sa.Text)
    signature_meaning: Mapped[str] = mapped_column(sa.Text)
    reauth_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True))
    decided_at: Mapped[datetime] = now_col()


class ReleasePackage(Base):
    """Insertable only when every review item of the request has an approved decision (trigger)."""

    __tablename__ = "release_package"

    id: Mapped[uuid.UUID] = uuid_pk()
    review_request_id: Mapped[uuid.UUID] = fk("review_request.id", index=True)
    manifest: Mapped[dict[str, Any]] = mapped_column(JSONB)
    package_uri: Mapped[str] = mapped_column(sa.Text)
    content_hash: Mapped[str] = mapped_column(sa.Text)
    released_by: Mapped[uuid.UUID] = fk("app_user.id")
    released_at: Mapped[datetime] = now_col()


# ------------------------------------------------------------------------------ audit
class AuditEvent(Base):
    """Append-only and hash-chained. Write only through app.services.audit."""

    __tablename__ = "audit_event"
    __table_args__ = (
        _in("actor_type", ("user", "agent", "system"), "actor_type"),
        sa.Index("ix_audit_event_object", "object_type", "object_id"),
        sa.Index("ix_audit_event_occurred_at", "occurred_at"),
    )

    id: Mapped[int] = mapped_column(sa.BigInteger, sa.Identity(always=True), primary_key=True)
    occurred_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True))
    actor_id: Mapped[uuid.UUID | None] = fk("app_user.id", nullable=True)
    actor_type: Mapped[str] = mapped_column(sa.Text)
    action: Mapped[str] = mapped_column(sa.Text)
    object_type: Mapped[str] = mapped_column(sa.Text)
    object_id: Mapped[str] = mapped_column(sa.Text)
    before: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    after: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    reason: Mapped[str | None] = mapped_column(sa.Text)
    prev_hash: Mapped[str] = mapped_column(sa.String(64), unique=True)
    hash: Mapped[str] = mapped_column(sa.String(64), unique=True)


class LlmCallLog(Base):
    __tablename__ = "llm_call_log"

    id: Mapped[uuid.UUID] = uuid_pk()
    audit_event_id: Mapped[int] = fk("audit_event.id", index=True)
    model: Mapped[str] = mapped_column(sa.Text)
    prompt_hash: Mapped[str] = mapped_column(sa.Text)
    prompt: Mapped[str] = mapped_column(sa.Text)
    passage_ids: Mapped[list[uuid.UUID]] = mapped_column(ARRAY(sa.Uuid), server_default=sa.text("'{}'"))
    response: Mapped[dict[str, Any]] = mapped_column(JSONB)
    latency_ms: Mapped[int]
