from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import DB, READ, Principal, require_roles
from app.services import agentwork

router = APIRouter(prefix="/work", tags=["work"])


@router.get("")
def my_work(principal: Principal = Depends(require_roles(*READ)), session: Session = DB) -> dict:
    """What the signed-in person can act on now, by role."""
    return agentwork.queue(session, principal.user)
