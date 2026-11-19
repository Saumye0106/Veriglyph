"""What the two agents did, what is left for each person, and the bulk fix for a change.

Everything here reads existing tables, or calls the same services the single-label endpoints use. Nothing writes
audit events of its own except through those services.
"""
from __future__ import annotations

import re
import uuid
from datetime import UTC, datetime
from typing import Any

import sqlalchemy as sa
from sqlalchemy.orm import Session

from app.agents import compliance
from app.core.errors import Conflict, NotFound
from app.db.models import (
    AppUser,
    AuditEvent,
    ChangeEvent,
    Finding,
    Label,
    LabelVersion,
    ReviewItem,
    ReviewRequest,
    Rule,
    RuleVersion,
)
from app.rules.catalog import BLOCKING_SEVERITIES, RULES
from app.services import fixes, review, rulebase, versions, workboard

_NOT_RUN_ELEMENT = re.compile(r"\(element ([\w.]+)\)$")
CHECK_TYPE_TO_ID = {rulebase.SYMBOL_CHECK_TYPE: "missing_symbol"}


# ------------------------------------------------------------------------------------------ agent activity
def activity(session: Session, change_id: uuid.UUID) -> dict[str, Any]:
    """What Agent 1 and Agent 2 did for this change, from the audit log and the check runs."""
    event = session.get(ChangeEvent, change_id)
    if event is None:
        raise NotFound("change not found")
    impact = session.scalars(sa.select(AuditEvent).where(
        AuditEvent.action == "impact.computed", AuditEvent.object_type == "change_event",
        AuditEvent.object_id == str(change_id)).order_by(AuditEvent.id.desc())).first()
    agent1 = None if impact is None else {
        "ran_at": impact.occurred_at, "labels": (impact.after or {}).get("labels", 0),
        "triggered_by": "agent" if impact.actor_type == "agent" else "user", "method": "deterministic",
        "detail": "Follows the product-to-label links in the database. No model is involved."}
    runs = session.execute(sa.text("""
        SELECT count(*) AS runs, count(DISTINCT r.label_version_id) AS versions, max(r.started_at) AS last_at,
               count(DISTINCT r.rule_base_hash) AS hashes
          FROM check_run r JOIN label_version v ON v.id = r.label_version_id
         WHERE r.status = 'completed' AND v.content ->> 'created_for_change' = :c"""), {"c": str(change_id)}).one()
    board = workboard.progress(session, change_id)
    latest_hash = session.scalar(sa.text("""
        SELECT r.rule_base_hash FROM check_run r JOIN label_version v ON v.id = r.label_version_id
         WHERE r.status = 'completed' AND v.content ->> 'created_for_change' = :c
         ORDER BY r.started_at DESC, r.id DESC LIMIT 1"""), {"c": str(change_id)})
    agent2 = None if runs.runs == 0 else {
        "last_run_at": runs.last_at, "runs": runs.runs, "labels_checked": board["checked"],
        "blocking": board["blocking"], "rule_base_hash": latest_hash, "method": "deterministic",
        "rule_bases_used": runs.hashes,
        "detail": "Ten fixed checks against the product master and approved wording. Soft (text) checks are not built."}
    blocked = blocked_versions(session, change_id)
    return {"change_id": change_id, "agent1": agent1, "agent2": agent2, "progress": board,
            "blocked_drafts": len(blocked), "fixable_drafts": fixable_count(session, blocked)}


# ------------------------------------------------------------------------------------------ per-label checklist
def checklist(session: Session, version_id: uuid.UUID) -> dict[str, Any]:
    """Every rule in force for this label's market, marked passed, found or could not run, for the latest check."""
    lv = session.get(LabelVersion, version_id)
    if lv is None:
        raise NotFound("label version not found")
    label = session.get(Label, lv.label_id)
    run = review.latest_check(session, lv.id)
    if run is None:
        return {"version_id": version_id, "check_run_id": None, "items": []}
    now = datetime.now(UTC)
    hard = rulebase.hard_rule_versions(session, now)
    symbol = rulebase.symbol_rule_version(session, label.market_code, now)
    rows = session.execute(
        sa.select(Finding, Rule.check_type).join(RuleVersion, RuleVersion.id == Finding.rule_version_id)
        .join(Rule, Rule.id == RuleVersion.rule_id).where(Finding.check_run_id == run.id)
        .order_by(review.SEVERITY_ORDER, Finding.id)).all()
    found: dict[str, list[Finding]] = {}
    not_run: dict[str, Finding] = {}
    for f, check_type in rows:
        rid = CHECK_TYPE_TO_ID.get(check_type, check_type)
        if rid == "check_not_run":
            m = _NOT_RUN_ELEMENT.search(f.message)
            not_run[m.group(1) if m else "unknown"] = f
        else:
            found.setdefault(rid, []).append(f)
    items = []
    in_force = {rid: rv for rid, rv in hard.items() if rid != "check_not_run"}
    if symbol is not None:
        in_force["missing_symbol"] = symbol
    for rid, rv in in_force.items():
        rule = RULES[rid]
        fs = found.get(rid, [])
        skipped = next((f for key, f in not_run.items() if key == rid or key in (rule.element_key or "")), None)
        status = "found" if fs else ("not_run" if skipped else "passed")
        items.append({
            "rule_id": rid, "title": rule.title, "severity": rv.severity, "status": status,
            "blocking": bool(fs) and rv.severity in BLOCKING_SEVERITIES,
            "citation_doc": rv.citation_doc, "citation_clause": rv.citation_clause,
            "finding_ids": [f.id for f in fs],
            "detail": fs[0].message if fs else (skipped.found if skipped else None)})
    order = {"found": 0, "not_run": 1, "passed": 2}
    items.sort(key=lambda i: (order[i["status"]], i["title"]))
    return {"version_id": version_id, "check_run_id": run.id, "items": items,
            "passed": sum(i["status"] == "passed" for i in items),
            "found": sum(i["status"] == "found" for i in items),
            "not_run": sum(i["status"] == "not_run" for i in items)}


# ------------------------------------------------------------------------------------------ bulk fix
def blocked_versions(session: Session, change_id: uuid.UUID) -> list[uuid.UUID]:
    """Latest draft per impacted label whose latest check still has a blocking finding."""
    rows = session.execute(workboard._q(workboard._BASE + "SELECT version_id FROM board WHERE stage = 'blocking' "
                                        "ORDER BY impact_id"), workboard._params(change_id)).all()
    return [r.version_id for r in rows]


FIXABLE_SAMPLE = 200


def fixable_count(session: Session, blocked: list[uuid.UUID]) -> int:
    """How many blocked drafts have at least one fix Agent 2 can apply. Looks at the first FIXABLE_SAMPLE only; if
    there are more blocked drafts than that, the rest are assumed fixable so the button is not hidden wrongly."""
    head = blocked[:FIXABLE_SAMPLE]
    n = sum(any(f.action != "manual" for f in fixes.propose(session, v)) for v in head)
    return n + max(len(blocked) - FIXABLE_SAMPLE, 0)


def fix_blocked(session: Session, change_id: uuid.UUID, author_id: uuid.UUID, limit: int) -> dict[str, Any]:
    """Apply every deterministic fix Agent 2 proposes to the blocked drafts of a change, at most `limit` drafts a call.

    A draft with nothing fixable (only findings that need a person) is counted as `needs_person` and left alone.
    Each fix makes a new draft that keeps the change tag and is checked again, exactly like the single-label fix.
    """
    event = session.get(ChangeEvent, change_id)
    if event is None:
        raise NotFound("change not found")
    if event.status != "analyzed":
        raise Conflict("run the impact analysis for this change first")
    todo = blocked_versions(session, change_id)
    fixed = still_blocking = needs_person = 0
    approved = compliance.approved_dict(session)
    attempted = processed = 0
    for vid in todo:
        if attempted >= limit:
            break
        processed += 1
        base = session.get(LabelVersion, vid)
        edits = fixes.edits_for(session, vid, [f.finding_id for f in fixes.propose(session, vid)
                                               if f.action != "manual"])
        if not edits:
            needs_person += 1
            continue
        attempted += 1
        new = versions.create_version(session, base.label_id, author_id, edits, from_version_id=base.id,
                                      change_event_id=change_id)
        run = compliance.run(session, new.id, actor_id=author_id, approved=approved)
        if review.blocking_findings(session, run):
            still_blocking += 1
        else:
            fixed += 1
    return {"fixed": fixed, "still_blocking": still_blocking, "needs_person": needs_person,
            "remaining": len(todo) - processed}


# ------------------------------------------------------------------------------------------ work queues
def _changes(session: Session, limit: int = 30) -> list[ChangeEvent]:
    return list(session.scalars(sa.select(ChangeEvent).order_by(ChangeEvent.received_at.desc()).limit(limit)))


def _entry(event: ChangeEvent, kind: str, count: int, **extra: Any) -> dict[str, Any]:
    return {"kind": kind, "change_id": event.id, "change_type": event.type,
            "source_record_id": event.source_record_id, "count": count, **extra}


def queue(session: Session, user: AppUser) -> dict[str, Any]:
    """What this person can act on now. Each entry names the change (and review) to open."""
    role, tasks = user.role, []
    changes = _changes(session)
    if role in ("regulatory", "admin"):
        tasks += [_entry(e, "run_impact", 1) for e in changes if e.status == "received"]
    if role == "labeling_engineer":
        for e in changes:
            if e.status != "analyzed":
                continue
            p = workboard.progress(session, e.id)
            todo = p["impacted"] - p["drafted"]
            if todo > 0:
                tasks.append(_entry(e, "prepare_drafts", todo))
            if p["blocking"] > 0:
                tasks.append(_entry(e, "fix_blocking", p["blocking"],
                                    fixable=fixable_count(session, blocked_versions(session, e.id))))
            if p["rejected"] > 0:
                tasks.append(_entry(e, "rework_rejected", p["rejected"]))
    if role in ("qa_reviewer", "regulatory", "admin"):
        pending = session.execute(
            sa.select(ReviewRequest.id, ReviewRequest.change_event_id, sa.func.count(ReviewItem.id))
            .join(ReviewItem, ReviewItem.review_request_id == ReviewRequest.id)
            .join(LabelVersion, LabelVersion.id == ReviewItem.label_version_id)
            .where(ReviewRequest.status.in_(review.OPEN_STATUSES), ReviewItem.status == "pending",
                   LabelVersion.created_by != user.id)
            .group_by(ReviewRequest.id, ReviewRequest.change_event_id)).all() if role != "admin" else []
        by_id = {e.id: e for e in changes}
        for req_id, change_id, n in pending:
            event = by_id.get(change_id) or session.get(ChangeEvent, change_id)
            tasks.append(_entry(event, "decide", n, review_id=req_id))
    if role in ("regulatory", "admin"):
        ready = session.execute(sa.text(
            "SELECT r.id, r.change_event_id, count(i.id) AS n FROM review_request r "
            "JOIN review_item i ON i.review_request_id = r.id AND i.status = 'approved' "
            "WHERE r.status = 'approved' GROUP BY r.id, r.change_event_id")).all()
        by_id = {e.id: e for e in changes}
        for req_id, change_id, n in ready:
            event = by_id.get(change_id) or session.get(ChangeEvent, change_id)
            tasks.append(_entry(event, "release", n, review_id=req_id))
    order = {"decide": 0, "release": 1, "fix_blocking": 2, "rework_rejected": 3, "prepare_drafts": 4, "run_impact": 5}
    tasks.sort(key=lambda t: (order[t["kind"]], str(t["change_id"])))
    return {"role": role, "tasks": tasks}
