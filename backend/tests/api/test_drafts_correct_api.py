"""Preparing drafts applies the fixes the app can prove, re-checks, and reports what is left for a person."""
import sqlalchemy as sa
from sqlalchemy.orm import Session

from tests.api.test_review_api import API, flow  # noqa: F401


def _prepare(client, as_role, flow):  # noqa: F811
    r = client.post(f"{API}/changes/{flow['change']}/drafts?limit=5", headers=as_role("labeling_engineer"))
    assert r.status_code in (200, 201), r.text
    return r.json()


def _version_no(engine, version_id):
    with Session(engine) as s:
        return s.scalar(sa.text("select version_no from label_version where id=:v"), {"v": version_id})


def test_prepare_applies_proven_fixes_and_rechecks(client, engine, flow, as_role):  # noqa: F811
    out = _prepare(client, as_role, flow)
    assert out["created"] == 1 and out["corrected"] == 1
    assert out["with_blocking"] == 0 and out["needs_person"] == 0
    assert len(out["version_ids"]) == 1 and _version_no(engine, out["version_ids"][0]) == 3


def test_prepare_leaves_manual_findings_for_a_person(client, engine, flow, as_role):  # noqa: F811
    with Session(engine) as s:       # storage is right; only the expiry date is invalid, which stays manual
        s.execute(sa.text("update label_element set value='5-40 C' where label_version_id=:v and element_key='storage_c'"),
                  {"v": flow["lv"]})
        s.execute(sa.text("update label_element set value='(01)02900000000001(11)260328(17)310232(10)L1' "
                          "where label_version_id=:v and element_key='udi_barcode'"), {"v": flow["lv"]})
        s.commit()
    out = _prepare(client, as_role, flow)
    assert out["needs_person"] == 1 and out["corrected"] == 0 and out["with_blocking"] == 1


def test_prepare_twice_makes_no_duplicates(client, flow, as_role):  # noqa: F811
    first = _prepare(client, as_role, flow)
    second = _prepare(client, as_role, flow)
    assert first["created"] == 1 and second["created"] == 0
    assert second["corrected"] == 0 and second["needs_person"] == 0
