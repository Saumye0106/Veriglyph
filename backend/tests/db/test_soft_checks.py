"""Soft checks with a stand-in judge: cited, advisory, only when a judge is given."""
from datetime import UTC, datetime, timedelta

import sqlalchemy as sa
from sqlalchemy.orm import Session

from app.agents import compliance
from app.services import passages, review, rules_admin
from app.services.soft_checks import Verdict
from tests.db.builders import build_clean_label

PASSAGE = "A label must not claim the device is made without natural rubber latex unless the master says so"


def setup_soft_rule(s, user, severity="critical"):
    rules_admin.add_rule(s, user, code="EU.nrl_wording", title="Latex wording", check_type="text_semantic",
                         severity=severity, effective_from=datetime.now(UTC) - timedelta(days=1), params={},
                         applies_to={}, citation_doc="Test doc", citation_clause="1", citation_version="1",
                         source_url=None, reason="test rule")
    rv = s.scalar(sa.text("select rv.id from rule_version rv join rule r on r.id=rv.rule_id where r.code='EU.nrl_wording'"))
    return rv, passages.add_passage(s, rv, PASSAGE)


def judge_says_yes(text, passage):
    return Verdict(True, found=text, explanation="latex claim needs support", suggested_fix=None)


def author_id(s):
    s.execute(sa.text("insert into app_user(id,email,display_name,password_hash,role) "
                      "values (gen_random_uuid(),'e@x.invalid','e','h','labeling_engineer')"))
    return s.scalar(sa.text("select id from app_user limit 1"))


def test_soft_findings_cite_a_passage_and_never_block(engine):
    with Session(engine) as s:
        author = author_id(s)
        ids = build_clean_label(s, str(author))
        rv, passage = setup_soft_rule(s, author)
        run = compliance.run(s, ids["lv"], judge=judge_says_yes)
        soft = list(s.execute(sa.text("select kind, severity, passage_id, message from finding where check_run_id=:r "
                                      "and kind='soft'"), {"r": run.id}))
        assert soft, "the judge flagged the latex claim, so a soft finding is expected"
        assert all(f.passage_id == passage.id and f.severity == "minor" for f in soft)     # cited, capped
        assert review.blocking_findings(s, run) == 0       # the rule says critical; the finding is only advisory


def test_no_judge_means_no_soft_findings_and_the_hash_still_covers_the_soft_rule(engine):
    with Session(engine) as s:
        author = author_id(s)
        ids = build_clean_label(s, str(author))
        setup_soft_rule(s, author)
        run = compliance.run(s, ids["lv"])
        assert s.scalar(sa.text("select count(*) from finding where check_run_id=:r and kind='soft'"),
                        {"r": run.id}) == 0
        label = s.execute(sa.text("select market_code from label where id=(select label_id from label_version where id=:v)"),
                          {"v": ids["lv"]}).scalar()
        assert review.check_is_current(s, run, label)       # a check made with the soft rule in force is current


def test_a_verdict_that_finds_no_violation_makes_no_finding(engine):
    with Session(engine) as s:
        author = author_id(s)
        ids = build_clean_label(s, str(author))
        setup_soft_rule(s, author)
        run = compliance.run(s, ids["lv"], judge=lambda t, p: Verdict(False))
        assert s.scalar(sa.text("select count(*) from finding where check_run_id=:r and kind='soft'"),
                        {"r": run.id}) == 0
