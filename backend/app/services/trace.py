"""Trace and export for one label version (PRD FR-21, FR-22).

For each element: the product field, rule or approved text it comes from, and the findings on it. For the version: the
change order, the review and each signed decision, and the release package. Read-only.
"""
from __future__ import annotations

import uuid
from typing import Any

import sqlalchemy as sa
from sqlalchemy.orm import Session

from app.core.errors import NotFound
from app.db.lookup import get_required
from app.db.models import (
    ApprovedText,
    AppUser,
    AuditEvent,
    ChangeEvent,
    Decision,
    ElementSourceLink,
    Finding,
    Label,
    LabelElement,
    LabelVersion,
    ProductField,
    ReleasePackage,
    ReviewItem,
    ReviewRequest,
    Rule,
    RuleVersion,
)
from app.services import chain_cache, review


def _sources(session: Session, element_ids: list[uuid.UUID]) -> dict[uuid.UUID, list[dict[str, Any]]]:
    out: dict[uuid.UUID, list[dict[str, Any]]] = {i: [] for i in element_ids}
    rows = session.execute(
        sa.select(ElementSourceLink, ProductField, RuleVersion, Rule, ApprovedText)
        .outerjoin(ProductField, ProductField.id == ElementSourceLink.product_field_id)
        .outerjoin(RuleVersion, RuleVersion.id == ElementSourceLink.rule_version_id)
        .outerjoin(Rule, Rule.id == RuleVersion.rule_id)
        .outerjoin(ApprovedText, ApprovedText.id == ElementSourceLink.approved_text_id)
        .where(ElementSourceLink.label_element_id.in_(element_ids))).all()
    for link, pf, rv, rule, at in rows:
        if link.link_type == "product_field":
            src = {"type": "product_field", "name": pf.key, "value": f"{pf.value} {pf.unit or ''}".strip(),
                   "system": pf.source_system, "record": pf.source_record_id, "current": pf.valid_to is None}
        elif link.link_type == "rule":
            src = {"type": "rule", "name": rule.code, "title": rule.title, "version": rv.version_no,
                   "citation": ", ".join(dict.fromkeys(
                       x for x in (rv.citation_doc, rv.citation_clause, rv.citation_version) if x))}
        else:
            src = {"type": "approved_text", "name": at.key, "value": at.text, "version": at.source_version,
                   "status": at.status, "language": at.language_code}
        src["note"] = link.note
        out[link.label_element_id].append(src)
    return out


def trace(session: Session, version_id: uuid.UUID) -> dict[str, Any]:
    lv = session.get(LabelVersion, version_id)
    if lv is None:
        raise NotFound("label version not found")
    label = get_required(session, Label, lv.label_id)
    author = get_required(session, AppUser, lv.created_by)
    elements = list(session.scalars(sa.select(LabelElement).where(LabelElement.label_version_id == lv.id)
                                    .order_by(LabelElement.position)))
    run = review.latest_check(session, lv.id)
    findings: dict[uuid.UUID, list[dict[str, Any]]] = {}
    if run is not None:
        for f, rule in session.execute(
                sa.select(Finding, Rule).join(RuleVersion, RuleVersion.id == Finding.rule_version_id)
                .join(Rule, Rule.id == RuleVersion.rule_id).where(Finding.check_run_id == run.id)):
            if f.label_element_id is not None:
                findings.setdefault(f.label_element_id, []).append(
                {"rule": rule.code, "severity": f.severity, "message": f.message, "status": f.status})
    sources = _sources(session, [e.id for e in elements])
    change_id = (lv.content or {}).get("created_for_change")
    items = list(session.scalars(sa.select(ReviewItem).where(ReviewItem.label_version_id == lv.id)
                                 .order_by(ReviewItem.id)))
    review_out = None
    if items:
        item = items[-1]
        req = get_required(session, ReviewRequest, item.review_request_id)
        change_id = change_id or str(req.change_event_id)
        decisions = session.execute(
            sa.select(Decision, AppUser).join(AppUser, AppUser.id == Decision.reviewer_id)
            .where(Decision.review_item_id == item.id).order_by(Decision.decided_at)).all()
        release = session.scalars(sa.select(ReleasePackage).where(ReleasePackage.review_request_id == req.id)).first()
        review_out = {
            "request_id": req.id, "item_id": item.id, "status": item.status,
            "decisions": [{"id": d.id, "reviewer": u.display_name, "outcome": d.outcome, "meaning": d.signature_meaning,
                           "comment": d.comment, "decided_at": d.decided_at} for d, u in decisions],
            "release": None if release is None else {"id": release.id, "content_hash": release.content_hash,
                                                    "released_at": release.released_at}}
    change = session.get(ChangeEvent, uuid.UUID(str(change_id))) if change_id else None
    rows = [{"element_key": e.element_key, "element_type": e.element_type, "locale": e.locale, "value": e.value,
             "sources": sources[e.id], "findings": findings.get(e.id, [])} for e in elements]
    traced = sum(bool(r["sources"]) for r in rows)
    return {
        "version": {"id": lv.id, "label_id": lv.label_id, "version_no": lv.version_no, "state": lv.state,
                    "market": label.market_code, "language": label.language_code,
                    "author": author.display_name, "created_at": lv.created_at},
        "change": None if change is None else {"id": change.id, "type": change.type,
                                               "source_system": change.source_system,
                                               "source_record_id": change.source_record_id},
        "check": None if run is None else {"id": run.id, "rule_base_hash": run.rule_base_hash,
                                           "started_at": run.started_at},
        "review": review_out, "elements": rows,
        "completeness": {"elements": len(rows), "with_source": traced,
                         "ratio": traced / len(rows) if rows else 1.0}}


def export(session: Session, version_id: uuid.UUID) -> dict[str, Any]:
    """The trace plus every audit event that touches this version, its review items, decisions and release."""
    t = trace(session, version_id)
    ids = {str(version_id)}
    if t["review"]:
        ids |= {str(t["review"]["request_id"]), str(t["review"]["item_id"])}
        ids |= {str(d["id"]) for d in t["review"]["decisions"]}
        if t["review"]["release"]:
            ids.add(str(t["review"]["release"]["id"]))
    if t["check"]:
        ids.add(str(t["check"]["id"]))
    events = session.scalars(sa.select(AuditEvent).where(AuditEvent.object_id.in_(ids)).order_by(AuditEvent.id))
    trail = [{"id": e.id, "occurred_at": e.occurred_at, "actor_type": e.actor_type,
              "actor_id": e.actor_id, "action": e.action, "object_type": e.object_type, "object_id": e.object_id,
              "before": e.before, "after": e.after, "reason": e.reason, "prev_hash": e.prev_hash, "hash": e.hash}
             for e in events]
    return {"trace": t, "trail": trail, "chain_verified_events": chain_cache.verified_count(session)}
