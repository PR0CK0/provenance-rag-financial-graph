"""Single source of truth for the provenance schema and project paths.

Each restatement event (one CSV row) maps to PROV-O like this:

    company (prov:Organization)
        ^ prov:wasAttributedTo
    figure_v1 (pr:Figure / prov:Entity)  rdf:value 4834000000
        | prov:wasDerivedFrom -> filing_v1 (pr:Filing, form 10-K,   generatedAtTime t1)
        ^ prov:used
    restatement (pr:Restatement / prov:Activity, startedAtTime t2, pr:deltaPct ...)
        | prov:generated
    figure_v2 (pr:Figure / prov:Entity)  rdf:value 6119000000
        | prov:wasRevisionOf -> figure_v1
        | prov:wasDerivedFrom -> filing_v2 (pr:Filing, form 10-K/A, generatedAtTime t2)
    figure_v1 prov:wasInvalidatedBy restatement
"""
from pathlib import Path
from urllib.parse import quote

from rdflib import Namespace
from rdflib.namespace import RDF, RDFS, XSD

# ---- project paths -------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA = PROJECT_ROOT / "data"
RAW = DATA / "raw"

# ---- namespaces ----------------------------------------------------------
PROV = Namespace("http://www.w3.org/ns/prov#")
PR = Namespace("https://provrag.org/ns#")   # vocabulary (classes / properties)
ID = Namespace("https://provrag.org/id/")   # instances

# vocabulary terms
Figure = PR.Figure
Filing = PR.Filing
Restatement = PR.Restatement
# connector node types (bridge the per-company islands)
Period = PR.Period
Industry = PR.Industry
Auditor = PR.Auditor

# ---- canonical CSV schema (column order is part of the contract) ---------
CSV_COLUMNS = [
    "cik", "company", "concept", "unit", "period_start", "period_end", "fp", "fy",
    "original_val", "original_filed", "original_accn", "original_form",
    "restated_val", "restated_filed", "restated_accn", "restated_form",
    "abs_delta", "pct_delta",
    # connectors (enrich.py): bridge companies by industry / auditor / period
    "sic", "sic_desc", "auditor_name", "auditor_firm_id", "auditor_location",
]

# value columns written in canonical numeric form, so CSV-on-disk == TTL round-trip
NUMERIC_COLUMNS = {"original_val", "restated_val", "abs_delta", "pct_delta"}


# ---- deterministic URI minting (so re-runs are byte-identical) -----------
def _slug(*parts) -> str:
    return quote("_".join(str(p) for p in parts), safe="")


def company_uri(cik):
    return ID["company/" + str(int(cik)).zfill(10)]


def filing_uri(accn):
    return ID["filing/" + quote(str(accn), safe="")]


def figure_uri(accn, concept, period_start, period_end, unit):
    # period_start is REQUIRED in the key: quarterly filings report a YTD and a
    # QTD figure that share an end date but are different facts.
    return ID["figure/" + _slug(accn, concept, period_start, period_end, unit)]


def restatement_uri(orig_accn, rest_accn, concept, period_start, period_end):
    return ID["restatement/" + _slug(orig_accn, rest_accn, concept, period_start, period_end)]


# connector URIs are minted from shared keys, so the same period / industry /
# audit firm collapses to ONE node across every company that touches it.
def period_uri(start, end):
    return ID["period/" + _slug(start, end)]


def industry_uri(sic):
    return ID["industry/sic/" + _slug(sic)]


def auditor_uri(firm_id, name):
    return ID["auditor/" + _slug(firm_id or name)]


__all__ = [
    "PROJECT_ROOT", "DATA", "RAW", "PROV", "PR", "ID", "RDF", "RDFS", "XSD",
    "Figure", "Filing", "Restatement", "Period", "Industry", "Auditor", "CSV_COLUMNS",
    "company_uri", "filing_uri", "figure_uri", "restatement_uri",
    "period_uri", "industry_uri", "auditor_uri",
]
