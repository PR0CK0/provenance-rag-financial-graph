"""Unit: amendment discovery via EDGAR full-text search (mocked, offline)."""
import json

import pytest

from provrag.discover import _name_from_hit, discover_ciks, validate_efts
from provrag.secclient import Response, SECClient

PAGE0 = {"hits": {"total": {"value": 2}, "hits": [
    {"_source": {"ciks": ["0000320193"],
                 "display_names": ["Apple Inc. (AAPL) (CIK 0000320193)"], "form": "10-K/A"}},
    {"_source": {"ciks": ["0000019617", "0000019617"],  # duplicated in one hit
                 "display_names": ["JPMorgan Chase & Co. (JPM) (CIK 0000019617)"]}},
]}}
EMPTY = {"hits": {"total": {"value": 2}, "hits": []}}


def _client(transport):
    return SECClient(transport=transport, sleeper=lambda s: None,
                     rng=lambda: 0.0, max_per_sec=0)


def _paged_transport(url):
    doc = PAGE0 if "from=0" in url else EMPTY
    return Response(200, json.dumps(doc).encode(), {})


def test_discovers_and_dedupes():
    res = discover_ciks(_client(_paged_transport), max_pages=5)
    assert res == {320193: "Apple Inc.", 19617: "JPMorgan Chase & Co."}


def test_max_companies_caps():
    res = discover_ciks(_client(_paged_transport), max_companies=1)
    assert len(res) == 1


def test_stops_on_empty_page():
    calls = {"n": 0}

    def t(url):
        calls["n"] += 1
        return Response(200, json.dumps(EMPTY).encode(), {})

    assert discover_ciks(_client(t), max_pages=10) == {}
    assert calls["n"] == 1   # stopped after first empty page


def test_name_parsing():
    assert _name_from_hit({"display_names": ["Apple Inc. (AAPL) (CIK 0000320193)"]}) == "Apple Inc."
    assert _name_from_hit({}) == "Unknown"


def test_validate_rejects_junk():
    assert not validate_efts({"nope": 1})
    assert not validate_efts(None)
    assert validate_efts({"hits": {"hits": []}})


@pytest.mark.network
def test_live_discovery_returns_companies():
    from provrag.secclient import SECClient as C
    res = discover_ciks(C(user_agent="ProvRAG-test contact@example.org"), max_companies=5)
    assert len(res) >= 1
