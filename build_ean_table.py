#!/usr/bin/env python3
"""Build one EAN -> product table from a downloaded dm+d release.

Joins: GTIN file (AMPPID -> GTIN) + AMPP file (pack name, legal category, ...)
       + AMP file (base product name, supplier) + lookup file (code -> text).

Usage:
    python build_ean_table.py data/item_24/latest/xml --out ean_table.csv
    python build_ean_table.py data/item_24/latest/xml --include-ended   # also GTINs with an end date
"""
import argparse
import csv
import sys
from pathlib import Path
import xml.etree.ElementTree as ET


def find_one(root: Path, pattern: str) -> Path:
    hits = sorted(root.rglob(pattern))
    if not hits:
        sys.exit(f"Could not find {pattern} under {root}")
    return hits[-1]


def iter_elems(path: Path, tag: str):
    """Stream a big XML file one element at a time (the AMPP file is >100 MB)."""
    for _, el in ET.iterparse(path, events=("end",)):
        if el.tag == tag:
            yield el
            el.clear()


def text(el, tag):
    child = el.find(tag)
    return child.text.strip() if child is not None and child.text else ""


def load_lookup(path: Path, group: str) -> dict:
    out = {}
    for _, el in ET.iterparse(path, events=("end",)):
        if el.tag == group:
            for info in el.findall("INFO"):
                out[text(info, "CD")] = text(info, "DESC")
            break
    return out


def normalise_ean(gtin: str) -> str:
    """dm+d stores some EAN-13s as 14 digits with a leading zero; return the EAN-13 where possible."""
    g = gtin.strip()
    if len(g) == 14 and g.startswith("0"):
        return g[1:]
    return g


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("xml_dir", type=Path, help="folder with the extracted dm+d XML (searched recursively)")
    ap.add_argument("--out", type=Path, default=Path("ean_table.csv"))
    ap.add_argument("--include-ended", action="store_true",
                    help="also keep GTINs that have an end date (default: current GTINs only)")
    args = ap.parse_args()

    gtin_f = find_one(args.xml_dir, "f_gtin2_*.xml")
    ampp_f = find_one(args.xml_dir, "f_ampp2_*.xml")
    amp_f = find_one(args.xml_dir, "f_amp2_*.xml")
    lookup_f = find_one(args.xml_dir, "f_lookup2_*.xml")
    print("Using:", *(p.name for p in (gtin_f, ampp_f, amp_f, lookup_f)), sep="\n  ")

    legal = load_lookup(lookup_f, "LEGAL_CATEGORY")
    supplier = load_lookup(lookup_f, "SUPPLIER")

    amps = {}
    for el in iter_elems(amp_f, "AMP"):
        amps[text(el, "APID")] = (text(el, "NM"), text(el, "SUPPCD"))

    ampps = {}
    for el in iter_elems(ampp_f, "AMPP"):
        if el.find("APPID") is None:  # skip nested/other AMPP tags
            continue
        ampps[text(el, "APPID")] = {
            "name": text(el, "NM"),
            "apid": text(el, "APID"),
            "vppid": text(el, "VPPID"),
            "legal_cd": text(el, "LEGAL_CATCD"),
            "pack": text(el, "SUBP"),
            "disc_date": text(el, "DISCDT"),
        }

    rows, seen = [], set()
    missing = 0
    for el in iter_elems(gtin_f, "AMPP"):
        ppid = text(el, "AMPPID")
        info = ampps.get(ppid)
        if info is None:
            missing += 1
            continue
        amp_name, supp_cd = amps.get(info["apid"], ("", ""))
        for g in el.findall("GTINDATA"):
            gtin = text(g, "GTIN")
            end = text(g, "ENDDT")
            if not gtin or (end and not args.include_ended):
                continue
            ean = normalise_ean(gtin)
            key = (ean, ppid)
            if key in seen:
                continue
            seen.add(key)
            rows.append({
                "EAN": ean,
                "GTIN_as_published": gtin,
                "product_name": info["name"],
                "base_product_name": amp_name,
                "supplier": supplier.get(supp_cd, ""),
                "legal_category": legal.get(info["legal_cd"], info["legal_cd"]),
                "pack_info": info["pack"],
                "AMPP_id": ppid,
                "VPP_id": info["vppid"],
                "gtin_start": text(g, "STARTDT"),
                "gtin_end": end,
                "pack_discontinued": info["disc_date"],
            })

    rows.sort(key=lambda r: (r["EAN"], r["AMPP_id"]))
    with open(args.out, "w", newline="", encoding="utf-8-sig") as f:  # utf-8-sig so Excel opens it cleanly
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    eans = {r["EAN"] for r in rows}
    shared = len(rows) - len(eans)
    print(f"\nWrote {len(rows):,} rows / {len(eans):,} distinct EANs to {args.out}")
    if shared:
        print(f"  {shared:,} rows are EANs that map to more than one dm+d pack (kept, one row each)")
    if missing:
        print(f"  {missing:,} GTIN entries had no matching AMPP and were skipped")
    by = {}
    for r in rows:
        by[r["legal_category"]] = by.get(r["legal_category"], 0) + 1
    print("  By legal category:", ", ".join(f"{k}: {v:,}" for k, v in sorted(by.items())))


if __name__ == "__main__":
    main()
