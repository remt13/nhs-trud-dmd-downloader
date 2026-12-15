#!/usr/bin/env python3
"""Replace the contents of a Google Sheet tab with a CSV file.

Environment variables:
    GOOGLE_SERVICE_ACCOUNT_JSON   the full contents of the service-account key file
    SHEET_ID                      the id from the sheet URL: docs.google.com/spreadsheets/d/<SHEET_ID>/edit

Usage:
    python upload_to_sheets.py ean_table.csv --tab "EAN table"
"""
import argparse
import csv
import json
import os
import sys

import gspread

CHUNK = 5000  # rows per API call


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("csv_file")
    ap.add_argument("--tab", default="EAN table")
    args = ap.parse_args()

    creds = os.environ.get("GOOGLE_SERVICE_ACCOUNT_JSON")
    sheet_id = os.environ.get("SHEET_ID")
    if not creds or not sheet_id:
        sys.exit("Set GOOGLE_SERVICE_ACCOUNT_JSON and SHEET_ID first.")

    with open(args.csv_file, newline="", encoding="utf-8-sig") as f:
        rows = list(csv.reader(f))
    n_rows, n_cols = len(rows), len(rows[0])

    gc = gspread.service_account_from_dict(json.loads(creds))
    sh = gc.open_by_key(sheet_id)
    try:
        ws = sh.worksheet(args.tab)
        ws.clear()
        ws.resize(rows=n_rows, cols=n_cols)
    except gspread.WorksheetNotFound:
        ws = sh.add_worksheet(title=args.tab, rows=n_rows, cols=n_cols)

    # EANs must stay text, otherwise Sheets drops leading zeros
    ws.format("A:B", {"numberFormat": {"type": "TEXT"}})

    for start in range(0, n_rows, CHUNK):
        chunk = rows[start:start + CHUNK]
        ws.update(values=chunk, range_name=f"A{start + 1}", raw=True)
        print(f"uploaded rows {start + 1}-{start + len(chunk)} of {n_rows}")

    ws.freeze(rows=1)
    print(f"Done: {n_rows - 1:,} data rows written to tab '{args.tab}'")


if __name__ == "__main__":
    main()
