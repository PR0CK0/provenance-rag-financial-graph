"""Unit + integration: baseline corpus, QA generation, and the retrieval trial.
The headline test reproduces the experiment's claim in miniature."""
from provrag.baseline import current_state, verbalize_baseline, verbalize_prov
from provrag.convert import write_csv
from provrag.trial import (
    BM25, answer_in, generate_questions, run_trial, summarize, tok,
)


# ---- baseline corpus -----------------------------------------------------
def test_current_state_one_per_group_latest(sample_rows):
    cur = current_state(sample_rows)
    assert len(cur) == 2                                  # two distinct periods
    assert all(c["current_val"] in {r["restated_val"] for r in sample_rows} for c in cur)


def test_baseline_text_drops_original_value(sample_rows):
    cur = current_state(sample_rows)
    text = " ".join(verbalize_baseline(c) for c in cur)
    for r in sample_rows:                                 # original values must be absent
        assert r["original_val"] not in text


def test_prov_text_keeps_lineage(sample_rows):
    t = verbalize_prov(sample_rows[0])
    assert sample_rows[0]["original_val"] in t and sample_rows[0]["restated_val"] in t
    assert "Ernst & Young" in t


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
    summ = summarize(run_trial(csv_path=p, k=1, cap_per=50))
    # factual: both corpora cover the current value
    assert summ["CURR-OK"]["prov_retrieved"] == 1.0
    assert summ["CURR-OK"]["baseline_retrieved"] == 1.0
    # lineage: provenance covers it, baseline CANNOT (info absent from its corpus)
    assert summ["REQ-PROV-original"]["prov_retrieved"] == 1.0
    assert summ["REQ-PROV-original"]["baseline_retrieved"] == 0.0
    assert summ["REQ-PROV-auditor"]["prov_retrieved"] == 1.0
    assert summ["REQ-PROV-auditor"]["baseline_retrieved"] == 0.0
