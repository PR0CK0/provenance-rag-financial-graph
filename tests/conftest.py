import pytest

# Two real Apple restatements (FY2008, FY2009 net income; values pulled from the
# live API on first build). Strings mirror csv.DictReader output.
SAMPLE_ROWS = [
    {
        "cik": "320193", "company": "Apple Inc.", "concept": "NetIncomeLoss",
        "unit": "USD", "period_start": "2007-09-30", "period_end": "2008-09-27",
        "fp": "FY", "fy": "2008",
        "original_val": "4834000000", "original_filed": "2009-10-27",
        "original_accn": "0001193125-09-214859", "original_form": "10-K",
        "restated_val": "6119000000", "restated_filed": "2010-01-25",
        "restated_accn": "0001193125-10-012091", "restated_form": "10-K/A",
        "abs_delta": "1285000000", "pct_delta": "26.583",
        "sic": "3571", "sic_desc": "Electronic Computers",
        "auditor_name": "Ernst & Young LLP", "auditor_firm_id": "42",
        "auditor_location": "San Jose, California",
    },
    {
        "cik": "320193", "company": "Apple Inc.", "concept": "NetIncomeLoss",
        "unit": "USD", "period_start": "2008-09-28", "period_end": "2009-09-26",
        "fp": "FY", "fy": "2009",
        "original_val": "5704000000", "original_filed": "2009-10-27",
        "original_accn": "0001193125-09-214859", "original_form": "10-K",
        "restated_val": "8235000000", "restated_filed": "2010-01-25",
        "restated_accn": "0001193125-10-012091", "restated_form": "10-K/A",
        "abs_delta": "2531000000", "pct_delta": "44.373",
        "sic": "3571", "sic_desc": "Electronic Computers",
        "auditor_name": "Ernst & Young LLP", "auditor_firm_id": "42",
        "auditor_location": "San Jose, California",
    },
]

NUM = {"cik", "fy", "original_val", "restated_val", "abs_delta", "pct_delta"}


def norm(row: dict) -> dict:
    """Type-normalize a row so CSV strings and graph-derived values compare equal."""
    out = {}
    for k, v in row.items():
        if k in NUM and str(v) != "":
            out[k] = float(v)
        else:
            out[k] = "" if v is None else str(v)
    return out


@pytest.fixture
def sample_rows():
    return [dict(r) for r in SAMPLE_ROWS]


# ---- network gating ------------------------------------------------------
def pytest_addoption(parser):
    parser.addoption("--run-network", action="store_true", default=False,
                     help="run tests that hit live SEC / W3C endpoints")


def pytest_collection_modifyitems(config, items):
    if config.getoption("--run-network"):
        return
    skip = pytest.mark.skip(reason="needs --run-network")
    for item in items:
        if "network" in item.keywords:
            item.add_marker(skip)
