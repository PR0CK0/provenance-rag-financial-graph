# provrag — provenance corpus toolkit

Real **SEC restatement lineage** rendered as **PROV-O**, with lossless **CSV ↔ TTL**
conversion and a small graph-visualization demo. Built for the *Provenance-Based RAG*
experiment: the provenance is real SEC data (not synthetic), and the same facts are
expressed as both a spreadsheet and a knowledge graph — so the experimental variable
is **provenance content, not file format**.

## What a "restatement" gives us for free
The same fiscal figure (e.g. Apple FY2008 net income) is reported in an original
filing, then **revised** in a later amended filing. That value-change-across-filings,
with timestamps and the filing identities, **is** PROV-O lineage — no invention:

| | value | filing | filed |
|---|---|---|---|
| original | \$4.834B | 10-K  `…214859` | 2009-10-27 |
| restated | \$6.119B | 10-K/A `…012091` | 2010-01-25 |

## Setup (no conda; stdlib venv)
```bash
python bootstrap.py            # makes .venv, installs, writes a frozen requirements.txt
source .venv/bin/activate      # Windows: .venv\Scripts\activate
```

## Run
```bash
python -m provrag.discover                # PATH A: find amenders via EDGAR full-text search, then extract
#   ... or, for a fixed hand-picked set of issuers:
python -m provrag.extract                 # SEC EDGAR -> data/restatements.csv (+ raw/, manifest.json)
python -m provrag.enrich                  # add connectors: SIC industry + auditor (scraped from latest 10-K)
python -m provrag.convert to-ttl          # CSV -> data/restatements.ttl
python -m provrag.convert to-csv          # TTL -> CSV (round-trip check)
python -m provrag.explore                 # -> web/explore.html (offline interactive "baby GraphDB")
python -m provrag.ontology                # -> data/ontology/provrag-ontology.ttl (the T-Box, WebVOWL-ready)
```
`restatements.ttl` loads directly into GraphDB / any triplestore.

### Viewing the graph
| To see… | Use | File |
|---|---|---|
| the **data**, piece by piece | open the explorer — offline, no server. ←/→ step one restatement subgraph at a time; click a node to fan out its neighbours; drag/scroll to pan/zoom | `web/explore.html` |
| the **data**, in a triplestore | GraphDB / any RDF store | `data/restatements.ttl` |
| the **model** (classes + properties, VOWL) | **WebVOWL** (upload the ontology) | `data/ontology/provrag-ontology.ttl` |

The explorer is a single page using vendored vis-network (in `web/`), so it works
with no internet and no GraphDB. WebVOWL renders the *ontology* (T-Box), not instances — so upload `provrag-ontology.ttl`,
not `restatements.ttl`. That ontology is **derived from the data, not hand-written**:
`ontology.py` introspects the instance graph and emits only the classes/properties
actually used, with domains, ranges, and `subClassOf` links to PROV-O *inferred* from
real triples. Output is byte-deterministic (sorted, no timestamps).

### Corpus scale (path A — recommended)
A blind seed list is thin: restatements are rare (~5–10% of firms), so 12 hand-picked
issuers yield only ~2 real revision events. `discover.py` instead queries EDGAR
full-text search for **amended reports (10-K/A, 10-Q/A) mentioning "restatement"**,
collects those filers' CIKs, and feeds them to the XBRL detector — a company that
amended a report is very likely to show a value change, so the hit rate is far higher.

```bash
python -m provrag.discover --startdt 2015-01-01 --enddt 2025-12-31 --max-companies 150
```
Scope note: detection covers duration ("flow") income-statement concepts only, so
balance-sheet (instant) restatements are out of scope by construction. For full-market
coverage, the SEC bulk *Financial Statement Data Sets* can be diffed offline — noted
as future work, not required for the experiment.

## Schema (PROV-O)
```mermaid
graph LR
  RA["pr:Restatement<br/>(prov:Activity)"] -- prov:used --> F1["pr:Figure v1<br/>val 4.834B"]
  RA -- prov:generated --> F2["pr:Figure v2<br/>val 6.119B"]
  F2 -- prov:wasRevisionOf --> F1
  F1 -- prov:wasInvalidatedBy --> RA
  F1 -- prov:wasDerivedFrom --> FILE1["pr:Filing 10-K"]
  F2 -- prov:wasDerivedFrom --> FILE2["pr:Filing 10-K/A"]
  F1 -- prov:wasAttributedTo --> ORG["prov:Organization"]
  RA -- prov:wasAssociatedWith --> ORG
```
`prov:` = W3C PROV-O (validated against the real ontology, see below).
`pr:`   = our project vocabulary (`concept`, `unit`, `deltaPct`, …) — intentional, not PROV.

### Connectors (why this is a knowledge graph, not islands)
Without connectors the graph is one disconnected hub-and-spoke per company. Three
**real, sourced** shared nodes bridge them, enabling cross-company questions a flat
per-company sheet cannot answer:

| Connector (`enrich.py`) | Shared node | Source | Example question it unlocks |
|---|---|---|---|
| Industry | `pr:Industry` (per SIC) | submissions API `sic` | "Do tech-sector firms restate revenue more?" |
| Auditor | `pr:Auditor` (per PCAOB firm id) | DEI tags scraped from the latest 10-K inline XBRL (FY2021+) | "Which audit firm's clients restate most?" |
| Fiscal period | `pr:Period` (per start/end) | existing columns (no fetch) | "Which firms restated the same quarter?" |

Auditor coverage is FY2021+ (when the DEI tags became mandatory) and reflects the
company's most-recent reported auditor.

## Guarantees
- **No invented terms.** `provo.py` vendors the real W3C PROV-O (`data/ontology/prov-o.ttl`,
  live-refreshable) and a test asserts *every* `prov:` term we emit is defined there.
  SEC fields come from the live API only.
- **Reproducible.** Every fact is pinned to an immutable accession number; raw API
  responses are archived under `data/raw/`; `manifest.json` records the snapshot time
  and a sha256 per raw file. Re-running yields an identical corpus.
- **Lossless.** `csv → ttl → csv` is identity (tested) — the spreadsheet and the graph
  carry the same information.

## Hardened API access
`secclient.py`: rate-limits request starts (SEC allows ≤10/s), retries 429/5xx/network
errors with exponential backoff + jitter (honoring `Retry-After`), treats 404 as
"not reported", and fetches batches over a thread pool. The transport and sleep are
injectable, so the retry logic is fully unit-tested offline.

> Why not asyncio? EDGAR's 10 req/s ceiling is the bottleneck, so async would add a
> dependency for zero throughput gain over a rate-limited thread pool.

## Tests
```bash
pytest                  # offline: unit + integration + smoke (+ coverage)
pytest --run-network    # also runs live SEC / W3C end-to-end checks
```
Layout: `test_schema` (unit) · `test_secclient` (retry/backoff, mocked) ·
`test_convert` (round-trip) · `test_extract` (detection on a recorded payload) ·
`test_provo` (no-invented-terms contract) · `test_visualize` (smoke) ·
`test_e2e` (live, network-gated).
