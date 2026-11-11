"""The work board queries on the full 13,230-label set, including a change that reaches most of them."""
import time

import sqlalchemy as sa

from app.agents import change_impact
from app.db.models import ChangeEvent
from app.services import workboard


def test_field_progress_and_paging_on_the_large_set(loaded):
    t = time.perf_counter()
    field = workboard.label_field(loaded)
    assert len(field["ids"]) == 13230 and field["markets"] and field["languages"]
    assert time.perf_counter() - t < 3

    biggest = loaded.scalars(sa.select(ChangeEvent).where(ChangeEvent.type == "approved_text_source_revised")).first()
    change_impact.run(loaded, biggest.id)
    loaded.flush()
    t = time.perf_counter()
    p = workboard.progress(loaded, biggest.id)
    total, items, nxt = workboard.page(loaded, biggest.id, 100, None, None, None, None)
    assert p["impacted"] == total > 12000 and p["drafted"] == 0
    assert len(items) == 100 and nxt is not None and items[0]["market"] and items[0]["stage"] == "not_drafted"
    only_de = workboard.page(loaded, biggest.id, 100, None, None, "de", None)[0]
    assert 0 < only_de < total
    assert len(workboard.impacted_label_ids(loaded, biggest.id)) == total
    assert time.perf_counter() - t < 5
