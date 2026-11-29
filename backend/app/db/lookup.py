"""Typed lookups. Session.get returns None for a missing row; where the row must exist (a foreign key points at it),
this raises instead of letting a None travel on, and gives the type checker a real object."""
from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.core.errors import NotFound


def get_required[T](session: Session, model: type[T], pk: Any, **kwargs: Any) -> T:
    row = session.get(model, pk, **kwargs)
    if row is None:
        raise NotFound(f"{model.__name__} {pk} not found")
    return row
