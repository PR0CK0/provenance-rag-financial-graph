# AGENTS.md

Provenance-based RAG: real SEC restatement lineage as PROV-O, lossless CSV↔TTL.

## Rules
- **Do not write PROV-O or SEC terms; pull from source and verify.** PROV-O via `provo.py` (vendored + live-refreshable, validated); SEC fields via the live API only.
- Real data only. No synthetic provenance in the core corpus.
- TDD: failing test first. Round-trip identity (csv→ttl→csv) stays green.
- `prov:` = W3C, validated. `pr:` = our namespace, intentional. Never invent a `prov:` term.
- Reproducible: pin every fact to its accession; archive raw; manifest with sha256.
- Stdlib + pinned deps only (rdflib, pyvis, matplotlib). No conda. `python bootstrap.py`.
