from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import Principal, current_principal, get_session, get_settings
from app.api.schemas import LoginIn, MeOut, ReauthIn, TokenOut
from app.core.config import Settings
from app.services import auth

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=TokenOut)
def login(body: LoginIn, session: Session = Depends(get_session),
          settings: Settings = Depends(get_settings)) -> TokenOut:
    return TokenOut(access_token=auth.login(session, settings, body.email, body.password))


@router.post("/reauth", response_model=TokenOut)
def reauth(body: ReauthIn, principal: Principal = Depends(current_principal),
           session: Session = Depends(get_session), settings: Settings = Depends(get_settings)) -> TokenOut:
    """Password re-entry before a signature. The returned token is accepted for signing for a few minutes."""
    return TokenOut(access_token=auth.reauthenticate(session, settings, principal.user.id, body.password))


@router.get("/me", response_model=MeOut)
def me(principal: Principal = Depends(current_principal)) -> MeOut:
    u = principal.user
    return MeOut(id=u.id, email=u.email, display_name=u.display_name, role=u.role)
