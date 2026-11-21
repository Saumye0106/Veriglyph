from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.api.deps import DB, Principal, current_principal, get_settings, require_roles
from app.api.schemas import LoginIn, MeOut, ReauthIn, TokenOut
from app.core.config import Settings
from app.services import auth

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=TokenOut)
def login(body: LoginIn, request: Request, session: Session = DB,
          settings: Settings = Depends(get_settings)) -> TokenOut:
    return TokenOut(access_token=auth.login(session, settings, body.email, body.password,
                                                    request.client.host if request.client else "unknown"))


@router.post("/reauth", response_model=TokenOut)
def reauth(body: ReauthIn, principal: Principal = Depends(current_principal),
           session: Session = DB, settings: Settings = Depends(get_settings)) -> TokenOut:
    """Password re-entry before a signature. The returned token is accepted for signing for a few minutes."""
    return TokenOut(access_token=auth.reauthenticate(session, settings, principal.user.id, body.password))


@router.post("/users/{user_id}/unlock")
def unlock(user_id: uuid.UUID, principal: Principal = Depends(require_roles("admin")), session: Session = DB) -> dict:
    auth.unlock(session, principal.user.id, user_id)
    return {"unlocked": str(user_id)}


@router.get("/me", response_model=MeOut)
def me(principal: Principal = Depends(current_principal)) -> MeOut:
    u = principal.user
    return MeOut(id=u.id, email=u.email, display_name=u.display_name, role=u.role)
