"""Unit: restatement detection on a recorded companyconcept payload (offline)."""
from provrag.extract import find_restatements, validate_companyconcept

# Minimal real-shaped companyconcept doc: same FY2008 period reported twice.
DOC = {
    "cik": 320193, "taxonomy": "us-gaap", "tag": "NetIncomeLoss",
    "units": {"USD": [
        {"start": "2007-09-30", "end": "2008-09-27", "val": 4834000000,
         "fy": 2008, "fp": "FY", "form": "10-K",
         "filed": "2009-10-27", "accn": "0001193125-09-214859"},
        {"start": "2007-09-30", "end": "2008-09-27", "val": 6119000000,
         "fy": 2008, "fp": "FY", "form": "10-K/A",
         "filed": "2010-01-25", "accn": "0001193125-10-012091"},
        # a clean period reported once -> must NOT be flagged
        {"start": "2006-10-01", "end": "2007-09-29", "val": 3495000000,
         "fy": 2007, "fp": "FY", "form": "10-K",
         "filed": "2009-10-27", "accn": "0001193125-09-214859"},
    ]},
}


def test_detects_restatement():
    events = find_restatements(320193, "Apple Inc.", "NetIncomeLoss", DOC)
    assert len(events) == 1
    e = events[0]
    assert e["original_val"] == 4834000000
    assert e["restated_val"] == 6119000000
    assert e["original_form"] == "10-K" and e["restated_form"] == "10-K/A"
    assert round(e["pct_delta"], 1) == 26.6


def test_clean_period_not_flagged():
    events = find_restatements(320193, "Apple Inc.", "NetIncomeLoss", DOC)
    assert all(e["period_end"] != "2007-09-29" for e in events)


def test_validate_rejects_junk():
    assert not validate_companyconcept({"nope": 1})
    assert not validate_companyconcept(None)
    assert validate_companyconcept({"units": {}})


def test_skips_facts_missing_period():
    doc = {"units": {"USD": [
        {"end": "2008-09-27", "val": 1, "form": "10-K", "filed": "x", "accn": "a"},
        {"end": "2008-09-27", "val": 2, "form": "10-K/A", "filed": "y", "accn": "b"},
    ]}}
    # no 'start' -> skipped -> no events
    assert find_restatements(1, "X", "NetIncomeLoss", doc) == []
