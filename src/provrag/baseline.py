"""Build the two experimental corpora from the SAME facts.

  * provenance-PRESENT : one NL chunk per restatement event, carrying the lineage
    (original value, restated value, both filings/dates, the auditor).
  * provenance-ABSENT (baseline) : the current-state view a normal database/RAG
    would hold — one chunk per (company, concept, period) with ONLY the latest
    value. The original value, the fact that it was restated, who/when/which
    filing — all gone.

Same underlying facts, same retriever downstream; the only variable is whether
the lineage is present. CURR-OK questions are answerable from both; REQ-PROV
questions are answerable only from the provenance corpus (the info isn't in the
baseline at all).
"""
from __future__ import annotations

import argparse
import csv

from .convert import read_csv
from .schema import CSV_COLUMNS, DATA


def _group_key(r):
    return (r["cik"], r["concept"], r["period_start"], r["period_end"])


def current_state(rows):
    """Latest reported value per (company, concept, period) — the baseline fact."""
    latest = {}
    for r in rows:
        k = _group_key(r)
        cur = latest.get(k)
        if cur is None or r["restated_filed"] > cur["restated_filed"]:
            latest[k] = r
    recs = []
    for r in latest.values():
        recs.append({
            "cik": r["cik"], "company": r["company"], "concept": r["concept"],
            "unit": r["unit"], "period_start": r["period_start"], "period_end": r["period_end"],
            "fp": r["fp"], "fy": r["fy"], "current_val": r["restated_val"],
        })
    recs.sort(key=lambda x: (x["company"], x["concept"], x["period_end"]))
    return recs


def verbalize_baseline(rec) -> str:
    return (f"{rec['company']} reported {rec['concept']} of {rec['current_val']} {rec['unit']} "
            f"for fiscal {rec['fp']} {rec['fy']} (period ending {rec['period_end']}).")


def verbalize_prov(r) -> str:
    s = (f"{r['company']} reported {r['concept']} for fiscal {r['fp']} {r['fy']} "
         f"(period ending {r['period_end']}): originally {r['original_val']} {r['unit']} "
         f"in a {r['original_form']} filed {r['original_filed']}, then restated to "
         f"{r['restated_val']} in a {r['restated_form']} filed {r['restated_filed']} "
         f"(change {r['abs_delta']}, {r['pct_delta']}%).")
    if r.get("auditor_name"):
        s += f" Audited by {r['auditor_name']}."
    return s


def build_corpora(rows):
    prov = [verbalize_prov(r) for r in rows]
    cur = current_state(rows)
    base = [verbalize_baseline(c) for c in cur]
    return prov, base, cur


def run(csv_path=None):
    csv_path = csv_path or (DATA / "restatements.csv")
    rows = read_csv(csv_path)
    cur = current_state(rows)
    cols = ["cik", "company", "concept", "unit", "period_start", "period_end", "fp", "fy", "current_val"]
    with open(DATA / "baseline_currentstate.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        w.writerows(cur)
    prov, base, _ = build_corpora(rows)
    (DATA / "corpus_prov.txt").write_text("\n".join(prov))
    (DATA / "corpus_baseline.txt").write_text("\n".join(base))
    return cur, prov, base


def main() -> None:
    argparse.ArgumentParser(description="Render baseline (provenance-absent) corpus + both verbalized corpora.").parse_args()
    cur, prov, base = run()
    print(f"baseline current-state rows : {len(cur)}  -> data/baseline_currentstate.csv")
    print(f"provenance corpus chunks    : {len(prov)} -> data/corpus_prov.txt")
    print(f"baseline corpus chunks      : {len(base)} -> data/corpus_baseline.txt")


if __name__ == "__main__":
    main()
