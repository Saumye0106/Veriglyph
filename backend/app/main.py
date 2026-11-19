"""FastAPI application factory."""
from __future__ import annotations

from fastapi import APIRouter, FastAPI
from sqlalchemy.orm import Session, sessionmaker

from app.api import errors
from app.api.routers import audit, auth, changes, health, label_versions, labels, releases, reviews, rules, work
from app.core.config import Settings
from app.db.session import make_engine, make_session_factory


def create_app(settings: Settings | None = None, session_factory: sessionmaker[Session] | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    app = FastAPI(title="Veriglyph API", version="0.1.0")
    app.state.settings = settings
    app.state.session_factory = session_factory or make_session_factory(make_engine(settings.database_url))
    errors.install(app)
    api = APIRouter(prefix="/api/v1")
    for module in (health, auth, changes, label_versions, labels, releases, reviews, audit, work, rules):
        api.include_router(module.router)
    app.include_router(api)
    return app


def app_from_env() -> FastAPI:
    """uvicorn app.main:app_from_env --factory"""
    return create_app()
