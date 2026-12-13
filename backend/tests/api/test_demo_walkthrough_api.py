"""The demo walkthrough end to end: a draft blocked by a bad barcode date is fixed by hand, reviewed by QA, released."""
from tests.api.test_release_api import release
from tests.api.test_review_api import API, check, decide, flow, open_review  # noqa: F401


def test_hand_fixed_date_defect_goes_through_review_and_release(client, as_role, flow):  # noqa: F811
    eng = as_role("labeling_engineer")
    made = client.post(f"{API}/changes/{flow['change']}/drafts", headers=eng)
    assert made.status_code == 201, made.text
    v = made.json()["version_ids"][0]
    bad = client.post(f"{API}/label-versions/{v}/fix", headers=eng, json={"edits": [
        {"element_key": "udi_barcode", "value": "(01)02900000000001(11)260328(17)281313(10)L1"},
        {"element_key": "udi_hri", "value": "(01) 02900000000001 (11) 260328 (17) 281313 (10) L1"}]})
    assert bad.status_code == 201 and bad.json()["check"]["blocking"] >= 1
    # Fixing only the barcode (not the printed text) is still blocked
    half = client.post(f"{API}/label-versions/{bad.json()['version_id']}/fix", headers=eng, json={"edits": [
        {"element_key": "udi_barcode", "value": "(01)02900000000001(11)260328(17)280328(10)L1"}]})
    assert half.status_code == 201 and half.json()["check"]["blocking"] == 1
    # The printed text now disagrees with the barcode; the second Fix click applies that correction by itself
    offered = client.get(f"{API}/label-versions/{half.json()['version_id']}/fixes", headers=eng).json()["fixes"]
    auto = [f["finding_id"] for f in offered if f["action"] != "manual"]
    assert auto
    both = client.post(f"{API}/label-versions/{half.json()['version_id']}/fix", headers=eng, json={"finding_ids": auto})
    assert both.status_code == 201 and both.json()["check"]["blocking"] == 0, both.text
    fixed = both.json()["version_id"]
    review = open_review(client, as_role, flow, [fixed])
    assert review.status_code == 201, review.text
    rv, item = review.json()["id"], review.json()["items"][0]["id"]
    assert decide(client, as_role, rv, item).status_code == 201
    assert release(client, as_role, rv).status_code == 201
