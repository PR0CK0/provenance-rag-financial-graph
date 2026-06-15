"""A self-contained retrieval trial: does provenance-present RAG answer
lineage questions that provenance-absent RAG cannot?

Same retriever (pure-Python BM25) over both corpora; questions auto-generated
from the data (so the gold answers are known, not judged). The core metric needs
NO LLM: answer-coverage@k = is the gold answer even present in the retrieved
context? The baseline literally can't cover REQ-PROV answers — the lineage isn't
in its corpus. Optionally, if a local Ollama server is running, it also generates
and scores real answers from the retrieved context.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import urllib.request
from collections import Counter, namedtuple

from .baseline import build_corpora
from .convert import read_csv
from .schema import DATA

Q = namedtuple("Q", "question answer stratum")
OLLAMA_URL = "http://localhost:11434/api/generate"


def tok(text: str):
    return re.findall(r"[a-z0-9.]+", text.lower())


class BM25:
    def __init__(self, corpus_tokens, k1=1.5, b=0.75):
        self.docs = corpus_tokens
        self.N = len(corpus_tokens)
        self.len = [len(d) for d in corpus_tokens]
        self.avgdl = (sum(self.len) / self.N) if self.N else 0.0
        self.tf = [Counter(d) for d in corpus_tokens]
        df = Counter()
        for d in corpus_tokens:
            df.update(set(d))
        self.idf = {w: math.log(1 + (self.N - n + 0.5) / (n + 0.5)) for w, n in df.items()}
        self.k1, self.b = k1, b

    def search(self, query_tokens, k=5):
        scored = []
        for i in range(self.N):
            tf, dl, s = self.tf[i], self.len[i], 0.0
            for w in query_tokens:
                f = tf.get(w)
                if f:
                    s += self.idf.get(w, 0.0) * f * (self.k1 + 1) / (
                        f + self.k1 * (1 - self.b + self.b * dl / (self.avgdl or 1)))
            scored.append((s, i))
        scored.sort(reverse=True)
        return [i for _, i in scored[:k]]


def answer_in(context: str, answer: str) -> bool:
    answer = answer.strip()
    if re.fullmatch(r"-?\d+(\.\d+)?", answer):                 # numeric: avoid sub-number matches
        norm = context.replace(",", "").replace("$", "")       # tolerate "$6,119,000,000"
        return re.search(r"(?<![\d.])" + re.escape(answer) + r"(?![\d.])", norm) is not None
    return answer.lower() in context.lower()


def generate_questions(rows, cap_per=150):
    rows = sorted(rows, key=lambda r: (r["company"], r["concept"], r["period_end"], r["restated_accn"]))
    orig, latest = {}, {}
    for r in rows:
        k = (r["cik"], r["concept"], r["period_start"], r["period_end"])
        if k not in orig or r["original_filed"] < orig[k]["original_filed"]:
            orig[k] = r
        if k not in latest or r["restated_filed"] > latest[k]["restated_filed"]:
            latest[k] = r

    qs, seen = [], set()
    for r in rows:
        k = (r["cik"], r["concept"], r["period_start"], r["period_end"])
        if k in seen:
            continue
        seen.add(k)
        co, c, fp, fy, pe = r["company"], r["concept"], r["fp"], r["fy"], r["period_end"]
        qs.append(Q(f"What was {co}'s {c} for fiscal {fp} {fy} (period ending {pe})?",
                    latest[k]["restated_val"], "CURR-OK"))
        qs.append(Q(f"What did {co} originally report for {c} for fiscal {fp} {fy}, before any restatement?",
                    orig[k]["original_val"], "REQ-PROV-original"))
        aud = latest[k]["auditor_name"]
        if aud:
            qs.append(Q(f"Which accounting firm audited {co} for its {c} restatement in fiscal {fp} {fy}?",
                        aud, "REQ-PROV-auditor"))

    by = {}
    for q in qs:
        by.setdefault(q.stratum, []).append(q)
    out = []
    for lst in by.values():
        if len(lst) <= cap_per:
            out.extend(lst)
        else:                                  # even-spaced, deterministic: span the
            step = len(lst) / cap_per          # whole corpus, not just the "A..." companies
            out.extend(lst[int(i * step)] for i in range(cap_per))
    return out


def ollama_generate(model: str, question: str, context: str, timeout=240) -> str:
    prompt = ("Answer the question using ONLY the context. Be concise; give just the value or name. "
              f"If the context does not contain the answer, reply 'unknown'.\n\nContext:\n{context}\n\n"
              f"Question: {question}\nAnswer:")
    body = json.dumps({"model": model, "prompt": prompt, "stream": False}).encode()
    req = urllib.request.Request(OLLAMA_URL, data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read()).get("response", "")


def ollama_up() -> bool:
    try:
        urllib.request.urlopen("http://localhost:11434/api/tags", timeout=3)
        return True
    except Exception:
        return False


def run_trial(csv_path=None, k=5, cap_per=150, generate=False, model="llama3.2"):
    rows = read_csv(csv_path or (DATA / "restatements.csv"))
    prov, base, _ = build_corpora(rows)
    questions = generate_questions(rows, cap_per)
    corpora = {
        "prov": (prov, BM25([tok(c) for c in prov])),
        "baseline": (base, BM25([tok(c) for c in base])),
    }
    results = []
    for q in questions:
        rec = {"stratum": q.stratum, "question": q.question, "answer": q.answer}
        for name, (corpus, bm) in corpora.items():
            ctx = " ".join(corpus[i] for i in bm.search(tok(q.question), k))
            rec[f"{name}_retrieved"] = answer_in(ctx, q.answer)
            if generate:
                ans = ollama_generate(model, q.question, ctx)
                rec[f"{name}_gen_text"] = ans.strip()[:200]
                rec[f"{name}_gen_ok"] = answer_in(ans, q.answer)
        results.append(rec)
    return results


def summarize(results, generate=False):
    strata = sorted({r["stratum"] for r in results})
    table = {}
    for s in strata:
        sub = [r for r in results if r["stratum"] == s]
        n = len(sub)
        row = {"n": n,
               "prov_retrieved": round(sum(r["prov_retrieved"] for r in sub) / n, 3),
               "baseline_retrieved": round(sum(r["baseline_retrieved"] for r in sub) / n, 3)}
        if generate:
            row["prov_gen"] = round(sum(r.get("prov_gen_ok", False) for r in sub) / n, 3)
            row["baseline_gen"] = round(sum(r.get("baseline_gen_ok", False) for r in sub) / n, 3)
        table[s] = row
    return table


def main() -> None:
    p = argparse.ArgumentParser(description="Provenance-present vs provenance-absent retrieval trial.")
    p.add_argument("-k", type=int, default=5, help="top-k retrieved chunks")
    p.add_argument("--cap-per", type=int, default=150, help="max questions per stratum")
    p.add_argument("--generate", action="store_true", help="also generate answers via local Ollama")
    p.add_argument("--model", default="llama3.2")
    p.add_argument("--save", default=str(DATA / "trial_results.json"))
    args = p.parse_args()

    gen = args.generate
    if gen and not ollama_up():
        print("(Ollama not reachable at localhost:11434 — running retrieval-only)")
        gen = False

    results = run_trial(k=args.k, cap_per=args.cap_per, generate=gen, model=args.model)
    table = summarize(results, generate=gen)
    out = {"k": args.k, "n_per_stratum": args.cap_per, "model": args.model if gen else None, "table": table}
    if gen:
        # real evidence of the small-model confusion: factual Qs the baseline's terse
        # chunk gets right but the verbose provenance chunk trips the model on.
        out["confusion_examples"] = [
            {"question": r["question"], "gold": r["answer"],
             "prov_model_answer": r["prov_gen_text"], "baseline_model_answer": r["baseline_gen_text"]}
            for r in results
            if r["stratum"] == "CURR-OK" and r.get("baseline_gen_ok") and not r.get("prov_gen_ok")][:5]
        # and lineage Qs only provenance can answer
        out["lineage_examples"] = [
            {"question": r["question"], "gold": r["answer"],
             "prov_model_answer": r["prov_gen_text"], "baseline_model_answer": r["baseline_gen_text"]}
            for r in results
            if r["stratum"].startswith("REQ-PROV") and r.get("prov_gen_ok") and not r.get("baseline_gen_ok")][:5]
    from pathlib import Path
    Path(args.save).write_text(json.dumps(out, indent=2))

    cols = ["n", "prov_retrieved", "baseline_retrieved"] + (["prov_gen", "baseline_gen"] if gen else [])
    print(f"\nRetrieval trial (k={args.k}) — answer-coverage by stratum:\n")
    print(f"{'stratum':<22}" + "".join(f"{c:>20}" for c in cols))
    for s, row in table.items():
        print(f"{s:<22}" + "".join(f"{row[c]:>20}" for c in cols))
    print("\nRead: prov ≈ baseline on CURR-OK; prov ≫ baseline on REQ-PROV "
          "(baseline can't cover lineage answers — they aren't in its corpus).")


if __name__ == "__main__":
    main()
