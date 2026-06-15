"""Contract: every prov: term we emit is defined by the real PROV-O ontology.
This is the guard for "do not invent PROV-O terms."""
import pytest

from provrag import provo
from provrag.convert import rows_to_graph


@pytest.fixture(scope="module")
def provo_graph():
    if not provo.LOCAL_PROVO.exists():
        pytest.skip("PROV-O not vendored yet; run bootstrap/extract or --run-network")
    return provo.load_provo()


def test_vendored_provo_loads(provo_graph):
    assert len(provo_graph) > 100   # the ontology has many triples


def test_declared_terms_exist(provo_graph):
    defined = provo.defined_terms(provo_graph)
    for term in provo.PROV_TERMS_USED:
        assert provo.PROV[term] in defined, f"prov:{term} not in PROV-O"


def test_emitted_graph_invents_no_prov_terms(provo_graph, sample_rows):
    used = provo.prov_terms_in_graph(rows_to_graph(sample_rows))
    assert used, "expected some prov: terms in the data graph"
    missing = provo.missing_terms(used, provo_graph)
    assert missing == set(), f"invented prov: terms: {sorted(map(str, missing))}"


@pytest.mark.network
def test_live_refresh_matches_vendored():
    g = provo.load_provo(refresh=True)
    for term in provo.PROV_TERMS_USED:
        assert provo.PROV[term] in provo.defined_terms(g)
