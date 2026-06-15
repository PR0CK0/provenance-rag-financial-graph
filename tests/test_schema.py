"""Unit: schema invariants and deterministic URI minting."""
from provrag import schema as s


def test_csv_columns_stable():
    assert s.CSV_COLUMNS[0] == "cik"
    assert "original_val" in s.CSV_COLUMNS and "restated_val" in s.CSV_COLUMNS
    assert len(s.CSV_COLUMNS) == len(set(s.CSV_COLUMNS))  # no dupes


def test_company_uri_zero_pads():
    assert str(s.company_uri(320193)).endswith("/company/0000320193")
    assert s.company_uri("320193") == s.company_uri(320193)  # str/int agree


def test_uri_minting_is_deterministic():
    a = s.figure_uri("0001193125-09-214859", "NetIncomeLoss", "2007-09-30", "2008-09-27", "USD")
    b = s.figure_uri("0001193125-09-214859", "NetIncomeLoss", "2007-09-30", "2008-09-27", "USD")
    assert a == b


def test_distinct_filings_give_distinct_figures():
    orig = s.figure_uri("ACC-1", "NetIncomeLoss", "2007-09-30", "2008-09-27", "USD")
    rest = s.figure_uri("ACC-2", "NetIncomeLoss", "2007-09-30", "2008-09-27", "USD")
    assert orig != rest


def test_ytd_and_qtd_same_end_dont_collide():
    # quarterly filings report a year-to-date AND a quarter figure ending the same
    # day; they must mint different URIs (the bug the big corpus surfaced).
    ytd = s.figure_uri("ACC", "GrossProfit", "2017-01-01", "2017-06-30", "USD")
    qtd = s.figure_uri("ACC", "GrossProfit", "2017-04-01", "2017-06-30", "USD")
    assert ytd != qtd
