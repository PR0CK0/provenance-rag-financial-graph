"""Unit + smoke: the offline graph explorer builds correct elements and HTML."""
import json

from provrag.convert import rows_to_graph
from provrag import explore


def test_elements_have_typed_nodes_and_seeds(sample_rows):
    el = explore.build_elements(rows_to_graph(sample_rows))
    assert el["nodes"] and el["edges"] and el["seeds"]
    labels = " ".join(n["label"] for n in el["nodes"])
    assert "restatement" in labels.lower()          # restatement node present
    # every edge connects two real nodes
    ids = {n["id"] for n in el["nodes"]}
    assert all(e["from"] in ids and e["to"] in ids for e in el["edges"])
    # seeds are restatement nodes (the babygraph entry points)
    assert all(s in ids for s in el["seeds"])


def test_render_inlines_data_and_refs_local_vis(tmp_path, sample_rows):
    ttl = tmp_path / "g.ttl"
    rows_to_graph(sample_rows).serialize(destination=str(ttl), format="turtle")
    out = explore.render(ttl, tmp_path / "explore.html")
    html = out.read_text()
    assert './vis-network.min.js' in html            # references local vendored asset
    assert '/*DATA*/' not in html                     # data placeholder was filled
    # the inlined JSON is parseable and non-trivial
    blob = html.split("const DATA = ", 1)[1].split(";\n", 1)[0]
    data = json.loads(blob)
    assert len(data["nodes"]) > 3 and data["seeds"]
