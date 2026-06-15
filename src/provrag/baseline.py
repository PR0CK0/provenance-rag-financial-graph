"""Build the two experimental corpora from the SAME facts, at the SAME
granularity: one chunk per (company, concept, period).

  * provenance-ABSENT (baseline) : the chunk states ONLY the current value — the
    view a normal database/RAG holds. Original value, that it was restated,
    who/when/which filing: gone.
  * provenance-PRESENT : the SAME chunk plus the lineage — current value, the
    original value, the restatement history, and the auditor, all labeled.

Same number of chunks, same retriever downstream; the only variable is whether
the chunk carries lineage. Both can answer CURR-OK (the current value is in both,
labeled); only the provenance chunk can answer REQ-PROV (original / auditor /
"was it restated"). Keeping the granularity identical avoids the trap of dumping
extra chunks into one index, which just crowds out the relevant one.
"""
from __future__ import annotations

import argparse
import csv
from collections import defaultdict

from .convert import read_csv
from .schema import DATA


def _group_key(r):
    return (r["cik"], r["concept"], r["period_start"], r["period_end"])


def facts(rows):
    """Collapse revision events into one record per (company, concept, period),
    carrying the current value, the original value, and the history."""
    groups = defaultdict(list)
    for r in rows:
        groups[_group_key(r)].append(r)
    out = []
    for rs in groups.values():
        latest = max(rs, key=lambda x: x["restated_filed"])     # newest reported value
        first = min(rs, key=lambda x: x["original_filed"])      # earliest original
        restated_vals = [r["restated_val"] for r in sorted(rs, key=lambda x: x["restated_filed"])]
        out.append({
            "cik": latest["cik"], "company": latest["company"], "concept": latest["concept"],
            "unit": latest["unit"], "period_start": latest["period_start"],
            "period_end": latest["period_end"], "fp": latest["fp"], "fy": latest["fy"],
            "current_val": latest["restated_val"], "original_val": first["original_val"],
            "first_form": first["original_form"], "first_filed": first["original_filed"],
            "latest_form": latest["restated_form"], "latest_filed": latest["restated_filed"],
            "n_restatements": len(rs), "restated_vals": restated_vals,
            "auditor": latest["auditor_name"],
        })
    out.sort(key=lambda x: (x["company"], x["concept"], x["period_end"]))
    return out


def verbalize_baseline(f) -> str:
    return (f"{f['company']} {f['concept']} for fiscal {f['fp']} {f['fy']} "
            f"(period ending {f['period_end']}): current value {f['current_val']} {f['unit']}.")


def verbalize_prov(f) -> str:
    # State only the current and original values (the only two ever queried);
    # listing every intermediate restated value just invites the generator to
    # return a superseded one on multiply-restated facts.
    s = (f"{f['company']} {f['concept']} for fiscal {f['fp']} {f['fy']} "
         f"(period ending {f['period_end']}): current value {f['current_val']} {f['unit']}. "
         f"Originally reported as {f['original_val']} in a {f['first_form']} filed {f['first_filed']}; "
         f"restated {f['n_restatements']} time(s); latest in a {f['latest_form']} filed {f['latest_filed']}.")
    if f["auditor"]:
        s += f" Audited by {f['auditor']}."
    return s


def build_corpora(rows):
    fs = facts(rows)
    base = [verbalize_baseline(f) for f in fs]
    prov = [verbalize_prov(f) for f in fs]
    return prov, base, fs


def run(csv_path=None):
    csv_path = csv_path or (DATA / "restatements.csv")
    rows = read_csv(csv_path)
    prov, base, fs = build_corpora(rows)
    cols = ["cik", "company", "concept", "unit", "period_start", "period_end", "fp", "fy", "current_val"]
    with open(DATA / "baseline_currentstate.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(fs)
    (DATA / "corpus_prov.txt").write_text("\n".join(prov))
    (DATA / "corpus_baseline.txt").write_text("\n".join(base))
    return fs, prov, base


def main() -> None:
    argparse.ArgumentParser(description="Render baseline (provenance-absent) + provenance corpora (one chunk per fact).").parse_args()
    fs, prov, base = run()
    print(f"facts (one chunk each)      : {len(fs)}")
    print(f"provenance corpus chunks    : {len(prov)} -> data/corpus_prov.txt")
    print(f"baseline corpus chunks      : {len(base)} -> data/corpus_baseline.txt")


if __name__ == "__main__":
    main()
