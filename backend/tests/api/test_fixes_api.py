"""Proposed fixes for blocking findings: what is offered, what is applied, what stays manual."""
import sqlalchemy as sa
from sqlalchemy.orm import Session

from tests.api.test_review_api import API, check, flow  # noqa: F401


def _draft(client, as_role, flow, edits):  # noqa: F811
    r = client.post(f"{API}/labels/{flow['label']}/versions", json={"edits": edits},
                    headers=as_role("labeling_engineer"))
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _fixes(client, as_role, version):
    return client.get(f"{API}/label-versions/{version}/fixes", headers=as_role("labeling_engineer")).json()["fixes"]


def _findings(client, as_role, version):
    return client.get(f"{API}/label-versions/{version}/findings", headers=as_role("auditor")).json()["findings"]


def test_every_deterministic_defect_gets_a_fix_and_the_recheck_is_clean(client, engine, flow, as_role):  # noqa: F811
    v = _draft(client, as_role, flow, [
        {"element_key": "storage_c", "value": "2-8 C"},
        {"element_key": "text_single_use", "value": "Single use"},
        {"element_key": "udi_barcode", "value": "(01)12900000000008(11)260328(17)310328(10)L99652"},
    ])
    with Session(engine) as s:
        s.execute(sa.text("delete from label_element where label_version_id=:v and element_key='symbol:do_not_reuse'"), {"v": v})
        s.execute(sa.text("update product_field set value='true' where key like '%.contains_nrl' and product_id=:p"),
                  {"p": flow["product"]})
        s.commit()
    assert check(client, as_role, v)["blocking"] >= 5

    fixes = _fixes(client, as_role, v)
    by_rule = {f["rule"]: f for f in fixes if f["action"] != "manual"}
    assert by_rule["storage_range_mismatch"]["value"] == "5-40 C"
    assert by_rule["stale_approved_text"]["value"] == "For single use only"
    assert by_rule["claim_contradicts_master"]["action"] == "remove"
    assert by_rule["symbol_presence"]["element_key"] == "symbol:do_not_reuse"
    assert {f["element_key"] for f in fixes if f["rule"] == "gtin_wrong_variant"} == {"udi_barcode", "udi_hri"}
    gtin_fix = next(f for f in fixes if f["rule"] == "gtin_wrong_variant" and f["element_key"] == "udi_barcode")
    assert gtin_fix["value"].startswith("(01)02900000000001")      # the unit GTIN from the master, not the box one

    r = client.post(f"{API}/label-versions/{v}/fix", json={"finding_ids": sorted({f["finding_id"] for f in fixes})},
                    headers=as_role("labeling_engineer"))
    assert r.status_code == 201, r.text
    assert r.json()["version_no"] == 3 and r.json()["check"]["blocking"] == 0, _findings(client, as_role, r.json()["version_id"])
    with Session(engine) as s:       # the claim element is really gone, not blanked
        assert not s.scalar(sa.text("select 1 from label_element where label_version_id=:v and element_key='text_nrl_claim'"),
                            {"v": r.json()["version_id"]})


def test_dates_stay_manual_and_cannot_be_applied_blindly(client, flow, as_role):  # noqa: F811
    v = _draft(client, as_role, flow, [{"element_key": "udi_barcode", "value": "(01)02900000000001(11)260328(17)310232(10)L1"}])
    check(client, as_role, v)
    fixes = _fixes(client, as_role, v)
    assert fixes and all(f["action"] == "manual" for f in fixes if f["rule"] == "expiry_invalid_date")
    ids = [f["finding_id"] for f in fixes if f["rule"] == "expiry_invalid_date"]
    r = client.post(f"{API}/label-versions/{v}/fix", json={"finding_ids": ids}, headers=as_role("labeling_engineer"))
    assert r.status_code == 422                      # nothing deterministic to apply
    typed = {"edits": [{"element_key": "storage_c", "value": "5-40 C"},
                       {"element_key": "udi_barcode", "value": "(01)02900000000001(11)260328(17)310328(10)L1"},
                       {"element_key": "udi_hri", "value": "(01) 02900000000001 (11) 260328 (17) 310328 (10) L1"}]}
    r = client.post(f"{API}/label-versions/{v}/fix", json=typed, headers=as_role("labeling_engineer"))
    assert r.status_code == 201 and r.json()["check"]["blocking"] == 0


def test_only_drafts_can_be_fixed_and_only_by_engineers(client, flow, as_role):  # noqa: F811
    approved = flow["lv"]                            # the baseline is approved
    r = client.post(f"{API}/label-versions/{approved}/fix", json={"edits": [{"element_key": "storage_c", "value": "5-40 C"}]},
                    headers=as_role("labeling_engineer"))
    assert r.status_code == 409
    v = _draft(client, as_role, flow, [{"element_key": "storage_c", "value": "1-2 C"}])
    check(client, as_role, v)
    f = _fixes(client, as_role, v)[0]
    r = client.post(f"{API}/label-versions/{v}/fix", json={"finding_ids": [f["finding_id"]]}, headers=as_role("qa_reviewer"))
    assert r.status_code == 403


def test_a_fix_keeps_the_link_to_its_change(client, engine, flow, as_role):  # noqa: F811
    r = client.post(f"{API}/changes/{flow['change']}/drafts?limit=5", headers=as_role("labeling_engineer"))
    assert r.status_code in (200, 201), r.text
    v = client.get(f"{API}/changes/{flow['change']}/impact", headers=as_role("auditor")).json()["items"][0]["work"]["version_id"]
    with Session(engine) as s:
        tag = s.scalar(sa.text("select content->>'created_for_change' from label_version where id=:v"), {"v": v})
    assert tag == flow["change"]
    fixes = [f for f in _fixes(client, as_role, v) if f["action"] != "manual"]
    if fixes:                                        # the draft may already be clean: then there is nothing to fix
        out = client.post(f"{API}/label-versions/{v}/fix", json={"finding_ids": [fixes[0]["finding_id"]]},
                          headers=as_role("labeling_engineer")).json()
        with Session(engine) as s:
            assert s.scalar(sa.text("select content->>'created_for_change' from label_version where id=:v"),
                            {"v": out["version_id"]}) == flow["change"]


def test_a_rejected_item_can_be_fixed_and_sent_back(client, flow, as_role):  # noqa: F811
    from tests.api.test_review_api import decide, open_review
    v = _draft(client, as_role, flow, [{"element_key": "storage_c", "value": "5-40 C"}])
    check(client, as_role, v)
    review = open_review(client, as_role, flow, [v]).json()
    item = review["items"][0]["id"]
    assert decide(client, as_role, review["id"], item, outcome="rejected", comment="wording").status_code == 201
    fixed = client.post(f"{API}/label-versions/{v}/fix", json={"edits": [{"element_key": "text_single_use", "value": "For single use only"}]},
                        headers=as_role("labeling_engineer"))
    assert fixed.status_code == 201 and fixed.json()["check"]["blocking"] == 0
    back = client.post(f"{API}/reviews/{review['id']}/items", json={"label_version_id": fixed.json()["version_id"]},
                       headers=as_role("labeling_engineer"))
    assert back.status_code == 201 and back.json()["status"] == "pending"


def test_a_manual_version_can_name_the_change_it_answers(client, engine, flow, as_role):  # noqa: F811
    """Without it the work board loses the label; with it the draft counts for the change. A change that does not
    reach the label is refused."""
    h = as_role("labeling_engineer")
    url = f"{API}/labels/{flow['label']}/versions"
    edit = [{"element_key": "storage_c", "value": "5-40 C"}]

    def tag(version_id):
        with Session(engine) as s:
            return s.scalar(sa.text("select content->>'created_for_change' from label_version where id=:v"), {"v": version_id})

    plain = client.post(url, json={"edits": edit}, headers=h)
    assert plain.status_code == 201 and tag(plain.json()["id"]) is None
    tagged = client.post(url, json={"edits": edit, "change_event_id": flow["change"]}, headers=h)
    assert tagged.status_code == 201 and tag(tagged.json()["id"]) == flow["change"]
    wrong = client.post(url, json={"edits": edit, "change_event_id": "00000000-0000-0000-0000-000000000001"}, headers=h)
    assert wrong.status_code == 422
