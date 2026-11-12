from __future__ import annotations

import sqlalchemy as sa
from fastapi import APIRouter
from sqlalchemy.orm import Session

from app.api.deps import DB

router = APIRouter(tags=["health"])


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/ready")
def ready(session: Session = DB) -> dict[str, str]:
    session.execute(sa.text("select 1"))
    return {"status": "ready"}
