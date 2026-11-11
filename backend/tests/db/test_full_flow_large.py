"""One change travels the whole chain on the large dataset: impact, versions, checks, review, release, verify.

Runs on the services directly and rolls back, so the shared database stays untouched.
"""
from datetime import UTC, datetime

import sqlalchemy as sa

from app.agents import change_impact, compliance
from app.core.config import Settings
from app.db.models import ChangeEvent
from app.services import audit, release, review, versions

SETTINGS = Settings(database_url="", jwt_key="k" * 40, signing_key="s" * 40)


def user(session, role):
    return session.execute(sa.text("select id from app_user where role=:r order by id limit 1"), {"r": role}).one()[0]


def test_a_change_goes_from_impact_to_a_verified_release(loaded):
    engineer, reviewer, releaser = (user(loaded, r) for r in ("labeling_engineer", "qa_reviewer", "regulatory"))
    done = None
    events = list(loaded.scalars(sa.select(ChangeEvent).where(ChangeEvent.type == "nrl_flag_changed").limit(60)))
    for ev in events:
        attempt = loaded.begin_nested()
        items = change_impact.run(loaded, ev.id)
        if not 1 <= len(items) <= 6:
            attempt.rollback()
            continue
        fresh = [versions.create_version(loaded, i.label_id, engineer, []) for i in items]
        runs = [compliance.run(loaded, v.id) for v in fresh]
        if any(review.blocking_findings(loaded, r) for r in runs):
            attempt.rollback()          # this event has labels with seeded defects; try another
            continue
        done = (ev, items, fresh)
        break
    assert done, "no small, clean change event found in the first 60"
    ev, items, fresh = done

    req = review.open_review(loaded, ev.id, [v.id for v in fresh], engineer)
    assert {v.state for v in fresh} == {"in_review"}
    for item in loaded.scalars(sa.select(review.ReviewItem).where(review.ReviewItem.review_request_id == req.id)):
        review.decide(loaded, req.id, item.id, loaded.get(review.AppUser, reviewer), audit_now(), "approved", None,
                      "reviewed and approved")
    assert req.status == "approved"

    pkg, created = release.release(loaded, SETTINGS, req.id, loaded.get(review.AppUser, releaser), audit_now())
    assert created and len(pkg.manifest["items"]) == len(items)
    assert {v.state for v in fresh} == {"released"}
    assert release.verify(loaded, SETTINGS, pkg.id)["valid"] is True
    assert audit.verify(loaded) > 0


def audit_now():
    return datetime.now(UTC)
