from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import DB, READ, Principal, require_roles
from app.services import rules_admin

router = APIRouter(prefix="/rules", tags=["rules"])
EDIT = ("admin", "regulatory")


class VersionIn(BaseModel):
    severity: str
    effective_from: datetime
    params: dict | None = None        # left out on a new version: carried over from the version it replaces
    applies_to: dict | None = None
    citation_doc: str | None = Field(None, max_length=300)
    citation_clause: str | None = Field(None, max_length=300)
    citation_version: str | None = Field(None, max_length=120)
    source_url: str | None = Field(None, max_length=500)
    reason: str = Field(min_length=3, max_length=1000)


class RuleIn(VersionIn):
    params: dict = Field(default_factory=dict)
    applies_to: dict = Field(default_factory=dict)
    code: str = Field(min_length=3, max_length=80, pattern=r"^[A-Za-z0-9_.-]+$")
    title: str = Field(min_length=3, max_length=200)
    check_type: str


@router.get("")
def list_rules(_: Principal = Depends(require_roles(*READ)), session: Session = DB) -> list[dict]:
    return rules_admin.list_rules(session)


@router.get("/{code}")
def get_rule(code: str, _: Principal = Depends(require_roles(*READ)), session: Session = DB) -> dict:
    """One rule with every version, newest first."""
    return rules_admin.history(session, code)


@router.post("", status_code=201)
def create_rule(body: RuleIn, principal: Principal = Depends(require_roles(*EDIT)), session: Session = DB) -> dict:
    return rules_admin.add_rule(session, principal.user.id, **body.model_dump())


@router.post("/{code}/versions", status_code=201)
def add_version(code: str, body: VersionIn,
                principal: Principal = Depends(require_roles(*EDIT)), session: Session = DB) -> dict:
    """A new version closes the one in force. Earlier check runs then show as out of date."""
    return rules_admin.add_version(session, code, principal.user.id, **body.model_dump())
