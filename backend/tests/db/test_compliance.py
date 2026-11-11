import pytest
import sqlalchemy as sa

from app.agents import compliance
from app.core.errors import Conflict, NotFound
from app.db.models import CheckRun, Finding
from app.services import audit, rulebase
from tests.db.builders import build_clean_label, u


@pytest.fixture()
def clean(session):
    author = u()
    session.execute(sa.text("insert into app_user(id,email,display_name,password_hash,role) "
                            "values (:i,'a@example.invalid','a','!','labeling_engineer')"), {"i": author})
    ids = build_clean_label(session, author)
    session.commit()
    return ids


def findings(session, run):
    rows = session.execute(sa.text(
        "select r.code, f.severity, f.kind, f.label_element_id is not null, f.suggested_fix, rv.citation_clause "
        "from finding f join rule_version rv on rv.id=f.rule_version_id join rule r on r.id=rv.rule_id "
        "where f.check_run_id=:i order by r.code"), {"i": run.id}).all()
    return rows


def test_clean_label_has_no_findings_and_the_run_is_stamped(session, clean):
    run = compliance.run(session, clean["lv"])
    session.commit()
    assert run.status == "completed" and run.finished_at and len(run.rule_base_hash) == 64
    assert findings(session, run) == []
    assert audit.verify(session) == 11
    actions = [a for (a,) in session.execute(sa.text("select action from audit_event order by id"))]
    assert actions[-1] == "check.completed" and actions.count("rule.created") == 10


def test_a_wrong_storage_range_gives_one_cited_finding_with_a_fix(session, clean):
    session.execute(sa.text("update label_element set value='15-30 C' where label_version_id=:v and element_key='storage_c'"),
                    {"v": clean["lv"]})
    run = compliance.run(session, clean["lv"])
    (code, severity, kind, linked, fix, clause), = findings(session, run)
    assert (code, severity, kind, linked) == ("HARD.storage_range_mismatch", "major", "hard", True)
    assert "5, 40" in fix and clause == "TODO(verify)"       # the open citation is visible, not hidden
    assert audit.verify(session) > 0


def test_missing_symbol_points_at_the_market_rule_version(session, clean):
    session.execute(sa.text("delete from label_element where label_version_id=:v and element_key='symbol:use_by_date'"),
                    {"v": clean["lv"]})
    run = compliance.run(session, clean["lv"])
    (code, *_), = findings(session, run)
    assert code == "SYM.US"


def test_no_symbol_rule_for_the_market_is_reported_not_ignored(session):
    author = u()
    session.execute(sa.text("insert into app_user(id,email,display_name,password_hash,role) "
                            "values (:i,'b@example.invalid','b','!','labeling_engineer')"), {"i": author})
    ids = build_clean_label(session, author, market="JP", with_symbol_rule=False)
    run = compliance.run(session, ids["lv"])
    (code, *_), = findings(session, run)
    assert code == "HARD.check_not_run"


def test_a_closed_rule_version_is_not_used_and_the_hash_changes_with_the_rule_base(session, clean):
    before = compliance.run(session, clean["lv"]).rule_base_hash
    session.execute(sa.text("update rule_version set effective_to=now() - interval '1 hour' where id=:i"),
                    {"i": clean["rv"]})
    after = compliance.run(session, clean["lv"])
    assert after.rule_base_hash != before
    assert [c for c, *_ in findings(session, after)] == ["HARD.check_not_run"]


def test_two_symbol_rules_in_force_is_an_error_in_the_rule_base(session, clean):
    other = u()
    session.execute(sa.text("insert into rule(id,code,title,kind,check_type) values (:i,'SYM.US.B','x','hard','symbol_presence')"),
                    {"i": other})
    session.execute(sa.text("insert into rule_version(rule_id,version_no,params,applies_to,severity,effective_from) "
                            "values (:i,1,'{}',cast('{\"markets\": [\"US\"]}' as jsonb),'major',now() - interval '1 day')"),
                    {"i": other})
    with pytest.raises(Conflict):
        compliance.run(session, clean["lv"])


def test_missing_hard_rules_stop_the_run_with_a_clear_message(session, clean):
    session.execute(sa.text("update rule_version set effective_to=now() - interval '1 hour' "
                            "where rule_id in (select id from rule where code='HARD.gtin_check_digit')"))
    with pytest.raises(Conflict, match="gtin_check_digit"):
        compliance.run(session, clean["lv"])


def test_unknown_label_version(session, clean):
    with pytest.raises(NotFound):
        compliance.run(session, u())


def test_sync_hard_rules_is_idempotent(session, clean):
    assert rulebase.sync_hard_rules(session) == 0


def test_each_run_is_kept_and_a_second_run_does_not_touch_the_first(session, clean):
    first = compliance.run(session, clean["lv"])
    session.execute(sa.text("update label_element set value='15-30 C' where label_version_id=:v and element_key='storage_c'"),
                    {"v": clean["lv"]})
    second = compliance.run(session, clean["lv"])
    session.commit()
    assert first.id != second.id
    assert session.scalar(sa.select(sa.func.count()).select_from(Finding).where(Finding.check_run_id == first.id)) == 0
    assert session.scalar(sa.select(sa.func.count()).select_from(CheckRun)) == 2
