import pytest

from app.services import trace_pdf


def _export(value: str) -> dict:
    version = {"id": "v", "author": "a", "version_no": 1, "state": "draft", "market": "EU", "language": "en"}
    element = {"element_key": "k", "locale": None, "value": value, "sources": [], "findings": []}
    return {"trace": {"version": version, "change": None, "check": None,
                      "completeness": {"with_source": 1, "elements": 1}, "elements": [element], "review": None},
            "chain_verified_events": 1, "trail": []}


@pytest.mark.parametrize("value", ["word " * 600, "x" * 6000])
def test_a_very_long_value_still_renders(value):
    """A table row taller than the page used to raise LayoutError, so the export returned 500."""
    assert trace_pdf.render(_export(value)).startswith(b"%PDF")
