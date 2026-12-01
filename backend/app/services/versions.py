"""Creating a new draft label version from an earlier one, with edits."""
from __future__ import annotations

import hashlib
import json
import uuid
from dataclasses import dataclass

import sqlalchemy as sa
from sqlalchemy.orm import Session

from app.core.errors import NotFound, ValidationFailed
from app.db.models import ELEMENT_TYPES, ElementSourceLink, ImpactItem, Label, LabelElement, LabelVersion
from app.services import audit


@dataclass
class Edit:
    element_key: str
    value: str
    element_type: str | None = None   # only for a new element
    remove: bool = False              # drop the element from the new version


def content_hash(elements: list[dict]) -> str:
    rows = sorted(({"key": e["element_key"], "type": e["element_type"], "value": e["value"], "locale": e["locale"],
                    "position": e["position"]} for e in elements), key=lambda r: (r["position"], r["key"]))
    text = json.dumps(rows, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(text.encode()).hexdigest()


def create_version(session: Session, label_id: uuid.UUID, author_id: uuid.UUID, edits: list[Edit],
                   from_version_id: uuid.UUID | None = None,
                   change_event_id: uuid.UUID | None = None) -> LabelVersion:
    label = session.get(Label, label_id)
    if label is None:
        raise NotFound("label not found")
    if change_event_id is not None and not session.scalar(sa.select(ImpactItem.id).where(
            ImpactItem.change_event_id == change_event_id, ImpactItem.label_id == label_id,
            ImpactItem.accepted.is_not(False))):
        raise ValidationFailed("this change does not affect this label")
    if from_version_id is None:
        base = session.scalars(sa.select(LabelVersion).where(LabelVersion.label_id == label_id)
                               .order_by(LabelVersion.version_no.desc())).first()
    else:
        base = session.get(LabelVersion, from_version_id)
        if base is not None and base.label_id != label_id:
            raise ValidationFailed("from_version_id belongs to a different label")
    if base is None:
        raise NotFound("label has no version to start from")
    top = session.scalar(sa.select(sa.func.max(LabelVersion.version_no)).where(LabelVersion.label_id == label_id)) or 0

    source = list(session.scalars(sa.select(LabelElement).where(LabelElement.label_version_id == base.id)
                                  .order_by(LabelElement.position)))
    by_key: dict[str, list[LabelElement]] = {}
    for el in source:
        by_key.setdefault(el.element_key, []).append(el)
    new_values = {el.id: el.value for el in source}
    additions: list[Edit] = []
    removed: set[uuid.UUID] = set()
    for edit in edits:
        matches = by_key.get(edit.element_key, [])
        if edit.remove:
            if len(matches) != 1:
                raise ValidationFailed(f"element {edit.element_key} appears {len(matches)} times; cannot remove by key")
            removed.add(matches[0].id)
        elif len(matches) == 1:
            new_values[matches[0].id] = edit.value
        elif len(matches) > 1:
            raise ValidationFailed(f"element {edit.element_key} appears {len(matches)} times; cannot edit by key")
        elif edit.element_type in ELEMENT_TYPES:
            additions.append(edit)
        else:
            raise ValidationFailed(f"element {edit.element_key} does not exist; give element_type to add it")

    content = dict(base.content or {})
    if change_event_id is not None:      # lets the work board tell which versions answer which change
        content["created_for_change"] = str(change_event_id)
    else:
        content.pop("created_for_change", None)
    version = LabelVersion(label_id=label_id, version_no=top + 1, content=content, created_by=author_id,
                           state="draft")
    session.add(version)
    session.flush()
    copied: list[dict] = []
    for el in source:
        if el.id in removed:
            continue
        clone = LabelElement(label_version_id=version.id, element_key=el.element_key, element_type=el.element_type,
                             value=new_values[el.id], locale=el.locale, bbox=el.bbox,
                             ocr_confidence=el.ocr_confidence, position=el.position)
        session.add(clone)
        session.flush()
        for link in session.scalars(sa.select(ElementSourceLink).where(ElementSourceLink.label_element_id == el.id)):
            session.add(ElementSourceLink(
                label_element_id=clone.id, link_type=link.link_type, product_field_id=link.product_field_id,
                rule_version_id=link.rule_version_id, approved_text_id=link.approved_text_id, note=link.note))
        copied.append({"element_key": clone.element_key, "element_type": clone.element_type, "value": clone.value,
                       "locale": clone.locale, "position": clone.position})
    next_position = max((el.position for el in source), default=0)
    for add in additions:
        next_position += 1
        session.add(LabelElement(label_version_id=version.id, element_key=add.element_key,
                                 element_type=add.element_type, value=add.value, position=next_position))
        copied.append({"element_key": add.element_key, "element_type": add.element_type, "value": add.value,
                       "locale": None, "position": next_position})
    version.file_hash = content_hash(copied)
    audit.append(session, actor_type="user", actor_id=author_id, action="label_version.created",
                 object_type="label_version", object_id=version.id,
                 after={"label_id": str(label_id), "version_no": version.version_no, "from_version": str(base.id),
                        "edited_elements": sorted({e.element_key for e in edits}), "content_hash": version.file_hash,
                        "change_event_id": str(change_event_id) if change_event_id else None})
    session.flush()
    return version
