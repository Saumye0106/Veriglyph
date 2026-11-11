"""Database guards from migration 0002: separation of duties, release gate, immutable rules and content."""
import uuid

import pytest
import sqlalchemy as sa
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session


def u() -> str:
    return str(uuid.uuid4())


@pytest.fixture()
def world(session: Session):
    """One label version written by `author`, a review request with one item, and a second user."""
    w = {k: u() for k in ("author", "reviewer", "product", "variant", "label", "lv", "event", "req", "item", "rule", "rv")}
    x = session.execute
    for key, role in (("author", "labeling_engineer"), ("reviewer", "qa_reviewer")):
        x(sa.text("insert into app_user(id,email,display_name,password_hash,role) values (:i,:e,:n,'!',:r)"),
          {"i": w[key], "e": f"{key}@example.invalid", "n": key, "r": role})
    x(sa.text("insert into language(code,name) values ('en','English')"))
    x(sa.text("insert into market(code,name,regime) values ('US','United States','FDA')"))
    x(sa.text("insert into product(id,code,name,device_class,source_system,source_record_id) values (:i,'P1','P','II','t','1')"), {"i": w["product"]})
    x(sa.text("insert into variant(id,product_id,code,attributes) values (:i,:p,'V1','{}')"), {"i": w["variant"], "p": w["product"]})
    x(sa.text("insert into label(id,variant_id,market_code,language_code,packaging_level,status) values (:i,:v,'US','en','unit','active')"),
      {"i": w["label"], "v": w["variant"]})
    x(sa.text("insert into label_version(id,label_id,version_no,content,file_hash,created_by,state) values (:i,:l,1,cast('{}' as jsonb),'h',:a,'draft')"),
      {"i": w["lv"], "l": w["label"], "a": w["author"]})
    x(sa.text("insert into change_event(id,type,source_system,source_record_id,payload) values (:i,'t','s','1','{}')"), {"i": w["event"]})
    x(sa.text("insert into review_request(id,change_event_id,opened_by) values (:i,:e,:a)"), {"i": w["req"], "e": w["event"], "a": w["author"]})
    x(sa.text("insert into review_item(id,review_request_id,label_version_id) values (:i,:r,:l)"), {"i": w["item"], "r": w["req"], "l": w["lv"]})
    x(sa.text("insert into rule(id,code,title,kind,check_type) values (:i,'R','R','hard','symbol_presence')"), {"i": w["rule"]})
    x(sa.text("insert into rule_version(id,rule_id,version_no,severity,effective_from) values (:i,:r,1,'major',now())"), {"i": w["rv"], "r": w["rule"]})
    session.commit()
    return w


def decide(session, w, reviewer, outcome="approved"):
    session.execute(sa.text(
        "insert into decision(review_item_id,reviewer_id,outcome,signature_meaning,reauth_at) values (:i,:r,:o,'approval',now())"),
        {"i": w["item"], "r": w[reviewer], "o": outcome})


def release(session, w):
    session.execute(sa.text(
        "insert into release_package(review_request_id,manifest,package_uri,content_hash,released_by) values (:r,'{}','x','h',:u)"),
        {"r": w["req"], "u": w["reviewer"]})


def test_author_cannot_decide_on_own_version(session, world):
    with pytest.raises(DBAPIError, match="separation of duties"):
        decide(session, world, "author")
    session.rollback()


def test_other_reviewer_can_decide_and_decision_is_append_only(session, world):
    decide(session, world, "reviewer")
    session.commit()
    for stmt in ("update decision set outcome='rejected'", "delete from decision"):
        with pytest.raises(DBAPIError, match="append-only"):
            session.execute(sa.text(stmt))
        session.rollback()


def test_release_needs_approval_of_every_item(session, world):
    with pytest.raises(DBAPIError, match="release gate"):
        release(session, world)        # no decision yet
    session.rollback()
    decide(session, world, "reviewer", "rejected")
    session.commit()
    with pytest.raises(DBAPIError, match="release gate"):
        release(session, world)        # rejected
    session.rollback()
    decide(session, world, "reviewer", "approved")
    session.commit()
    release(session, world)            # latest decision is approved
    session.commit()


def test_release_fails_if_latest_decision_is_a_rejection(session, world):
    decide(session, world, "reviewer", "approved")
    session.commit()
    decide(session, world, "reviewer", "rejected")
    session.commit()
    with pytest.raises(DBAPIError, match="release gate"):
        release(session, world)
    session.rollback()


def test_release_with_one_unapproved_item_among_many_is_refused(session, world):
    other = u()
    session.execute(sa.text("insert into review_item(id,review_request_id,label_version_id) values (:i,:r,:l)"),
                    {"i": other, "r": world["req"], "l": world["lv"]})
    decide(session, world, "reviewer")
    session.commit()
    with pytest.raises(DBAPIError, match="release gate"):
        release(session, world)
    session.rollback()


def test_rule_version_can_only_be_closed(session, world):
    rv = world["rv"]
    with pytest.raises(DBAPIError, match="never edited"):
        session.execute(sa.text("update rule_version set severity='minor' where id=:i"), {"i": rv})
    session.rollback()
    session.execute(sa.text("update rule_version set effective_to=now() where id=:i"), {"i": rv})
    session.commit()
    with pytest.raises(DBAPIError, match="never edited"):
        session.execute(sa.text("update rule_version set effective_to=now()+interval '1 day' where id=:i"), {"i": rv})
    session.rollback()
    with pytest.raises(DBAPIError, match="never deleted"):
        session.execute(sa.text("delete from rule_version where id=:i"), {"i": rv})
    session.rollback()


def test_label_content_editable_in_draft_but_frozen_after(session, world):
    lv = world["lv"]
    session.execute(sa.text("""update label_version set content=cast('[2]' as jsonb) where id=:i"""), {"i": lv})
    session.execute(sa.text("update label_version set state='approved' where id=:i"), {"i": lv})
    session.commit()
    with pytest.raises(DBAPIError, match="immutable"):
        session.execute(sa.text("""update label_version set content=cast('[3]' as jsonb) where id=:i"""), {"i": lv})
    session.rollback()
    session.execute(sa.text("update label_version set state='released' where id=:i"), {"i": lv})  # state moves are allowed
    session.commit()


def test_superseded_items_do_not_count_for_the_release_gate(session, world):
    old = u()
    session.execute(sa.text("insert into review_item(id,review_request_id,label_version_id,status) "
                            "values (:i,:r,:l,'superseded')"), {"i": old, "r": world["req"], "l": world["lv"]})
    decide(session, world, "reviewer")
    session.commit()
    release(session, world)            # the superseded item has no decision and does not block
    session.commit()


def test_only_superseded_items_means_nothing_to_release(session, world):
    session.execute(sa.text("update review_item set status='superseded' where id=:i"), {"i": world["item"]})
    session.commit()
    with pytest.raises(DBAPIError, match="no items"):
        release(session, world)
    session.rollback()
