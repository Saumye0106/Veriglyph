"""Release gate and signed package.

A release is allowed only when every impacted label has an approved, current, clean version in the review request.
The manifest lists exactly what was approved (versions, content hashes, decisions, rule-base hashes). Its SHA-256 is
stored as content_hash and signed with HMAC-SHA256. That is a demo signature: it shows tampering, it is not a
qualified electronic signature (docs/SECURITY.md).
"""
from __future__ import annotations

import hashlib
import hmac
import uuid
from datetime import UTC, datetime
from typing import Any

import sqlalchemy as sa
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import Conflict, NotConfigured, NotFound
from app.db.lookup import get_required
from app.db.models import (
    AppUser,
    Decision,
    ImpactItem,
    Label,
    LabelVersion,
    ReleasePackage,
    ReviewItem,
    ReviewRequest,
)
from app.services import audit, review, rulebase

MIN_KEY = 32


def _sign(key: str, content_hash: str) -> str:
    return hmac.new(key.encode(), content_hash.encode(), hashlib.sha256).hexdigest()


def _hash(manifest: dict[str, Any]) -> str:
    return hashlib.sha256(audit.canonical_json(manifest).encode()).hexdigest()


def _problems(session: Session, req: ReviewRequest, items: list[ReviewItem]) -> list[str]:
    out: list[str] = []
    if req.status != "approved":
        out.append(f"the review request is {req.status}, not approved")
    covered = {get_required(session, LabelVersion, i.label_version_id).label_id for i in items}
    impacted = set(session.scalars(sa.select(ImpactItem.label_id).where(
        ImpactItem.change_event_id == req.change_event_id, ImpactItem.accepted.is_not(False))))
    if impacted - covered:
        out.append(f"{len(impacted - covered)} impacted label(s) have no review item")
    current: dict[str, str] = {}      # rule-base hash per market: the same for every label of that market
    for item in items:
        lv = get_required(session, LabelVersion, item.label_version_id)
        label = get_required(session, Label, lv.label_id)
        latest = review.latest_decision(session, item.id)
        if item.status != "approved" or latest is None or latest.outcome != "approved" or lv.state != "approved":
            out.append(f"label version {lv.id} is not approved")
            continue
        run = review.latest_check(session, lv.id)
        if label.market_code not in current:
            current[label.market_code] = rulebase.current_rule_base_hash(session, label.market_code)
        if run is None or run.rule_base_hash != current[label.market_code]:
            out.append(f"label version {lv.id}: the check is missing or the rule base changed since; check it again")
        elif review.blocking_findings(session, run):
            out.append(f"label version {lv.id} has open blocking findings")
    return out


def release(session: Session, settings: Settings, request_id: uuid.UUID, releaser: AppUser,
            reauth_at: datetime | None) -> tuple[ReleasePackage, bool]:
    """Returns (package, created). Asking again for an already released request returns the same package."""
    req = session.get(ReviewRequest, request_id, with_for_update=True)
    if req is None:
        raise NotFound("review request not found")
    existing = session.scalars(sa.select(ReleasePackage).where(ReleasePackage.review_request_id == req.id)).first()
    if existing:
        return existing, False
    if len(settings.signing_key) < MIN_KEY:
        raise NotConfigured("VERIGLYPH_SIGNING_KEY is not set (at least 32 characters); releasing is disabled")
    items = list(session.scalars(sa.select(ReviewItem).where(
        ReviewItem.review_request_id == req.id, ReviewItem.status != "superseded").order_by(ReviewItem.id)))
    problems = _problems(session, req, items)
    if problems:
        shown = "; ".join(problems[:8]) + (f"; and {len(problems) - 8} more" if len(problems) > 8 else "")
        raise Conflict(f"release blocked: {shown}")

    released_at = datetime.now(UTC)
    rows = []
    for item in items:
        lv = get_required(session, LabelVersion, item.label_version_id)
        decision = review.latest_decision(session, item.id)
        run = review.latest_check(session, lv.id)
        if decision is None or run is None:        # _problems already refused these; this only narrows the type
            raise Conflict(f"label version {lv.id} lost its decision or check during release")
        rows.append({"label_id": str(lv.label_id), "label_version_id": str(lv.id), "version_no": lv.version_no,
                     "content_hash": lv.file_hash, "decision_id": str(decision.id),
                     "reviewer_id": str(decision.reviewer_id), "signed_at": audit.iso_utc(decision.reauth_at),
                     "signature_meaning": decision.signature_meaning, "check_run_id": str(run.id),
                     "rule_base_hash": run.rule_base_hash})
    manifest: dict[str, Any] = {
        "format": "veriglyph-release-1", "review_request_id": str(req.id), "change_event_id": str(req.change_event_id),
        "released_at": audit.iso_utc(released_at), "released_by": str(releaser.id),
        "reauth_at": audit.iso_utc(reauth_at) if reauth_at else None, "items": rows}
    content_hash = _hash(manifest)
    manifest["signature"] = {"alg": "HMAC-SHA256", "value": _sign(settings.signing_key, content_hash)}

    package_id = uuid.uuid4()         # known up front: release packages are append-only, so no update after insert
    pkg = ReleasePackage(id=package_id, review_request_id=req.id, manifest=manifest,
                         package_uri=f"/api/v1/releases/{package_id}", content_hash=content_hash,
                         released_by=releaser.id, released_at=released_at)
    session.add(pkg)
    session.flush()          # the database gate runs here and refuses if anything above was missed
    for item in items:
        get_required(session, LabelVersion, item.label_version_id).state = "released"
    req.status = "released"
    audit.append(session, actor_type="user", actor_id=releaser.id, action="release.created",
                 object_type="release_package", object_id=pkg.id,
                 after={"review_request_id": str(req.id), "items": len(rows), "content_hash": content_hash})
    session.flush()
    return pkg, True


def verify(session: Session, settings: Settings, release_id: uuid.UUID) -> dict[str, Any]:
    pkg = session.get(ReleasePackage, release_id)
    if pkg is None:
        raise NotFound("release not found")
    manifest = dict(pkg.manifest)
    signature = manifest.pop("signature", {}).get("value", "")
    recomputed = _hash(manifest)
    hash_ok = recomputed == pkg.content_hash
    signature_ok = bool(settings.signing_key) and hmac.compare_digest(
        signature, _sign(settings.signing_key, pkg.content_hash))
    ids = [uuid.UUID(r["decision_id"]) for r in manifest.get("items", [])]
    found = session.scalar(sa.select(sa.func.count()).select_from(Decision).where(
        Decision.id.in_(ids), Decision.outcome == "approved")) or 0
    versions_ok = all(
        get_required(session, LabelVersion, uuid.UUID(r["label_version_id"])).file_hash == r["content_hash"]
        for r in manifest.get("items", []))
    return {"valid": hash_ok and signature_ok and found == len(ids) and versions_ok, "hash_ok": hash_ok,
            "signature_ok": signature_ok, "decisions_ok": found == len(ids), "versions_ok": versions_ok}
