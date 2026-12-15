#!/usr/bin/env python3
"""Download the latest NHS TRUD release(s) and unpack the XML files.

Usage:
    export TRUD_API_KEY=xxxxxxxx
    python trud_download.py                      # item 24 (dm+d), latest release
    python trud_download.py --items 24 --out data
    python trud_download.py --force              # re-download even if already up to date

Output layout (per item / release):
    data/item_24/<release_id>/raw/<archive>.zip
    data/item_24/<release_id>/xml/...            # everything extracted, nested zips included
    data/item_24/latest -> <release_id>          # (copy on Windows) convenience pointer
    data/state.json                              # remembers the last release per item
"""
import argparse
import hashlib
import json
import os
import shutil
import sys
import zipfile
from pathlib import Path

import requests

API = "https://isd.digital.nhs.uk/trud/api/v1/keys/{key}/items/{item}/releases"
DEFAULT_ITEMS = [24]  # NHS dm+d weekly release (contains the GTIN data as a nested zip)


def get_latest_release(key: str, item: int) -> dict:
    r = requests.get(API.format(key=key, item=item), params={"latest": ""}, timeout=60)
    if r.status_code == 400:
        sys.exit("TRUD said BAD REQUEST: the API key is invalid.")
    if r.status_code == 404:
        sys.exit(f"TRUD said NOT FOUND for item {item}: wrong item number, or your account "
                 f"is not subscribed to it (subscribe on the item's page in TRUD).")
    r.raise_for_status()
    releases = r.json().get("releases", [])
    if not releases:
        sys.exit(f"No releases returned for item {item}.")
    return releases[0]


def download(url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    with requests.get(url, stream=True, timeout=120) as r:
        r.raise_for_status()
        with open(tmp, "wb") as f:
            for chunk in r.iter_content(1024 * 1024):
                f.write(chunk)
    tmp.replace(dest)


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def safe_extract(zip_path: Path, target: Path) -> None:
    """Extract a zip, refusing any member that would land outside `target` (zip-slip)."""
    target.mkdir(parents=True, exist_ok=True)
    root = target.resolve()
    with zipfile.ZipFile(zip_path) as z:
        for member in z.infolist():
            dest = (target / member.filename).resolve()
            if root != dest and root not in dest.parents:
                raise ValueError(f"Unsafe path in zip: {member.filename}")
        z.extractall(target)


def extract_recursive(zip_path: Path, target: Path) -> None:
    """Extract, then keep unpacking any zips found inside (dm+d ships GTIN as a nested zip)."""
    safe_extract(zip_path, target)
    while True:
        nested = [p for p in target.rglob("*.zip")]
        if not nested:
            return
        for z in nested:
            safe_extract(z, z.with_suffix(""))  # unpack next to the zip, in a folder of the same name
            z.unlink()


def process_item(key: str, item: int, out: Path, state: dict, force: bool) -> None:
    rel = get_latest_release(key, item)
    rel_id = str(rel.get("id") or rel.get("releaseDate"))
    name = rel.get("archiveFileName", f"item_{item}.zip")
    print(f"[item {item}] latest release: {rel_id} ({name}, released {rel.get('releaseDate')})")

    if not force and state.get(str(item)) == rel_id:
        print(f"[item {item}] already up to date, skipping.")
        return

    base = out / f"item_{item}" / rel_id
    archive = base / "raw" / name
    print(f"[item {item}] downloading...")
    download(rel["archiveFileUrl"], archive)

    expected = rel.get("archiveFileSha256") or rel.get("archiveFileSha256Hash")
    if expected:
        if sha256(archive).lower() != expected.lower():
            archive.unlink()
            sys.exit(f"[item {item}] SHA-256 mismatch, download discarded.")
        print(f"[item {item}] checksum OK")

    xml_dir = base / "xml"
    if xml_dir.exists():
        shutil.rmtree(xml_dir)
    extract_recursive(archive, xml_dir)

    latest = out / f"item_{item}" / "latest"
    if latest.is_symlink() or latest.is_file():
        latest.unlink()
    elif latest.exists():
        shutil.rmtree(latest)
    try:
        latest.symlink_to(rel_id, target_is_directory=True)
    except OSError:  # e.g. Windows without symlink rights
        shutil.copytree(base, latest)

    n = sum(1 for _ in xml_dir.rglob("*.xml"))
    print(f"[item {item}] extracted {n} XML files into {xml_dir}")
    state[str(item)] = rel_id


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--items", type=int, nargs="+", default=DEFAULT_ITEMS, help="TRUD item numbers")
    ap.add_argument("--out", type=Path, default=Path("data"))
    ap.add_argument("--force", action="store_true", help="download even if release already seen")
    args = ap.parse_args()

    key = os.environ.get("TRUD_API_KEY")
    if not key:
        sys.exit("Set the TRUD_API_KEY environment variable first.")

    args.out.mkdir(parents=True, exist_ok=True)
    state_file = args.out / "state.json"
    state = json.loads(state_file.read_text()) if state_file.exists() else {}

    for item in args.items:
        process_item(key, item, args.out, state, args.force)
        state_file.write_text(json.dumps(state, indent=2))


if __name__ == "__main__":
    main()
