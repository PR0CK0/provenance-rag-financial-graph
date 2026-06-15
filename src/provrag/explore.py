"""A 'baby GraphDB' in a single offline HTML file: physics layout, drag nodes,
zoom, click a node to fan out its neighbours, and ←/→ to step through one
restatement subgraph ('babygraph') at a time.

Renders the full instance graph as inlined JSON; the JS reveals it incrementally
so you explore in pieces instead of a hairball. Uses vis-network (vendored once
into web/, referenced locally so the page works with no internet and no server).
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from urllib.request import Request, urlopen

from rdflib import Graph, URIRef
from rdflib.namespace import RDF, RDFS

from .schema import (
    Auditor, DATA, Figure, Filing, Industry, PR, PROV, Period, PROJECT_ROOT, Restatement,
)

WEB = PROJECT_ROOT / "web"
VIS_VERSION = "9.1.9"
VIS_JS_URL = f"https://unpkg.com/vis-network@{VIS_VERSION}/standalone/umd/vis-network.min.js"
VIS_CSS_URL = f"https://unpkg.com/vis-network@{VIS_VERSION}/styles/vis-network.css"

# node type -> (color, legend label). Order = type-resolution priority.
TYPE_STYLE = [
    (Restatement, "#ef5350", "Restatement"),
    (Auditor, "#ec407a", "Auditor"),
    (Filing, "#42a5f5", "Filing"),
    (Figure, "#66bb6a", "Figure"),
    (Period, "#ffa726", "Period"),
    (Industry, "#26a69a", "Industry"),
    (PROV.Organization, "#7e57c2", "Company"),
]
EDGE_LABELS = {
    PROV.used: "used", PROV.generated: "generated", PROV.wasRevisionOf: "wasRevisionOf",
    PROV.wasDerivedFrom: "wasDerivedFrom", PROV.wasAttributedTo: "wasAttributedTo",
    PROV.wasInvalidatedBy: "wasInvalidatedBy", PROV.wasAssociatedWith: "wasAssociatedWith",
    PR.duringPeriod: "duringPeriod", PR.hasIndustry: "hasIndustry", PR.auditedBy: "auditedBy",
}


def _node_type(types: set):
    for cls, color, label in TYPE_STYLE:
        if cls in types:
            return cls, color, label
    return None, None, None


def _label(g, node, cls):
    if cls == PROV.Organization:
        return str(g.value(node, RDFS.label) or "company")
    if cls == Auditor:
        return str(g.value(node, RDFS.label) or "auditor")
    if cls == Filing:
        return f"{g.value(node, PR.form)}\n{g.value(node, PR.accession)}"
    if cls == Figure:
        return f"{g.value(node, PR.concept)}\n{g.value(node, PR.periodEnd)} = {g.value(node, RDF.value)}"
    if cls == Restatement:
        return f"restatement\nΔ {g.value(node, PR.deltaPct)}%"
    if cls == Period:
        return f"{g.value(node, PR.periodStart)}→{g.value(node, PR.periodEnd)}"
    if cls == Industry:
        return str(g.value(node, RDFS.label) or "industry")
    return str(node)


def _title(g, node):
    parts = []
    for p, o in sorted(g.predicate_objects(node), key=lambda x: str(x[0])):
        local = str(p).split("#")[-1].split("/")[-1]
        parts.append(f"{local}: {o}")
    return " | ".join(parts)


def build_elements(g: Graph) -> dict:
    # gather typed individuals we want as nodes
    node_ids = set()
    for cls, _, _ in TYPE_STYLE:
        node_ids |= set(g.subjects(RDF.type, cls))

    nodes, styled = [], {}
    for n in sorted(node_ids, key=str):
        cls, color, _ = _node_type(set(g.objects(n, RDF.type)))
        if cls is None:
            continue
        styled[n] = True
        nodes.append({"id": str(n), "label": _label(g, n, cls),
                      "color": color, "title": _title(g, n)})

    edges = []
    for i, (s, p, o) in enumerate(g):
        if p in EDGE_LABELS and s in styled and o in styled:
            edges.append({"id": f"e{i}", "from": str(s), "to": str(o), "label": EDGE_LABELS[p]})

    seeds = [str(s) for s in sorted(g.subjects(RDF.type, Restatement), key=str)]
    deg = {}
    for e in edges:
        deg[e["from"]] = deg.get(e["from"], 0) + 1
        deg[e["to"]] = deg.get(e["to"], 0) + 1
    return {"nodes": nodes, "edges": edges, "seeds": seeds, "deg": deg}


def ensure_assets() -> tuple:
    WEB.mkdir(exist_ok=True)
    js, css = WEB / "vis-network.min.js", WEB / "vis-network.css"
    if not js.exists():
        js.write_bytes(_download(VIS_JS_URL))
    if not css.exists():
        try:
            css.write_bytes(_download(VIS_CSS_URL))
        except Exception:
            css.write_text("")
    return js, css


def _download(url: str) -> bytes:
    with urlopen(Request(url, headers={"User-Agent": "provrag-explore"}), timeout=60) as r:
        return r.read()


def render(ttl=None, out=None) -> Path:
    ttl = Path(ttl) if ttl else (DATA / "restatements.ttl")
    out = Path(out) if out else (WEB / "explore.html")
    out.parent.mkdir(parents=True, exist_ok=True)
    g = Graph().parse(str(ttl), format="turtle")
    data = build_elements(g)
    legend = "".join(
        f'<span class="dot" style="background:{c}"></span>{lbl} '
        for _, c, lbl in TYPE_STYLE)
    html = _TEMPLATE.replace("/*DATA*/", json.dumps(data)).replace("<!--LEGEND-->", legend)
    out.write_text(html, encoding="utf-8")
    return out


def main() -> None:
    p = argparse.ArgumentParser(description="Render the offline interactive graph explorer.")
    p.add_argument("--ttl", default=str(DATA / "restatements.ttl"))
    p.add_argument("--out", default=str(WEB / "explore.html"))
    p.add_argument("--no-assets", action="store_true", help="skip downloading vis-network")
    args = p.parse_args()
    if not args.no_assets:
        ensure_assets()
    out = render(args.ttl, args.out)
    print(f"wrote {out}\n  open it in a browser (offline). ←/→ step babygraphs, click a node to expand.")


_TEMPLATE = r"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>ProvRAG graph explorer</title>
<link rel="stylesheet" href="./vis-network.css">
<script src="./vis-network.min.js"></script>
<style>
  body{margin:0;font-family:system-ui,sans-serif}
  #bar{padding:8px 12px;background:#263238;color:#eee;display:flex;gap:12px;align-items:center;flex-wrap:wrap}
  #bar button{background:#37474f;color:#eee;border:1px solid #546e7a;border-radius:4px;padding:4px 10px;cursor:pointer}
  #bar input{padding:4px 8px;border-radius:4px;border:1px solid #546e7a;background:#eceff1}
  #net{width:100vw;height:calc(100vh - 84px);background:#fafafa}
  #legend{padding:6px 12px;font-size:13px;background:#eceff1}
  .dot{display:inline-block;width:11px;height:11px;border-radius:50%;margin:0 4px 0 10px;vertical-align:middle}
  #counter{font-size:13px;opacity:.85}
</style></head>
<body>
<div id="bar">
  <button onclick="step(-1)">◀ prev</button>
  <button onclick="step(1)">next ▶</button>
  <span id="counter"></span>
  <input id="search" placeholder="search label… (Enter)" onkeydown="if(event.key==='Enter')doSearch()">
  <button onclick="physics()">toggle physics</button>
  <button onclick="net.fit()">fit</button>
  <span style="opacity:.7">click a node to fan out · drag to pan · scroll to zoom · ←/→ babygraphs</span>
</div>
<div id="legend"><!--LEGEND--></div>
<div id="net"></div>
<script>
const DATA = /*DATA*/;
const ALL = {}; DATA.nodes.forEach(n => ALL[n.id] = n);
const DEG = DATA.deg || {};
const INC = {};                                  // node -> incident edge objects
DATA.edges.forEach(e => {(INC[e.from]=INC[e.from]||[]).push(e);(INC[e.to]=INC[e.to]||[]).push(e);});
const nodes = new vis.DataSet(), edges = new vis.DataSet();
const net = new vis.Network(document.getElementById('net'), {nodes, edges}, {
  nodes:{shape:'dot',size:16,font:{size:12,multi:false}},
  edges:{arrows:'to',font:{size:10,align:'middle'},color:{color:'#90a4ae'},smooth:{type:'dynamic'}},
  physics:{barnesHut:{gravitationalConstant:-8000,springLength:130},stabilization:{iterations:120}},
  interaction:{hover:true,dragView:true,zoomView:true,keyboard:false,tooltipDelay:120}
});
let seedIdx = 0, physicsOn = true;
const HUB = 10;        // don't auto-traverse THROUGH nodes with more edges than this (company/period/auditor)
const BUDGET = 30;     // max nodes in a babygraph
const MAX_FAN = 40;    // max neighbours revealed per click (a serial-restater company has hundreds)
function showNode(id){ if(ALL[id] && !nodes.get(id)) nodes.add(ALL[id]); }
function showEdge(e){ if(!edges.get(e.id)) edges.add(e); }
function fan(id, cap){                             // reveal up to `cap` neighbours of id (no recursion)
  let n = 0;
  for(const e of (INC[id]||[])){ if(n>=cap) break; const o = e.from===id?e.to:e.from; showNode(o); showEdge(e); n++; }
}
function babygraph(seed){                          // BFS, but stop AT hubs (don't fan them) and cap size
  nodes.clear(); edges.clear(); showNode(seed);
  const q = [[seed, 2]], seen = new Set([seed]);
  while(q.length && nodes.length < BUDGET){
    const [id, d] = q.shift(); if(d <= 0) continue;
    for(const e of (INC[id]||[])){
      const o = e.from===id ? e.to : e.from;
      showNode(o); showEdge(e);
      if(!seen.has(o)){ seen.add(o); if((DEG[o]||0) <= HUB) q.push([o, d-1]); }  // hubs shown, not traversed
      if(nodes.length >= BUDGET) break;
    }
  }
}
function step(d){
  if(!DATA.seeds.length) return;
  seedIdx = (seedIdx + d + DATA.seeds.length) % DATA.seeds.length;
  babygraph(DATA.seeds[seedIdx]);
  document.getElementById('counter').textContent =
    `babygraph ${seedIdx+1} / ${DATA.seeds.length}`;
  setTimeout(()=>net.fit({animation:true}), 80);
}
function doSearch(){
  const q = document.getElementById('search').value.toLowerCase();
  const hit = DATA.nodes.find(n => n.label.toLowerCase().includes(q));
  if(hit){ showNode(hit.id); fan(hit.id, MAX_FAN); net.selectNodes([hit.id]); net.focus(hit.id,{scale:1.1,animation:true}); }
}
function physics(){ physicsOn=!physicsOn; net.setOptions({physics:{enabled:physicsOn}}); }
net.on('click', p => { if(p.nodes.length) fan(p.nodes[0], MAX_FAN); });   // bounded fan-out on click
window.addEventListener('keydown', e => {
  if(e.target.tagName==='INPUT') return;
  if(e.key==='ArrowRight') step(1);
  if(e.key==='ArrowLeft') step(-1);
});
step(0);
</script>
</body></html>
"""


if __name__ == "__main__":
    main()
