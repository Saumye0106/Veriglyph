from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import DB, READ, Principal, require_roles
from app.api.schemas import LabelField, VersionIn, VersionOut
from app.db.models import LabelVersion
from app.services import versions, workboard

router = APIRouter(prefix="/labels", tags=["labels"])


@router.post("/{label_id}/versions", response_model=VersionOut, status_code=201)
def create_version(label_id: uuid.UUID, body: VersionIn,
                   principal: Principal = Depends(require_roles("labeling_engineer")),
                   session: Session = DB) -> LabelVersion:
    """New draft copied from an earlier version (default: the latest) with the given element edits.

    Pass change_event_id when the draft answers a change, so the work board counts it for that change.
    """
    edits = [versions.Edit(e.element_key, e.value, e.element_type) for e in body.edits]
    return versions.create_version(session, label_id, principal.user.id, edits, body.from_version_id,
                                   change_event_id=body.change_event_id)


@router.get("/field", response_model=LabelField)
def label_field(_: Principal = Depends(require_roles(*READ)),
                session: Session = DB) -> dict:
    """Every label as compact parallel arrays (market, language, packaging level), for the label field view."""
    return workboard.label_field(session)
