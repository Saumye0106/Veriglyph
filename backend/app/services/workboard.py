"""Read models for the change screen: how far each impacted label has got, and the label field."""
from __future__ import annotations

import uuid
from typing import Any

import sqlalchemy as sa
from sqlalchemy.orm import Session

from app.rules.catalog import BLOCKING_SEVERITIES

STAGES = ("not_drafted", "drafted", "blocking", "in_review", "approved", "released", "rejected")

# One row per impacted label with the latest version that answers this change (if any) and its latest check.
_BASE = """
WITH imp AS (
  SELECT i.id AS impact_id, i.label_id, i.required_action, i.reason, i.origin, i.accepted
    FROM impact_item i WHERE i.change_event_id = :change AND i.accepted IS NOT FALSE
), lv AS (
  SELECT DISTINCT ON (v.label_id) v.id, v.label_id, v.version_no, v.state
    FROM label_version v JOIN imp ON imp.label_id = v.label_id
   WHERE v.content ->> 'created_for_change' = :change_text
   ORDER BY v.label_id, v.version_no DESC
), run AS (
  SELECT DISTINCT ON (r.label_version_id) r.id, r.label_version_id
    FROM check_run r JOIN lv ON lv.id = r.label_version_id WHERE r.status = 'completed'
   ORDER BY r.label_version_id, r.started_at DESC, r.id DESC
), fcount AS (
  SELECT run.label_version_id, count(f.id) AS findings,
         count(f.id) FILTER (WHERE f.status = 'open' AND f.severity IN :blocking) AS blocking
    FROM run LEFT JOIN finding f ON f.check_run_id = run.id GROUP BY run.label_version_id
), board AS (
  SELECT imp.*, l.market_code, l.language_code, l.packaging_level,
         lv.id AS version_id, lv.version_no, lv.state, fc.findings, fc.blocking,
         CASE WHEN lv.id IS NULL THEN 'not_drafted'
              WHEN lv.state = 'draft' AND COALESCE(fc.blocking, 0) > 0 THEN 'blocking'
              WHEN lv.state = 'draft' THEN 'drafted'
              ELSE lv.state END AS stage
    FROM imp JOIN label l ON l.id = imp.label_id
    LEFT JOIN lv ON lv.label_id = imp.label_id
    LEFT JOIN fcount fc ON fc.label_version_id = lv.id
)
"""


def _q(sql: str) -> sa.TextClause:
    return sa.text(sql).bindparams(sa.bindparam("blocking", expanding=True))


def _params(change_id: uuid.UUID) -> dict[str, Any]:
    return {"change": change_id, "change_text": str(change_id), "blocking": tuple(BLOCKING_SEVERITIES)}


def progress(session: Session, change_id: uuid.UUID) -> dict[str, int]:
    rows = session.execute(_q(_BASE + "SELECT stage, count(*) AS n, sum(CASE WHEN findings IS NOT NULL THEN 1 "
                                   "ELSE 0 END) AS checked FROM board GROUP BY stage"), _params(change_id)).all()
    by = {r.stage: r.n for r in rows}
    drafted_stages = ("drafted", "blocking", "in_review", "approved", "released", "rejected")
    return {
        "impacted": sum(by.values()),
        "drafted": sum(by.get(s, 0) for s in drafted_stages),
        "checked": sum(r.checked for r in rows if r.stage in drafted_stages),
        "blocking": by.get("blocking", 0),
        "in_review": by.get("in_review", 0),
        "approved": by.get("approved", 0),
        "released": by.get("released", 0),
        "rejected": by.get("rejected", 0),
    }


def page(session: Session, change_id: uuid.UUID, limit: int, cursor: uuid.UUID | None, market: str | None,
         language: str | None, stage: str | None) -> tuple[int, list[dict[str, Any]], uuid.UUID | None]:
    where, params = ["1=1"], _params(change_id)
    for column, value, key in (("market_code", market, "market"), ("language_code", language, "language"),
                               ("stage", stage, "stage")):
        if value:
            where.append(f"{column} = :{key}")
            params[key] = value
    filtered = " AND ".join(where)
    total = session.execute(_q(_BASE + f"SELECT count(*) FROM board WHERE {filtered}"), params).scalar() or 0
    if cursor:
        params["cursor"] = cursor
        filtered += " AND impact_id > :cursor"
    params["lim"] = limit + 1
    rows = session.execute(_q(_BASE + f"SELECT * FROM board WHERE {filtered} ORDER BY impact_id LIMIT :lim"),
                           params).mappings().all()
    more = len(rows) > limit
    rows = rows[:limit]
    items = [{
        "id": r["impact_id"], "label_id": r["label_id"], "required_action": r["required_action"],
        "reason": r["reason"], "origin": r["origin"], "accepted": r["accepted"],
        "market": r["market_code"], "language": r["language_code"], "packaging_level": r["packaging_level"],
        "stage": r["stage"],
        "work": None if r["version_id"] is None else {
            "version_id": r["version_id"], "version_no": r["version_no"], "state": r["state"],
            "findings": r["findings"], "blocking": r["blocking"]},
    } for r in rows]
    return total, items, (rows[-1]["impact_id"] if more else None)


def impacted_label_ids(session: Session, change_id: uuid.UUID) -> list[uuid.UUID]:
    return list(session.scalars(sa.text(
        "SELECT label_id FROM impact_item WHERE change_event_id = :c AND accepted IS NOT FALSE ORDER BY label_id"),
        {"c": change_id}))


def label_field(session: Session) -> dict[str, Any]:
    """Every label as parallel arrays (compact for ~13k rows). Index i of each array describes one label."""
    rows = session.execute(sa.text(
        "SELECT id, market_code, language_code, packaging_level FROM label "
        "ORDER BY market_code, language_code, packaging_level, id")).all()
    markets = sorted({r.market_code for r in rows})
    languages = sorted({r.language_code for r in rows})
    levels = sorted({r.packaging_level for r in rows})
    m, lang, p = ({v: i for i, v in enumerate(vals)} for vals in (markets, languages, levels))
    return {"markets": markets, "languages": languages, "packaging_levels": levels,
            "ids": [str(r.id) for r in rows], "market": [m[r.market_code] for r in rows],
            "language": [lang[r.language_code] for r in rows], "packaging": [p[r.packaging_level] for r in rows]}
