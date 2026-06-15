"""Unit + integration: baseline corpus, QA generation, and the retrieval trial.
The headline test reproduces the experiment's claim in miniature."""
from provrag.baseline import build_corpora, facts
from provrag.convert import write_csv
from provrag.trial import (
    BM25, answer_in, generate_questions, run_trial, summarize, tok,
)


# ---- corpora -------------------------------------------------------------
def test_facts_one_per_group_latest(sample_rows):
    fs = facts(sample_rows)
    assert len(fs) == 2                                   # two distinct periods
    assert all(f["current_val"] in {r["restated_val"] for r in sample_rows} for f in fs)


def test_same_granularity_one_chunk_per_fact(sample_rows):
    prov, base, fs = build_corpora(sample_rows)
    assert len(prov) == len(base) == len(fs)             # identical granularity


def test_baseline_chunk_has_current_not_original(sample_rows):
    prov, base, fs = build_corpora(sample_rows)
    text = " ".join(base)
    for f in fs:
        assert f["current_val"] in text                  # current value present
    for r in sample_rows:
        assert r["original_val"] not in text             # original value absent


def test_prov_chunk_carries_current_and_lineage(sample_rows):
    prov, base, fs = build_corpora(sample_rows)
    text = " ".join(prov)
    for f in fs:
        assert f["current_val"] in text                  # can still answer factual
    for r in sample_rows:
        assert r["original_val"] in text                 # AND the lineage
    assert "Ernst & Young" in text


# ---- retrieval primitives ------------------------------------------------
def test_bm25_ranks_relevant_first():
    corpus = ["apple net income 2008", "microsoft revenue 2010", "apple gross profit 2009"]
    bm = BM25([tok(c) for c in corpus])
    assert bm.search(tok("apple net income 2008"), k=1)[0] == 0


def test_answer_in_respects_number_boundaries():
    assert answer_in("value 4834000000 here", "4834000000")
    assert not answer_in("value 14834000000 here", "4834000000")
    assert answer_in("Audited by Ernst & Young LLP.", "Ernst & Young LLP")


def test_questions_cover_all_strata(sample_rows):
    strata = {q.stratum for q in generate_questions(sample_rows)}
    assert strata == {"CURR-OK", "REQ-PROV-original", "REQ-PROV-auditor"}


# ---- the experiment, in miniature ---------------------------------------
def test_interaction_prov_beats_baseline_on_lineage(tmp_path, sample_rows):
    p = tmp_path / "r.csv"
    write_csv(sample_rows, p)
    summ = summarize(run_trial(csv_path=p, k=2, cap_per=50))
    # factual: both corpora cover the current value
    assert summ["CURR-OK"]["prov_retrieved"] == 1.0
    assert summ["CURR-OK"]["baseline_retrieved"] == 1.0
    # lineage: provenance covers it, baseline CANNOT (info absent from its corpus)
    assert summ["REQ-PROV-original"]["prov_retrieved"] == 1.0
    assert summ["REQ-PROV-original"]["baseline_retrieved"] == 0.0
    assert summ["REQ-PROV-auditor"]["prov_retrieved"] == 1.0
    assert summ["REQ-PROV-auditor"]["baseline_retrieved"] == 0.0
