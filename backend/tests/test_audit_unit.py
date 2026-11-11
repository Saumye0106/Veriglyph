import pytest

from app.core.errors import ValidationFailed
from app.services.audit import GENESIS_HASH, canonical_json, compute_hash


def test_canonical_json_is_stable_and_sorted():
    a = canonical_json({"b": 1, "a": {"y": [1, 2], "x": "é"}})
    b = canonical_json({"a": {"x": "é", "y": [1, 2]}, "b": 1})
    assert a == b == '{"a":{"x":"é","y":[1,2]},"b":1}'


@pytest.mark.parametrize("bad", [{"a": 1.5}, {"a": [float("nan")]}, {"a": {"b": object()}}, {1: "x"}])
def test_canonical_json_rejects_floats_and_odd_types(bad):
    with pytest.raises(ValidationFailed):
        canonical_json(bad)


def test_hash_depends_on_prev_and_content():
    m = {"v": 1, "action": "x"}
    h = compute_hash(GENESIS_HASH, m)
    assert len(h) == 64
    assert h != compute_hash("1" * 64, m)
    assert h != compute_hash(GENESIS_HASH, {"v": 1, "action": "y"})
