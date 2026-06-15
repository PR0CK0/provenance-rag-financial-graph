"""Enrich the restatement corpus with real connector data so the graph stops
being a set of disconnected per-company islands.

Three bridges, all pulled from source (never invented):
  * Industry (SIC)   - data.sec.gov submissions API (`sic`, `sicDescription`).
  * Auditor          - the DEI tags (AuditorName / AuditorFirmId / AuditorLocation)
                       are NOT in the structured XBRL API; they live in the filing's
                       inline XBRL, so we scrape the company's latest annual report.
                       Coverage is FY2021+ (when the tags became mandatory); older
                       filings yield blanks. This is the company's most-recent
                       reported auditor, a company-level attribute.
  * Fiscal period    - derived purely from existing columns (no fetch); handled in
                       convert.py.
"""
from __future__ import annotations

import argparse
import html
import json
import re

from .convert import read_csv, write_csv
from .schema import DATA
from .secclient import SECClient, SECError

AUDITOR_TAGS = ("AuditorName", "AuditorFirmId", "AuditorLocation")
ANNUAL_FORMS = ("10-K", "10-K/A", "20-F", "40-F")


def parse_auditor(html_text: str) -> dict:
    """Pull dei:Auditor* values out of inline XBRL (ix:nonNumeric elements)."""
    out = {}
    for tag in AUDITOR_TAGS:
        m = re.search(r'name="dei:%s"[^>]*>([^<]+)<' % re.escape(tag), html_text)
        if m:
            # collapse inline-XBRL whitespace/newlines so values stay single-line
            out[tag] = re.sub(r"\s+", " ", html.unescape(m.group(1))).strip()
    return out


def _latest_annual(recent: dict):
    for i, form in enumerate(recent.get("form", [])):
        if form in ANNUAL_FORMS:
            accn = recent["accessionNumber"][i].replace("-", "")
            return accn, recent["primaryDocument"][i]
    return None, None


def fetch_company_meta(client: SECClient, cik: int) -> dict:
    meta = {"sic": "", "sic_desc": "", "auditor_name": "",
            "auditor_firm_id": "", "auditor_location": ""}
    try:
        body = client.get(f"https://data.sec.gov/submissions/CIK{cik:010d}.json")
    except SECError:
        return meta
    if not body:
        return meta
    sub = json.loads(body)
    meta["sic"] = str(sub.get("sic") or "")
    meta["sic_desc"] = sub.get("sicDescription") or ""

    accn, doc = _latest_annual(sub.get("filings", {}).get("recent", {}))
    if accn and doc:
        url = f"https://www.sec.gov/Archives/edgar/data/{cik}/{accn}/{doc}"
        try:
            page = client.get(url)
        except SECError:
            page = None
        if page:
            vals = parse_auditor(page.decode("utf-8", "ignore"))
            meta["auditor_name"] = vals.get("AuditorName", "")
            meta["auditor_firm_id"] = vals.get("AuditorFirmId", "")
            meta["auditor_location"] = vals.get("AuditorLocation", "")
    return meta


def enrich_rows(rows: list, client: SECClient | None = None) -> list:
    client = client or SECClient()
    cache: dict = {}
    for r in rows:
        cik = int(r["cik"])
        if cik not in cache:
            cache[cik] = fetch_company_meta(client, cik)
        r.update(cache[cik])
    return rows


def run(csv_path=None, client: SECClient | None = None) -> list:
    csv_path = csv_path or (DATA / "restatements.csv")
    rows = read_csv(csv_path)
    enrich_rows(rows, client)
    write_csv(rows, csv_path)
    return rows


def main() -> None:
    argparse.ArgumentParser(description="Enrich restatements.csv with SIC + auditor connectors.").parse_args()
    rows = run()
    have_aud = sum(1 for r in rows if r.get("auditor_name"))
    have_sic = sum(1 for r in rows if r.get("sic"))
    cos = {r["cik"] for r in rows}
    print(f"enriched {len(rows)} rows across {len(cos)} companies")
    print(f"  industry (SIC) present : {have_sic}/{len(rows)} rows")
    print(f"  auditor present        : {have_aud}/{len(rows)} rows (FY2021+ coverage)")


if __name__ == "__main__":
    main()
