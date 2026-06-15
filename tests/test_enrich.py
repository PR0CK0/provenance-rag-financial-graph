"""Unit: connector enrichment (SIC + inline-XBRL auditor scrape), mocked offline."""
import json

from provrag.enrich import enrich_rows, fetch_company_meta, parse_auditor
from provrag.secclient import Response, SECClient

# inline-XBRL snippet as it appears in a real 10-K (note the &amp; entity)
IXBRL = '''<html><body>
<ix:nonNumeric name="dei:AuditorName">Ernst &amp; Young LLP</ix:nonNumeric>
<ix:nonNumeric name="dei:AuditorFirmId" contextRef="c">42</ix:nonNumeric>
<ix:nonNumeric name="dei:AuditorLocation">San Jose, California</ix:nonNumeric>
</body></html>'''

SUBMISSIONS = {
    "sic": "3571", "sicDescription": "Electronic Computers",
    "filings": {"recent": {
        "form": ["8-K", "10-K"],
        "accessionNumber": ["0000000000-00-000000", "0001193125-25-000079"],
        "primaryDocument": ["x.htm", "aapl-20250927.htm"],
    }},
}


def test_parse_auditor_unescapes_entities():
    vals = parse_auditor(IXBRL)
    assert vals["AuditorName"] == "Ernst & Young LLP"
    assert vals["AuditorFirmId"] == "42"
    assert vals["AuditorLocation"] == "San Jose, California"


def test_parse_auditor_missing_returns_empty():
    assert parse_auditor("<html>no auditor tags</html>") == {}


def test_parse_auditor_collapses_embedded_whitespace():
    # inline XBRL frequently wraps the value across lines
    multiline = '<ix:nonNumeric name="dei:AuditorLocation">Costa\n   Mesa, California</ix:nonNumeric>'
    assert parse_auditor(multiline)["AuditorLocation"] == "Costa Mesa, California"


def _client(routes):
    def transport(url):
        for needle, body in routes.items():
            if needle in url:
                return Response(200, body, {})
        return Response(404, b"", {})
    return SECClient(transport=transport, sleeper=lambda s: None,
                     rng=lambda: 0.0, max_per_sec=0)


def test_fetch_company_meta_full():
    client = _client({
        "submissions/CIK0000320193.json": json.dumps(SUBMISSIONS).encode(),
        "aapl-20250927.htm": IXBRL.encode(),
    })
    meta = fetch_company_meta(client, 320193)
    assert meta["sic"] == "3571" and meta["sic_desc"] == "Electronic Computers"
    assert meta["auditor_name"] == "Ernst & Young LLP"
    assert meta["auditor_firm_id"] == "42"


def test_missing_filing_leaves_auditor_blank():
    client = _client({"submissions/CIK0000320193.json": json.dumps(SUBMISSIONS).encode()})
    meta = fetch_company_meta(client, 320193)   # htm 404s
    assert meta["sic"] == "3571"
    assert meta["auditor_name"] == ""


def test_enrich_rows_caches_per_company():
    calls = {"n": 0}

    def transport(url):
        if "submissions" in url:
            calls["n"] += 1
            return Response(200, json.dumps(SUBMISSIONS).encode(), {})
        if ".htm" in url:
            return Response(200, IXBRL.encode(), {})
        return Response(404, b"", {})

    client = SECClient(transport=transport, sleeper=lambda s: None,
                       rng=lambda: 0.0, max_per_sec=0)
    rows = [{"cik": "320193"}, {"cik": "320193"}, {"cik": "320193"}]
    enrich_rows(rows, client)
    assert calls["n"] == 1                      # one submissions fetch for 3 rows
    assert all(r["auditor_firm_id"] == "42" for r in rows)
