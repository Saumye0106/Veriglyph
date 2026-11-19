"""Rule passages for soft checks: store them with an embedding, find the closest ones to a piece of label text.

Soft findings must cite a passage (PRD FR-12). `supported` is the gate: a candidate finding without a passage close
enough to the text is dropped rather than shown.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass

import sqlalchemy as sa
from sqlalchemy.orm import Session

from app.core.errors import NotFound
from app.db.models import Rule, RulePassage, RuleVersion
from app.retrieval.embed import embed

MIN_SIMILARITY = 0.15     # cosine; below this a passage does not support a finding


@dataclass(frozen=True)
class Hit:
    passage_id: uuid.UUID
    rule_version_id: uuid.UUID
    rule_code: str
    text: str
    similarity: float


def add_passage(session: Session, rule_version_id: uuid.UUID, text: str) -> RulePassage:
    if session.get(RuleVersion, rule_version_id) is None:
        raise NotFound("rule version not found")
    p = RulePassage(rule_version_id=rule_version_id, text=text, embedding=embed(text))
    session.add(p)
    session.flush()
    return p


def search(session: Session, query: str, k: int = 3) -> list[Hit]:
    """The k passages closest to `query`, best first, with cosine similarity."""
    vec = embed(query)
    dist = RulePassage.embedding.cosine_distance(vec)
    rows = session.execute(
        sa.select(RulePassage, Rule.code, (1 - dist).label("sim"))
        .join(RuleVersion, RuleVersion.id == RulePassage.rule_version_id)
        .join(Rule, Rule.id == RuleVersion.rule_id).order_by(dist, RulePassage.id).limit(k)).all()
    return [Hit(p.id, p.rule_version_id, code, p.text, float(sim)) for p, code, sim in rows]


def supported(hits: list[Hit]) -> Hit | None:
    """The passage that supports a finding, or None. No passage close enough means the finding is dropped."""
    return hits[0] if hits and hits[0].similarity >= MIN_SIMILARITY else None
