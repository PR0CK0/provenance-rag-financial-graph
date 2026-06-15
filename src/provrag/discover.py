"""Path A: widen the corpus by discovering companies that actually amended a
filing, instead of hand-picking seeds.

EDGAR full-text search (efts.sec.gov) indexes filing bodies. We query amended
annual/quarterly reports (10-K/A, 10-Q/A) mentioning "restatement", collect the
filer CIKs, then hand that universe to the existing XBRL restatement detector.
A company that filed such an amendment is very likely to show a value change in
its XBRL history, so the hit rate is far higher than a blind scan.
"""
from __future__ import annotations

import argparse
from urllib.parse import urlencode

from . import extract
from .secclient import SECClient, SECError

EFTS_URL = "https://efts.sec.gov/LATEST/search-index"
DEFAULT_FORMS = ("10-K/A", "10-Q/A")


def _efts_url(query: str, forms, startdt: str, enddt: str, offset: int) -> str:
    params = {
        "q": f'"{query}"',
        "forms": ",".join(forms),
        "startdt": startdt,
        "enddt": enddt,
        "from": offset,
    }
    return f"{EFTS_URL}?{urlencode(params)}"


def validate_efts(doc) -> bool:
    return (
        isinstance(doc, dict)
        and isinstance(doc.get("hits"), dict)
        and isinstance(doc["hits"].get("hits"), list)
    )


def _name_from_hit(src: dict) -> str:
    names = src.get("display_names") or [""]
    # "Apple Inc. (AAPL) (CIK 0000320193)" -> "Apple Inc."
    return names[0].split(" (")[0].strip() or "Unknown"


def discover_ciks(
    client: SECClient,
    query: str = "restatement",
    forms=DEFAULT_FORMS,
    startdt: str = "2015-01-01",
    enddt: str = "2025-12-31",
    max_companies: int = 150,
    max_pages: int = 60,
) -> dict:
    """Return {cik:int -> company_name}. Pages efts until enough unique filers,
    the result set is exhausted, or max_pages is hit."""
    found: dict = {}
    offset = 0
    for _ in range(max_pages):
        try:
            doc = client.get_json(_efts_url(query, forms, startdt, enddt, offset))
        except SECError:
            break
        if doc is None or not validate_efts(doc):
            break
        hits = doc["hits"]["hits"]
        if not hits:
            break
        for h in hits:
            src = h.get("_source", {})
            for raw_cik in src.get("ciks", []):
                try:
                    cik = int(raw_cik)
                except (TypeError, ValueError):
                    continue
                found.setdefault(cik, _name_from_hit(src))
                if len(found) >= max_companies:
                    return found
        offset += len(hits)
        total = doc["hits"].get("total", {}).get("value")
        if total is not None and offset >= total:
            break
    return found


def run(client: SECClient | None = None, concepts=extract.CONCEPTS, **discovery) -> dict:
    client = client or SECClient()
    seed = discover_ciks(client, **discovery)
    manifest = extract.run(seed=seed, concepts=concepts, client=client)
    manifest["discovered_companies"] = len(seed)
    return manifest


def main() -> None:
    p = argparse.ArgumentParser(description="Discover amenders via EDGAR FTS, then extract restatements.")
    p.add_argument("--query", default="restatement")
    p.add_argument("--startdt", default="2015-01-01")
    p.add_argument("--enddt", default="2025-12-31")
    p.add_argument("--max-companies", type=int, default=150)
    args = p.parse_args()
    m = run(query=args.query, startdt=args.startdt, enddt=args.enddt,
            max_companies=args.max_companies)
    print(f"discovered companies        : {m['discovered_companies']}")
    print(f"raw files archived / errors : {len(m['raw_files'])} / {len(m['errors'])}")
    print(f"restatement events          : {m['events_total']} total, {m['events_material']} material")


if __name__ == "__main__":
    main()
