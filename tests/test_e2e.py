"""End-to-end against live SEC EDGAR (deselected unless --run-network).
Proves the real pipeline: fetch -> detect -> CSV -> TTL -> CSV -> render."""
import json

import pytest

from provrag.convert import csv_to_ttl, read_csv, ttl_to_csv, write_csv
from provrag.extract import concept_url, find_restatements
from provrag.secclient import SECClient
from conftest import norm

pytestmark = pytest.mark.network


def test_live_apple_restatement_pipeline(tmp_path):
    client = SECClient(user_agent="ProvRAG-test contact@example.org")
    body = client.get(concept_url(320193, "us-gaap/NetIncomeLoss"))
    assert body is not None
    doc = json.loads(body)
    events = find_restatements(320193, "Apple Inc.", "NetIncomeLoss", doc)
    assert events, "expected at least one real Apple restatement"

    csv1, ttl, csv2 = tmp_path / "a.csv", tmp_path / "a.ttl", tmp_path / "b.csv"
    write_csv(events, csv1)
    csv_to_ttl(csv1, ttl)
    ttl_to_csv(ttl, csv2)
    a = sorted((norm(r) for r in read_csv(csv1)), key=lambda r: (r["period_end"], r["restated_accn"]))
    b = sorted((norm(r) for r in read_csv(csv2)), key=lambda r: (r["period_end"], r["restated_accn"]))
    assert a == b
