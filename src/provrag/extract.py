"""Extract real financial restatements from SEC EDGAR XBRL as native provenance.

A restatement = the SAME fiscal concept+period reported with a DIFFERENT value
across two filings. The (value, filing-date, accession, form) tuple IS the
PROV-O lineage. We only use duration ("flow") concepts so every fact has a full
[period_start, period_end] window (avoids instant/duration edge cases).
"""
from __future__ import annotations

import datetime
import hashlib
import json
from collections import defaultdict

from .convert import write_csv
from .schema import CSV_COLUMNS, DATA, RAW
from .secclient import SECClient, SECError

CONCEPTS = [
    "us-gaap/NetIncomeLoss",
    "us-gaap/Revenues",
    "us-gaap/RevenueFromContractWithCustomerExcludingAssessedTax",
    "us-gaap/OperatingIncomeLoss",
    "us-gaap/GrossProfit",
    "us-gaap/CostOfGoodsAndServicesSold",
    "us-gaap/EarningsPerShareDiluted",
]

# Seed issuers. XBRL coverage starts ~2009, so pre-2009 restatements are out of
# scope by construction; detection silently yields nothing for clean issuers.
SEED = {
    320193: "Apple Inc.",
    1637459: "Kraft Heinz Co.",
    1336917: "Under Armour Inc.",
    40545: "General Electric Co.",
    1318605: "Tesla Inc.",
    789019: "Microsoft Corp.",
    1045810: "NVIDIA Corp.",
    1108524: "Salesforce Inc.",
    19617: "JPMorgan Chase & Co.",
    200406: "Johnson & Johnson",
    21344: "Coca-Cola Co.",
    1166691: "Comcast Corp.",
}

MATERIALITY_PCT = 0.5   # ignore sub-0.5% rounding churn


def concept_url(cik: int, concept: str) -> str:
    return f"https://data.sec.gov/api/xbrl/companyconcept/CIK{cik:010d}/{concept}.json"


def validate_companyconcept(doc: dict) -> bool:
    """Cheap structural guard before we trust a response."""
    return (
        isinstance(doc, dict)
        and "units" in doc
        and isinstance(doc["units"], dict)
    )


def find_restatements(cik: int, company: str, concept_tag: str, doc: dict) -> list:
    if not validate_companyconcept(doc):
        return []
    events = []
    for unit, facts in doc.get("units", {}).items():
        groups = defaultdict(list)
        for f in facts:
            if not str(f.get("form", "")).startswith(("10-K", "10-Q")):
                continue
            if f.get("start") is None or f.get("end") is None or "val" not in f:
                continue
            groups[(f["start"], f["end"], f.get("fp"), f.get("fy"))].append(f)
        for (start, end, fp, fy), fs in groups.items():
            ordered = sorted(fs, key=lambda x: (x.get("filed", ""), x.get("accn", "")))
            first_by_val = {}
            for f in ordered:
                first_by_val.setdefault(f["val"], f)
            if len(first_by_val) < 2:
                continue
            chrono = sorted(first_by_val.items(), key=lambda kv: kv[1].get("filed", ""))
            orig_val, orig = chrono[0]
            for new_val, rev in chrono[1:]:
                pct = round(100 * (new_val - orig_val) / orig_val, 3) if orig_val else None
                events.append({
                    "cik": cik, "company": company, "concept": concept_tag, "unit": unit,
                    "period_start": start, "period_end": end, "fp": fp, "fy": fy,
                    "original_val": orig_val, "original_filed": orig.get("filed"),
                    "original_accn": orig.get("accn"), "original_form": orig.get("form"),
                    "restated_val": new_val, "restated_filed": rev.get("filed"),
                    "restated_accn": rev.get("accn"), "restated_form": rev.get("form"),
                    "abs_delta": new_val - orig_val, "pct_delta": pct,
                })
    return events


def run(seed: dict = SEED, concepts=CONCEPTS, client: SECClient | None = None) -> dict:
    client = client or SECClient()
    RAW.mkdir(parents=True, exist_ok=True)
    snapshot = datetime.datetime.now(datetime.timezone.utc).isoformat()
    manifest = {
        "snapshot_utc": snapshot, "user_agent": client.user_agent,
        "api": "https://data.sec.gov/api/xbrl/companyconcept",
        "concepts": concepts, "ciks": seed, "raw_files": {}, "errors": {},
    }

    jobs = {concept_url(cik, c): (cik, c) for cik in seed for c in concepts}
    results = client.get_many(list(jobs))

    all_events = []
    for url, (cik, concept) in jobs.items():
        body = results.get(url)
        if isinstance(body, SECError):
            manifest["errors"][url] = str(body)
            continue
        if body is None:
            continue   # 404: issuer never reported this concept
        safe = concept.replace("/", "_")
        dest = RAW / f"CIK{cik:010d}_{safe}.json"
        dest.write_bytes(body)
        manifest["raw_files"][dest.name] = hashlib.sha256(body).hexdigest()
        try:
            doc = json.loads(body)
        except json.JSONDecodeError as e:
            manifest["errors"][url] = f"json: {e}"
            continue
        all_events.extend(find_restatements(cik, seed[cik], concept.split("/")[1], doc))

    material = [e for e in all_events
                if e["pct_delta"] is not None and abs(e["pct_delta"]) >= MATERIALITY_PCT]
    material.sort(key=lambda e: (e["company"], e["concept"], e["period_end"], e["restated_accn"]))

    DATA.mkdir(parents=True, exist_ok=True)
    write_csv(material, DATA / "restatements.csv")
    manifest["events_total"] = len(all_events)
    manifest["events_material"] = len(material)
    (DATA / "manifest.json").write_text(json.dumps(manifest, indent=2))
    return manifest


def main() -> None:
    m = run()
    print(f"snapshot {m['snapshot_utc']}")
    print(f"raw files archived: {len(m['raw_files'])}, errors: {len(m['errors'])}")
    print(f"restatement events: {m['events_total']} total, {m['events_material']} material")
    print(f"wrote {DATA / 'restatements.csv'}")


if __name__ == "__main__":
    main()
