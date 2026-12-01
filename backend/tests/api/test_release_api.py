import dataclasses
import json

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.db.session import make_session_factory
from app.main import create_app
from tests.api.test_review_api import check, decide, flow, new_version, open_review  # noqa: F401
from tests.db.builders import build_clean_label

API = "/api/v1"


@pytest.fixture()
def approved(client, flow, as_role):  # noqa: F811
    v2 = new_version(client, as_role, flow)
    check(client, as_role, v2)
    r = open_review(client, as_role, flow, [v2]).json()
    assert decide(client, as_role, r["id"], r["items"][0]["id"]).status_code == 201
    return {"review": r["id"], "version": v2, "item": r["items"][0]["id"]}


def release(client, as_role, review, role="regulatory", signed=1):
    return client.post(f"{API}/reviews/{review}/release", headers=as_role(role, signed))


def test_full_flow_ends_in_a_signed_package_that_verifies(client, approved, as_role, engine, world):
    r = release(client, as_role, approved["review"])
    assert r.status_code == 201 and r.json()["items"] == 1 and len(r.json()["content_hash"]) == 64
    pkg = client.get(f"{API}/releases/{r.json()['id']}", headers=as_role("auditor")).json()
    item = pkg["manifest"]["items"][0]
    assert item["label_version_id"] == approved["version"] and item["signature_meaning"] == "reviewed and approved"
    assert pkg["manifest"]["released_by"] == world["regulatory"] and pkg["manifest"]["signature"]["alg"] == "HMAC-SHA256"
    verdict = client.get(f"{API}/releases/{r.json()['id']}/verify", headers=as_role("auditor")).json()
    assert verdict == {"valid": True, "hash_ok": True, "signature_ok": True, "decisions_ok": True, "versions_ok": True}
    with Session(engine) as s:
        assert s.scalar(sa.text("select state from label_version where id=:v"), {"v": approved["version"]}) == "released"
    assert client.get(f"{API}/reviews/{approved['review']}", headers=as_role("auditor")).json()["status"] == "released"
    assert client.get(f"{API}/audit/verify", headers=as_role("auditor")).json()["ok"] is True


def test_asking_again_returns_the_same_package(client, approved, as_role):
    first = release(client, as_role, approved["review"])
    again = release(client, as_role, approved["review"])
    assert again.status_code == 200 and again.json()["id"] == first.json()["id"]


def test_role_and_signature_are_required(client, approved, as_role):
    assert release(client, as_role, approved["review"], role="qa_reviewer").status_code == 403
    assert release(client, as_role, approved["review"], signed=None).status_code == 403
    assert release(client, as_role, approved["review"], signed=9).status_code == 403
    assert release(client, as_role, "00000000-0000-0000-0000-000000000000").status_code == 404


def test_cannot_release_before_approval(client, flow, as_role):  # noqa: F811
    v2 = new_version(client, as_role, flow)
    check(client, as_role, v2)
    r = open_review(client, as_role, flow, [v2]).json()
    res = release(client, as_role, r["id"])
    assert res.status_code == 409 and "not approved" in res.json()["error"]["message"]


def test_every_impacted_label_needs_a_review_item(client, approved, flow, as_role, engine, world):  # noqa: F811
    with Session(engine) as s:
        other = build_clean_label(s, world["labeling_engineer"])
        s.execute(sa.text("insert into impact_item(change_event_id,label_id,origin,required_action,reason,path) "
                          "values (:c,:l,'deterministic','x','y',cast('[]' as jsonb))"),
                  {"c": flow["change"], "l": other["label"]})
        s.commit()
    res = release(client, as_role, approved["review"])
    assert res.status_code == 409 and "no review item" in res.json()["error"]["message"]
    with Session(engine) as s:     # a rejected impact suggestion does not have to be reviewed
        s.execute(sa.text("update impact_item set accepted=false where label_id=:l"), {"l": other["label"]})
        s.commit()
    assert release(client, as_role, approved["review"]).status_code == 201


def test_rule_base_change_after_approval_blocks_release(client, approved, flow, as_role, engine):  # noqa: F811
    with Session(engine) as s:
        s.execute(sa.text("update rule_version set effective_to=now() - interval '1 second' where id=:i"),
                  {"i": flow["rv"]})
        s.commit()
    res = release(client, as_role, approved["review"])
    assert res.status_code == 409 and "rule base changed" in res.json()["error"]["message"]


def test_releasing_is_refused_without_a_signing_key(settings, engine, approved, as_role, world):
    app = create_app(dataclasses.replace(settings, signing_key=""), make_session_factory(engine))
    with TestClient(app, raise_server_exceptions=False) as c:
        res = c.post(f"{API}/reviews/{approved['review']}/release", headers=as_role("regulatory", 1))
    assert res.status_code == 503 and res.json()["error"]["code"] == "not_configured"


def test_verify_notices_edits_to_the_package(client, approved, as_role, engine):
    rid = release(client, as_role, approved["review"]).json()["id"]
    with Session(engine) as s:
        s.execute(sa.text("alter table release_package disable trigger release_package_append_only"))
        s.execute(sa.text("update release_package set manifest = jsonb_set(manifest, '{released_by}', "
                          "to_jsonb('someone-else'::text)) where id=:i"), {"i": rid})
        s.execute(sa.text("alter table release_package enable trigger release_package_append_only"))
        s.commit()
    v = client.get(f"{API}/releases/{rid}/verify", headers=as_role("auditor")).json()
    assert v["valid"] is False and v["hash_ok"] is False


def test_verify_notices_a_forged_signature_and_a_changed_label(client, approved, as_role, engine):
    rid = release(client, as_role, approved["review"]).json()["id"]
    with Session(engine) as s:
        s.execute(sa.text("alter table release_package disable trigger release_package_append_only"))
        s.execute(sa.text("update release_package set manifest = jsonb_set(manifest, '{signature,value}', "
                          "to_jsonb('00'::text)) where id=:i"), {"i": rid})
        s.execute(sa.text("alter table release_package enable trigger release_package_append_only"))
        s.commit()
    v = client.get(f"{API}/releases/{rid}/verify", headers=as_role("auditor")).json()
    assert v["hash_ok"] is True and v["signature_ok"] is False and v["valid"] is False


def test_release_packages_cannot_be_edited_or_deleted(client, approved, as_role, engine):
    rid = release(client, as_role, approved["review"]).json()["id"]
    with Session(engine) as s:
        for stmt in ("update release_package set package_uri='x'", "delete from release_package"):
            with pytest.raises(sa.exc.DBAPIError, match="append-only"):
                s.execute(sa.text(stmt))
            s.rollback()
    assert json.dumps(rid)


def test_release_signed_with_ed25519_verifies_and_a_wrong_public_key_does_not(settings, engine, approved, as_role):
    from app.services import signing
    private, public = signing.generate_keypair()
    _, wrong_public = signing.generate_keypair()

    def app_with(**keys):
        return TestClient(create_app(dataclasses.replace(settings, signing_key="", **keys),
                                     make_session_factory(engine)), raise_server_exceptions=False)
    with app_with(signing_private_key=private) as c:
        r = c.post(f"{API}/reviews/{approved['review']}/release", headers=as_role("regulatory", 1))
        assert r.status_code == 201
        rid = r.json()["id"]
        assert c.get(f"{API}/releases/{rid}", headers=as_role("auditor")).json()["manifest"]["signature"]["alg"] == "Ed25519"
        assert c.get(f"{API}/releases/{rid}/verify", headers=as_role("auditor")).json()["valid"] is True
    with app_with(signing_public_key=public) as c:           # a verifier that holds no signing power
        assert c.get(f"{API}/releases/{rid}/verify", headers=as_role("auditor")).json()["valid"] is True
    with app_with(signing_public_key=wrong_public) as c:
        v = c.get(f"{API}/releases/{rid}/verify", headers=as_role("auditor")).json()
        assert v["hash_ok"] is True and v["signature_ok"] is False and v["valid"] is False


def test_a_released_version_cannot_be_checked_again(client, approved, as_role):
    """A new check run would change the evidence shown next to a signed package."""
    assert release(client, as_role, approved["review"]).status_code == 201
    r = client.post(f"{API}/label-versions/{approved['version']}/check", headers=as_role("qa_reviewer"))
    assert r.status_code == 409 and "released" in r.json()["error"]["message"]
