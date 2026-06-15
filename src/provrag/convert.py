"""Lossless conversion between the tabular (CSV) and graph (TTL) renderings of
the SAME restatement facts. Round-trip identity (csv->ttl->csv) is the contract
that proves format is not the experimental variable; provenance content is.
"""
from __future__ import annotations

import argparse
import csv
from decimal import Decimal
from pathlib import Path

from rdflib import Graph, Literal
from rdflib.namespace import RDF, RDFS, XSD

from .schema import (
    Auditor, CSV_COLUMNS, DATA, Figure, Filing, ID, Industry, NUMERIC_COLUMNS,
    PR, PROV, Period, Restatement,
    auditor_uri, company_uri, figure_uri, filing_uri, industry_uri, period_uri, restatement_uri,
)


def _dec(x) -> Decimal:
    return Decimal(str(x))


def _numstr(value) -> str:
    """Canonical numeric string: integers without a fraction, decimals as-is."""
    d = Decimal(str(value))
    if d == d.to_integral_value():
        return str(int(d))
    return format(d.normalize(), "f")


def _date_str(lit) -> str:
    return "" if lit is None else str(lit)


def _str(lit) -> str:
    return "" if lit is None else str(lit)


# ---- rows -> graph -------------------------------------------------------
def rows_to_graph(rows) -> Graph:
    g = Graph()
    g.bind("prov", PROV)
    g.bind("pr", PR)
    g.bind("", ID)
    g.bind("rdfs", RDFS)
    for r in rows:
        comp = company_uri(r["cik"])
        g.add((comp, RDF.type, PROV.Organization))
        g.add((comp, RDF.type, PROV.Agent))
        g.add((comp, PR.cik, Literal(str(int(r["cik"])).zfill(10))))
        g.add((comp, RDFS.label, Literal(r["company"])))

        for accn, form, filed in (
            (r["original_accn"], r["original_form"], r["original_filed"]),
            (r["restated_accn"], r["restated_form"], r["restated_filed"]),
        ):
            fu = filing_uri(accn)
            g.add((fu, RDF.type, Filing))
            g.add((fu, RDF.type, PROV.Entity))
            g.add((fu, PR.accession, Literal(accn)))
            g.add((fu, PR.form, Literal(form)))
            g.add((fu, PROV.generatedAtTime, Literal(filed, datatype=XSD.date)))

        ps, pe = r["period_start"], r["period_end"]
        ov = figure_uri(r["original_accn"], r["concept"], ps, pe, r["unit"])
        rv = figure_uri(r["restated_accn"], r["concept"], ps, pe, r["unit"])
        for fig, accn, filed, val in (
            (ov, r["original_accn"], r["original_filed"], r["original_val"]),
            (rv, r["restated_accn"], r["restated_filed"], r["restated_val"]),
        ):
            g.add((fig, RDF.type, Figure))
            g.add((fig, RDF.type, PROV.Entity))
            g.add((fig, PR.concept, Literal(r["concept"])))
            g.add((fig, PR.unit, Literal(r["unit"])))
            if r["period_start"]:
                g.add((fig, PR.periodStart, Literal(r["period_start"], datatype=XSD.date)))
            g.add((fig, PR.periodEnd, Literal(r["period_end"], datatype=XSD.date)))
            g.add((fig, PR.fiscalPeriod, Literal(r["fp"])))
            g.add((fig, PR.fiscalYear, Literal(int(r["fy"]), datatype=XSD.integer)))
            g.add((fig, RDF.value, Literal(_dec(val), datatype=XSD.decimal)))
            g.add((fig, PROV.wasAttributedTo, comp))
            g.add((fig, PROV.wasDerivedFrom, filing_uri(accn)))
            g.add((fig, PROV.generatedAtTime, Literal(filed, datatype=XSD.date)))
            # connector: shared fiscal-period node (bridges companies by period)
            if r["period_start"] and r["period_end"]:
                per = period_uri(r["period_start"], r["period_end"])
                g.add((per, RDF.type, Period))
                g.add((per, PR.periodStart, Literal(r["period_start"], datatype=XSD.date)))
                g.add((per, PR.periodEnd, Literal(r["period_end"], datatype=XSD.date)))
                g.add((fig, PR.duringPeriod, per))

        g.add((rv, PROV.wasRevisionOf, ov))

        # connector: shared industry node (bridges companies by SIC sector)
        sic = r.get("sic", "")
        if sic:
            ind = industry_uri(sic)
            g.add((ind, RDF.type, Industry))
            g.add((ind, PR.sicCode, Literal(str(sic))))
            if r.get("sic_desc"):
                g.add((ind, RDFS.label, Literal(r["sic_desc"])))
            g.add((comp, PR.sicCode, Literal(str(sic))))
            g.add((comp, PR.hasIndustry, ind))

        # connector: shared auditor agent, keyed by PCAOB firm id (the bridge).
        # The as-reported name/location vary by filer (e.g. "BDO USA, LLP" vs
        # "BDO USA, P.C." for the same firm 243), so they live on the company,
        # not the shared node, to keep the round-trip exact and the bridge intact.
        a_name, a_fid, a_loc = (
            r.get("auditor_name", ""), r.get("auditor_firm_id", ""), r.get("auditor_location", ""))
        if a_name or a_fid:
            aud = auditor_uri(a_fid, a_name)
            g.add((aud, RDF.type, Auditor))
            g.add((aud, RDF.type, PROV.Organization))
            g.add((aud, RDF.type, PROV.Agent))
            if a_fid:
                g.add((aud, PR.auditorFirmId, Literal(str(a_fid))))
            if a_name:
                g.add((aud, RDFS.label, Literal(a_name)))   # display label (any filer)
            g.add((comp, PR.auditedBy, aud))
            if a_name:
                g.add((comp, PR.auditorName, Literal(a_name)))
            if a_loc:
                g.add((comp, PR.auditorLocation, Literal(a_loc)))

        act = restatement_uri(r["original_accn"], r["restated_accn"], r["concept"], ps, pe)
        g.add((act, RDF.type, Restatement))
        g.add((act, RDF.type, PROV.Activity))
        g.add((act, PROV.used, ov))
        g.add((act, PROV.generated, rv))
        g.add((act, PROV.wasAssociatedWith, comp))
        g.add((act, PROV.startedAtTime, Literal(r["restated_filed"], datatype=XSD.date)))
        g.add((act, PR.deltaAbs, Literal(_dec(r["abs_delta"]), datatype=XSD.decimal)))
        g.add((act, PR.deltaPct, Literal(_dec(r["pct_delta"]), datatype=XSD.decimal)))
        g.add((ov, PROV.wasInvalidatedBy, act))
    return g


# ---- graph -> rows -------------------------------------------------------
def graph_to_rows(g: Graph) -> list:
    rows = []
    for act in g.subjects(RDF.type, Restatement):
        ov = g.value(act, PROV.used)
        rv = g.value(act, PROV.generated)
        comp = g.value(ov, PROV.wasAttributedTo)
        of = g.value(ov, PROV.wasDerivedFrom)
        rf = g.value(rv, PROV.wasDerivedFrom)
        ind = g.value(comp, PR.hasIndustry)
        aud = g.value(comp, PR.auditedBy)
        rows.append({
            "cik": int(str(g.value(comp, PR.cik))),
            "company": str(g.value(comp, RDFS.label)),
            "concept": str(g.value(ov, PR.concept)),
            "unit": str(g.value(ov, PR.unit)),
            "period_start": _date_str(g.value(ov, PR.periodStart)),
            "period_end": _date_str(g.value(ov, PR.periodEnd)),
            "fp": str(g.value(ov, PR.fiscalPeriod)),
            "fy": int(g.value(ov, PR.fiscalYear)),
            "original_val": _numstr(g.value(ov, RDF.value)),
            "original_filed": _date_str(g.value(ov, PROV.generatedAtTime)),
            "original_accn": str(g.value(of, PR.accession)),
            "original_form": str(g.value(of, PR.form)),
            "restated_val": _numstr(g.value(rv, RDF.value)),
            "restated_filed": _date_str(g.value(rv, PROV.generatedAtTime)),
            "restated_accn": str(g.value(rf, PR.accession)),
            "restated_form": str(g.value(rf, PR.form)),
            "abs_delta": _numstr(g.value(act, PR.deltaAbs)),
            "pct_delta": _numstr(g.value(act, PR.deltaPct)),
            "sic": _str(g.value(comp, PR.sicCode)),
            "sic_desc": _str(g.value(ind, RDFS.label)) if ind else "",
            "auditor_name": _str(g.value(comp, PR.auditorName)),
            "auditor_firm_id": _str(g.value(aud, PR.auditorFirmId)) if aud else "",
            "auditor_location": _str(g.value(comp, PR.auditorLocation)),
        })
    rows.sort(key=lambda r: (r["company"], r["concept"], r["period_end"], r["restated_accn"]))
    return rows


# ---- file helpers --------------------------------------------------------
def read_csv(path) -> list:
    with open(path, newline="") as fh:
        return list(csv.DictReader(fh))


def write_csv(rows, path) -> None:
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=CSV_COLUMNS)
        w.writeheader()
        for r in rows:
            row = {}
            for k in CSV_COLUMNS:
                v = r.get(k, "")
                row[k] = _numstr(v) if (k in NUMERIC_COLUMNS and v != "") else v
            w.writerow(row)


def csv_to_ttl(csv_path, ttl_path) -> None:
    rows_to_graph(read_csv(csv_path)).serialize(destination=str(ttl_path), format="turtle")


def ttl_to_csv(ttl_path, csv_path) -> None:
    g = Graph().parse(str(ttl_path), format="turtle")
    write_csv(graph_to_rows(g), csv_path)


def main(argv=None) -> None:
    p = argparse.ArgumentParser(description="Convert restatements between CSV and TTL.")
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("to-ttl", help="CSV -> TTL")
    a.add_argument("--csv", default=str(DATA / "restatements.csv"))
    a.add_argument("--ttl", default=str(DATA / "restatements.ttl"))
    b = sub.add_parser("to-csv", help="TTL -> CSV (round-trip)")
    b.add_argument("--ttl", default=str(DATA / "restatements.ttl"))
    b.add_argument("--csv", default=str(DATA / "restatements.roundtrip.csv"))
    args = p.parse_args(argv)
    if args.cmd == "to-ttl":
        csv_to_ttl(args.csv, args.ttl)
        print(f"wrote {args.ttl}")
    else:
        ttl_to_csv(args.ttl, args.csv)
        print(f"wrote {args.csv}")


if __name__ == "__main__":
    main()
