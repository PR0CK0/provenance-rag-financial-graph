# provrag — provenance corpus toolkit

Real **SEC restatement lineage** rendered as **PROV-O**, with lossless **CSV ↔ TTL**
conversion and an offline interactive graph explorer. Built for the *Provenance-Based RAG*
experiment: the provenance is real SEC data (not synthetic), and the same facts are
expressed as both a spreadsheet and a knowledge graph — so the experimental variable
is **provenance content, not file format**.

## What's in the corpus

A knowledge graph of **real financial restatements by US public companies**, pulled live
from SEC EDGAR. Every node and value is sourced from a filing — nothing is invented.

**It contains:**

| Thing | What it is |
|---|---|
| Companies | US public issuers that amended a report (`prov:Organization`) |
| Restatement events | a figure corrected across two filings (`pr:Restatement`) |
| Figures | the actual reported dollar (or per-share) values, original and restated (`pr:Figure`) |
| Filings | the source documents — original 10-K/10-Q and the amended 10-K/A · 10-Q/A (`pr:Filing`) |
| Periods | the fiscal quarter/year each figure covers (`pr:Period`) |
| Auditors | the audit firm behind the filing, by PCAOB id (`pr:Auditor`) |
| Industries | the company's SIC sector (`pr:Industry`) |

**Coverage:** seven income-statement line items — `NetIncomeLoss`, `Revenues`,
`RevenueFromContractWithCustomerExcludingAssessedTax`, `OperatingIncomeLoss`, `GrossProfit`,
`CostOfGoodsAndServicesSold`, `EarningsPerShareDiluted` — over fiscal periods in the XBRL era
(~2009 onward).

**Scale (current corpus):** ~260 companies · ~686 revision events · 4,171 figure-level rows ·
~160k triples · 67 audit firms · 132 industries (exact counts in `data/manifest.json`). The
interactive explorer (`web/explore.html`) is regenerated from the TTL with
`python -m provrag.explore --no-assets`; it is not committed (it is a ~20 MB build artifact).

**Deliberately *not* included** (so expectations are set): balance-sheet/instant concepts
(assets, liabilities), pre-2009 restatements (no XBRL), non-US filers, and restatements that
don't change a numeric value. Auditor data covers FY2021+ (when the tag became mandatory).

## What is a restatement?

When a public company files its financials with the SEC (a **10-K** annual or **10-Q**
quarterly report) and later discovers an error, it files an **amended** report — a
**10-K/A** or **10-Q/A** — that *restates* the affected numbers. The original figure is
not deleted; both versions stay on the public record, each tied to its own filing, its
own filing date, and the officers/auditor behind it.

That is provenance, for free and for real. The *same* fiscal fact (e.g. Apple FY2008 net
income) now has a documented lineage: an original value, a corrected value, who reported
each, when, and in which document — exactly PROV-O's `wasRevisionOf` / `generatedAtTime` /
`wasAttributedTo`. Nothing is synthesized:

| | value | filing | filed |
|---|---|---|---|
| original | \$4.834B | 10-K  `…214859` | 2009-10-27 |
| restated | \$6.119B | 10-K/A `…012091` | 2010-01-25 |

We detect a restatement mechanically: the **same concept + same fiscal period** reported
with a **different value across two filings**. The earlier value is superseded by the later.

## The graph: babygraphs and how they interconnect

**One restatement event = one "babygraph"** — a small, self-contained subgraph (this is
exactly what the explorer steps through with ←/→). Its anatomy:

| Node (color) | What it is | Key edges |
|---|---|---|
| 🔴 `pr:Restatement` | the correction event (a `prov:Activity`) | `prov:used` → original figure · `prov:generated` → restated figure · `prov:wasAssociatedWith` → company |
| 🟢 `pr:Figure` ×2 | the original and restated values | restated `prov:wasRevisionOf` original · original `prov:wasInvalidatedBy` the restatement |
| 🔵 `pr:Filing` ×2 | the 10-K and the 10-K/A documents | each figure `prov:wasDerivedFrom` its filing |
| 🟣 Company | the issuer (`prov:Organization`) | each figure `prov:wasAttributedTo` it |
| 🟠 `pr:Period` | the fiscal period | each figure `pr:duringPeriod` it |

So a single babygraph reads: *"this restatement **used** the original \$4.834B figure (derived
from the 10-K) and **generated** the restated \$6.119B figure (derived from the 10-K/A); the
restated value **is a revision of** the original, which was **invalidated by** the restatement;
both are **attributed to** Apple and fall **during** FY2008."*

**How babygraphs interconnect into one knowledge graph.** On their own, each company's events
would be an isolated island. Three shared "connector" nodes bridge them — and these are what
the explorer walks when you click a hub:

| Shared node (color) | Bridges… | Via |
|---|---|---|
| 🟣 Company | all restatements of the *same* issuer | `wasAttributedTo` / `wasAssociatedWith` |
| 🩷 `pr:Auditor` | *different* companies sharing an audit firm (keyed by PCAOB id) | `pr:auditedBy` |
| 🩵 `pr:Industry` | companies in the *same* SIC sector | `pr:hasIndustry` |
| 🟠 `pr:Period` | companies restating the *same* fiscal period | `pr:duringPeriod` |

With these, the corpus collapses from one-island-per-company into a few large connected
components (most companies reachable from each other). That connectivity is the point: it makes
cross-company questions — *"which audit firm's clients restate most?"*, *"do firms in this sector
restate revenue more?"* — answerable as graph traversals, which a flat per-company spreadsheet
cannot do. In the explorer, click a 🩷 auditor or 🩵 industry hub to fan out to the other
companies it connects.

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

## Experiment: provenance-present vs provenance-absent

This corpus is one arm of a controlled comparison. `baseline.py` renders the **same facts**
two ways, and the only variable is whether the lineage is present:

Both corpora have the **same granularity** — one chunk per `(company, concept, period)`:

| Corpus | Built by | Each chunk contains |
|---|---|---|
| provenance-PRESENT | `verbalize_prov` | current value **+** lineage (original value, restatement history, auditor) — a **superset** of the baseline chunk |
| provenance-ABSENT (baseline) | `verbalize_baseline` | current value only. Original value, "was restated", who/when: **gone** |

`trial.py` runs a self-contained **retrieval trial** — the same pure-Python BM25 retriever over
both corpora, with questions auto-generated from the data (so gold answers are known, not judged),
in three strata:

- `CURR-OK` — answerable from current state ("what is Apple's FY2008 net income?")
- `REQ-PROV-original` — needs lineage ("what was it *originally*, before restatement?")
- `REQ-PROV-auditor` — needs a connector ("which firm audited that restatement?")

```bash
python -m provrag.baseline    # -> data/baseline_currentstate.csv + both verbalized corpora
python -m provrag.trial       # retrieval trial (NO LLM needed)
python -m provrag.trial --generate --model ministral-3:3b   # + optional local-Ollama generation
```

**Core metric (no LLM): answer-coverage@k** — is the gold answer even *present* in the retrieved
context? Measured on the full corpus (200/stratum, k=5):

| stratum | prov | baseline |
|---|---|---|
| CURR-OK | 0.97 | **0.95** — parity (the placebo) |
| REQ-PROV-original | 0.93 | **0.01** |
| REQ-PROV-auditor | 1.00 | **0.00** |

**Read:** prov ≈ baseline on factual questions; prov ≫ baseline on lineage questions. The baseline
isn't merely *worse* — its corpus doesn't contain the lineage, so it is **information-theoretically
incapable** of answering `REQ-PROV`. That interaction (parity on factual, gap on lineage) is the result.

**Optional generation** (`--generate`, local Ollama or any LLM) confirms it end-to-end with both a
small 3B model and Claude Haiku: the **baseline scores 0% on both lineage strata** even with a real LLM
— when forced it answers `unknown` or silently returns the *current* value when asked for the *original*.
Provenance, being a superset, holds parity-or-better on factual questions too. Generation exact-match is
noisier than retrieval (small samples, number formatting), so the no-LLM retrieval metric above is the
reproducible headline. **Full deep-dive — BM25 mechanics, why it proves the thesis, the corpus-design
lesson, and the small-vs-large numbers — is in [`docs/EXPERIMENT.md`](docs/EXPERIMENT.md).**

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
