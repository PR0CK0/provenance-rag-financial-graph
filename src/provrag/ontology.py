"""Deterministically derive the T-Box (ontology) FROM the real data graph.

Not stovepiped: nothing here is hand-authored vocabulary. We introspect the
actual instance graph (restatements.ttl) and emit only what the data uses:
  * pr: classes  = the types actually asserted; their superclasses are INFERRED
    (C rdfs:subClassOf D iff every individual of C is also typed D in the data,
    e.g. every pr:Figure is also a prov:Entity -> pr:Figure ⊑ prov:Entity).
  * pr: properties = the predicates actually used; object-vs-datatype and
    domain/range are inferred from the real subjects/objects.
  * prov: terms used are *situated* (declared with rdfs:isDefinedBy prov:), not
    redefined — so the file is self-contained for WebVOWL without inventing PROV.

Output is WebVOWL-ready OWL and byte-deterministic (sorted, no timestamps).
"""
from __future__ import annotations

import argparse
from pathlib import Path

from rdflib import Graph, Literal, URIRef
from rdflib.namespace import OWL, RDF, RDFS, XSD

from .schema import DATA, PR, PROV

ONT = URIRef("https://provrag.org/ns")


def _in(ns, term) -> bool:
    return isinstance(term, URIRef) and str(term).startswith(str(ns))


def _common_types(g: Graph, nodes) -> set:
    common = None
    for n in nodes:
        ts = set(g.objects(n, RDF.type))
        common = ts if common is None else (common & ts)
    return common or set()


def _prefer_specific(types) -> set:
    """Prefer our pr: classes over their prov: superclasses, so domains/ranges
    render as the most specific class."""
    pr_set = {t for t in types if _in(PR, t)}
    return pr_set if pr_set else set(types)


def _datatype_range(objs) -> URIRef:
    dts = {(o.datatype or XSD.string) for o in objs}
    return dts.pop() if len(dts) == 1 else RDFS.Literal


def build_ontology(data_graph: Graph) -> Graph:
    o = Graph()
    o.bind("owl", OWL)
    o.bind("rdfs", RDFS)
    o.bind("pr", PR)
    o.bind("prov", PROV)
    o.bind("xsd", XSD)
    o.add((ONT, RDF.type, OWL.Ontology))
    o.add((ONT, RDFS.label, Literal("ProvRAG ontology")))
    o.add((ONT, RDFS.comment, Literal(
        "Generated deterministically from the restatement data graph; declares "
        "pr: terms and situates the prov: terms actually used.")))

    pr_classes = sorted({t for _, _, t in data_graph.triples((None, RDF.type, None))
                         if _in(PR, t)}, key=str)
    prov_classes = sorted({t for _, _, t in data_graph.triples((None, RDF.type, None))
                           if _in(PROV, t)}, key=str)

    # prov: classes used -> situate so superclass nodes exist for WebVOWL
    for c in prov_classes:
        o.add((c, RDF.type, OWL.Class))
        o.add((c, RDFS.isDefinedBy, URIRef(str(PROV))))

    # pr: classes -> declare + inferred subClassOf
    for c in pr_classes:
        o.add((c, RDF.type, OWL.Class))
        supers = _common_types(data_graph, list(data_graph.subjects(RDF.type, c))) - {c}
        for sup in sorted(supers, key=str):
            o.add((c, RDFS.subClassOf, sup))

    # properties (pr: declared, prov: situated) — type + domain/range inferred
    for ns, situate in ((PR, False), (PROV, True)):
        props = sorted({p for _, p, _ in data_graph if _in(ns, p) and p != RDF.type}, key=str)
        for prop in props:
            pairs = list(data_graph.subject_objects(prop))
            objs = [ob for _, ob in pairs]
            is_obj = all(isinstance(ob, URIRef) for ob in objs)
            o.add((prop, RDF.type, OWL.ObjectProperty if is_obj else OWL.DatatypeProperty))
            if situate:
                o.add((prop, RDFS.isDefinedBy, URIRef(str(PROV))))
            for d in sorted(_prefer_specific(_common_types(data_graph, [s for s, _ in pairs])), key=str):
                o.add((prop, RDFS.domain, d))
            if is_obj:
                for r in sorted(_prefer_specific(_common_types(data_graph, objs)), key=str):
                    o.add((prop, RDFS.range, r))
            else:
                o.add((prop, RDFS.range, _datatype_range(objs)))
    return o


def generate(data_ttl=None, out=None):
    data_ttl = Path(data_ttl) if data_ttl else (DATA / "restatements.ttl")
    out = Path(out) if out else (DATA / "ontology" / "provrag-ontology.ttl")
    out.parent.mkdir(parents=True, exist_ok=True)
    dg = Graph().parse(str(data_ttl), format="turtle")
    onto = build_ontology(dg)
    onto.serialize(destination=str(out), format="turtle")
    return out, onto


def main() -> None:
    p = argparse.ArgumentParser(description="Derive the WebVOWL-ready ontology from the data graph.")
    p.add_argument("--ttl", default=str(DATA / "restatements.ttl"))
    p.add_argument("--out", default=str(DATA / "ontology" / "provrag-ontology.ttl"))
    args = p.parse_args()
    out, onto = generate(args.ttl, args.out)
    classes = len(set(onto.subjects(RDF.type, OWL.Class)))
    obj_p = len(set(onto.subjects(RDF.type, OWL.ObjectProperty)))
    dt_p = len(set(onto.subjects(RDF.type, OWL.DatatypeProperty)))
    print(f"wrote {out}\n  classes: {classes}, object properties: {obj_p}, datatype properties: {dt_p}")


if __name__ == "__main__":
    main()
