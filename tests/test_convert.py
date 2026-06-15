"""Unit + integration: CSV<->TTL conversion and lossless round-trip."""
from rdflib.namespace import RDF

from provrag.convert import (
    csv_to_ttl, graph_to_rows, read_csv, rows_to_graph, ttl_to_csv, write_csv,
)
from provrag.schema import (
    Industry, PR, PROV, Restatement, company_uri, industry_uri,
)
from conftest import norm


def test_graph_models_full_prov_lineage(sample_rows):
    g = rows_to_graph(sample_rows)
    # one Restatement activity per event, each with used + generated
    acts = list(g.subjects(RDF.type, Restatement))
    assert len(acts) == len(sample_rows)
    for a in acts:
        assert g.value(a, PROV.used) is not None
        assert g.value(a, PROV.generated) is not None
        assert g.value(a, PROV.wasAssociatedWith) is not None
    # revision + invalidation present
    assert any(g.triples((None, PROV.wasRevisionOf, None)))
    assert any(g.triples((None, PROV.wasInvalidatedBy, None)))
    assert any(g.triples((None, PROV.wasDerivedFrom, None)))


def test_rows_graph_rows_identity(sample_rows):
    back = graph_to_rows(rows_to_graph(sample_rows))
    got = sorted((norm(r) for r in back), key=lambda r: r["period_end"])
    want = sorted((norm(r) for r in sample_rows), key=lambda r: r["period_end"])
    assert got == want


def test_csv_ttl_csv_roundtrip(tmp_path, sample_rows):
    csv1 = tmp_path / "in.csv"
    ttl = tmp_path / "g.ttl"
    csv2 = tmp_path / "out.csv"
    write_csv(sample_rows, csv1)
    csv_to_ttl(csv1, ttl)
    ttl_to_csv(ttl, csv2)
    a = sorted((norm(r) for r in read_csv(csv1)), key=lambda r: r["period_end"])
    b = sorted((norm(r) for r in read_csv(csv2)), key=lambda r: r["period_end"])
    assert a == b
    assert ttl.read_text().strip()  # non-empty turtle


def test_connectors_bridge_two_companies(sample_rows):
    # two DIFFERENT companies sharing the same SIC must collapse to one industry node
    a = dict(sample_rows[0])
    b = dict(sample_rows[0])
    b["cik"] = "789019"
    b["company"] = "Microsoft Corp."
    g = rows_to_graph([a, b])
    ind = industry_uri("3571")
    assert (ind, RDF.type, Industry) in g                  # the shared node exists
    linked = set(g.subjects(PR.hasIndustry, ind))
    assert company_uri("320193") in linked
    assert company_uri("789019") in linked   # both companies reach the SAME industry node
    # and a shared auditor node bridges them too
    assert len(set(g.objects(None, PR.auditedBy))) == 1


def test_period_start_optional_roundtrips(tmp_path, sample_rows):
    r = dict(sample_rows[0])
    r["period_start"] = ""              # instant-like: no start
    back = graph_to_rows(rows_to_graph([r]))
    assert back[0]["period_start"] == ""
