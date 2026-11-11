from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from app.api.deps import Principal, get_session, get_settings, require_roles, require_signature
from app.api.schemas import ReleaseOut, ReleaseVerifyOut
from app.core.config import Settings
from app.core.errors import NotFound
from app.db.models import ReleasePackage
from app.services import release

router = APIRouter(tags=["releases"])
RELEASE = ("admin", "regulatory")
READ = ("admin", "regulatory", "labeling_engineer", "qa_reviewer", "auditor")


def _out(pkg: ReleasePackage) -> ReleaseOut:
    return ReleaseOut(id=pkg.id, review_request_id=pkg.review_request_id, content_hash=pkg.content_hash,
                      released_at=pkg.released_at, items=len(pkg.manifest["items"]))


@router.post("/reviews/{request_id}/release", response_model=ReleaseOut, status_code=201)
def create_release(request_id: uuid.UUID, response: Response, _: Principal = Depends(require_roles(*RELEASE)),
                   principal: Principal = Depends(require_signature), session: Session = Depends(get_session),
                   settings: Settings = Depends(get_settings)) -> ReleaseOut:
    """Needs a recent password re-entry. Asking again returns the existing package with 200."""
    pkg, created = release.release(session, settings, request_id, principal.user, principal.claims.reauth_at)
    response.status_code = 201 if created else 200
    return _out(pkg)


@router.get("/releases/{release_id}")
def get_release(release_id: uuid.UUID, _: Principal = Depends(require_roles(*READ)),
                session: Session = Depends(get_session)) -> dict[str, Any]:
    """The release package: the signed manifest."""
    pkg = session.get(ReleasePackage, release_id)
    if pkg is None:
        raise NotFound("release not found")
    return {"id": str(pkg.id), "content_hash": pkg.content_hash, "manifest": pkg.manifest}


@router.get("/releases/{release_id}/verify", response_model=ReleaseVerifyOut)
def verify_release(release_id: uuid.UUID, _: Principal = Depends(require_roles(*READ)),
                   session: Session = Depends(get_session),
                   settings: Settings = Depends(get_settings)) -> dict[str, Any]:
    return release.verify(session, settings, release_id)
