"""Load and validate against the *real* W3C PROV-O ontology.

We vendor PROV-O locally (data/ontology/prov-o.ttl) for offline, reproducible
validation, and can refresh it live from the W3C namespace document. The point:
guarantee every `prov:` term our graphs emit is actually defined by PROV-O, so
we are never inventing provenance vocabulary. Our own `pr:` terms are a separate,
intentional project namespace and are NOT checked against PROV-O.
"""
from __future__ import annotations

from pathlib import Path

from rdflib import Graph, URIRef

from .schema import DATA, PROV

# Authoritative W3C source for the PROV-O ontology in Turtle.
PROVO_URL = "https://www.w3.org/ns/prov-o#"
PROVO_TTL_URL = "https://www.w3.org/ns/prov-o"           # content-negotiated
LOCAL_PROVO = DATA / "ontology" / "prov-o.ttl"

# Terms we deliberately use; the dynamic scan below is the real guard, this is
# documentation + a fast explicit check.
PROV_TERMS_USED = (
    "Entity", "Activity", "Agent", "Organization",
    "used", "generated", "wasAssociatedWith", "wasAttributedTo",
    "wasDerivedFrom", "wasRevisionOf", "wasInvalidatedBy",
    "generatedAtTime", "startedAtTime",
)


def download_provo(dest: Path = LOCAL_PROVO, client=None,
                   url: str = PROVO_TTL_URL) -> Path:
    """Fetch PROV-O and vendor it locally. Uses an SECClient-like client if
    given (for retry/rate-limit), else stdlib urllib."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    if client is not None:
        body = client.get(url)
        if body is None:
            raise RuntimeError(f"PROV-O not found at {url}")
        # normalize to turtle via rdflib (source may be RDF/XML)
        g = Graph().parse(data=body, format=_guess_format(body))
    else:
        g = Graph().parse(url)            # rdflib handles content negotiation
    g.serialize(destination=str(dest), format="turtle")
    return dest


def _guess_format(body: bytes) -> str:
    head = body.lstrip()[:64].lower()
    if head.startswith(b"<?xml") or head.startswith(b"<rdf"):
        return "xml"
    return "turtle"


def load_provo(path: Path = LOCAL_PROVO, refresh: bool = False, client=None) -> Graph:
    if refresh or not path.exists():
        download_provo(path, client=client)
    return Graph().parse(str(path), format="turtle")


def defined_terms(provo: Graph) -> set:
    """PROV URIRefs that PROV-O actually defines (appear as a subject)."""
    return {s for s in provo.subjects() if isinstance(s, URIRef) and str(s).startswith(str(PROV))}


def prov_terms_in_graph(g: Graph) -> set:
    """Every distinct prov: URIRef our data graph emits (as predicate, type, or
    object)."""
    used = set()
    for s, p, o in g:
        for term in (p, o):
            if isinstance(term, URIRef) and str(term).startswith(str(PROV)):
                used.add(term)
    return used


def missing_terms(used: set, provo: Graph) -> set:
    """Subset of `used` that PROV-O does not define = invented terms (should be
    empty)."""
    defined = defined_terms(provo)
    return {t for t in used if t not in defined}
