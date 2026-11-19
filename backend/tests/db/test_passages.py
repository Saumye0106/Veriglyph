"""Retrieval of rule passages: deterministic embedding, closest passage wins, unrelated text is unsupported."""
from pathlib import Path

import pytest
import sqlalchemy as sa
import yaml
from sqlalchemy.orm import Session

from app.db.models import Rule, RuleVersion
from app.retrieval.embed import embed
from app.services import passages, rulebase
from tests.db.conftest import db_url, engine, template_db  # noqa: F401

PLACEHOLDERS = Path(__file__).resolve().parents[3] / "data" / "rules" / "passages.yaml"


def test_embedding_is_deterministic_unit_length_and_empty_safe():
    a = embed("Storage range must agree")
    assert a == embed("Storage range must agree") and len(a) == 1024
    assert sum(x * x for x in a) == pytest.approx(1.0)
    assert not any(embed("the of and"))


@pytest.fixture()
def loaded(engine):  # noqa: F811
    with Session(engine) as s:
        rulebase.sync_hard_rules(s)
        for r in yaml.safe_load(PLACEHOLDERS.read_text()):
            rv = s.scalar(sa.select(RuleVersion.id).join(Rule, Rule.id == RuleVersion.rule_id).where(Rule.code == r["rule"]))
            passages.add_passage(s, rv, r["text"])
        s.commit()
        yield s


def test_closest_passage_is_the_matching_rule(loaded):
    hit = passages.search(loaded, "label says latex free but the master says it contains latex", k=3)[0]
    assert hit.rule_code == "HARD.claim_contradicts_master" and hit.similarity > passages.MIN_SIMILARITY
    hit = passages.search(loaded, "storage temperature range on the label differs from the validated range")[0]
    assert hit.rule_code == "HARD.storage_range_mismatch"
    assert passages.supported([hit]) is hit


def test_text_with_no_related_passage_is_unsupported(loaded):
    hits = passages.search(loaded, "quarterly marketing budget spreadsheet")
    assert passages.supported(hits) is None and passages.supported([]) is None
