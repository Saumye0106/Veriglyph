from __future__ import annotations

import uuid
from typing import Any

import sqlalchemy as sa
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import Principal, get_session, require_roles, require_signature
from app.api.schemas import DecisionIn, DecisionOut, ReplaceIn, ReviewBrief, ReviewIn, ReviewItemRow, ReviewOut
from app.core.errors import NotFound
from app.db.models import Label, LabelVersion, ReleasePackage, ReviewItem, ReviewRequest
from app.services import review

router = APIRouter(prefix="/reviews", tags=["reviews"])
OPEN = ("admin", "regulatory", "labeling_engineer")
DECIDE = ("regulatory", "qa_reviewer")
READ = ("admin", "regulatory", "labeling_engineer", "qa_reviewer", "auditor")


@router.post("", response_model=ReviewOut, status_code=201)
def open_review(body: ReviewIn, principal: Principal = Depends(require_roles(*OPEN)),
                session: Session = Depends(get_session)) -> ReviewOut:
    req = review.open_review(session, body.change_event_id, body.label_version_ids, principal.user.id)
    return _summary(session, req, 100, None)


@router.get("", response_model=list[ReviewBrief])
def list_reviews(change_event_id: uuid.UUID, _: Principal = Depends(require_roles(*READ)),
                 session: Session = Depends(get_session)) -> list[ReviewBrief]:
    """Review requests opened for one change, newest first."""
    rows = session.scalars(sa.select(ReviewRequest).where(ReviewRequest.change_event_id == change_event_id)
                           .order_by(ReviewRequest.opened_at.desc()))
    return [ReviewBrief(id=r.id, change_event_id=r.change_event_id, status=r.status,
                        counts=_counts(session, r.id), release_id=_release_id(session, r.id)) for r in rows]


@router.get("/{request_id}", response_model=ReviewOut)
def get_review(request_id: uuid.UUID, limit: int = Query(100, ge=1, le=500), cursor: uuid.UUID | None = None,
               _: Principal = Depends(require_roles(*READ)), session: Session = Depends(get_session)) -> ReviewOut:
    req = session.get(ReviewRequest, request_id)
    if req is None:
        raise NotFound("review request not found")
    return _summary(session, req, limit, cursor)


@router.get("/{request_id}/items/{item_id}")
def get_item(request_id: uuid.UUID, item_id: uuid.UUID, _: Principal = Depends(require_roles(*READ)),
             session: Session = Depends(get_session)) -> dict[str, Any]:
    """The reviewer's page: what changed, why this label is affected, the check result and any decision."""
    return review.item_detail(session, request_id, item_id)


@router.post("/{request_id}/items", response_model=ReviewItemRow, status_code=201)
def replace_item(request_id: uuid.UUID, body: ReplaceIn, principal: Principal = Depends(require_roles(*OPEN)),
                 session: Session = Depends(get_session)) -> ReviewItemRow:
    item = review.replace_item(session, request_id, body.label_version_id, principal.user.id)
    return ReviewItemRow(id=item.id, status=item.status, label_version_id=item.label_version_id)


@router.post("/{request_id}/items/{item_id}/decision", response_model=DecisionOut, status_code=201)
def decide(request_id: uuid.UUID, item_id: uuid.UUID, body: DecisionIn,
           _: Principal = Depends(require_roles(*DECIDE)), principal: Principal = Depends(require_signature),
           session: Session = Depends(get_session)) -> DecisionOut:
    """Needs a recent password re-entry (POST /auth/reauth) in the token."""
    d = review.decide(session, request_id, item_id, principal.user, principal.claims.reauth_at, body.outcome,
                      body.comment, body.signature_meaning)
    return DecisionOut(id=d.id, outcome=d.outcome, review_item_id=d.review_item_id,
                       request_status=session.get(ReviewRequest, request_id).status)


def _counts(session: Session, request_id: uuid.UUID) -> dict[str, int]:
    return dict(session.execute(sa.select(ReviewItem.status, sa.func.count()).where(
        ReviewItem.review_request_id == request_id).group_by(ReviewItem.status)).all())


def _release_id(session: Session, request_id: uuid.UUID) -> uuid.UUID | None:
    return session.scalar(sa.select(ReleasePackage.id).where(ReleasePackage.review_request_id == request_id))


def _summary(session: Session, req: ReviewRequest, limit: int, cursor: uuid.UUID | None) -> ReviewOut:
    counts = _counts(session, req.id)
    stmt = (sa.select(ReviewItem, Label, LabelVersion)
            .join(LabelVersion, LabelVersion.id == ReviewItem.label_version_id)
            .join(Label, Label.id == LabelVersion.label_id)
            .where(ReviewItem.review_request_id == req.id).order_by(ReviewItem.id).limit(limit + 1))
    if cursor:
        stmt = stmt.where(ReviewItem.id > cursor)
    rows = list(session.execute(stmt).all())
    more = len(rows) > limit
    rows = rows[:limit]
    return ReviewOut(id=req.id, change_event_id=req.change_event_id, opened_by=req.opened_by, status=req.status,
                     counts=counts, release_id=_release_id(session, req.id),
                     items=[ReviewItemRow(id=i.id, status=i.status, label_version_id=i.label_version_id,
                                          label_id=lab.id, market=lab.market_code, language=lab.language_code,
                                          packaging_level=lab.packaging_level, version_no=v.version_no)
                            for i, lab, v in rows],
                     next_cursor=str(rows[-1][0].id) if more else None)
