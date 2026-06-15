"""Unit: the ontology is derived from the data, deterministic, and complete."""
from rdflib import URIRef
from rdflib.namespace import OWL, RDF, RDFS, XSD

from provrag import provo
from provrag.ontology import build_ontology
from provrag.convert import rows_to_graph
from provrag.schema import PR, PROV


def _onto(sample_rows):
    return build_ontology(rows_to_graph(sample_rows))


def test_classes_declared_with_inferred_superclasses(sample_rows):
    o = _onto(sample_rows)
    assert (PR.Figure, RDF.type, OWL.Class) in o
    # inferred from data: every pr:Figure individual is also a prov:Entity
    assert (PR.Figure, RDFS.subClassOf, PROV.Entity) in o
    assert (PR.Restatement, RDFS.subClassOf, PROV.Activity) in o
    assert (PR.Auditor, RDFS.subClassOf, PROV.Organization) in o


def test_object_vs_datatype_properties(sample_rows):
    o = _onto(sample_rows)
    assert (PR.auditedBy, RDF.type, OWL.ObjectProperty) in o
    assert PR.Auditor in set(o.objects(PR.auditedBy, RDFS.range))   # most-specific range
    assert (PR.deltaPct, RDF.type, OWL.DatatypeProperty) in o
    assert (PR.deltaPct, RDFS.range, XSD.decimal) in o


def test_prov_terms_situated_not_redefined(sample_rows):
    o = _onto(sample_rows)
    # prov terms used appear, flagged as defined by PROV (not our invention)
    assert (PROV.wasRevisionOf, RDF.type, OWL.ObjectProperty) in o
    assert (PROV.wasRevisionOf, RDFS.isDefinedBy, URIRef(str(PROV))) in o


def test_every_emitted_pr_term_is_declared(sample_rows):
    """No invented pr: terms: everything the data emits is declared in the T-Box."""
    data = rows_to_graph(sample_rows)
    o = _onto(sample_rows)
    used = set()
    for s, p, ob in data:
        for t in (p, ob):
            if isinstance(t, URIRef) and str(t).startswith(str(PR)):
                used.add(t)
    declared = set(o.subjects(RDF.type, OWL.Class)) | \
        set(o.subjects(RDF.type, OWL.ObjectProperty)) | \
        set(o.subjects(RDF.type, OWL.DatatypeProperty))
    missing = used - declared
    assert missing == set(), f"undeclared pr: terms: {sorted(map(str, missing))}"


def test_generation_is_byte_deterministic(sample_rows):
    data = rows_to_graph(sample_rows)
    a = build_ontology(data).serialize(format="turtle")
    b = build_ontology(data).serialize(format="turtle")
    assert a == b


def test_situated_prov_terms_are_real(sample_rows):
    """The prov: terms we situate must actually exist in W3C PROV-O."""
    if not provo.LOCAL_PROVO.exists():
        import pytest
        pytest.skip("PROV-O not vendored")
    o = _onto(sample_rows)
    provo_g = provo.load_provo()
    defined = provo.defined_terms(provo_g)
    situated = set(o.subjects(RDFS.isDefinedBy, URIRef(str(PROV))))
    for t in situated:
        assert t in defined, f"situated term not in PROV-O: {t}"
