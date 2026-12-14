"""Review requests, signed decisions and diffs. The human gate between the agents and release."""
from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

import sqlalchemy as sa
from sqlalchemy.orm import Session

from app.core.errors import Conflict, NotFound, PermissionDenied, ValidationFailed
from app.db.lookup import get_required
from app.db.models import (
    AppUser,
    ChangeEvent,
    CheckRun,
    Decision,
    Finding,
    ImpactItem,
    Label,
    LabelElement,
    LabelVersion,
    ReviewItem,
    ReviewRequest,
    Rule,
    RuleVersion,
)
from app.rules.catalog import BLOCKING_SEVERITIES
from app.services import audit, rulebase

OPEN_STATUSES = ("open", "changes_requested")


def latest_check(session: Session, version_id: uuid.UUID) -> CheckRun | None:
    return session.scalars(sa.select(CheckRun).where(CheckRun.label_version_id == version_id,
                                                     CheckRun.status == "completed")
                           .order_by(CheckRun.started_at.desc(), CheckRun.id.desc())).first()


def latest_decision(session: Session, item_id: uuid.UUID) -> Decision | None:
    return session.scalars(sa.select(Decision).where(Decision.review_item_id == item_id)
                           .order_by(Decision.decided_at.desc())).first()


# critical first, then major, minor, info (a plain ORDER BY on the text would put info before major)
SEVERITY_ORDER = sa.case({"critical": 0, "major": 1, "minor": 2, "info": 3}, value=Finding.severity, else_=4)


def blocking_findings(session: Session, run: CheckRun) -> int:
    return session.scalar(sa.select(sa.func.count()).select_from(Finding).where(
        Finding.check_run_id == run.id, Finding.status == "open", Finding.severity.in_(BLOCKING_SEVERITIES))) or 0


def check_is_current(session: Session, run: CheckRun, market: str) -> bool:
    return run.rule_base_hash == rulebase.current_rule_base_hash(session, market)


def _request(session: Session, request_id: uuid.UUID, lock: bool = False) -> ReviewRequest:
    req = session.get(ReviewRequest, request_id, with_for_update=lock)
    if req is None:
        raise NotFound("review request not found")
    return req


def _item(session: Session, request_id: uuid.UUID, item_id: uuid.UUID, lock: bool = False) -> ReviewItem:
    item = session.get(ReviewItem, item_id, with_for_update=lock)
    if item is None or item.review_request_id != request_id:
        raise NotFound("review item not found")
    return item


def _add_item(session: Session, req: ReviewRequest, lv: LabelVersion, actor: uuid.UUID) -> ReviewItem:
    if lv.state != "draft":
        raise Conflict(f"label version {lv.id} is {lv.state}; only drafts can be sent to review")
    if latest_check(session, lv.id) is None:
        raise Conflict(f"label version {lv.id} has not been checked; run the check first")
    lv.state = "in_review"       # freezes the content (database trigger)
    item = ReviewItem(review_request_id=req.id, label_version_id=lv.id, status="pending")
    session.add(item)
    session.flush()
    audit.append(session, actor_type="user", actor_id=actor, action="review_item.added", object_type="review_item",
                 object_id=item.id, after={"review_request_id": str(req.id), "label_version_id": str(lv.id),
                                           "content_hash": lv.file_hash})
    return item


def open_review(session: Session, change_event_id: uuid.UUID, version_ids: list[uuid.UUID],
                actor: uuid.UUID) -> ReviewRequest:
    # the lock orders this against dismissal (services/dismissal.py): a label is either dismissed before the review
    # reads the impact set, or the dismissal sees the review and is refused
    event = session.get(ChangeEvent, change_event_id, with_for_update=True)
    if event is None:
        raise NotFound("change not found")
    if event.status != "analyzed":
        raise Conflict("run the impact analysis for this change first")
    if len(set(version_ids)) != len(version_ids):
        raise ValidationFailed("the same label version is listed twice")
    versions = {v.id: v for v in session.scalars(sa.select(LabelVersion).where(LabelVersion.id.in_(version_ids)))}
    missing = [str(v) for v in version_ids if v not in versions]
    if missing:
        raise ValidationFailed(f"label versions not found: {', '.join(missing)}")
    labels = [versions[v].label_id for v in version_ids]
    if len(set(labels)) != len(labels):
        raise ValidationFailed("two versions of the same label are listed")
    impacted = set(session.scalars(sa.select(ImpactItem.label_id).where(
        ImpactItem.change_event_id == event.id, ImpactItem.accepted.is_not(False))))
    outside = [str(lab) for lab in labels if lab not in impacted]
    if outside:
        raise ValidationFailed(f"labels not in the impact set of this change: {', '.join(outside)}")
    req = ReviewRequest(change_event_id=event.id, opened_by=actor, status="open")
    session.add(req)
    session.flush()
    for vid in version_ids:
        _add_item(session, req, versions[vid], actor)
    audit.append(session, actor_type="user", actor_id=actor, action="review.opened", object_type="review_request",
                 object_id=req.id, after={"change_event_id": str(event.id), "items": len(version_ids)})
    return req


def replace_item(session: Session, request_id: uuid.UUID, version_id: uuid.UUID, actor: uuid.UUID) -> ReviewItem:
    """After a rejection: send a fixed version of the same label. The rejected item is marked superseded."""
    req = _request(session, request_id)
    if req.status not in OPEN_STATUSES:
        raise Conflict(f"review request is {req.status}")
    lv = session.get(LabelVersion, version_id)
    if lv is None:
        raise NotFound("label version not found")
    rejected = session.scalars(sa.select(ReviewItem).join(LabelVersion, LabelVersion.id == ReviewItem.label_version_id)
                               .where(ReviewItem.review_request_id == req.id, ReviewItem.status == "rejected",
                                      LabelVersion.label_id == lv.label_id)).first()
    if rejected is None:
        raise Conflict("this request has no rejected item for that label")
    item = _add_item(session, req, lv, actor)
    rejected.status = "superseded"
    audit.append(session, actor_type="user", actor_id=actor, action="review_item.superseded",
                 object_type="review_item", object_id=rejected.id, after={"replaced_by": str(item.id)})
    refresh_status(session, req)
    return item


def refresh_status(session: Session, req: ReviewRequest) -> str:
    statuses = list(session.scalars(sa.select(ReviewItem.status).where(
        ReviewItem.review_request_id == req.id, ReviewItem.status != "superseded")))
    if req.status == "released":
        return req.status
    if "rejected" in statuses:
        new = "changes_requested"
    elif statuses and all(s == "approved" for s in statuses):
        new = "approved"
    else:
        new = "open"
    if new != req.status:
        req.status = new
        audit.append(session, actor_type="system", action="review.status_changed", object_type="review_request",
                     object_id=req.id, after={"status": new})
    return new


def decide(session: Session, request_id: uuid.UUID, item_id: uuid.UUID, reviewer: AppUser,
           reauth_at: datetime | None, outcome: str, comment: str | None, meaning: str) -> Decision:
    if outcome not in ("approved", "rejected"):
        raise ValidationFailed("outcome must be approved or rejected")
    if outcome == "rejected" and not (comment and comment.strip()):
        raise ValidationFailed("a rejection needs a comment")
    if not meaning.strip():
        raise ValidationFailed("state what the signature means, for example 'reviewed and approved'")
    if reauth_at is None:
        raise PermissionDenied("sign with a fresh password re-entry")
    # The request row is locked too, so two reviewers finishing the last two items cannot both see the other as
    # pending and leave the request "open" for good. Same order as release (request first), so no deadlock.
    req = _request(session, request_id, lock=True)
    item = _item(session, request_id, item_id, lock=True)   # two signers at once: the second waits, then sees "decided"
    if req.status not in OPEN_STATUSES or item.status != "pending":
        raise Conflict(f"item is {item.status} in a {req.status} request; it cannot be decided")
    lv = get_required(session, LabelVersion, item.label_version_id)
    if lv.created_by == reviewer.id:
        raise PermissionDenied("the author of a label version cannot decide on it")
    if outcome == "approved":
        run = latest_check(session, lv.id)
        label = get_required(session, Label, lv.label_id)
        if run is None or not check_is_current(session, run, label.market_code):
            raise Conflict("the rule base changed since the last check; run the check again before approving")
        if blocking_findings(session, run):
            raise Conflict("open blocking findings; reject the item so a corrected version can be sent")
    decision = Decision(review_item_id=item.id, reviewer_id=reviewer.id, outcome=outcome, comment=comment,
                        signature_meaning=meaning.strip(), reauth_at=reauth_at, decided_at=datetime.now(UTC))
    session.add(decision)
    item.status = outcome
    lv.state = "approved" if outcome == "approved" else "rejected"
    session.flush()
    audit.append(session, actor_type="user", actor_id=reviewer.id, action="decision.made", object_type="decision",
                 object_id=decision.id,
                 after={"review_request_id": str(req.id), "review_item_id": str(item.id),
                        "label_version_id": str(lv.id), "content_hash": lv.file_hash, "outcome": outcome,
                        "signature_meaning": decision.signature_meaning, "signed_at": reauth_at.isoformat()},
                 reason=comment)
    refresh_status(session, req)
    return decision


def diff(session: Session, lv: LabelVersion) -> dict[str, Any]:
    """Element-level changes against the latest earlier approved or released version (else the previous one)."""
    earlier = sa.select(LabelVersion).where(LabelVersion.label_id == lv.label_id,
                                            LabelVersion.version_no < lv.version_no)
    base = (session.scalars(earlier.where(LabelVersion.state.in_(("approved", "released")))
                            .order_by(LabelVersion.version_no.desc())).first()
            or session.scalars(earlier.order_by(LabelVersion.version_no.desc())).first())

    def elements(version_id: uuid.UUID) -> dict[str, str]:
        rows = session.execute(sa.select(LabelElement.element_key, LabelElement.value)
                               .where(LabelElement.label_version_id == version_id)).all()
        return {k: v for k, v in rows}

    after = elements(lv.id)
    before = elements(base.id) if base else {}
    changes = (
        [{"element_key": k, "change": "added", "before": None, "after": v} for k, v in after.items()
         if k not in before]
        + [{"element_key": k, "change": "removed", "before": v, "after": None} for k, v in before.items()
           if k not in after]
        + [{"element_key": k, "change": "changed", "before": before[k], "after": v} for k, v in after.items()
           if k in before and before[k] != v])
    changes.sort(key=lambda c: c["element_key"] or "")
    return {"baseline_version_id": base.id if base else None, "changes": changes}


def item_detail(session: Session, request_id: uuid.UUID, item_id: uuid.UUID) -> dict[str, Any]:
    req = _request(session, request_id)
    item = _item(session, request_id, item_id)
    lv = get_required(session, LabelVersion, item.label_version_id)
    label = get_required(session, Label, lv.label_id)
    run = latest_check(session, lv.id)
    findings: list[dict[str, Any]] = []
    if run:
        rows = session.execute(
            sa.select(Finding, Rule.code, RuleVersion.citation_doc, RuleVersion.citation_clause,
                      RuleVersion.citation_version, RuleVersion.version_no)
            .join(RuleVersion, RuleVersion.id == Finding.rule_version_id)
            .join(Rule, Rule.id == RuleVersion.rule_id).where(Finding.check_run_id == run.id)
            .order_by(SEVERITY_ORDER, Rule.code)).all()
        findings = [{"id": f.id, "rule_code": code, "rule_version_no": vno, "severity": f.severity,
                     "status": f.status, "kind": f.kind, "blocking": f.severity in BLOCKING_SEVERITIES,
                     "message": f.message, "expected": f.expected, "found": f.found,
                     "suggested_fix": f.suggested_fix, "citation_doc": doc, "citation_clause": clause,
                     "citation_version": cver}
                    for f, code, doc, clause, cver, vno in rows]
    decision = latest_decision(session, item.id)
    reasons = list(session.scalars(sa.select(ImpactItem.reason).where(
        ImpactItem.change_event_id == req.change_event_id, ImpactItem.label_id == label.id)))
    return {
        "id": item.id, "status": item.status,
        "label": {"id": label.id, "market": label.market_code, "language": label.language_code,
                  "packaging_level": label.packaging_level},
        "version": {"id": lv.id, "version_no": lv.version_no, "state": lv.state, "created_by": lv.created_by,
                    "content_hash": lv.file_hash},
        "reasons": reasons, "diff": diff(session, lv),
        "check": None if run is None else {
            "run_id": run.id, "current": check_is_current(session, run, label.market_code),
            "blocking": sum(f["blocking"] and f["status"] == "open" for f in findings), "findings": findings},
        "decision": None if decision is None else {
            "outcome": decision.outcome, "reviewer_id": decision.reviewer_id, "comment": decision.comment,
            "signature_meaning": decision.signature_meaning, "decided_at": decision.decided_at},
    }
