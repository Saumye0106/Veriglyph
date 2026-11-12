from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import Principal, get_session, require_roles
from app.api.schemas import LabelField, VersionIn, VersionOut
from app.db.models import LabelVersion
from app.services import versions, workboard

router = APIRouter(prefix="/labels", tags=["labels"])


@router.post("/{label_id}/versions", response_model=VersionOut, status_code=201)
def create_version(label_id: uuid.UUID, body: VersionIn,
                   principal: Principal = Depends(require_roles("labeling_engineer")),
                   session: Session = Depends(get_session)) -> LabelVersion:
    """New draft copied from an earlier version (default: the latest) with the given element edits."""
    edits = [versions.Edit(e.element_key, e.value, e.element_type) for e in body.edits]
    return versions.create_version(session, label_id, principal.user.id, edits, body.from_version_id)


@router.get("/field", response_model=LabelField)
def label_field(_: Principal = Depends(require_roles("admin", "regulatory", "labeling_engineer", "qa_reviewer",
                                                     "auditor")),
                session: Session = Depends(get_session)) -> dict:
    """Every label as compact parallel arrays (market, language, packaging level), for the label field view."""
    return workboard.label_field(session)
