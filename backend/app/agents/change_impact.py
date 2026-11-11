"""Agent 1: change impact. Deterministic SQL over element_source_link, no model calls.

A change event lists the objects that changed (product_field, rule_version, approved_text). A label is
affected when one of its elements, in an approved or released version, links to a changed object. A changed
approved_text also reaches the elements linked to translations that point at it through source_text_id.
Elements with no link are invisible here by design; that gap is measured, not hidden (docs/TESTING.md).
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field

import sqlalchemy as sa
from sqlalchemy.orm import Session

from app.db.models import ChangeEvent, ImpactItem
from app.services import audit

OBJECT_TYPES = ("product_field", "rule_version", "approved_text")
ACTIONS = {
    "product_field": "Update the label from the changed product data and re-run the compliance check",
    "rule_version": "Re-check the label against the new rule version",
    "approved_text": "Replace the text with the new approved wording and re-run the compliance check",
}

_BY_LINK = sa.text("""
SELECT l.id AS label_id, array_agg(DISTINCT e.element_key ORDER BY e.element_key) AS elements,
       array_agg(DISTINCT s.id::text) AS links
FROM element_source_link s
JOIN label_element e ON e.id = s.label_element_id
JOIN label_version v ON v.id = e.label_version_id AND v.state IN ('approved', 'released')
JOIN label l         ON l.id = v.label_id
WHERE {condition}
GROUP BY l.id
""")

_CONDITIONS = {
    "product_field": "s.product_field_id = ANY(:ids)",
    "rule_version": "s.rule_version_id = ANY(:ids)",
    "approved_text": "s.approved_text_id = ANY(:ids)",
}
# When the source wording itself changed, translations made from it are stale too.
_WITH_TRANSLATIONS = ("s.approved_text_id = ANY(:ids) OR s.approved_text_id IN "
                      "(SELECT t.id FROM approved_text t WHERE t.source_text_id = ANY(:ids))")
SOURCE_CHANGE_TYPES = ("approved_text_source_revised",)


@dataclass
class Impact:
    label_id: uuid.UUID
    object_types: set[str] = field(default_factory=set)
    elements: set[str] = field(default_factory=set)
    links: set[str] = field(default_factory=set)


def changed_ids(payload: dict) -> dict[str, list[uuid.UUID]]:
    out: dict[str, list[uuid.UUID]] = {t: [] for t in OBJECT_TYPES}
    for item in payload.get("changed", []):
        if item.get("object_type") in out:
            out[item["object_type"]].append(uuid.UUID(item["id"]))
    return out


def find_impacts(session: Session, payload: dict, event_type: str = "") -> dict[uuid.UUID, Impact]:
    impacts: dict[uuid.UUID, Impact] = {}
    for object_type, ids in changed_ids(payload).items():
        if not ids:
            continue
        condition = _CONDITIONS[object_type]
        if object_type == "approved_text" and event_type in SOURCE_CHANGE_TYPES:
            condition = _WITH_TRANSLATIONS
        stmt = sa.text(_BY_LINK.text.format(condition=condition)).bindparams(
            sa.bindparam("ids", value=ids, type_=sa.ARRAY(sa.Uuid)))
        for row in session.execute(stmt):
            imp = impacts.setdefault(row.label_id, Impact(row.label_id))
            imp.object_types.add(object_type)
            imp.elements.update(row.elements)
            imp.links.update(row.links)
    return impacts


def run(session: Session, change_event_id: uuid.UUID, actor_id: uuid.UUID | None = None) -> list[ImpactItem]:
    """Compute and store the impact list for one change event. Commits nothing; the caller owns the transaction."""
    event = session.get(ChangeEvent, change_event_id)
    if event is None:
        raise LookupError(f"change_event {change_event_id} not found")
    items = []
    for label_id, imp in sorted(find_impacts(session, event.payload, event.type).items(), key=lambda kv: str(kv[0])):
        kinds = sorted(imp.object_types)
        items.append(ImpactItem(
            change_event_id=event.id, label_id=label_id, origin="deterministic",
            required_action=ACTIONS[kinds[0]],
            reason=(f"{len(imp.elements)} element(s) link to changed {', '.join(kinds)}: "
                    f"{', '.join(sorted(imp.elements))}"),
            path=[{"link_id": link} for link in sorted(imp.links)],
        ))
    session.add_all(items)
    event.status = "analyzed"
    audit.append(
        session, actor_type="agent" if actor_id is None else "user", actor_id=actor_id,
        action="impact.computed", object_type="change_event", object_id=event.id,
        after={"labels": len(items), "source_type": event.type},
    )
    session.flush()
    return items
