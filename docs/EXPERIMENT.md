# The experiment, in depth

Does provenance-RAG answer questions that non-provenance RAG cannot? This is the
controlled test, the proof, and the honest caveats. Reproduce with
`python -m provrag.trial` (retrieval, no LLM) and `--generate` (local Ollama).

## 1. Two corpora, one variable

The same facts are verbalized into NL chunks at the **same granularity** — one
chunk per `(company, concept, period)` — differing only in whether lineage is present:

```
baseline (provenance-ABSENT):
  "A. H. Belo Corp NetIncomeLoss for fiscal FY 2018 (period ending 2018-12-31):
   current value -19637000 USD."

provenance-PRESENT (a superset of the above):
  "A. H. Belo Corp NetIncomeLoss for fiscal FY 2018 (period ending 2018-12-31):
   current value -19637000 USD. Originally reported as 151000 in a 10-K filed
   2019-03-14; restated 1 time(s) to -19637000; latest restatement in a 10-K/A
   filed 2020-03-18. Audited by Grant Thornton LLP."
```

Both can answer "what is the current value?" (it's in both, labeled). Only the
provenance chunk can answer "what was it *originally*?" or "who audited it?".

> **Design note (a real lesson).** The first version made the provenance corpus
> *one chunk per revision event* — which **replaced** the current-state view instead
> of extending it. That handicapped factual questions: the current value was buried
> among revision chunks, retrieval sometimes surfaced a *superseded* value, and the
> model faithfully returned a stale number. The fix: make provenance a **superset** —
> one chunk per fact, stating the current value **and** its lineage. Provenance should
> *augment* the current state, not replace it. This restored factual parity while
> keeping the lineage advantage (see §5).

## 2. How BM25 retrieval works (and why the choice matters)

Each chunk is a "document". A question is the query. Both are **tokenized** into
lowercased alphanumeric tokens (numbers and decimals kept: `netincomeloss`, `2018`,
`-19637000`). BM25 scores every chunk *c* against query *q* by summing over the
query's terms *t*:

```
score(q, c) = Σ_t  IDF(t) · [ tf(t,c)·(k1+1) ] / [ tf(t,c) + k1·(1 − b + b·|c|/avgdl) ]
```

Three forces, each doing a job:

| Term | Meaning | Effect |
|---|---|---|
| `tf(t,c)` | how often term *t* appears in chunk *c* | more overlap → higher score |
| `IDF(t)` | inverse document frequency — `log` of how *rare* *t* is across the corpus | a specific company name or fiscal year (rare) outweighs `reported`/`fiscal` (everywhere) |
| `b·|c|/avgdl` | length normalization | long chunks don't win just for being long |

For *"What did A. H. Belo originally report for NetIncomeLoss for fiscal FY 2018?"*,
the **rare** tokens (`belo`, `netincomeloss`, `2018`) pin the one matching fact-chunk
to the top; common tokens contribute almost nothing (high document frequency → near-zero
IDF). The **same retriever, same `k1`/`b`, same `k`** runs over **both** corpora — so
retrieval quality is held constant and the only thing that varies is corpus content.

## 3. Why this proves the idea

**Metric — answer-coverage@k:** is the gold answer present in the top-*k* retrieved
chunks? This is *retrieval answer-recall*; it isolates the corpus from the generator
(no LLM, no judge, deterministic).

The decisive point: **for REQ-PROV questions, the gold answer is not in the baseline
corpus at all** — we dropped the original value and the auditor when we built the
current-state view. So baseline coverage ≈ 0 *by construction of the representation*,
not by any weakness of the retriever. No retriever — BM25, dense embeddings, a perfect
oracle — can retrieve information that isn't present.

The **control** seals it: CURR-OK answers *are* in both corpora, so both retrieve them
and **tie** (0.97 vs 0.95). That parity proves the lineage gap isn't "the provenance
corpus is simply bigger/better" — on questions both can answer, they're equal. The gap
appears **only** where the baseline lacks the information. That interaction — *tie on
factual, chasm on lineage* — is the proof.

And BM25 makes the proof *stronger*, not weaker: it's a transparent lexical retriever,
if anything **generous to the baseline** (exact term overlap). The baseline still scores
~0 on lineage. A fancier retriever cannot rescue it, because the information is absent.
So the result is a property of the **data representation**, not retrieval cleverness —
which is exactly the thesis: *provenance content, not retrieval tricks.*

## 4. Results — retrieval (the headline, no LLM)

`python -m provrag.trial -k 5 --cap-per 200` over the full corpus (260 companies):

| stratum | prov | baseline | |
|---|---|---|---|
| CURR-OK (factual) | 0.965 | 0.95 | parity — the control |
| REQ-PROV-original (lineage) | 0.93 | **0.01** | baseline can't |
| REQ-PROV-auditor (connector) | 1.00 | **0.00** | baseline can't |

## 5. Results — generation (optional, illustrative)

Same retrieved context fed to an LLM to generate an answer, scored by exact value/name
match. A **small local model** (`ministral-3:3b` via Ollama) and a **larger model**
(Claude Haiku) — prov / baseline:

| stratum | retrieval | gen — 3B local | gen — Haiku |
|---|---|---|---|
| CURR-OK | 0.97 / 0.95 | 0.80 / 0.65 | 0.67 / 0.67 |
| REQ-PROV-original | 0.93 / 0.01 | 0.65 / **0.0** | 0.67 / **0.0** |
| REQ-PROV-auditor | 1.0 / 0.0 | 1.0 / **0.0** | 1.0 / **0.0** |

**What's robust:** every model, and retrieval itself, gives the **baseline 0% on lineage**.
When forced, the baseline LLM either answers `unknown` (honest) or returns the *current*
value when asked for the *original* — a silent wrong answer. Provenance answers lineage
(0.65–1.0).

**What's noisy (reported honestly):** generation exact-match is sample- and
format-sensitive. Haiku is **not** cleanly "better" than the 3B model here — exact-match
penalizes its fuller phrasing and rounding, and n is small (12–20/stratum). The 3B model
also makes raw formatting errors (once emitting `-103,536,050` for `-10353605` — a stray
zero). Treat the generation columns as a sanity check; the **retrieval metric (§4) is the
reproducible headline**. A production embedding retriever and an LLM-judge — the
colleague's RAG remit — would tighten the generation numbers.

## 6. What this claims, and what it doesn't

**Claims.** A provenance-absent corpus is *information-theoretically incapable* of
answering lineage/trust/recency/attribution questions — the answer isn't there, so no
retriever or model can surface it. Provenance, as a superset of the current state, answers
both factual and lineage questions. The discriminating result is the interaction (parity
on factual, chasm on lineage), shown without any LLM.

**Doesn't claim.** That provenance is free for the *generator* (a richer chunk asks the
model to pick the right labeled value), that BM25 is the production retriever, or that a
bigger model monotonically wins on exact-match at this sample size. Those are tuning and
scale questions for the full RAG eval.

## Reproduce

```bash
python -m provrag.baseline                                   # build both corpora
python -m provrag.trial -k 5 --cap-per 200                   # retrieval (no LLM) -> data/trial_results.json
python -m provrag.trial --generate --model ministral-3:3b    # + local Ollama generation
```
Saved runs: `data/trial_results.json` (retrieval), `data/trial_generation.json`
(3B local), `data/trial_haiku.json` (Claude Haiku).
